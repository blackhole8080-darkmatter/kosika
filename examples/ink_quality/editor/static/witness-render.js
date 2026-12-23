'use strict';
const WITNESS_EXPRESSION=['resolve','unease'];
const WITNESS_ENERGY=0;
const wHead=new Path2D(witnessShape.hair);
const whNo=d=>new Path2D('M-100 -100H740V1000H-100Z '+d);
const wFaceNotHair=whNo(witnessShape.hair);
function witnessFaceValid(f){
 const within=(v,lo,hi)=>Number.isFinite(v)&&v>=lo&&v<=hi;
 const point=p=>p&&within(p.x,90,555)&&within(p.y,100,690);
 const center=p=>point(p)&&p.x===f.axis;
 const pair=p=>p&&point(p.left)&&point(p.right)&&p.left.y===p.right.y&&p.left.x<f.axis&&p.right.x>f.axis&&Math.abs((p.left.x+p.right.x)/2-f.axis)<1e-7;
 if(!f||!within(f.axis,290,360)||!within(f.width,280,380)||!within(f.height,410,520)||!within(f.iris,15,25))return false;
 if(!['crown','chin','noseRoot','noseTip','noseBase','lip'].every(k=>center(f[k]))||!['temple','cheek','jaw','chinCurve','eye','innerEye','outerEye','brow','noseWing','mouth','ear'].every(k=>pair(f[k])))return false;
 return f.crown.y<f.eye.left.y&&f.eye.left.y<f.noseTip.y&&f.noseTip.y<f.noseBase.y&&f.noseBase.y<f.lip.y&&f.lip.y<f.chin.y
  &&f.outerEye.left.x<f.eye.left.x&&f.eye.left.x<f.innerEye.left.x&&f.innerEye.left.y===f.eye.left.y&&f.outerEye.left.y===f.eye.left.y;
}
function witnessMasks(f,g){
 const regions=[
  [witnessShape.coat,315,761,307,242,.75], [witnessShape.neck,356,650,115,114,.69],
  [witnessShape.collar,347,731,192,132,.82], [g.face,f.axis,f.eye.left.y+21,f.width/2,f.height*.48,1],
  [witnessShape.hair,330,214,204,130,.76], [g.nose,f.axis,f.noseTip.y,49,76,.31],
 ].map(([d,x,y,rx,ry,weight])=>({path:new Path2D(d),x,y,rx,ry,weight,rotated:false}));
 return {regions,face:new Path2D(g.face),nose:new Path2D(g.nose),notFace:whNo(g.face),notNose:whNo(g.nose),notEyes:whNo(g.eyes)};
}
function witnessActingValid(acting){
 return Array.isArray(acting)&&acting.length===49&&acting.every((a,i)=>a&&a.index===i&&Math.abs(a.ms-i*1000/24)<1e-7
  &&a.shift>=0&&a.shift<=1&&a.blink>=0&&a.blink<=1&&a.upper>=-37&&a.upper<=3&&a.lower>=3&&a.lower<=32
  &&a.pupil>=8&&a.pupil<=11&&a.irisY>=-1&&a.irisY<=0&&a.mouth>=0&&a.mouth<=11);
}
async function witnessDecode(svg){
 const url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'})),i=new Image();
 try{i.src=url;await i.decode();return i;}finally{URL.revokeObjectURL(url);}
}
async function witnessScene(plan){
 const nums=(v,keys)=>v&&keys.every(k=>Number.isFinite(v[k]));
 if(plan.shot!=='witness'||!witnessFaceValid(plan.face)||!witnessActingValid(plan.acting)||plan.frames?.length!==40||plan.frames.some((f,i)=>f.index!==i||f.cards?.length!==5||f.cards.some(c=>!nums(c,['x','y','scale'])||Math.abs(c.x)>26||Math.abs(c.y)>17||c.scale<.92||c.scale>1.08))||plan.ink?.length!==360||plan.ink.some(p=>!nums(p,['x','y','r','alpha','color'])||Math.abs(p.x)>790||p.y<80||p.y>890||p.r<0||p.r>3.4||p.alpha<0||p.alpha>1||!Number.isInteger(p.color)||p.color<0||p.color>2)){
  throw Error('Kosika returned an invalid Witness depth, ink or face construction.');
 }
 const face=plan.face,shape=witnessConstruction(face),masks=witnessMasks(face,shape);
 const [wall,hall,coat,resolve,unease,near]=await Promise.all([witnessWall(),witnessHall(),witnessCoat(),witnessHead('resolve',face,shape),witnessHead('unease',face,shape),witnessNear()].map(witnessDecode));
 return {face,shape,masks,frames:plan.frames,ink:plan.ink,acting:plan.acting,wall,hall,coat,resolve,unease,near};
}
function drawWitnessLight(ctx,i,state,finish,m){
 if(!windLightCache||!state?.power)return;
 const ray=windLightCache.rays[state.angle/5],edge=windLightCache.penumbra[state.soft/5];
 const look=windLightCache.looks.find(l=>l.key===finish), power=state.power/100*look.gain;
 if(i===0){drawWindLight(ctx,0,state,finish);return;}
 const shade=(idx,...masks)=>{ctx.save();for(const mask of masks)ctx.clip(mask,'evenodd');windRegionShade(ctx,m.regions[idx],ray,look,power);ctx.restore();};
 if(i===2){shade(0);shade(1,m.notFace);shade(2);return;}
 if(i!==3)return;
 // Keep pupils and catchlights clear while the brow and cheek take the key light.
 shade(3,wFaceNotHair,m.notEyes);shade(4);shade(5,m.notEyes);
 ctx.save();ctx.clip(wFaceNotHair,'evenodd');ctx.clip(m.notEyes,'evenodd');
 windCast(ctx,wHead,[[m.face,false]],ray,{...edge,reach:edge.reach*.64,blur:edge.blur*.72,density:edge.density*.74},look,power);ctx.restore();
 ctx.save();ctx.clip(wFaceNotHair,'evenodd');ctx.clip(m.notNose,'evenodd');ctx.clip(m.notEyes,'evenodd');
 windCast(ctx,m.nose,[[m.face,false]],ray,{...edge,reach:edge.reach*.55,blur:edge.blur*.61,density:edge.density*.69},look,power);ctx.restore();
}
function witnessEnergy(ctx,ink,amount,finish){
 ctx.save();const moon=finish==='moon',keys=moon?['#8eece3','#af88da','#f1bccb']:['#76c8be','#f48ca1','#ffcf91'];
 // Same dot-screen rule as the city plates, but kept to the edges of this close-up.
 slipDotFade(ctx,56,642,85,149,.58,amount*.51,keys[1]);slipDotFade(ctx,575,273,84,153,.29,amount*.54,keys[0]);
 for(const p of ink){ctx.globalAlpha=p.alpha*amount;ctx.fillStyle=keys[p.color];ctx.beginPath();
  if(p.r>1.8){ctx.moveTo(p.x-p.r*1.66,p.y+p.r);ctx.quadraticCurveTo(p.x+p.r*.2,p.y-p.r,p.x+p.r*1.4,p.y-p.r*.7);ctx.lineTo(p.x+p.r*.3,p.y+p.r*.63);ctx.closePath();}
  else ctx.ellipse(p.x,p.y,p.r*1.2,p.r*.71,-.48,0,Math.PI*2);
  ctx.fill();
 }
 for(const [j,t] of [[0,0],[1,1],[2,2]]){ctx.globalAlpha=amount*(.46-j*.12);ctx.strokeStyle=keys[j];ctx.lineWidth=1.5+j*.41;ctx.beginPath();ctx.moveTo(-93+t*22,744+t*18);ctx.bezierCurveTo(51,711,102+t*6,652,146+t*9,585);ctx.moveTo(523+t*9,277);ctx.bezierCurveTo(562,232+t*17,591,162,703,104+t*10);ctx.stroke();}
 ctx.restore();
}
function witnessGuides(c,f){
 const A=f.axis,C='#ffe39b',B='#a9fff0';
 function line(x,y,v,w,color,dash=[]){c.beginPath();c.setLineDash(dash);c.strokeStyle=color;c.moveTo(x,y);c.lineTo(v,w);c.stroke();}
 function point(p,color){c.fillStyle='#212537';c.strokeStyle=color;c.lineWidth=1.75;c.setLineDash([]);c.beginPath();c.arc(p.x,p.y,4,0,Math.PI*2);c.fill();c.stroke();}
 function label(x,y,txt,col){c.font='600 13px sans-serif';const w=c.measureText(txt).width;c.fillStyle='#222539';c.fillRect(x,y-14,w+12,19);c.fillStyle=col;c.fillText(txt,x+6,y);}
 c.save();c.lineWidth=1.3;line(A,f.crown.y-13,A,f.chin.y+18,C,[5,4]);
 label(A+8,f.crown.y-14,'CENTER AXIS',C);
 for(const [name,p] of [['EYES',f.eye],['JAW',f.jaw]]){
  line(p.left.x,p.left.y,p.right.x,p.right.y,B,[6,4]);line(p.right.x,p.right.y,516,p.right.y,B,[2,5]);
  point(p.left,B);point(p.right,B);label(519,p.right.y+(name==='JAW'?10:4),name,B);
 }
 for(const [name,pair,p] of [['NOSE',f.noseWing,f.noseBase],['MOUTH',f.mouth,f.lip]]){
  const y=pair.left.y;line(pair.left.x,y,pair.right.x,y,B,[5,3]);line(pair.right.x,y,516,y,B,[2,5]);point(pair.left,B);point(pair.right,B);point(p,C);label(519,y+4,name,B);
 }
 for(const q of [f.crown,f.chin])point(q,C);
 for(const pair of [f.innerEye,f.outerEye,f.brow,f.cheek]){point(pair.left,B);point(pair.right,B);}
 c.restore();
}
function drawWitness(depth,finish,state,pose,energy,guides=false,canvas=$('depth-cards')){
 const g=geometryCache.get(WITNESS_SOURCE),frames=g?.frames[depth]?.cards;if(!frames)return false;
 if(canvas.width!==640||canvas.height!==900){canvas.width=640;canvas.height=900;}
 const c=canvas.getContext('2d');c.fillStyle='#1b1d2b';c.fillRect(0,0,640,900);
 const head=pose==='clean'?g.motion.cleanHead:g[pose]||g.resolve;
 const art=[g.wall,g.hall,g.coat,head,g.near],a=Math.min(100,Math.max(0,energy))/100;
 for(const [i,t] of frames.entries()){
  const x=320+t.x-420*t.scale,y=450+t.y-550*t.scale;
  if(a>0&&i===2){c.save();c.translate(x+100*t.scale,y+100*t.scale);c.scale(t.scale,t.scale);witnessEnergy(c,g.ink,a,finish);c.restore();}
  if(a>0&&i===3){
   // Color offsets on the outer contours only, behind the inked face card.
   c.save();c.translate(x+100*t.scale,y+100*t.scale);c.scale(t.scale,t.scale);c.globalAlpha=.69*a;
   c.translate(-6*a,3*a);c.fillStyle='#e16e9c';c.fill(wHead);c.fill(g.masks.face);
   c.translate(12*a,-7*a);c.fillStyle='#73d8cb';c.fill(wHead);c.fill(g.masks.face);c.restore();
  }
  c.drawImage(art[i],x,y,840*t.scale,1100*t.scale);
  if(windIsPaint(finish)&&i<=3){c.save();c.translate(x+100*t.scale,y+100*t.scale);c.scale(t.scale,t.scale);drawWitnessLight(c,i,state,finish,g.masks);c.restore();}
 }
 if(guides){const t=frames[3];c.save();c.translate(320+t.x-320*t.scale,450+t.y-450*t.scale);c.scale(t.scale,t.scale);witnessGuides(c,g.face);c.restore();}
 return true;
}

