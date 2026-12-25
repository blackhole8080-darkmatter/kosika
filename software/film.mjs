// Make a film out of several Kosika Software shots: joined, titled, captioned, and cut to music.
//
//   node software/film.mjs examples/software/meghpur.kos meghpur.mp4
//   node software/film.mjs examples/software/meghpur.kos meghpur.mp4 --music my_track.wav [--start 12.5] [--bpm 90]
//        [--size 1280x720] [--look agni] [--plan]
//
// The first file is a cut list: a Kosika program that gives an SfCut (std/software_film.kos), or its JSON.
// Its shots are found beside it: a .kos shot is run and drawn, a .json scene is drawn, and a video is used as
// it is, with its own sound. --music lays a track of yours (WAV, MP3, M4A...) under the film instead of
// Kosika's score, and the cuts move to that track's own beats. --start is where in the track the film begins,
// --bpm helps when the beat is found at half or double time. --plan checks the edit and draws no shot.
//
// Spoken lines are shown as captions. They are only heard when the cut list says voices: true.
//
// It writes the film, <film>.srt with the spoken words, and <film>.sheet.png: the whole edit on one page.
// Drawn shots are kept in <film>.shots, so changing a cut, a title or the music takes seconds, not a redraw.
//
// Needs the Go engine (kosika-native on the path, or KOSIKA=path), Node, Playwright and ffmpeg. The track
// stays on this machine.
import './voice.js';
import './sound.js';
import './beat.js';
import './film.js';
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync, existsSync, renameSync } from 'node:fs';
import { join, dirname, resolve, extname } from 'node:path';
import { tmpdir } from 'node:os';
import { createHash } from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const F = globalThis.KosikaFilm, RATE = 48000, fail = why => { console.error(why); process.exit(2); };
const args = process.argv.slice(2), flags = {}, files = [];
for (let i = 0; i < args.length; i++) args[i] === '--plan' ? flags.plan = true : args[i].startsWith('--') ? flags[args[i].slice(2)] = args[++i] : files.push(args[i]);
const [cutFile, outFile = 'film.mp4'] = files, [W, H] = (flags.size || '1280x720').split('x').map(Number);
for (const k in flags) if (!['music', 'start', 'bpm', 'size', 'look', 'plan'].includes(k) || flags[k] === undefined) fail(`--${k} is not something this can do, or needs a value`);
if (!cutFile || files.length > 2) fail('usage: node software/film.mjs cut.kos film.mp4 [--music track.wav] [--start s] [--bpm n] [--size WxH] [--look name] [--plan]');
if (!(W > 0 && H > 0 && W % 2 === 0 && H % 2 === 0)) fail('--size is WIDTHxHEIGHT, both even');
const here = dirname(fileURLToPath(import.meta.url)), root = resolve(here, '..'), beside = dirname(resolve(cutFile)), base = outFile.replace(/\.[^.]*$/, ''), kept = `${base}.shots`;
const kos = process.env.KOSIKA || process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-film-'));
process.on('exit', () => rmSync(work, { recursive: true, force: true }));

function run(program, workflow, input) {
  const given = join(work, 'input.json'); if (input) writeFileSync(given, JSON.stringify(input));
  return JSON.parse(execFileSync(kos, ['run', resolve(program), ...(workflow ? ['--workflow', workflow] : []), ...(input ? ['--input', given] : []), '--json'], { cwd: work, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'pipe'] }));
}
const ffmpeg = (...a) => execFileSync('ffmpeg', ['-loglevel', 'error', '-y', ...a], { maxBuffer: 1 << 30 });
const samples = (file, rate, channels) => { const b = ffmpeg('-i', file, '-vn', '-ac', String(channels), '-ar', String(rate), '-f', 'f32le', '-'); return new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + (b.length & ~3))); };
const stereo = file => { const s = samples(file, RATE, 2), n = s.length >> 1, left = new Float32Array(n), right = new Float32Array(n); for (let i = 0; i < n; i++) { left[i] = s[2 * i]; right[i] = s[2 * i + 1]; } return { left, right }; };

