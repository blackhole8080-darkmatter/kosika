'use strict';
const meshState={active:false,parts:[],kind:'procedural',selected:null,hidden:new Set(),yaw:-0.42,pitch:0.23,zoom:1,wire:false,move:true,pan:[0,0],offsets:new Map(),materials:new Map(),style:null,env:null,token:0};
const cv=$('scene-canvas');const pen=cv.getContext('2d');
const sceneColors={bone:[225,215,189],skin:[203,139,126],muscle:[169,76,72]};
const identity=()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const matrixMul=(a,b)=>Array.from({length:16},(_,n)=>{const r=n%4,c=n>>2;return a[r]*b[c*4]+a[r+4]*b[c*4+1]+a[r+8]*b[c*4+2]+a[r+12]*b[c*4+3];});
function nodeMatrix(n){
  const take=(v,def)=>{if(v===undefined)return def;if(!Array.isArray(v)||v.length!==def.length||!v.every(Number.isFinite))throw Error('Invalid node transform');return v;};
  if(n.matrix!==undefined)return take(n.matrix,identity());
  const [x,y,z,w]=take(n.rotation,[0,0,0,1]);const [a,b,c]=take(n.scale,[1,1,1]);const [i,j,k]=take(n.translation,[0,0,0]);
  return [(1-2*y*y-2*z*z)*a,2*(x*y+w*z)*a,2*(x*z-w*y)*a,0,2*(x*y-w*z)*b,(1-2*x*x-2*z*z)*b,2*(y*z+w*x)*b,0,2*(x*z+w*y)*c,2*(y*z-w*x)*c,(1-2*x*x-2*y*y)*c,0,i,j,k,1];
}
function parseGLB(buf){
  if(buf.byteLength<20)throw Error('Truncated GLB.');
  if(buf.byteLength>20*1024*1024)throw Error('GLB must be under 20 MB.');
  const d=new DataView(buf);if(d.getUint32(0,true)!==0x46546c67||d.getUint32(4,true)!==2||d.getUint32(8,true)!==buf.byteLength)throw Error('Expected a valid GLB 2.0 file.');
  let json,bin;
  for(let p=12;p<buf.byteLength;){if(p+8>buf.byteLength)throw Error('Truncated GLB');const size=d.getUint32(p,true),type=d.getUint32(p+4,true);p+=8;if(size%4||p+size>buf.byteLength)throw Error('Invalid GLB chunk');if(type===0x4e4f534a&&!json)json=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,p,size)).trim());else if(type===0x004e4942&&!bin)bin=new DataView(buf,p,size);p+=size;}
  if(!json||String(json.asset?.version)!=='2.0'||!bin||json.buffers?.length!==1||json.buffers[0].uri||json.extensionsRequired?.length)throw Error('Only self-contained, uncompressed GLB geometry is supported.');
  const idx=(v,a)=>Number.isInteger(v)&&v>=0&&v<a.length;
  const MAX=24000;let faceCount=0,vertexCount=0;
  function accessor(i,position){
    const a=json.accessors?.[i];const b=json.bufferViews?.[a?.bufferView];if(!a||!b||a.sparse||b.buffer!==0)throw Error('Unsupported sparse or external geometry.');
    const method={5121:'getUint8',5123:'getUint16',5125:'getUint32',5126:'getFloat32'}[a.componentType];
    const bytes={5121:1,5123:2,5125:4,5126:4}[a.componentType];const unit=position?12:bytes;
    if(!method||(position?(a.type!=='VEC3'||a.componentType!==5126):(a.type!=='SCALAR'||a.componentType===5126)))throw Error('Unsupported position or index format.');
    const bo=b.byteOffset??0,ao=a.byteOffset??0,stride=b.byteStride??unit,count=a.count;
    if(![bo,ao,stride,count,b.byteLength].every(Number.isSafeInteger)||bo<0||ao<0||stride<unit||count<1||count>MAX*3||bo+b.byteLength>bin.byteLength||ao+(count-1)*stride+unit>b.byteLength)throw Error('Invalid or oversized mesh data.');
    const read=(n,k=0)=>bin[method](bo+ao+n*stride+k*bytes,true);
    return {count,read};
  }
  const out=[];let omitted=false;const nodes=json.nodes??[];
  const scene=json.scenes?.[json.scene??0];if(!scene||!Array.isArray(scene.nodes))throw Error('No active GLB scene.');
  const seen=new Set();
  function visit(i,parent,level){
    if(level>40||!idx(i,nodes)||seen.has(i)||seen.size>=2000)throw Error('Invalid or oversized node hierarchy.');seen.add(i);
    const n=nodes[i],transform=matrixMul(parent,nodeMatrix(n));const mesh=json.meshes?.[n.mesh];
    if(mesh){for(const q of mesh.primitives??[]){
      if((q.mode??4)!==4||q.extensions)throw Error('Only uncompressed triangle primitives are supported.');
      if(q.targets||n.skin!==undefined||json.materials?.[q.material]?.alphaMode==='BLEND'||q.attributes?.COLOR_0!==undefined)omitted=true;
      const p=accessor(q.attributes?.POSITION,true),ix=q.indices===undefined?null:accessor(q.indices,false),count=ix?.count??p.count;
      faceCount+=count/3;vertexCount+=p.count;
      if(count%3||faceCount>MAX||vertexCount>MAX*3||out.length>=128)throw Error('Preview limit: 24,000 triangles and 128 mesh parts.');
      const positions=Array.from({length:p.count},(_,j)=>{
        const a=p.read(j),b=p.read(j,1),c=p.read(j,2);const v=[transform[0]*a+transform[4]*b+transform[8]*c+transform[12],transform[1]*a+transform[5]*b+transform[9]*c+transform[13],transform[2]*a+transform[6]*b+transform[10]*c+transform[14]];
        if(!v.every(x=>Number.isFinite(x)&&Math.abs(x)<1e12))throw Error('Invalid mesh coordinate.');return v;});
      const faces=Array.from({length:count/3},(_,j)=>[0,1,2].map(k=>{const v=ix?ix.read(j*3+k):j*3+k;if(!idx(v,positions))throw Error('Mesh index out of bounds.');return v;}));
      const mat=json.materials?.[q.material]?.pbrMetallicRoughness;
      const color=Array.isArray(mat?.baseColorFactor)&&mat.baseColorFactor.slice(0,3).length===3&&mat.baseColorFactor.slice(0,3).every(Number.isFinite)?mat.baseColorFactor.slice(0,3).map(v=>Math.round(255*Math.max(0,Math.min(1,v)))):[155,180,194];
      if(mat?.baseColorTexture)omitted=true;
      out.push({name:String(n.name||mesh.name||'Mesh').slice(0,100),layer:'mesh',positions,faces,color});
    }}
    for(const c of n.children??[])visit(c,transform,level+1);
  }
  for(const id of scene.nodes)visit(id,identity(),0);
  if(!out.length)throw Error('No supported mesh parts in this scene.');
  return {parts:out,omitted:omitted||!!json.animations?.length};
}
function buildGLB(parts){
  const bytes=[];const views=[],accessors=[],meshes=[],materials=[],nodes=[];let offset=0;
  function chunk(b,target){const j=views.length;views.push({buffer:0,byteOffset:offset,byteLength:b.byteLength,target});bytes.push(new Uint8Array(b));offset+=b.byteLength;return j;}
  for(const part of parts){
    const pos=new ArrayBuffer(part.positions.length*12),ind=new ArrayBuffer(part.faces.length*12),pv=new DataView(pos),iv=new DataView(ind);const mn=[Infinity,Infinity,Infinity],mx=mn.map(()=>-Infinity);
    part.positions.forEach((v,i)=>translate(v,part.layerId).forEach((q,k)=>{const a=Math.fround(q/(meshState.kind==='procedural'?1000:1));pv.setFloat32(i*12+k*4,a,true);mn[k]=Math.min(mn[k],a);mx[k]=Math.max(mx[k],a);}));
    part.faces.forEach((v,i)=>v.forEach((q,k)=>iv.setUint32(i*12+k*4,q,true)));
    const a=accessors.length;accessors.push({bufferView:chunk(pos,34962),componentType:5126,count:part.positions.length,type:'VEC3',min:mn,max:mx},{bufferView:chunk(ind,34963),componentType:5125,count:part.faces.length*3,type:'SCALAR'});
    materials.push({name:part.layer,pbrMetallicRoughness:{baseColorFactor:[...part.color.map(x=>x/255),1],metallicFactor:0,roughnessFactor:0.8},doubleSided:true});
    meshes.push({name:part.name,primitives:[{attributes:{POSITION:a},indices:a+1,material:materials.length-1}]});nodes.push({name:part.name,mesh:meshes.length-1});
  }
  const payload=new TextEncoder().encode(JSON.stringify({asset:{version:'2.0',generator:'Kosika Software'},scene:0,scenes:[{nodes:nodes.map((_,i)=>i)}],nodes,meshes,materials,accessors,bufferViews:views,buffers:[{byteLength:offset}]}));
  const pl=(payload.length+3)&~3;const all=new Uint8Array(28+pl+offset),dv=new DataView(all.buffer);
  for(const [p,v] of [[0,0x46546c67],[4,2],[8,all.length],[12,pl],[16,0x4e4f534a],[20+pl,offset],[24+pl,0x004e4942]])dv.setUint32(p,v,true);
  all.fill(32,20,20+pl);all.set(payload,20);let at=28+pl;for(const b of bytes){all.set(b,at);at+=b.length;}return all;
}
const surface=document.createElement('canvas'),raster=surface.getContext('2d');
function bounds(parts){const lo=[Infinity,Infinity,Infinity],hi=lo.map(()=>-Infinity);for(const p of parts)for(const v of p.positions)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],v[k]);hi[k]=Math.max(hi[k],v[k]);}return [lo.map((x,i)=>(x+hi[i])/2),Math.max(1e-9,Math.hypot(...hi.map((q,i)=>q-lo[i]))/2)];}
const axisColors=['#ec7971','#71d196','#78adfd'];
const delta=id=>meshState.offsets.get(id)||[0,0,0];
const translate=(p,id)=>{
  const obj=meshState.groups.find(g=>g.id===id);const yaw=(obj?.yaw??0)*Math.PI/180, c=Math.cos(yaw),s=Math.sin(yaw),n=obj?.scale??1;
  const moved=(yaw||n!==1)?[n*(p[0]*c+p[2]*s),p[1]*n,n*(-p[0]*s+p[2]*c)]:p;
  return moved.map((x,k)=>x+delta('root')[k]+delta(id)[k]);
};
function updatePosition(){const id=meshState.selected;['x','y','z'].forEach((k,i)=>{const e=$('scene-'+k);e.disabled=!id;e.value=id?Number(delta(id)[i].toFixed(4)):'';});$('scene-zero').disabled=!id;}
function drawScene(){
  if(!meshState.active)return;
  const w=Math.max(2,Math.min(cv.clientWidth,800)),h=Math.max(2,Math.min(cv.clientHeight,660));if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;}
  pen.clearRect(0,0,w,h);const centerX=w*0.51,centerY=h*0.49;
  const style=meshState.style,env=meshState.env;const crgb=(p,scale=1)=>`rgb(${p.r*scale},${p.g*scale},${p.b*scale})`;
  const lam=env?pen.createLinearGradient(0,0,0,h):pen.createRadialGradient(centerX,centerY,40,centerX,centerY,Math.max(w,h)*0.75);
  lam.addColorStop(0,env?crgb(env.zenith):style?crgb(style.sky,1.4):'#2a2b30');lam.addColorStop(1,env?crgb(env.horizon):style?crgb(style.floor,.85):'#111216');pen.fillStyle=lam;pen.fillRect(0,0,w,h);
  meshState.gizmo=[];meshState.pick=null;
  if(!meshState.parts.length){pen.font='16px system-ui';pen.textAlign='center';pen.fillStyle='#ebe1d0';pen.fillText('Build an arm or import a GLB to start',centerX,centerY);return;}
  const [mid,range]=meshState.bounds;const cy=Math.cos(meshState.yaw),sy=Math.sin(meshState.yaw),cp=Math.cos(meshState.pitch),sp=Math.sin(meshState.pitch),sc=Math.min(w,h)*.46*meshState.zoom;
  const toView=v=>{const x=(v[0]-mid[0])/range,y=(v[1]-mid[1])/range,z=(v[2]-mid[2])/range;const dx=x*cy+z*sy,dz=-x*sy+z*cy;return [centerX+sc*(dx+meshState.pan[0]),centerY-sc*(y*cp-dz*sp-meshState.pan[1]),y*sp+dz*cp];};
  pen.lineWidth=1;
  const floor=meshState.floor,span=3.5*range;
  if(env&&$('env-ground').checked){
    const f=1.6*range;const pts=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,z])=>toView([mid[0]+f*x,floor,mid[2]+f*z]));
    pen.fillStyle=crgb(env.ground);pen.beginPath();pts.forEach((p,i)=>i?pen.lineTo(p[0],p[1]):pen.moveTo(p[0],p[1]));pen.closePath();pen.fill();
  }
  if(!env||$('env-grid').checked)for(let k=-10;k<=10;k++){
    const q=k*span/10;for(const coords of [[[mid[0]+q,floor,mid[2]-span],[mid[0]+q,floor,mid[2]+span]],[[mid[0]-span,floor,mid[2]+q],[mid[0]+span,floor,mid[2]+q]]]){const [a,b]=coords.map(toView);pen.strokeStyle=k===0?'#78716a70':'#ffffff15';pen.beginPath();pen.moveTo(a[0],a[1]);pen.lineTo(b[0],b[1]);pen.stroke();}
  }
  const filter=p=>!meshState.hidden.has(p.layerId);
  let pixels,zbuf,picking;let work=0,limited=false;
  if(!meshState.wire){if(surface.width!==w||surface.height!==h){surface.width=w;surface.height=h;}pixels=raster.createImageData(w,h);zbuf=new Float32Array(w*h);zbuf.fill(-Infinity);picking=new Int16Array(w*h);picking.fill(-1);}
  const edge=(a,b,x,y)=>(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]);
  for(const part of meshState.parts.filter(filter)){
    const chosen=part.layerId===meshState.selected;
    const index=meshState.groups.findIndex(g=>g.id===part.layerId);
    const role=style?.roles.find(r=>r.name===(meshState.materials.get(part.layerId)||part.profile||sceneMaterial(part.layerId)));
    const points=part.positions.map(v=>toView(translate(v,part.layerId)));
    if(meshState.wire){pen.lineWidth=0.75;pen.strokeStyle=chosen?'#ead196a0':'#caac7061';pen.beginPath();}
    for(const f of part.faces){const [a,b,c]=f.map(i=>points[i]);
      if(meshState.wire){pen.moveTo(a[0],a[1]);pen.lineTo(b[0],b[1]);pen.lineTo(c[0],c[1]);pen.closePath();continue;}
      const area=edge(a,b,c[0],c[1]);if(Math.abs(area)<0.01)continue;
      const x0=Math.max(0,Math.ceil(Math.min(a[0],b[0],c[0])-.5)),x1=Math.min(w-1,Math.floor(Math.max(a[0],b[0],c[0])-.5));
      const y0=Math.max(0,Math.ceil(Math.min(a[1],b[1],c[1])-.5)),y1=Math.min(h-1,Math.floor(Math.max(a[1],b[1],c[1])-.5));
      work+=Math.max(0,x1-x0+1)*Math.max(0,y1-y0+1);if(work>12000000){limited=true;break;}
      const ux=(b[0]-a[0])/sc,uy=(a[1]-b[1])/sc,uz=b[2]-a[2],vx=(c[0]-a[0])/sc,vy=(a[1]-c[1])/sc,vz=c[2]-a[2];
      const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx,mag=Math.hypot(nx,ny,nz)||1;
      const lighting=.37+.63*Math.max(0,Math.sign(nz)*(-.37*nx+.56*ny+.72*nz)/mag);
      let rgb;
      if(role){
        const f=(style.side-1)/2,k=Math.sign(nz)/mag;
        const u=Math.max(0,Math.min(style.side-1,Math.round(f*(1+nx*k))));
        const v=Math.max(0,Math.min(style.side-1,Math.round(f*(1-ny*k))));
        const color=$('style-unlit').checked?role.base:role.colors[v*style.side+u];rgb=[color.r,color.g,color.b];
      }else rgb=part.color.map((v,i)=>Math.min(255,Math.round(v*lighting+(chosen?[13,10,4][i]:0))));
      if(env){const distance=Math.max(0,Math.min(64,Math.round((.5-(a[2]+b[2]+c[2])/6)*64)));const amt=env.attenuation[distance];rgb=rgb.map((v,i)=>Math.round(v*(1-amt)+env.mist['rgb'[i]]*amt));}
      for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){const u=edge(b,c,x+.5,y+.5)/area,v=edge(c,a,x+.5,y+.5)/area,t=1-u-v;if(u<0||v<0||t<0)continue;const z=u*a[2]+v*b[2]+t*c[2],i=y*w+x;if(z<=zbuf[i])continue;zbuf[i]=z;picking[i]=index;const j=i*4;pixels.data[j]=rgb[0];pixels.data[j+1]=rgb[1];pixels.data[j+2]=rgb[2];pixels.data[j+3]=255;}
    }
    if(meshState.wire)pen.stroke();
    if(limited)break;
  }
  if(pixels&&!limited){raster.putImageData(pixels,0,0);pen.drawImage(surface,0,0);meshState.pick=picking;}
  if(limited){pen.fillStyle='#efb094';pen.textAlign='center';pen.font='13px system-ui';pen.fillText('Solid preview is too dense at this zoom. Zoom out or select Wireframe.',centerX,centerY);}
  if(meshState.move&&meshState.selected&&!meshState.hidden.has(meshState.selected)){
    const id=meshState.selected,group=meshState.groups.find(g=>g.id===id);const origin=id==='root'?mid.map((x,i)=>x+delta(id)[i]):translate(group.pivot,id);const a=toView(origin);
    const length=64*range/sc;for(const k of [2,0,1]){
      const b=toView(origin.map((v,i)=>i===k?v+length:v));const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);if(l<8)continue;
      pen.lineWidth=3;pen.strokeStyle=axisColors[k];pen.fillStyle=axisColors[k];pen.beginPath();pen.moveTo(a[0],a[1]);pen.lineTo(b[0],b[1]);pen.stroke();
      pen.beginPath();pen.moveTo(b[0],b[1]);pen.lineTo(b[0]-dx/l*11-dy/l*5,b[1]-dy/l*11+dx/l*5);pen.lineTo(b[0]-dx/l*11+dy/l*5,b[1]-dy/l*11-dx/l*5);pen.closePath();pen.fill();
      pen.textAlign='center';pen.font='bold 12px monospace';pen.fillText('XYZ'[k],b[0]+dx/l*10,b[1]+dy/l*10+3);meshState.gizmo.push({a,b,k,length});
    }
    pen.fillStyle='#f1e0b5';pen.beginPath();pen.arc(a[0],a[1],3,0,Math.PI*2);pen.fill();
  }
  pen.textAlign='left';pen.font='11px monospace';pen.fillStyle='#d8be82';pen.fillText('X / Y / Z  ·  ORTHOGRAPHIC',18,h-30);pen.fillStyle='#cbc3b4';pen.fillText('DRAG: ORBIT  ·  SHIFT+DRAG: PAN  ·  WHEEL: ZOOM',18,h-13);
}
let sceneFrame;
function redraw(){if(sceneFrame)return;sceneFrame=requestAnimationFrame(()=>{sceneFrame=null;drawScene();});}
new ResizeObserver(redraw).observe(cv);
const sum=(parts,k)=>parts.reduce((n,p)=>n+p[k].length,0);
const sceneMaterial=id=>meshState.materials.get(id)||meshState.groups.find(g=>g.id===id)?.profile||(meshState.kind==='procedural'?({skin:'soft',muscle:'matte',bone:'metal'}[id]||'matte'):['metal','matte','soft'][meshState.groups.findIndex(g=>g.id===id)%3]||'matte');
function sceneUI(){
  if(!meshState.active)return;
  const s=meshState, list=$('layers');list.replaceChildren();const root=document.createElement('button');root.type='button';root.className='scene-root';root.textContent='▾  Scene / '+(s.kind==='procedural'?'Arm':s.kind==='compose'?'Assembly':'Imported GLB');root.disabled=!s.parts.length;root.setAttribute('aria-pressed',s.selected==='root');root.onclick=()=>{s.selected='root';sceneUI();list.querySelector('.scene-root')?.focus();};list.append(root);$('layer-count').textContent=s.groups.length;
  s.groups.forEach(({id,name})=>{const visible=!s.hidden.has(id);const row=document.createElement('div');row.className='layer-row'+(s.selected===id?' current':'')+(!visible?' dim':'');const b=document.createElement('button');b.type='button';b.className='layer-name';b.setAttribute('aria-pressed',s.selected===id);b.append(icon('stack'),document.createTextNode(name));b.onclick=()=>{s.selected=id;sceneUI();list.querySelectorAll('.layer-name')[s.groups.findIndex(g=>g.id===id)]?.focus();};const eye=document.createElement('button');eye.type='button';eye.className='eye';eye.setAttribute('aria-label',`${visible?'Hide':'Show'} ${name}`);eye.append(icon(visible?'eye':'eyeoff'));eye.onclick=()=>{if(visible)s.hidden.add(id);else s.hidden.delete(id);sceneUI();list.querySelectorAll('.eye')[s.groups.findIndex(g=>g.id===id)]?.focus();};row.append(b,eye);list.append(row);});
  const g=s.selected==='root'?{name:'Scene root'}:s.groups.find(g=>g.id===s.selected);const parts=s.parts.filter(p=>s.selected==='root'||p.layerId===s.selected);updatePosition();$('style-material-box').hidden=!s.style||!g||s.selected==='root';$('style-material').value=sceneMaterial(s.selected);$('asset-edits').hidden=s.kind!=='compose'||!g||s.selected==='root';if(g&&s.selected!=='root'){$('asset-yaw').value=g.yaw??0;$('asset-scale').value=g.scale??1;}$('scene-unit').textContent=s.kind==='procedural'?'MM':'M';$('scene-selection').textContent=g?.name||'Nothing selected';$('scene-description').textContent=g?`${parts.length} parts · ${sum(parts,'faces').toLocaleString()} triangles · ${sum(parts,'positions').toLocaleString()} vertices`:'Build or import a scene first.';
  $('scene-solo').disabled=!g||s.selected==='root';$('scene-all').disabled=!s.groups.length;$('scene-download').disabled=!s.parts.length;$('scene-download').textContent='Download scene GLB';$('header-export').disabled=$('scene-download').disabled;
  $('doc-title').textContent=s.title||'3D scene';$('doc-subtitle').textContent=s.kind==='procedural'?'Kosika Bio 3D · Layered anatomy':s.kind==='compose'?'Asset library · Multi-object assembly':'Imported GLB · Static triangle preview';
  $('stage-foot').textContent=s.parts.length?`${s.groups.length-s.hidden.size} / ${s.groups.length} layers visible · ${sum(s.parts,'faces').toLocaleString()} triangles total`:'No mesh loaded';$('render-stats').textContent=s.timing===undefined?'CPU renderer':`${state.engine||'Kosika'} mesh · ${s.timing} ms`;redraw();
}
meshState.groups=[];
function sceneSet(parts,kind,title,timing){const s=meshState;s.parts=parts;s.bounds=bounds(parts);s.kind=kind;s.title=title;s.timing=timing;s.groups=[];s.offsets=new Map();s.materials=new Map();s.floor=parts.reduce((v,p)=>{for(const q of p.positions)v=Math.min(v,q[1]);return v;},Infinity);
  parts.forEach((p,i)=>{p.layerId=kind==='procedural'?p.layer:`mesh-${i}`;if(!s.groups.some(g=>g.id===p.layerId))s.groups.push({id:p.layerId,name:kind==='procedural'?p.layer[0].toUpperCase()+p.layer.slice(1):p.name});});
  for(const g of s.groups)g.pivot=bounds(parts.filter(p=>p.layerId===g.id))[0];
  s.selected=s.groups[0]?.id;s.hidden=new Set();sceneReset();sceneUI();
}
function sceneReset(){Object.assign(meshState,{yaw:meshState.kind==='procedural'?-.95:-.42,pitch:meshState.kind==='compose'?.55:.23,zoom:1,pan:[0,0]});redraw();}
function displayScene(on){const s=meshState;s.active=on;for(const id of ['scene-tools','scene-toolbar','scene-canvas','scene-inspect'])$(id).hidden=!on;for(const id of ['flat-toolbar','properties','exports','draft-panel'])$(id).hidden=on;
  $('doc-type').textContent=on?'MESH DOCUMENT':'VECTOR DOCUMENT';$('stage').classList.toggle('scene-view',on);if(on)$('stage').classList.remove('phone');$('inspector-copy').textContent=on?'Inspect and toggle scene layers.':'Edit the layers in the current render.';if(on)sceneUI();}
