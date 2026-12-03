// Draw and check Kosika faces.
//
//   node software/faces.mjs [out.png] [--words "..."] [--check]
//
// Kosika (std/face_planes.kos) builds each face from words and checks its
// proportions against the canon. software/face.js draws it. This script
// draws a sheet: the sample cast, one face turned front, three-quarter and
// profile, and the six expressions; then it measures every head as drawn
// and fails if any proportion is off or the head is not symmetric.
import { chromium } from 'playwright';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const args = process.argv.slice(2);
const flag = (n) => { const i = args.indexOf(n); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const words = flag('--words');
const checkOnly = args.includes('--check'); if (checkOnly) args.splice(args.indexOf('--check'), 1);
const out = args[0] || 'faces.png';
const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const mod = join(root, 'kosika', 'std', 'face_planes.kos');
const work = mkdtempSync(join(tmpdir(), 'kosika-face-'));

function face(f) {
  const file = join(work, 'face.json');
  writeFileSync(file, JSON.stringify({ face: f }));
  return JSON.parse(execFileSync(kos, ['run', mod, '--workflow', 'face', '--input', file, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
}

const cast = JSON.parse(execFileSync(kos, ['run', mod, '--workflow', 'sheet', '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] })).faces;
const hero = words ? { name: 'You', words, expression: 'calm', yaw: 0, pitch: 0, light: 'dusk' } : { name: cast[0].name, words: cast[0].words, expression: 'calm', yaw: 0, pitch: 0, light: 'dusk' };
const turns = [0, 40, 90].map(yaw => face({ ...hero, yaw, pitch: -3 }));
const moods = ['calm', 'resolve', 'rage', 'pain', 'shout', 'grief'].map((expression, i) => face({ ...hero, expression, yaw: [10, 25, 0, -20, 15, -25][i] }));
const rows = [cast, turns, moods];

// checks: Kosika's own problems, then the head as drawn, measured
const require = createRequire(import.meta.url);
const KF = require(join(here, 'face.js'));
const problems = [];
for (const s of [...cast, ...turns, ...moods]) {
  for (const p of s.problems) problems.push(p);
  const m = KF.measure(s);
  const want = [['eye line', m.eyeLine, 0.5, 0.04], ['eye width share', m.eyeShare, 0.2, 0.04], ['gap in eye widths', m.gap, 1, 0.3], ['nose over gap', m.nose, 1, 0.35], ['mouth over pupils', m.mouth, 1, 0.4]];
  for (const [n, v, w, k] of want) if (Math.abs(v - w) > k) problems.push(`${s.name} (${s.expression.name}, turn ${s.yaw}): drawn ${n} is ${v.toFixed(2)}, canon ${w} ± ${k}`);
  if (m.asym > 1e-6) problems.push(`${s.name}: the drawn head is not symmetric (off by ${m.asym.toFixed(4)})`);
  if (m.noseOut < 0.12) problems.push(`${s.name}: the nose does not stand out from the brow (${m.noseOut.toFixed(2)})`);
  if (m.socket < 0.03) problems.push(`${s.name}: the eyes do not sit in sockets under the brow (${m.socket.toFixed(2)})`);
}
console.log(problems.length ? 'problems:\n  - ' + problems.join('\n  - ') : 'all faces keep the canon, measured as drawn');
if (checkOnly) { rmSync(work, { recursive: true, force: true }); process.exit(problems.length ? 1 : 0); }

const cell = 360, W = cell * 6, H = cell * 3 + 60;
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.setContent(`<canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'face.js'), 'utf8')}</script>`);
const png = await page.evaluate(([rows, cell, W, H]) => {
  const c = document.getElementById('c'), ctx = c.getContext('2d');
  ctx.fillStyle = '#0d0a10'; ctx.fillRect(0, 0, W, H);
  rows.forEach((row, r) => row.forEach((s, i) => {
    const box = { x: i * cell + 4, y: r * (cell + 20) + 4, w: cell - 8, h: cell - 8 };
    KosikaFace.draw(ctx, s, box);
    ctx.fillStyle = '#e8e2d8'; ctx.font = '15px sans-serif';
    ctx.fillText(`${s.name} · ${s.expression.name} · turn ${s.yaw}°`, box.x + 8, box.y + box.h + 15);
  }));
  return c.toDataURL('image/png');
}, [rows, cell, W, H]);
writeFileSync(out, Buffer.from(png.split(',')[1], 'base64'));
await browser.close();
rmSync(work, { recursive: true, force: true });
console.log('wrote', out);
process.exit(problems.length ? 1 : 0);
