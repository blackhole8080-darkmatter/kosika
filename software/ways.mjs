// One dusk, three ways: the same shot and close-up in 2D and in 2.5D, to set beside
// the 3D ones (examples/software/dusk_ways.kos, filmed by software/export.mjs).
//
//   node software/ways.mjs OUTDIR [--at 0.6,2.2,3.6] [--size 1600x900]
//
// Writes OUTDIR/flat/fNNNN.jpg and OUTDIR/planes/fNNNN.jpg, 12 drawings a
// second (each is held for two frames of a 24 fps film), or with --at only the
// moments asked for. Kosika plans both: the figure's moves and the world
// (std/anime_stage.kos, workflow as_film), his face (std/face_planes.kos), and for 2.5D where every drawing
// lands as the camera moves (std/anime_planes.kos, workflow ap_film). Both use
// the same drawings; only the camera and the depth differ.
// Needs KOSIKA_NATIVE (or kosika-native on PATH) and Playwright.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..'), args = process.argv.slice(2), out = args[0];
if (!out || out.startsWith('--')) { console.error('usage: node software/ways.mjs OUTDIR [--at 0.6,2.2] [--size 1600x900]'); process.exit(2); }
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const [W, H] = opt('--size', '1600x900').split('x').map(Number), SECONDS = 4, CLOSE = 2.5, at = opt('--at', '');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-ways-'));
function run(mod, workflow, input) {
  const f = join(work, workflow + '.json'); writeFileSync(f, JSON.stringify(input));
  return JSON.parse(execFileSync(kos, ['run', join(root, mod), '--workflow', workflow, '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
}

// the drawings go on past the picture on both sides, so the 2.5D camera has room to move
const width = 100 * W / H, margin = 40, wide = width + margin * 2, x = margin + 74;
// a move's ease is how it leaves that pose for the next
const moves = [[0, 'guard', x, 'inout'], [1.2, 'guard', x, 'inout'], [1.9, 'swing_up', x - 2, 'inout'], [2.4, 'swing_up', x - 2, 'linear'], [3.0, 'swing_down', x + 6, 'inout'], [SECONDS, 'swing_down', x + 6, 'inout']]
  .map(([t, pose, x, ease]) => ({ t, pose, x, ease }));
let film = null; const problems = [];
for (let s = 0; s < SECONDS; s += 0.5) {
  const part = run('kosika/std/anime_stage.kos', 'as_film', { ask: { words: 'dusk mountains fort banners cliff', width: wide, height: 100, seconds: SECONDS, fps: 24, on: 2, players: [{ height: 52, facing: 1, armed: true, moves }], clashes: [], strikes: [], shots: [], start: s, stop: s + 0.5 >= SECONDS ? SECONDS + 0.01 : s + 0.5 } });
  problems.push(...part.problems.filter(p => !problems.includes(p)));
  if (film) film.frames.push(...part.frames); else film = part;
}
const plane = (name, z, blur) => ({ name, z, blur, margin });
const plan = run('kosika/std/anime_planes.kos', 'ap_film', { ask: {
  width, horizon: film.world.horizon, focal: 10, seconds: SECONDS, fps: 24, on: 2, seed: 5, reeds: 120,
  planes: [plane('sky', 600, 0), plane('far_range', 90, 0.35), plane('range', 45, 0.25), plane('fort', 26, 0.12), plane('hill', 18, 0), plane('figure', 10, 0), plane('reeds', 5.5, 0.55)],
  // it drifts across with him, and pushes in as the cut comes down
  camera: [{ t: 0, x: -14, z: 0 }, { t: 1.9, x: -3, z: 0.5 }, { t: 2.4, x: 0, z: 0.9 }, { t: SECONDS, x: 11, z: 1.6 }] } });
// the close-up: the same man, his face hardening after the cut
const face = (expression) => run('kosika/std/face_planes.kos', 'face', { face: { name: 'the warrior', words: 'broad warrior, square jaw, heavy brow, high cheekbones, topknot, full beard, thick moustache, brown skin, red', expression, yaw: 35, pitch: -3, light: 'dusk' } });
const calm = face('calm'), hard = face('resolve');
const near = run('kosika/std/anime_planes.kos', 'ap_film', { ask: {
  width, horizon: film.world.horizon, focal: 10, seconds: CLOSE, fps: 24, on: 2, seed: 9, reeds: 26,
  planes: [plane('sky', 600, 0.3), plane('far_range', 90, 0.9), plane('range', 45, 0.8), plane('fort', 30, 0.7), plane('hill', 22, 0.6), plane('figure', 10, 0), plane('reeds', 6.5, 1.3)],
  camera: [{ t: 0, x: -13, z: 0 }, { t: CLOSE, x: 3, z: 1.2 }] } });
problems.push(...plan.problems, ...calm.problems, ...hard.problems, ...near.problems);
if (problems.length) { console.error('Kosika found problems:\n  ' + problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch(), page = await browser.newPage();
page.on('pageerror', e => { console.error(e.message); process.exitCode = 1; });
await page.setContent('<canvas id=c></canvas>' + ['world.js', 'stage.js', 'face.js', 'planes.js'].map(f => `<script>${readFileSync(join(here, f), 'utf8')}</script>`).join(''));
await page.evaluate(({ film, plan, near, calm, hard, W, H, margin }) => {
  const c = document.getElementById('c'); c.width = W; c.height = H; const u = H / 100, ctx = c.getContext('2d');
  const sheet = () => { const s = document.createElement('canvas'); s.width = Math.round(film.world.width * u); s.height = H; return s; };
  const world = sheet(), flat = sheet(); KosikaWorld.paint(world.getContext('2d'), film.world, world.width, H);
  const deep = KosikaPlanes.open(film.world, plan, W, H, { grow: 1.3 });
  const stage = (i) => ({ world: film.world, grade: film.grade, ...film.frames[i] });
  const closer = KosikaPlanes.open(film.world, near, W, H, { grow: 1.2 });
  // part way from one expression to the other
  const look = (k) => ({ ...hard, expression: Object.fromEntries(Object.entries(hard.expression).map(([n, v]) => [n, typeof v === 'number' ? calm.expression[n] + (v - calm.expression[n]) * k : v])) });
  window.draw = (way, i) => {
    if (i >= film.frames.length) {
      const j = i - film.frames.length, t = near.frames[j].t, k = Math.max(0, Math.min(1, (t - 0.8) / 0.4)), man = look(k * k * (3 - 2 * k));
      if (way === 'flat') { ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(world, -margin * u, 0); KosikaFace.draw(ctx, man, { x: 0, y: H * 0.09, w: W, h: H }, { bare: true }); KosikaStage.tint(ctx, { world: { sky: { sun_x: film.world.sky.sun_x - margin, sun_y: film.world.sky.sun_y } }, grade: film.grade }, W, H); }
      else closer.frame(ctx, j, { grade: film.grade, draw: (x, w, h) => KosikaFace.draw(x, man, { x: 0, y: h * 0.09, w, h }, { bare: true }) }, t);
      return c.toDataURL('image/jpeg', 0.95);
    }
    const t = film.frames[i].t;
    if (way === 'flat') { const x = flat.getContext('2d'); x.setTransform(1, 0, 0, 1, 0, 0); KosikaStage.paint(x, stage(i), flat.width, H, { world, t, grade: true, measure: false }); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(flat, -margin * u, 0); }
    else deep.frame(ctx, i, stage(i), t);
    return c.toDataURL('image/jpeg', 0.95);
  };
}, { film, plan, near, calm, hard, W, H, margin });
const picks = at ? at.split(',').map(t => Math.round(+t * 12)) : [...plan.frames, ...near.frames].map((_, i) => i);
for (const way of ['flat', 'planes']) {
  mkdirSync(join(out, way), { recursive: true });
  for (const i of picks) writeFileSync(join(out, way, `f${String(i).padStart(4, '0')}.jpg`), Buffer.from((await page.evaluate(([w, i]) => window.draw(w, i), [way, i])).split(',')[1], 'base64'));
}
await browser.close(); rmSync(work, { recursive: true, force: true });
console.log(`ways ok: ${picks.length} drawings each in 2D and 2.5D, no problems found, in ${out}`);
