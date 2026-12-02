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
function smax(a,b,k){return -smin(-a,-b,k)}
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
function head(x,y,z,war,hairC,look){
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
  let hr=look.hair==='none'?1e9:Math.max(cap,-cut);
  // a full beard and moustache, as form (not only paint): the jaw grown
  // outward, cut away round the lips
  if(war&&(look.beard==null||look.beard>0)){const b=look.beard==null?1:look.beard;
    let bd=rcone(x,y,z,JAW[1])-0.004-0.006*b;
    bd=smax(bd,y-0.098,0.012);bd=smax(bd,-z-0.015,0.015);
    bd=smax(bd,-ell(x,y-0.051,z-0.1,0.02,0.011,0.03),0.006);
    const mo=rcone(ex,y,z,MOUS)-0.002;
    hr=smin(hr,Math.min(bd,mo),0.012)}
  for(const c of hairC)hr=smin(hr,rcone(x,y,z,c),.025);
  return hr<d?[hr,5]:[d,1];
}
const JAW=[cone([0,.11,0],[0,.025,.06],.078,.026),cone([0,.11,0],[0,.025,.06],.078,.03)];
const BROW=cone([0,.152,.083],[.045,.152,.078],.014,.011);
const MOUS=cone([0.004,0.066,0.1],[0.03,0.055,0.088],0.008,0.005);
const NOSE=cone([0,.142,.092],[0,.093,.112],.008,.013);

// The hero's anatomy, added to the painted body: the muscles a sculptor
// would carve (traps, collarbones, chest, serratus, obliques, lats, the
// spine's long muscles, the three heads of the shoulder, biceps, triceps,
// forearm). `muscle` 0..1 scales how heroic. Tight blends (flag 2) keep the
// forms readable instead of melting them into one smooth shape.
function anatomy(P,costume,look){
  const S=[];if(costume!=='warrior')return S;
  const m=look.muscle!=null?look.muscle:0.8,c=(a,b,ra,rb)=>S.push([1,a,b,ra,rb,2]);
  const C=P.chest;
  for(const sx of [-1,1]){
    c(ap(C,[0.05*sx,0.44,-0.03]),ap(C,[0.15*sx,0.4,-0.04]),0.012+0.035*m,0.03);                  // trapezius
    c(ap(C,[0.03*sx,0.41,0.05]),ap(C,[0.15*sx,0.42,0.02]),0.009,0.008);                             // collarbone
    c(ap(C,[0.035*sx,0.325,0.074]),ap(C,[0.13*sx,0.315,0.058]),0.035+0.022*m,0.045+0.01*m);          // chest, upper
    c(ap(C,[0.04*sx,0.27,0.078]),ap(C,[0.115*sx,0.278,0.064]),0.03+0.016*m,0.035+0.008*m);          // chest, lower edge
    for(let i=0;i<3;i++)c(ap(C,[0.122*sx,0.235-i*0.032,0.052]),ap(C,[0.135*sx,0.228-i*0.032,0.036]),0.014,0.012);  // serratus
    c(ap(C,[0.1*sx,0.13,0.048]),ap(C,[0.108*sx,0.02,0.04]),0.03+0.012*m,0.038+0.01*m);             // obliques
    c(ap(C,[0.13*sx,0.3,-0.05]),ap(C,[0.085*sx,0.1,-0.04]),0.04+0.022*m,0.035);                    // lats
    c(ap(C,[0.03*sx,0.32,-0.082]),ap(C,[0.03*sx,0.03,-0.075]),0.026,0.03);                          // spine's long muscles
    const A=P['arm_'+(sx>0?'l':'r')],F=P['fore_'+(sx>0?'l':'r')];
    c(ap(A,[0,0.02,0.032]),ap(A,[0,-0.11,0.036]),0.032+0.02*m,0.026);                               // shoulder, front
    c(ap(A,[0.025*sx,0.03,0]),ap(A,[0.012*sx,-0.125,0]),0.036+0.022*m,0.026);                      // shoulder, side
    c(ap(A,[0,0.02,-0.032]),ap(A,[0,-0.1,-0.036]),0.03+0.018*m,0.024);                              // shoulder, back
    c(ap(A,[0,-0.1,0.03]),ap(A,[0,-0.215,0.036]),0.026+0.012*m,0.03+0.014*m);                       // biceps
    c(ap(A,[0,-0.06,-0.034]),ap(A,[0,-0.2,-0.03]),0.03+0.014*m,0.026);                              // triceps
    c(ap(F,[0.016*sx,-0.01,0.02]),ap(F,[0.01*sx,-0.12,0.02]),0.03+0.012*m,0.024);                    // forearm
  }
  return S;
}

