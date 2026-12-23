'use strict';
// The engine returns geometry, two tone ramps and a reusable weave tile. The browser samples them.
function chairScene(data) {
  if(!Array.isArray(data.parts)||data.parts.length!==12||data.fabric?.length!==64||data.timber?.length!==64||data.weave?.length!==256||data.side!==16)throw Error('The upholstery study returned an unexpected asset.');
  const groups=[],parts=[];
  for(const [i,p] of data.parts.entries()){
    const id=`chair/${i+1}`,positions=p.mesh.vertices.map(v=>[v.x,v.y,v.z]),faces=p.mesh.faces.map(f=>[f.a,f.b,f.c]);
    if(positions.length!==486||faces.length!==768)throw Error('The upholstery part returned an unexpected mesh.');
    groups.push({id,name:p.name,yaw:0,scale:1});
    parts.push({name:p.name,profile:p.profile,color:p.color,positions,faces,layerId:id,normals:chairNormals(positions,faces)});
  }
  return {groups,parts,upholstery:{fabric:data.fabric,timber:data.timber,weave:data.weave,side:data.side}};
}
function chairNormals(p,f) {
  const atlas=new Map(), keys=p.map(v=>v.map(x=>Math.round(x*100000)).join(':'));
  for(const [i,j,k] of f){
    const a=p[i],b=p[j],c=p[k],x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
    const n=[y*w-z*v,z*u-x*w,x*v-y*u],scale=Math.hypot(...n)||1;
    for(const id of [i,j,k]){const key=keys[id],q=atlas.get(key)||[0,0,0];for(let h=0;h<3;h++)q[h]+=n[h]/scale;atlas.set(key,q);}
  }
  return keys.map(key=>{const q=atlas.get(key)||[0,1,0],s=Math.hypot(...q)||1;return q.map(v=>v/s);});
}
function chairBackdrop(ctx,w,h) {
  const cy=h*.44,cx=w*.44;
  const aur=ctx.createRadialGradient(cx,cy,Math.min(w,h)*.07,cx,cy,Math.max(w,h)*.72);
  aur.addColorStop(0,'#bb9164');aur.addColorStop(.48,'#946943');aur.addColorStop(.82,'#604336');aur.addColorStop(1,'#3d2b27');
  ctx.fillStyle=aur;ctx.fillRect(0,0,w,h);
  const floor=ctx.createLinearGradient(0,h*.49,0,h);floor.addColorStop(0,'#79533200');floor.addColorStop(1,'#2e2024a8');
  ctx.fillStyle=floor;ctx.fillRect(0,h*.49,w,h*.51);
}
function chairShadow(ctx,cam,styled) {
  function oval(x,z,rx,rz,alpha){
    const c=cam.point([x,.001,z]),a=cam.point([x+rx,.001,z]),b=cam.point([x,.001,z+rz]);if(!c||!a||!b)return;
    ctx.save();ctx.transform(a[0]-c[0],a[1]-c[1],b[0]-c[0],b[1]-c[1],c[0],c[1]);
    const g=ctx.createRadialGradient(0,0,0,0,0,1);
    g.addColorStop(0,`rgba(53,32,28,${alpha})`);g.addColorStop(.52,`rgba(53,32,28,${alpha*.73})`);g.addColorStop(1,'rgba(53,32,28,0)');
    ctx.fillStyle=g;ctx.fillRect(-1,-1,2,2);ctx.restore();
  }
  if(styled)oval(.50,-.32,1.32,.76,.58);
  oval(.035,.04,.93,.77,styled?.62:.26);
  for(const x of [-.60,.60])for(const z of [-.48,.47])oval(x+.018,z-.022,.18,.17,styled?.48:.19);
}
function chairTile(tile,x,y){
  const a=Math.floor(x),b=Math.floor(y),i=x-a,j=y-b;
  const t=(u,v)=>tile[(v&15)*16+(u&15)];
  return (t(a,b)*(1-i)+t(a+1,b)*i)*(1-j)+(t(a,b+1)*(1-i)+t(a+1,b+1)*i)*j;
}
function chairTriangle(part,face,mapped,fin,chosen) {
  const a=part.positions[face[0]],b=part.positions[face[1]],c=part.positions[face[2]],n=part.normals[face[0]],o=part.normals[face[1]],p=part.normals[face[2]];
  const da=mapped[0][2],db=mapped[1][2],dc=mapped[2][2];
  const woven=part.profile==='fabric',warm=fin.finish==='styled',plain=part.color,detail=fin.weave,ramp=woven?fin.fabric:fin.timber;
  const tint=woven?(plain[1]>160?1.08:plain[1]<120?.76:1):1;
  const f=526, [A,B,C]=mapped,area=(B[0]-A[0])*(C[1]-A[1])-(B[1]-A[1])*(C[0]-A[0]);
  const gradient=[0,1,2].map(k=>{const ab=b[k]-a[k],ac=c[k]-a[k];return [f*(ab*(C[1]-A[1])-ac*(B[1]-A[1]))/area,f*(ac*(B[0]-A[0])-ab*(C[0]-A[0]))/area];});
  const antialias=(i,j)=>{const g=gradient[i],h=gradient[j],change=Math.hypot(...g,...h);return Math.max(0,Math.min(1,(5.4-change)/3.6));};
  const yz=antialias(1,2),zx=antialias(2,0),xy=antialias(0,1);
  return (u,v,t,depth,pixels,at)=>{
    const ua=u*da/depth,va=v*db/depth,ta=t*dc/depth;
    const nx=ua*n[0]+va*o[0]+ta*p[0],ny=ua*n[1]+va*o[1]+ta*p[1],nz=ua*n[2]+va*o[2]+ta*p[2];
    const mag=Math.sqrt(nx*nx+ny*ny+nz*nz)||1;
    if(!warm){
      const light=.40+.57*Math.max(0,(-.37*nx+.56*ny+.72*nz)/mag);
      pixels[at]=plain[0]*light+(chosen?11:0);pixels[at+1]=plain[1]*light+(chosen?8:0);pixels[at+2]=plain[2]*light+ (chosen?3:0);
      return;
    }
    const lit=(-.66*nx+.73*ny+.52*nz)/mag;
    const rampPos=Math.max(0,Math.min(63,((lit*.58+.46)*63+.5)|0));const shade=ramp[rampPos];
    let weave=0;
    if(woven){
      const x=ua*a[0]+va*b[0]+ta*c[0],y=ua*a[1]+va*b[1]+ta*c[1],z=ua*a[2]+va*b[2]+ta*c[2];
      // Blend projections according to the normal so the pattern is not screen-locked.
      const X=x*f,Y=y*f,Z=z*f,wx=nx*nx,wy=ny*ny,wz=nz*nz,m=wx+wy+wz||1;
      weave=(chairTile(detail,Z,Y)*wx*yz+chairTile(detail,X,Z)*wy*zx+chairTile(detail,X,Y)*wz*xy)/m;
      weave*=.68+.32*Math.max(0,lit);
    }
    const k=tint*(1+weave);pixels[at]=shade[0]*k+(chosen?11:0);pixels[at+1]=shade[1]*k+(chosen?8:0);pixels[at+2]=shade[2]*k+(chosen?3:0);
  };
}
function chairInk(image,pick,width,height) {
  const rgb=image.data;
  for(let y=1;y<height-1;y++)for(let x=1;x<width-1;x++){
    const i=y*width+x,id=pick[i];if(id<0)continue;
    const edge=pick[i-1]<0||pick[i+1]<0||pick[i-width]<0||pick[i+width]<0;
    const seam=pick[i-width]!==id&&pick[i+1]!==id||pick[i-1]!==id&&pick[i+width]!==id;
    if(edge||seam){const p=i*4,k=edge?.52:.75;rgb[p]=rgb[p]*k+16;rgb[p+1]=rgb[p+1]*k+13;rgb[p+2]=rgb[p+2]*k+10;}
  }
}
