'use strict';
// Saved project model. Runtime workspace, panel layout and renderer state live elsewhere.
const SCHEMA = 'kosika-stage/2';
const MAX_SHOTS = 12;
const FIXTURES = Object.freeze({
  'wayfinder-turn/1': { name: 'The Wayfinder: Turn', caption: 'Front, three-quarter and profile · depth construction', mode: 'poster', initial: 0 },
  'body-construction/1': { name: 'The Wayfinder', caption: 'Standing character construction · two proportional builds', mode: 'poster', initial: 50 },
  'witness-portrait/1': { name: 'The Witness', caption: 'Portrait expression · painterly lighting and edge print', mode: 'poster', initial: 50 },
  'after-the-last-tram/1': { name: 'After the Last Tram', caption: 'Night rain · transit roofs and shared energy print', mode: 'poster', initial: 50 },
  'slipstream-courier/1': { name: 'Slipstream Courier', caption: 'Aerial city chase · six depth cards and energy print', mode: 'poster', initial: 50 },
  'ember-gate-poster/1': { name: 'Ember Gate', caption: 'Epic fantasy · five depth cards and pencil / ink finish', mode: 'poster', initial: 50 },
  'windward-poster/1': { name: 'Windward', caption: 'Original portrait poster · five depth cards', mode: 'poster', initial: 50 },
  'lantern-landing/1': { name: 'Lantern Landing', caption: 'Human staging · 2.5D cards and 3D scene', mode: 'track', initial: 50, fov: 27 },
  'prison-recognition/1': { name: 'Recognition · Prison corridor', caption: 'Psycho Society · 2D anime staging study', mode: 'plate', initial: 0 },
  'prison-corridor/1': { name: 'Threshold', caption: 'Corridor dolly · test scene', mode: 'track', initial: 0 },
  'moss-chair/1': { name: 'Moss Reading Chair', caption: 'Original upholstery study', mode: 'perspective', initial: -30 },
  'cartographer-studio/1': { name: 'Cartographer’s studio', caption: 'Studio orbit · test scene', mode: 'perspective', initial: -24 },
});
const clone = p => JSON.parse(JSON.stringify(p));
const fixture = key => Object.hasOwn(FIXTURES,key) ? FIXTURES[key] : null;
const shotID = () => `shot-${crypto.randomUUID()}`;
const makeShot = (source, id = shotID()) => ({ id, source, name: fixture(source).name, camera: { position: fixture(source).initial, fov: fixture(source).fov??55 } });
const makeProject = (name, shots = []) => ({ schema: SCHEMA, name, shots });
function inRange(value, lo, hi) { return typeof value === 'number' && Number.isFinite(value) && value >= lo && value <= hi; }
function validName(value) { return typeof value === 'string' && value.trim().length > 0 && value.length <= 60; }
function validate(data) {
  if (data?.schema === 'kosika-stage/1' && data.shot === 'threshold' && data.source === 'prison-corridor/1') {
    const s = makeShot(data.source, 'threshold'); s.camera = { position: data.camera?.travel, fov: data.camera?.fov };
    data = makeProject('Threshold project', [s]);
  }
  if (data?.schema !== SCHEMA || !validName(data.name) || !Array.isArray(data.shots) || data.shots.length > MAX_SHOTS) throw Error('This is not a supported Kosika project.');
  const ids = new Set();
  const shots = data.shots.map(raw => {
    const f = fixture(raw?.source);
    if (!f || !validName(raw.name) || !/^[a-z0-9-]{1,60}$/.test(raw.id || '') || ids.has(raw.id) || typeof raw.id !== 'string') throw Error('Invalid shot metadata.');
    const c = raw.camera;
    if (!inRange(c?.fov,25,90) || !(f.mode==='track' ? inRange(c?.position,0,100) : inRange(c?.position,-180,180))) throw Error('A saved camera is out of range.');
    ids.add(raw.id); return { id: raw.id, name: raw.name, source: raw.source, camera: { position: c.position, fov: c.fov } };
  });
  return makeProject(data.name, shots);
}

if (typeof module !== 'undefined' && module.exports) module.exports = { makeProject, makeShot, validate };
