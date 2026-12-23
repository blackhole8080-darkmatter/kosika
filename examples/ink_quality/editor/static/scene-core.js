'use strict';
const meshState={active:false,parts:[],kind:'procedural',selected:null,hidden:new Set(),yaw:-0.42,pitch:0.23,zoom:1,projection:"ortho",fov:55,track:null,cameraT:0,wire:false,move:true,pan:[0,0],offsets:new Map(),materials:new Map(),style:null,env:null,token:0};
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
// View coordinates are X/right, Y/up, Z/toward camera. The depth buffer
// compares reciprocal distance in perspective, so occlusion is draw-order independent.
function sceneCamera(state,w,h){
 const centerX=w*.51,centerY=h*.49,[mid,range]=state.bounds;
 const cy=Math.cos(state.yaw),sy=Math.sin(state.yaw),cp=Math.cos(state.pitch),sp=Math.sin(state.pitch);
 const sc=Math.min(w,h)*.46*state.zoom,mode=state.projection;
 const perspective=mode!=='ortho',focal=h/(2*Math.tan(state.fov*Math.PI/360));
 const lerp=(a,b,t)=>a+(b-a)*t;
 const near=mode==='track'?.12:Math.max(1e-9,range*.06),dist=2.65*range/state.zoom;
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
 const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const normalize=a=>{const l=Math.hypot(...a);return a.map(x=>x/(l||1));};
 let eye,forward,right,up;
 if(mode==='track'){
  const t=state.cameraT*state.cameraT*(3-2*state.cameraT),{from,to,look}=state.track;
  eye=from.map((x,i)=>lerp(x,to[i],t));forward=normalize(look.map((x,i)=>x-eye[i]));right=normalize(cross(forward,[0,1,0]));up=cross(right,forward);
 }
 const view=v=>{
  if(eye){const p=v.map((x,i)=>x-eye[i]);return [dot(p,right),dot(p,up),-dot(p,forward)];}
  const x=v[0]-mid[0],y=v[1]-mid[1],z=v[2]-mid[2],dx=x*cy+z*sy,dz=-x*sy+z*cy;
  return [dx+state.pan[0]*range,y*cp-dz*sp+state.pan[1]*range,y*sp+dz*cp-(perspective?dist:0)];
 };
 const project=v=>perspective?[centerX+v[0]*focal/-v[2],centerY-v[1]*focal/-v[2],near/-v[2]]:[centerX+sc*v[0]/range,centerY-sc*v[1]/range,v[2]/range];
 const visible=v=>!perspective||v[2]<=-near;
 const intersection=(a,b)=>{const t=(-near-a[2])/(b[2]-a[2]);return [lerp(a[0],b[0],t),lerp(a[1],b[1],t),-near];};
 function clip(poly){
  if(!perspective||poly.every(visible))return poly;
  const out=[];for(let i=0;i<poly.length;i++){const a=poly[(i+poly.length-1)%poly.length],b=poly[i],av=visible(a),bv=visible(b);if(av!==bv)out.push(intersection(a,b));if(bv)out.push(b);}return out;
 }
 function line(a,b){a=view(a);b=view(b);const av=visible(a),bv=visible(b);if(!av&&!bv)return null;if(!av)a=intersection(a,b);if(!bv)b=intersection(a,b);return [project(a),project(b)];}
 function point(a){const v=view(a);return visible(v)?project(v):null;}
 return {view,project,clip,line,point,perspective,sc,near};
}
function drawScene({clean=false,card=null}={}){
  if(!meshState.active)return;
  const scale=meshState.fullViewport?Math.min(1,1120/Math.max(1,cv.clientWidth),800/Math.max(1,cv.clientHeight)):1;
  const landing=meshState.landing===true;
  const overscan=landing&&card?LANDING_PAD:0;
  const w=landing?LANDING_W+overscan*2:Math.max(2,meshState.fullViewport?Math.round(cv.clientWidth*scale):Math.min(cv.clientWidth,800)),h=landing?LANDING_H+overscan*2:Math.max(2,meshState.fullViewport?Math.round(cv.clientHeight*scale):Math.min(cv.clientHeight,660));if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;}
  pen.clearRect(0,0,w,h);const centerX=w*0.51,centerY=h*0.49;
  const style=meshState.style,env=meshState.env,study=meshState.styleStudy;const crgb=(p,scale=1)=>`rgb(${p.r*scale},${p.g*scale},${p.b*scale})`;
  const lam=env?pen.createLinearGradient(0,0,0,h):pen.createRadialGradient(centerX,centerY,40,centerX,centerY,Math.max(w,h)*0.75);
  lam.addColorStop(0,env?crgb(env.zenith):style?crgb(style.sky,1.4):'#2a2b30');lam.addColorStop(1,env?crgb(env.horizon):style?crgb(style.floor,.85):'#111216');pen.fillStyle=lam;if(!card||card==='distant')pen.fillRect(0,0,w,h);
  if(study)chairBackdrop(pen,w,h);
  meshState.gizmo=[];meshState.pick=null;
  if(!meshState.parts.length){pen.font='16px system-ui';pen.textAlign='center';pen.fillStyle='#ebe1d0';pen.fillText('Build an arm or import a GLB to start',centerX,centerY);return;}
  const [mid,range]=meshState.bounds;
  const fit=study?Math.min(1,.92*w/h):1;
  const camera=sceneCamera(fit===1?meshState:{...meshState,zoom:meshState.zoom*fit},w-2*overscan,h-2*overscan);
  const shift=p=>p?[p[0]+overscan,p[1]+overscan,p[2]]:p;
  const cam=overscan?{...camera,project:v=>shift(camera.project(v)),point:v=>shift(camera.point(v)),line:(a,b)=>camera.line(a,b)?.map(shift)}:camera,{sc}=cam;
  pen.lineWidth=1;
  const floor=meshState.floor,span=3.5*range;
  if(study)chairShadow(pen,cam,study.finish==='styled');
  if(env&&$('env-ground')?.checked){
    const f=1.6*range;const pts=cam.clip([[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,z])=>cam.view([mid[0]+f*x,floor,mid[2]+f*z]))).map(cam.project);
    if(pts.length>=3){pen.fillStyle=crgb(env.ground);pen.beginPath();pts.forEach((p,i)=>i?pen.lineTo(p[0],p[1]):pen.moveTo(p[0],p[1]));pen.closePath();pen.fill();}
  }
  if(!study&&!landing&&!clean&&(!env||$('env-grid')?.checked)&&meshState.projection!=='track')for(let k=-10;k<=10;k++){
    const q=k*span/10;for(const coords of [[[mid[0]+q,floor,mid[2]-span],[mid[0]+q,floor,mid[2]+span]],[[mid[0]-span,floor,mid[2]+q],[mid[0]+span,floor,mid[2]+q]]]){const seg=cam.line(...coords);if(!seg)continue;const [a,b]=seg;pen.strokeStyle=k===0?'#78716a70':'#ffffff15';pen.beginPath();pen.moveTo(a[0],a[1]);pen.lineTo(b[0],b[1]);pen.stroke();}
  }
  const filter=p=>card?p.layerId===card:!meshState.hidden.has(p.layerId);
  let pixels,zbuf,picking;let work=0,limited=false;
  if(!meshState.wire){if(surface.width!==w||surface.height!==h){surface.width=w;surface.height=h;}pixels=raster.createImageData(w,h);zbuf=new Float32Array(w*h);zbuf.fill(-Infinity);picking=new Int16Array(w*h);picking.fill(-1);}
  const gridOn=meshState.surfaceGrid&&!clean;
  const edge=(a,b,x,y)=>(b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]);
  for(const part of meshState.parts.filter(filter)){
    const chosen=!clean&&part.layerId===meshState.selected;
    const index=meshState.groups.findIndex(g=>g.id===part.layerId);
    const role=(!meshState.styleLayer||meshState.styleLayer===part.layerId?style:null)?.roles.find(r=>r.name===(meshState.materials.get(part.layerId)||part.profile||sceneMaterial(part.layerId)));
    const points=part.positions.map(v=>cam.view(translate(v,part.layerId)));
    if(meshState.wire){pen.lineWidth=0.75;pen.strokeStyle=chosen?'#ead196a0':'#caac7061';pen.beginPath();}
    for(const f of part.faces){const source=f.map(i=>points[i]),clip=cam.clip(source);if(clip.length<3)continue;
      const mapped=clip.map(cam.project);
      const filmShade=landing?landingFace(part,f,cam,clip===source,source):null;
      const studyShade=study&&part.normals&&clip===source?chairTriangle(part,f,mapped,study,chosen):null;
      if(meshState.wire){mapped.forEach((p,i)=>i?pen.lineTo(p[0],p[1]):pen.moveTo(p[0],p[1]));pen.closePath();continue;}
      const [p,q,r]=source;
      const ux=q[0]-p[0],uy=q[1]-p[1],uz=q[2]-p[2],vx=r[0]-p[0],vy=r[1]-p[1],vz=r[2]-p[2];
      const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx,mag=Math.hypot(nx,ny,nz)||1;
      const side=cam.perspective?Math.sign(-(nx*p[0]+ny*p[1]+nz*p[2])):Math.sign(nz);
      const lighting=.37+.63*Math.max(0,side*(-.37*nx+.56*ny+.72*nz)/mag);
      let rgb;
      if(role){
        const f=(style.side-1)/2,k=side/mag;
        const u=Math.max(0,Math.min(style.side-1,Math.round(f*(1+nx*k))));
        const v=Math.max(0,Math.min(style.side-1,Math.round(f*(1-ny*k))));
        const color=$('style-unlit')?.checked?role.base:role.colors[v*style.side+u];rgb=[color.r,color.g,color.b];
      }else rgb=part.color.map((v,i)=>Math.min(255,Math.round(v*lighting+(chosen?[13,10,4][i]:0))));
      if(env){const depth=(p[2]+q[2]+r[2])/(3*range),distance=Math.max(0,Math.min(64,Math.round((cam.perspective?-depth/6:.5-depth/2)*64)));const amt=env.attenuation[distance];rgb=rgb.map((v,i)=>Math.round(v*(1-amt)+env.mist['rgb'[i]]*amt));}
      for(let j=1;j<mapped.length-1;j++){
       const [a,b,c]=[mapped[0],mapped[j],mapped[j+1]],area=edge(a,b,c[0],c[1]);if(Math.abs(area)<.01)continue;
       const x0=Math.max(0,Math.ceil(Math.min(a[0],b[0],c[0])-.5)),x1=Math.min(w-1,Math.floor(Math.max(a[0],b[0],c[0])-.5));
       const y0=Math.max(0,Math.ceil(Math.min(a[1],b[1],c[1])-.5)),y1=Math.min(h-1,Math.floor(Math.max(a[1],b[1],c[1])-.5));
       let g0=0,g1=0,g2=0;
       if(gridOn){
         const visible=(i,k)=>!study||clip!==source||Math.abs(f[i]-f[k])!==8&&Math.abs(f[i]-f[k])!==10;
         const t=Math.abs(area),unit=1.08/t;
         g0=visible(1,2)?Math.hypot(c[0]-b[0],c[1]-b[1])*unit:0;
         g1=visible(2,0)?Math.hypot(a[0]-c[0],a[1]-c[1])*unit:0;
         g2=visible(0,1)?Math.hypot(b[0]-a[0],b[1]-a[1])*unit:0;
       }
       work+=Math.max(0,x1-x0+1)*Math.max(0,y1-y0+1);if(work>12000000){limited=true;break;}
       for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){const u=edge(b,c,x+.5,y+.5)/area,v=edge(c,a,x+.5,y+.5)/area,t=1-u-v;if(u<0||v<0||t<0)continue;const z=u*a[2]+v*b[2]+t*c[2],i=y*w+x;if(z<=zbuf[i])continue;zbuf[i]=z;picking[i]=index;const pix=i*4;if(studyShade)studyShade(u,v,t,z,pixels.data,pix);else if(filmShade)filmShade(u,v,t,pixels.data,pix);else{pixels.data[pix]=rgb[0];pixels.data[pix+1]=rgb[1];pixels.data[pix+2]=rgb[2];}if(gridOn){const fade=Math.max(g0?1-u/g0:0,g1?1-v/g1:0,g2?1-t/g2:0);if(fade){const alpha=fade*(chosen?.8:.62);pixels.data[pix]*=1-alpha;pixels.data[pix+1]*=1-alpha*.96;pixels.data[pix+2]=pixels.data[pix+2]*(1-alpha)+9*alpha;}}pixels.data[pix+3]=255;}
      }
      if(limited)break;
    }
    if(meshState.wire)pen.stroke();
    if(limited)break;
  }
  if(pixels&&!limited){if(study?.finish==='styled')chairInk(pixels,picking,w,h);if(landing)landingInk(pixels,picking,w,h);raster.putImageData(pixels,0,0);pen.drawImage(surface,0,0);meshState.pick=picking;}
  if(landing&&!card&&!limited)landingAtmosphere(pen,cam,w,h);
  if(limited){pen.fillStyle='#efb094';pen.textAlign='center';pen.font='13px system-ui';pen.fillText('Solid preview is too dense at this zoom. Zoom out or select Wireframe.',centerX,centerY);}
  if(!clean&&meshState.projection!=='track'&&meshState.move&&meshState.selected&&!meshState.hidden.has(meshState.selected)){
    const id=meshState.selected,group=meshState.groups.find(g=>g.id===id);const origin=id==='root'?mid.map((x,i)=>x+delta(id)[i]):translate(group.pivot,id);const a=cam.point(origin);if(a){
    const length=64*range/sc;for(const k of [2,0,1]){
      const b=cam.point(origin.map((v,i)=>i===k?v+length:v));if(!b)continue;const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);if(l<8)continue;
      pen.lineWidth=3;pen.strokeStyle=axisColors[k];pen.fillStyle=axisColors[k];pen.beginPath();pen.moveTo(a[0],a[1]);pen.lineTo(b[0],b[1]);pen.stroke();
      pen.beginPath();pen.moveTo(b[0],b[1]);pen.lineTo(b[0]-dx/l*11-dy/l*5,b[1]-dy/l*11+dx/l*5);pen.lineTo(b[0]-dx/l*11+dy/l*5,b[1]-dy/l*11-dx/l*5);pen.closePath();pen.fill();
      pen.textAlign='center';pen.font='bold 12px monospace';pen.fillText('XYZ'[k],b[0]+dx/l*10,b[1]+dy/l*10+3);meshState.gizmo.push({a,b,k,length});
    }
    pen.fillStyle='#f1e0b5';pen.beginPath();pen.arc(a[0],a[1],3,0,Math.PI*2);pen.fill();}
  }
  if(clean||meshState.cleanViewport)return !limited;
  pen.textAlign='left';pen.font='11px monospace';pen.fillStyle='#d8be82';pen.fillText(cam.perspective?`PERSPECTIVE  ·  ${meshState.fov}° VERTICAL FOV`:'X / Y / Z  ·  ORTHOGRAPHIC',18,h-30);pen.fillStyle='#cbc3b4';pen.fillText(meshState.projection==='track'?'WORLD-SPACE DOLLY  ·  SCRUB IN CAMERA':cam.perspective?'DRAG: ORBIT  ·  SHIFT+DRAG: PAN  ·  WHEEL: DOLLY':'DRAG: ORBIT  ·  SHIFT+DRAG: PAN  ·  WHEEL: ZOOM',18,h-13);
}
const assetColor={soft:[174,145,107],matte:[107,135,148],metal:[222,193,124]};
const sceneMaterial=id=>meshState.materials.get(id)||meshState.groups.find(g=>g.id===id)?.profile||(meshState.kind==='procedural'?({skin:'soft',muscle:'matte',bone:'metal'}[id]||'matte'):['metal','matte','soft'][meshState.groups.findIndex(g=>g.id===id)%3]||'matte');
const corridorColors={'Slate floor':[92,115,126],'Left stone wall':[84,105,120],'Right stone wall':[83,103,117],'Ceiling':[75,89,104],'Far wall':[67,86,105],'Entry arch':[134,155,167],'Middle rib':[124,145,158],'Far rib':[113,136,151],'Far gate':[154,134,113],'Gate bar':[56,65,75],'Amber lamp block':[244,165,86],'Adam blockout':[127,146,189],'Vincent blockout':[176,116,107],'Head block':[155,138,123]};
function takeAsset(obj){return obj.parts.map(p=>({name:p.name,profile:p.profile,color:obj.id==='prison'?corridorColors[p.name]??assetColor[p.profile]:assetColor[p.profile],positions:p.mesh.vertices.map(v=>[v.x,v.y,v.z]),faces:p.mesh.faces.map(f=>[f.a,f.b,f.c])}));}
