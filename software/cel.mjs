// Films a quiet school scene in Kosika's clean television-anime drawing.
//
//   node software/cel.mjs OUT.mp4 [--size 1920x1080] [--boy "words"] [--girl "words"]
//   node software/cel.mjs OUTDIR --at 1.2,5.5,9        only these moments, as pictures
//   node software/cel.mjs OUT.mp4 --scene turn          the second scene, where the two turn to each other
//   node software/cel.mjs OUT.mp4 --scene hands         the third, where they act with their hands
//   node software/cel.mjs --check                      plan and check it, paint nothing
//
// Kosika draws the students (std/anime_cel.kos) and decides the room, the shots, the looks between
// them and the light (std/anime_school.kos); it refuses a plan with a problem in it.
// software/cel.js and software/cel_room.js paint what it says.
// Needs KOSIKA_NATIVE (or kosika-native on PATH), Playwright, and ffmpeg for a film.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..'), args = process.argv.slice(2);
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const check = args.includes('--check'), out = args[0], at = opt('--at', '');
if (!check && (!out || out.startsWith('--'))) { console.error('usage: node software/cel.mjs OUT.mp4 [--size 1920x1080] | OUTDIR --at 1.2,5.5 | --check'); process.exit(2); }
const [W, H] = opt('--size', '1920x1080').split('x').map(Number), FPS = 24;
const boy = opt('--boy', 'a boy with ink blue short hair and green eyes'), girl = opt('--girl', 'a girl with a copper bob, amber eyes, plum tie');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-cel-'));
function run(mod, workflow, ask) {
  const f = join(work, 'ask.json'); writeFileSync(f, JSON.stringify({ ask }));
  return JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std', mod), '--workflow', workflow, '--input', f, '--json'], { cwd: work, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'inherit'] }));
}
const scenes = { seat: ['anime_school.kos', 'sch_film'], turn: ['anime_school_turn.kos', 'sct_film'], hands: ['anime_school_hands.kos', 'scn_film'] }, scene = scenes[opt('--scene', 'seat')];
if (!scene) { console.error('--scene is one of: ' + Object.keys(scenes).join(', ')); process.exit(2); }
const film = run(...scene, { boy, girl });
if (film.problems.length) { console.error('Kosika found problems:\n  ' + film.problems.join('\n  ')); rmSync(work, { recursive: true, force: true }); process.exit(1); }
const plan = { film, set: run('anime_school.kos', 'sch_set', { boy, girl }), people: {}, behind: { [boy]: run('anime_cel.kos', 'cel_student_behind', { words: boy }) } };
for (const w of [boy, girl]) plan.people[w] = run('anime_cel.kos', 'cel_student', { words: w });
// a drawing of the head for every angle a turn goes through
plan.turned = {};
for (const m of film.moves || []) for (const a of m.angles) (plan.turned[m.who] ||= {})[a] ||= run('anime_cel_turn.kos', 'ctn_student', { words: m.who, angle: a });
// and a drawing of the arm for every pose, a few to a run
plan.arms = {};
for (const who of new Set((film.hands || []).map(h => h.who))) {
  const own = plan.arms[who] = {}, poses = [...new Map(film.hands.filter(h => h.who === who).flatMap(h => h.poses).map(p => [JSON.stringify(p), p]))];
  for (let i = 0; i < poses.length; i += 4) run('anime_cel_hand.kos', 'chd_drawings', { words: who, poses: poses.slice(i, i + 4).map(p => p[1]) }).sheets.forEach((s, j) => { own[poses[i + j][0]] = s; });
}
const wrong = [...Object.values(plan.people), ...Object.values(plan.turned).flatMap(Object.values)].flatMap(p => p.problems.map(q => `${p.person.name}: ${q}`));
if (wrong.length) { console.error('Kosika found problems:\n  ' + wrong.join('\n  ')); rmSync(work, { recursive: true, force: true }); process.exit(1); }
const seconds = film.shots.reduce((a, s) => a + s.seconds, 0);
if (check) { console.log(`cel ok: ${film.shots.length} shots, ${seconds.toFixed(1)} s, ${plan.set.quads.length + film.quads.length} pieces of room, no problems found`); rmSync(work, { recursive: true, force: true }); process.exit(0); }

const { chromium } = createRequire(import.meta.url)('playwright');
const browser = await chromium.launch(), picks = at ? at.split(',').map(Number) : null;
const scripts = ['cel.js', 'cel_room.js'].map(f => `<script>${readFileSync(join(here, f), 'utf8')}</script>`).join('');
async function painter() {
  const page = await browser.newPage(); page.on('pageerror', e => { console.error(e.message); process.exitCode = 1; });
  await page.setContent('<canvas id=c></canvas>' + scripts);
  await page.evaluate(([plan, W, H]) => { const c = document.getElementById('c'); c.width = W; c.height = H; const x = c.getContext('2d'), f = KosikaCelRoom.open(plan, W, H); window.shoot = (t, kind) => { f.frame(x, t); return c.toDataURL(kind, 0.95); }; }, [plan, W, H]);
  return async (t, kind) => Buffer.from((await page.evaluate(([t, k]) => window.shoot(t, k), [t, kind])).split(',')[1], 'base64');
}
if (picks) {
  mkdirSync(out, { recursive: true }); const shoot = await painter();
  const began = Date.now(); for (const t of picks) writeFileSync(join(out, `t${t.toFixed(2)}.png`), await shoot(t, 'image/png'));
  console.log(`cel ok: ${picks.length} pictures in ${out}, ${((Date.now() - began) / 1000 / picks.length).toFixed(1)} s each`);
} else {
  const n = Math.round(seconds * FPS), hands = await Promise.all([0, 1, 2].map(painter));
  const enc = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-tune', 'animation', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  for (let i = 0; i < n; i += hands.length) for (const jpg of await Promise.all(hands.map((h, j) => i + j < n ? h((i + j) / FPS, 'image/jpeg') : null))) if (jpg && !enc.stdin.write(jpg)) await once(enc.stdin, 'drain');
  enc.stdin.end(); const [code] = await once(enc, 'close'); if (code) process.exitCode = 1; else console.log(`cel ok: ${n} frames, ${seconds.toFixed(1)} s, ${out}`);
}
await browser.close(); rmSync(work, { recursive: true, force: true });
