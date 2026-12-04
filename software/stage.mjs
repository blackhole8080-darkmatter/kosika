// Kosika Anime Stage: cut-out figures in a painted world, as one frame.
//
//   node software/stage.mjs [out.png] [--check] [--words "..."]
//
// Kosika decides the world and where each figure stands, and checks the
// staging (std/anime_stage.kos, workflow as_stage). This script only paints:
// the world (software/world.js), then each figure as a backlit silhouette:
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
const words = wi >= 0 ? args[wi + 1] : 'dusk mountains fort banners cliff';
const out = args.find(a => a.endsWith('.png')) || join(root, 'stage.png');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-stage-'));
const W = 1600, H = 900;

// The first milestone's frame: a duel on a cliff at dusk, two original fighters.
const actors = [
  { pose: 'guard', x: 70, height: 34, facing: 1 },
  { pose: 'swing_up', x: 104, height: 34, facing: -1 },
];
const f = join(work, 'ask.json');
writeFileSync(f, JSON.stringify({ ask: { words, width: W, height: H, actors } }));
const stage = JSON.parse(execFileSync(kos, ['run', join(root, 'kosika/std/anime_stage.kos'), '--workflow', 'as_stage', '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
if (stage.problems.length) { console.error('Kosika found problems:\n  ' + stage.problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'world.js'), 'utf8')}</script></body>`);
const result = await page.evaluate(({ st, W, H }) => {
  const u = H / 100, sky = st.world.sky, sx = sky.sun_x * u, sy = sky.sun_y * u;
  const out = document.getElementById('c'), ctx = out.getContext('2d');
  const layer = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
  KosikaWorld.paint(ctx, st.world, W, H);
  const worldOnly = ctx.getImageData(0, 0, W, H).data.slice();
  function shape(x, s) {
    x.save(); x.translate(s.x * u, s.y * u); x.rotate(-s.deg * Math.PI / 180);
    const w = s.w * u, h = s.h * u;
    x.beginPath();
    if (s.shape === 'circle') x.ellipse(0, 0, w / 2, h / 2, 0, 0, 7);
    else if (s.shape === 'tri') { x.moveTo(0, -h / 2); x.lineTo(w / 2, h / 2); x.lineTo(-w / 2, h / 2); x.closePath(); }
    else x.roundRect(-w / 2, -h / 2, w, h, s.shape === 'capsule' ? Math.min(w, h) / 2 : 0.6 * u);
    x.fill(); x.restore();
  }
  const masks = [];
  st.actors.forEach((a, k) => {
    const parts = st.shapes.filter(s => s.actor === k).sort((p, q) => p.layer - q.layer);
    // contact shadow on the ground
    const fy = st.feet[k] * u, g = ctx.createRadialGradient(a.x * u, fy, 0, a.x * u, fy, a.height * u * 0.35);
    g.addColorStop(0, 'rgba(8,3,10,0.55)'); g.addColorStop(1, 'rgba(8,3,10,0)');
    ctx.save(); ctx.translate(0, fy); ctx.scale(1, 0.18); ctx.translate(0, -fy); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); ctx.restore();
    // rim: the silhouette in sunlight, then the dark body shifted away from the sun on top
    const fig = layer(), fx = fig.getContext('2d');
    const dx = sx - a.x * u, dy = sy - (fy - a.height * u * 0.6), dl = Math.hypot(dx, dy) || 1, off = u * 0.45;
    fx.fillStyle = sky.sun_hue; parts.forEach(s => shape(fx, s));
    fx.globalCompositeOperation = 'source-atop';
    fx.save(); fx.translate(-dx / dl * off, -dy / dl * off);
    // the body: near-black with a hint of the sky's colour, lighter toward the sun side
    const body = fx.createLinearGradient(a.x * u - dx / dl * a.height * u * 0.3, 0, a.x * u + dx / dl * a.height * u * 0.3, 0);
    body.addColorStop(0, '#0d0710'); body.addColorStop(1, '#2a1420');
    fx.fillStyle = body; parts.forEach(s => shape(fx, s));
    fx.restore();
    // ink lines between parts, so the arms read in front of the body
    fx.globalCompositeOperation = 'source-atop'; fx.strokeStyle = 'rgba(0,0,0,0.55)'; fx.lineWidth = u * 0.12;
    parts.forEach(s => { fx.save(); fx.translate(s.x * u, s.y * u); fx.rotate(-s.deg * Math.PI / 180); const w = s.w * u, h = s.h * u; fx.beginPath(); if (s.shape === 'circle') fx.ellipse(0, 0, w / 2, h / 2, 0, 0, 7); else fx.roundRect(-w / 2, -h / 2, w, h, s.shape === 'capsule' ? Math.min(w, h) / 2 : 0.6 * u); fx.stroke(); fx.restore(); });
    // the sun's glow wrapping round the edges facing it
    const glow = layer(), gx = glow.getContext('2d'); gx.filter = `blur(${u * 0.8}px)`; gx.drawImage(fig, 0, 0);
    ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.35; ctx.drawImage(glow, 0, 0); ctx.restore();
    ctx.drawImage(fig, 0, 0);
    masks.push(fig.getContext('2d').getImageData(0, 0, W, H).data);
  });
  // measures: each figure against the world behind it, and how much rim shows
  const lum = (d, i) => 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
  const fin = ctx.getImageData(0, 0, W, H).data;
  const measures = masks.map(m => {
    let n = 0, fig = 0, back = 0, rim = 0;
    for (let i = 0; i < m.length; i += 8) if (m[i + 3] > 200) { n++; fig += lum(fin, i); back += lum(worldOnly, i); if (lum(m, i) > 150) rim++; }
    return { contrast: n ? (back - fig) / n : 0, rim: n ? rim / n : 0, size: n };
  });
  return { png: out.toDataURL('image/png'), measures };
}, { st: stage, W, H });
await browser.close();

const fails = [];
result.measures.forEach((m, k) => {
  const who = `actor ${k + 1} (${actors[k].pose})`;
  if (m.contrast < 60) fails.push(`${who} is only ${m.contrast.toFixed(0)} of 255 darker than the world behind it, so it does not read as a silhouette`);
  if (m.rim < 0.03) fails.push(`${who} shows rim light on only ${(m.rim * 100).toFixed(1)}% of its body; at least 3% keeps the edge alive`);
  if (m.rim > 0.35) fails.push(`${who} is ${(m.rim * 100).toFixed(1)}% rim light, so it reads lit from the front, not backlit`);
});
if (fails.length && process.env.KOSIKA_KEEP_FAILED) writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64'));
if (fails.length) { console.error('stage problems:\n  ' + fails.join('\n  ')); process.exit(1); }
if (!check) { writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64')); console.log('wrote ' + out); }
console.log('stage ok: ' + result.measures.map((m, k) => `${actors[k].pose} ${m.contrast.toFixed(0)} darker than the world, ${(m.rim * 100).toFixed(1)}% rim`).join('; '));
