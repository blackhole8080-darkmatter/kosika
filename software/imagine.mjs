// Kosika imagines a set of pictures, is hard on them, and paints the best.
//
//   node software/imagine.mjs OUTDIR [--seed 7] [--about "an elephant and a city"] [--kind any|being|abstract]
//        [--ideas 24] [--rounds 2] [--keep 3] [--height 1600] [--memory FILE.json] [--like ID,ID]
//   node software/imagine.mjs OUTDIR --photo FACE.png --name "Who" --crop x,y,w,h --eyes x,y,r;x,y,r [--ways 4] [--keep 1]
//   node software/imagine.mjs --check        dream, build and judge without painting
//
// Each round: std/imagine.kos has the ideas and builds each scene, software/imagine.js draws a small
// sketch and measures it, and std/imagine.kos decides what is worth keeping and why. The kept ideas
// have children, and only the last survivors are painted large. OUTDIR gets the paintings, sheet.png
// (every sketch, round by round, the kept ones framed) and journal.json (every idea and verdict).
// --memory remembers finished pictures, so the next run must differ from them; --like marks older
// ones a person liked, and their themes then come back more often.
//
// Needs KOSIKA_NATIVE (or kosika-native on PATH). Only --photo needs ffmpeg. No model, no internet.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { availableParallelism, tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { deflateSync, crc32 } from 'node:zlib';

const me = fileURLToPath(import.meta.url), here = dirname(me), root = join(here, '..');
const require = createRequire(import.meta.url), K = require('./imagine.js');

function png({ W, H, data }) {
  const raw = Buffer.alloc((W * 3 + 1) * H);
  for (let y = 0, o = 0, i = 0; y < H; y++) { o++; for (let x = 0; x < W; x++, i += 4) { raw[o++] = data[i]; raw[o++] = data[i + 1]; raw[o++] = data[i + 2]; } }
  const part = (type, body) => { const b = Buffer.concat([Buffer.from(type), body]), a = Buffer.alloc(4), z = Buffer.alloc(4); a.writeUInt32BE(body.length); z.writeUInt32BE(crc32(b)); return Buffer.concat([a, b, z]); };
  const head = Buffer.alloc(13); head.writeUInt32BE(W, 0); head.writeUInt32BE(H, 4); head[8] = 8; head[9] = 2;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), part('IHDR', head), part('IDAT', deflateSync(raw, { level: 5 })), part('IEND', Buffer.alloc(0))]);
}
function draw({ scene, photo, height, final, out }) {
  const H = final ? height : 240, W = Math.round(H * scene.wide / 2) * 2;
  // the light is worked out at half size, then every stroke is laid at full size
  const h = final ? Math.round(H * .62) : H, w = final ? Math.round(W * .62) : W, S = photo ? K.portrait(photo, scene, w, h) : K.sketch(scene, w, h);
  if (final) { const p = K.paint(S, scene.hand, W, H, scene.seed); writeFileSync(out, png(p)); return { strokes: p.strokes, W, H }; }
  const p = K.plain(S); return { look: K.look(S), W, H, data: p.data };
}

if (!isMainThread) {
  parentPort.on('message', job => { try { parentPort.postMessage({ id: job.id, got: draw(job) }); } catch (e) { parentPort.postMessage({ id: job.id, error: e.stack }); } });
} else await main();

