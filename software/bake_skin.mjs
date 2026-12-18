// Bake a body Kosika bound to the stickman (examples/software/bind_person.kos) into a script the
// viewport loads: software/skin_<name>.js sets window.KosikaSkins[name].
//   node software/bake_skin.mjs bound.json person
import { readFileSync, writeFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const [src, name] = process.argv.slice(2);
const raw = readFileSync(src, 'utf8'), body = raw.slice(raw.indexOf('{'));
// the run prints a trace line after the JSON: read only up to the closing brace of the first object
const d = JSON.parse(body.slice(0, body.lastIndexOf('}') + 1));
const out = d.skin || d;
if ((d.problems || []).length) { console.error('Kosika found problems:', d.problems.join('; ')); process.exit(1); }
const file = join(dirname(fileURLToPath(import.meta.url)), `skin_${name}.js`);
writeFileSync(file, `// Baked by software/bake_skin.mjs from examples/software/bind_person.kos (std/software_skin.kos).\nwindow.KosikaSkins=window.KosikaSkins||{};window.KosikaSkins[${JSON.stringify(name)}]=${JSON.stringify(out)};\n`);
console.log('wrote', file, out.points.length / 3, 'points', out.tris.length / 3, 'triangles');
