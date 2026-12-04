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
  { pose: 'guard', x: 70, height: 34, facing: 1, armed: true },
  { pose: 'swing_up', x: 104, height: 34, facing: -1, armed: true },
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
    else if (s.shape === 'blade') { x.moveTo(-w / 2, -h / 2); x.lineTo(w / 2, -h / 2); x.lineTo(w / 2, h / 2 - w * 2); x.lineTo(0, h / 2); x.lineTo(-w / 2, h / 2 - w * 2); x.closePath(); }
    else if (s.shape === 'tri') { x.moveTo(0, -h / 2); x.lineTo(w / 2, h / 2); x.lineTo(-w / 2, h / 2); x.closePath(); }
    else if (s.shape === 'capsule' && TAPER[base(s.part)]) {
      // a drawn limb: wide at the joint it hangs from, narrower at the far end
      const [t0, t1] = TAPER[base(s.part)], up = base(s.part) === 'torso' ? 1 : -1;
      const a = w * t0 / 2, b = w * t1 / 2, y0 = up * (h / 2 - a), y1 = -up * (h / 2 - b);
      // three solid pieces, each filled on its own so no winding can cut a hole
      x.moveTo(-a, y0); x.quadraticCurveTo(-(a + b) / 2 * 1.06, (y0 + y1) / 2, -b, y1); x.lineTo(b, y1); x.quadraticCurveTo((a + b) / 2 * 1.06, (y0 + y1) / 2, a, y0); x.closePath(); x.fill();
      x.beginPath(); x.arc(0, y0, a, 0, 7); x.fill();
      x.beginPath(); x.arc(0, y1, b, 0, 7);
    }
    else x.roundRect(-w / 2, -h / 2, w, h, s.shape === 'capsule' ? Math.min(w, h) / 2 : 0.6 * u);
    x.fill(); x.restore();
  }
  // a part's long axis on screen, from the joint it hangs from (a) to its far end (b)
  function ends(s) {
    const t = -s.deg * Math.PI / 180, ax = -Math.sin(t), ay = Math.cos(t), half = s.h * u / 2, up = ['torso', 'neck', 'head'].includes(s.part) ? 1 : -1;
    return { a: [s.x * u + ax * half * up, s.y * u + ay * half * up], b: [s.x * u - ax * half * up, s.y * u - ay * half * up], ax: -ax * up, ay: -ay * up };
  }
  // drawing on top of the puppet: feet, a topknot and a sash streaming in the wind
  function dress(x, parts, a, t) {
    const by = (n) => parts.find(s => s.part === n), wind = a.facing; // hair and cloth stream behind, the way the figure moves
    for (const n of ['shin_l', 'shin_r']) {
      const s = by(n); if (!s) continue; const e = ends(s), L = s.w * u * 2.1;
      // the foot points the way the figure faces, square to the shin
      const fx = -e.ay * a.facing, fy = e.ax * a.facing, sgn = Math.sign(fx * a.facing) || 1;
      x.beginPath(); x.ellipse(e.b[0] + fx * L * 0.35 * sgn, e.b[1] + fy * L * 0.35 * sgn, L * 0.62, s.w * u * 0.42, Math.atan2(fy, fx), 0, 7); x.fill();
    }
    const h = by('head'), hip = by('hips');
    if (h) { // a topknot and a tail of hair
      const r = h.w * u / 2, cx = h.x * u, cy = h.y * u;
      x.beginPath(); x.arc(cx - a.facing * r * 0.25, cy - r * 1.05, r * 0.42, 0, 7); x.fill();
      ribbon(x, cx - a.facing * r * 0.3, cy - r * 1.05, -wind, r * 3.4, r * 0.55, t, 1.0);
    }
    if (hip) ribbon(x, hip.x * u, hip.y * u, -wind, hip.w * u * 3.2, hip.h * u * 0.6, t + 1.7, 1.6);
  }
  // a cloth tail from (x0, y0) streaming dir (+1 right, -1 left), waving with phase t
  function ribbon(x, x0, y0, dir, len, wide, t, droop) {
    const n = 14, top = [], bot = [];
    for (let i = 0; i <= n; i++) {
      const k = i / n, px = x0 + dir * len * k, wave = Math.sin(k * 5 + t) * wide * 0.7 * k, py = y0 + wave + droop * wide * k * k * 2;
      const wk = wide * (1 - k * 0.85);
      top.push([px, py - wk / 2]); bot.push([px, py + wk / 2]);
    }
    x.beginPath(); x.moveTo(...top[0]); top.forEach(p => x.lineTo(...p)); bot.reverse().forEach(p => x.lineTo(...p)); x.closePath(); x.fill();
  }
  const base = (n) => n.replace(/_[lr]$/, '');
  const TAPER = { torso: [0.9, 1.3], upper_arm: [1.35, 0.95], fore_arm: [1.15, 0.8], thigh: [1.4, 0.9], shin: [1.1, 0.65] };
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
    fx.fillStyle = sky.sun_hue; parts.forEach(s => shape(fx, s)); dress(fx, parts, a, k * 2.3);
    fx.globalCompositeOperation = 'source-atop';
    fx.save(); fx.translate(-dx / dl * off, -dy / dl * off);
    // the body: near-black with a hint of the sky's colour, lighter toward the sun side
    const body = fx.createLinearGradient(a.x * u - dx / dl * a.height * u * 0.3, 0, a.x * u + dx / dl * a.height * u * 0.3, 0);
    body.addColorStop(0, '#0d0710'); body.addColorStop(1, '#2a1420');
    fx.fillStyle = body; parts.forEach(s => shape(fx, s)); dress(fx, parts, a, k * 2.3);
    fx.restore();
    // no ink between the parts: a drawn figure is one flowing silhouette
    // the sun's glow wrapping round the edges facing it
    const glow = layer(), gx = glow.getContext('2d'); gx.filter = `blur(${u * 0.8}px)`; gx.drawImage(fig, 0, 0);
    ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.35; ctx.drawImage(glow, 0, 0); ctx.restore();
    ctx.drawImage(fig, 0, 0);
    masks.push(fig.getContext('2d').getImageData(0, 0, W, H).data);
    // the sword's edge catches the sun: a hot line down the blade and a glint at its point
    for (const b of parts.filter(s => s.part === 'blade')) {
      const t = -b.deg * Math.PI / 180, ax = -Math.sin(t), ay = Math.cos(t); // the blade's long axis on screen
      const bx = b.x * u, by = b.y * u, half = b.h * u / 2;
      ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.lineCap = 'round';
      ctx.strokeStyle = sky.sun_hue; ctx.lineWidth = u * 0.22; ctx.shadowColor = sky.sun_hue; ctx.shadowBlur = u * 1.2;
      ctx.beginPath(); ctx.moveTo(bx - ax * half * 0.9, by - ay * half * 0.9); ctx.lineTo(bx + ax * half * 0.85, by + ay * half * 0.85); ctx.stroke();
      const px = bx + ax * half, py = by + ay * half, gl = ctx.createRadialGradient(px, py, 0, px, py, u * 1.3);
      gl.addColorStop(0, 'rgba(255,250,230,0.9)'); gl.addColorStop(1, 'rgba(255,250,230,0)');
      ctx.fillStyle = gl; ctx.fillRect(px - u * 3, py - u * 3, u * 6, u * 6);
      ctx.restore();
    }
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
