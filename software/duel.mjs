// Kosika Anime Duel: the first animated scene, two swordsmen at dusk.
//
//   node software/duel.mjs [out.mp4] [--check] [--words "..."] [--sheet sheet.png]
//
// Kosika plans and checks the film (std/anime_stage.kos, workflow
// as_duel_film): each fighter's moves, the poses eased between them, drawn on
// 2s (12 drawings a second, each held two frames at 24 fps), and the clash of
// blades at 4.5 s. It checks every drawing: the frame, the ground, the look of
// every in-between pose, bodies apart, no part popping, the blades meeting at
// the clash. The film is planned one second at a time, so that no single run
// passes Kosika's usual call limit.
//
// This script only paints, with software/world.js and software/stage.js: the
// world once for each shot size, then every drawing over it, framed by the
// camera Kosika chose for its shot, with a slow push in and a shake on each flash. Then it measures each drawing: each fighter must
// stand out from the world as a silhouette, its rim light must show, and the
// clash must light both fighters. It writes an MP4 (ffmpeg) and a contact
// sheet of one drawing a second.
// Needs KOSIKA_NATIVE (or kosika-native on PATH), Playwright and ffmpeg.
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const args = process.argv.slice(2);
const check = args.includes('--check');
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const words = opt('--words', 'dusk mountains fort banners cliff clash');
const out = args.find(a => a.endsWith('.mp4')) || join(root, 'duel.mp4');
const sheet = opt('--sheet', out.replace(/\.mp4$/, '-sheet.png'));
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-duel-'));
const W = check ? 960 : 1600, H = check ? 540 : 900, SECONDS = 12;

