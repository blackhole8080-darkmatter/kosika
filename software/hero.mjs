// Kosika hero shot: one face from words, with anime effects behind and in
// front of it, drawn as one frame.
//
//   node software/hero.mjs [out.png] [--check] [--flat]
//
// Kosika builds the face (std/face_planes.kos) and both effect layers
// (std/anime_fx.kos, workflow afx_layer), then decides the cinematic pass
// (std/anime_light.kos, workflow al_grade): which effects light the figure and
// how, god rays, haze and depth blur. It checks all of it; this script only
// paints: the backdrop, the softened back layer and rays, the figure lit by the
// effects, haze, the front layer with its near part out of focus, bloom, grade.
// Behind it all Kosika paints a world (std/anime_world.kos, workflow aw_world):
// sky, sun, mountain ranges, a fort with banners, mist and ground, painted by
// software/world.js. --flat paints without the cinematic pass and --no-world
// without the painted world, for before/afters.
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
const flat = args.includes('--flat');
const noWorld = args.includes('--no-world');
const out = args.find(a => a.endsWith('.png')) || join(root, 'hero.png');
const kos = process.env.KOSIKA_NATIVE || 'kosika-native';
const work = mkdtempSync(join(tmpdir(), 'kosika-hero-'));
const W = 1600, H = 900;

function run(mod, workflow, input) {
  const f = join(work, workflow + '.json');
  writeFileSync(f, JSON.stringify(input));
  return JSON.parse(execFileSync(kos, ['run', join(root, mod), '--workflow', workflow, '--input', f, '--json'], { cwd: work, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] }));
}
const el = (kind, x, y, size, angle, hue, t0, t1) => ({ kind, x, y, size, angle, hue, t0, t1 });

// The shot: Veer, three-quarter, at dusk. Behind him a hot glow, a ring and
// embers; in front a water ribbon sweeping past and a blade-light slash.
const face = run('kosika/std/face_planes.kos', 'face', { face: { name: 'Veer', words: 'broad warrior, square jaw, heavy brow, high cheekbones, long hair, full beard, thick moustache, brown skin, earrings, necklace', expression: 'resolve', yaw: 25, pitch: -4, light: 'dusk' } });
const cx = 100 * W / H / 2;
const backEls = [
  el('glow', cx + 4, 36, noWorld ? 110 : 62, 0, '#ff9a3c', 0, 1.6), // with a painted world, the sky carries most of the light
  el('shockwave_ring', cx + 2, 38, 84, 0, '#ffb15c', 0.1, 1.5),
  el('embers', cx - 46, 70, 70, 0, '#ffb347', 0, 1.6),
];
const frontEls = [
  el('water_ribbon', 6, 92, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 48, 74, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 100, 90, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 150, 72, 34, 0, '#3fb8ff', 0, 1.6),
  el('water_ribbon', 174, 80, 34, 0, '#3fb8ff', 0, 1.6),
  el('slash', cx + 46, 40, 56, -20, '#8fe6ff', 0.05, 1.5),
  el('sparks', cx + 60, 62, 46, 0, '#ffd27a', 0.1, 1.4),
];
const back = run('kosika/std/anime_fx.kos', 'afx_layer', { layer: { width: W, height: H, elements: backEls } });
const front = run('kosika/std/anime_fx.kos', 'afx_layer', { layer: { width: W, height: H, elements: frontEls } });
const grade = run('kosika/std/anime_light.kos', 'al_grade', { shot: { width: W, height: H, back: backEls, front: frontEls, haze: 0.35 } });

const world = noWorld ? null : run('kosika/std/anime_world.kos', 'aw_world', { ask: { words: 'dusk mountains fort banners', width: W, height: H, sun_x: cx + 4 } });

const problems = [...(world ? world.problems : []), ...face.problems, ...back.problems, ...front.problems, ...grade.problems];
if (problems.length) { console.error('Kosika found problems:\n  ' + problems.join('\n  ')); process.exit(1); }

