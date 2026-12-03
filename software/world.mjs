// Kosika Anime World, on its own: paint a world from a few words.
//
//   node software/world.mjs "dusk mountains fort banners" [out.png] [--check]
//
// Kosika decides and checks the world (std/anime_world.kos, workflow aw_world);
// software/world.js paints it. Then this script measures the painting the way
// a background painter would look at it:
//   depth     the air at the horizon must be clearly brighter than the ground
//             near us, or the frame reads flat
//   layers    each layer, measured where it shows, must be darker than the
//             one behind it (aerial perspective survives the painting)
//   sky       the sky must glow: its brightest part well above its darkest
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
const words = args.find(a => !a.startsWith('--') && !a.endsWith('.png')) || 'dusk mountains fort banners';
const out = args.find(a => a.endsWith('.png')) || join(root, 'world.png');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-world-'));
const W = 1600, H = 900;

const f = join(work, 'ask.json');
writeFileSync(f, JSON.stringify({ ask: { words, width: W, height: H, sun_x: 0 } }));
const world = JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std/anime_world.kos'), '--workflow', 'aw_world', '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
if (world.problems.length) { console.error('Kosika found problems:\n  ' + world.problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'world.js'), 'utf8')}</script></body>`);
const result = await page.evaluate(({ world, W, H }) => {
  const ctx = document.getElementById('c').getContext('2d');
  KosikaWorld.paint(ctx, world, W, H);
  const d = ctx.getImageData(0, 0, W, H).data, u = H / 100;
  const lumAt = (x, y) => { const i = (Math.round(y) * W + Math.round(x)) * 4; return 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; };
  // a polygon test, to find where each layer shows (inside it, and inside no layer in front)
  const inside = (p, x, y) => { let c = false; for (let i = 0, n = p.length / 2, j = n - 1; i < n; j = i++) { const xi = p[i * 2], yi = p[i * 2 + 1], xj = p[j * 2], yj = p[j * 2 + 1]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; } return c; };
  const wide = 100 * W / H, layers = world.shapes.filter(s => s.kind !== 'banner' && s.kind !== 'fort');
  const seen = layers.map(() => ({ s: 0, n: 0 }));
  for (let gx = 1; gx < wide; gx += 1.3) for (let gy = 1; gy < 100; gy += 1.3) {
    let top = -1; layers.forEach((s, k) => { if (inside(s.points, gx, gy)) top = k; });
    if (top >= 0) { seen[top].s += lumAt(gx * u, gy * u); seen[top].n++; }
  }
  const band = (y0, y1) => { let s = 0, n = 0; for (let x = 0; x < W; x += 7) for (let y = y0 * u; y < y1 * u; y += 5) { s += lumAt(x, y); n++; } return s / n; };
  let lo = 255, hi = 0; for (let x = 0; x < W; x += 9) for (let y = 0; y < world.horizon * u * 0.9; y += 9) { const l = lumAt(x, y); lo = Math.min(lo, l); hi = Math.max(hi, l); }
  return { png: document.getElementById('c').toDataURL('image/png'), depth: band(world.horizon - 6, world.horizon - 1) - band(95, 99.5), layers: layers.map((s, k) => ({ kind: s.kind, lum: seen[k].n ? seen[k].s / seen[k].n : -1 })), sky: hi - lo };
}, { world, W, H });
await browser.close();

const fails = [];
if (result.depth < 60) fails.push(`the horizon is only ${result.depth.toFixed(0)} of 255 brighter than the ground, so the world reads flat`);
for (let k = 1; k < result.layers.length; k++) {
  const a = result.layers[k - 1], b = result.layers[k];
  if (a.lum >= 0 && b.lum >= 0 && b.lum >= a.lum) fails.push(`as painted, the ${b.kind} (${b.lum.toFixed(0)}) is not darker than the ${a.kind} behind it (${a.lum.toFixed(0)})`);
}
if (result.sky < 90) fails.push(`the sky spans only ${result.sky.toFixed(0)} of 255 from dark to bright, so it does not glow`);
if (fails.length && process.env.KOSIKA_KEEP_FAILED) writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64'));
if (fails.length) { console.error('world problems:\n  ' + fails.join('\n  ')); process.exit(1); }
if (!check) { writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64')); console.log('wrote ' + out); }
console.log(`world ok (${words}): horizon ${result.depth.toFixed(0)} brighter than the ground, sky spans ${result.sky.toFixed(0)}, layers ` + result.layers.map(l => `${l.kind} ${l.lum.toFixed(0)}`).join(' > '));
