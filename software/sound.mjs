// Give a Kosika Software scene its sound: Kosika reads the scene and plans it (std/software_sound.kos),
// and software/sound.js plays the plan into a WAV file. No recordings, no network.
//
//   kosika-native run examples/software/letter.kos --json > letter.json
//   node software/sound.mjs letter.json letter.wav
//   node software/export.mjs letter.json letter.mp4 1280 720 --sound letter.wav
//
// What the figures say goes into subtitles beside the sound; --voices speaks it too.
//
// A plan that is already made (a JSON file with "sound" in it) is played as it is. KOSIKA names the
// kosika-native program when it is not on the path.
import './voice.js';
import './sound.js';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2), voices = args.includes('--voices'), [file, out = 'sound.wav'] = args.filter(a => a !== '--voices');
if (!file) { console.error('usage: node software/sound.mjs scene.json out.wav [--voices]'); process.exit(2); }
let data = JSON.parse(readFileSync(file, 'utf8'));
if (!data.sound) {
  const dir = mkdtempSync(join(tmpdir(), 'kosika-sound-')), given = join(dir, 'scene.json');
  writeFileSync(given, JSON.stringify({ scene: data.scene || data }));
  const listener = join(dirname(fileURLToPath(import.meta.url)), '..', 'examples', 'software', 'sound.kos');
  try {
    data = JSON.parse(execFileSync(process.env.KOSIKA || 'kosika-native', ['run', listener, '--input', given, '--json'], { encoding: 'utf8', maxBuffer: 1 << 26 }));
  } finally { rmSync(dir, { recursive: true, force: true }); }
}
if ((data.problems || []).length) console.warn('Kosika found problems:', data.problems.join('; '));
writeFileSync(out, globalThis.KosikaSound.wav(globalThis.KosikaSound.render(voices ? data.sound : { ...data.sound, lines: [] })));
console.log(`wrote ${out}: ${data.sound.seconds} s, ${data.sound.sounds.length} sounds, ${(data.sound.lines || []).length} lines ${voices ? 'spoken' : 'as subtitles only'}`);
// the words as subtitles, beside the sound
if ((data.sound.lines || []).length) {
  const at = t => { const ms = Math.round(t * 1000), p = (v, n = 2) => String(v).padStart(n, '0'); return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`; };
  const subs = out.replace(/\.wav$/i, '') + '.srt', lines = [...data.sound.lines].sort((a, b) => a.t - b.t);
  writeFileSync(subs, lines.map((l, i) => `${i + 1}\n${at(l.t)} --> ${at(Math.min(l.t + Math.max(l.dur + .5, 1.2), lines[i + 1] ? lines[i + 1].t : Infinity))}\n${l.words}\n`).join('\n'));
  console.log(`wrote ${subs}`);
}