const { chromium } = await import('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: W, height: H } });
// each effect layer, stopped at the moment of the shot, as a see-through picture
const T = 0.75;
async function still(svg) {
  await page.setContent(`<body style="margin:0;background:transparent">${svg}</body>`);
  await page.evaluate((t) => { const s = document.querySelector('svg'); s.pauseAnimations(); s.setCurrentTime(t); }, T);
  await page.waitForTimeout(100);
  return 'data:image/png;base64,' + (await page.screenshot({ omitBackground: true })).toString('base64');
}
const backPng = await still(back.svg), frontPng = await still(front.svg);
await page.setContent(`<body style="margin:0;background:#000"><canvas id=c width=${W} height=${H}></canvas><script>${readFileSync(join(here, 'face.js'), 'utf8')}</script><script>${readFileSync(join(here, 'world.js'), 'utf8')}</script></body>`);
const result = await page.evaluate(async ({ spec, backPng, frontPng, W, H, g, flat, world }) => {
  const load = (src) => new Promise((ok, bad) => { const im = new Image(); im.onload = () => ok(im); im.onerror = bad; im.src = src; });
  const [b, f] = await Promise.all([load(backPng), load(frontPng)]);
  const u = H / 100, box = { x: 0, y: 0, w: W, h: H };
  const layer = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
  const rgba = (h, a) => `rgba(${parseInt(h.slice(1, 3), 16)},${parseInt(h.slice(3, 5), 16)},${parseInt(h.slice(5, 7), 16)},${a})`;
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  // god rays: thin wedges from the strongest light behind the figure
  const rays = layer(), rc = rays.getContext('2d'), rx = g.rays_x * u, ry = g.rays_y * u;
  for (let i = 0; i < 46; i++) {
    const a = rnd() * Math.PI * 2, w = (0.004 + rnd() * 0.02) * Math.PI, len = W * (0.5 + rnd() * 0.7);
    const gr = rc.createRadialGradient(rx, ry, 0, rx, ry, len); gr.addColorStop(0, rgba(g.rays_hue, 0.55)); gr.addColorStop(1, rgba(g.rays_hue, 0));
    rc.fillStyle = gr; rc.beginPath(); rc.moveTo(rx, ry); rc.lineTo(rx + Math.cos(a - w) * len, ry + Math.sin(a - w) * len); rc.lineTo(rx + Math.cos(a + w) * len, ry + Math.sin(a + w) * len); rc.fill();
  }
  const lights = g.lights.map(l => ({ ...l, x: l.x * u, y: l.y * u, reach: l.reach * u }));
  function figure(withLight) {
    const c = layer(), x = c.getContext('2d');
    KosikaFace.draw(x, spec, box, { lights: withLight ? lights : [], vignette: world ? 0.2 : 0.55, under: (cc) => {
      if (world) KosikaWorld.paint(cc, world, W, H);
      cc.globalCompositeOperation = 'screen';
      if (withLight) { cc.filter = `blur(${g.back_blur * u}px)`; cc.drawImage(b, 0, 0, W, H); cc.filter = 'blur(4px)'; cc.globalAlpha = g.rays * 0.8; cc.drawImage(rays, 0, 0); }
      else cc.drawImage(b, 0, 0, W, H);
    } });
    return c;
  }
  const lit = figure(!flat), plain = flat ? lit : figure(false);
  const out = document.getElementById('c'), ctx = out.getContext('2d');
  ctx.drawImage(lit, 0, 0);
  if (!flat) {
    // air: haze rising from the ground, a little scatter around the light, faint rays over everything
    ctx.save(); ctx.globalCompositeOperation = 'screen';
    let hz = ctx.createLinearGradient(0, H, 0, H * 0.35); hz.addColorStop(0, rgba(g.haze_hue, g.haze * 0.42)); hz.addColorStop(1, rgba(g.haze_hue, 0));
    ctx.fillStyle = hz; ctx.fillRect(0, 0, W, H);
    hz = ctx.createRadialGradient(rx, ry, 0, rx, ry, H * 0.7); hz.addColorStop(0, rgba(g.haze_hue, g.haze * 0.16)); hz.addColorStop(1, rgba(g.haze_hue, 0));
    ctx.fillStyle = hz; ctx.fillRect(0, 0, W, H);
    ctx.filter = 'blur(6px)'; ctx.globalAlpha = g.rays * 0.1; ctx.drawImage(rays, 0, 0);
    ctx.restore();
    // front layer: sharp in the middle distance, out of focus near the bottom where it is close to us
    const sharp = layer(), sx = sharp.getContext('2d'); sx.drawImage(f, 0, 0, W, H);
    let m = sx.createLinearGradient(0, H * 0.7, 0, H * 0.9); m.addColorStop(0, 'rgba(0,0,0,1)'); m.addColorStop(1, 'rgba(0,0,0,0)');
    sx.globalCompositeOperation = 'destination-in'; sx.fillStyle = m; sx.fillRect(0, 0, W, H);
    const soft = layer(), so = soft.getContext('2d'); so.filter = `blur(${g.front_blur * u}px)`; so.drawImage(f, 0, 0, W, H); so.filter = 'none';
    m = so.createLinearGradient(0, H * 0.7, 0, H * 0.9); m.addColorStop(0, 'rgba(0,0,0,0)'); m.addColorStop(1, 'rgba(0,0,0,1)');
    so.globalCompositeOperation = 'destination-in'; so.fillStyle = m; so.fillRect(0, 0, W, H);
    ctx.drawImage(sharp, 0, 0); ctx.drawImage(soft, 0, 0);
    // bloom: only the brightest parts, spread wide
    const bl = layer(), bx = bl.getContext('2d'); bx.filter = 'brightness(0.6) contrast(2.8) blur(22px)'; bx.drawImage(out, 0, 0);
    ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.55; ctx.drawImage(bl, 0, 0); ctx.restore();
    // grade: cool shadows, a dark frame edge, film grain
    ctx.save(); ctx.globalCompositeOperation = 'soft-light'; ctx.fillStyle = 'rgba(30,70,110,0.22)'; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'multiply';
    // a painted world is part of the picture, so its frame edge is darkened less
    const vg = ctx.createRadialGradient(W * 0.5, H * 0.45, H * (world ? 0.5 : 0.35), W * 0.5, H * 0.5, W * 0.62); vg.addColorStop(0, '#ffffff'); vg.addColorStop(1, world ? '#8a6a72' : '#3a2a3a');
    ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H); ctx.restore();
    const im = ctx.getImageData(0, 0, W, H), d = im.data;
    for (let i = 0; i < d.length; i += 4) { const n = (rnd() - 0.5) * 14; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    ctx.putImageData(im, 0, 0);
  } else ctx.drawImage(f, 0, 0, W, H);
  // measures for the checks
  const cover = (im) => { const t = document.createElement('canvas'); t.width = W / 4; t.height = H / 4; const x = t.getContext('2d'); x.drawImage(im, 0, 0, t.width, t.height); const d = x.getImageData(0, 0, t.width, t.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 40) n++; return n / (t.width * t.height); };
  const px = (c) => c.getContext('2d').getImageData(0, 0, W, H).data;
  const a = px(lit), p = px(plain), o = px(out);
  let changed = 0, burnt = 0; const hist = new Array(256).fill(0);
  for (let i = 0; i < a.length; i += 16) {
    if (Math.abs(a[i] - p[i]) + Math.abs(a[i + 1] - p[i + 1]) + Math.abs(a[i + 2] - p[i + 2]) > 45) changed++;
    const l = Math.round(0.2126 * o[i] + 0.7152 * o[i + 1] + 0.0722 * o[i + 2]); hist[Math.min(255, l)]++; if (l > 250) burnt++;
  }
  const total = a.length / 16, at = (q) => { let s = 0; for (let k = 0; k < 256; k++) { s += hist[k]; if (s >= q * total) return k; } return 255; };
  // depth in the world: the air at the horizon against the ground near us, in the strip left of the figure
  const band = (y0, y1) => { const d = ctx.getImageData(0, y0 * H / 100, W * 0.14, (y1 - y0) * H / 100).data; let s = 0; for (let i = 0; i < d.length; i += 4) s += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; return s / (d.length / 4); };
  const depth = band(52, 58) - band(94, 99);
  return { png: out.toDataURL('image/png'), depth, back: cover(b), front: cover(f), litBy: changed / total, burnt: burnt / total, spread: at(0.95) - at(0.05) };
}, { spec: face, backPng, frontPng, W, H, g: grade, flat, world });
await browser.close();

// The checks: each layer shows, and the front layer leaves the face clear.
const fails = [];
if (result.back < 0.03) fails.push(`the back layer covers only ${(result.back * 100).toFixed(1)}% of the frame`);
if (result.front < 0.02) fails.push(`the front layer covers only ${(result.front * 100).toFixed(1)}% of the frame`);
if (result.front > 0.35) fails.push(`the front layer covers ${(result.front * 100).toFixed(1)}% of the frame and hides the figure`);
if (!flat) {
  if (result.litBy < 0.015) fails.push(`the effects' light changes only ${(result.litBy * 100).toFixed(1)}% of the frame, so the figure does not look lit by them`);
  if (result.burnt > 0.06) fails.push(`${(result.burnt * 100).toFixed(1)}% of the frame is burnt to white; the most is 6%`);
  if (result.spread < 110) fails.push(`the frame's light-to-dark spread is only ${result.spread} of 255, so the haze has washed it out`);
}
if (world && result.depth < 50) fails.push(`the horizon is only ${result.depth.toFixed(0)} of 255 brighter than the ground, so the world reads flat`);
if (fails.length && process.env.KOSIKA_KEEP_FAILED) writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64'));
if (fails.length) { console.error('hero shot problems:\n  ' + fails.join('\n  ')); process.exit(1); }
if (!check) { writeFileSync(out, Buffer.from(result.png.split(',')[1], 'base64')); console.log('wrote ' + out); }
console.log(`hero shot ok: back layer ${(result.back * 100).toFixed(1)}%, front layer ${(result.front * 100).toFixed(1)}% of the frame` + (world ? `; horizon ${result.depth.toFixed(0)} brighter than the ground` : '') + (flat ? '' : `; effects light ${(result.litBy * 100).toFixed(1)}% of it, ${(result.burnt * 100).toFixed(1)}% burnt, spread ${result.spread}`));
