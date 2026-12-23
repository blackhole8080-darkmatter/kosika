'use strict';
(() => {
 const dialog=document.querySelector('#nexus'), canvas=document.querySelector('#nx-orb');
 const readout=document.querySelector('#nx-optic-state'), ctx=canvas.getContext('2d');
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 const status={idle:'STANDBY',running:'COUNCIL ACTIVE',verified:'TRACK VERIFIED',stopped:'TRACK WITHHELD'};
 const cx=200,cy=186,R=113;
 let model, loading, raf=0, clock=0, last=0, mode='idle', entered=0;
 const rgb=(r,g,b,a)=>`rgba(${r},${g},${b},${a})`;
 function path(points,close=false){
  if(!points.length)return;
  ctx.beginPath();ctx.moveTo(points[0][0],points[0][1]);
  for(let i=1;i<points.length;i++)ctx.lineTo(points[i][0],points[i][1]);
  if(close)ctx.closePath();
 }
 function stroke(color,width=1){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
 function circle(x,y,r){ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);}
 function pool(x,y,r,stops){
  const g=ctx.createRadialGradient(x,y,0,x,y,r);
  for(const [stop,color] of stops)g.addColorStop(stop,color);
  circle(x,y,r);ctx.fillStyle=g;ctx.fill();
 }
 function camera(yaw,tilt,r){
  const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(tilt),b=Math.sin(tilt);
  return ([px,py,pz])=>{
   const x=px*c+pz*s, z=pz*c-px*s, y=py*a-z*b, d=py*b+z*a;
   const k=r/(1-0.19*d);
   return [cx+x*k,cy+y*k,d,y];
  };
 }
 function ringPaint(points,p,side,accent,active,t,id){
  const projected=points.map(p);
  ctx.beginPath();
  for(let i=0;i<projected.length-1;i++){
   const x=projected[i], y=projected[i+1];
   if((x[2]+y[2]>=0)!==side || (id===2 && Math.floor(i/8)%3===1))continue;
   ctx.moveTo(x[0],x[1]);ctx.lineTo(y[0],y[1]);
  }
  if(side){stroke(rgb(...accent,active?.20:.11),3.5);stroke(rgb(...accent,active?.89:.69),1.05);}
  else stroke(rgb(...accent,.21),.65);
  if(!side)return;
  const at=Math.floor(((t*(active?19:7)+id*21)%96+96)%96);
  const bead=projected[at];
  if(bead[2]<0)return;
  pool(bead[0],bead[1],7,[[0,'#fff5cc'],[.23,rgb(...accent,.77)],[1,rgb(...accent,0)]]);
 }
 function frame(now){
  raf=0;
  if(!dialog.open||document.hidden||!model||!ctx){last=0;return;}
  const reduce=motion.matches;
  if(last&&!reduce)clock+=Math.min(.04,(now-last)/1000);
  last=now;
  const state=dialog.dataset.state||'idle';
  if(mode!==state){mode=state;entered=clock;}
  readout.textContent=status[mode]||status.idle;
  const t=reduce?0:clock, age=reduce?.45:Math.max(0,clock-entered);
  const running=mode==='running',verified=mode==='verified', stopped=mode==='stopped';
  const impact=verified||stopped?Math.max(0,1-age/1.1):0;
  const accent=stopped?[255,143,102]:verified?[255,222,141]:[255,183,82];
  const w=Math.round(canvas.clientWidth*Math.min(window.devicePixelRatio||1,3));
  if(w<2)return;
  if(canvas.width!==w||canvas.height!==w)canvas.width=canvas.height=w;
  ctx.setTransform(w/400,0,0,w/400,0,0);
  ctx.clearRect(0,0,400,400);
  ctx.lineJoin='round';ctx.lineCap='round';
  const breath=reduce?0:Math.sin(t*1.54), radius=R*(1+breath*.023+impact*.043);
  const power=.35+(running?.45:.08)+impact*.28+breath*.07;
  const p=camera(.49+t*.205,-.25+Math.sin(t*.43)*.11,radius);
  const g=ctx.createLinearGradient(0,0,365,395);
  g.addColorStop(0,'#181016');g.addColorStop(.48,'#0c0a10');g.addColorStop(1,'#140d10');
  ctx.fillStyle=g;ctx.fillRect(0,0,400,400);
  pool(cx,cy,198,[[0,rgb(...accent,.16+power*.13)],[.44,rgb(200,110,39,.12+power*.06)],[.78,rgb(146,74,27,.055)],[1,'#160b0a00']]);
  // Glass compass and horizon behind the orb. Tick locations come from Kosika.
  circle(cx,cy,170);stroke('#ad754c38',.7);
  circle(cx,cy,177);stroke('#ad754c34',.65);
  ctx.beginPath();ctx.moveTo(20,cy);ctx.lineTo(380,cy);ctx.moveTo(cx,16);ctx.lineTo(cx,354);stroke('#d3a66d26',.65);
  model.markers.forEach(([x,y],i)=>{
   const strong=i%8===0, f=strong?7:2.2;
   path([[cx+x*109,cy+y*109],[cx+x*(109-f),cy+y*(109-f)]]);
   stroke(strong?'#e6b677ad':'#c7936068',strong?1:.62);
  });
  ctx.fillStyle='#dfb787b0';ctx.font='500 9px ui-monospace, monospace';
  ctx.fillText('FIG. 01',23,37);ctx.fillText('SHELL / 162',309,37);
  ctx.fillText('X  /  Y  /  Z',23,338);
  model.rings.forEach((r,i)=>ringPaint(r,p,false,accent,running,t,i));
  const faces=model.shell.map(c=>({c:p(c.c),ring:c.ring.map(p),seed:c.seed})).sort((a,b)=>a.c[2]-b.c[2]);
  for(const face of faces){
   const z=face.c[2];if(z>=0)break;
   path(face.ring,true);stroke(rgb(184,118,75,.16+0.12*(1+z)),.56);
  }
  // Icosahedral core. Bloom is a real falloff rendered below crisp wires.
  const q=camera(-t*.57-.17,.44,radius), core=model.core.map(q);
  pool(cx,cy,71+power*18,[[0,rgb(...accent,.61*power)],[.16,rgb(...accent,.36*power)],[.45,rgb(255,131,43,.23*power)],[1,'#e8752300']]);
  for(const [i,j] of model.core_links){
   const d=(core[i][2]+core[j][2])/2;
   path([core[i],core[j]]);
   if(d>0)stroke(rgb(...accent,power*.25),4.1);
   stroke(rgb(255,214,153,d>0?.82:.28),d>0?1.4:.85);
  }
  const arc=running?(reduce?.05:(age*.83%1)*2.28-1.14):2;
  for(const face of faces){
   const [x,y,z,localY]=face.c;
   if(z<0)continue;
   const beam=Math.max(0,1-Math.abs(localY-arc)*7);
   const shine=Math.pow(z,.8), flicker=.52+.48*Math.sin(t*1.7+face.seed*27);
   const lit=(running?beam*.57:0)+impact*.19+flicker*.095;
   path(face.ring,true);
   ctx.fillStyle=rgb(249,156,53,.016+shine*.020+lit*.070);ctx.fill();
   stroke(rgb(...accent,.12+lit*.30),3.0);
   stroke(rgb(255,217,152,.33+shine*.29+lit*.35),.78+shine*.42);
   if(z>.28&&(face.seed>.81||beam>.62)){
    pool(x,y,5+lit*3,[[0,rgb(255,246,207,.84+lit*.15)],[.23,rgb(...accent,.63)],[1,rgb(...accent,0)]]);
   }
  }
  const spark=3.8+2.0*power;
  pool(cx,cy,spark*4.2,[[0,'#fff9df'],[.14,'#fff0bd'],[.35,rgb(...accent,.77)],[1,rgb(...accent,0)]]);
  model.rings.forEach((r,i)=>ringPaint(r,p,true,accent,running,t,i));
  if(!reduce)raf=requestAnimationFrame(frame);
 }
 const refresh=()=>{if(dialog.open&&!document.hidden&&!raf)raf=requestAnimationFrame(frame);};
 const stop=()=>{if(raf)cancelAnimationFrame(raf);raf=0;last=0;};
 dialog.addEventListener('close',stop);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();else refresh();});
 motion.addEventListener('change',()=>{last=0;refresh();});
 new ResizeObserver(refresh).observe(canvas);
 new MutationObserver(refresh).observe(dialog,{attributes:true,attributeFilter:['data-state']});
 window.startNexusHud=()=>{
  if(model){refresh();return;}
  if(!loading){
   readout.textContent='LOADING OPTICS';
   loading=fetch('/nexus-hud.json').then(response=>{
    if(!response.ok)throw Error('Optics unavailable');return response.json();
   }).then(data=>{
    if(data.version!=='nexus-hud/1')throw Error('Optics unavailable');
    model=data;refresh();
   }).catch(()=>{loading=null;readout.textContent='OPTICS UNAVAILABLE';});
  }
 };
})();
