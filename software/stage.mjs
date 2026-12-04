// Kosika Anime Stage: cut-out figures in a painted world, as one frame.
//
//   node software/stage.mjs [out.png] [--check] [--words "..."]
//
// Kosika decides the world and where each figure stands, and checks the
// staging (std/anime_stage.kos, workflow as_stage). This script only paints,
// with software/stage.js: the world (software/world.js), then each figure as a backlit silhouette:
// dark against the glowing sky, with a rim of sunlight on the edges that face
// the sun, and a soft contact shadow where it meets the ground. Then it
// measures the frame: each figure must stand out from the world behind it,
// and its rim light must show.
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
const wi = args.indexOf('--words');
const words = wi >= 0 ? args[wi + 1] : 'dusk mountains fort banners cliff clash';
const out = args.find(a => a.endsWith('.png')) || join(root, 'stage.png');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-stage-'));
const W = 1600, H = 900;

// The first milestone's frame: a duel on a cliff at dusk, two original fighters.
const actors = [
  { pose: 'guard', x: 70, height: 34, facing: 1, armed: true },
  { pose: 'swing_up', x: words.includes('clash') ? 96 : 104, height: 34, facing: -1, armed: true },
];
const f = join(work, 'ask.json');
writeFileSync(f, JSON.stringify({ ask: { words, width: W, height: H, actors } }));
const stage = JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std/anime_stage.kos'), '--workflow', 'as_stage', '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
if (stage.problems.length) { console.error('Kosika found problems:\n  ' + stage.problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'world.js'), 'utf8')}</script><script>${readFileSync(join(here, 'stage.js'), 'utf8')}</script></body>`);
const result = await page.evaluate(({ st, W, H }) => {
  const out = document.getElementById('c'), ctx = out.getContext('2d');
  const { worldOnly, masks } = KosikaStage.paint(ctx, st, W, H);
  const measures = KosikaStage.measure(ctx, worldOnly, masks, W, H);
  return { png: out.toDataURL('image/png'), measures };
}, { st: stage, W, H });
await browser.close();

const fails = [];
result.measures.forEach((m, k) => {
  const who = `actor ${k + 1} (${actors[k].pose})`;
  if (m.contrast < 60) fails.push(`${who} is only ${m.contrast.toFixed(0)} of 255 darker than the world behind it, so it does not read as a silhouette`);
  if (m.rim < 0.03) fails.push(`${who} shows rim light on only ${(m.rim * 100).toFixed(1)}% of its body; at least 3% keeps the edge alive`);
  if (stage.lights.length && m.clashLit < 0.03) fails.push(`${who} catches the clash light on only ${(m.clashLit * 100).toFixed(1)}% of its body; the flash between the blades must light both fighters`);
  if (m.rim > 0.35) fails.push(`${who} is ${(m.rim * 100).toFixed(1)}% rim light, so it reads lit from the front, not backlit`);
});
if (fails.length && process.env.KOSIKA_KEEP_FAILED) writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64'));
if (fails.length) { console.error('stage problems:\n  ' + fails.join('\n  ')); process.exit(1); }
if (!check) { writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64')); console.log('wrote ' + out); }
console.log('stage ok: ' + result.measures.map((m, k) => `${actors[k].pose} ${m.contrast.toFixed(0)} darker than the world, ${(m.rim * 100).toFixed(1)}% rim` + (stage.lights.length ? `, ${(m.clashLit * 100).toFixed(1)}% lit by the clash` : '')).join('; '));
