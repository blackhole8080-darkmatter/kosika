// Kosika anatomy: make the live 3D page, and pictures of it.
//
//   node software/anatomy.mjs [out.html] [--json scene.json] [--shots dir]
//
// Kosika builds the scene (examples/bio3d/anatomy.kos): every mesh of the
// assembled person, the organs as assembled and as corrected by
// std/bio3d_anatomy.kos, and both judges' findings. This script only puts that
// scene into software/anatomy.html, so the page works on its own with no
// server, and with --shots it opens the page in a browser and saves a picture
// of each preset view. Needs KOSIKA_NATIVE (or kosika-native on PATH) unless
// --json is given, and Playwright for --shots.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const out = args[0] && !args[0].startsWith('--') ? args[0] : 'anatomy-live.html';

let json = opt('--json');
let text;
if (json) text = readFileSync(json, 'utf8');
else {
  const exe = process.env.KOSIKA_NATIVE || 'kosika-native';
  text = execFileSync(exe, ['run', join(root, 'examples/bio3d/anatomy.kos'), '--json', '--max-function-calls', '1000000'],
    { maxBuffer: 1 << 28, encoding: 'utf8' });
}
const scene = JSON.parse(text);
if (!Array.isArray(scene.pieces) || !scene.pieces.length) throw new Error('no pieces in the scene');
const page = readFileSync(join(here, 'anatomy.html'), 'utf8')
  .replace('<script id="anatomy" type="application/json"></script>',
    () => `<script id="anatomy" type="application/json">${JSON.stringify(scene).replace(/</g, '\\u003c')}</script>`);
writeFileSync(out, page);
console.log(`${out}: ${scene.pieces.length} parts, ${scene.before.length} problems as assembled, ${scene.after.length} after Kosika's checks`);

const shots = opt('--shots');
if (shots) {
  mkdirSync(shots, { recursive: true });
  const { chromium } = createRequire(import.meta.url)('playwright');
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
  await p.goto('file://' + resolve(out));
  await p.waitForFunction(() => window.ANA && window.ANA.ready, null, { timeout: 120000 });
  const list = [
    ['front', { view: 'front', skin: 'solid', labels: false, version: 'after' }],
    ['glass', { view: 'front', skin: 'ghost', labels: true, version: 'after' }],
    ['torso-before', { view: 'torso', skin: 'off', muscle: false, bone: true, labels: true, version: 'before' }],
    ['torso-after', { view: 'torso', skin: 'off', muscle: false, bone: true, labels: true, version: 'after' }],
    ['side', { view: 'side', skin: 'ghost', labels: false, version: 'after' }],
    ['three', { view: 'three', skin: 'off', muscle: true, bone: true, labels: false, version: 'after' }],
  ];
  await p.addStyleTag({ content: '#panel,#toggle,#notes{display:none!important}' });
  for (const [name, o] of list) {
    const url = await p.evaluate(o => { window.ANA.set(o); return window.ANA.png(); }, o);
    writeFileSync(join(shots, name + '.png'), Buffer.from(url.split(',')[1], 'base64'));
    console.log('  ' + join(shots, name + '.png'));
  }
  await b.close();
}
