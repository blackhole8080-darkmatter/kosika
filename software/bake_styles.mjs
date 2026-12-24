// Writes the film styles Kosika made and checked (std/anime_styles.kos) into the viewport.
//
//   kosika-native run examples/software/film_styles.kos --json > styles.json
//   node software/bake_styles.mjs styles.json
import { readFileSync, writeFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const file = process.argv[2];
if (!file) { console.error('usage: node software/bake_styles.mjs styles.json'); process.exit(2); }
const { styles, problems } = JSON.parse(readFileSync(file, 'utf8'));
if (problems.length) { console.error('Kosika found problems, so nothing was written: ' + problems.join('; ')); process.exit(1); }
const out = join(dirname(fileURLToPath(import.meta.url)), 'styles_data.js');
writeFileSync(out, '// Written by software/bake_styles.mjs from std/anime_styles.kos. Change the styles there.\nwindow.KosikaStyleData=' + JSON.stringify(styles) + ';\n');
console.log(`wrote ${out}: ${styles.map(s => s.name).join(', ')}`);
