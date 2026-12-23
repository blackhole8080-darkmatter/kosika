'use strict';
const BODY_SOURCE='body-construction/1';
const bodyDefs=`<radialGradient id="halo"><stop stop-color="#6cb2af" stop-opacity=".5"/><stop offset=".68" stop-color="#42717a" stop-opacity=".27"/><stop offset="1" stop-color="#203a51" stop-opacity="0"/></radialGradient>
<linearGradient id="room" x2=".74" y2="1"><stop stop-color="#161b2c"/><stop offset=".67" stop-color="#203447"/><stop offset="1" stop-color="#15263a"/></linearGradient>
<linearGradient id="gold" x2=".85" y2=".83"><stop stop-color="#f7c68c"/><stop offset=".48" stop-color="#ca8250"/><stop offset="1" stop-color="#79515d"/></linearGradient>
<linearGradient id="rust" x2=".82" y2=".83"><stop stop-color="#f2aa85"/><stop offset=".46" stop-color="#b96b5b"/><stop offset="1" stop-color="#644659"/></linearGradient>
<linearGradient id="skin" x2="1" y2=".65"><stop stop-color="#eeb18d"/><stop offset=".56" stop-color="#bd806c"/><stop offset="1" stop-color="#794f63"/></linearGradient>
<linearGradient id="base" x2=".88" y2=".81"><stop stop-color="#5c8585"/><stop offset=".52" stop-color="#36556c"/><stop offset="1" stop-color="#203348"/></linearGradient>
<linearGradient id="boots" x2=".88" y2=".81"><stop stop-color="#5a676f"/><stop offset=".62" stop-color="#344555"/><stop offset="1" stop-color="#1c263c"/></linearGradient>
<linearGradient id="hair" x2="1" y2=".6"><stop stop-color="#515669"/><stop offset=".35" stop-color="#303a50"/><stop offset="1" stop-color="#1e2138"/></linearGradient>
<pattern id="grain" width="5" height="5" patternUnits="userSpaceOnUse"><path d="M1 1h.6m2 2h1m-2 1h.4" opacity=".24" stroke="#e9e1cb" stroke-width=".53"/></pattern>`;
const bodyInk='#23273a',bg=(id)=>`url(#${id})`;
const bp=(d,f,w=2.65,e=bodyInk,op=1)=>`<path d="${d}" fill="${f}" stroke="${e}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" opacity="${op}"/>`;
const bl=(d,e,w=1.25,op=1)=>bp(d,'none',w,e,op);
const bo=(x,y,rx,ry,fill,opacity=1)=>`<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}" opacity="${opacity}"/>`;
const bodySvg=s=>`<svg xmlns="http://www.w3.org/2000/svg" width="640" height="900" viewBox="0 0 640 900"><defs>${bodyDefs}</defs>${s}</svg>`;
function bodyBackdrop(){
 let s=`<rect width="640" height="900" fill="url(#room)"/>`+bo(319,416,303,424,bg('halo'));
 for(let i=0;i<4;i++){const x=35+i*188;s+=bl(`M${x} 93v664`,i%2?'#607686':'#456471',1.8,.37);}
 // Tall warm-lit fabrication bay, with clean flat ground to read the silhouette.
 s+=bp('M107 756V289Q107 109 319 61Q531 109 531 289V756Z','none',2,'#94a9a0',.39)
  +bp('M124 753V290Q124 127 319 80Q514 127 514 290V753Z','none',1,'#d8bd91',.40)
  +bl('M0 758H640M0 780H640M55 900l142-141m385 141L445 759M133 855h376m-257-96-33 141m170-141 34 141','#a2a1a0',1.2,.30)
  +bp('M18 538h57v122H18zM565 545h56v115h-56z','#344757',1,'#537083',.60)
  +bl('M32 553h28m-28 15h28m-28 59h28m519-74h28m-28 15h28m-28 59h28','#90b7b5',1.8,.42)
  +bl('M151 173v159m337-159v159','#83c9bd',3,.48)+bl('M147 176v152m345-152v152','#6a998f',8,.22)
  +`<rect width="640" height="900" fill="url(#grain)" opacity=".37"/>`;
 return bodySvg(s);
}
function bodyFigure(b){
 const A=b.axis,W=b.unit,face=b.faceWidth/2,top=b.crown.y,chin=b.chin.y,N=b.neck.y,C=b.chest.y,Y=b.waist.y,H=b.pelvis.y,J=b.crotch.y,G=b.ground.y;
 const sx=b.shoulder.right.x-A,sy=b.shoulder.right.y,ex=b.elbow.right.x-A,ey=b.elbow.right.y,wx=b.wrist.right.x-A,wy=b.wrist.right.y,fx=b.finger.right.x-A,fy=b.finger.right.y;
 const hx=b.hip.right.x-A,kx=b.knee.right.x-A,ky=b.knee.right.y,ax=b.ankle.right.x-A,ay=b.ankle.right.y,tx=b.toe.right.x-A;
 const c=b.cuff,q=b.calf,fabric=b.key==='broad'?bg('rust'):bg('gold'),wide=b.key==='broad';
 let content=bo(A,G+5,110,20,'#162131',.65)+bo(A,G+1,86,10,'#172031',.74);
 const side=(sign,s)=>`<g transform="translate(${A} 0) scale(${sign} 1)">${s}</g>`;
 for(const sign of [1,-1]){
  const lit=sign===-1;
  const calfPath=`M${hx+24} ${H-5}Q${hx+35} ${H+42} ${kx+q+3} ${ky-44}Q${kx+q+9} ${ky-1} ${kx+q} ${ky+18}L${ax+14} ${ay+7}Q${ax} ${ay+18} ${ax-22} ${ay+2}Q${kx-q} ${ky+54} ${kx-q} ${ky+19}L${kx-q-1} ${ky-13}Q${hx-35} ${J+24} -1 ${J+5}L0 ${H-20}Z`;
  const shoe=`M${ax-19} ${ay-28}Q${ax} ${ay-37} ${ax+18} ${ay-23}Q${ax+21} ${ay+2} ${ax+13} ${ay+11}Q${tx+1} ${G-18} ${tx+11} ${G-14}Q${tx+20} ${G-10} ${tx+17} ${G-3}L${ax-25} ${G-3}Q${ax-25} ${G-14} ${ax-15} ${ay+7}Z`;
  let s=bp(calfPath,bg('base'),3)+bp(`M${hx+24} ${H+13}Q${kx+q+1} ${ky-67} ${kx+q-2} ${ky-10}L${ax+14} ${ay-11}L${ax+6} ${ay-5}Q${kx+9} ${ky+31} ${kx+10} ${ky-6}L${hx+13} ${H+31}Z`,lit?'#93aea7':'#27364d',0,'none',lit?.42:.61)
   +bp(`M${kx-q+2} ${ky-25}Q${kx} ${ky-34} ${kx+q-3} ${ky-25}L${kx+q-3} ${ky+12}Q${kx} ${ky+28} ${kx-q+4} ${ky+11}Z`,lit?'#536d7e':'#3c536b',1.55)
   +bl(`M${hx+12} ${H+30}Q${kx+4} ${ky-61} ${kx+10} ${ky-28}m-17 57q11-7 23-10M${kx+7} ${ky+37}Q${ax+12} ${ay-53} ${ax+6} ${ay-29}`,lit?'#a1bba9':'#658e94',1.35,.74)
   +bp(shoe,bg('boots'),2.7)+bp(`M${ax-24} ${G-6}L${tx+16} ${G-6}l2 4-3 2H${ax-24}Z`,'#141d30',1.2)
   +bp(`M${ax-13} ${ay-21}l27-1-3 22-23 3z`,lit?'#788d87':'#546977',1.2)+bl(`M${ax-12} ${ay-16}l23-2m-24 9 23-2m-25 9 23-2M${ax+14} ${G-12}Q${tx} ${G-19} ${tx+13} ${G-10}`,lit?'#d2cca2':'#9db6ac',1.55,.85)
   +bl(`M${ax-20} ${ay+10}q-3 15 0 18m11-18q2 10 1 15m17-3 26 1`,lit?'#667a80':'#526677',1.3,.83);
  content+=side(sign,s);
 }
 for(const sign of [1,-1]){
  const lit=sign===-1;
  const arm=`M${sx-20} ${sy-16}Q${sx+12} ${sy-29} ${sx+20} ${sy+13}Q${ex+18} ${ey-50} ${ex+16} ${ey-9}Q${wx+18} ${wy-36} ${wx+c} ${wy}Q${wx} ${wy+13} ${wx-c} ${wy+6}L${ex-15} ${ey+6}Q${sx-33} ${sy+50} ${sx-25} ${sy+7}Z`;
  const hand=`M${wx-c+2} ${wy-3}L${wx+c-1} ${wy+3}Q${fx+13} ${fy-26} ${fx+6} ${fy-8}Q${fx+4} ${fy+1} ${fx-5} ${fy-1}Q${fx-11} ${fy-3} ${fx-11} ${fy-14}Q${fx-20} ${fy-12} ${fx-18} ${fy-25}L${wx-13} ${wy+9}Z`;
  const s=bp(hand,bg('skin'),2.45)+bl(`M${fx-5} ${fy-7}l2-16m7 11 2-12m-15 8q7-4 10-12`,'#8e5665',1,.77)
   +bp(arm,fabric,2.85)+bp(`M${sx+6} ${sy-12}Q${ex+10} ${ey-67} ${ex+13} ${ey-20}Q${wx+14} ${wy-62} ${wx+10} ${wy-12}L${wx+1} ${wy-15}Q${ex-2} ${ey+1} ${ex+1} ${ey-18}Q${sx-8} ${sy+45} ${sx+6} ${sy-12}Z`,lit?'#ffdb9e':'#69485d',0,'none',lit?.45:.49)
   +bp(`M${wx-c-1} ${wy-16}Q${wx} ${wy-24} ${wx+c+2} ${wy-18}L${wx+c} ${wy+5}Q${wx-1} ${wy+13} ${wx-c-1} ${wy+7}Z`,bg('base'),2)
   +bl(`M${sx-3} ${sy+9}Q${ex} ${ey-45} ${ex+6} ${ey-16}m-11 4q4 9 11 11M${wx-c+4} ${wy-7}q10-3 19-3`,lit?'#ffdbab':'#c59285',1.55,.83);
  content+=side(sign,s);
 }
 let torso=bp(`M${-face*.59} ${chin-15}L${face*.59} ${chin-15}L${face*.71} ${N}L35 ${N+22}Q0 ${N+41} -35 ${N+22}L${-face*.71} ${N}Z`,bg('skin'),2.55)
  +bp(`M${-sx} ${sy}L-33 ${N-1}Q0 ${N+18} 33 ${N-1}L${sx} ${sy}Q${sx-10} ${C+32} ${hx+15} ${Y}L${hx+17} ${H+14}H${-hx-17}L${-hx-15} ${Y}Q${-sx+10} ${C+32} ${-sx} ${sy}Z`,bg('base'),3)
  +bl(`M-44 ${C-5}Q0 ${C+10} 44 ${C-5}M-43 ${Y-9}q43 8 86 0M-40 ${Y-2}q40 7 80 0`,'#a2babc',1.05,.60);
 content+=side(1,torso);
 for(const sign of [1,-1]){
  const lit=sign===-1,hem=H+77;
  const jacket=`M29 ${N-3}Q${sx-22} ${sy-25} ${sx+1} ${sy-9}Q${sx-12} ${C-14} ${sx-15} ${C+29}L${hx+20} ${Y+24}Q${hx+29} ${H+24} ${hx+30} ${hem}Q${hx+5} ${hem+8} 16 ${hem-1}L14 ${H+3}L12 ${C+18}Q31 ${N+23} 29 ${N-3}Z`;
  const s=bp(jacket,fabric,3.25)+bp(`M29 ${N-9}L54 ${N+7}L38 ${C-7}L18 ${C+25}L13 ${C+10}L27 ${N+8}Z`,lit?'#ffd49c':wide?'#be776e':'#c58860',2)
   +bp(`M${sx-6} ${sy+7}L${sx-20} ${C+49}L${hx+23} ${H+27}L${hx+24} ${hem-8}L${hx+12} ${hem-6}Q${hx+15} ${H+14} ${hx+8} ${H-5}Q${sx-25} ${C-24} ${sx-6} ${sy+7}Z`,lit?'#ffda9f':'#715064',0,'none',.39)
   +bp(`M${hx-30} ${H+15}L${hx+13} ${H+13}L${hx+16} ${H+45}L${hx-28} ${H+49}Z`,lit?'#946963':'#835c64',1.45)
   +bl(`M${hx-27} ${H+21}l39-3m-38 9 39-4M20 ${C+40}L20 ${hem-9}m4-7q20 8 ${hx-2} 2`,lit?'#ffe1aa':'#eab395',1.18,.83)
   +bl(`M${sx-26} ${C+43}q-6 10-12 14m14-27q-4 17-12 22M${hx+10} ${H-24}q-13 10-21 13m24-3-11 6M${hx+14} ${hem-20}l8 10`,lit?'#8f5957':'#7b495a',1.04,.76)
   + (lit?bp(`M${sx-33} ${C-24}l18-3 2 12-18 3z`,'#417478',1.35)+bl(`M${sx-28} ${C-20}l9-1`,'#e9d6a8',2):'');
  content+=side(sign,s);
 }
 const jaw=face*.58, eyes=top+50, nose=top+65,mouth=top+75;
 const head=bo(-face*.97,eyes+4,6,11,bg('skin'))+bo(face*.97,eyes+4,6,11,bg('skin'))
  +bp(`M${-face} ${top+36}Q${-face} ${top+7} 0 ${top+7}Q${face} ${top+7} ${face} ${top+36}L${face*.87} ${top+64}Q${jaw} ${chin-6} 0 ${chin}Q${-jaw} ${chin-6} ${-face*.87} ${top+64}Z`,bg('skin'),2.7)
  +bp(`M${-face-4} ${eyes-4}Q${-face-11} ${top+21} ${-face+3} ${top+9}L${-face+16} ${top+12}Q-9 ${top-9} 20 ${top+1}l-3 6Q${face+10} ${top+10} ${face+6} ${top+30}L${face} ${eyes}L${face-8} ${top+36}L16 ${top+25}Q7 ${top+32} -4 ${top+34}L3 ${top+24}Q-10 ${top+37} -26 ${top+39}L${-face+5} ${eyes}Z`,bg('hair'),2.8)
  +bl(`M-${face} ${top+25}q13-19 34-17m-16 13q13-10 28-10m-2 8q15-3 23 9`,'#90adac',1.1,.71)
  +bl(`M-23 ${eyes-6}q8-5 16-1m14 0q8-4 16 1`,'#4a3a50',1.8)
  +bp(`M-23 ${eyes}q8-7 16 0q-8 6-16 0zM7 ${eyes}q8-7 16 0q-8 6-16 0z`,'#e7ccb0',1.1)
  +bo(-14,eyes-1,3,3,'#345459')+bo(14,eyes-1,3,3,'#345459')+bo(-15,eyes-2,.95,.85,'#fff2c6')+bo(13,eyes-2,.95,.85,'#fff2c6')
  +bl(`M0 ${eyes+2}l-3 11q3 3 8 0m-12 8q7 3 15 0m-11 8q3 1 6 0`,'#795463',1.22,.87);
 content+=side(1,head);
 return bodySvg(content);
}
function bodyPlanValid(p){
 if(p?.shot!=='wayfinder'||p.builds?.length!==2||p.frames?.length!==40)return false;
 const number=(n,a,b)=>Number.isFinite(n)&&n>=a&&n<=b,point=q=>q&&number(q.x,130,510)&&number(q.y,80,800);
 return p.frames.every((v,i)=>v&&v.index===i&&number(v.x,-8,8)&&number(v.y,-8,8)&&number(v.scale,.95,1.05))&&p.builds.every((b,i)=>{
  if(!b||b.key!==['lean','broad'][i]||!number(b.axis,310,330)||!number(b.unit,80,96)||!number(b.faceWidth,61,77)||!number(b.cuff,11,19)||!number(b.calf,17,26))return false;
  return ['crown','chin','neck','chest','waist','pelvis','crotch','ground'].every(k=>point(b[k])&&b[k].x===b.axis)
   &&['shoulder','elbow','wrist','finger','hip','knee','ankle','toe'].every(k=>point(b[k]?.left)&&point(b[k]?.right)&&b[k].left.y===b[k].right.y&&Math.abs((b[k].left.x+b[k].right.x)/2-b.axis)<1e-7)
   &&['upperArm','forearm','hand','thigh','shin'].every(k=>number(b.lengths?.[k],37,180))
   &&b.crown.y<b.chin.y&&b.chin.y<b.shoulder.left.y&&b.shoulder.left.y<b.elbow.left.y&&b.elbow.left.y<b.wrist.left.y&&b.hip.left.y<b.knee.left.y&&b.knee.left.y<b.ankle.left.y&&b.ankle.left.y<b.ground.y;
 });
}
async function bodyScene(p){
 if(!bodyPlanValid(p))throw Error('Kosika returned an invalid body construction.');
 const [back,lean,broad]=await Promise.all([bodyBackdrop(),...p.builds.map(bodyFigure)].map(witnessDecode));return {back,lean,broad,builds:p.builds,frames:p.frames};
}
function drawBodyGuides(c,b){
 const A=b.axis,B='#a8fff0',G='#ffe4ac';
 function line(x,y,x2,y2,color,dash=[]){c.beginPath();c.setLineDash(dash);c.strokeStyle=color;c.moveTo(x,y);c.lineTo(x2,y2);c.stroke();}
 function point(q,color){c.beginPath();c.fillStyle='#1d2b3d';c.strokeStyle=color;c.setLineDash([]);c.arc(q.x,q.y,4.25,0,Math.PI*2);c.fill();c.stroke();}
 function tag(x,y,txt,color=G){c.font='600 13px system-ui';const w=c.measureText(txt).width;c.fillStyle='#172539';c.fillRect(x,y-14,w+11,20);c.fillStyle=color;c.fillText(txt,x+5,y);}
 c.save();c.lineWidth=1.55;line(A,b.crown.y-13,A,b.ground.y+9,G,[6,5]);
 line(104,b.crown.y,104,b.ground.y,G);tag(57,b.crown.y-10,'HEAD UNITS');
 for(let i=0;i<=7;i++){const y=b.crown.y+b.unit*i;line(98,y,114,y,G);tag(66,y+4,`${i}`);}
 line(98,b.ground.y,118,b.ground.y,G);tag(62,b.ground.y+4,'7.5');
 for(const [key,label] of [['shoulder','SHOULDERS'],['elbow','ELBOWS'],['hip','HIPS'],['wrist','WRISTS'],['knee','KNEES'],['ankle','ANKLES']]){
  const p=b[key];line(p.left.x,p.left.y,p.right.x,p.right.y,B,[5,5]);line(p.right.x,p.right.y,487,p.right.y,B,[2,5]);tag(493,p.right.y+4,label,B);
 }
 for(const k of ['left','right'])for(const chain of [['shoulder','elbow','wrist','finger'],['hip','knee','ankle','toe']]){
  for(let j=1;j<chain.length;j++){const u=b[chain[j-1]][k],v=b[chain[j]][k];line(u.x,u.y,v.x,v.y,G,[5,3]);}
  for(const n of chain)point(b[n][k],B);
 }
 for(const n of ['crown','chin','neck','chest','waist','pelvis','ground'])point(b[n],G);
 line(138,b.ground.y,474,b.ground.y,G,[6,5]);
 tag(484,797,`LEG ${(b.lengths.thigh/b.unit).toFixed(2)} / ${(b.lengths.shin/b.unit).toFixed(2)} H`,G);
 tag(484,821,`ARM ${(b.lengths.upperArm/b.unit).toFixed(2)} / ${(b.lengths.forearm/b.unit).toFixed(2)} H`,G);
 c.restore();
}
function drawBody(v){
 const g=geometryCache.get(BODY_SOURCE),t=g?.frames[v.depth];if(!t)return false;
 const cv=$('depth-cards');if(cv.width!==640||cv.height!==900){cv.width=640;cv.height=900;}
 const c=cv.getContext('2d');c.drawImage(g.back,0,0);c.save();c.translate(320+t.x-320*t.scale,450+t.y-450*t.scale);c.scale(t.scale,t.scale);
 const b=g.builds[v.bodyBuild==='broad'?1:0];c.drawImage(g[b.key],0,0);if(v.bodyGuides)drawBodyGuides(c,b);c.restore();return true;
}