// Which part each point of the shapes belongs to: move one part at a time
// and see which points follow it.
function owners(parts,P,costume,shapes){
  const base=shapes(P),own=base.map(()=>[null,null]);
  for(const p of parts){
    if(p.name==='head')continue;
    const Q={};for(const k in P)Q[k]=P[k];
    // move this part (and only it: its children keep their place)
    Q[p.name]={r:P[p.name].r,t:V.add(P[p.name].t,[0,100,0])};
    const moved=shapes(Q);
    for(let i=0;i<base.length&&i<moved.length;i++){
      if(Math.abs(moved[i][1][1]-base[i][1][1])>50)own[i][0]=p.name;
      if(Math.abs(moved[i][2][1]-base[i][2][1])>50)own[i][1]=p.name;
    }
  }
  return own.map(o=>[o[0]||o[1]||'chest',o[1]||o[0]||'chest']);
}

// A character from plain words: "broad warrior, long hair, full beard,
// dark skin", "lean young scout, short hair, clean-shaven". Every word is a
// dial; anything not said keeps the hero's default.
const SKIN={fair:[.78,.56,.42],wheat:[.7,.47,.33],brown:[.62,.38,.26],dark:[.44,.27,.18],deep:[.34,.2,.14]};
const CLOTH={red:[.55,.08,.12],saffron:[.85,.42,.08],indigo:[.14,.16,.42],white:[.8,.78,.72],black:[.08,.07,.08],green:[.12,.32,.18],gold:[.75,.55,.18]};
function words(text){
  const w=' '+String(text||'').toLowerCase().replace(/[^a-z ]/g,' ')+' ',has=k=>w.includes(' '+k+' ');
  const L={muscle:.8,bulk:0,beard:1,hair:'long',skin:SKIN.brown,cloth:CLOTH.red,trousers:[.16,.14,.2],hairC:[.08,.05,.06]};
  if(has('broad')||has('mighty')||has('giant')||has('huge')){L.muscle=1.15;L.bulk=1}
  if(has('strong')||has('warrior'))L.muscle=Math.max(L.muscle,.9);
  if(has('lean')||has('slim')||has('young')||has('scout')){L.muscle=.45;L.bulk=-.6}
  if(has('old')||has('elder')||has('grey')||has('gray')){L.hairC=[.55,.53,.5];L.muscle=Math.min(L.muscle,.5)}
  if(has('clean')||has('shaven')||has('beardless'))L.beard=0;
  if(has('stubble')||has('trimmed'))L.beard=.35;
  if(has('beard')&&!has('beardless')&&!has('clean'))L.beard=has('short')&&!has('hair')?.5:1;
  if(has('bald'))L.hair='none';else if(w.includes('short hair'))L.hair='short';else if(w.includes('long hair'))L.hair='long';
  for(const k in SKIN)if(has(k)&&(w.includes(k+' skin')||w.includes(k+'-skinned')||w.includes(k+' skinned')))L.skin=SKIN[k];
  for(const k in CLOTH)if(w.includes(k+' cloth')||w.includes(k+' sash')||w.includes(k+' robe')||w.includes(k+' scarf'))L.cloth=CLOTH[k];
  return L;
}

