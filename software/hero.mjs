// Kosika hero shot: one face from words, with anime effects behind and in
// front of it, drawn as one frame.
//
//   node software/hero.mjs [out.png] [--check]
//
// Kosika builds the face (std/face_planes.kos) and both effect layers
// (std/anime_fx.kos, workflow afx_layer) and checks them; this script only
// paints: the backdrop, the back layer, the figure, then the front layer.
// Needs KOSIKA_NATIVE (or kosika-native on PATH) and Playwright.
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const args = process.argv.slice(2);
const check = args.includes('--check');
const out = args.find(a => a.endsWith('.png')) || join(root, 'hero.png');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-hero-'));
const W = 1600, H = 900;

function run(mod, workflow, input) {
  const f = join(work, workflow + '.json');
  writeFileSync(f, JSON.stringify(input));
  return JSON.parse(execFileSync(kos, ['run', join(root, mod), '--workflow', workflow, '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
}
const el = (kind, x, y, size, angle, hue, t0, t1) => ({ kind, x, y, size, angle, hue, t0, t1 });

// The shot: Veer, three-quarter, at dusk. Behind him a hot glow, a ring and
// embers; in front a water ribbon sweeping past and a blade-light slash.
const face = run('kosika/std/face_planes.kos', 'face', { face: { name: 'Veer', words: 'broad warrior, square jaw, heavy brow, high cheekbones, long hair, full beard, thick moustache, brown skin, earrings, necklace', expression: 'resolve', yaw: 25, pitch: -4, light: 'dusk' } });
const cx = 100 * W / H / 2;
const back = run('kosika/std/anime_fx.kos', 'afx_layer', { layer: { width: W, height: H, elements: [
  el('glow', cx + 4, 36, 110, 0, '#ff9a3c', 0, 1.6),
  el('shockwave_ring', cx + 2, 38, 84, 0, '#ffb15c', 0.1, 1.5),
  el('embers', cx - 46, 70, 70, 0, '#ffb347', 0, 1.6),
  el('embers', cx + 50, 52, 60, 0, '#ffb347', 0, 1.6),
] } });
const front = run('kosika/std/anime_fx.kos', 'afx_layer', { layer: { width: W, height: H, elements: [
  el('water_ribbon', 6, 92, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 48, 74, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 100, 90, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 150, 72, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 174, 80, 34, 0, '#3fb8ff', 0, 1.6),
  el('slash', cx + 46, 40, 56, -20, '#8fe6ff', 0.05, 1.5),
  el('sparks', cx + 60, 62, 46, 0, '#ffd27a', 0.1, 1.4),
] } });

const problems = [...face.problems, ...back.problems, ...front.problems];
if (problems.length) { console.error('Kosika found problems:\n  ' + problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
// each effect layer, stopped at the moment of the shot, as a see-through picture
const T = 0.75;
async function still(svg) {
  await page.setContent(`<body style="margin:0;background:transparent">${svg}</body>`);
  await page.evaluate((t) => { const s = document.querySelector('svg'); s.pauseAnimations(); s.setCurrentTime(t); }, T);
  await page.waitForTimeout(100);
  return 'data:image/png;base64,' + (await page.screenshot({ omitBackground: true })).toString('base64');
}
const backPng = await still(back.svg), frontPng = await still(front.svg);
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'face.js'), 'utf8')}</script></body>`);
const result = await page.evaluate(async ({ spec, backPng, frontPng, W, H }) => {
  const load = (src) => new Promise((ok, bad) => { const im = new Image(); im.onload = () => ok(im); im.onerror = bad; im.src = src; });
  const [b, f] = await Promise.all([load(backPng), load(frontPng)]);
  const ctx = document.getElementById('c').getContext('2d');
  KosikaFace.draw(ctx, spec, { x: 0, y: 0, w: W, h: H }, { under: (c) => { c.globalCompositeOperation = 'screen'; c.drawImage(b, 0, 0, W, H); } });
  ctx.drawImage(f, 0, 0, W, H);
  // how much of the frame each layer lights up
  const lit = (im) => { const t = document.createElement('canvas'); t.width = W / 4; t.height = H / 4; const x = t.getContext('2d'); x.drawImage(im, 0, 0, t.width, t.height); const d = x.getImageData(0, 0, t.width, t.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 40) n++; return n / (t.width * t.height); };
  return { png: document.getElementById('c').toDataURL('image/png'), back: lit(b), front: lit(f) };
}, { spec: face, backPng, frontPng, W, H });
await browser.close();

// The checks: each layer shows, and the front layer leaves the face clear.
const fails = [];
if (result.back < 0.03) fails.push(`the back layer covers only ${(result.back * 100).toFixed(1)}% of the frame`);
if (result.front < 0.02) fails.push(`the front layer covers only ${(result.front * 100).toFixed(1)}% of the frame`);
if (result.front > 0.35) fails.push(`the front layer covers ${(result.front * 100).toFixed(1)}% of the frame and hides the figure`);
if (fails.length) { console.error('hero shot problems:\n  ' + fails.join('\n  ')); process.exit(1); }
if (!check) { writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64')); console.log('wrote ' + out); }
console.log(`hero shot ok: back layer ${(result.back * 100).toFixed(1)}%, front layer ${(result.front * 100).toFixed(1)}% of the frame`);
