"""Run Kosika Software locally: python examples/ink_quality/editor/serve.py"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
# The installed app's Python does not add the script's own folder by itself.
sys.path.insert(0, str(HERE))
from canvas import render, render_lighting
from export_poster import export, ROLES, SVG
from knowledge_io import render_knowledge
from nexus_io import run_nexus
from kosika import nexus_activity

ET.register_namespace('', SVG[1:-1])
STATIC = {
    '/': ('workbench.html', 'text/html'),
    '/gallery': ('workbench.html', 'text/html'),
    '/upholstery-render.js': ('upholstery-render.js', 'text/javascript'),
    '/witness-art.js': ('witness-art.js', 'text/javascript'),
    '/nexus-hud.js': ('nexus-hud.js', 'text/javascript'),
    '/nexus-hud.json': ('nexus-hud.json', 'application/json'),
    '/nexus.js': ('nexus.js', 'text/javascript'),
    '/nexus.css': ('nexus.css', 'text/css'),
    '/wayfinder-turn.js': ('wayfinder-turn.js', 'text/javascript'),
    '/body-construction.js': ('body-construction.js', 'text/javascript'),
    '/witness-render.js': ('witness-render.js', 'text/javascript'),
    '/aftertram-art.js': ('aftertram-art.js', 'text/javascript'),
    '/slipstream-art.js': ('slipstream-art.js', 'text/javascript'),
    '/slipstream-render.js': ('slipstream-render.js', 'text/javascript'),
    '/ember-art.js': ('ember-art.js', 'text/javascript'),
    '/ember-light.js': ('ember-light.js', 'text/javascript'),
    '/windward-light.js': ('windward-light.js', 'text/javascript'),
    '/windward-art.js': ('windward-art.js', 'text/javascript'),
    '/windward-render.js': ('windward-render.js', 'text/javascript'),
    '/landing-render.js': ('landing-render.js', 'text/javascript'),
    '/viewport.css': ('viewport.css', 'text/css'),
    '/onion-skin.js': ('onion-skin.js', 'text/javascript'),
    '/viewport.js': ('viewport.js', 'text/javascript'),
    '/workbench.css': ('workbench.css', 'text/css'),
    '/workbench.js': ('workbench.js', 'text/javascript'),
    '/workbench-project.js': ('workbench-project.js', 'text/javascript'),
    '/scene-core.js': ('scene-core.js', 'text/javascript'),
}
ARTIFACTS = {'editable.svg': 'image/svg+xml', 'full.png': 'image/png',
             'phone.png': 'image/png', 'manifest.json': 'application/json'}
BELL_ARTIFACT = 'bell-playback.svg'
LIMIT = 32_768
LOCK = threading.Lock()
RENDER_SLOTS = threading.BoundedSemaphore(2)
RUNS = OrderedDict()
HEX = re.compile(r'#[0-9a-fA-F]{6}\Z')
TOKEN = re.compile(r'[a-f0-9]{24}\Z')

KNOWLEDGE_PAGES = OrderedDict()
KNOWLEDGE_STATIC = {
    '/knowledge': ('knowledge-workbench.html', 'text/html'),
    '/knowledge.js': ('knowledge-workbench.js', 'text/javascript'),
    '/knowledge.css': ('knowledge-workbench.css', 'text/css'),
    **{f'/knowledge-{mode}.json': (f'knowledge-{mode}.json', 'application/json') for mode in ('digest', 'episode', 'doc')},
}


def adjusted_svg(source, edits):
    """Apply only numeric layer properties and title color, never user SVG."""
    if not isinstance(edits, dict) or set(edits) - set(ROLES):
        raise ValueError('Unknown layer')
    tree = ET.fromstring(source)
    for group in tree:
        role = group.attrib.get('id')
        opts = edits.get(role, {})
        if not isinstance(opts, dict) or set(opts) - {'visible', 'opacity', 'x', 'y', 'color'}:
            raise ValueError('Unknown layer property')
        opacity, x, y = [opts.get(k, default) for k, default in [('opacity', 100), ('x', 0), ('y', 0)]]
        if type(opacity) is not int or not 0 <= opacity <= 100:
            raise ValueError('Opacity must be 0 to 100')
        if any(type(v) is not int or not -200 <= v <= 200 for v in [x, y]):
            raise ValueError('Offsets must be -200 to 200')
        visible = opts.get('visible', True)
        if type(visible) is not bool:
            raise ValueError('Visibility must be true or false')
        if not visible:
            group.set('display', 'none')
        if opacity != 100:
            group.set('opacity', str(opacity / 100))
        if x or y:
            group.set('transform', (f'translate({x} {y}) ' + group.get('transform', '')).strip())
        if 'color' in opts:
            color = opts['color']
            if role != 'lettering' or not isinstance(color, str) or not HEX.fullmatch(color):
                raise ValueError('Only title color is editable and it must be six hex digits')
            for text in group.iter(SVG+'text'):
                text.set('fill', color)
    # The Salt Lantern's light and reflection follow the held lamp on role edits.
    # Water keeps its own clip; only its reflection's horizontal axis moves.
    lead = edits.get('lead', {})
    for anchor in tree.iter():
        marker = anchor.get('id')
        if marker not in {'lamp-halo-anchor', 'lamp-surface-anchor'}:
            continue
        if not lead.get('visible', True):
            anchor.set('display', 'none')
        if 'opacity' in lead:
            if marker == 'lamp-halo-anchor':
                alpha = float(anchor.get('opacity', '1')) * lead['opacity'] / 100
                anchor.set('opacity', f'{alpha:.4f}')
            else:
                anchor.set('opacity', str(lead['opacity'] / 100))
        if lead.get('x', 0) or (marker == 'lamp-halo-anchor' and lead.get('y', 0)):
            anchor.set('transform', f"translate({lead.get('x', 0)} {lead.get('y', 0) if marker == 'lamp-halo-anchor' else 0})")
    return ET.tostring(tree, encoding='utf-8')


def put(folder, parent=None):
    key = secrets.token_hex(12)
    original = (folder / 'editable.svg').read_bytes()
    pack = {name: (folder / name).read_bytes() for name in ARTIFACTS}
    bell = folder / BELL_ARTIFACT
    if bell.is_file():
        pack[BELL_ARTIFACT] = bell.read_bytes()
    with LOCK:
        if parent:
            original = parent
        RUNS[key] = (original, pack)
        while len(RUNS) > 32:
            RUNS.popitem(last=False)
    return key


def epic_study(request, folder, engine):
    if (set(request) != {'seed', 'palette', 'painted', 'depth'} or
        request['palette'] not in ('dawn', 'neon') or type(request['seed']) is not int or
        not 0 <= request['seed'] <= 2147483647 or
        any(type(request[k]) is not bool for k in ('painted', 'depth'))):
        raise ValueError('Use Dawn or Neon, an integer seed, and boolean painted and depth options')
    path = folder / 'input.json'
    path.write_text(json.dumps({'a': {**request, 'refined': True}}), encoding='utf8')
    cmd = [str(engine)] if engine else [sys.executable, '-m', 'kosika.cli']
    raw = subprocess.check_output([*cmd, 'run', str(HERE.parent/'epic_study.kos'), '--workflow', 'epic_study',
        '--input', str(path), '--json'], cwd=folder, timeout=30,
        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}, encoding='utf8')
    data = json.loads(raw)
    src = folder / 'epic.svg'
    src.write_text(data['svg'], encoding='utf8')
    files = export(src, folder)
    return {'schema': 'epic-canvas/0.1', 'status': 'rendered', 'id': put(folder),
            'brief': {'title': 'The Last Standard', 'ratio': '3:4 study', 'ready': True},
            'palette': request['palette'], 'painted': request['painted'], 'figures': data['figures'], 'files': files}


def lantern_study(request, folder, engine):
    if (set(request) != {'study', 'seed', 'painted', 'strength', 'refined'} or
        type(request['seed']) is not int or not 0 <= request['seed'] <= 2147483647 or
        type(request['strength']) not in (int, float) or not 0 <= request['strength'] <= 1 or
        any(type(request[k]) is not bool for k in ('painted', 'refined'))):
        raise ValueError('Use an integer seed, lamp gain from 0 to 1 and boolean paint and detail options')
    path = folder / 'input.json'
    path.write_text(json.dumps({'a': {'seed': request['seed'], 'paint': request['painted'],
        'strength': request['strength'], 'refined': request['refined']}}), encoding='utf8')
    cmd = [str(engine)] if engine else [sys.executable, '-m', 'kosika.cli']
    raw = subprocess.check_output([*cmd, 'run', str(HERE.parent.parent/'anime'/'salt_lantern.kos'),
        '--workflow', 'salt_lantern', '--input', str(path), '--json'], cwd=folder, timeout=30,
        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}, encoding='utf8')
    data = json.loads(raw)
    src = folder / 'lantern.svg'
    src.write_text(data['svg'], encoding='utf8')
    return {'schema': 'epic-canvas/0.1', 'status': 'rendered', 'files': export(src, folder), 'id': put(folder),
            'brief': {'title': 'Salt Lantern', 'ratio': '7:9 study', 'ready': True}, 'study': 'lantern',
            'palette': 'tide', 'painted': request['painted'], 'strokes': data['strokes'],
            'refined': request['refined'], 'strength': request['strength']}


# Anime shots with computed light and motion. `dial` (0-1) is the one thing each shot varies on
# the same camera: the key light, the sun, the moment of the jump or the camera pitch.
ANIME = {
    'valley-film-wash': ('valley_of_signals', 'Valley of Signals / Film Wash', 'Sun direction',
                         lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'film', 'cast': True, 'paint': fx, 'seed': seed, 'poster': True}),
    'valley-relief-print': ('valley_of_signals', 'Valley of Signals / Engraved Relief', 'Sun direction',
                            lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'relief', 'cast': True, 'paint': fx, 'seed': seed, 'poster': True}),
    'valley-edges': ('valley_of_signals', 'Valley of Signals / Edge Depth', 'Sun direction',
                     lambda d, fx, seed: {'angle': round(d, 3), 'edges': fx, 'cast': True, 'paint': True, 'seed': seed, 'poster': True}),
    'tidemark-bell-swing': ('tidemark_foundry', 'Tidemark Foundry / Bell Swing', 'Timeline',
                            lambda d, fx, seed: {'frame': int(d * 59 + 0.5), 'anticipation': fx, 'seed': seed}),
    'tidemark-ember-style': ('tidemark_foundry', 'Tidemark Foundry / Ember Indigo', 'Style',
                            lambda d, fx, seed: {'styled': fx, 'seed': seed}),
    'valley-ember-style': ('valley_of_signals', 'Valley of Signals / Ember Indigo', 'Style',
                          lambda d, fx, seed: {'styled': fx, 'seed': seed}),
    'tidemark-push': ('tidemark_foundry', 'Tidemark Foundry / Depth Push', 'Push progress',
                      lambda d, fx, seed: {'time': round(d, 4), 'layered': fx, 'seed': seed}),
    'tidemark-match': ('tidemark_foundry', 'Tidemark Foundry / The Reveal', 'Cut timeline',
                       lambda d, fx, seed: {'time': round(d, 4), 'motivated': fx, 'seed': seed}),
    'tidemark-dolly': ('tidemark_foundry', 'Tidemark Foundry / Sideways Camera', 'Camera travel',
                       lambda d, fx, seed: {'time': round(d, 3), 'foreground': fx, 'seed': seed}),
    'tidemark-surface-film': ('tidemark_foundry', 'Tidemark Foundry / Curved Film Wash', 'Sun direction',
                              lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'film', 'cast': True, 'paint': fx, 'seed': seed, 'swap': False, 'surface': True}),
    'tidemark-surface-relief': ('tidemark_foundry', 'Tidemark Foundry / Surface-bound Relief', 'Sun direction',
                                lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'relief', 'cast': True, 'paint': fx, 'seed': seed, 'swap': False, 'surface': True}),
    'tidemark-film-wash': ('tidemark_foundry', 'Tidemark Foundry / Film Wash', 'Sun direction',
                           lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'film', 'cast': True, 'paint': fx, 'seed': seed, 'swap': False}),
    'tidemark-relief-print': ('tidemark_foundry', 'Tidemark Foundry / Engraved Relief', 'Sun direction',
                              lambda d, fx, seed: {'angle': round(d, 3), 'finish': 'relief', 'cast': True, 'paint': fx, 'seed': seed, 'swap': False}),
    'tidemark-edges': ('tidemark_foundry', 'Tidemark Foundry / Edge Depth', 'Sun direction',
                       lambda d, fx, seed: {'angle': round(d, 3), 'edges': fx, 'cast': True, 'seed': seed, 'swap': False}),
    'valley-shadows': ('valley_of_signals', 'Valley of Signals / Moving Shadows', 'Sun direction',
                       lambda d, fx, seed: {'angle': round(d, 3), 'cast': fx, 'paint': True, 'seed': seed, 'poster': True}),
    'tidemark-foundry': ('tidemark_foundry', 'Tidemark Foundry / Sandstone and Bronze', 'Sun direction',
                         lambda d, fx, seed: {'angle': round(d, 3), 'cast': fx, 'seed': seed, 'swap': False}),
    'valley-stone': ('valley_of_signals', 'Valley of Signals / Sandstone and Sun', 'Sun direction',
                     lambda d, fx, seed: {'angle': round(d, 3), 'paint': fx, 'seed': seed, 'poster': True}),
    'valley-poster': ('valley_of_signals', 'Valley of Signals / Wide Poster', 'Dawn strength',
                     lambda d, fx, seed: {'dawn': round(d, 3), 'paint': fx, 'seed': seed, 'poster': True}),
    'valley-art': ('valley_of_signals', 'Valley of Signals / Pure Artwork', 'Dawn strength',
                  lambda d, fx, seed: {'dawn': round(d, 3), 'paint': fx, 'seed': seed, 'poster': False}),
    'close': ('salt_lantern_close', 'Salt Lantern close', 'Key light',
              lambda d, fx, seed: {'lamp': 0.92, 'cleanup': True, 'ink_only': False, 'computed': True,
                                   'azimuth': round(d * 360 - 180), 'elevation': 15, 'comic': fx}),
    'street': ('lantern_street', 'Lantern Street', 'Sun angle',
               lambda d, fx, seed: {'backlit': fx, 'azimuth': round(d * 80 - 40), 'elevation': 12}),
    'leap': ('rooftop_leap', 'Rooftop Leap', 'Moment',
             lambda d, fx, seed: {'motion': fx, 't': round(0.05 + d * 1.35, 3)}),
    'city': ('river_city', 'River City', 'Camera pitch',
             lambda d, fx, seed: {'pitch': round(20 + d * 50), 'seed': seed, 'sun': 10 if fx else 180}),
    'poster': ('story_poster', 'Emberfall poster', 'Head turn',
               lambda d, fx, seed: {'layout': 'ensemble', 'seed': seed, 'title': 'EMBERFALL',
                                    'tag': 'Four oaths. One night that will not end.', 'turn': round(d, 3), 'fx': fx}),
    'moonposter': ('story_poster', 'Hollow Moon poster', 'Head turn',
                   lambda d, fx, seed: {'layout': 'moon', 'seed': seed, 'title': 'HOLLOW MOON',
                                        'tag': 'The tide answers to no one.', 'turn': round(d, 3), 'fx': fx}),
    'views': ('salt_lantern_views', 'Salt Lantern turnaround', 'Head turn',
              lambda d, fx, seed: {'view': 'head', 'yaw': round(d * 180 - 90), 'guides': fx, 'azimuth': -14, 'elevation': 15}),
    'pose': ('salt_lantern_views', 'Salt Lantern pose', 'Key light',
             lambda d, fx, seed: {'view': 'pose', 'yaw': 40, 'guides': fx, 'azimuth': round(d * 360 - 180), 'elevation': 15}),
    'swatch': ('salt_lantern_materials', 'Material swatch', 'Moon or lantern',
               lambda d, fx, seed: {'layout': 'swatch', 'light': 'lantern' if d >= 0.5 else 'moon', 'rules': fx}),
    'materials': ('salt_lantern_materials', 'Salt Lantern materials', 'Moon or lantern',
                  lambda d, fx, seed: {'layout': 'shot', 'light': 'lantern' if d >= 0.5 else 'moon', 'rules': fx}),
}


def anime_shot(request, folder, engine):
    if (set(request) != {'study', 'seed', 'dial', 'effects'} or request['study'] not in ANIME or
        type(request['seed']) is not int or not 0 <= request['seed'] <= 2147483647 or
        type(request['dial']) not in (int, float) or not 0 <= request['dial'] <= 1 or
        type(request['effects']) is not bool):
        raise ValueError('Use a known shot, an integer seed, a dial from 0 to 1 and a boolean effects option')
    name, title, label, ask = ANIME[request['study']]
    path = folder / 'input.json'
    params = ask(request['dial'], request['effects'], request['seed'])
    workflow = name
    if request['study'] == 'valley-stone':
        workflow = 'valley_connected_stone'
    if request['study'] == 'valley-shadows':
        workflow = 'valley_material_style'
    if request['study'] == 'valley-edges':
        workflow = 'valley_edge_style'
    if request['study'] in {'valley-film-wash', 'valley-relief-print'}:
        workflow = 'valley_look_style'
    if request['study'] == 'tidemark-bell-swing':
        workflow = 'tidemark_bell_player'
    if request['study'] in {'tidemark-ember-style','valley-ember-style'}:
        workflow = 'tidemark_show_style' if name == 'tidemark_foundry' else 'valley_show_style'
    if request['study'] == 'tidemark-push':
        workflow = 'tidemark_push_view'
    if request['study'] == 'tidemark-match':
        workflow = 'tidemark_match_view'
    if request['study'] == 'tidemark-dolly':
        workflow = 'tidemark_dolly_view'
    if request['study'] in {'tidemark-surface-film', 'tidemark-surface-relief'}:
        workflow = 'tidemark_surface_style'
    if request['study'] in {'tidemark-film-wash', 'tidemark-relief-print'}:
        workflow = 'tidemark_look_style'
    if request['study'] == 'tidemark-edges':
        workflow = 'tidemark_edge_style'
    engine_params = {'seed': params['seed']} if workflow == 'tidemark_bell_player' else params
    path.write_text(json.dumps({'a': engine_params}), encoding='utf8')
    cmd = [str(engine)] if engine else [sys.executable, '-m', 'kosika.cli']
    raw = subprocess.check_output([*cmd, 'run', str(HERE.parent.parent/'anime'/(name+'.kos')),
        '--workflow', workflow, '--input', str(path), '--json', '--max-function-calls',
         '850000' if workflow in {'tidemark_push_view', 'tidemark_match_view', 'tidemark_dolly_view', 'tidemark_surface_style'}
         else '500000' if name in {'tidemark_foundry', 'valley_of_signals'} else '100000'], cwd=folder, timeout=60,
        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}, encoding='utf8')
    data = json.loads(raw)
    src = folder / 'shot.svg'
    svg = data['svg']
    playback = None
    if workflow == 'tidemark_bell_player':
        (folder / BELL_ARTIFACT).write_text(svg, encoding='utf8')
        pose = data['anticipation' if params['anticipation'] else 'plain'][params['frame']]
        marker = data['plain'][0]['transform']
        if svg.count(marker) != 1:
            raise ValueError('Bell preview requires exactly one pivot')
        svg = svg.replace(marker, pose['transform'], 1)
        playback = {k: data[k] for k in ('plain', 'anticipation', 'fps', 'seconds')}
        playback['artifact'] = BELL_ARTIFACT
    if workflow in {'tidemark_match_view', 'tidemark_push_view'}:
        svg = svg.replace('<svg ', '<svg data-art-kind="shot-frame" ', 1)
    src.write_text(svg, encoding='utf8')
    note = f"{label.upper()} {round(request['dial'] * 100)}% · {'EFFECTS ON' if request['effects'] else 'CONTROL'}"
    if workflow == 'tidemark_bell_player':
        mode = 'ANTICIPATION' if params['anticipation'] else 'PLAIN'
        note = f"{mode} · {pose['frame']/24:.2f} S · {pose['phase'].upper()} · {pose['angle']:+.1f}°"
    elif workflow in {'tidemark_show_style', 'valley_show_style'}:
        note = f"{data['style'].upper()} · {data['plates']} ART PLANES"
    elif workflow == 'tidemark_push_view':
        push = data['push']
        mode = 'DEPTH PUSH' if params['layered'] else 'FLAT ZOOM CONTROL'
        note = f"{mode} · POST {push['near']:.2f}× · BELL {push['bell']:.2f}× · COAST {push['coast']:.2f}×"
    elif workflow == 'tidemark_match_view':
        edit = data['edit']
        shot = 'CLOSE' if edit['close'] else 'WIDE'
        timing = 'ON CLEARANCE' if params['motivated'] else 'EARLY CONTROL'
        note = f"{shot} · {edit['frame']/20:.2f} S · CUT {edit['cut']/20:.2f} S {timing}"
    elif workflow == 'tidemark_dolly_view':
        note = f"CAMERA TRAVEL {params['time']:.0%} · {'NEAR QUAY ON' if params['foreground'] else 'OCCLUSION CONTROL'}"
    elif workflow == 'tidemark_surface_style':
        note = f"CURVED SHADING · {'BRICK-BOUND MARKS' if params['paint'] else 'MARKS OFF'}"
    elif workflow in {'valley_look_style', 'tidemark_look_style'}:
        treatment = 'FILM WASH' if params['finish'] == 'film' else 'ENGRAVED RELIEF'
        note = f"{treatment} · {'STYLE MARKS ON' if params['paint'] else 'NO-MARK CONTROL'}"
    elif workflow in {'valley_edge_style', 'tidemark_edge_style'}:
        note = 'EDGE DEPTH ON · FOCAL PATHS UNCHANGED' if params['edges'] else 'EDGE DEPTH OFF · SAME SCENE'
    elif workflow in {'valley_material_style', 'tidemark_foundry'}:
        note = f"{'PROJECTED SHADOWS' if params['cast'] else 'NO-SHADOW CONTROL'} · SUN {params['angle']:.0%} ACROSS FRAME"
    elif workflow == 'valley_connected_stone':
        note = f"SHARED SANDSTONE · SUN {params['angle']:.0%} ACROSS FRAME"
    elif name == 'valley_of_signals':
        note = f"{'PAINT PASS' if params['paint'] else 'CLEAN GEOMETRY'} · DAWN {params['dawn']:.0%} · {data['marks']:,} PAINT MARKS"
    ratio = '16:9 landscape' if name in {'tidemark_foundry', 'valley_of_signals'} else '2:3 poster' if name == 'story_poster' else '3:2 study'
    result = {'schema': 'epic-canvas/0.1', 'status': 'rendered', 'files': export(src, folder), 'id': put(folder),
              'brief': {'title': title, 'ratio': ratio, 'ready': True}, 'study': request['study'], 'note': note}
    if playback is not None:
        result['playback'] = playback
    return result


def parallax_scene(request, folder, engine):
    if set(request) - {'premise', 'seed', 'palette', 'lit', 'camera', 'planes'}:
        raise ValueError('Use premise, seed, palette, lit and optional camera and planes')
    settings_request = {k:v for k,v in request.items() if k not in ('camera','planes')}
    camera, edits = request.get('camera', {}), request.get('planes', {})
    if (not isinstance(camera, dict) or set(camera)-{'x','y','z','linked'} or
        any(type(v) not in (int,float) or not -1 <= v <= 1 for k,v in camera.items() if k != 'linked') or
        type(camera.get('linked', False)) is not bool or not isinstance(edits, dict)):
        raise ValueError('Camera axes must be between -1 and 1; linked must be boolean')
    info = render({**settings_request, 'depth': True}, folder, engine)
    if info['status'] != 'rendered':
        return info
    cmd = [str(engine)] if engine else [sys.executable, '-m', 'kosika.cli']
    settings = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'parallax.kos'),
        '--workflow', 'parallax', '--json'], cwd=folder, timeout=30,
        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}, encoding='utf8'))
    art = ET.fromstring((folder/'editable.svg').read_bytes())
    by_id = {g.attrib.get('id'): g for g in art.iter() if 'id' in g.attrib}
    width, height = (float(v) for v in art.attrib['viewBox'].split()[-2:])
    def card(name, nodes):
        node = ET.Element(SVG+'g', {'data-card': name})
        node.extend(nodes)
        return node
    back, sky, peaks = [by_id[k] for k in ('background', 'depth-sky', 'depth-distance')]
    lead, support, fg, title = [by_id[k] for k in ('lead', 'support', 'near-silhouettes', 'lettering')]
    support.remove(fg)
    base = back[0].get('fill')
    shadows = list(back)[-2:]
    # Dynamic card transforms stay separate from the authored lead translation.
    cards = [card('sky', [back[0], sky]), card('distance', list(peaks)[:2]),
             card('middle', list(peaks)[2:4]), card('near', list(peaks)[4:6]),
             card('support', [shadows[1], support]), card('lead', [shadows[0], lead]),
             card('foreground', [fg]), card('lettering', [title])]
    art[:] = cards
    by_card = {c.get('data-card'):c for c in cards}
    if set(edits) - by_card.keys():
        raise ValueError('Unknown plane')
    frame = ET.fromstring(ET.tostring(art))
    frame_cards = {c.get('data-card'):c for c in frame}
    for p in settings['planes']:
        e = edits.get(p['id'], {})
        if (not isinstance(e, dict) or set(e)-{'z','hidden'} or type(e.get('hidden',False)) is not bool or
            ('z' in e and (p['locked'] or type(e['z']) not in (int,float) or not 2.6 <= e['z'] <= 50))):
            raise ValueError('Planes take optional hidden and depth from 2.6 to 50; titles are screen-locked')
        p.update(e)
        layer = frame_cards[p['id']]
        if p.get('hidden'):
            layer.set('visibility', 'hidden')
        if not p['locked']:
            z = 6 if camera.get('linked') else p['z']
            scale = 1.22*z/(z-.27*camera.get('z',0))
            dx = -camera.get('x',0)*width*.012*settings['focal']/z
            dy = -camera.get('y',0)*height*.006*settings['focal']/z
            layer.set('transform', f'translate({width/2+dx:.4f} {height/2+dy:.4f}) scale({scale:.6f}) translate({-width/2:g} {-height/2:g})')
    frame[:] = [frame_cards[p['id']] for p in sorted(settings['planes'],key=lambda p: -1 if p['locked'] else p['z'],reverse=True)]
    return {'status':'rendered', 'title':info['brief']['title'], 'palette':info['palette'],
            'width':width, 'height':height, 'backdrop':base, **settings,
            'svg':ET.tostring(art, encoding='unicode'), 'frame_svg':ET.tostring(frame,encoding='unicode')}


ASSET_IDS = ('box', 'sphere', 'halo', 'arena', 'desk', 'chair', 'prison')

def scene_catalog(req, folder, engine, compose=False):
    if compose:
        objects = req.get('objects')
        if set(req) != {'objects'} or not isinstance(objects,list) or not 1 <= len(objects) <= 12:
            raise ValueError('Supply between one and twelve scene objects')
    else:
        objects = [req]
    for obj in objects:
        if not isinstance(obj,dict) or set(obj)-({'id','at','yaw','scale'} if compose else {'id'}) or obj.get('id') not in ASSET_IDS:
            raise ValueError('Unknown asset or object field')
        pos, yaw, scale = obj.get('at',[0,0,0]), obj.get('yaw',0), obj.get('scale',1)
        if (not isinstance(pos,list) or len(pos)!=3 or any(type(a) not in (int,float) or not -100 <= a <= 100 for a in pos)
            or type(yaw) not in (int,float) or not -360 <= yaw <= 360 or type(scale) not in (int,float) or not .02 <= scale <= 10):
            raise ValueError('Placement is XYZ meters, yaw ±360°, scale .02–10')
    cli = [str(engine)] if engine else [sys.executable,'-m','kosika.cli']
    path = folder/'asset.json'
    catalog = {}
    for obj in objects:
        id = obj['id']
        if id not in catalog:
            path.write_text(json.dumps({'a':{'id':id}}),encoding='utf8')
            catalog[id]=json.loads(subprocess.check_output([*cli,'run',str(HERE/'scene_assets.kos'),'--workflow','scene_assets',
                '--input',str(path),'--json','--max-function-calls','100000'],cwd=folder,timeout=25,encoding='utf8',
                env={**os.environ,'PYTHONPATH':str(HERE.parent.parent.parent)}))
    if not compose:
        return next(iter(catalog.values()))
    total=sum(len(p['mesh']['faces']) for obj in objects for p in catalog[obj['id']]['parts'])
    if total>24000:
        raise ValueError('Scene exceeds 24,000 triangles')
    return {'objects':objects,'assets':catalog,'triangles':total,'units':'meters'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'KosikaSoftware/0.1'

    def emit(self, status, payload, mime, download=None, *, bell_preview=False):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        policy = "default-src 'self'; img-src 'self' blob: data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self'; script-src 'self'"
        if bell_preview:
            # Only this generated, read-only SVG is frameable by the local editor.
            policy = "sandbox allow-same-origin; default-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'"
        self.send_header('Content-Security-Policy', policy)
        if download:
            self.send_header('Content-Disposition', f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(payload)

    def j(self, status, value):
        self.emit(status, json.dumps(value, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')

    def knowledge_file(self, key, download):
        with LOCK:
            page = KNOWLEDGE_PAGES.get(key)
        if page is None:
            return self.j(404, {'error': 'Preview expired. Render the edition again.'})
        payload = page.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; font-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'self'")
        if download:
            self.send_header('Content-Disposition', 'attachment; filename="kosika-knowledge.html"')
        self.end_headers()
        self.wfile.write(payload)

    def knowledge_post(self):
        if not RENDER_SLOTS.acquire(blocking=False):
            return self.j(429, {'error': 'Two renders are already running. Try again shortly.'})
        try:
            size = int(self.headers.get('Content-Length') or 0)
            if not 0 < size <= LIMIT:
                return self.j(413, {'error': 'Request is empty or too large.'})
            req = json.loads(self.rfile.read(size))
            with tempfile.TemporaryDirectory(prefix='kosika-knowledge-') as tmp:
                result = render_knowledge(req, Path(tmp), self.server.engine)
            key = secrets.token_hex(12)
            with LOCK:
                KNOWLEDGE_PAGES[key] = result['html']
                while len(KNOWLEDGE_PAGES) > 12:
                    KNOWLEDGE_PAGES.popitem(last=False)
            self.j(200, {'preview': f'/out/knowledge/{key}', 'mode': result['mode'], 'count': result['topic_count']})
        except (ValueError, UnicodeError) as exc:
            self.j(400, {'error': str(exc)})
        except (OSError, subprocess.SubprocessError):
            self.j(500, {'error': 'The local Kosika engine could not render this edition.'})
        finally:
            RENDER_SLOTS.release()

    def do_GET(self):
        path, _, query = self.path.partition('?')
        if path in KNOWLEDGE_STATIC:
            name, kind = KNOWLEDGE_STATIC[path]
            return self.emit(200, (HERE/'static'/name).read_bytes(), kind+'; charset=utf-8')
        if path.startswith('/out/knowledge/') and TOKEN.fullmatch(path.removeprefix('/out/knowledge/')):
            return self.knowledge_file(path.removeprefix('/out/knowledge/'), query=='download=1')
        if path in STATIC:
            name, kind = STATIC[path]
            return self.emit(200, (HERE / 'static' / name).read_bytes(), kind + '; charset=utf-8')
        if path == '/api/nexus-recap':
            if self.headers.get('Host') not in (f'localhost:{self.server.server_port}', f'127.0.0.1:{self.server.server_port}'):
                return self.j(403, {'error':'Use the local editor address.'})
            return self.j(200, nexus_activity.recap())
        if path == '/api/health':
            return self.j(200, {'status': 'ok', 'engine': 'native' if self.server.engine else 'python', 'canvas': 'poster-canvas/0.1'})
        bits = path.strip('/').split('/')
        if len(bits) == 3 and bits[0] == 'out' and TOKEN.fullmatch(bits[1]) and (bits[2] in ARTIFACTS or bits[2] == BELL_ARTIFACT):
            with LOCK:
                entry = RUNS.get(bits[1])
            name = bits[2]
            if entry and name in entry[1]:
                if name == BELL_ARTIFACT:
                    return self.emit(200, entry[1][name], 'image/svg+xml', bell_preview=True)
                return self.emit(200, entry[1][name], ARTIFACTS[name], name if query == 'download=1' else None)
            return self.j(404, {'error': 'This render is no longer in this session. Render again.'})
        return self.j(404, {'error': 'Not found'})

    def do_POST(self):
        expected = {f'http://localhost:{self.server.server_port}', f'http://127.0.0.1:{self.server.server_port}'}
        origin = self.headers.get('Origin')
        host = self.headers.get('Host', '')
        if f'http://{host}' not in expected or (origin and origin not in expected):
            return self.j(403, {'error': 'Use the local editor address.'})
        if self.path == '/api/nexus-recap/clear':
            if self.headers.get_content_type() != 'application/json' or self.headers.get('Content-Length') != '2' or self.rfile.read(2) != b'{}':
                return self.j(400, {'error':'Expected an empty JSON object.'})
            cleared = nexus_activity.clear()
            return self.j(200 if cleared else 503, {'cleared':cleared, 'error':None if cleared else 'The device recap could not be cleared.'})
        if self.path == '/api/knowledge-house' and self.headers.get_content_type() == 'application/json':
            return self.knowledge_post()
        if self.headers.get_content_type() != 'application/json':
            return self.j(415, {'error': 'Expected application/json'})
        if self.path not in {'/api/render', '/api/lighting', '/api/edit', '/api/geometry', '/api/scene-style', '/api/parallax', '/api/scene-asset', '/api/scene-compose', '/api/environment', '/api/epic-study', '/api/rain-portrait', '/api/ira-archive', '/api/ira-archive-sequence', '/api/ira-archive-motion', '/api/ira-archive-walk', '/api/anime-colour', '/api/psycho-prison-greeting', '/api/psycho-cel-faces', '/api/psycho-cel-turn', '/api/psycho-prison-notice', '/api/psycho-prison-threshold-depth', '/api/designs-print-press', '/api/designs-figure-study', '/api/upholstery-study', '/api/psycho-prison-stage', '/api/lantern-landing', '/api/slipstream', '/api/aftertram', '/api/witness-portrait', '/api/body-construction', '/api/wayfinder-turn', '/api/nexus', '/api/windward-poster', '/api/windward-light'}:
            return self.j(404, {'error': 'Not found'})
        if not RENDER_SLOTS.acquire(blocking=False):
            return self.j(429, {'error': 'Two renders are already running. Try again shortly.'})
        try:
            size = int(self.headers.get('Content-Length') or 0)
            if not 0 < size <= LIMIT:
                return self.j(413, {'error': 'Request is empty or too large'})
            req = json.loads(self.rfile.read(size))
            if not isinstance(req, dict):
                raise ValueError('Expected a JSON object')
            start = perf_counter()
            with tempfile.TemporaryDirectory(prefix='kosika-editor-') as name:
                folder = Path(name)
                if self.path == '/api/epic-study':
                    study = req.get('study')
                    result = (anime_shot if study in ANIME else lantern_study if study == 'lantern' else epic_study)(req, folder, self.server.engine)
                elif self.path in {'/api/psycho-cel-faces', '/api/psycho-cel-turn'}:
                    turn = self.path == '/api/psycho-cel-turn'
                    fields = {'character'} if turn else {'character', 'guides'}
                    if (set(req) != fields or req['character'] not in ('adam', 'vincent') or
                            (not turn and type(req['guides']) is not bool)):
                        raise ValueError('Choose Adam or Vincent and use a boolean for sheet guides')
                    path = folder / 'cel-faces.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cli = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cli, 'run', str(HERE/'psycho_cel_faces.kos'),
                        '--workflow', 'psycho_cel_turn' if turn else 'psycho_cel_faces', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('character') != req['character'] or not result.get('frames' if turn else 'svg'):
                        raise ValueError('No drawing was returned for this character')
                elif self.path == '/api/designs-figure-study':
                    if (set(req) != {'scene', 'load', 'guides'} or req['scene'] not in ('breakwater', 'switchyard')
                            or type(req['load']) not in (int, float) or not 0 <= req['load'] <= 1
                            or type(req['guides']) is not bool):
                        raise ValueError('Choose a figure study, load 0–1 and a boolean for guides')
                    path = folder / 'figure-study.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cli = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cli, 'run', str(HERE/'designs_figure_study.kos'),
                        '--workflow', 'designs_figure_study', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path == '/api/designs-print-press':
                    if (set(req) != {'scene', 'seed', 'strength'} or req['scene'] not in ('breakwater', 'switchyard')
                        or type(req['seed']) is not int or not 0 <= req['seed'] <= 999
                        or type(req['strength']) not in (int, float) or not 0 <= req['strength'] <= 1):
                        raise ValueError('Choose a print study, seed 0–999 and ink strength 0–1')
                    path = folder / 'print.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cli = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cli, 'run', str(HERE/'designs_print_press.kos'),
                        '--workflow', 'designs_print_press', '--input', str(path), '--json', '--max-function-calls', '200000'],
                        cwd=folder, timeout=60, encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path == '/api/psycho-prison-threshold-depth':
                    if req != {'shot': 'threshold'}:
                        raise ValueError('The depth comparison is for Threshold only')
                    path = folder / 'threshold-depth.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cli = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cli, 'run', str(HERE/'psycho_prison_cel.kos'),
                        '--workflow', 'psycho_prison_threshold_depth', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('shot') != 'threshold' or len(result.get('frames', [])) != 40:
                        raise ValueError('No depth comparison was returned')
                elif self.path == '/api/psycho-prison-notice':
                    if req != {'shot': 'recognition'}:
                        raise ValueError('The acting preview is for Recognition only')
                    path = folder / 'notice.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cli = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cli, 'run', str(HERE/'psycho_prison_cel.kos'),
                        '--workflow', 'psycho_prison_notice', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('shot') != 'recognition' or not result.get('frames'):
                        raise ValueError('No acting preview was returned')
                elif self.path == '/api/psycho-prison-greeting':
                    if set(req) not in ({'shot'}, {'shot', 'characters'}, {'shot', 'finish'}) or not isinstance(req['shot'], str) or req['shot'] not in {'threshold', 'recognition', 'welcome', 'reverse'}:
                        raise ValueError('Choose a listed prison greeting frame')
                    characters = req.get('characters', 'original')
                    if not isinstance(characters, str) or characters not in {'original', 'finish'}:
                        raise ValueError('Choose a listed character finish')
                    workflow = 'psycho_prison_finish' if 'characters' in req else 'psycho_prison_greeting'
                    if 'finish' in req:
                        if not isinstance(req['finish'], str) or req['finish'] not in {'flat', 'painterly', 'study', 'detail', 'cel'}:
                            raise ValueError('Choose a listed scene finish')
                        workflow = 'psycho_prison_paint'
                    path = folder / 'prison.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'psycho_prison_greeting.kos'),
                        '--workflow', workflow, '--input', str(path), '--json'],
                        cwd=folder, timeout=60, encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('shot') != req['shot'] or not result.get('svg'):
                        raise ValueError('No frame was returned for this shot')
                elif self.path == '/api/anime-colour':
                    options = {'style': {'lantern', 'moon', 'rose', 'verdigris', 'peach'}, 'study': {'courier', 'harbour'},
                               'mode': {'flat', 'cel', 'blend'}, 'skin': {'skin', 'skin-brown', 'skin-deep'}}
                    workflow = 'anime_colour_study'
                    if any(k in req for k in ('hair', 'element', 'effect')):
                        options.update(hair={'classic', 'sweep', 'bob'}, element={'none', 'sign', 'ticket'},
                                       effect={'off', 'rain', 'bloom', 'embers'})
                        workflow = 'anime_colour_finish'
                    if set(req) != set(options) or any(not isinstance(req[k], str) or req[k] not in v for k, v in options.items()):
                        raise ValueError('Choose listed options for the anime style study')
                    path = folder / 'colour.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'anime_colour_study.kos'),
                        '--workflow', workflow, '--input', str(path), '--json', '--max-function-calls', '150000'],
                        cwd=folder, timeout=60, encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if not result.get('svg'):
                        raise ValueError('No artwork was returned for this look')
                elif self.path in {'/api/rain-portrait', '/api/ira-archive', '/api/ira-archive-sequence', '/api/ira-archive-motion', '/api/ira-archive-walk'}:
                    if req != {'study': 'ira'}:
                        raise ValueError('Choose the Ira portrait study')
                    workflow = {'/api/ira-archive': 'ira_night_archive', '/api/ira-archive-sequence': 'ira_archive_sequence', '/api/ira-archive-motion': 'ira_archive_motion', '/api/ira-archive-walk': 'ira_archive_walk'}.get(self.path, 'rain_archive_portrait')
                    source = 'ira_night_archive' if workflow in {'ira_archive_sequence', 'ira_archive_motion', 'ira_archive_walk'} else workflow
                    path = folder / 'portrait.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/(source+'.kos')),
                        '--workflow', workflow, '--input', str(path), '--json'],
                        cwd=folder, timeout=20, encoding='utf8', env={**os.environ,'PYTHONPATH':str(HERE.parent.parent.parent)}))
                elif self.path == '/api/parallax':
                    result = parallax_scene(req, folder, self.server.engine)
                elif self.path == '/api/witness-portrait':
                    if req != {'shot': 'witness'}:
                        raise ValueError('Choose the Witness portrait.')
                    path = folder / 'witness.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'witness_portrait.kos'),
                        '--workflow', 'witness_portrait', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path == '/api/body-construction':
                    if req != {'shot': 'wayfinder'}:
                        raise ValueError('Choose the Wayfinder study.')
                    path = folder / 'body.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'body_construction.kos'),
                        '--workflow', 'body_construction', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path == '/api/nexus':
                    result = run_nexus(req, folder, self.server.engine)
                    nexus_activity.remember(req, result, 'Workbench')
                elif self.path == '/api/wayfinder-turn':
                    if req != {'shot': 'wayfinder-turn'}:
                        raise ValueError('Choose the Wayfinder turn study.')
                    path = folder / 'turn.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'wayfinder_turn.kos'),
                        '--workflow', 'wayfinder_turn', '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path in {'/api/slipstream', '/api/aftertram'}:
                    name = 'aftertram' if self.path == '/api/aftertram' else 'slipstream'
                    key = 'aftertram' if name == 'aftertram' else 'courier'
                    if req != {'shot': key}:
                        raise ValueError('Choose the matching city study.')
                    path = folder / (name + '.json')
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/(name+'.kos')),
                        '--workflow', name, '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path in {'/api/windward-poster', '/api/windward-light'}:
                    supported = ({'shot': 'windward'}, {'shot': 'ember'}) if self.path == '/api/windward-poster' else ({'shot': 'windward'},)
                    if req not in supported:
                        raise ValueError('Choose Windward or Ember Gate for the poster plan.')
                    workflow = 'windward_light' if self.path == '/api/windward-light' else 'windward_poster'
                    path = folder / 'windward.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf-8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/(workflow+'.kos')),
                        '--workflow', workflow, '--input', str(path), '--json'], cwd=folder, timeout=60,
                        encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path == '/api/lantern-landing':
                    if req != {'shot': 'landing'}:
                        raise ValueError('Choose the Lantern Landing scene.')
                    path = folder / 'landing.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'lantern_landing.kos'), '--workflow',
                        'lantern_landing', '--input', str(path), '--json', '--max-function-calls', '250000'], cwd=folder, timeout=22, encoding='utf8',
                        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('shot') != 'landing' or not result.get('parts'):
                        raise ValueError('No Lantern Landing geometry was returned.')
                elif self.path == '/api/psycho-prison-stage':
                    if req != {'shot': 'recognition'}:
                        raise ValueError('Choose the Recognition scene.')
                    path = folder / 'prison-stage.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'psycho_prison_stage.kos'), '--workflow',
                        'psycho_prison_stage', '--input', str(path), '--json'], cwd=folder, timeout=60, encoding='utf8',
                        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                    if result.get('shot') != 'recognition' or not result.get('svg') or not result.get('values'):
                        raise ValueError('No Recognition plate was returned.')
                elif self.path == '/api/upholstery-study':
                    if set(req) != {'palette'} or req['palette'] not in ('moss', 'lake'):
                        raise ValueError('Use the moss or lake palette.')
                    path = folder / 'upholstery.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    result = json.loads(subprocess.check_output([*cmd, 'run', str(HERE/'upholstery_study.kos'), '--workflow',
                        'upholstery_study', '--input', str(path), '--json', '--max-function-calls', '250000'], cwd=folder,
                        timeout=25, encoding='utf8', env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}))
                elif self.path in {'/api/scene-asset', '/api/scene-compose'}:
                    result = scene_catalog(req, folder, self.server.engine, self.path.endswith('compose'))
                elif self.path in {'/api/geometry', '/api/scene-style', '/api/environment', '/api/epic-study'}:
                    workflow = {'/api/geometry':'geometry','/api/scene-style':'scene_style','/api/environment':'environment'}[self.path]
                    if workflow == 'geometry' and (set(req) != {'elbow', 'wrist'} or any(type(req[k]) not in (int, float) for k in req)):
                        raise ValueError('Provide elbow and wrist angles')
                    if workflow == 'geometry' and not (0 <= req['elbow'] <= 145 and -60 <= req['wrist'] <= 60):
                        raise ValueError('Elbow must be 0–145°, wrist -60–60°')
                    if workflow == 'scene_style':
                        limits = {'azimuth':360, 'elevation':90, 'key':1, 'fill':1, 'rim':1, 'bounce':1}
                        if set(req) != {'palette', *limits} or req['palette'] not in ('tide', 'ember', 'garden') or any(
                            type(req[k]) not in (int,float) or not 0 <= req[k] <= hi for k,hi in limits.items()
                        ):
                            raise ValueError('Use Tide, Ember or Garden with valid light angles and gains')
                    if workflow == 'environment' and (set(req) != {'preset','palette','fog'} or
                        req['preset'] not in ('studio','dusk','outdoor') or req['palette'] not in ('tide','ember','garden') or
                        type(req['fog']) not in (int,float) or not 0 <= req['fog'] <= 1):
                        raise ValueError('Use Studio, Outdoor or Dusk, a named palette and fog from 0 to 1')
                    path = folder / 'input.json'
                    path.write_text(json.dumps({'a': req}), encoding='utf8')
                    cmd = [str(self.server.engine)] if self.server.engine else [sys.executable, '-m', 'kosika.cli']
                    raw = subprocess.check_output([*cmd, 'run', str(HERE/(workflow+'.kos')), '--workflow', workflow,
                        '--input', str(path), '--json', '--max-function-calls', '100000'], cwd=folder, timeout=30,
                        env={**os.environ, 'PYTHONPATH': str(HERE.parent.parent.parent)}, encoding='utf8')
                    result = json.loads(raw)
                elif self.path in {'/api/render', '/api/lighting'}:
                    fn = render if self.path == '/api/render' else render_lighting
                    result = fn(req, folder, self.server.engine)
                    if result['status'] == 'rendered':
                        result['id'] = put(folder)
                else:
                    original_id = req.get('id')
                    if not isinstance(original_id, str) or not TOKEN.fullmatch(original_id):
                        raise ValueError('Render a poster first')
                    with LOCK:
                        entry = RUNS.get(original_id)
                    if not entry:
                        return self.j(409, {'error': 'Source render expired. Render again.'})
                    src = folder / 'edited.svg'
                    src.write_bytes(adjusted_svg(entry[0], req.get('edits')))
                    result = {'status': 'rendered', 'files': export(src, folder)}
                    result['id'] = put(folder, entry[0])
            result['elapsed_ms'] = round((perf_counter() - start) * 1000)
            self.j(200, result)
        except (ValueError, UnicodeError) as exc:
            self.j(400, {'error': str(exc)})
        except Exception as exc:
            print(f'Render failed: {type(exc).__name__}: {exc}', file=sys.stderr)
            self.j(500, {'error': 'Local render failed. Check the server terminal and the README dependencies.'})
        finally:
            RENDER_SLOTS.release()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--engine', type=Path)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.engine = args.engine.resolve() if args.engine else None
        print(f'Kosika Software: http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()
