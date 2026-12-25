// Kosika Software: a poster from one moment of a scene.
//
//   node software/poster.mjs courier.json poster.png --at 7.4 --title "THE WIND|COURIER"
//        [--line "a short film made with Kosika"] [--look nagari] [--size 1600x2400]
//        [--eye -0.65,10.5,16.3] [--aim 0.1,11.3,13] [--fov 66]     another camera, only for the poster
//
// The picture is the viewport's own drawing at poster size. The title is set in Kosika's own
// block capitals (software/lettering.js): "|" starts a new line, and every line fills the width.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2), flags = {}, files = [];
for (let i = 0; i < args.length; i++) args[i].startsWith('--') ? flags[args[i].slice(2)] = args[++i] : files.push(args[i]);
if (files.length !== 2) { console.error('use: node poster.mjs scene.json poster.png --at SECONDS --title "WORDS|WORDS"'); process.exit(2); }
const [scene, out] = files, [W, H] = (flags.size || '1600x2400').split('x').map(Number), nums = s => s && s.split(',').map(Number);
if (!(W > 0 && H > 0 && W <= 4096 && H <= 4096)) { console.error('--size is WIDTHxHEIGHT, each up to 4096'); process.exit(2); }
let chromium; try { ({ chromium } = createRequire(import.meta.url)('playwright')); } catch { console.error('This needs Playwright: npm install playwright, then npx playwright install chromium'); process.exit(1); }

const read = f => readFileSync(join(here, f), 'utf8');
let page = read('player.html').replace('<script id="scene" type="application/json"></script>', () => `<script id="scene" type="application/json">${readFileSync(scene, 'utf8').replace(/</g, '\\u003c')}</script>`);
for (const f of ['painted.js', 'sculpt.js', 'figure.js', 'life.js', 'wardrobe.js', 'cloth.js', 'city.js', 'country.js', 'styles_data.js', 'styles.js']) page = page.replace(`<script src="${f}"></script>`, () => `<script>${read(f)}</script>`);
const start = { still: true, ss: 1.5, look: flags.look || null };
page = page.replace('<head>', () => `<head><script>window.__still=true;window.KS_SS=1.5;${start.look ? `window.KS_LOOK=${JSON.stringify(start.look)};` : ''}</script><script>${read('lettering.js')}</script>`);

const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
try {
  const p = await browser.newPage(); const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.setContent(page); await p.waitForFunction(() => window.KS && window.KS.ready, null, { timeout: 120000 });
  const made = await p.evaluate(async ([t, W, H, eye, aim, fov, title, line, look]) => {
    if (eye && aim) window.__camOverride = () => ({ eye, look: aim, fov: fov || 50, roll: 0 });
    const info = KS.renderAt(t, W, H), img = new Image(); img.src = KS.png(); await img.decode();
    const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d'); x.drawImage(img, 0, 0, W, H);
    const S = (window.KosikaStyleData || []).find(s => s.name === (info.style || look)) || { ink: '#0a0614', paper: '#fff8e2', accent: '#e0301e', hero: { cloth: '#d81f3c' } };
    const m = W * .07, rows = title ? title.split('|') : [], sizes = rows.map(r => Math.min(H * .15, (W - 2 * m) / KosikaLettering.measure(r) * 6.6)), gap = H * .012; let y = H - m * .9 - (line ? H * .035 : 0);
    if (rows.length) { const g = x.createLinearGradient(0, H * .62, 0, H); g.addColorStop(0, S.ink + '00'); g.addColorStop(.55, S.ink + '8c'); g.addColorStop(1, S.ink + 'e6'); x.fillStyle = g; x.fillRect(0, H * .62, W, H * .38); }
    for (let i = rows.length - 1; i >= 0; i--) { KosikaLettering.draw(x, rows[i], { x: m, y, width: W - 2 * m, height: sizes[i], fill: i % 2 ? S.paper : S.hills ? S.hills[2] : S.paper, ink: S.ink, shade: S.hero.cloth }); y -= sizes[i] + gap; }
    if (line) { const h = H * .013, w = KosikaLettering.measure(line) * h / 7; KosikaLettering.draw(x, line, { x: (W - w) / 2, y: H - m * .75, width: w, height: h, fill: S.paper }); }
    return { png: c.toDataURL('image/png'), style: info.style || null, said: document.getElementById('problems').textContent };
  }, [Number(flags.at || 0), W, H, nums(flags.eye), nums(flags.aim), Number(flags.fov) || null, flags.title || '', flags.line || '', flags.look || '']);
  if (errors.length) { console.error(errors.join('\n')); process.exitCode = 1; }
  writeFileSync(out, Buffer.from(made.png.split(',')[1], 'base64'));
  console.log(`wrote ${out}: ${W} x ${H}${made.style ? ', ' + made.style : ''}${made.said ? '. ' + made.said : ''}`);
} finally { await browser.close(); }
