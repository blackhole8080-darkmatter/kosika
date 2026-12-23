'use strict';
const SLIP_MODES=['scene','energy'];
// One render recipe. Each composition supplies its art, rain/ink data, and print colors.
const CITY_PRINT=Object.freeze({
 [SLIP_SOURCE]:{shot:'courier',towers:180,ink:520,crop:[242,74,515,470],base:'#312b49',edge:['#ff489d','#56f4e8'],shift:1,
  bars:['#54427b','#df4684','#77f2e5','#ffe393'],screens:['#ec63a5','#52265e','#61efdf','#73ffeb'],inkColors:['#f74f9c','#78ffec','#ffe594']},
 [TRAM_SOURCE]:{shot:'aftertram',towers:84,ink:360,crop:[441,95,364,496],base:'#1c2b42',edge:['#ff74ab','#77f6df'],shift:.72,
  bars:['#765aab','#d767ac','#75eed4','#ffc98d'],screens:['#aa7cda','#8073b7','#76d5cb','#7bf7dd'],inkColors:['#ed6fb4','#a5fff0','#ffbd8f'],rain:294}
});
function tramWeatherValid(plan){
 const unit=n=>Number.isFinite(n)&&n>=0&&n<=1;
 return Array.isArray(plan.rainPeriods)&&plan.rainPeriods.length===3&&plan.rainPeriods.every((h,i)=>h===[384,480,576][i])
  &&Array.isArray(plan.weather)&&plan.weather.length===97&&plan.weather.every((a,i)=>a&&a.index===i&&Math.abs(a.ms-i*1000/24)<1e-7
   &&[a.sign,a.tube,a.carriage,a.shimmer,a.phase].every(unit)&&Array.isArray(a.rainOffsets)&&a.rainOffsets.length===3
   &&a.rainOffsets.every((n,j)=>Number.isFinite(n)&&n>=0&&n<plan.rainPeriods[j]));
}
async function decodeCityArt(markup){
 const u=URL.createObjectURL(new Blob([markup],{type:'image/svg+xml'}));const image=new Image();
 try{image.src=u;await image.decode();return image;}finally{URL.revokeObjectURL(u);}
}
async function layeredCityScene(plan,source=SLIP_SOURCE){
 const layout=CITY_PRINT[source];
 const nums=(p,keys)=>p&&keys.every(k=>Number.isFinite(p[k]));
 const range=(n,lo,hi)=>n>=lo&&n<=hi;
 if(plan.shot!==layout.shot||plan.frames?.length!==40||plan.towers?.length!==layout.towers||plan.ink?.length!==layout.ink||
    plan.frames.some((f,i)=>f.index!==i||f.cards?.length!==6||f.cards.some(c=>!nums(c,['x','y','scale'])||!range(c.x,-60,60)||!range(c.y,-25,25)||!range(c.scale,.88,1.12)))||
    plan.towers.some(t=>!nums(t,['band','x','y','w','h','side','seed'])||!Number.isInteger(t.band)||!range(t.band,0,2)||!range(t.x,-115,1400)||!range(t.y,300,740)||!range(t.w,6,100)||!range(t.h,25,800)||!range(t.side,2,56)||!range(t.seed,0,280))||
    plan.ink.some(p=>!nums(p,['x','y','r','alpha','color'])||!range(p.x,-20,990)||!range(p.y,90,719)||!range(p.r,0,6)||!range(p.alpha,0,1)||!Number.isInteger(p.color)||!range(p.color,0,2))||
    (layout.rain&&(!tramWeatherValid(plan)||plan.rain?.length!==layout.rain||plan.rain.some(p=>!nums(p,['x','y','length','alpha','plane'])||!range(p.x,-50,1020)||!range(p.y,-35,675)||!range(p.length,8,50)||!range(p.alpha,0,1)||!Number.isInteger(p.plane)||!range(p.plane,0,2)))))throw Error('Kosika returned an invalid city depth and ink plan.');
 const svg=layout.rain?[tramSky(),tramDistant(plan.towers,0),tramDistant(plan.towers,1),tramTerminal(),tramTraveler(),tramForeground()]:[slipSky(),...Array.from({length:3},(_,i)=>slipCity(plan.towers,i)),slipFigure(),slipForeground()];
 const cards=await Promise.all(svg.map(decodeCityArt));
 return {frames:plan.frames,ink:plan.ink,rain:plan.rain,rainPeriods:plan.rainPeriods,weather:plan.weather,cards,layout,channels:null};
}
function slipChannels(g){
 if(g.channels)return g.channels;
 // Tight crop around the authored figure; avoid two more overscanned stage-sized surfaces.
 const crop=g.layout.crop;g.channels=g.layout.edge.map(color=>{
  const c=document.createElement('canvas');c.width=crop[2];c.height=crop[3];const m=c.getContext('2d');
  m.drawImage(g.cards[4],crop[0]+SLIP_PAD,crop[1]+SLIP_PAD,crop[2],crop[3],0,0,c.width,c.height);
  m.globalCompositeOperation='source-in';m.fillStyle=color;m.fillRect(0,0,c.width,c.height);return c;
 });return g.channels;
}
function slipDotFade(ctx,x,y,rx,ry,lay,amount,color){
 ctx.save();ctx.translate(x,y);ctx.rotate(lay);ctx.fillStyle=color;ctx.globalAlpha=amount;ctx.beginPath();
 for(let j=-ry;j<=ry;j+=6)for(let i=-rx;i<=rx;i+=6){
  const t=(i/rx)**2+(j/ry)**2;if(t>=1)continue;const r=.8+1.55*(1-t);ctx.moveTo(i+r,j);ctx.arc(i,j,r,0,Math.PI*2);
 }ctx.fill();ctx.restore();
}
function slipFX(ctx,ink,amount,layout){
 ctx.save();
 // Hand-placed perspective accent strokes, overprinted with two distinct screens.
 for(const [color,offset,opacity] of [[layout.bars[0],11,.68],[layout.bars[1],5,.74],[layout.bars[2],-2,.90],[layout.bars[3],-7,.70]]){
  ctx.save();ctx.translate(0,offset);ctx.strokeStyle=color;ctx.globalAlpha=amount*opacity;ctx.lineWidth=offset===-2?6.5:2.8;
  ctx.beginPath();if(layout.rain){ctx.moveTo(183,602);ctx.bezierCurveTo(315,520,391,460,532,381);ctx.bezierCurveTo(666,308,747,299,879,214);}else{ctx.moveTo(85,559);ctx.bezierCurveTo(214,535,412,422,541,319);ctx.bezierCurveTo(617,258,743,193,887,174);}ctx.stroke();ctx.restore();
 }
 const [s0,s1,s2,s3]=layout.screens;
 if(layout.rain){slipDotFade(ctx,381,487,123,52,-.50,amount*.46,s0);slipDotFade(ctx,706,306,135,66,-.32,amount*.43,s1);slipDotFade(ctx,262,561,110,28,-.52,amount*.48,s2);slipDotFade(ctx,824,268,99,40,-.55,amount*.68,s3);}
 else{slipDotFade(ctx,225,472,128,57,-.39,amount*.35,s0);slipDotFade(ctx,716,255,157,78,-.45,amount*.39,s1);slipDotFade(ctx,179,546,104,24,-.44,amount*.47,s2);slipDotFade(ctx,785,190,110,31,-.4,amount*.56,s3);}
 const colors=layout.inkColors;
 // Broken paint daubs. Directions and anchors use a subset of the same Kosika particle field.
 for(let i=3;i<ink.length;i+=19){
  const p=ink[i],r=4+p.r*2.1, phase=i*.69;
  ctx.save();ctx.translate(p.x,p.y);ctx.rotate(-.52);ctx.beginPath();ctx.fillStyle=colors[(p.color+1)%3];ctx.globalAlpha=amount*(.25+.59*p.alpha);
  for(let k=0;k<14;k++){
   const angle=k*Math.PI/7, l=r*(.56+.27*Math.sin(k*1.61+phase)+(k%4===2?.45:0));
   const X=Math.cos(angle)*l*1.3,Y=Math.sin(angle)*l*.51;if(k)ctx.lineTo(X,Y);else ctx.moveTo(X,Y);
  }ctx.closePath();ctx.fill();ctx.restore();
 }
 for(const p of ink){
  ctx.beginPath();ctx.fillStyle=colors[p.color];ctx.globalAlpha=amount*p.alpha;
  if(p.r>2.55){ctx.moveTo(p.x-p.r*1.78,p.y+p.r);ctx.quadraticCurveTo(p.x-p.r*.3,p.y-p.r,p.x+p.r*2.06,p.y-p.r*.67);ctx.quadraticCurveTo(p.x+p.r*.7,p.y+p.r*.22,p.x+p.r*.22,p.y+p.r*.72);ctx.closePath();}
  else ctx.ellipse(p.x,p.y,p.r*1.3,p.r*.65,-.52,0,Math.PI*2);
  ctx.fill();
 }
 ctx.globalAlpha=.66*amount;ctx.strokeStyle='#fcecca';ctx.lineWidth=1.55;ctx.beginPath();
 for(const d of layout.rain?[[209,585,272,548],[293,537,340,511],[374,499,405,481],[690,327,730,309],[785,275,818,255],[816,245,857,222]]:[[112,556,169,530],[150,501,188,485],[274,490,324,461],[704,206,773,173],[766,259,820,235],[800,208,877,184],[874,213,925,200]]){ctx.moveTo(d[0],d[1]);ctx.lineTo(d[2],d[3]);}ctx.stroke();ctx.restore();
}
function drawTramRain(ctx,rain,plane,c){
 ctx.save();ctx.translate(c.x*.68,c.y*.69);ctx.strokeStyle=['#a4cbd5','#a2dbe0','#d8f0e8'][plane];ctx.lineWidth=[.65,.83,1.03][plane];
 for(const p of rain){if(p.plane!==plane)continue;ctx.globalAlpha=p.alpha*[.50,.72,.94][plane];ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(p.x-p.length*.37,p.y+p.length);ctx.stroke();}
 ctx.restore();
}
function drawCityTravelerBed(ctx,g,c,a,x,y){
  if(g.rain){
   ctx.save();ctx.translate(x+SLIP_PAD*c.scale,y+SLIP_PAD*c.scale);ctx.scale(c.scale,c.scale);
   ctx.fillStyle='#131f32';ctx.globalAlpha=.67;ctx.beginPath();ctx.ellipse(500,573,57,8,-.095,0,Math.PI*2);ctx.fill();
   ctx.globalAlpha=.57;ctx.beginPath();ctx.ellipse(744,523,46,7,-.14,0,Math.PI*2);ctx.fill();ctx.restore();
  }
  if(a>0){
   ctx.save();ctx.translate(c.x*.34,c.y*.45);slipFX(ctx,g.ink,a,g.layout);ctx.restore();
   ctx.save();ctx.globalAlpha=.84*a;const [pink,cyan]=slipChannels(g);
   const [cx,cy,w,h]=g.layout.crop,b=a*g.layout.shift;
   ctx.drawImage(pink,x+(SLIP_PAD+cx-8*b)*c.scale,y+(SLIP_PAD+cy+4*b)*c.scale,w*c.scale,h*c.scale);
   ctx.drawImage(cyan,x+(SLIP_PAD+cx+7*b)*c.scale,y+(SLIP_PAD+cy-4*b)*c.scale,w*c.scale,h*c.scale);ctx.restore();
  }
}
function drawSlipstream(depth,finish,energy,source=SLIP_SOURCE){
 const g=geometryCache.get(source),cards=g?.frames[depth]?.cards;if(!cards)return false;
 const canvas=$('depth-cards');if(canvas.width!==SLIP_W||canvas.height!==SLIP_H){canvas.width=SLIP_W;canvas.height=SLIP_H;}
 const ctx=canvas.getContext('2d');ctx.fillStyle=g.layout.base;ctx.fillRect(0,0,SLIP_W,SLIP_H);
 const a=finish==='energy'?Math.min(100,Math.max(0,energy))/100:0;
 for(const [i,c] of cards.entries()){
  const x=SLIP_W/2+c.x-(SLIP_W/2+SLIP_PAD)*c.scale,y=SLIP_H/2+c.y-(SLIP_H/2+SLIP_PAD)*c.scale;
  if(i===4)drawCityTravelerBed(ctx,g,c,a,x,y);
  ctx.drawImage(g.cards[i],x,y,1152*c.scale,832*c.scale);
  if(g.rain&&i>=2&&i<=4)drawTramRain(ctx,g.rain,i-2,c);
 }
 return true;
}

