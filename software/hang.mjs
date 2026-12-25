// A solid 3D figure in a painted 2.5D world.
//
//   node software/hang.mjs OUTDIR [--shot examples/software/dusk_hung.kos] [--at 0.5,2.7,5.2] [--size 1600x900]
//
// Writes OUTDIR/fNNNN.jpg, 12 drawings a second (each is held for two frames of a 24 fps film), or
// with --at only the moments asked for. The shot has two workflows. `main` gives the figure's scene,
// with a camera that follows the painted world's, and the style that lights him from the painted sun
// (std/anime_hang.kos). `plans` gives the world and where its drawings land (std/anime_planes.kos).
// software/player.html draws the figure on nothing, and software/planes.js lays him on the ground.
// Needs KOSIKA_NATIVE (or kosika-native on PATH) and Playwright.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..'), args = process.argv.slice(2), out = args[0];
if (!out || out.startsWith('--')) { console.error('usage: node software/hang.mjs OUTDIR [--shot file.kos] [--at 0.5,2.7] [--size 1600x900]'); process.exit(2); }
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const [W, H] = opt('--size', '1600x900').split('x').map(Number), at = opt('--at', ''), shot = opt('--shot', join(root, 'examples/software/dusk_hung.kos'));
const kos = process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-hang-'));
const run = (workflow) => JSON.parse(execFileSync(kos, ['run', shot, '--workflow', workflow, '--json'], { cwd: work, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'inherit'] }));
const man = run('main'), plan = run('plans'), problems = [...man.problems, ...plan.problems];
if (problems.length) { console.error('Kosika found problems:\n  ' + problems.join('\n  ')); process.exit(1); }

const json = (v) => JSON.stringify(v).replace(/</g, '\\u003c'), read = (f) => readFileSync(join(here, f), 'utf8');
for (const f of ['painted.js', 'sculpt.js', 'figure.js', 'life.js', 'wardrobe.js', 'cloth.js', 'city.js', 'country.js', 'styles.js', 'world.js', 'stage.js', 'planes.js']) writeFileSync(join(work, f), read(f));
writeFileSync(join(work, 'styles_data.js'), read('styles_data.js') + `\n;window.KosikaStyleData.push(${json(man.style)});window.__still=true;window.KS_SS=1.5;`);
writeFileSync(join(work, 'player.html'), read('player.html')
  .replace('<script id="scene" type="application/json"></script>', () => `<script id="scene" type="application/json">${json({ scene: man.scene, problems: [] })}</script>`)
  .replace('</body>', () => ['world.js', 'stage.js', 'planes.js'].map(f => `<script src="${f}"></script>`).join('') + '</body>'));

const { chromium } = await import('playwright');
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }), page = await browser.newPage();
page.on('pageerror', e => { console.error(e.message); process.exitCode = 1; });
await page.goto(pathToFileURL(join(work, 'player.html')).href);
await page.waitForFunction(() => window.KS && window.KS.ready && window.KosikaPlanes);
await page.evaluate(({ plan, W, H }) => {
  const c = document.createElement('canvas'); c.width = W; c.height = H; const ctx = c.getContext('2d'), u = H / 100, sky = plan.world.sky;
  const wide = KosikaPlanes.open(plan.world, plan.wide, W, H, { grow: 1.3 }), near = KosikaPlanes.open(plan.world, plan.near, W, H, { grow: 1.2 });
  const n = plan.wide.frames.length, cut = n * (plan.wide.frames[1].t - plan.wide.frames[0].t);
  const tone = (h, a) => `rgba(${[1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)).join(',')},${a})`;
  window.draw = (i) => {
    const close = i >= n, film = close ? plan.near : plan.wide, k = close ? i - n : i, f = film.frames[k], t = f.t + (close ? cut : 0);
    const fig = KS.cutout(t + 1e-4, W, H), x = fig.getContext('2d'), sun = [W / 2 + (sky.sun_x - plan.world.width / 2 + f.spots[0].slide) * u, sky.sun_y * u];
    const shade = document.createElement('canvas'); shade.width = W; shade.height = H; const s = shade.getContext('2d'); s.drawImage(fig, 0, 0); s.globalCompositeOperation = 'source-in'; s.fillStyle = '#12060f'; s.fillRect(0, 0, W, H);
    // the air between him and the lens glows towards the sun, as it does over everything else
    x.globalCompositeOperation = 'source-atop'; const g = x.createRadialGradient(...sun, 0, ...sun, W * 0.36); g.addColorStop(0, tone(sky.horizon, close ? 0.26 : 0.30)); g.addColorStop(1, tone(sky.horizon, 0)); x.fillStyle = g; x.fillRect(0, 0, W, H);
    (close ? near : wide).frame(ctx, k, { grade: plan.grade, ground: true, over: (o) => {
      if (!close) { // his shadow falls towards us, away from the sun: his own outline laid down on the ground
        const me = f.spots[film.planes.findIndex(p => p.name === 'figure')], foot = (plan.world.horizon + (plan.foot - plan.world.horizon) * me.grow) * u, lean = (sun[0] - W / 2) / W * 0.8;
        o.save(); o.beginPath(); o.rect(0, foot - 0.6 * u, W, H); o.clip(); o.globalAlpha = 0.62; o.filter = `blur(${0.35 * u}px)`; o.transform(1, 0, lean, -0.42, -lean * foot, foot * 1.42); o.drawImage(shade, 0, 0); o.restore();
      }
      o.drawImage(fig, 0, 0);
    } }, f.t);
    return c.toDataURL('image/jpeg', 0.95);
  };
}, { plan, W, H });
const all = plan.wide.frames.length + plan.near.frames.length, picks = at ? at.split(',').map(t => Math.round(+t * 12)) : Array.from({ length: all }, (_, i) => i);
mkdirSync(out, { recursive: true });
for (const i of picks) writeFileSync(join(out, `f${String(i).padStart(4, '0')}.jpg`), Buffer.from((await page.evaluate(i => window.draw(i), i)).split(',')[1], 'base64'));
await browser.close(); rmSync(work, { recursive: true, force: true });
console.log(`hang ok: ${picks.length} drawings, no problems found, in ${out}`);