function sceneMessage(text,error=false){const e=$('scene-status');e.textContent=text;e.classList.toggle('error',error);}
async function generateMesh(){if($('generate-mesh').disabled)return;const token=++meshState.token;const b=$('generate-mesh');b.disabled=true;sceneMessage('Computing bones, muscles and skin…');try{const data=await api('/api/geometry',{elbow:$('scene-elbow').valueAsNumber,wrist:$('scene-wrist').valueAsNumber});if(token!==meshState.token)return;const parts=data.parts.map(p=>({name:p.name,layer:p.layer,color:sceneColors[p.layer]||[160,180,194],positions:p.mesh.vertices.map(v=>[v.x,v.y,v.z]),faces:p.mesh.faces.map(f=>[f.a,f.b,f.c])}));sceneSet(parts,'procedural',data.title,data.elapsed_ms);sceneMessage('Mesh ready. Try Solo layer in the Inspector.');}catch(e){if(token===meshState.token)sceneMessage(e.message,true);}finally{b.disabled=false;}}
$('mode-3d').onclick=()=>selectTool('scene');
$('generate-mesh').onclick=generateMesh;
for(const [id,out] of [['scene-elbow','elbow-read'],['scene-wrist','wrist-read']])$(id).oninput=()=>$(out).textContent=$(id).value+'°';
$('scene-file').onchange=async e=>{const file=e.target.files[0];if(!file)return;const token=++meshState.token;e.target.value='';try{if(file.size>20*1024*1024)throw Error('GLB must be under 20 MB.');const parsed=parseGLB(await file.arrayBuffer());if(token!==meshState.token)return;if($('scene-append').checked){const parts=parsed.parts.map(p=>({...p,profile:'matte'}));promoteAssembly();appendObject(file.name,parts);refreshAssembly(true);}else sceneSet(parsed.parts,'import',file.name);sceneMessage(parsed.omitted?'Imported static geometry. Textures, transparency, vertex colors, or animation and rig data were skipped.':'Imported static geometry.');}catch(err){sceneMessage(err.message,true);}};
for(const [id,v] of [['scene-wire',true],['scene-solid',false]])$(id).onclick=()=>{meshState.wire=v;$('scene-wire').setAttribute('aria-pressed',v);$('scene-solid').setAttribute('aria-pressed',!v);redraw();};
$('scene-home').onclick=sceneReset;
$('scene-all').onclick=()=>{meshState.hidden.clear();sceneUI();};
$('scene-solo').onclick=()=>{meshState.hidden=new Set(meshState.groups.map(g=>g.id).filter(id=>id!==meshState.selected));sceneUI();};
$('scene-download').onclick=()=>{const all=buildGLB(meshState.parts);const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([all],{type:'model/gltf-binary'}));a.download='kosika-scene.glb';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);};
function orbit(x,y){meshState.yaw+=x;meshState.pitch=Math.max(-1.55,Math.min(1.55,meshState.pitch+y));redraw();}
function zoom(x){meshState.zoom=Math.max(.35,Math.min(3.8,meshState.zoom*x));redraw();}
$('scene-move').onclick=()=>{meshState.move=!meshState.move;$('scene-move').setAttribute('aria-pressed',meshState.move);redraw();};
$('scene-zero').onclick=()=>{meshState.offsets.delete(meshState.selected);updatePosition();redraw();};
for(const [i,k] of ['x','y','z'].entries())$('scene-'+k).onchange=e=>{const n=e.target.valueAsNumber,id=meshState.selected;if(id&&Number.isFinite(n)&&Math.abs(n)<=1e9){const v=[...delta(id)];v[i]=n;meshState.offsets.set(id,v);}updatePosition();redraw();};
function surfacePoint(e){const r=cv.getBoundingClientRect();return [(e.clientX-r.left)*cv.width/r.width,(e.clientY-r.top)*cv.height/r.height];}
let drag;
cv.oncontextmenu=e=>e.preventDefault();
cv.onpointerdown=e=>{
  if(e.button===2)return;e.preventDefault();cv.focus();cv.setPointerCapture(e.pointerId);
  const [x,y]=surfacePoint(e);let hit=null,closest=11;
  if(!e.shiftKey&&e.button===0)for(const g of meshState.gizmo){const dx=g.b[0]-g.a[0],dy=g.b[1]-g.a[1],t=((x-g.a[0])*dx+(y-g.a[1])*dy)/(dx*dx+dy*dy),distance=Math.hypot(x-g.a[0]-t*dx,y-g.a[1]-t*dy);if(t>=.24&&t<=1.25&&distance<closest){hit=g;closest=distance;}}
  drag={x,y,sx:x,sy:y,pan:e.shiftKey||e.button===1,hit,start:[...delta(meshState.selected)]};
};
cv.onpointermove=e=>{
  if(!drag)return;const [x,y]=surfacePoint(e),dx=x-drag.x,dy=y-drag.y;
  if(drag.hit){const {a,b,k,length}=drag.hit,u=b[0]-a[0],v=b[1]-a[1];const offset=[...drag.start];offset[k]=Math.max(-1e9,Math.min(1e9,offset[k]+length*((x-drag.sx)*u+(y-drag.sy)*v)/(u*u+v*v)));meshState.offsets.set(meshState.selected,offset);updatePosition();redraw();}
  else if(drag.pan){const scale=Math.min(cv.width,cv.height)*.46*meshState.zoom;meshState.pan[0]+=dx/scale;meshState.pan[1]+=dy/scale;redraw();}
  else if(Math.hypot(x-drag.sx,y-drag.sy)>3)orbit(dx*.008,dy*.008);
  drag.x=x;drag.y=y;
};
cv.onpointerup=e=>{if(drag&&!drag.pan&&!drag.hit&&Math.hypot(drag.x-drag.sx,drag.y-drag.sy)<=3){const [x,y]=surfacePoint(e),n=meshState.pick?.[Math.floor(y)*cv.width+Math.floor(x)];if(n>=0&&meshState.groups[n]){meshState.selected=meshState.groups[n].id;sceneUI();}}drag=null;};
cv.onpointercancel=cv.onlostpointercapture=()=>{drag=null;};
cv.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*.0013));},{passive:false});
cv.onkeydown=e=>{if(e.shiftKey&&e.key.startsWith('Arrow')){e.preventDefault();meshState.pan[0]+=e.key==='ArrowLeft'?-.09:e.key==='ArrowRight'?.09:0;meshState.pan[1]+=e.key==='ArrowUp'?-.09:e.key==='ArrowDown'?.09:0;redraw();return;}const key={ArrowLeft:()=>orbit(-.13,0),ArrowRight:()=>orbit(.13,0),ArrowUp:()=>orbit(0,-.13),ArrowDown:()=>orbit(0,.13),'+':()=>zoom(1.12),'-':()=>zoom(1/1.12),Home:sceneReset}[e.key];if(key){e.preventDefault();key();}};