// Reuse identical holds and rasterize only the small face-feature regions. The generated atlas is lazy.
async function witnessMotionAssets(g){
 if(!g.motionLoad){g.motionLoad=(async()=>{
  const crop=WITNESS_MOTION_CROP,columns=7,keys=new Map(),samples=[];
  const slots=g.acting.map(a=>{
   const key=`${a.shift}/${a.blink}`;
   if(!keys.has(key)){keys.set(key,samples.length);samples.push(a);}
   return keys.get(key);
  });
  const [cleanHead,...tiles]=await Promise.all([witnessHead('clean',g.face,g.shape),...samples.map(a=>witnessMotionSvg(g.face,g.shape,a))].map(witnessDecode));
  const atlas=document.createElement('canvas');atlas.width=crop.w*columns;atlas.height=crop.h*Math.ceil(tiles.length/columns);
  const ctx=atlas.getContext('2d');for(const [i,tile] of tiles.entries())ctx.drawImage(tile,(i%columns)*crop.w,Math.floor(i/columns)*crop.h);
  return {cleanHead,atlas,columns,slots,unique:tiles.length};
 })().catch(error=>{g.motionLoad=null;throw error;});}
 return g.motionLoad;
}
function drawWitnessMotion(v){
 const g=geometryCache.get(WITNESS_SOURCE),m=g?.motion;if(!m)return false;
 const {w,h,x,y}=WITNESS_MOTION_CROP,t=g.frames[v.depth].cards[3];
 const key=[v.depth,v.finish,v.windLight.angle,v.windLight.soft,v.windLight.power,v.witnessEnergy].join('/');
 if(m.baseKey!==key){m.base||=document.createElement('canvas');drawWitness(v.depth,v.finish,v.windLight,'clean',v.witnessEnergy,false,m.base);m.baseKey=key;}
 const cv=$('depth-cards');if(cv.width!==640||cv.height!==900){cv.width=640;cv.height=900;}
 const c=cv.getContext('2d'),slot=m.slots[v.witnessTime];
 const ox=320+t.x-320*t.scale,oy=450+t.y-450*t.scale;
 c.drawImage(m.base,0,0);
 c.drawImage(m.atlas,(slot%m.columns)*w,Math.floor(slot/m.columns)*h,w,h,ox+x*t.scale,oy+y*t.scale,w*t.scale,h*t.scale);
 if(v.witnessGuides){c.save();c.translate(ox,oy);c.scale(t.scale,t.scale);witnessGuides(c,g.face);c.restore();}
 return true;
}
