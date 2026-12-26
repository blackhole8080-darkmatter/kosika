const $=s=>document.getElementById(s), canvas=$('view'), g=canvas.getContext('2d'), reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const catalog={woven:['Woven orb','orbs'],petal:['Petal orb','orbs'],shell:['Orbital shell','projector'],figure:['Anatomy rig','figure']};
const palettes={
 glass:{ink:'238,246,247',wire:'150,190,202',hot:'255,209,139',deep:'123,160,167',stage:['#2b3e43','#141f26','#0a1117']},
 classic:{ink:'249,240,229',wire:'195,144,255',hot:'255,211,134',deep:'117,77,200',stage:['#2a1d3c','#171222','#0b0b13']},
 chalk:{ink:'251,248,236',wire:'185,195,181',hot:'239,225,185',deep:'127,147,128',stage:['#26322d','#171d1a','#0a0d0c']},
 cyan:{ink:'219,253,255',wire:'74,178,238',hot:'100,254,225',deep:'31,151,207',stage:['#124149','#081f2c','#030d17']},
 blueprint:{ink:'240,248,255',wire:'126,184,251',hot:'236,247,255',deep:'86,146,209',stage:['#204d83','#15335d','#0b1b37']},
 ember:{ink:'255,227,202',wire:'229,85,94',hot:'255,183,98',deep:'184,56,64',stage:['#461e24','#251116','#11090f']}
};
let theme='glass';
function setTheme(value){if(!Object.hasOwn(palettes,value))return;theme=value;document.documentElement.dataset.theme=value;$('theme').value=value;}
$('theme').onchange=e=>setTheme(e.target.value);setTheme('glass');
let id='woven',ready=false,worker=null,workerURL=null,timer=0,job=0,stage='idle',data=null,proof='',spinning=!reduced,clock=0,last=0,yaw=.54,pitch=.18,grab=null,buildAt=0,placedAt=0,auto=0;
function note(s,error=false){$('detail').textContent=s;$('detail').classList.toggle('error',error)}
function summary(extra){$('receiptText').textContent=`${catalog[id][0]} · run ${job}\n${extra}\n\nKosika: geometry.\nBrowser: validation, perspective, lighting and playback.\nKosi and ORION are scripted stage indicators. Test Medic indicates browser structural checks, not a deployed superagent. No AI inference, guest VM, screen capture, network or host control.`}
function free(){if(worker)worker.terminate();if(workerURL)URL.revokeObjectURL(workerURL);worker=workerURL=null;ready=false}
function finishFail(msg){clearTimeout(timer);stage='error';data=null;note(msg,true);summary(msg);free()}
function start(){
 workerURL=URL.createObjectURL(new Blob([EXEC,'\n',WORKER],{type:'text/javascript'}));worker=new Worker(workerURL);const live=worker;
 worker.onerror=()=>finishFail('The offline engine stopped. Try Rebuild.');
 worker.onmessage=({data:h})=>{if(live!==worker)return;if(h.ready){ready=true;kick();return}if(h.job!==job&&h.job!==undefined)return;if(h.error||h.result?.error){finishFail('Kosika could not complete this build.');return}
  if(stage!=='compute')return;
  const replyJob=job;setTimeout(()=>{if(replyJob!==job||stage!=='compute')return;stage='reviewing';note('CHECKING · browser validation');summary('Kosika returned geometry. The browser is checking the result.');setTimeout(()=>{if(replyJob!==job||stage!=='reviewing')return;try{const val=validate(id,h.result);data=val.data;proof=val.proof;stage='assembling';placedAt=performance.now();note('ASSEMBLING · validated Kosika data');summary('Generated and checked: '+proof+'\nAssembling the view.');}catch(e){finishFail('Geometry check failed. Result withheld.');}},reduced?0:820);},reduced?0:Math.max(0,1560-(performance.now()-buildAt)));
 };
 const raw=atob(BIN),bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));worker.postMessage({start:true,sources:SOURCES,wasm:bytes.buffer},[bytes.buffer]);
}
function kick(){if(ready&&stage==='compute')worker.postMessage({job,module:catalog[id][1]});}
function run(next){clearTimeout(auto);if(stage==='compute'){free()}id=next;job++;data=null;clock=0;proof='';buildAt=performance.now();yaw=id==='figure'?.57:.62;pitch=id==='figure'?.10:.30;stage='compute';$('modelLabel').textContent=catalog[id][0];for(const b of document.querySelectorAll('[data-id]'))b.setAttribute('aria-pressed',b.dataset.id===id);note('GENERATING · Kosika');summary('Running the existing Kosika generator.');clearTimeout(timer);timer=setTimeout(()=>finishFail('Build timed out. Try Rebuild.'),55000);if(!worker){try{start()}catch(_){finishFail('This browser could not start the offline engine.')}}else kick();}
function stop(){edgePreviewUntil=0;clearTimeout(auto);clearTimeout(timer);if(stage==='compute'||stage==='reviewing'||stage==='assembling'){free();data=null;stage='stopped';note('STOPPED · no result released');summary('Stopped before projection.');}spinning=false;uiSpin();}
function uiSpin(){$('turn').textContent=spinning?'Spin on':'Spin off';$('turn').setAttribute('aria-pressed',spinning)}
function check(ok){if(!ok)throw Error('Invalid model')}
const xyz=p=>{check([p?.x,p?.y,p?.z].every(Number.isFinite));return [p.x,p.y,p.z]}, d=(a,b)=>Math.hypot(...a.map((v,k)=>v-b[k]));
function validate(m,p){
 if(m==='woven'||m==='petal'){const key=m==='woven'?'weave':'petals',n=m==='woven'?12:9;check(p.frames.length===13);const f=p.frames.map(z=>{check(z[key].length===n);return z[key].map(r=>{check(r.length===73);const row=r.map(xyz);check(d(row[0],row.at(-1))<.001);return row})});check(d(f[0][0][7],f[12][0][7])<.001&&d(f[0][0][7],f[4][0][7])>.04);return {data:f,proof:`${n} closed curves · 13 deformation frames`};}
 if(m==='shell'){check(p.rings.length===20&&p.rails.length===3&&p.nodes.length===27);const rings=p.rings.map(row=>{check(row.length===37);return row.map(q=>{const v=xyz(q);check(Math.abs(Math.hypot(...v)-1)<.00001);return v})});return {data:{rings,rails:p.rails.map(r=>r.map(xyz)),nodes:p.nodes.map(xyz)},proof:'20 checked rings · 3 guide rails · 27 nodes'};}
 if(m==='figure'){check(p.rig.bones.length===32&&p.parts.length===31);const bones=p.rig.bones.map((b,i)=>{check(Number.isInteger(b.parent)&&b.parent<i&&(i===0?b.parent===-1:b.parent>=0));return [xyz(b.pivot),b.parent]});const parts=p.parts.map(s=>{const v=s.mesh.vertices.map(xyz);const f=s.mesh.faces.map(f=>{const ids=[f.a,f.b,f.c];check(ids.every(k=>Number.isInteger(k)&&k>=0&&k<v.length));return ids});return{v,f}});const n=parts.reduce((v,p)=>v+p.f.length,0);return {data:{bones,parts},proof:`${bones.length} joints · ${n} checked triangle faces`};}

 throw Error('Unknown catalog entry');
}
const rgba=(s,a)=>`rgba(${s},${Math.min(1,Math.max(0,a))})`;
function draw(t){const {ink:white,wire:violet,hot:gold,deep,stage:bg}=palettes[theme],w=innerWidth,h=innerHeight,k=Math.min(2,devicePixelRatio||1);if(canvas.width!==Math.round(w*k)||canvas.height!==Math.round(h*k)){canvas.width=Math.round(w*k);canvas.height=Math.round(h*k)}g.setTransform(k,0,0,k,0,0);
 const dt=Math.min(.05,(t-last)/1000||0);last=t;if(spinning&&stage==='projected')clock+=dt;
 const cx=w*(w<580?.50:.55),cy=h*(w<580?.48:.51),sz=Math.min(w*.31,h*.315); const ct=Math.cos(yaw+clock*.28),st=Math.sin(yaw+clock*.28),cp=Math.cos(pitch),sp=Math.sin(pitch);
 const fog=g.createRadialGradient(cx,cy,5,cx,cy,Math.max(w,h)*.58);fog.addColorStop(0,bg[0]);fog.addColorStop(.48,bg[1]);fog.addColorStop(1,bg[2]);g.fillStyle=fog;g.fillRect(0,0,w,h);
 const line=(a,b,c,o,s=1)=>{g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.strokeStyle=rgba(c,o);g.lineWidth=s;g.stroke()};
 const dot=(p,r,c,o)=>{g.beginPath();g.arc(p[0],p[1],r,0,6.284);g.fillStyle=rgba(c,o);g.fill()};
 const glow=(x,y,r,c,o)=>{const a=g.createRadialGradient(x,y,0,x,y,r);a.addColorStop(0,rgba(c,o));a.addColorStop(.36,rgba(c,o*.37));a.addColorStop(1,rgba(c,0));g.fillStyle=a;g.fillRect(x-r,y-r,2*r,2*r)};
 const pr=([x,y,z])=>{let X=x*ct+z*st,Z=z*ct-x*st,Y=y*cp-Z*sp,D=y*sp+Z*cp,s=sz/(1-D*.15);return [cx+s*X,cy-s*Y,D]};
 if(theme==='glass'){
  const ambience=g.createRadialGradient(w*.31,h*.36,7,w*.31,h*.36,w*.6);ambience.addColorStop(0,'#b6d3d327');ambience.addColorStop(.43,'#77918a10');ambience.addColorStop(1,'#88a6a300');g.fillStyle=ambience;g.fillRect(0,0,w,h);
  const bronze=g.createRadialGradient(w*.84,h*.74,10,w*.84,h*.74,w*.52);bronze.addColorStop(0,'#d49c613d');bronze.addColorStop(1,'#d49c6100');g.fillStyle=bronze;g.fillRect(0,0,w,h);
 }
 const grid=theme==='blueprint'?23:38;
 for(let x=30,i=0;x<w;x+=grid,i++)line([x,h*.26],[x,h*.82],white,theme==='blueprint'?(i%4===0?.24:.09):.058,.65);
 for(let y=h*.26,i=0;y<h*.83;y+=grid,i++)line([w*.035,y],[w*.965,y],white,theme==='blueprint'?(i%4===0?.23:.09):.065,.65);
 if(theme==='blueprint'){for(const x of [w*.046,w*.95]){line([x,h*.26],[x,h*.82],white,.42,.65);for(let j=0;j<30;j++)line([x-3,h*.26+j*h*.019],[x+(j%5===0?13:3),h*.26+j*h*.019],white,.28,.8);}}
 if(theme==='chalk'){
  g.fillStyle=rgba(white,.062);for(let i=0;i<2600;i++){const x=(i*379.127%1)*w,y=(i*191.713%1)*h;g.fillRect(x,y,i%5===0?2:1,1);}
  for(let i=0;i<66;i++){const x=(i*82.061%1)*w,y=h*(.23+.58*(i*53.927%1));line([x,y],[x+12+i%24,y+.7],white,.018+i%4*.006,1.4);}
 }
 for(let i=0;i<90;i++){let a=i*.388,r=sz*(1.07+.32*Math.sin(i*8.4)),p=[cx+Math.cos(a)*r,cy+Math.sin(a)*r*.84];dot(p,i%9?1:1.65,i%8===0?gold:violet,.16+i%7*.052)}
 const orbit=(r,tilt,alpha,col)=>{for(let i=0;i<122;i++){let a=i/122*6.283,b=(i+1)/122*6.283,map=t=>pr([r*Math.cos(t),r*Math.sin(t)*Math.sin(tilt),r*Math.sin(t)*Math.cos(tilt)]);if(i%8!==7)line(map(a),map(b),col,alpha,.7)}};
 orbit(1.33,.21,.33,violet);orbit(1.42,1.36,.16,white);
 if(data){const u=stage==='assembling'&&!reduced?Math.min(1,(t-placedAt)/2100):1;
  if(stage==='assembling'&&u===1){stage='projected';clearTimeout(timer);note(proof+' · PROJECTED');summary('Generated and checked: '+proof+'\nProjected from this run.');}
  let segments=[];
  const edge=(a,b,col=white,s=.92)=>segments.push([pr(a),pr(b),col,s]);
  if(id==='woven'||id==='petal'){
   const frame=(clock*.29)%1*12,i=Math.floor(frame),f=frame-i, rows=data[i],next=data[i+1];glow(cx,cy,sz*.63,violet,.38);glow(cx,cy,sz*.27,gold,.40);
   rows.forEach((p,k)=>{const q=p.map((v,j)=>v.map((n,d)=>n+(next[k][j][d]-n)*f));for(let j=1;j<q.length*u;j++)edge(q[j-1],q[j],k%4===2?gold:k%4===0?violet:white,1.27);if(u>.7&&k%2===0)for(let j=6;j<72;j+=12){const at=pr(q[j]);dot(at,.77+Math.max(0,at[2])*.86,white,.43);if(at[2]>.34)glow(at[0],at[1],sz*.049,k%4?gold:violet,.48);}});
  }else if(id==='shell'){
   glow(cx,cy,sz*.72,violet,.42);glow(cx,cy,sz*.29,gold,.59);data.rings.forEach((r,j)=>{if(j>=Math.ceil(u*data.rings.length))return;r.forEach((v,i)=>{if(i){edge(r[i-1],v,j%3?white:violet,.87);if(j&&i%2===0)edge(data.rings[j-1][i],v,violet,.68)}})});data.rails.forEach((r,k)=>{for(let j=1;j<r.length*u;j++)if(j%9!==0)edge(r[j-1],r[j],k===1?gold:violet,.85)});for(const v of data.nodes){const p=pr(v);if(p[2]>.3){glow(p[0],p[1],sz*.075,gold,.53);dot(p,1.9,white,.91)}}
  }else if(id==='figure'){
   glow(cx,cy,sz,deep,.37);const norm=v=>[v[0]*1.28,(v[1]-.015)*1.28,v[2]*1.28];const seen=new Set();data.parts.slice(0,Math.ceil(u*data.parts.length)).forEach(({v,f},k)=>{seen.clear();f.forEach(row=>{for(let i=0;i<3;i++){const a=row[i],b=row[(i+1)%3],key=Math.min(a,b)+':'+Math.max(a,b);if(!seen.has(key)){seen.add(key);edge(norm(v[a]),norm(v[b]),k%4===2?violet:white,k<6?1.15:.95)}}})});if(u===1)for(const [v,b] of data.bones){const a=pr(norm(v));if(b>=0){const q=pr(norm(data.bones[b][0]));line(q,a,gold,.29,.95);if(a[2]>-.18)dot(a,1.75,gold,.79)}}

  }
  for(const [a,b,c,s] of segments.sort((u,v)=>u[0][2]-v[0][2])){const z=Math.max(0,Math.min(1,(a[2]+1)*.5));line(a,b,c,.21+z*.66,s*(.76+z*.51));if(z>.64){if(theme==='chalk'){const shift=Math.sin(a[0]*1.3)*.70;line([a[0]+shift,a[1]-.7],[b[0]+shift,b[1]-.7],white,.15,s*.53);}else line(a,b,c,theme==='blueprint'?.04:.082,3.4);}}
 }else if(stage==='compute'){
 const a=(t-buildAt)*.002;const p=pr([Math.sin(a)*.82,Math.sin(a*.7)*.55,Math.cos(a)*.82]);glow(p[0],p[1],sz*.22,violet,.6);dot(p,2.4,white,.91);
 }
 requestAnimationFrame(draw);
}
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);grab=[e.clientX,e.clientY,yaw,pitch]};canvas.onpointermove=e=>{if(grab){yaw=grab[2]+(e.clientX-grab[0])*.009;pitch=Math.max(-1.4,Math.min(1.4,grab[3]+(e.clientY-grab[1])*.009));}};canvas.onpointerup=canvas.onpointercancel=()=>grab=null;
document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>run(b.dataset.id));$('rebuild').onclick=()=>run(id);$('turn').onclick=()=>{spinning=!spinning;uiSpin()};$('stop').onclick=stop;window.addEventListener('keydown',e=>{if(e.key==='Escape'){clearTimeout(auto);stop()}});uiSpin();requestAnimationFrame(draw);auto=setTimeout(()=>run('woven'),250);
window.labCheck=()=>({id,stage,proof,job,hasData:!!data,clock,yaw,theme});
const pointers={kosi:'M3 3L24 18L14 19L10 28Z',nexus:'M3 3L26 8L15 16L12 28Z M13 8L18 12L14 16L10 12Z',medic:'M3 3L24 12L16 16L16 25L11 21L8 29Z'};
let prevRole='',pt=0;
function showRoster(open){$('lineup').hidden=!open;if(open)portraitFocus('');$('roster').setAttribute('aria-expanded',open);$(open?'closeRoster':'roster').focus();}
$('roster').onclick=()=>showRoster($('lineup').hidden);$('closeRoster').onclick=()=>showRoster(false);
function agentDisplay(t){
 const role=stage==='compute'?'kosi':stage==='reviewing'?'medic':stage==='assembling'?'nexus':'';
 if(role)edgePreviewUntil=0; const overlap=!role&&t<edgePreviewUntil;
 const status=overlap?'Preview · Kosi + ORION':role==='kosi'?'Kosi · generating':role==='medic'?'Test Medic · checking':role==='nexus'?'ORION · attaching receipt':stage==='projected'?'Projection ready':stage==='stopped'?'Stopped':stage==='error'?'Build withheld':'Ready';
 if($('presenceStatus').textContent!==status)$('presenceStatus').textContent=status;
 for(const k of ['kosi','medic','nexus'])$(k+'Orb').classList.toggle('live',k===role||(overlap&&k!=='medic'));
 setEdgeRoles(overlap?['kosi','nexus']:role?[role]:[]);
 const marker=$('agentCursor'); marker.hidden=!role||!$('lineup').hidden;
 if(!marker.hidden){if(role!==prevRole){prevRole=role;pt=t;$('cursorShape').setAttribute('d',pointers[role]);$('cursorTag').textContent=role==='kosi'?'Kosi':role==='medic'?'Test Medic':'ORION';marker.dataset.role=role;}
  const mobile=innerWidth<580,px=innerWidth*(role==='kosi'?(mobile?.36:.42):role==='medic'?(mobile?.52:.56):(mobile?.65:.69)),py=innerHeight*(role==='kosi'?.56:.45),L=Math.min(1,(t-pt)/(reduced?1:410)),u=L*L*(3-2*L);marker.style.transform=`translate(${px+(1-u)*innerWidth*.05}px,${py-(1-u)*42}px)`;
 }else prevRole='';
 requestAnimationFrame(agentDisplay);
}
requestAnimationFrame(agentDisplay);
const orbCanvases=Array.from(document.querySelectorAll('canvas[data-orb]')).map(c=>({c,g:c.getContext('2d'),role:c.dataset.orb}));
let paletteStyle=null,paletteSeen='',tejasLast=0,visualAt=0;
const phases={kosi:.061,nexus:.187,medic:.05};
function animateOrbs(t){
 requestAnimationFrame(animateOrbs); if(t-visualAt<29)return;visualAt=t;
 if(theme!==paletteSeen){const st=getComputedStyle(document.documentElement);paletteStyle={};for(const role of ['kosi','medic','nexus'])paletteStyle[role]=['tone','ink','shade'].map(k=>st.getPropertyValue('--'+role+'-'+k).trim());paletteSeen=theme;}
 const active=$('agentLight').dataset.role,dt=tejasLast?Math.min(.065,(t-tejasLast)/1000):0;tejasLast=t;
 for(const role in phases)if(!reduced)phases[role]+=dt*(active===role?{kosi:.36,nexus:.24,medic:.49}[role]:{kosi:.10,nexus:.078,medic:.13}[role]);
 for(const {c,g,role} of orbCanvases){const w=c.clientWidth,h=c.clientHeight;if(w<10||h<10||!g)continue;
  const d=Math.min(devicePixelRatio||1,1.6),k=Math.round(w*d),j=Math.round(h*d);if(c.width!==k||c.height!==j){c.width=k;c.height=j;}
  g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);const [tone,ink,shade]=paletteStyle[role];
  if(role==='kosi')paintTejas(g,w,h,phases[role],tone,ink,shade,active===role?1:.42);else paintOtherTejas(g,w,h,phases[role],tone,ink,shade,active===role,role);
 }
}
requestAnimationFrame(animateOrbs);
