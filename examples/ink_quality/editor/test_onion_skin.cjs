'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {onionNeighbour,onionInk,onionTint}=require('./static/onion-skin.js');

test('neighbours skip held drawings and stop at both ends',()=>{
 const held=[0,0,0,1,1,2,0,0];
 assert.equal(onionNeighbour(held,1,1,1),3);
 assert.equal(onionNeighbour(held,1,1,2),5);
 assert.equal(onionNeighbour(held,4,-1,1),2);
 assert.equal(onionNeighbour(held,1,-1,1),null);
 assert.equal(onionNeighbour(held,6,1,1),null);
});
test('only lines darker than their surroundings are ink',()=>{
 const soft=[200,200,200,255,200,200,200,255,40,40,40,255],sharp=[200,200,200,255,20,20,20,255,200,200,200,255];
 assert.deepEqual([...onionInk(sharp,soft)],[0,255,0]);
});
test('a line that has not moved leaves no ghost',()=>{
 const out=new Uint8ClampedArray(8);
 onionTint(out,[255,255],[255,0],[1,2,3]);
 assert.deepEqual([...out],[0,0,0,0,1,2,3,255]);
});
