"""Local API integration test: python examples/ink_quality/editor/test_editor.py.

Uses the real Python Kosika engine and the editor's export dependencies.
"""
import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer

from serve import Handler


class EditorTest(unittest.TestCase):
    def test_gallery_at_root_and_legacy_assets_gone(self):
        retired = ('/index.html', '/app.css', '/app.js', '/portrait-face.js',
                   '/anime-colour.js', '/bell-player.js', '/figure-study.js',
                   '/ira-archive.js', '/ira-feet.js', '/ira-hand.js', '/ira-motion.js',
                   '/parallax.js', '/portrait.js', '/print-press.js', '/prison-greeting.js',
                   '/psycho-cel.js', '/scene.js')
        for engine in [None] + ([os.environ['KOSIKA_TEST_ENGINE']] if 'KOSIKA_TEST_ENGINE' in os.environ else []):
            with self.subTest(engine=engine), ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
                server.engine = engine
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f'http://127.0.0.1:{server.server_port}'

                def get(path):
                    with urllib.request.urlopen(base + path, timeout=8) as result:
                        return result.read()

                try:
                    root = get('/')
                    self.assertEqual(root, get('/gallery'))
                    self.assertIn(b'id="gallery"', root)
                    self.assertIn(b'id="project"', root)
                    self.assertIn(b'id="stage"', root)
                    self.assertNotIn(b'Existing labs', root)
                    assets = re.findall(rb'(?:<script src|<link rel="stylesheet" href)="(/[^"]+)"', root)
                    self.assertIn(b'/windward-render.js', assets)
                    for asset in assets:
                        self.assertTrue(get(asset.decode()))
                    for path in retired:
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            get(path)
                        self.assertEqual(error.exception.code, 404)
                    self.assertIn(b'Knowledge workbench', get('/knowledge'))
                    req = urllib.request.Request(base + '/api/windward-poster', data=b'{"shot":"windward"}',
                                                 headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(req, timeout=15) as result:
                        poster = json.load(result)
                    self.assertEqual(len(poster['frames']), 40)
                    self.assertEqual(len(poster['frames'][19]['cards']), 5)
                    ember_req = urllib.request.Request(base + '/api/windward-poster', data=b'{"shot":"ember"}',
                                                       headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(ember_req, timeout=15) as result:
                        ember = json.load(result)
                    self.assertEqual(ember['shot'], 'ember')
                    self.assertEqual(len(ember['frames']), 40)
                    self.assertEqual(len(ember['specks']), 420)
                    self.assertNotEqual(ember['frames'][-1]['cards'], poster['frames'][-1]['cards'])
                    slip_req = urllib.request.Request(base + '/api/slipstream', data=b'{"shot":"courier"}',
                                                      headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(slip_req, timeout=15) as result:
                        slip = json.load(result)
                    self.assertEqual(slip['shot'], 'courier')
                    self.assertEqual(len(slip['frames']), 40)
                    self.assertEqual(len(slip['frames'][19]['cards']), 6)
                    self.assertEqual(len(slip['towers']), 180)
                    self.assertEqual(len(slip['ink']), 520)
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        urllib.request.urlopen(urllib.request.Request(base + '/api/slipstream', data=b'{"shot":"unknown"}',
                            headers={'Content-Type': 'application/json'}), timeout=15)
                    self.assertEqual(error.exception.code, 400)
                    tram_req = urllib.request.Request(base + '/api/aftertram', data=b'{"shot":"aftertram"}',
                                                      headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(tram_req, timeout=15) as result:
                        tram = json.load(result)
                    self.assertEqual(tram['shot'], 'aftertram')
                    self.assertEqual(len(tram['frames'][19]['cards']), 6)
                    self.assertEqual(len(tram['towers']), 84)
                    self.assertEqual(len(tram['ink']), 360)
                    self.assertEqual(len(tram['rain']), 294)
                    self.assertGreater(tram['frames'][39]['cards'][-1]['x'], 0)
                    self.assertLess(slip['frames'][39]['cards'][-1]['x'], 0)
                    witness_req = urllib.request.Request(base + '/api/witness-portrait', data=b'{"shot":"witness"}',
                                                          headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(witness_req, timeout=15) as result:
                        witness = json.load(result)
                    self.assertEqual(witness['shot'], 'witness')
                    self.assertEqual(len(witness['frames']), 40)
                    self.assertEqual(len(witness['frames'][19]['cards']), 5)
                    self.assertEqual(len(witness['ink']), 360)
                    light_req = urllib.request.Request(base + '/api/windward-light', data=b'{"shot":"windward"}',
                                                       headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(light_req, timeout=15) as result:
                        rig = json.load(result)
                    self.assertEqual([look['key'] for look in rig['looks']], ['copper', 'moon'])
                    self.assertEqual(len(rig['rays']), 73)
                    self.assertGreater(rig['rays'][18]['x'], .999)
                    self.assertLess(rig['rays'][54]['x'], -.999)
                    self.assertGreater(rig['penumbra'][-1]['blur'], rig['penumbra'][0]['blur'])
                finally:
                    server.shutdown()
                    thread.join(4)

    def test_render_edit_and_export(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            server.engine = None
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'

            def post(path, value):
                request = urllib.request.Request(base + path, data=json.dumps(value).encode(),
                                                 headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(request, timeout=8) as result:
                    return json.load(result)

            def get_result(key, filename):
                with urllib.request.urlopen(f'{base}/out/{key}/{filename}', timeout=8) as result:
                    return result.read()

            try:
                self.assertEqual(json.loads(urllib.request.urlopen(base + '/api/health', timeout=8).read())['engine'], 'python')
                req = {'premise': 'A gardener opens a hopeful square greenhouse with a translator. | The Glass Orchard', 'seed': 4}
                first = post('/api/render', req)
                self.assertEqual(first['status'], 'rendered')
                self.assertEqual(first['files']['phone']['size'], '320x320')
                svg = get_result(first['id'], 'editable.svg')
                self.assertEqual([x.get('id') for x in ET.fromstring(svg)], ['background', 'lead', 'support', 'lettering'])
                edit = post('/api/edit', {'id': first['id'], 'edits': {'lettering': {'y': 17, 'color': '#efcf75'}, 'support': {'visible': False}}})
                self.assertNotEqual(first['id'], edit['id'])
                changed = get_result(edit['id'], 'editable.svg')
                self.assertIn(b'translate(0 17)', changed)
                self.assertIn(b'#efcf75', changed)
                self.assertIn(b'display="none"', changed)
                self.assertEqual(get_result(first['id'], 'editable.svg'), svg)
                self.assertNotEqual(get_result(edit['id'], 'phone.png'), get_result(first['id'], 'phone.png'))
                blocked = post('/api/render', {'premise': 'A diver waits with a guide on a quiet square vertical poster. | Tide', 'seed': 8})
                self.assertEqual(blocked['status'], 'needs_input')
                self.assertNotIn('id', blocked)
                with self.assertRaises(urllib.error.HTTPError) as err:
                    post('/api/edit', {'id': first['id'], 'edits': {'lettering': {'opacity': 101}}})
                self.assertEqual(err.exception.code, 400)
            finally:
                server.shutdown()
                thread.join(4)


    def test_painterly_study_api_matches_engines(self):
        results = []
        for engine in [None] + ([os.environ['KOSIKA_TEST_ENGINE']] if 'KOSIKA_TEST_ENGINE' in os.environ else []):
            with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
                server.engine = engine
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f'http://127.0.0.1:{server.server_port}'
                def post(path, value):
                    req = urllib.request.Request(base + path, data=json.dumps(value).encode(),
                                                 headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(req, timeout=15) as result:
                        return json.load(result)
                def artifact(result, filename):
                    with urllib.request.urlopen(f"{base}/out/{result['id']}/{filename}", timeout=5) as file:
                        return file.read()
                try:
                    req = {'seed': 23, 'palette': 'dawn', 'painted': True, 'depth': True}
                    study = post('/api/epic-study', req)
                    control = post('/api/epic-study', {**req, 'painted': False})
                    variant = post('/api/epic-study', {**req, 'seed': 61, 'palette': 'neon', 'depth': False})
                    self.assertEqual(study['files']['phone']['size'], '320x427')
                    self.assertEqual([x['figures'] for x in [study, control, variant]], [288, 288, 0])
                    self.assertIn(b'face-glaze', artifact(study, 'editable.svg'))
                    self.assertNotIn(b'face-glaze', artifact(control, 'editable.svg'))
                    edit = post('/api/edit', {'id': study['id'], 'edits': {'lead': {'x': 20}}})
                    self.assertIn(b'translate(20 0)', artifact(edit, 'editable.svg'))
                    with self.assertRaises(urllib.error.HTTPError) as err:
                        post('/api/epic-study', {**req, 'seed': True})
                    self.assertEqual(err.exception.code, 400)
                    salt_req = {'study':'lantern', 'seed':61, 'painted':True, 'strength':0.92, 'refined':True}
                    lantern = post('/api/epic-study', salt_req)
                    no_lamp = post('/api/epic-study', {**salt_req, 'strength':0})
                    self.assertEqual(lantern['files']['phone']['size'], '320x411')
                    self.assertEqual(lantern['brief']['title'], 'Salt Lantern')
                    self.assertIn(b'water-reflection', artifact(lantern, 'editable.svg'))
                    self.assertNotEqual(artifact(lantern, 'phone.png'), artifact(no_lamp, 'phone.png'))
                    moved = post('/api/edit', {'id': lantern['id'], 'edits': {'lead': {'x': 20, 'y': 12, 'opacity': 70}}})
                    nodes = {n.get('id'): n for n in ET.fromstring(artifact(moved, 'editable.svg')).iter()}
                    self.assertEqual(nodes['lamp-halo-anchor'].get('transform'), 'translate(20 12)')
                    self.assertEqual(nodes['lamp-surface-anchor'].get('transform'), 'translate(20 0)')
                    self.assertEqual(nodes['lamp-surface-anchor'].get('opacity'), '0.7')
                    self.assertIn(nodes['held-lamp'], list(nodes['lead']))
                    with self.assertRaises(urllib.error.HTTPError) as err:
                        post('/api/epic-study', {**salt_req, 'strength':1.5})
                    self.assertEqual(err.exception.code, 400)
                    results.append([artifact(result, f) for result in [study, control, variant, edit, lantern, no_lamp, moved]
                                    for f in ['editable.svg', 'full.png', 'phone.png', 'manifest.json']])
                finally:
                    server.shutdown()
                    thread.join(4)
        for result in results[1:]:
            self.assertEqual(results[0], result)


if __name__ == '__main__':
    unittest.main()