// Kosika plans the film, half a second at a time
let film = null;
const problems = [];
for (let s = 0; s < SECONDS; s += 0.5) {
  const f = join(work, 'ask.json');
  writeFileSync(f, JSON.stringify({ ask: { words, width: W, height: H, start: s, stop: s + 0.5 >= SECONDS ? SECONDS + 0.01 : s + 0.5 } }));
  const part = JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std/anime_stage.kos'), '--workflow', 'as_duel_film', '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
  for (const p of part.problems) if (!problems.includes(p)) problems.push(p);
  if (film) film.frames.push(...part.frames); else film = part;
}
if (problems.length) { console.error('Kosika found problems:\n  ' + problems.join('\n  ')); process.exit(1); }
const step = film.on / film.fps;

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'world.js'), 'utf8')}</script><script>${readFileSync(join(here, 'stage.js'), 'utf8')}</script></body>`);
await page.evaluate(({ film, W, H }) => {
  // each shot is painted at its own zoom, so a close-up is drawn sharp, not blown up
  const cache = {};
  window.duel = { film, W, H, at(s) {
    if (!cache[s]) {
      const mk = () => { const c = document.createElement('canvas'); c.width = Math.round(W * s); c.height = Math.round(H * s); return c; };
      const world = mk(); KosikaWorld.paint(world.getContext('2d'), film.world, world.width, world.height);
      cache[s] = { world, frame: mk() };
    }
    return cache[s];
  } };
}, { film, W, H });

// when each shot starts, for the slow push within it
const shotStart = {};
film.frames.forEach(f => { if (!(f.camera.shot in shotStart)) shotStart[f.camera.shot] = f.t; });
const shotEnd = (k) => { const n = Object.keys(shotStart).map(Number).filter(j => j > k).sort((a, b) => a - b)[0]; return n === undefined ? SECONDS : shotStart[n]; };

const frames = film.frames.length, measures = [], pngs = [];
for (let i = 0; i < frames; i++) {
  const c = film.frames[i].camera, k = c.shot;
  const push = (film.frames[i].t - shotStart[k]) / Math.max(0.5, shotEnd(k) - shotStart[k]);
  const r = await page.evaluate(({ i, push }) => {
    const { film, W, H } = window.duel, f = film.frames[i], cam = f.camera;
    const s = Math.round(100 * (100 * W / H) / cam.w) / 100, { world, frame } = window.duel.at(s), FW = frame.width, FH = frame.height, U = FH / 100;
    const st = { world: film.world, grade: film.grade, actors: f.actors, shapes: f.shapes, feet: f.feet, lights: f.lights, trails: f.trails };
    const fx = frame.getContext('2d'); fx.setTransform(1, 0, 0, 1, 0, 0);
    const { worldOnly, masks } = KosikaStage.paint(fx, st, FW, FH, { world, t: f.t, grade: true });
    const m = KosikaStage.measure(fx, worldOnly, masks, FW, FH);
    // the camera Kosika chose, pushing in 4% over the shot, and a shake that dies with each flash
    const out = document.getElementById('c'), ctx = out.getContext('2d');
    const kick = f.lights.reduce((a, l) => Math.max(a, l.strength), 0), tight = 1 - 0.04 * push - 0.02 * kick;
    const cw = cam.w * U * tight, ch = cam.h * U * tight;
    const sx = cam.x * U + (cam.w * U - cw) / 2 + Math.sin(f.t * 97) * kick * U * 0.5, sy = cam.y * U + (cam.h * U - ch) / 2 + Math.cos(f.t * 71) * kick * U * 0.35;
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(frame, Math.max(0, Math.min(FW - cw, sx)), Math.max(0, Math.min(FH - ch, sy)), cw, ch, 0, 0, W, H);
    return { m, png: out.toDataURL('image/png'), lit: f.lights.filter(l => l.kind === 'clash').reduce((a, l) => Math.max(a, l.strength), 0) };
  }, { i, push });
  measures.push(r);
  pngs.push(r.png);
  if (!check) writeFileSync(join(work, `f${String(i).padStart(4, '0')}.png`), Buffer.from(r.png.split(',')[1], 'base64'));
}

// the contact sheet: one drawing a second, four across
const pick = []; for (let s = 0; s < SECONDS; s++) pick.push(Math.min(frames - 1, Math.round(s / step)));
const sheetPng = await page.evaluate(async ({ urls, labels }) => {
  const tw = 400, th = 225, cols = 4, rows = Math.ceil(urls.length / cols), pad = 8;
  const c = document.createElement('canvas'); c.width = cols * (tw + pad) + pad; c.height = rows * (th + pad) + pad;
  const x = c.getContext('2d'); x.fillStyle = '#0b0710'; x.fillRect(0, 0, c.width, c.height);
  for (let k = 0; k < urls.length; k++) {
    const im = new Image(); im.src = urls[k]; await im.decode();
    const px = pad + (k % cols) * (tw + pad), py = pad + Math.floor(k / cols) * (th + pad);
    x.drawImage(im, px, py, tw, th);
    x.fillStyle = 'rgba(0,0,0,0.55)'; x.fillRect(px, py, 150, 22); x.fillStyle = '#f4ead8'; x.font = '13px sans-serif'; x.fillText(labels[k], px + 7, py + 15);
  }
  return c.toDataURL('image/png');
}, { urls: pick.map(i => pngs[i]), labels: pick.map(i => `${(i * step).toFixed(1)} s  ` + (film.shots ? '' : '') + film.frames[i].actors.map(a => a.pose).join(' / ')) });
await browser.close();

// every drawing must read: silhouettes against the world, rim light, the clash lighting both
const fails = [];
measures.forEach((r, i) => {
  const t = (i * step).toFixed(2);
  r.m.forEach((m, k) => {
    const who = `at ${t} s, fighter ${k + 1} (${film.frames[i].actors[k].pose})`;
    if (m.contrast < 60) fails.push(`${who} [${m.back.toFixed(0)} vs ${m.fig.toFixed(0)}] is only ${m.contrast.toFixed(0)} of 255 darker than the world behind it, so it does not read as a silhouette`);
    if (m.rim < 0.03) fails.push(`${who} shows rim light on only ${(m.rim * 100).toFixed(1)}% of its body; at least 3% keeps the edge alive`);
    if (m.rim > 0.35) fails.push(`${who} is ${(m.rim * 100).toFixed(1)}% rim light, so it reads lit from the front, not backlit`);
    if (r.lit >= 0.99 && m.clashLit < 0.03) fails.push(`${who} catches the clash light on only ${(m.clashLit * 100).toFixed(1)}% of its body; the flash between the blades must light both fighters`);
  });
});
const flashes = measures.filter(r => r.lit > 0).length;
if (words.toLowerCase().includes('clash') && flashes === 0) fails.push('the words ask for a clash but no drawing shows one');
if (fails.length && process.env.KOSIKA_KEEP_FAILED) writeFileSync(sheet, Buffer.from(sheetPng.split(',')[1], 'base64'));
if (fails.length) { console.error('duel problems:\n  ' + fails.slice(0, 20).join('\n  ') + (fails.length > 20 ? `\n  ...and ${fails.length - 20} more` : '')); process.exit(1); }

if (!check) {
  // each drawing held for two frames: 12 drawings a second into a 24 fps film
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(film.fps / film.on), '-i', join(work, 'f%04d.png'), '-r', String(film.fps), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', out]);
  writeFileSync(sheet, Buffer.from(sheetPng.split(',')[1], 'base64'));
  console.log(`wrote ${out} and ${sheet}`);
}
rmSync(work, { recursive: true, force: true });
const low = (f) => Math.min(...measures.map(r => Math.min(...r.m.map(f))));
console.log(`duel ok: ${frames} drawings over ${SECONDS} s, all checked; darkest-against-world at least ${low(m => m.contrast).toFixed(0)}, rim at least ${(low(m => m.rim) * 100).toFixed(1)}%, clash flashing in ${flashes} drawings, smears on ${film.frames.filter(f => f.trails.length).length} fast drawings`);
