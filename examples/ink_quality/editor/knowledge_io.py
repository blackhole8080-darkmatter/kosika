"""HTML output for the workbench and offline digest. Content is supplied, never fetched."""
import argparse
import base64
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def fields(row, keys, label):
    if type(row) is not dict or set(row) != set(keys.split()):
        raise ValueError(f'{label} needs exactly: {keys}.')


def validate(req):
    fields(req, 'mode title intro topics', 'An edition')
    if type(req['topics']) is not list or len(req['topics']) > 5:
        raise ValueError('Provide a list of at most five topics.')
    for i, topic in enumerate(req['topics'], 1):
        fields(topic, 'field title what why how visual example sources', f'Topic {i}')
        visual = topic['visual']
        fields(visual, 'kind title caption nodes', f'Topic {i} visual')
        if type(visual['nodes']) is not list or not 2 <= len(visual['nodes']) <= 4:
            raise ValueError(f'Topic {i}: add two to four visual entries.')
        for node in visual['nodes']:
            fields(node, 'label note value', f'Topic {i} visual entry')
            if type(node['value']) not in (int, float) or not 0 <= node['value'] <= 100:
                raise ValueError(f'Topic {i}: give the visual entry a numeric value from 0 to 100 for bars, or 0 for other layouts.')
        if type(topic['sources']) is not list or not 1 <= len(topic['sources']) <= 3:
            raise ValueError(f'Topic {i}: add one to three sources.')
        for source in topic['sources']:
            fields(source, 'label url', f'Topic {i} source')
            u = source['url']
            if type(u) is not str or not u.startswith('https://') or any(c.isspace() or ord(c)<32 for c in u) or '\\' in u:
                raise ValueError(f'Topic {i}: source links must use HTTPS.')
            parts = urlsplit(u)
            if not parts.hostname or parts.username or parts.password:
                raise ValueError(f'Topic {i}: source links need a host and must not include login information.')


def render_knowledge(req, folder, engine=None):
    validate(req)
    inp = folder/'knowledge.json'
    inp.write_text(json.dumps({'a': req}, allow_nan=False, ensure_ascii=False), encoding='utf-8')
    cli = [str(engine)] if engine else [sys.executable, '-m', 'kosika.cli']
    p = subprocess.run([*cli, 'run', str(HERE/'knowledge_house.kos'), '--workflow', 'knowledge_house', '--input', str(inp), '--json'],
                       cwd=folder, timeout=15, encoding='utf-8', capture_output=True, env={**os.environ, 'PYTHONPATH': str(REPO)})
    if p.returncode:
        raise ValueError('Check that the title, prose, notes and sources are plain text and all input fields match the template. The Kosika engine must include knowledge_house.kos.')
    d = json.loads(p.stdout)
    if not d.get('ok'):
        raise ValueError(' '.join(d.get('errors', [])) or 'Kosika did not render the issue.')
    page = d.get('html', '')
    font_mark = '/*KOSIKA_FONT*/'
    if not page.startswith('<!doctype html>') or not page.endswith('</html>') or page.count(font_mark) < 1:
        raise ValueError('Kosika did not return a complete page.')
    fontpath = REPO/'kosika/app_assets/fonts'
    font = base64.b64encode((fontpath/'Figtree.ttf').read_bytes()).decode('ascii')
    terms = html.escape((fontpath/'Figtree-OFL.txt').read_text(encoding='utf-8'))
    embedded = "@font-face{font-family:Figtree;src:url(data:font/ttf;base64," + font + ") format('truetype');font-weight:300 900;font-display:swap;}"
    # Embed the repository's licensed typeface, with its notices, so a saved HTML file works offline.
    d['html'] = page.replace(font_mark, embedded, 1).removesuffix('</body></html>') + "<template id='figtree-ofl'><pre>" + terms + '</pre></template></body></html>'
    return d


def main():
    ap = argparse.ArgumentParser(description='Render a standalone Kosika knowledge page from a plain JSON edition.')
    ap.add_argument('source', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--engine', type=Path, help='Path to the native Kosika binary. Defaults to the Python engine.')
    args = ap.parse_args()
    try:
        req = json.loads(args.source.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory(prefix='kosika-knowledge-') as tmp:
            d = render_knowledge(req, Path(tmp), args.engine.resolve() if args.engine else None)
        args.output.write_text(d['html'], encoding='utf-8')
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        ap.exit(2, f'Could not render the knowledge page: {exc}\n')


if __name__ == '__main__':
    main()
