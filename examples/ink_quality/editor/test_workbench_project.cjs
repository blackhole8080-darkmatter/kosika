'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { makeProject, makeShot, validate } = require('./static/workbench-project.js');
const corridor = () => makeShot('prison-corridor/1','threshold');
const studio = () => makeShot('cartographer-studio/1','studio');

test('v2 preserves ordered, stable IDs and independent per-shot camera values',()=>{
  const a=corridor(), b=studio(); a.camera.position=55; b.camera.position=-113;
  const doc=makeProject('Test',[b,a]); const saved=validate(JSON.parse(JSON.stringify(doc)));
  assert.deepEqual(saved,doc); assert.deepEqual(saved.shots.map(s=>s.id),['studio','threshold']);
});

test('v1 migration keeps the camera while giving the source a v2 shot',()=>{
  const doc=validate({schema:'kosika-stage/1',shot:'threshold',source:'prison-corridor/1',camera:{travel:38,fov:61}});
  assert.equal(doc.schema,'kosika-stage/2'); assert.deepEqual(doc.shots[0].camera,{position:38,fov:61});
});

test('UI selection and layout do not enter saved data',()=>{
  const doc=makeProject('Test',[studio()]); doc.inspectorOpen=false; doc.shots[0].layers=['desk'];
  assert.deepEqual(validate(doc),makeProject('Test',[studio()]));
});

test('rejects duplicate keys, unknown sources, invalid bounds, and future schema',()=>{
  assert.throws(()=>validate(makeProject('Test',[studio(),studio()])),/shot metadata/);
  assert.throws(()=>validate(makeProject('Test',[{...studio(),source:'constructor'}])),/shot metadata/);
  assert.throws(()=>validate(makeProject('Test',[{...corridor(),camera:{position:101,fov:55}}])),/out of range/);
  assert.throws(()=>validate({schema:'kosika-stage/99',name:'Test',shots:[]}),/not a supported/);
});