// 1. the cut list, and what is in the files it names
let cut = extname(cutFile) === '.json' ? JSON.parse(readFileSync(cutFile, 'utf8')) : run(cutFile);
cut = { captions: true, voices: false, ...(cut.cut || cut) };
if (flags.music) cut.music = { ...cut.music, file: resolve(flags.music), start: 0, bpm: 0 };
if (flags.start !== undefined) cut.music.start = +flags.start;
if (flags.bpm !== undefined) cut.music.bpm = +flags.bpm;
if (cut.music.file) cut.music.file = resolve(beside, cut.music.file);
const shots = {}, media = { lengths: {}, said: [], jumps: [], beats: [], track: 0 };
const MUSIC = ['drone', 'flute', 'string', 'bell', 'drum'], VIDEO = ['.mp4', '.mov', '.webm', '.mkv', '.m4v'];
for (const { file } of cut.clips) {
  if (shots[file]) continue;
  const path = resolve(beside, file);
  if (!existsSync(path)) { shots[file] = {}; continue; } // Kosika says so in the plan
  if (VIDEO.includes(extname(file).toLowerCase())) {
    const probe = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', path], { encoding: 'utf8' })), video = probe.streams.find(s => s.codec_type === 'video');
    if (!video) fail(`${file} has no picture in it`);
    shots[file] = { video: path, sound: probe.streams.some(s => s.codec_type === 'audio') ? stereo(path) : null };
    media.lengths[file] = +(video.duration || probe.format.duration);
  } else {
    const made = extname(file) === '.json' ? JSON.parse(readFileSync(path, 'utf8')) : run(path), scene = made.scene || made;
    if ((made.problems || []).length) console.warn(`${file}: ${made.problems.join('; ')}`);
    // the shot's own sound: its wind and steps, and its voices if the cut list wants them, without the music it would have on its own,
    // and with the wind further back, since it blows under all of the film's music
    const heard = run(join(root, 'examples', 'software', 'sound.kos'), '', { scene }).sound;
    shots[file] = { scene, sound: globalThis.KosikaSound.render({ ...heard, lines: cut.voices ? heard.lines : [], sounds: heard.sounds.filter(s => !MUSIC.includes(s.kind)).map(s => s.kind === 'wind' ? { ...s, gain: s.gain * .45 } : s) }, RATE, true) };
    media.lengths[file] = scene.seconds;
    // where the shot's own camera jumps to another angle
    scene.camera.forEach((k, i, all) => { if (i && k.t - all[i - 1].t < .02) media.jumps.push({ file, t: k.t }); });
    for (const l of heard.lines || []) media.said.push({ file, t: l.t, dur: l.dur, words: l.words });
  }
}
let track = null;
if (cut.music.file) {
  if (!existsSync(cut.music.file)) fail(`there is no music at ${cut.music.file}`);
  track = stereo(cut.music.file);
  const found = globalThis.KosikaBeat.find(samples(cut.music.file, 22050, 1), 22050, cut.music.bpm);
  media.beats = found.beats; media.track = track.left.length / RATE;
  console.log(found.beats.length ? `music: ${media.track.toFixed(1)} s, about ${found.bpm.toFixed(1)} beats a minute, ${found.beats.length} beats` : `music: ${media.track.toFixed(1)} s, no clear beat`);
}

// 2. Kosika makes the film
const film = run(join(root, 'kosika', 'std', 'software_film.kos'), 'plan', { cut, media });
console.log(`${film.title}: ${film.clips.length} shots, ${film.seconds.toFixed(2)} s`);
film.clips.forEach((c, i) => console.log(`  ${c.at.toFixed(2).padStart(6)} s  ${c.file} ${c.from.toFixed(2)}-${c.to.toFixed(2)}${i ? `  ${c.join}` : ''}`));
if (film.problems.length) console.warn('Kosika says:\n  - ' + film.problems.join('\n  - '));
if (film.clips.some(c => !media.lengths[c.file]) || !film.clips.length) fail('nothing was made');
if (flags.plan) process.exit(0);

