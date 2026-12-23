'use strict';
// Onion skin: the drawing before and the drawing after, laid over the current one as tinted ink.
// It only reads what a shot already draws. To support another moving shot, add one row to onionShots().
const ONION_TINT={before:[255,104,84],after:[72,214,255]};
const ONION_REACH=[1,2,3,4,6];

// Index of the nth different drawing in one direction, or null past the end. Held drawings count once.
function onionNeighbour(keys,at,direction,reach){
 let seen=0;
 for(let i=at+direction;i>=0&&i<keys.length;i+=direction){
  if(keys[i]!==keys[i-direction]&&++seen===reach)return i;
 }
 return null;
}
// Ink is a pixel darker than its softened surroundings, so flat colour and light do not count.
function onionInk(sharp,soft){
 const ink=new Uint8ClampedArray(sharp.length/4);
 for(let i=0,p=0;p<ink.length;i+=4,p++)
  ink[p]=(soft[i]*3+soft[i+1]*6+soft[i+2]-sharp[i]*3-sharp[i+1]*6-sharp[i+2])/10*4;
 return ink;
}
// Keep only the ink that the current drawing does not already have in the same place.
function onionTint(out,ghost,current,tint){
 for(let p=0,i=0;p<ghost.length;p++,i+=4){
  const a=Math.max(0,ghost[p]-current[p]);if(a<28||a<=out[i+3])continue;
  out[i]=tint[0];out[i+1]=tint[1];out[i+2]=tint[2];out[i+3]=a;
 }
}
if(typeof module!=='undefined')module.exports={onionNeighbour,onionInk,onionTint};

const onion={on:false,reach:1,soft:null};
function onionShots(){return {
 [TURN_SOURCE]:{
  at:v=>v.turnIndex,keys:g=>g.frames.map((_,i)=>i),playing:()=>turnPlayback,
  draw:(v,i)=>drawWayfinderTurn({...v,turnIndex:i,turnGuides:false}),show:v=>drawWayfinderTurn(v),
 },
 [WITNESS_SOURCE]:{
  at:v=>v.witnessTime,keys:g=>g.motion?.slots,playing:()=>witnessPlayback,
  draw:(v,i)=>drawWitnessMotion({...v,witnessTime:i,witnessGuides:false}),show:v=>drawWitnessMotion(v),
 },
};}
function onionRead(canvas){
 const w=canvas.width,h=canvas.height,s=onion.soft||=document.createElement('canvas');s.width=w;s.height=h;
 const c=s.getContext('2d',{willReadFrequently:true});
 c.drawImage(canvas,0,0);const sharp=c.getImageData(0,0,w,h).data;
 c.filter='blur(5px)';c.drawImage(canvas,0,0);c.filter='none';
 return onionInk(sharp,c.getImageData(0,0,w,h).data);
}
function syncOnion(){
 const panel=$('onion-modes'),over=$('onion-overlay'),shot=session.workspace==='stage'?currentShot():null;
 const rule=shot&&onionShots()[shot.source],v=rule&&shotView(),g=rule&&geometryCache.get(shot.source);
 panel.hidden=!rule;over.hidden=true;if(!rule)return;
 const keys=g&&rule.keys(g),at=rule.at(v),ready=!!keys&&at!==null;
 $('onion-toggle').disabled=!ready;$('onion-toggle').setAttribute('aria-pressed',String(onion.on));
 $('onion-toggle').title=ready?'Show the drawings before and after this one':'Move the time slider first';
 $('onion-reach').disabled=!ready||!onion.on;
 if(!ready||!onion.on||rule.playing())return;
 const art=$('depth-cards');
 rule.draw(v,at);const current=onionRead(art);
 over.width=art.width;over.height=art.height;
 const ctx=over.getContext('2d'),layer=ctx.createImageData(over.width,over.height);
 for(const [side,direction] of [['before',-1],['after',1]]){
  const i=onionNeighbour(keys,at,direction,onion.reach);
  $(`onion-${side}`).classList.toggle('none',i===null);
  if(i!==null){rule.draw(v,i);onionTint(layer.data,onionRead(art),current,ONION_TINT[side]);}
 }
 ctx.putImageData(layer,0,0);
 rule.show(v); // the current drawing again, so the PNG export never holds a ghost
 over.hidden=false;
}
if(typeof window!=='undefined')window.addEventListener('DOMContentLoaded',()=>{
 $('onion-reach').replaceChildren(...ONION_REACH.map(n=>new Option(n===1?'1 drawing':`${n} drawings`,n)));
 $('onion-toggle').onclick=()=>{onion.on=!onion.on;syncOnion();};
 $('onion-reach').onchange=e=>{const n=+e.target.value;if(ONION_REACH.includes(n)){onion.reach=n;syncOnion();}};
});