const TRAM_LOOP_SAMPLES=96,TRAM_LOOP_HZ=24,TRAM_TILE_X=-118,TRAM_TILE_W=1344;
function tramPaintRainTile(g,plane){
 const period=g.rainPeriods[plane],tile=document.createElement('canvas');tile.width=TRAM_TILE_W;tile.height=period;
 const c=tile.getContext('2d');c.lineCap='round';c.strokeStyle=['#a8c8db','#a4d7ea','#dcfff7'][plane];c.lineWidth=[.68,.9,1.18][plane];
 for(const p of g.rain){if(p.plane!==plane)continue;
  const x=p.x+p.y*.27-TRAM_TILE_X,y=(p.y+period)%period,len=p.length*(.72+.14*plane);
  c.globalAlpha=p.alpha*[.63,.78,1][plane];
  for(const yy of [y,y-period]){c.beginPath();c.moveTo(x,yy);c.lineTo(x,yy+len);c.stroke();}
 }
 return tile;
}
async function tramMotionAssets(g){
 if(!g.tramLoad)g.tramLoad=(async()=>{
  const [terminal,...neon]=await Promise.all([tramTerminal(true),...TRAM_NEON_ASSETS.map(tramNeonSvg)].map(decodeCityArt));
  return {terminal,neon,tiles:[0,1,2].map(p=>tramPaintRainTile(g,p))};
 })().catch(e=>{g.tramLoad=null;throw e;});
 return g.tramLoad;
}
function tramCardOrigin(c){return [SLIP_W/2+c.x-(SLIP_W/2+SLIP_PAD)*c.scale,SLIP_H/2+c.y-(SLIP_H/2+SLIP_PAD)*c.scale];}
function tramDrawCard(ctx,card,c){const [x,y]=tramCardOrigin(c);ctx.drawImage(card,x,y,1152*c.scale,832*c.scale);}
function tramLocal(ctx,c){const [x,y]=tramCardOrigin(c);ctx.translate(x+SLIP_PAD*c.scale,y+SLIP_PAD*c.scale);ctx.scale(c.scale,c.scale);}
function tramMotionBase(g,v){
 const m=g.night,cards=g.frames[v.depth].cards,amount=v.finish==='energy'?v.energy/100:0;
 const key=[v.depth,amount].join('/');if(m.key===key)return;
 function buffer(canvas){const cv=canvas||document.createElement('canvas');if(!canvas){cv.width=SLIP_W;cv.height=SLIP_H;}else cv.getContext('2d').clearRect(0,0,SLIP_W,SLIP_H);return cv;}
 const rear=m.rear=buffer(m.rear),r=rear.getContext('2d');r.fillStyle=g.layout.base;r.fillRect(0,0,SLIP_W,SLIP_H);
 for(let i=0;i<3;i++)tramDrawCard(r,g.cards[i],cards[i]);
 const person=m.person=buffer(m.person),p=person.getContext('2d'),c=cards[4],[x,y]=tramCardOrigin(c);
 drawCityTravelerBed(p,g,c,amount,x,y);tramDrawCard(p,g.cards[4],c);
 m.key=key;
}
function tramRainMoving(ctx,tile,offset,card){
 ctx.save();tramLocal(ctx,card);ctx.transform(1,0,-.27,1,0,0);
 // Three overlapping wraps cover the viewport at any depth position, without any particle resets on screen.
 for(let n=-2;n<=2;n++)ctx.drawImage(tile,TRAM_TILE_X,offset+n*tile.height);
 ctx.restore();
}
const tramShimmerTrack=new Path2D('M184 600C315 520 391 460 532 381C666 308 747 299 879 214');
function tramEnergyShimmer(ctx,f,ink,amount){
 if(!amount)return;
 ctx.save();ctx.lineCap='round';ctx.strokeStyle='#75f7e8';ctx.lineWidth=2.15;ctx.globalAlpha=amount*f.shimmer*.80;
 ctx.setLineDash([13,22,3,31]);ctx.lineDashOffset=-138*f.phase;ctx.stroke(tramShimmerTrack);ctx.setLineDash([]);
 const accents=['#ffacd2','#8cffee','#ffda9c'];
 for(let i=9;i<ink.length;i+=23){const p=ink[i],u=(f.phase*2+i%19/19)%1,b=1-Math.abs(u*2-1);
  ctx.globalAlpha=amount*b*(.17+.52*f.shimmer);ctx.strokeStyle=accents[p.color];ctx.lineWidth=.8+p.r*.52;ctx.beginPath();ctx.moveTo(p.x-5,p.y+3);ctx.lineTo(p.x+3+p.r*1.3,p.y-2-p.r);ctx.stroke();}
 ctx.restore();
}
function drawTramMotion(v){
 const g=geometryCache.get(TRAM_SOURCE),m=g?.night,f=g?.weather[v.tramTime],cards=g?.frames[v.depth]?.cards;if(!m||!f||!cards)return false;
 tramMotionBase(g,v);const cv=$('depth-cards');if(cv.width!==SLIP_W||cv.height!==SLIP_H){cv.width=SLIP_W;cv.height=SLIP_H;}
 const c=cv.getContext('2d');c.drawImage(m.rear,0,0);tramRainMoving(c,m.tiles[0],f.rainOffsets[0],cards[1]);tramDrawCard(c,m.terminal,cards[3]);
 c.save();tramLocal(c,cards[3]);
 for(let i=0;i<TRAM_NEON_ASSETS.length;i++){const def=TRAM_NEON_ASSETS[i],[x,y]=def.crop;c.globalAlpha=f[def.key];c.drawImage(m.neon[i],x,y);}
 c.restore();
 c.save();tramLocal(c,cards[3]);tramEnergyShimmer(c,f,g.ink,v.finish==='energy'?v.energy/100:0);c.restore();
 tramRainMoving(c,m.tiles[1],f.rainOffsets[1],cards[3]);c.drawImage(m.person,0,0);tramRainMoving(c,m.tiles[2],f.rainOffsets[2],cards[4]);tramDrawCard(c,g.cards[5],cards[5]);
 return true;
}