// 3. draw the shots that are not drawn yet. The name says what it was drawn from, so an old picture is never used.
const painters = createHash('sha256'); for (const f of ['player.html', 'painted.js', 'sculpt.js', 'figure.js', 'life.js', 'cloth.js', 'city.js', 'country.js', 'styles_data.js', 'styles.js']) painters.update(readFileSync(join(here, f)));
const brush = painters.digest('hex');
for (const file in shots) {
  const s = shots[file]; if (!s.scene) continue;
  mkdirSync(kept, { recursive: true });
  const key = createHash('sha256').update(JSON.stringify([s.scene, W, H, flags.look || '', brush])).digest('hex').slice(0, 12), name = join(kept, `${file.replace(/\.[^.]*$/, '').replace(/[^\w-]+/g, '_')}-${key}`);
  s.video = `${name}.mp4`;
  if (existsSync(s.video)) continue;
  console.log(`drawing ${file}...`);
  writeFileSync(`${name}.json`, JSON.stringify({ scene: s.scene }));
  execFileSync(process.execPath, [join(here, 'export.mjs'), `${name}.json`, `${name}.part.mp4`, String(W), String(H), ...(flags.look ? [flags.look] : [])], { stdio: 'inherit' });
  renameSync(`${name}.part.mp4`, s.video); rmSync(`${name}.json`);
}