async function main() {
  const args = process.argv.slice(2), opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; }, check = args.includes('--check'), dir = args[0];
  if (!check && (!dir || dir.startsWith('--'))) { console.error('usage: node software/imagine.mjs OUTDIR [--seed 7] [--about "words"] [--kind any|being|abstract] | --check'); process.exit(2); }
  const seed = Number(opt('--seed', '7')), count = Number(opt('--ideas', check ? '6' : '24')), rounds = Number(opt('--rounds', check ? '1' : '2')), keep = Number(opt('--keep', '3')), height = Number(opt('--height', '1600')), kind = opt('--kind', 'any'), about = opt('--about', '');
  for (const [n, v, lo, hi] of [['--seed', seed, 0, 1e9], ['--ideas', count, 1, 36], ['--rounds', rounds, 0, 6], ['--keep', keep, 1, 12], ['--height', height, 200, 4000]]) if (!Number.isInteger(v) || v < lo || v > hi) { console.error(`${n} is a whole number from ${lo} to ${hi}`); process.exit(2); }
  if (!['any', 'being', 'abstract'].includes(kind)) { console.error('--kind is any, being or abstract'); process.exit(2); }

  const kos = process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-imagine-'));
  const run = (workflow, input) => { const f = join(work, 'in.json'); writeFileSync(f, JSON.stringify(input)); return JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std/imagine.kos'), '--workflow', workflow, '--input', f, '--json'], { cwd: work, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'inherit'] })); };
  const pool = Array.from({ length: Math.min(8, availableParallelism()) }, () => new Worker(me));
  const all = jobs => new Promise((done, fail) => { const out = []; let next = 0, left = jobs.length; if (!left) done(out); for (const w of pool) { const give = () => { if (next < jobs.length) { const id = next++; w.postMessage({ ...jobs[id], id }); } }; w.removeAllListeners('message'); w.removeAllListeners('error'); w.on('error', fail); w.on('message', m => { if (m.error) return fail(new Error(m.error)); out[m.id] = m.got; if (--left === 0) done(out); else give(); }); give(); } });
  try {
    if (opt('--photo', '')) return await portraits();
    const memory = opt('--memory', ''), seen = memory && existsSync(memory) ? JSON.parse(readFileSync(memory, 'utf8')).seen : [], liked = opt('--like', '').split(',').filter(Boolean);
    for (const s of seen) if (liked.includes(s.id)) s.liked = true;
    const rows = [], journal = []; let ideas = [], best = [];
    // twelve at a time: one Kosika run may make 10,000 calls; each dozen knows the ones before it
    for (let b = 0; ideas.length < count && b < 8; b++) ideas.push(...run('im_dream', { ask: { seed: seed + b * 1009, count: Math.min(12, count - ideas.length), kind, about, seen: seen.concat(ideas.map(i => ({ id: i.id, title: i.title, parts: [i.host, i.gift], grid: [], hues: [], liked: false }))) } }).ideas);
    for (let r = 0; r <= rounds; r++) {
      const scenes = ideas.map(idea => run('im_scene', { idea })), drawn = await all(scenes.map(scene => ({ scene })));
      let set = ideas.map((idea, i) => ({ idea, scene: scenes[i], ...drawn[i] })).concat(best);
      const looks = set.map(s => ({ id: s.idea.id, kind: s.idea.kind, parts: [s.idea.host, s.idea.gift, s.idea.stuff, s.idea.place, s.idea.light], ...s.look }));
      const last = r === rounds, said = run('im_judge', { ask: { looks, seen, keep: last ? keep : Math.max(keep + 1, Math.round(count / 4)) } });
      set.forEach((s, i) => { s.verdict = said.verdicts[i]; journal.push({ round: r + 1, ...s.idea, look: s.look, ...said.verdicts[i] }); }); rows.push(set);
      best = said.kept.map(id => set.find(s => s.idea.id === id));
      console.log(`round ${r + 1}: ${ideas.length} new ideas, ${best.length} kept`); for (const s of best) console.log(`  ${s.verdict.score}  ${s.idea.title}: ${s.idea.words}`);
      if (!last) ideas = run('im_breed', { ask: { ideas: best.map(s => s.idea), count: Math.max(best.length, Math.round(count * .66)), seed, round: r + 1 } }).ideas;
    }
    if (check) { console.log(`imagine ok: ${journal.length} sketches judged, ${best.length} kept`); return; }
    mkdirSync(dir, { recursive: true }); writeFileSync(join(dir, 'sheet.png'), png(sheet(rows)));
    const name = s => s.idea.title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') + '.png', jobs = best.map((s, i) => ({ scene: s.scene, height, final: true, out: join(dir, name(s)) })), made = await all(jobs);
    best.forEach((s, i) => console.log(`painted ${jobs[i].out}: ${made[i].W} x ${made[i].H}, ${made[i].strokes} strokes`));
    writeFileSync(join(dir, 'journal.json'), JSON.stringify({ seed, about, painted: best.map((s, i) => ({ file: name(s), title: s.idea.title, words: s.idea.words, id: s.idea.id })), ideas: journal }, null, 1));
    if (memory) writeFileSync(memory, JSON.stringify({ seen: seen.concat(best.map(s => ({ id: s.idea.id, title: s.idea.title, parts: [s.idea.host, s.idea.gift, s.idea.stuff, s.idea.place, s.idea.light], grid: s.look.grid, hues: s.look.hues, liked: false }))) }, null, 1));
  } catch (e) { console.error(String(e.message || e)); process.exitCode = 1; } finally { for (const w of pool) w.terminate(); rmSync(work, { recursive: true, force: true }); }

  // a real person: several ways to light and paint one photograph, the clearest kept
  async function portraits() {
    const file = opt('--photo'), nums = s => s.split(',').map(Number), [W, H] = execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', file], { encoding: 'utf8' }).trim().split(',').map(Number);
    const photo = { W, H, data: new Uint8Array(execFileSync('ffmpeg', ['-v', 'error', '-i', file, '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], { maxBuffer: 1 << 30 })) };
    const crop = nums(opt('--crop', '0,0,1,1')), centre = nums(opt('--centre', '0.5,0.42,0.42,0.5')), faces = opt('--eyes', '').split(';').filter(Boolean).map(nums);
    if (crop.length !== 4 || centre.length !== 4 || faces.some(f => f.length !== 3) || [...crop, ...centre, ...faces.flat()].some(Number.isNaN)) throw new Error('--crop and --centre are four numbers, --eyes is x,y,r;x,y,r');
    const ways = run('im_portrait', { ask: { name: opt('--name', 'A portrait'), seed, count: Number(opt('--ways', '4')), crop, centre, faces, wide: crop[2] * W / (crop[3] * H) } }).faces, drawn = await all(ways.map(scene => ({ scene, photo })));
    const looks = ways.map((w, i) => ({ id: w.id, kind: 'abstract', parts: [w.words], ...drawn[i].look })), said = run('im_judge', { ask: { looks, seen: [], keep } });
    mkdirSync(dir, { recursive: true }); const jobs = said.kept.map(id => ({ scene: ways.find(w => w.id === id), photo, height, final: true, out: join(dir, `portrait-${id}.png`) })), made = await all(jobs);
    jobs.forEach((j, i) => console.log(`painted ${j.out}: ${j.scene.words}, ${made[i].strokes} strokes`));
  }
}

// every sketch, one round under another, the kept ones framed
function sheet(rows) {
  const g = 14, per = 10, cw = 200, ch = 250, lines = rows.flatMap(r => { const o = []; for (let i = 0; i < r.length; i += per) o.push(r.slice(i, i + per)); o[0].first = true; return o; }), W = per * (cw + g) + g, H = lines.length * (ch + g) + g * (rows.length + 1), data = new Uint8ClampedArray(W * H * 4).fill(18); let y0 = 0;
  for (const line of lines) {
    if (line.first) y0 += g;
    line.forEach((s, i) => {
      const k = Math.min(cw / s.W, ch / s.H), w = s.W * k | 0, h = s.H * k | 0, x1 = g + i * (cw + g) + (cw - w >> 1), y1 = y0 + (ch - h >> 1);
      for (let y = -4; y < h + 4; y++) for (let x = -4; x < w + 4; x++) { const o = ((y1 + y) * W + x1 + x) * 4, inn = x >= 0 && y >= 0 && x < w && y < h; if (y1 + y < 0 || y1 + y >= H) continue; if (inn) { const q = ((y / k | 0) * s.W + (x / k | 0)) * 4, dim = s.verdict.kept ? 1 : .62; for (let c = 0; c < 3; c++) data[o + c] = s.data[q + c] * dim; } else if (s.verdict.kept) { data[o] = 245; data[o + 1] = 185; data[o + 2] = 66; } }
    }); y0 += ch + g;
  }
  return { W, H, data };
}