function build(parts,opt={}){
  const costume=opt.costume||'warrior',war=costume==='warrior',step=opt.step||0.006;
  const KP=window.KosikaPainted;if(!KP||!KP.shapes)throw new Error('KosikaSculpt needs software/painted.js first');
  const look=typeof opt.look==='string'?words(opt.look):Object.assign(words(''),opt.look||{});
  const grow=s=>s[0]===1&&!s[5]?[s[0],s[1],s[2],s[3]*(1+.12*look.bulk),s[4]*(1+.12*look.bulk),s[5]]:s;
  // cloth that streams in the wind is left out: it needs to move on its own
  // (cloth comes in week 4), and frozen it reads as a stiff tube
  const loose=(s,Q)=>{const c=Q.chest.t;return s[0]===2&&(s[1][2]<c[2]-0.07||s[2][2]<c[2]-0.07)};
  const all=Q=>KP.shapes(Q,0,costume,null).filter(s=>!loose(s,Q)).map(grow).concat(anatomy(Q,costume,look));
  const P=restPose(parts),S=all(P),own=owners(parts,P,costume,all);
  const hairC=look.hair==='none'?[]:KP.hair(look.hair==='short'?'jacket':'warrior').map(h=>cone(h[0],h[1],h[2],h[3]));
  const H=P.head,hT=H.t,hRt=tr3(H.r);
  // every shape with its box, its material, its blend and its owners
  const C=S.map((s,i)=>{const c=cone(s[1],s[2],s[3],s[4]);c.mat=s[0];c.k=s[5]===2?.016:s[5]?.004:.035;c.own=own[i];
    const r=Math.max(s[3],s[4])+c.k;c.lo=[Math.min(s[1][0],s[2][0])-r,Math.min(s[1][1],s[2][1])-r,Math.min(s[1][2],s[2][2])-r];c.hi=[Math.max(s[1][0],s[2][0])+r,Math.max(s[1][1],s[2][1])+r,Math.max(s[1][2],s[2][2])+r];return c});
  const headLo=V.sub(hT,[.18,.05,.2]),headHi=V.add(hT,[.18,.36,.2]);
  let near=[],withHead=true;
  const evalAt=(x,y,z)=>{ // distance and material at a point, from the shapes in `near`
    const best=new Float64Array(11).fill(1e9);
    for(const c of near){const d=rcone(x,y,z,c);best[c.mat]=smin(best[c.mat],d,c.k)}
    let m=0,dm=1e9;for(let q=1;q<11;q++)if(best[q]<dm){dm=best[q];m=q}
    if(withHead&&x>headLo[0]&&x<headHi[0]&&y>headLo[1]&&y<headHi[1]&&z>headLo[2]&&z<headHi[2]){
      const rx=x-hT[0],ry=y-hT[1],rz=z-hT[2];
      const hd=head(hRt[0]*rx+hRt[1]*ry+hRt[2]*rz,hRt[3]*rx+hRt[4]*ry+hRt[5]*rz,hRt[6]*rx+hRt[7]*ry+hRt[8]*rz,war,hairC,look);
      if(hd[0]<dm){dm=hd[0];m=hd[1]}
    }
    return [dm,m];
  };
  const blocksNear=(x0,y0,z0,x1,y1,z1,pad)=>C.filter(c=>c.lo[0]<x1+pad&&c.hi[0]>x0-pad&&c.lo[1]<y1+pad&&c.hi[1]>y0-pad&&c.lo[2]<z1+pad&&c.hi[2]>z0-pad);
  // one region of the field meshed by surface nets: a vertex per cell the
  // surface crosses (at the mean of its edge crossings), a quad per grid
  // edge it crosses
  function net(lo,hi,step,head){
    withHead=head;
    const nx=Math.ceil((hi[0]-lo[0])/step)+1,ny=Math.ceil((hi[1]-lo[1])/step)+1,nz=Math.ceil((hi[2]-lo[2])/step)+1;
    const B=8,field=new Float32Array(nx*ny*nz).fill(1),idx=(i,j,k)=>(k*ny+j)*nx+i;
    for(let bk=0;bk<nz;bk+=B)for(let bj=0;bj<ny;bj+=B)for(let bi=0;bi<nx;bi+=B){
      const x0=lo[0]+bi*step,y0=lo[1]+bj*step,z0=lo[2]+bk*step,x1=x0+B*step,y1=y0+B*step,z1=z0+B*step;
      near=blocksNear(x0,y0,z0,x1,y1,z1,0.04);
      const inHead=head&&!(x1<headLo[0]||x0>headHi[0]||y1<headLo[1]||y0>headHi[1]||z1<headLo[2]||z0>headHi[2]);
      if(!near.length&&!inHead)continue;
      const cd=evalAt((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)[0];
      if(Math.abs(cd)>B*step*0.9){for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++)field[idx(i,j,k)]=cd;continue}
      for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++)
        field[idx(i,j,k)]=evalAt(lo[0]+i*step,lo[1]+j*step,lo[2]+k*step)[0];
    }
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
      const inside=field[idx(i,j,k)]<0;
      if(inside!==(field[idx(i+1,j,k)]<0))quad(vid[idx(i,j-1,k-1)],vid[idx(i,j,k-1)],vid[idx(i,j,k)],vid[idx(i,j-1,k)],!inside);
      if(inside!==(field[idx(i,j+1,k)]<0))quad(vid[idx(i-1,j,k-1)],vid[idx(i-1,j,k)],vid[idx(i,j,k)],vid[idx(i,j,k-1)],!inside);
      if(inside!==(field[idx(i,j,k+1)]<0))quad(vid[idx(i-1,j-1,k)],vid[idx(i,j-1,k)],vid[idx(i,j,k)],vid[idx(i-1,j,k)],!inside);
    }
    return {pos,tri,step,head};
  }
  // the body at `step`; the head (face, beard, hair) finer, where detail shows
  let lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];for(const c of C)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],c.lo[k]);hi[k]=Math.max(hi[k],c.hi[k])}
  const pad=[step*3,step*3,step*3],hs=opt.headStep||step*0.42;
  const parts2=[net(V.sub(lo,pad),V.add(hi,pad),step,false),net(V.sub([headLo[0],hT[1]-0.02,headLo[2]],[hs,0,hs]),V.add(headHi,[hs,hs,hs]),hs,true)];
  const pos=[],tri=[],stepOf=[];
  for(const q of parts2){const off=pos.length/3;for(const v of q.pos)pos.push(v);for(const i of q.tri)tri.push(i+off);for(let v=0;v<q.pos.length/3;v++)stepOf.push(q.head?1:0)}
  // per vertex: normal and material from the field itself, an ambient
  // occlusion baked from how much shape is near, and the parts it follows
  const nv=pos.length/3,nrm=new Float32Array(nv*3),ao=new Float32Array(nv),mat=new Float32Array(nv),bone=new Float32Array(nv*2),wgt=new Float32Array(nv);
  const names=parts.map(p=>p.name),bi=n=>names.indexOf(n);
  for(let v=0;v<nv;v++){
    const x=pos[v*3],y=pos[v*3+1],z=pos[v*3+2];withHead=!!stepOf[v];const e=(withHead?hs:step)*0.5;
    near=blocksNear(x,y,z,x,y,z,0.08);
    const dx=evalAt(x+e,y,z)[0]-evalAt(x-e,y,z)[0],dy=evalAt(x,y+e,z)[0]-evalAt(x,y-e,z)[0],dz=evalAt(x,y,z+e)[0]-evalAt(x,y,z-e)[0];
    const l=Math.hypot(dx,dy,dz)||1;nrm[v*3]=dx/l;nrm[v*3+1]=dy/l;nrm[v*3+2]=dz/l;
    const here=evalAt(x,y,z);mat[v]=here[1];
    ao[v]=Math.min(1,Math.max(0,.45+evalAt(x+nrm[v*3]*.06,y+nrm[v*3+1]*.06,z+nrm[v*3+2]*.06)[0]*9));
    // the head and its hair follow the head; the neck blends into it
    if(x>headLo[0]&&x<headHi[0]&&z>headLo[2]&&z<headHi[2]&&y>hT[1]-.03&&(here[1]===1||here[1]===5)){
      const w=Math.min(1,Math.max(0,(y-hT[1]+.03)/.05));bone[v*2]=bi('head');bone[v*2+1]=bi('chest');wgt[v]=w;continue}
    // elsewhere: the two nearest shapes' owners, blended by distance
    let d1=1e9,d2=1e9,o1='chest',o2='chest';
    for(const c of near){const d=rcone(x,y,z,c);
      const t=Math.max(0,Math.min(1,((x-c.a[0])*c.ba[0]+(y-c.a[1])*c.ba[1]+(z-c.a[2])*c.ba[2])/Math.max(c.l2,1e-8)));const o=t<.5?c.own[0]:c.own[1];
      if(d<d1){if(o!==o1){d2=d1;o2=o1}d1=d;o1=o}else if(d<d2&&o!==o1){d2=d;o2=o}}
    const w=o1===o2?1:Math.min(1,Math.max(.5,.5+(d2-d1)/.06));
    bone[v*2]=bi(o1);bone[v*2+1]=bi(o2);wgt[v]=w;
  }
  // every vertex's own colour: this character's skin, cloth and hair
  const col=new Float32Array(nv*3);
  for(let v=0;v<nv;v++){const m=mat[v],c=m===1?look.skin:m===2?look.cloth:m===3?look.trousers:m===4?[.95,.7,.25]:m===5?look.hairC:[.1,.08,.08];col.set(c,v*3)}
  return {pos:new Float32Array(pos),nrm,ao,mat,bone,wgt,col,look,index:nv>65535?new Uint32Array(tri):new Uint16Array(tri),count:tri.length,verts:nv,restPose:P,parts:names,costume};
}

// Per-part matrices for a pose: x' = R_p R_rest^T (x - t_rest) + t_p, as
// three rows (r0 r1 r2 t) per part, ready for a vec4 uniform array.
function skin(body,P){
  const out=new Float32Array(body.parts.length*12);
  body.parts.forEach((n,i)=>{const R0=body.restPose[n],R1=P[n]||R0;const r=m3(R1.r,tr3(R0.r));const t=V.sub(R1.t,ap({r,t:[0,0,0]},R0.t));
    out.set([r[0],r[1],r[2],t[0],r[3],r[4],r[5],t[1],r[6],r[7],r[8],t[2]],i*12)});
  return out;
}

window.KosikaSculpt={build,skin,restPose,words};
})();
