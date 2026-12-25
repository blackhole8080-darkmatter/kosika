// Export a Kosika Software scene to an MP4, frame by frame.
//
//   kosika-native run examples/software/first_short.kos --json > scene.json
//   node software/export.mjs scene.json kiran.mp4 [width] [height] [look] [--sound kiran.wav]
//
// look draws the same animation in another look: clay for the grey pass, or
// chalkboard, comic, painted or a film style (agni, chhaya, vira, rangoli, sandhya, nagari)
// for a styled pass. --sound lays a WAV file under the picture (software/sound.mjs makes one).
//
// Needs Node, Playwright (with its Chromium) and ffmpeg. Every frame is drawn
// by software/player.html at an exact time, so the video has no dropped or
// doubled frames. Without these tools, the player's "Record video" button
// saves a WebM in real time instead.
import { chromium } from 'playwright';
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const args = process.argv.slice(2), at = args.indexOf('--sound'), sound = at < 0 ? '' : args.splice(at, 2)[1];
if (at >= 0 && !sound) { console.error('--sound needs a WAV file'); process.exit(2); }
const [sceneFile, outFile = 'shot.mp4', w = '1280', h = '720', look = ''] = args;
if (!sceneFile) { console.error('usage: node software/export.mjs scene.json out.mp4 [width] [height] [look] [--sound file.wav]'); process.exit(2); }
const here = dirname(fileURLToPath(import.meta.url));
const data = JSON.parse(readFileSync(sceneFile, 'utf8'));
const scene = data.scene || data;
if (look) { scene.styled = scene.look; scene.look = look; }
if ((data.problems || []).length) console.warn('Kosika found problems:', data.problems.join('; '));
const page = readFileSync(join(here, 'player.html'), 'utf8')
  .replace('<script id="scene" type="application/json"></script>', `<script id="scene" type="application/json">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>`);
const dir = mkdtempSync(join(tmpdir(), 'kosika-export-'));
writeFileSync(join(dir, 'player.html'), page);
for (const f of ['painted.js', 'sculpt.js', 'figure.js', 'life.js', 'wardrobe.js', 'cloth.js', 'city.js', 'country.js', 'styles_data.js', 'styles.js']) writeFileSync(join(dir, f), readFileSync(join(here, f)));
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const tab = await browser.newPage({ viewport: { width: 1280, height: 900 } });
await tab.goto(pathToFileURL(join(dir, 'player.html')).href);
await tab.waitForFunction(() => window.KS && window.KS.ready);
const fps = scene.fps || 24, frames = Math.round(scene.seconds * fps);
for (let f = 0; f < frames; f++) {
  const png = await tab.evaluate(([s, W, H]) => { window.KS.renderAt(s, W, H); return window.KS.png(); }, [f / fps, +w, +h]);
  writeFileSync(join(dir, `f${String(f).padStart(5, '0')}.png`), Buffer.from(png.split(',')[1], 'base64'));
  if (f % fps === 0) process.stdout.write(`\r${(f / fps).toFixed(0)} s of ${scene.seconds} s`);
}
await browser.close();
execFileSync('ffmpeg', ['-loglevel', 'error', '-y', '-framerate', String(fps), '-i', join(dir, 'f%05d.png'), ...(sound ? ['-i', sound, '-c:a', 'aac', '-b:a', '192k', '-shortest'] : []), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', outFile]);
rmSync(dir, { recursive: true, force: true });
console.log(`\nwrote ${outFile}: ${frames} frames at ${fps} fps, ${w}x${h}`);
