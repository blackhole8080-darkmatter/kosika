// Kosika Software, sculpted characters: the painted look's smooth shapes
// (round cones blended into each other, a real head with brow, cheekbones,
// nose, lips and ears, and hair) are sculpted ONCE into a triangle mesh,
// bound to the skeleton, and then posed every frame on the GPU. A mesh draws
// in a fraction of the time a ray-marched body takes, casts real shadows,
// and can be copied by the hundred for armies.
//
//   const body = KosikaSculpt.build(parts, {costume: 'warrior', step: 0.006})
//   // body: {pos, nrm, ao, mat, bone, rest, count, restPose, parts}
//   const skin = KosikaSculpt.skin(body, P)   // per-part matrices for pose P
//
// The sculpt is made in an open-arm pose so arms and legs do not melt into
// the body, then skinned: every vertex follows the part it belongs to, and
// vertices near a joint blend between the two parts.
(function(){
const V={add:(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul:(a,s)=>[a[0]*s,a[1]*s,a[2]*s],dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],len:a=>Math.hypot(a[0],a[1],a[2])};
const D=Math.PI/180;
function rotXYZ(x,y,z){x*=D;y*=D;z*=D;const cx=Math.cos(x),sx=Math.sin(x),cy=Math.cos(y),sy=Math.sin(y),cz=Math.cos(z),sz=Math.sin(z);
  const X=[1,0,0,0,cx,-sx,0,sx,cx],Y=[cy,0,sy,0,1,0,-sy,0,cy],Z=[cz,-sz,0,sz,cz,0,0,0,1];return m3(Z,m3(Y,X))}
function m3(a,b){const o=new Array(9);for(let i=0;i<3;i++)for(let j=0;j<3;j++)o[i*3+j]=a[i*3]*b[j]+a[i*3+1]*b[3+j]+a[i*3+2]*b[6+j];return o}
function ap(m,p){return [m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]]}
function compose(parent,local){return {r:m3(parent.r,local.r),t:ap(parent,local.t)}}
function tr3(r){return [r[0],r[3],r[6],r[1],r[4],r[7],r[2],r[5],r[8]]}

// The open pose the sculpt is made in: arms out, legs a little apart.
const OPEN={arm_l:[0,0,38],arm_r:[0,0,-38],thigh_l:[0,0,5],thigh_r:[0,0,-5]};
function restPose(parts){
  const out={};
  for(const p of parts){const a=OPEN[p.name]||[0,0,0];const local={r:rotXYZ(a[0],a[1],a[2]),t:p.joint};out[p.name]=p.parent?compose(out[p.parent],local):local}
  return out;
}

// ---- signed distances (the same shapes the painted look ray-marches)
function smin(a,b,k){const h=Math.max(k-Math.abs(a-b),0)/k;return Math.min(a,b)-h*h*k*.25}
function rcone(px,py,pz,s){
  const ax=s.a[0],ay=s.a[1],az=s.a[2],bax=s.ba[0],bay=s.ba[1],baz=s.ba[2],l2=s.l2,r1=s.r1,r2=s.r2;
  if(l2<1e-8)return Math.hypot(px-ax,py-ay,pz-az)-r1;
  const rr=r1-r2,a2=l2-rr*rr,il2=1/l2,pax=px-ax,pay=py-ay,paz=pz-az,y=pax*bax+pay*bay+paz*baz,z=y-l2;
  const xvx=pax*l2-bax*y,xvy=pay*l2-bay*y,xvz=paz*l2-baz*y,x2=xvx*xvx+xvy*xvy+xvz*xvz,y2=y*y*l2,z2=z*z*l2,k=Math.sign(rr)*rr*rr*x2;
  if(Math.sign(z)*a2*z2>k)return Math.sqrt(x2+z2)*il2-r2;
  if(Math.sign(y)*a2*y2<k)return Math.sqrt(x2+y2)*il2-r1;
  return (Math.sqrt(x2*a2*il2)+y*rr)*il2-r1;
}
function cone(a,b,r1,r2){const ba=V.sub(b,a);return {a,b,ba,l2:V.dot(ba,ba),r1,r2}}
function ell(x,y,z,rx,ry,rz){const k0=Math.hypot(x/rx,y/ry,z/rz),k1=Math.hypot(x/(rx*rx),y/(ry*ry),z/(rz*rz));return k0*(k0-1)/k1}
function sdBox(x,y,z,bx,by,bz){const qx=Math.abs(x)-bx,qy=Math.abs(y)-by,qz=Math.abs(z)-bz;return Math.hypot(Math.max(qx,0),Math.max(qy,0),Math.max(qz,0))+Math.min(Math.max(qx,Math.max(qy,qz)),0)}
// the head in its own frame: [distance, material] (1 skin, 5 hair)
function head(x,y,z,war,hairC){
  const skull=ell(x,y-.15,z+.012,.086,.103,.1);
  const jaw=rcone(x,y,z,JAW[war?1:0]);
  let d=smin(skull,jaw,.045);const ex=Math.abs(x);
  d=smin(d,rcone(ex,y,z,BROW),.02);
  d=smin(d,ell(ex-.048,y-.1,z-.06,.028,.02,.024),.025);
  d=smin(d,rcone(x,y,z,NOSE),.012);
  d=smin(d,ell(ex-.009,y-.091,z-.103,.009,.007,.008),.008);
  d=smin(d,ell(x,y-.058,z-.093,.021,.008,.01),.01);
  d=smin(d,ell(ex-.085,y-.12,z+.008,.012,.026,.017),.008);
  d=Math.max(d,-ell(ex-.036,y-.127,z-.098,.02,.012,.014));
  d=smin(d,ell(x,y-.046,z-.09,.017,.007,.009),.008);
  const cap=ell(x,y-.16,z+.02,.095,.11,.112);
  const cut=Math.min(ell(x,y-.05,z-.13,.105,.135,.11),sdBox(x,y-.04,z-.1,.12,.06,.1));
  let hr=Math.max(cap,-cut);
  for(const c of hairC)hr=smin(hr,rcone(x,y,z,c),.025);
  return hr<d?[hr,5]:[d,1];
}
const JAW=[cone([0,.11,0],[0,.025,.06],.078,.026),cone([0,.11,0],[0,.025,.06],.078,.03)];
const BROW=cone([0,.152,.083],[.045,.152,.078],.014,.011);
const NOSE=cone([0,.142,.092],[0,.093,.112],.008,.013);

// Which part each point of the shapes belongs to: move one part at a time
// and see which points follow it.
function owners(parts,P,costume,shapes){
  const base=shapes(P,0,costume,null),own=base.map(()=>[null,null]);
  for(const p of parts){
    if(p.name==='head')continue;
    const Q={};for(const k in P)Q[k]=P[k];
    // move this part (and only it: its children keep their place)
    Q[p.name]={r:P[p.name].r,t:V.add(P[p.name].t,[0,100,0])};
    const moved=shapes(Q,0,costume,null);
    for(let i=0;i<base.length&&i<moved.length;i++){
      if(Math.abs(moved[i][1][1]-base[i][1][1])>50)own[i][0]=p.name;
      if(Math.abs(moved[i][2][1]-base[i][2][1])>50)own[i][1]=p.name;
    }
  }
  return own.map(o=>[o[0]||o[1]||'chest',o[1]||o[0]||'chest']);
}

function build(parts,opt={}){
  const costume=opt.costume||'warrior',war=costume==='warrior',step=opt.step||0.006;
  const KP=window.KosikaPainted;if(!KP||!KP.shapes)throw new Error('KosikaSculpt needs software/painted.js first');
  const P=restPose(parts),S=KP.shapes(P,0,costume,null),own=owners(parts,P,costume,KP.shapes);
  const hairC=KP.hair(costume).map(h=>cone(h[0],h[1],h[2],h[3]));
  const H=P.head,hT=H.t,hRt=tr3(H.r);
  // every shape with its box, its material, its blend and its owners
  const C=S.map((s,i)=>{const c=cone(s[1],s[2],s[3],s[4]);c.mat=s[0];c.k=s[5]?.004:.035;c.own=own[i];
    const r=Math.max(s[3],s[4])+c.k;c.lo=[Math.min(s[1][0],s[2][0])-r,Math.min(s[1][1],s[2][1])-r,Math.min(s[1][2],s[2][2])-r];c.hi=[Math.max(s[1][0],s[2][0])+r,Math.max(s[1][1],s[2][1])+r,Math.max(s[1][2],s[2][2])+r];return c});
  const headLo=V.sub(hT,[.18,.05,.2]),headHi=V.add(hT,[.18,.36,.2]);
  // the whole figure's box
  let lo=[...headLo],hi=[...headHi];for(const c of C)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],c.lo[k]);hi[k]=Math.max(hi[k],c.hi[k])}
  lo=V.sub(lo,[step*3,step*3,step*3]);hi=V.add(hi,[step*3,step*3,step*3]);
  const nx=Math.ceil((hi[0]-lo[0])/step)+1,ny=Math.ceil((hi[1]-lo[1])/step)+1,nz=Math.ceil((hi[2]-lo[2])/step)+1;
  // the field, evaluated block by block with only the shapes near each block
  const B=8,field=new Float32Array(nx*ny*nz).fill(1),idx=(i,j,k)=>(k*ny+j)*nx+i;
  let near=[];
  const evalAt=(x,y,z)=>{ // distance and material at a point, from the shapes in `near`
    const best=new Float64Array(11).fill(1e9);
    for(const c of near){const d=rcone(x,y,z,c);best[c.mat]=smin(best[c.mat],d,c.k)}
    let m=0,dm=1e9;for(let q=1;q<11;q++)if(best[q]<dm){dm=best[q];m=q}
    if(x>headLo[0]&&x<headHi[0]&&y>headLo[1]&&y<headHi[1]&&z>headLo[2]&&z<headHi[2]){
      const rx=x-hT[0],ry=y-hT[1],rz=z-hT[2];
      const hd=head(hRt[0]*rx+hRt[1]*ry+hRt[2]*rz,hRt[3]*rx+hRt[4]*ry+hRt[5]*rz,hRt[6]*rx+hRt[7]*ry+hRt[8]*rz,war,hairC);
      if(hd[0]<dm){dm=hd[0];m=hd[1]}
    }
    return [dm,m];
  };
  const blocksNear=(x0,y0,z0,x1,y1,z1,pad)=>C.filter(c=>c.lo[0]<x1+pad&&c.hi[0]>x0-pad&&c.lo[1]<y1+pad&&c.hi[1]>y0-pad&&c.lo[2]<z1+pad&&c.hi[2]>z0-pad);
  for(let bk=0;bk<nz;bk+=B)for(let bj=0;bj<ny;bj+=B)for(let bi=0;bi<nx;bi+=B){
    const x0=lo[0]+bi*step,y0=lo[1]+bj*step,z0=lo[2]+bk*step,x1=x0+B*step,y1=y0+B*step,z1=z0+B*step;
    near=blocksNear(x0,y0,z0,x1,y1,z1,0.04);
    const inHead=!(x1<headLo[0]||x0>headHi[0]||y1<headLo[1]||y0>headHi[1]||z1<headLo[2]||z0>headHi[2]);
    if(!near.length&&!inHead)continue;
    // a quick look at the block's centre: skip blocks far from any surface
    const cd=evalAt((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)[0];
    if(Math.abs(cd)>B*step*0.9){const v=Math.sign(cd)*Math.abs(cd);for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++)field[idx(i,j,k)]=v;continue}
    for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++)
      field[idx(i,j,k)]=evalAt(lo[0]+i*step,lo[1]+j*step,lo[2]+k*step)[0];
  }
  // surface nets: one vertex per cell the surface crosses, at the mean of
  // its edge crossings; one quad per grid edge the surface crosses
  const vid=new Int32Array(nx*ny*nz).fill(-1),pos=[];
  const E=[[0,1],[2,3],[4,5],[6,7],[0,2],[1,3],[4,6],[5,7],[0,4],[1,5],[2,6],[3,7]];
  const O=[[0,0,0],[1,0,0],[0,1,0],[1,1,0],[0,0,1],[1,0,1],[0,1,1],[1,1,1]];
  const g=new Float32Array(8);
  for(let k=0;k<nz-1;k++)for(let j=0;j<ny-1;j++)for(let i=0;i<nx-1;i++){
    let neg=0;for(let c=0;c<8;c++){g[c]=field[idx(i+O[c][0],j+O[c][1],k+O[c][2])];if(g[c]<0)neg++}
    if(neg===0||neg===8)continue;
    let sx=0,sy=0,sz=0,n=0;
    for(const [a,b] of E){if((g[a]<0)===(g[b]<0))continue;const f=g[a]/(g[a]-g[b]);
      sx+=O[a][0]+(O[b][0]-O[a][0])*f;sy+=O[a][1]+(O[b][1]-O[a][1])*f;sz+=O[a][2]+(O[b][2]-O[a][2])*f;n++}
    vid[idx(i,j,k)]=pos.length/3;pos.push(lo[0]+(i+sx/n)*step,lo[1]+(j+sy/n)*step,lo[2]+(k+sz/n)*step);
  }
  const tri=[];
  const quad=(a,b,c,d,flip)=>{if(a<0||b<0||c<0||d<0)return;if(flip)tri.push(a,c,b,a,d,c);else tri.push(a,b,c,a,c,d)};
  for(let k=1;k<nz-1;k++)for(let j=1;j<ny-1;j++)for(let i=1;i<nx-1;i++){
    const v0=field[idx(i,j,k)],inside=v0<0;
    if(inside!==(field[idx(i+1,j,k)]<0))quad(vid[idx(i,j-1,k-1)],vid[idx(i,j,k-1)],vid[idx(i,j,k)],vid[idx(i,j-1,k)],!inside);
    if(inside!==(field[idx(i,j+1,k)]<0))quad(vid[idx(i-1,j,k-1)],vid[idx(i-1,j,k)],vid[idx(i,j,k)],vid[idx(i,j,k-1)],!inside);
    if(inside!==(field[idx(i,j,k+1)]<0))quad(vid[idx(i-1,j-1,k)],vid[idx(i,j-1,k)],vid[idx(i,j,k)],vid[idx(i-1,j,k)],!inside);
  }
  // per vertex: normal and material from the field itself, an ambient
  // occlusion baked from how much shape is near, and the parts it follows
  const nv=pos.length/3,nrm=new Float32Array(nv*3),ao=new Float32Array(nv),mat=new Float32Array(nv),bone=new Float32Array(nv*2),wgt=new Float32Array(nv);
  const names=parts.map(p=>p.name),bi=n=>names.indexOf(n);
  const e=step*0.5;
  for(let v=0;v<nv;v++){
    const x=pos[v*3],y=pos[v*3+1],z=pos[v*3+2];
    near=blocksNear(x,y,z,x,y,z,0.08);
    const dx=evalAt(x+e,y,z)[0]-evalAt(x-e,y,z)[0],dy=evalAt(x,y+e,z)[0]-evalAt(x,y-e,z)[0],dz=evalAt(x,y,z+e)[0]-evalAt(x,y,z-e)[0];
    const l=Math.hypot(dx,dy,dz)||1;nrm[v*3]=dx/l;nrm[v*3+1]=dy/l;nrm[v*3+2]=dz/l;
    const here=evalAt(x,y,z);mat[v]=here[1];
    ao[v]=Math.min(1,Math.max(0,.45+evalAt(x+nrm[v*3]*.06,y+nrm[v*3+1]*.06,z+nrm[v*3+2]*.06)[0]*9));
    // skin: the two nearest shapes' owners, blended by distance
    // the head and its hair follow the head; the neck blends into it
    if(x>headLo[0]&&x<headHi[0]&&z>headLo[2]&&z<headHi[2]&&y>hT[1]-.03&&(here[1]===1||here[1]===5)){
      const w=Math.min(1,Math.max(0,(y-hT[1]+.03)/.05));bone[v*2]=bi('head');bone[v*2+1]=bi('chest');wgt[v]=w;continue}
    let d1=1e9,d2=1e9,o1='chest',o2='chest';
    for(const c of near){const d=rcone(x,y,z,c);
      // the point along the shape decides between its two owners
      const t=Math.max(0,Math.min(1,((x-c.a[0])*c.ba[0]+(y-c.a[1])*c.ba[1]+(z-c.a[2])*c.ba[2])/Math.max(c.l2,1e-8)));const o=t<.5?c.own[0]:c.own[1];
      if(d<d1){if(o!==o1){d2=d1;o2=o1}d1=d;o1=o}else if(d<d2&&o!==o1){d2=d;o2=o}}
    const w=o1===o2?1:Math.min(1,Math.max(.5,.5+(d2-d1)/.06));
    bone[v*2]=bi(o1);bone[v*2+1]=bi(o2);wgt[v]=w;
  }
  return {pos:new Float32Array(pos),nrm,ao,mat,bone,wgt,index:nv>65535?new Uint32Array(tri):new Uint16Array(tri),count:tri.length,verts:nv,restPose:P,parts:names,costume};
}

// Per-part matrices for a pose: x' = R_p R_rest^T (x - t_rest) + t_p, as
// three rows (r0 r1 r2 t) per part, ready for a vec4 uniform array.
function skin(body,P){
  const out=new Float32Array(body.parts.length*12);
  body.parts.forEach((n,i)=>{const R0=body.restPose[n],R1=P[n]||R0;const r=m3(R1.r,tr3(R0.r));const t=V.sub(R1.t,ap({r,t:[0,0,0]},R0.t));
    out.set([r[0],r[1],r[2],t[0],r[3],r[4],r[5],t[1],r[6],r[7],r[8],t[2]],i*12)});
  return out;
}

window.KosikaSculpt={build,skin,restPose};
})();
