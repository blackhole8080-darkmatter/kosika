// One style on a film, a website and a poster.
//
//   node software/styled.mjs OUTDIR [--style hologram] [--file examples/style/one_style.kos]
//        [--scene examples/software/courier.kos] [--wide 2.2] [--tall 7.4]
//
// Writes OUTDIR/film-wide.jpg, film-tall.jpg, website.html, website.png, poster.svg and poster.png.
// The file's `main` is given the style's name and the two frames, and gives back the film look, the
// page and the poster (std/style.kos). --wide and --tall are the moments of the scene to show.
// Needs KOSIKA_NATIVE (or kosika-native on PATH) and Playwright.
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), root = join(here, '..'), args = process.argv.slice(2), out = args[0];
if (!out || out.startsWith('--')) { console.error('usage: node software/styled.mjs OUTDIR [--style hologram] [--file one_style.kos] [--scene courier.kos] [--wide 2.2] [--tall 7.4]'); process.exit(2); }
const opt = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const name = opt('--style', 'hologram'), file = resolve(opt('--file', join(root, 'examples/style/one_style.kos'))), shot = resolve(opt('--scene', join(root, 'examples/software/courier.kos')));
const kos = process.env.KOSIKA_NATIVE || 'kosika-native', work = mkdtempSync(join(tmpdir(), 'kosika-styled-')), read = f => readFileSync(join(here, f), 'utf8');
const run = (source, input) => {
  writeFileSync(join(work, 'input.json'), JSON.stringify(input || {}));
  return JSON.parse(execFileSync(kos, ['run', source, '--json', ...(input ? ['--input', join(work, 'input.json')] : [])], { cwd: work, encoding: 'utf8', maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'inherit'] }));
};
const stop = problems => { if (problems.length) { console.error('Kosika found problems, so nothing was made:\n  ' + problems.join('\n  ')); process.exit(1); } };

const first = run(file, { ask: { name, picture: '', tall: '' } }); stop(first.problems);
const scene = run(shot); stop(scene.problems || []);
const json = v => JSON.stringify(v).replace(/</g, '\\u003c');
let page = read('player.html').replace('<script id="scene" type="application/json"></script>', () => `<script id="scene" type="application/json">${json(scene)}</script>`);
for (const f of ['painted.js', 'sculpt.js', 'figure.js', 'life.js', 'wardrobe.js', 'cloth.js', 'city.js', 'country.js', 'styles_data.js', 'styles.js'])
  page = page.replace(`<script src="${f}"></script>`, () => `<script>${read(f)}${f === 'styles_data.js' ? `\nwindow.KosikaStyleData=[...window.KosikaStyleData.filter(s=>s.name!==${json(first.film.name)}),${json(first.film)}];` : ''}</script>`);
page = page.replace('<head>', () => `<head><script>window.__still=true;window.KS_SS=1.5;window.KS_LOOK=${json(first.film.name)};</script>`);

let chromium; try { ({ chromium } = createRequire(import.meta.url)('playwright')); } catch { console.error('This needs Playwright: npm install playwright, then npx playwright install chromium'); process.exit(1); }
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
try {
  mkdirSync(out, { recursive: true });
  const p = await browser.newPage(); p.on('pageerror', e => { console.error(e.message); process.exitCode = 1; });
  await p.setContent(page); await p.waitForFunction(() => window.KS && window.KS.ready, null, { timeout: 120000 });
  const frame = (t, W, H) => p.evaluate(async ([t, W, H]) => {
    KS.renderAt(t, W, H); const img = new Image(); img.src = KS.png(); await img.decode();
    const c = document.createElement('canvas'); c.width = W; c.height = H; c.getContext('2d').drawImage(img, 0, 0, W, H); return c.toDataURL('image/jpeg', .9);
  }, [t, W, H]);
  const picture = await frame(Number(opt('--wide', 2.2)), 1200, 800), tall = await frame(Number(opt('--tall', 7.4)), 1600, 2400);
  for (const [n, d] of [['film-wide.jpg', picture], ['film-tall.jpg', tall]]) writeFileSync(join(out, n), Buffer.from(d.split(',')[1], 'base64'));
  // Kosika is given short names for the pictures, and the pictures go in afterwards.
  const made = run(file, { ask: { name, picture: 'kosika-picture', tall: 'kosika-tall' } }); stop(made.problems);
  const website = made.website.replace('kosika-picture', () => picture), poster = made.poster.replace('kosika-tall', () => tall);
  writeFileSync(join(out, 'website.html'), website); writeFileSync(join(out, 'poster.svg'), poster);
  await p.setViewportSize({ width: 1280, height: 860 }); await p.setContent(website); await p.screenshot({ path: join(out, 'website.png'), fullPage: true });
  await p.setViewportSize({ width: 1600, height: 2400 }); await p.setContent(`<style>body{margin:0}svg{display:block}</style>${poster}`); await p.screenshot({ path: join(out, 'poster.png') });
  console.log(`wrote ${out}: film, website and poster in the ${made.style} style`);
} finally { await browser.close(); rmSync(work, { recursive: true, force: true }); }