let currentStyle=0;
$('style-apply').onclick=async()=>{
  const req={palette:$('style-palette').value,azimuth:$('style-az').valueAsNumber,elevation:$('style-el').valueAsNumber};
  for(const k of ['key','fill','rim','bounce']){const n=$('style-'+k);if(!n.reportValidity())return;req[k]=n.valueAsNumber;}
  const token=++currentStyle;const b=$('style-apply'),note=$('style-note');b.disabled=true;note.textContent='Computing the Kosika rig…';
  try{const data=await api('/api/scene-style',req);if(token!==currentStyle)return;meshState.style=data;note.textContent=`${req.palette[0].toUpperCase()+req.palette.slice(1)} · shared rig · ${data.elapsed_ms} ms`;sceneUI();}
  catch(e){if(token===currentStyle)note.textContent=e.message;}
  finally{b.disabled=false;}
};
$('style-clear').onclick=()=>{currentStyle++;meshState.style=null;$('style-note').textContent='Neutral preview.';sceneUI();};
$('style-unlit').onchange=redraw;
$('style-material').onchange=e=>{meshState.materials.set(meshState.selected,e.target.value);redraw();};

const assetColor={soft:[174,145,107],matte:[107,135,148],metal:[222,193,124]};
let assetNumber=0;
function clearAssembly(){const s=meshState;s.kind='compose';s.parts=[];s.groups=[];s.hidden=new Set();s.offsets=new Map();s.materials=new Map();s.selected=null;s.title='Untitled assembly';s.timing=undefined;s.bounds=[[0,0,0],1];s.floor=0;}
function promoteAssembly(){
  const s=meshState;if(s.kind==='compose')return;
  const factor=s.kind==='procedural'?.001:1;const name=s.title||'Existing scene';
  const parts=s.parts.map(p=>({...p,positions:p.positions.map(v=>translate(v,p.layerId).map(x=>x*factor))}));
  clearAssembly();if(parts.length)appendObject(name,parts);
}
function appendObject(name,parts,at=[0,0,0],yaw=0,scale=1){
  const s=meshState;if(s.groups.length>=32||s.parts.length+parts.length>128||sum(s.parts,'faces')+sum(parts,'faces')>24000)throw Error('Scene limit: 32 objects, 128 parts and 24,000 triangles.');
  const id='object-'+(++assetNumber);const copies=parts.map(p=>({...p,layerId:id}));s.parts.push(...copies);s.groups.push({id,name,scale,yaw,pivot:bounds(copies)[0],profile:parts[0]?.profile||'matte'});s.offsets.set(id,at);s.selected=id;
}
function refreshAssembly(frame=false){const s=meshState;if(s.parts.length){s.bounds=bounds(s.parts.map(p=>({positions:p.positions.map(v=>translate(v,p.layerId))})));s.floor=s.parts.reduce((v,p)=>p.positions.reduce((m,q)=>Math.min(m,translate(q,p.layerId)[1]),v),Infinity);}if(frame)sceneReset();sceneUI();}
function takeAsset(obj){return obj.parts.map(p=>({name:p.name,profile:p.profile,color:assetColor[p.profile],positions:p.mesh.vertices.map(v=>[v.x,v.y,v.z]),faces:p.mesh.faces.map(f=>[f.a,f.b,f.c])}));}
const catalogScenes={
  study:{title:'Cartographer’s studio',palette:'garden',objects:[{id:'desk'},{id:'chair',at:[-.67,0,1.19],yaw:18},{id:'sphere',at:[-.78,.89,-.15],scale:.45},{id:'halo',at:[.67,.89,-.16],scale:.7,yaw:18},{id:'box',at:[.18,.89,-.22],scale:.46,yaw:14}]},
  court:{title:'Sunken terrace court',palette:'ember',objects:[{id:'arena'},{id:'halo',at:[0,0,0],scale:2},{id:'sphere',at:[0,1.28,0],scale:.82},{id:'box',at:[-2.9,1.1,2.9],scale:.9},{id:'box',at:[2.9,1.1,2.9],scale:.9},{id:'box',at:[-2.9,1.1,-2.9],scale:.9},{id:'box',at:[2.9,1.1,-2.9],scale:.9}]}
};
let assetPending=false;
async function assemble({title,objects,palette},replacing=false){
  if(assetPending)return;assetPending=true;const token=++meshState.token;sceneMessage('Building assets with Kosika…');
  try{const r=await api('/api/scene-compose',{objects});if(token!==meshState.token)return;
    if(replacing)clearAssembly();else promoteAssembly();if(title)meshState.title=title;
    r.objects.forEach(q=>appendObject(r.assets[q.id].title,takeAsset(r.assets[q.id]),q.at,q.yaw,q.scale));refreshAssembly(true);
    if(palette&&!$('style-apply').disabled){$('style-palette').value=palette;$('style-apply').click();}
    sceneMessage('Assembly ready. Select an object to place it.');
  }catch(e){sceneMessage(e.message,true);}finally{assetPending=false;}
}
$('scene-study').onclick=()=>assemble(catalogScenes.study,true);$('scene-arena').onclick=()=>assemble(catalogScenes.court,true);
$('scene-empty').onclick=()=>{meshState.token++;clearAssembly();refreshAssembly(true);sceneMessage('Empty scene. Add any asset or import a GLB.');};
$('scene-assets').onclick=e=>{const id=e.target.dataset.asset;if(!id)return;const s=meshState;const x=s.kind==='compose'&&s.parts.length?s.bounds[0][0]+s.bounds[1]*.45:0;assemble({objects:[{id,at:[x,0,0]}]},false);};
for(const k of ['yaw','scale'])$('asset-'+k).onchange=e=>{const g=meshState.groups.find(g=>g.id===meshState.selected);if(g&&e.target.reportValidity()&&Number.isFinite(e.target.valueAsNumber)){g[k]=e.target.valueAsNumber;redraw();}else if(g)e.target.value=g[k];};
$('asset-remove').onclick=()=>{const s=meshState,id=s.selected;s.parts=s.parts.filter(p=>p.layerId!==id);s.groups=s.groups.filter(g=>g.id!==id);s.offsets.delete(id);s.materials.delete(id);s.hidden.delete(id);s.selected=s.groups.at(-1)?.id;refreshAssembly(false);};

let envToken=0;
$('env-apply').onclick=async()=>{
  const token=++envToken,b=$('env-apply'),note=$('env-note');const preset=$('env-preset').value,fog=$('env-fog').valueAsNumber;
  b.disabled=true;note.textContent='Calculating sky, ground and fog…';
  try{const r=await api('/api/environment',{preset,palette:$('style-palette').value,fog});if(token!==envToken)return;meshState.env=r;note.textContent=`${safeCap(preset)} environment · ${Math.round(fog*100)}% fog`;redraw();}
  catch(e){if(token===envToken)note.textContent=e.message;}
  finally{b.disabled=false;}
};
$('env-clear').onclick=()=>{envToken++;meshState.env=null;$('env-note').textContent='Environment cleared.';redraw();};
$('env-ground').onchange=$('env-grid').onchange=redraw;