// 4. the sound: every shot's own, and the music under it, lower while somebody speaks
const said = film.titles.filter(t => t.place === 'caption'), words = [];
if (cut.voices) for (const c of film.clips) for (const l of media.said) if (c.gain > 0 && l.file === c.file && l.t < c.to && l.t + l.dur > c.from) words.push({ t: c.at + l.t - c.from, dur: l.dur });
let music = film.score.length ? { ...globalThis.KosikaSound.render({ seconds: film.seconds, sounds: film.score }, RATE, true), from: 0 } : null;
if (track) { // a finished track is as loud as its maker liked: bring it to where Kosika's own score sits
  const level = F.loud(track, RATE, film.music.start, film.music.start + film.seconds) || 1, g = .16 / level;
  music = { left: track.left.map(v => v * g), right: track.right.map(v => v * g), from: film.music.start };
}
const heard = F.mix(film, Object.fromEntries(Object.entries(shots).map(([k, s]) => [k, s.sound])), music, words, RATE);
const wav = join(work, 'film.wav'); writeFileSync(wav, globalThis.KosikaSound.wav(heard));
const clock = t => { const ms = Math.round(t * 1000), p = (v, n = 2) => String(v).padStart(n, '0'); return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`; };
if (said.length) writeFileSync(`${base}.srt`, said.map((l, i) => `${i + 1}\n${clock(l.t)} --> ${clock(l.t + l.dur)}\n${l.words}\n`).join('\n'));

// 5. the lettering, drawn once a card
const { chromium } = await import('playwright');
const browser = await chromium.launch(), tab = await browser.newPage();
await tab.addScriptTag({ path: join(here, 'lettering.js') });
const cards = [];
for (const t of film.titles) {
  // a caption stands above a low title that is up at the same time
  const crowded = t.place === 'caption' && film.titles.some(o => o.place === 'low' && o.t < t.t + t.dur && t.t < o.t + o.dur);
  const c = await tab.evaluate(([words, place, crowded, W, H]) => {
    const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const x = cv.getContext('2d', { willReadFrequently: true }), known = KosikaLettering.has(words);
    if (place !== 'caption' && known) {
      const rows = words.split('|'), high = H * (place === 'centre' ? .15 : .085), sizes = rows.map(r => Math.min(high, W * .84 / KosikaLettering.measure(r) * 7)), all = sizes.reduce((a, b) => a + b * 1.12, 0);
      let y = place === 'centre' ? (H - all) / 2 : place === 'top' ? H * .07 : H * .92 - all;
      rows.forEach((r, i) => { y += sizes[i]; const w = (KosikaLettering.measure(r) + 1.3) * sizes[i] / 7.3; KosikaLettering.draw(x, r, { x: (W - w) / 2, y, width: w, height: sizes[i], fill: '#fff6e0', ink: '#1a0f2e', shade: '#1a0f2e' }); y += sizes[i] * .12; });
    } else {
      // words the block capitals have no shapes for, and everything that is spoken
      const rows = words.split('|'), px = Math.round(H * (place === 'caption' ? .044 : .075)); x.font = `600 ${px}px "DejaVu Sans", "Segoe UI", "Nirmala UI", sans-serif`; x.textAlign = 'center'; x.lineJoin = 'round';
      const foot = H * (place === 'centre' ? .5 : place === 'top' ? .13 : crowded ? .78 : .925);
      rows.forEach((r, i) => { const y = foot + (i - (place === 'caption' || place === 'low' ? rows.length - 1 : 0)) * px * 1.3; x.lineWidth = px * .2; x.strokeStyle = 'rgba(20,10,34,.88)'; x.strokeText(r, W / 2, y, W * .9); x.fillStyle = '#fffaf0'; x.fillText(r, W / 2, y, W * .9); });
    }
    const d = x.getImageData(0, 0, W, H).data; let a = H, b = 0; for (let y = 0; y < H; y++) for (let i = y * W * 4 + 3; i < (y + 1) * W * 4; i += 4) if (d[i]) { a = Math.min(a, y); b = y + 1; break; }
    if (b <= a) return { y: 0, h: 0, data: '' };
    const part = d.subarray(a * W * 4, b * W * 4); let s = ''; for (let i = 0; i < part.length; i += 32768) s += String.fromCharCode(...part.subarray(i, i + 32768));
    return { y: a, h: b - a, data: btoa(s) };
  }, [t.words, t.place, crowded, W, H]);
  cards.push({ y: c.y, h: c.h, rgba: Buffer.from(c.data, 'base64') });
}

// 6. every frame, by its number: nothing is dropped, doubled or a frame late
class Frames { // a shot's pictures in order, from one moment on
  constructor(video, from) {
    this.first = Math.round(from * film.fps); this.n = this.first - 1; this.last = Buffer.alloc(W * H * 3);
    const seek = Math.max(0, (this.first - .5) / film.fps);
    this.child = spawn('ffmpeg', ['-loglevel', 'error', '-ss', seek.toFixed(5), '-i', video, '-an', '-vf', `fps=${film.fps},scale=${W}:${H}:force_original_aspect_ratio=decrease:flags=lanczos,pad=${W}:${H}:-1:-1`, '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], { stdio: ['ignore', 'pipe', 'inherit'] });
    this.pipe = this.child.stdout[Symbol.asyncIterator](); this.rest = null;
  }
  async at(t) { const want = Math.round(t * film.fps); while (this.n < want) { const f = await this.next(); if (!f) break; this.last = f; this.n++; } return this.last; }
  async next() {
    const size = W * H * 3, frame = Buffer.allocUnsafe(size); let have = 0;
    while (have < size) {
      if (!this.rest || !this.rest.length) { const got = await this.pipe.next(); if (got.done) return null; this.rest = got.value; }
      const n = Math.min(size - have, this.rest.length); this.rest.copy(frame, have, 0, n); this.rest = this.rest.subarray(n); have += n;
    }
    return frame;
  }
  stop() { this.child.kill('SIGKILL'); this.child.stdout.destroy(); }
}
const total = Math.round(film.seconds * film.fps), open = new Map(), out = Buffer.alloc(W * H * 3), small = [], part = `${base}.part.mp4`;
const enc = spawn('ffmpeg', ['-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', `${W}x${H}`, '-r', String(film.fps), '-i', '-', '-i', wav, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '192k', '-metadata', `title=${film.title}`, '-movflags', '+faststart', part], { stdio: ['pipe', 'inherit', 'inherit'] });
const done = once(enc, 'close');
const picture = async p => { if (!open.has(p.clip)) open.set(p.clip, new Frames(shots[film.clips[p.clip].file].video, p.t)); return open.get(p.clip).at(p.t); };
for (let f = 0; f < total; f++) {
  const now = F.at(film, f / film.fps), a = await picture(now.main), b = now.under ? await picture(now.under) : null;
  for (const [k, s] of open) if (k !== now.main.clip && (!now.under || k !== now.under.clip)) { s.stop(); open.delete(k); }
  F.paint(out, W, H, now, a, b);
  for (const t of now.titles) F.letter(out, W, H, cards[t.k], t.alpha);
  F.shut(out, now.close);
  if (!enc.stdin.write(Buffer.from(out))) await once(enc.stdin, 'drain');
  if (f % film.fps === 0) process.stdout.write(`\r${f / film.fps} s of ${film.seconds.toFixed(1)} s`);
}
for (const s of open.values()) s.stop();
enc.stdin.end();
if ((await done)[0]) fail('ffmpeg could not write the film');
renameSync(part, outFile);

// 7. the whole edit on one page: a picture from each shot, the sound, the beats, the titles
const wave = Array.from({ length: 1400 }, (_, i) => { let m = 0; const a = Math.floor(i * heard.left.length / 1400), b = Math.floor((i + 1) * heard.left.length / 1400); for (let k = a; k < b; k += 7) m = Math.max(m, Math.abs(heard.left[k])); return +m.toFixed(3); });
const stills = film.clips.map((c, i) => { const n = film.clips[i + 1], mid = (c.at + (n ? n.at : film.seconds)) / 2; return 'data:image/jpeg;base64,' + ffmpeg('-ss', mid.toFixed(3), '-i', outFile, '-frames:v', '1', '-vf', 'scale=480:-2', '-f', 'image2pipe', '-c:v', 'mjpeg', '-q:v', '3', '-').toString('base64'); });
await tab.setViewportSize({ width: 1500, height: 620 });
const page = await tab.evaluate(async ([film, wave, stills, ratio]) => {
  const S = 2, cv = document.createElement('canvas'); cv.width = 1500 * S; cv.height = 470 * S; const x = cv.getContext('2d'); x.scale(S, S);
  const X = t => 50 + 1400 * t / film.seconds, white = '#f2f2ee', dim = 'rgba(242,242,238,.42)', gold = '#ffc24a'; x.fillStyle = '#0d0e12'; x.fillRect(0, 0, 1500, 470);
  const text = (s, a, b, px, col, w) => { x.font = `${px}px "DejaVu Sans","Segoe UI",sans-serif`; x.fillStyle = col; x.fillText(s, a, b, w); };
  text(film.title, 50, 40, 20, white); text(`${film.seconds.toFixed(1)} seconds, ${film.clips.length} shots`, 50, 62, 13, dim);
  for (let i = 0; i < film.clips.length; i++) {
    const c = film.clips[i], a = X(c.at), b = X(i + 1 < film.clips.length ? film.clips[i + 1].at : film.seconds), im = new Image(); im.src = stills[i]; await im.decode();
    const h = 150, w = b - a - 3, k = Math.max(w / im.width, h / im.height); x.save(); x.beginPath(); x.rect(a, 84, w, h); x.clip(); x.drawImage(im, a + (w - im.width * k) / 2, 84 + (h - im.height * k) / 2, im.width * k, im.height * k); x.restore();
    text(`${i + 1}  ${c.file.replace(/\.[^.]*$/, '')}`, a, 252, 12, white, w); if (i && c.join !== 'cut') text(c.join, a, 268, 11, gold, w);
    x.strokeStyle = gold; x.lineWidth = 1.5; if (i) { x.beginPath(); x.moveTo(a - 1.5, 78); x.lineTo(a - 1.5, 392); x.stroke(); }
    if (c.hit > c.at + .1) { x.fillStyle = gold; x.beginPath(); x.arc(X(c.hit), 292, 5, 0, 7); x.fill(); }
  }
  x.strokeStyle = dim; x.lineWidth = 1; for (const b of film.beats) { x.beginPath(); x.moveTo(X(b), 284); x.lineTo(X(b), 300); x.stroke(); }
  x.strokeStyle = white; x.beginPath(); wave.forEach((v, i) => { const h = Math.max(.6, v * 40); x.moveTo(50.5 + i, 348 - h); x.lineTo(50.5 + i, 348 + h); }); x.stroke();
  for (const t of film.titles) { const low = t.place === 'caption' ? 418 : 402; x.fillStyle = t.place === 'caption' ? dim : white; x.fillRect(X(t.t), low - 1, X(t.t + t.dur) - X(t.t) - 2, 2); text(t.words.replace(/\|/g, ' '), X(t.t), low + 12, 10, white, Math.max(40, X(t.t + t.dur) - X(t.t))); }
  text(`${film.beats.length ? 'Ticks are the music\'s beats. ' : ''}Gold lines are cuts${film.clips.some(c => c.hit > c.at + .1) ? '; gold dots are moments put on a beat' : ''}.`, 50, 456, 11, dim);
  return cv.toDataURL('image/png');
}, [film, wave, stills, W / H]);
writeFileSync(`${base}.sheet.png`, Buffer.from(page.split(',')[1], 'base64'));
await browser.close();
console.log(`\nwrote ${outFile}: ${total} frames at ${film.fps} a second, ${W}x${H}\nwrote ${base}.sheet.png${said.length ? ` and ${base}.srt` : ''}`);
