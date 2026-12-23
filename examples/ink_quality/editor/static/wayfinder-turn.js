'use strict';
const TURN_SOURCE='wayfinder-turn/1',TURN_W=720,TURN_H=840;
const turnInk='#22243c';
const tr=(a,b,t)=>({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,depth:a.depth+(b.depth-a.depth)*t});
function turnPath(c,ps,closed=false,smooth=false){
 c.beginPath();if(!ps.length)return;
 if(!smooth||ps.length<3){c.moveTo(ps[0].x,ps[0].y);for(const p of ps.slice(1))c.lineTo(p.x,p.y);}
 else if(closed){const first=tr(ps.at(-1),ps[0],.5);c.moveTo(first.x,first.y);for(let i=0;i<ps.length;i++){const a=ps[i],end=tr(a,ps[(i+1)%ps.length],.5);c.quadraticCurveTo(a.x,a.y,end.x,end.y);}}
 else{c.moveTo(ps[0].x,ps[0].y);for(let i=1;i<ps.length-1;i++){const a=ps[i],end=tr(a,ps[i+1],.5);c.quadraticCurveTo(a.x,a.y,end.x,end.y);}c.lineTo(ps.at(-1).x,ps.at(-1).y);}
 if(closed)c.closePath();
}
function turnPaint(c,ps,fill,stroke=null,w=2,closed=true,smooth=true){
 turnPath(c,ps,closed,smooth);if(fill){c.fillStyle=fill;c.fill();}if(stroke){c.strokeStyle=stroke;c.lineWidth=w;c.stroke();}
}
function turnGrad(c,x,y,rx,ry,stops){const g=c.createLinearGradient(x,y,rx,ry);for(const [n,s] of stops)g.addColorStop(n,s);return g;}
function turnBloom(c,p,r,color,strength){const g=c.createRadialGradient(p.x,p.y,1,p.x,p.y,r);g.addColorStop(0,color);g.addColorStop(1,'#e8b48700');c.save();c.globalAlpha=strength;c.fillStyle=g;c.fillRect(p.x-r,p.y-r,r*2,r*2);c.restore();}
function turnBackground(){
 const cv=document.createElement('canvas');cv.width=TURN_W;cv.height=TURN_H;const c=cv.getContext('2d');c.fillStyle=turnGrad(c,100,10,610,800,[[0,'#172238'],[.63,'#334c5c'],[1,'#1c2b3f']]);c.fillRect(0,0,TURN_W,TURN_H);
 turnBloom(c,{x:320,y:371},341,'#83b3b4',.39);turnBloom(c,{x:654,y:122},272,'#88748f',.26);
 c.strokeStyle='#aac0b45c';c.lineWidth=2;c.beginPath();c.moveTo(107,840);c.lineTo(107,333);c.quadraticCurveTo(111,123,360,66);c.quadraticCurveTo(609,123,613,333);c.lineTo(613,840);c.stroke();
 c.strokeStyle='#91bcb45c';c.lineWidth=2.5;for(const x of [123,597]){c.beginPath();c.moveTo(x,249);c.lineTo(x,578);c.stroke();}
 c.fillStyle='#c6d8d144';for(let i=0;i<440;i++){const x=(i*97+13)%716,y=(i*137+i*i)%833;c.fillRect(x,y,i%3*.32+.36,.6);}
 return cv;
}
const turnOutline=r=>[...r.map(q=>q.left),...r.slice().reverse().map(q=>q.right)];
function drawTurnBust(c,f){
 const s=f.shoulders,j=f.collar;const near=f.yaw<0?1:0,far=1-near;
 const gold=turnGrad(c,160,545,595,830,[[0,'#ffca88'],[.47,'#bc774e'],[1,'#71475d']]);
 const goldDark=turnGrad(c,255,570,618,812,[[0,'#d89760'],[.68,'#a05f51'],[1,'#66455f']]);
 const bottom=q=>({x:q.x,y:863});
 // A simple silhouette around the projected cape shoulders. It uses angular extremes, not a flat scale.
 const left=s.slice().sort((a,b)=>a.x-b.x)[0],right=s.slice().sort((a,b)=>b.x-a.x)[0];
 const tuck=p=>({...p,y:p.y+24});
 const neck=turnOutline(f.throat.map((q,i)=>i===3?{left:tuck(q.left),right:tuck(q.right)}:q));
 turnPaint(c,neck,turnGrad(c,293,520,487,601,[[0,'#dc9f7d'],[.53,'#a46f68'],[1,'#724a64']]),turnInk,2.85);
 turnPaint(c,[tr(f.throat[1].left,f.throat[1].right,.36),tr(f.throat[2].left,f.throat[2].right,.34),tr(f.throat[3].left,f.throat[3].right,.44)],null,'#edb38e',1.25,false);
 const throat=f.throat[3],lt={x:throat.left.x-16,y:throat.left.y+4},rt={x:throat.right.x+16,y:throat.right.y+4};
 const throatLow={x:(throat.left.x+throat.right.x)/2,y:(throat.left.y+throat.right.y)/2+15};
 const hull=[bottom({x:left.x-18}),{x:left.x-15,y:810},left,tr(left,lt,.32),lt,throatLow,rt,tr(right,rt,.32),right,{x:right.x+15,y:810},bottom({x:right.x+18})];
 turnPaint(c,hull,gold,turnInk,4);
 c.save();turnPath(c,hull,true,true);c.clip();
 const front=Math.abs(f.yaw)<89;
 if(front){
  turnPaint(c,[lt,throatLow,rt,j[3],j[5],bottom(s[7]),bottom(s[7]),j[4],j[2]],turnGrad(c,260,565,535,835,[[0,'#527985'],[.65,'#334b64'],[1,'#243449']]),turnInk,2.5);
 }else{turnPaint(c,[lt,throatLow,rt,j[3],tr(rt,j[3],.6)],'#486374');}
 turnPaint(c,[lt,throatLow,rt],null,'#c9a88e',1.45,false);
 for(const k of [far,near]){
  const shoulder=s[k],breast=s[4+k],back=s[8+k],a=j[2+k],b=j[4+k],d=j[6+k],face=Math.cos(f.yaw*Math.PI/180)+(k===0?1:-1)*Math.sin(f.yaw*Math.PI/180)*.58;
  if(face>.01){
   turnPaint(c,[tr(a,shoulder,.20),a,d,b,tr(b,breast,.27),tr(shoulder,breast,.51)],k===0?'#edb47e':goldDark,turnInk,2.9,true,false);
   turnPaint(c,[tr(a,shoulder,.22),tr(a,d,.53),tr(b,d,.35)],null,k===0?'#ffe1ab':'#c8978d',1.4,false);
  }
  turnPaint(c,[tr(shoulder,back,.13),tr(shoulder,breast,.34),tr(breast,bottom(breast),.56),bottom({x:breast.x})],null,turnInk,2.1,false);
  turnPaint(c,[tr(shoulder,back,.35),tr(back,bottom(back),.56),bottom(back)],null,'#efb689',1.1,false);
  if(k===0&&face>.25){const t=tr(breast,d,.43),y=t.y+27,w=21*Math.min(1,face);turnPaint(c,[{x:t.x-w,y:y-8},{x:t.x+w*.8,y:y-12},{x:t.x+w,y:y+1},{x:t.x-w,y:y+6}], '#507377',turnInk,1.65,true,false);turnPaint(c,[{x:t.x-w*.62,y:y-1},{x:t.x+w*.46,y:y-3}],null,'#f3db9f',1.8,false);}
 }
 c.restore();

}
function drawTurnEar(c,e){
 if(e.visible<-.02)return;
 const v=e.visible,p=e.front;
 turnPaint(c,[e.top,e.back,e.lobe,e.front],turnGrad(c,e.top.x-20,e.top.y,e.front.x+20,e.lobe.y,[[0,'#ce8d75'],[1,'#8f5d70']]),turnInk,2.65);
 turnPaint(c,[tr(e.top,p,.43),tr(e.back,p,.41),tr(e.lobe,p,.30),tr(p,e.back,.28)],'#965f71','#704358',1.35);
 if(v>.24)turnPaint(c,[tr(e.top,e.back,.31),tr(e.back,p,.39),tr(e.lobe,p,.56)],null,'#efb092',1.45,false);
}
function drawTurnEye(c,e){
 if(e.visible<=.055)return;
 const start=e.outer,end=e.inner,m=e.iris;
 const width=Math.abs(start.x-end.x);if(width<7)return;
 const eye=[start,e.upper,end,e.lower];
 c.save();c.globalAlpha=Math.min(1,(e.visible-.055)/.12);
 turnPaint(c,[tr(start,e.browC,.22),tr(e.upper,e.browB,.40),tr(end,e.browA,.14),tr(e.lower,e.iris,.17)],'#85536961');
 turnPaint(c,eye,'#f0d5b8',turnInk,2.15);
 c.save();turnPath(c,eye,true,true);c.clip();
 const radius=Math.min(width*.30,18),ry=Math.min(17,10+radius*.46),g=c.createRadialGradient(m.x,m.y+4,2,m.x,m.y,Math.max(8,radius));g.addColorStop(0,'#a4b393');g.addColorStop(.59,'#6b968e');g.addColorStop(1,'#2b5262');
 c.fillStyle=g;c.beginPath();c.ellipse(m.x,m.y,radius,ry,0,0,Math.PI*2);c.fill();c.strokeStyle='#31425b';c.lineWidth=1.5;c.stroke();
 c.fillStyle='#252837';c.beginPath();c.ellipse(m.x,m.y,Math.max(2,radius*.43),ry*.51,0,0,Math.PI*2);c.fill();
 c.fillStyle='#ffeecd';c.beginPath();c.ellipse(m.x-Math.min(4,radius*.24),m.y-4,Math.min(4,radius*.26),2.9,0,0,Math.PI*2);c.fill();
 c.restore();
 turnPaint(c,[start,e.upper,end],null,'#2c273b',4.45,false);
 turnPaint(c,[tr(start,e.lower,.38),e.lower,tr(e.lower,end,.68)],null,'#bc7e75',1.35,false);
 const brow=[e.browC,e.browB,e.browA,{x:e.browA.x,y:e.browA.y+6},{x:e.browB.x,y:e.browB.y+8},{x:e.browC.x,y:e.browC.y+3}];turnPaint(c,brow,'#343044');
 c.restore();
}
function turnSkinOutline(f){
 const l=f.skin.map(q=>q.left),r=f.skin.map(q=>q.right),a=f.yaw,n=f.nose,m=f.lips;
 const nearEdge=a<0?l:r;const sign=a<0?-1:1;
 const mix=Math.max(0,Math.min(1,((n[2].x-nearEdge[4].x)*sign-7)/29));
 const boundaryAt=y=>{const k=nearEdge.findIndex(p=>p.y>=y);if(k<1)return nearEdge[k===0?0:nearEdge.length-1];const a=nearEdge[k-1],b=nearEdge[k];return tr(a,b,(y-a.y)/(b.y-a.y));};
 const edits=[n[0],n[1],n[2],n[3],{x:m[2].x,y:m[2].y-7},{x:m[5].x,y:m[5].y+5}].sort((p,q)=>p.y-q.y);
 const seam=edits.map(p=>tr(boundaryAt(p.y),p,mix));
 const first=nearEdge.findIndex(p=>p.y>=edits[0].y),last=nearEdge.findIndex(p=>p.y>edits.at(-1).y);
 if(first>=0&&last>=first)nearEdge.splice(first,last-first,...seam);

 return [...l,...r.reverse()];
}
function drawTurnHair(c,f){
 const A=f.hair,side=Math.sign(f.yaw)||1;
 const a=Math.abs(f.yaw);
 const edge=side>0?A[6].left:A[6].right,other=side>0?A[4].right:A[4].left;
 const forehead=f.fringe.filter((p,i)=>side>0?i<=11-Math.floor(a/13):i>=Math.floor(a/13));
 const pts=[edge,...forehead,other].slice().sort((l,r)=>l.x-r.x);
 const lowL=A[6].left,lowR=A[6].right;
 const cap=[...A.slice(0,5).map(d=>d.left),lowL,...pts,lowR,...A.slice(0,5).reverse().map(d=>d.right)];
 turnPaint(c,cap,turnGrad(c,A[1].left.x,A[1].left.y,A[6].right.x,A[6].right.y,[[0,'#586479'],[.43,'#30394e'],[1,'#202639']]),turnInk,3.65);
 c.save();turnPath(c,cap,true,true);c.clip();
 const lone=Math.min(1,Math.max(0,(a-26)/45)),r=f.hair;
 const sidePoints=[tr(r[5].left,r[5].right,.10),tr(r[3].left,r[3].right,.24),tr(r[2].left,r[2].right,.42),tr(r[1].left,r[1].right,.66),tr(r[2].left,r[2].right,.89),tr(r[3].left,r[3].right,.94),tr(r[4].left,r[4].right,.92)];
 const sweep=[...f.sweep];if(side<0){for(const p of sidePoints)p.x=2*360-p.x;sidePoints.reverse();}
 const sorted=sweep.map((p,i)=>tr(p,sidePoints[i],lone)),tip=sorted.at(-1);
 c.globalAlpha=.52;
 turnPaint(c,[...sorted,tr(tip,lowR,.47),...sorted.slice().reverse().map((p,i)=>({x:p.x+12,y:p.y+16+i*2}))],'#839594');
 c.globalAlpha=.65;
 turnPaint(c,[...sorted.slice(0,5).map((p,i)=>tr(p,A[1].left,.12+i*.022))],null,'#b3c2b2',1.65,false);
 turnPaint(c,sorted.map((p,i)=>({x:p.x+5,y:p.y+8+i*.5})),null,'#a9b3b0',1.2,false);
 turnPaint(c,sorted.map((p,i)=>({x:p.x+4+i,y:p.y+22+i})),null,'#7d9a9b',1.3,false);
 turnPaint(c,sorted.map((p,i)=>({x:p.x+7+i,y:p.y+33+i})),null,'#677e87',1.05,false);
 for(let i=1;i<6;i++){const p=sorted[i],q=sorted[i-1];turnPaint(c,[tr(p,q,.50),{x:q.x-7,y:q.y+6},{x:q.x-14,y:q.y+16}],null,'#d4bf9d',.85,false);}
 c.restore();
}
function drawTurnHead(c,f){
 const a=f.yaw,n=f.nose,m=f.lips,skin=turnSkinOutline(f),scalp=f.hair,sign=a<0?-1:1;
 const hairLayer=turnOutline(scalp),L=f.skin[4].left,R=f.skin[4].right;
 turnPaint(c,hairLayer,turnGrad(c,scalp[2].left.x,205,scalp[4].right.x,385,[[0,'#3a4a63'],[1,'#20263c']]),turnInk,3.65);
 for(const ear of [f.leftEar,f.rightEar])if(ear.visible<=.28)drawTurnEar(c,ear);
 turnPaint(c,skin,turnGrad(c,L.x+12,252,R.x+30,471,[[0,'#bb7c71'],[.28,'#e5aa88'],[.61,'#c18775'],[1,'#895b72']]),turnInk,3.55);
 c.save();turnPath(c,skin,true,true);c.clip();
 turnBloom(c,tr(f.cheeks[0],f.center[1],.2),90,'#ffcf98',.68);turnBloom(c,tr(f.cheeks[1],f.center[2],.22),74,'#e1a09d',.57);
 const j=f.skin[7];
 const soft=turnGrad(c,L.x+20,L.y+14,R.x+19,j.right.y+26,[[0,'#a8728312'],[.51,'#98688012'],[1,'#74475c64']]);
 turnPaint(c,[L,tr(L,f.cheeks[0],.4),f.cheeks[2],j.left,f.skin[9].left,f.skin[9].right,j.right,R,{x:R.x+22,y:R.y+87},{x:L.x-24,y:L.y+87}],soft);
 turnBloom(c,tr(f.center[4],f.center[5],.69),60,'#edb18e',.34);
 const visibleEyes=[f.leftEye,f.rightEye].sort((l,r)=>l.iris.depth-r.iris.depth);
 for(const e of visibleEyes)drawTurnEye(c,e);
 const lipVisibility=Math.min(1,Math.abs(a)/65);
 const near=a<0?m[4]:m[0],nearPeak=a<0?m[3]:m[1],far=a<0?m[0]:m[4],farPeak=a<0?m[1]:m[3];
 turnPaint(c,[near,nearPeak,m[2],tr(farPeak,m[2],lipVisibility),tr(far,m[2],lipVisibility),m[5]],'#986377','#7a485c',1.15);
 turnPaint(c,[near,m[2],tr(far,m[2],lipVisibility)],null,'#624052',1.7,false);
 turnPaint(c,[tr(m[5],near,.30),tr(m[5],m[2],.41)],null,'#f0b093',1.2,false);
 turnPaint(c,[tr(m[5],f.center[5],.62),tr(m[5],f.center[5],.51)],null,'#efba9b',1.1,false);
 const cheek=sign>0?f.cheeks[2]:f.cheeks[3];for(let t=0;t<8;t++){const x=cheek.x+((t*17)%29-14),y=cheek.y+((t*13)%19-13);c.fillStyle='#9a576666';c.fillRect(x,y,1.1+(t%3)*.35,1.3);}
 c.restore();
 const wing=a<0?n[5]:n[4],other=a<0?n[4]:n[5];
 const sideFade=Math.min(1,Math.abs(a)/72),shade=tr(other,n[3],sideFade);
 if(Math.abs(a)<64){
  turnPaint(c,[n[0],n[1],n[2],n[3],shade,wing],turnGrad(c,n[0].x-10,n[0].y,n[2].x+16,n[3].y,[[0,'#f3bc91'],[.61,'#d8957d'],[1,'#9b6170']]));
 }
 turnPaint(c,[tr(n[0],n[1],.24),n[1],tr(n[1],n[2],.85)],null,'#ffd2a1',1.75,false);
 turnPaint(c,[tr(wing,n[2],.34),tr(wing,n[3],.56),n[3],shade],null,'#774859',1.58,false);
 drawTurnHair(c,f);
 for(const ear of [f.leftEar,f.rightEar])if(ear.visible>.28)drawTurnEar(c,ear);
}
function drawTurnGuides(c,f){
 const cyan='#a5fff1',gold='#ffe3a0';c.save();
 function line(ps,color){c.setLineDash([5,4]);turnPaint(c,ps,null,color,1.45,false);}
 function dot(p,color){c.setLineDash([]);c.beginPath();c.arc(p.x,p.y,4.3,0,Math.PI*2);c.fillStyle='#203049';c.fill();c.strokeStyle=color;c.lineWidth=1.7;c.stroke();}
 function tag(x,y,text,color){c.font='600 13px system-ui';c.fillStyle='#172538';c.fillRect(x,y-15,c.measureText(text).width+12,21);c.fillStyle=color;c.fillText(text,x+6,y);}
 line(f.center,gold);for(const p of f.center)dot(p,gold);
 for(const e of [f.leftEye,f.rightEye])if(e.visible>.055){line([e.outer,e.iris,e.inner],cyan);for(const p of [e.outer,e.iris,e.inner,e.browB])dot(p,cyan);}
 for(const e of [f.leftEar,f.rightEar])if(e.visible>.30){line([e.top,e.back,e.lobe],cyan);dot(e.front,cyan);}
 for(const p of [f.nose[0],f.nose[2],f.lips[2]])dot(p,gold);
 line([f.shoulders[0],f.shoulders[6],f.shoulders[1]],cyan);for(const p of [f.shoulders[0],f.shoulders[1],f.shoulders[6]])dot(p,cyan);
 tag(28,52,`YAW ${f.yaw>0?'+':''}${f.yaw}°`,gold);tag(28,78,'GOLD: FACE CENTERLINE',gold);tag(28,104,'TEAL: PROJECTED LANDMARKS',cyan);
 if(Math.abs(f.yaw)>=60)tag(28,130,'HIDDEN EYE NOT DRAWN',cyan);
 c.restore();
}
function turnPlanValid(p){
 const point=q=>q&&Number.isFinite(q.x)&&Number.isFinite(q.y)&&Number.isFinite(q.depth)&&Math.abs(q.x)<1000&&Math.abs(q.y)<1100&&Math.abs(q.depth)<290;
 if(p?.shot!=='wayfinder-turn'||p.frames?.length!==37)return false;
 const sizes={skin:10,hair:8,center:6,fringe:11,sweep:7,nose:6,lips:6,cheeks:4,shoulders:10,collar:8,neck:7,throat:4};
 return p.frames.every((f,i)=>f&&f.index===i&&f.yaw===(i-18)*5&&Object.entries(sizes).every(([k,n])=>Array.isArray(f[k])&&f[k].length===n&&f[k].every(q=>k==='skin'||k==='hair'||k==='throat'?point(q.left)&&point(q.right):point(q)))
  &&['leftEye','rightEye','leftEar','rightEar'].every(k=>f[k]&&Number.isFinite(f[k].visible)&&Object.entries(f[k]).every(([key,val])=>key==='visible'||point(val))));
}
function turnScene(p){if(!turnPlanValid(p))throw Error('Kosika returned an invalid depth study.');return {frames:p.frames,back:turnBackground()};}
function drawWayfinderTurn(v){
 const g=geometryCache.get(TURN_SOURCE),f=g?.frames[v.turnIndex];if(!f)return false;
 const cv=$('depth-cards');if(cv.width!==TURN_W||cv.height!==TURN_H){cv.width=TURN_W;cv.height=TURN_H;}
 const c=cv.getContext('2d');c.drawImage(g.back,0,0);c.save();c.lineCap='round';c.lineJoin='round';drawTurnBust(c,f);drawTurnHead(c,f);if(v.turnGuides)drawTurnGuides(c,f);c.restore();return true;
}
