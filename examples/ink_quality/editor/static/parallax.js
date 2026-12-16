'use strict';
const depthState={active:false,art:null,copy:null,selected:null,x:0,y:0,z:0,progress:null,lock:false,pending:false};
const dv=$('depth-view');
function depthDemo(id){if(!demos[id])return;$('depth-premise').value=demos[id].premise;$('depth-seed').value=demos[id].seed;}
depthDemo('salt');
function drawDepth(){
  const s=depthState;if(!s.active||!s.art)return;const a=s.art;
  const fit=Math.min(dv.clientWidth/a.width,dv.clientHeight/a.height);
  if(fit<=0)return;
  dv.style.setProperty('--depth-width',Math.floor(a.width*fit)+'px');dv.style.setProperty('--depth-height',Math.floor(a.height*fit)+'px');
  const base=1.22;
  for(const p of a.planes){
    const g=s.copy.querySelector(`[data-card="${p.id}"]`);g.setAttribute('visibility',p.hidden?'hidden':'visible');
    if(p.locked){g.removeAttribute('transform');continue;}
    const z=s.lock?6:p.z,scale=base*z/(z-.27*s.z),dx=-s.x*a.width*.012*a.focal/z,dy=-s.y*a.height*.006*a.focal/z;
    g.setAttribute('transform',`translate(${(a.width/2+dx).toFixed(4)} ${(a.height/2+dy).toFixed(4)}) scale(${scale.toFixed(6)}) translate(${-a.width/2} ${-a.height/2})`);
  }
  for(const k of ['x','y','z']){$('depth-'+k).value=Math.round(s[k]*100);$('depth-'+k+'-read').textContent=Math.round(s[k]*100);}
  $('stage-foot').textContent=`${a.planes.filter(p=>!p.hidden).length} / ${a.planes.length} planes visible · ${a.width} × ${a.height}`;
  $('render-stats').textContent=s.lock?'Linked plane control':'Depth-sorted parallax';
}
function depthRows(){
  const s=depthState,ls=$('layers');ls.replaceChildren();$('layer-count').textContent=s.art?.planes.length??0;$('depth-download').disabled=!s.art;$('header-export').disabled=!s.art;
  if(!s.art){$('doc-title').textContent='2.5D parallax';$('doc-subtitle').textContent='Flat art on separate depth planes';$('stage-foot').textContent='No layered scene';$('render-stats').textContent='';return;}
  const a=s.art;$('doc-title').textContent=a.title;$('doc-subtitle').textContent=`${safeCap(a.palette)} palette · ${a.planes.length} vector planes`;
  for(const p of [...a.planes].sort((a,b)=>a.z-b.z)){
    const row=document.createElement('div');row.className='layer-row'+(s.selected===p.id?' current':'')+(p.hidden?' dim':'');
    const b=document.createElement('button');b.type='button';b.className='layer-name';b.setAttribute('aria-pressed',s.selected===p.id);b.append(icon(p.locked?'type':'stack'),document.createTextNode(p.name));b.onclick=()=>{s.selected=p.id;depthRows();[...$('layers').querySelectorAll('.layer-name')].find(el=>el.textContent===p.name)?.focus();};
    const eye=document.createElement('button');eye.type='button';eye.className='eye';eye.setAttribute('aria-label',`${p.hidden?'Show':'Hide'} ${p.name}`);eye.append(icon(p.hidden?'eyeoff':'eye'));eye.onclick=()=>{p.hidden=!p.hidden;depthRows();[...$('layers').querySelectorAll('.eye')].find(el=>el.getAttribute('aria-label').endsWith(p.name))?.focus();};row.append(b,eye);ls.append(row);
  }
  const p=a.planes.find(p=>p.id===s.selected);$('depth-selection').textContent=p.locked?'Screen-locked. Camera travel does not move the title.':p.name+' · smaller depth means more movement';$('depth-plane').disabled=p.locked;$('depth-plane').value=p.locked?2.6:p.z;$('depth-plane-read').textContent=p.locked?'Locked':p.z.toFixed(1);drawDepth();
}
function displayDepth(on){
  const s=depthState;s.active=on;for(const id of ['depth-tools','depth-toolbar','depth-view','depth-inspect'])$(id).hidden=!on;
  if(!on){stopDepth();$('stage').classList.remove('depth-view');return;}
  for(const id of ['flat-toolbar','properties','exports','draft-panel'])$(id).hidden=true;
  $('stage').classList.add('depth-view');$('stage').classList.remove('phone');$('doc-type').textContent='PARALLAX SCENE';$('inspector-copy').textContent='Move the camera and set depth per plane.';depthRows();
}
async function buildDepth(){
  const s=depthState;if(s.pending||!$('depth-tools').reportValidity())return;const msg=$('depth-status');s.pending=true;$('depth-build').disabled=true;msg.textContent='Rendering layers with Kosika…';msg.classList.remove('error');
  try{
    const data=await api('/api/parallax',{premise:$('depth-premise').value,seed:$('depth-seed').valueAsNumber,palette:$('depth-palette').value,lit:!$('depth-unlit').checked});
    if(data.status!=='rendered')throw Error(safeCap(data.brief.status)+'. Previous scene stays on the canvas.');
    const dom=new DOMParser().parseFromString(data.svg,'image/svg+xml');if(dom.documentElement.localName!=='svg')throw Error('Layered render was not valid SVG');
    s.art=data;s.copy=document.importNode(dom.documentElement,true);s.selected='foreground';s.copy.id='depth-art';s.copy.setAttribute('role','img');s.copy.setAttribute('aria-label','Layered scene: '+data.title);
    dv.replaceChildren(s.copy);stopDepth();Object.assign(s,{x:0,y:0,z:0});msg.textContent='Drag the frame, or play the camera.';if(s.active)depthRows();
  }catch(e){msg.textContent=e.message;msg.classList.add('error');}
  finally{s.pending=false;$('depth-build').disabled=false;}
}
function stopDepth(){if(depthState.progress!==null)cancelAnimationFrame(depthState.progress);depthState.progress=null;$('depth-play').textContent='Play camera';$('depth-play').setAttribute('aria-pressed','false');}
function runDepth(){
  const s=depthState;if(s.progress!==null){stopDepth();return;}if(!s.art)return;
  const start=performance.now();$('depth-play').textContent='Pause camera';$('depth-play').setAttribute('aria-pressed','true');
  const draw=now=>{const t=(now-start)/5200*2*Math.PI;s.x=.86*Math.sin(t);s.y=.42*Math.sin(2*t);s.z=.80*(1-Math.cos(t))/2;drawDepth();s.progress=requestAnimationFrame(draw);};s.progress=requestAnimationFrame(draw);
}
$('mode-depth').onclick=()=>selectTool('depth');$('depth-play').onclick=runDepth;
$('depth-reset').onclick=()=>{stopDepth();Object.assign(depthState,{x:0,y:0,z:0});drawDepth();};
$('depth-tools').onsubmit=e=>{e.preventDefault();buildDepth();};$('depth-demo').onchange=e=>{depthDemo(e.target.value);if(demos[e.target.value])buildDepth();};
$('depth-premise').oninput=()=>{$('depth-demo').value='custom';};
$('depth-lock').onchange=e=>{depthState.lock=e.target.checked;drawDepth();};
for(const k of ['x','y','z'])$('depth-'+k).oninput=e=>{stopDepth();depthState[k]=e.target.valueAsNumber/100;drawDepth();};
$('depth-plane').oninput=e=>{const a=depthState.art,p=a?.planes.find(p=>p.id===depthState.selected);if(!p||p.locked)return;p.z=e.target.valueAsNumber;$('depth-plane-read').textContent=p.z.toFixed(1);for(const item of [...a.planes].sort((a,b)=>(b.locked?-1:b.z)-(a.locked?-1:a.z)))depthState.copy.append(depthState.copy.querySelector(`[data-card="${item.id}"]`));drawDepth();};
const clampDepth=(n)=>Math.max(-1,Math.min(1,n));
let dvDrag;
dv.onpointerdown=e=>{if(e.button!==0)return;stopDepth();dv.setPointerCapture(e.pointerId);dvDrag=[e.clientX,e.clientY,depthState.x,depthState.y];};
dv.onpointermove=e=>{if(!dvDrag)return;depthState.x=clampDepth(dvDrag[2]+(e.clientX-dvDrag[0])/180);depthState.y=clampDepth(dvDrag[3]+(e.clientY-dvDrag[1])/180);drawDepth();};
dv.onpointerup=dv.onpointercancel=dv.onlostpointercapture=()=>{dvDrag=null;};
dv.addEventListener('wheel',e=>{if(!depthState.art)return;e.preventDefault();stopDepth();depthState.z=clampDepth(depthState.z-e.deltaY/580);drawDepth();},{passive:false});
dv.onkeydown=e=>{const delta={ArrowLeft:['x',-.1],ArrowRight:['x',.1],ArrowUp:['y',-.1],ArrowDown:['y',.1],'+':['z',.1],'-':['z',-.1]}[e.key];if(!delta)return;e.preventDefault();stopDepth();const [k,v]=delta;depthState[k]=clampDepth(depthState[k]+v);drawDepth();};
new ResizeObserver(drawDepth).observe(dv);
$('depth-download').onclick=()=>{if(!depthState.art)return;const svg=depthState.copy.cloneNode(true);svg.setAttribute('width',depthState.art.width);svg.setAttribute('height',depthState.art.height);const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml'}));a.download='kosika-parallax-frame.svg';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);};
