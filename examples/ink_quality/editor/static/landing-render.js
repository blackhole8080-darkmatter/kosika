'use strict';
const LANDING_SOURCE='lantern-landing/1';
const LANDING_FOV=27;
const LANDING_TRACK=Object.freeze({from:[-.34,1.59,4.15],to:[.38,1.61,3.83],look:[0,1.41,-1.96]});
const LANDING_W=960, LANDING_H=540, LANDING_PAD=104;
const LANDING_LAYERS=[['distant','Rear wall and floor'],['set','Arch, window and lantern'],['figure-b','Far figure · amber'],['figure-a','Near figure · blue']];
let landingCards=null;
function landingScene(data){
  if(data.shot!=='landing'||!Array.isArray(data.parts)||data.parts.length<60||data.parts.length>160)throw Error('Kosika did not return the Lantern Landing scene.');
  const groups=LANDING_LAYERS.map(([id,name])=>({id,name,yaw:0,scale:1}));
  const parts=data.parts.map(p=>{
    const positions=p.mesh.vertices.map(v=>[v.x,v.y,v.z]),faces=p.mesh.faces.map(f=>[f.a,f.b,f.c]);
    return {layerId:p.layer,name:p.name,color:p.color,lit:p.lit,positions,faces,normals:p.smooth?chairNormals(positions,faces):null};
  });
  return {groups,parts,landing:true};
}
function landingFace(part,f,cam,same,source){
 const [a,b,c]=f.map(i=>part.positions[i]);
 const ab=b.map((v,i)=>v-a[i]),ac=c.map((v,i)=>v-a[i]);
 const vx=ab[1]*ac[2]-ab[2]*ac[1],vy=ab[2]*ac[0]-ab[0]*ac[2],vz=ab[0]*ac[1]-ab[1]*ac[0],d=Math.hypot(vx,vy,vz)||1;
 const blue=part.layerId==='figure-a',amber=part.layerId==='figure-b',cast=blue||amber;
 const L=blue?[-.63,.52,.59]:amber?[.54,.61,.58]:[-.34,.58,.73];
 const dot=n=>n[0]*L[0]+n[1]*L[1]+n[2]*L[2];
 const dots=part.normals&&same?f.map(i=>dot(part.normals[i])):null;
 const direct=dot([vx/d,vy/d,vz/d]);
 const tone=part.color, tint=blue?[.91,.99,1.087]:amber?[1.15,1.005,.88]:[1,1,1];
 const soft=(n,t)=>Math.min(1,Math.max(0,(n-t+.046)/.092));
 const light=(n)=>.61+.15*soft(n,.09)+.16*soft(n,.43)+.17*soft(n,.72);
 return (u,v,t,px,i)=>{
   const facing=dots?u*dots[0]+v*dots[1]+t*dots[2]:direct;
   const s=part.lit?light(cast?facing:Math.abs(facing)):1;
   px[i]=tone[0]*s*tint[0];px[i+1]=tone[1]*s*tint[1];px[i+2]=tone[2]*s*tint[2];
 };
}
function landingAtmosphere(ctx,cam,w,h){
  const glow=(pos,r,color)=>{const [x,y]=cam.point(pos)??[-500,-500];const d=ctx.createRadialGradient(x,y,0,x,y,r*h);d.addColorStop(0,color);d.addColorStop(1,'#0000');ctx.fillStyle=d;ctx.fillRect(0,0,w,h);};
  if(!meshState.hidden.has('set')){glow([-1.9,1.80,-2.9],.63,'#7fb3f44a');glow([1.95,1.955,-2.58],.59,'#f3a65f5c');}
  const v=ctx.createRadialGradient(w*.51,h*.45,h*.41,w*.51,h*.46,h*.94);v.addColorStop(0,'#0000');v.addColorStop(1,'#080b1562');ctx.fillStyle=v;ctx.fillRect(0,0,w,h);
}
function landingInk(pix,pick,w,h){
 const groups=meshState.groups;
 for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){
   const i=y*w+x,group=groups[pick[i]];
   if(!group?.id.startsWith('figure-'))continue;
   if(pick[i-1]!==pick[i]||pick[i+1]!==pick[i]||pick[i-w]!==pick[i]||pick[i+w]!==pick[i]){
     const j=i*4;pix.data[j]*=.45;pix.data[j+1]*=.48;pix.data[j+2]*=.55;
   }
 }
}
function getLandingCards(){
 const g=geometryCache.get(LANDING_SOURCE);if(!g)return;
 if(landingCards?.g===g)return landingCards;
 const state={t:meshState.cameraT,fov:meshState.fov,active:meshState.active,pick:meshState.pick};
 const layers=[];const camWidth=LANDING_W+2*LANDING_PAD,camHeight=LANDING_H+2*LANDING_PAD;
 try {
   meshState.cameraT=.5;meshState.fov=LANDING_FOV;meshState.active=true;
   // The first transparent-card pack is baked at the anchor. Shifting it never re-renders the mesh.
   for(const [id] of LANDING_LAYERS){
     if(!drawScene({clean:true,card:id}))throw Error('The depth cards exceeded the render budget.');
     const card=document.createElement('canvas');card.width=camWidth;card.height=camHeight;
     card.getContext('2d').drawImage(cv,0,0,camWidth,camHeight);
     const torso=meshState.parts.find(p=>p.layerId===id&&p.name==='Tailored coat');
     const center=torso?bounds([torso])[0]:[0,1.42,id==='set'?-2.45:-3.1];
     layers.push({id,card,center});
   }
   landingCards={g,layers};return landingCards;
 } finally {Object.assign(meshState,{cameraT:state.t,fov:state.fov,active:state.active,pick:state.pick});}
}
function drawLandingCards(frame){
 const viewport=$('depth-cards'),w=LANDING_W,h=LANDING_H,ctx=viewport.getContext('2d');
 if(viewport.width!==w||viewport.height!==h){viewport.width=w;viewport.height=h;}
 const layers=getLandingCards()?.layers;if(!layers)return false;
 const anchor=sceneCamera({...meshState,cameraT:.5,fov:LANDING_FOV},w,h);
 const t=frame<=19?frame/38:.5+(frame-19)/40;
 const target=sceneCamera({...meshState,cameraT:t,fov:LANDING_FOV},w,h);
 ctx.fillStyle='#292735';ctx.fillRect(0,0,w,h);
 for(const {id,card,center} of layers){
   if(meshState.hidden.has(id))continue;
   const a=anchor.point(center),b=target.point(center);if(!a||!b)continue;
   const scale=b[2]/a[2],x=b[0]-(a[0]+LANDING_PAD)*scale,y=b[1]-(a[1]+LANDING_PAD)*scale;
   ctx.drawImage(card,x,y,card.width*scale,card.height*scale);
 }
 landingAtmosphere(ctx,target,w,h);
 return true;
}
