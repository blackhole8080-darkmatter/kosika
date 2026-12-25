// Film a Kosika Anime episode: request in, storyboard + film out.
//
//   node software/anime.mjs examples/anime/first_light.json first_light.mp4 [960x540] [--shots 1,4-6] [--board-only]
//
// The request says WHAT happens (cast, mood, shots in plain words). Kosika
// (std/anime.kos) decides HOW: blocking, moves, framing, light and look, and
// checks the request in plain words before anything is drawn.
//
//   1. `make`        checks the request and plans the episode
//   2. `storyboard`  draws the plan as a Kosika Designs page  -> <film>.board.html
//   3. `shoot`       builds each shot (one run per shot, so every shot keeps
//                    the normal 10,000-call budget)          -> <film>.shots/NN.json
//   4. every frame is painted by software/player.html at an exact time, and
//      ffmpeg joins all shots into one film                  -> <film>.mp4
//
// Needs the Go engine (`kosika-native` on PATH, or KOSIKA_NATIVE=path),
// Node, Playwright with its Chromium, and ffmpeg.
import { chromium } from 'playwright';
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const args = process.argv.slice(2);
const flag = (name) => { const i = args.indexOf(name); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const boardOnly = args.includes('--board-only'); if (boardOnly) args.splice(args.indexOf('--board-only'), 1);
const pick = flag('--shots');
const [requestFile, outFile = 'episode.mp4', size = '960x540'] = args;
if (!requestFile) { console.error('usage: node software/anime.mjs request.json film.mp4 [WxH] [--shots 1,3-5] [--board-only]'); process.exit(2); }
const [W, H] = size.split('x').map(Number);

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const anime = join(root, 'kosika', 'std', 'anime.kos');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-anime-'));
const base = outFile.replace(/\.mp4$/i, '');

function run(workflow, input) {
  const file = join(work, `${workflow}-input.json`);
  writeFileSync(file, JSON.stringify(input));
  const out = execFileSync(kos, ['run', anime, '--workflow', workflow, '--input', file, '--json'], { cwd: work, maxBuffer: 1 << 28, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] });
  return JSON.parse(out);
}

const raw = JSON.parse(readFileSync(requestFile, 'utf8'));
const request = raw.episode || raw;

// 1. plan + checks
const plan = run('make', { episode: request });
console.log(`${plan.title}: ${plan.shots.length} shots, ${plan.seconds} s`);
if (plan.problems.length) {
  console.error('Kosika found problems in the request:\n  - ' + plan.problems.join('\n  - '));
  process.exit(1);
}

// 2. storyboard (Kosika Designs)
const board = run('storyboard', { episode: request });
writeFileSync(`${base}.board.html`, board.page);
console.log(`storyboard -> ${base}.board.html`);
if (boardOnly) { rmSync(work, { recursive: true, force: true }); process.exit(0); }

// which shots to film (1-based, "1,3-5")
let chosen = plan.shots.map((_, i) => i);
if (pick) {
  chosen = [];
  for (const part of pick.split(',')) {
    const [a, b = a] = part.split('-').map(Number);
    for (let i = a; i <= b; i++) if (i >= 1 && i <= plan.shots.length) chosen.push(i - 1);
  }
}

// 3. shoot each shot
const shotDir = `${base}.shots`;
mkdirSync(shotDir, { recursive: true });
const takes = [];
for (const i of chosen) {
  const take = run('shoot', { take: { request, shot: i + 1 } });
  if (take.problems.length) { console.error(`shot ${i + 1}: ` + take.problems.join('; ')); process.exit(1); }
  writeFileSync(join(shotDir, `${String(i + 1).padStart(2, '0')}.json`), JSON.stringify(take));
  takes.push(take);
  console.log(`shot ${i + 1} "${take.scene.title}" built (${take.scene.seconds} s)`);
}

// 4. paint every frame, all shots in one numbered sequence, then one film
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const player = readFileSync(join(here, 'player.html'), 'utf8');
for (const f of ['painted.js', 'sculpt.js', 'figure.js', 'life.js', 'wardrobe.js', 'cloth.js', 'city.js', 'country.js', 'styles_data.js', 'styles.js']) writeFileSync(join(work, f), readFileSync(join(here, f)));
let frame = 0;
const fps = takes[0]?.scene.fps || 24;
for (const [n, take] of takes.entries()) {
  const page = player.replace('<script id="scene" type="application/json"></script>',
    `<script id="scene" type="application/json">${JSON.stringify(take).replace(/</g, '\\u003c')}</script>`);
  writeFileSync(join(work, 'player.html'), page);
  const tab = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  await tab.goto(pathToFileURL(join(work, 'player.html')).href);
  await tab.waitForFunction(() => window.KS && window.KS.ready);
  const frames = Math.round(take.scene.seconds * fps);
  for (let f = 0; f < frames; f++) {
    const png = await tab.evaluate(([s, w, h]) => { window.KS.renderAt(s, w, h); return window.KS.png(); }, [f / fps, W, H]);
    writeFileSync(join(work, `f${String(frame++).padStart(6, '0')}.png`), Buffer.from(png.split(',')[1], 'base64'));
    if (f % fps === 0) process.stdout.write(`\rshot ${n + 1}/${takes.length}: ${(f / fps).toFixed(0)} s of ${take.scene.seconds} s   `);
  }
  await tab.close();
}
await browser.close();
execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-framerate', String(fps), '-i', join(work, 'f%06d.png'),
  '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', outFile]);
rmSync(work, { recursive: true, force: true });
console.log(`\nwrote ${outFile}: ${takes.length} shots, ${frame} frames at ${fps} fps, ${W}x${H}`);
