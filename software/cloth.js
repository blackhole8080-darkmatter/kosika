// Cloth that hangs free of the body in the film styles: a cloak and long sash tails.
//
// Asked for in a figure's kit words: "cloak" (or "crimson cloak", any cloth colour) and "long sash".
// Each is a sheet of points held together by lengths that cannot stretch. It falls, the wind presses
// on it (sw_blow in std/software.kos), and it slides over the body rather than through it.
//
// A sheet has to remember where it was, but a frame must still draw the same however it is reached.
// So the cloth is always worked out from the start of the shot, in fixed steps, and what was worked
// out is kept: frame 90 is the same whether it is drawn after frame 89 or on its own.
//
//   KosikaCloth.of(words)                     the sheets the words ask for
//   KosikaCloth.make(sheets, poseAt, start, wind, seed, blades)   the cloth of one figure in one shot, from `start` seconds:
//                                             (blades(t), if given, is each sword as [hand, point]: cloth rides over them)
//     .at(t)                                  each sheet's points at time t: { sheet, rows, cols, p }
//   KosikaCloth.clasp(chest, colour, tri)      what holds a cloak on, in the chest's own axes
//   KosikaCloth.draw(piece, eye, colours, tri)   finer, turned to the eye, as triangles. tri(a, b, c, na, nb, nc, colour, tone):
//                                           tone is how light each corner is painted, 1 being the colour itself
(function(){
const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul=(a,s)=>[a[0]*s,a[1]*s,a[2]*s],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],
  cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm=a=>mul(a,1/(Math.hypot(...a)||1));
const ap=(m,p)=>[m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]];

// The body as the cloth feels it: rods with a radius, each in its own part's axes.
const BODY=[['chest',[-.13,.36,-.01],[.13,.36,-.01],.103],['chest',[-.09,.22,0],[.09,.22,0],.125],['chest',[-.06,.04,0],[.06,.04,0],.115],['root',[-.07,-.02,-.01],[.07,-.02,-.01],.125],['head',[0,.10,.01],[0,.16,.01],.115],
  ['arm_l',[0,0,0],[0,-.29,0],.066],['arm_r',[0,0,0],[0,-.29,0],.066],['fore_l',[0,0,0],[0,-.30,0],.052],['fore_r',[0,0,0],[0,-.30,0],.052],
  ['thigh_l',[0,0,0],[0,-.43,0],.138],['thigh_r',[0,0,0],[0,-.43,0],.138],['shin_l',[0,0,0],[0,-.42,0],.128],['shin_r',[0,0,0],[0,-.42,0],.128]];

// A sheet: rows down from the edge that is held, cols across. top(u) says where the held edge sits
// (u from -1 to 1), wide(v) how far across it is at v from 0 (held) to 1 (the hem).
const CLOAK={name:'cloak',part:'chest',rows:19,cols:23,long:1.24,wide:v=>.86+.90*Math.pow(v,.8),
  top:u=>{const f=u*1.75;return [.155*Math.sin(f),.455-.035*Math.abs(Math.sin(f)),-.02-.105*Math.cos(f)]},heavy:1};
const TAIL=(x,long,n)=>({name:'tail',part:'root',rows:16,cols:3,long,wide:v=>.085*Math.min(1,.55+v*2)*(v>.8?1-(v-.8)*2.6:1),top:u=>[x+u*.035,.086,-.135-.004*n],heavy:.75});
function of(words){const w=(words||'').toLowerCase(),out=[];if(/\b(cloak|cape)\b/.test(w))out.push(CLOAK);if(w.includes('long sash'))out.push(TAIL(-.05,.95,0),TAIL(.03,.80,1));return out}

const STEP=1/120,KEEP=2; // a step of the cloth, and how many steps apart its places are kept
// Where the held edge sits: on the body, never inside it, or the row below is pushed out and pulled long.
function held(s,u){let p=s.top(u);for(let r=0;r<6;r++)for(const [n,a,b,R] of BODY)if(n===s.part){const e=sub(b,a),w=Math.max(0,Math.min(1,dot(sub(p,a),e)/dot(e,e))),c=add(a,mul(e,w)),d=sub(p,c),l=Math.hypot(...d);if(l<R+.014&&l>1e-6)p=add(c,mul(d,(R+.014)/l))}return p}
const BLADE=.030,CUT=.09; // half a blade and the cloth's own thickness; a point that moves farther than CUT in 1/60 s is a cut, too quick for cloth to ride over
const AHEAD=7; // so the cloth gives way before it comes: how many sixtieths of a second early it starts
function make(sheets,poseAt,start,wind,seed,blades){
  const S=sheets.map((s,k)=>{const n=s.rows*s.cols,p=new Float64Array(n*3),links=[],id=(i,j)=>i*s.cols+j,
      flat=(i,j)=>{const v=i/(s.rows-1),u=j/(s.cols-1)*2-1;return [u*s.wide(v)/2,-v*s.long]},
      link=(a,b,A,B,k)=>links.push(a,b,Math.hypot(A[0]-B[0],A[1]-B[1]),k);
    for(let i=0;i<s.rows;i++)for(let j=0;j<s.cols;j++){const A=flat(i,j),to=(q,r,k)=>{if(q<s.rows&&r>=0&&r<s.cols)link(id(i,j),id(q,r),A,flat(q,r),k)};
      to(i+1,j,1);to(i,j+1,1);to(i+1,j+1,.5);to(i+1,j-1,.5);to(i+2,j,.02);to(i,j+2,.004)}
    return {s,top:Array.from({length:s.cols},(_,j)=>held(s,j/(s.cols-1)*2-1)),p,q:new Float64Array(n*3),links,drop:s.long/(s.rows-1),kept:[],f:new Float64Array(n*3),k}});
  const places=new Map(),bodyAt=i=>{ // the held edges and the rods, 60 times a second and evenly between
    if(!places.has(i)){const P=poseAt(Math.max(0,start+i*STEP*2));places.set(i,{rods:BODY.map(([n,a,b])=>[ap(P[n],a),ap(P[n],b)]).concat(blades?blades(Math.max(0,start+i*STEP*2)):[]),tops:S.map(c=>c.top.map(q=>ap(P[c.s.part],q)))})}
    return places.get(i)};
  let done=-1,early=0; // early: how far out from the body the swords still are while the cloth settles
  // The path of each quick sword over the next moments, as blades close enough together that nothing slips between them.
  // Each is [hand, point, how many steps until it is there].
  function cuts(i,u){const out=[];for(let k=BODY.length;k<bodyAt(i).rods.length;k++)for(let e=-1;e<AHEAD;e++){const a=bodyAt(i+e).rods[k],b=bodyAt(i+e+1).rods[k],l=Math.hypot(...sub(b[1],a[1]));if(l<=CUT)continue;
      for(let m=Math.ceil(l/.07),g=0;g<m;g++){const w=g/m,when=(e+w-u)*2;if(when>-3)out.push([blend(a[0],b[0],w),blend(a[1],b[1],w),Math.max(0,when)])}}
    return out}
  // Cloth is swept in towards the body and the sword goes by outside it. Seen from the body's own upright line, a point of cloth
  // with a blade between it and the body comes in to just under the blade, a little more each step, and is there when the blade is.
  function give(c,paths,mid,last){const {p,q,s}=c;for(let i=s.cols;i<s.rows*s.cols;i++){const o=i*3,x=p[o]-mid[0],z=p[o+2]-mid[2],r=Math.hypot(x,z);if(r<.2)continue;const ex=x/r,ez=z/r;let to=r,n=1;
      for(const [a,b,when] of paths){if(last&&when>1)continue;
        // where the blade comes nearest to the level line from the body out through this point
        const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2],ax=a[0]-mid[0],ay=a[1]-p[o+1],az=a[2]-mid[2],f=dx*ex+dz*ez,g=ax*ex+az*ez,ux=dx-f*ex,uz=dz-f*ez,vx=ax-g*ex,vz=az-g*ez,w=Math.max(0,Math.min(1,-(ux*vx+dy*ay+uz*vz)/(ux*ux+dy*dy+uz*uz+1e-9))),
          off=Math.hypot(vx+ux*w,ay+dy*w,vz+uz*w),at=g+f*w;
        if(off>.085||at<.12)continue;const goal=Math.max(.19,at-BLADE-.02),step=(r-goal)/(when+1);if(goal<r&&step>r-to){to=r-step}}
      if(to<r){const m=to-r;p[o]+=ex*m;p[o+2]+=ez*m;q[o]+=ex*m*.85;q[o+2]+=ez*m*.85}}}
  const blend=(a,b,u)=>[a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u,a[2]+(b[2]-a[2])*u];
  function step(n){ // one step; before 0 the figure holds the pose it starts in and the cloth settles
    const x=Math.max(0,n)/2,i=Math.floor(x),u=x-i,A=bodyAt(i),B=u?bodyAt(i+1):A,rods=A.rods.map((r,k)=>[blend(r[0],B.rods[k][0],u),blend(r[1],B.rods[k][1],u)]),t=start+n*STEP,paths=n>0&&blades?cuts(i,u):[],mid=mul(add(rods[2][0],rods[2][1]),.5),
      idle=rods.map((r,k)=>k>=BODY.length&&Math.hypot(...sub(A.rods[k][1],bodyAt(i+1).rods[k][1]))>CUT);
    if(early)for(let k=BODY.length;k<rods.length;k++){const w=sub(mul(add(rods[k][0],rods[k][1]),.5),mid),v=mul(norm([w[0],0,w[2]]),early);rods[k]=rods[k].map(q=>add(q,v))}
    for(const c of S){const {s,p,q,links,f}=c,cols=s.cols,rows=s.rows;
      for(let j=0;j<cols;j++){const w=blend(A.tops[c.k][j],B.tops[c.k][j],u);for(let a=0;a<3;a++){p[j*3+a]=q[j*3+a]=w[a]}}
      // the wind presses on each patch as squarely as the patch faces it, in gusts that travel along the cloth
      f.fill(0);
      for(let i=0;i<rows-1;i++)for(let j=0;j<cols-1;j++){const a=(i*cols+j)*3,b=a+3,d=a+cols*3,e=d+3,
          ux=p[e]-p[a],uy=p[e+1]-p[a+1],uz=p[e+2]-p[a+2],vx=p[d]-p[b],vy=p[d+1]-p[b+1],vz=p[d+2]-p[b+2];
        let nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;const l=Math.hypot(nx,ny,nz)||1e-9;nx/=l;ny/=l;nz/=l;
        const g=1+.38*Math.sin(t*2.3+seed*1.7+p[a+1]*1.2)+.24*Math.sin(t*5.9+p[a+2]*4+p[a+1]*3+seed),cr=.55*Math.sin(t*3.7+p[a+1]*5+p[a]*3+seed*2.1),up=.30*Math.sin(t*4.6+p[a+2]*6+seed*.7);
        const fold=Math.sin((j/(cols-1))*22+i*.35-t*5.2+seed)*.9*(i/rows);const wx=wind[0]*g+cr*(.3+Math.abs(wind[1])*.35)-(p[a]-q[a])/STEP,wy=up*(Math.hypot(...wind)*.45)-(p[a+1]-q[a+1])/STEP,wz=wind[1]*g+cr*Math.abs(wind[0])*.35-(p[a+2]-q[a+2])/STEP;
        const on=((nx*wx+ny*wy+nz*wz)*1.25+fold*Math.hypot(...wind)*.55)/s.heavy;for(const o of [a,b,d,e]){f[o]+=nx*on;f[o+1]+=ny*on;f[o+2]+=nz*on}}
      for(let i=cols;i<rows*cols;i++){const o=i*3;for(let a=0;a<3;a++){const v=(p[o+a]-q[o+a])*.990,m=v>.05?.05:v<-.05?-.05:v;q[o+a]=p[o+a];p[o+a]+=m+(f[o+a]-(a===1?9.8:0))*STEP*STEP}}
      if(paths.length)give(c,paths,mid);
      for(let r=0;r<14;r++){
        if(r===12&&paths.length)give(c,paths,mid,true);
        for(let k=0;k<links.length;k+=4){const a=links[k]*3,b=links[k+1]*3,dx=p[b]-p[a],dy=p[b+1]-p[a+1],dz=p[b+2]-p[a+2],l=Math.hypot(dx,dy,dz)||1e-9,ha=links[k]<cols?0:1,hb=links[k+1]<cols?0:1;if(!(ha+hb))continue;
          const m=(l-links[k+2])/l*links[k+3]/(ha+hb);p[a]+=dx*m*ha;p[a+1]+=dy*m*ha;p[a+2]+=dz*m*ha;p[b]-=dx*m*hb;p[b+1]-=dy*m*hb;p[b+2]-=dz*m*hb}
        // what a fast move still pulls long is taken back from the held edge down
        if(r===12)for(let i=cols;i<rows*cols;i++){const o=i*3,h=o-cols*3,dx=p[o]-p[h],dy=p[o+1]-p[h+1],dz=p[o+2]-p[h+2],l=Math.hypot(dx,dy,dz),m=c.drop*1.28;if(l>m){const k=m/l;p[o]=p[h]+dx*k;p[o+1]=p[h+1]+dy*k;p[o+2]=p[h+2]+dz*k}}
        if(r%3===1||r===13)for(let i=cols;i<rows*cols;i++){const o=i*3;
          for(let k=0;k<rods.length;k++){if(idle[k])continue;const [a,b]=rods[k],R=(k<BODY.length?BODY[k][3]:BLADE)+.014,ex=b[0]-a[0],ey=b[1]-a[1],ez=b[2]-a[2],w=Math.max(0,Math.min(1,((p[o]-a[0])*ex+(p[o+1]-a[1])*ey+(p[o+2]-a[2])*ez)/(ex*ex+ey*ey+ez*ez))),dx=p[o]-a[0]-ex*w,dy=p[o+1]-a[1]-ey*w,dz=p[o+2]-a[2]-ez*w,l=Math.hypot(dx,dy,dz);
            if(l<R&&l>1e-6){const m=(R-l)/l;p[o]+=dx*m;p[o+1]+=dy*m;p[o+2]+=dz*m;for(let e=0;e<3;e++)q[o+e]+=(p[o+e]-q[o+e])*.12}} // it drags a little on what it touches
          if(p[o+1]<.012){p[o+1]=.012;q[o]+=(p[o]-q[o])*.4;q[o+2]+=(p[o+2]-q[o+2])*.4}}}
      if(n>=0&&n%KEEP===0)c.kept[n/KEEP]=Float32Array.from(p)}
  }
  function begin(){ // it starts hanging straight out behind, and falls into place
    const A=bodyAt(0),P=poseAt(Math.max(0,start));for(const c of S){const {s,p,q}=c,m=P[s.part],back=norm([-m.r[2],0,-m.r[8]]),side=norm([m.r[0],0,m.r[6]]);
      for(let i=0;i<s.rows;i++)for(let j=0;j<s.cols;j++){const v=i/(s.rows-1),u=j/(s.cols-1)*2-1,w=A.tops[c.k][j],mid=A.tops[c.k][(s.cols-1)/2],o=(i*s.cols+j)*3,z=i?add(add(mid,mul(back,.10+v*s.long*.55)),add(mul(side,u*s.wide(v)/2),[0,-v*s.long*.8,0])):w;for(let a=0;a<3;a++)p[o+a]=q[o+a]=z[a]}}
    for(let n=-200;n<=0;n++){early=Math.max(0,Math.min(1.2,(-50-n)*.012));step(n)}early=0;done=0}
  return {at(t){const x=Math.max(0,(t-start)/STEP/KEEP),i=Math.floor(x+1e-6),u=x-i<1e-4?0:x-i;if(done<0)begin();
    while(done<(i+1)*KEEP)step(++done);
    return S.map(({s,kept})=>({sheet:s,rows:s.rows,cols:s.cols,p:u?kept[i].map((v,k)=>v+(kept[i+1][k]-v)*u):kept[i]}))}}}

// Points between points, on a smooth curve through them.
function finer(p,rows,cols,m){const cr=(a,b,c,d,u)=>.5*(2*b+(c-a)*u+(2*a-5*b+4*c-d)*u*u+(3*b-a-3*c+d)*u*u*u);
  const R=(rows-1)*m+1,C=(cols-1)*m+1,mid=new Float32Array(rows*C*3),out=new Float32Array(R*C*3);
  for(let i=0;i<rows;i++)for(let j=0;j<C;j++){const b=Math.min(cols-2,Math.floor(j/m)),u=j/m-b,g=k=>(i*cols+Math.max(0,Math.min(cols-1,k)))*3;for(let a=0;a<3;a++)mid[(i*C+j)*3+a]=cr(p[g(b-1)+a],p[g(b)+a],p[g(b+1)+a],p[g(b+2)+a],u)}
  for(let i=0;i<R;i++){const b=Math.min(rows-2,Math.floor(i/m)),u=i/m-b,g=k=>Math.max(0,Math.min(rows-1,k))*C*3;for(let j=0;j<C;j++)for(let a=0;a<3;a++){const o=j*3+a;out[(i*C+j)*3+a]=cr(mid[g(b-1)+o],mid[g(b)+o],mid[g(b+1)+o],mid[g(b+2)+o],u)}}
  return {p:out,R,C}}

// colours: {out, in, trim}. tri(a, b, c, na, nb, nc, colour)
function draw(piece,eye,colours,tri){const {p,R,C}=finer(piece.p,piece.rows,piece.cols,3),at=(i,j)=>{const o=(i*C+j)*3;return [p[o],p[o+1],p[o+2]]},N=[],F=new Float32Array(R*C).fill(1),cloak=piece.sheet.name==='cloak',
    faces=()=>{for(let i=0;i<R;i++)for(let j=0;j<C;j++)N[i*C+j]=norm(cross(sub(at(i,Math.min(C-1,j+1)),at(i,Math.max(0,j-1))),sub(at(Math.min(R-1,i+1),j),at(Math.max(0,i-1),j))))};
  faces();
  // a cloak is gathered at the shoulders: its pleats start there, wander, join and open towards the hem. They only ever
  // stand out from the back, never in, so the cloth still clears the body.
  if(cloak){for(let i=0;i<R;i++)for(let j=0;j<C;j++){const v=i/(R-1),u=j/(C-1)*2-1,o=(i*C+j)*3,n=N[i*C+j],a=u*19+1.1*Math.sin(v*3.1+u*4)+.6*Math.sin(v*6.3-u*7),b=u*33+1.6*Math.sin(v*2.3+u*3),
        s=(Math.pow(.5+.5*Math.sin(a),1.6)*(.35+.65*v)+Math.pow(.5+.5*Math.sin(b),2)*.45*Math.exp(-v*2.2))*Math.min(1,v*7)*Math.min(1,(1-Math.abs(u))*9)*.040;
      const deep=.5+.5*Math.sin(a),fine=.5+.5*Math.sin(b),st=(x,y,z)=>{const w=Math.max(0,Math.min(1,(z-x)/(y-x)));return w*w*(3-2*w)}; // painted too: dark in the valleys, lit on the ridges
      F[i*C+j]=(1-.46*(1-st(.10,.24,deep))*Math.min(1,v*4))*(1-.30*(1-st(.08,.22,fine))*Math.exp(-v*1.6))*(1+.30*st(.80,.93,deep)*Math.min(1,v*3));
      for(let k=0;k<3;k++)p[o+k]+=n[k]*s}
    faces()}
  const hem=cloak?3:4;
  for(let i=0;i<R-1;i++)for(let j=0;j<C-1;j++){const q=[[i,j],[i,j+1],[i+1,j+1],[i+1,j]],P=q.map(k=>at(...k)),M=q.map(k=>N[k[0]*C+k[1]]);
    const edge=i>=R-1-hem&&i<R-1-(cloak?1:0)||cloak&&(j<2||j>C-4)&&i>1;
    for(const [a,b,c] of [[0,1,2],[0,2,3]]){const n=cross(sub(P[b],P[a]),sub(P[c],P[a])),front=dot(n,sub(eye,P[a]))>0,s=dot(n,M[a])>0===front?1:-1;
      // the outside of a cloak is the side away from the body: the triangles run so that n points out of the back
      tri(P[a],P[b],P[c],mul(M[a],s),mul(M[b],s),mul(M[c],s),edge?colours.trim:front===piece.outward?colours.out:colours.in,edge?[1,1,1]:[a,b,c].map(k=>F[q[k][0]*C+q[k][1]]))}}}
// What holds a cloak on: a round clasp at each shoulder and a cord between them across the chest.
// front(x, y) is how far forward the chest's own surface is there, so both lie on any build.
function clasp(chest,colour,tri,front){const put=(a,b,c,n)=>{const [A,B,C]=[a,b,c].map(q=>ap(chest,q)),N=n.map(v=>norm(sub(ap(chest,v),chest.t)));tri(A,B,C,...N,colour)};
  const path=Array.from({length:17},(_,i)=>{const u=i/8-1;const x=u*.138,y=.432-.066*(1-u*u);return [x,y,front(x,y)+.0045]}),ring=(i,k)=>{const a=path[Math.max(0,i-1)],b=path[Math.min(16,i+1)],d=norm(sub(b,a)),n=norm(cross(d,[0,1,0])),m=cross(n,d),w=k/6*Math.PI*2,v=add(mul(n,Math.cos(w)),mul(m,Math.sin(w)));return [add(path[i],mul(v,.0052)),v]};
  for(let i=0;i<16;i++)for(let k=0;k<6;k++){const [a,b,c,d]=[ring(i,k),ring(i,k+1),ring(i+1,k+1),ring(i+1,k)];put(a[0],b[0],c[0],[a[1],b[1],c[1]]);put(a[0],c[0],d[0],[a[1],c[1],d[1]])}
  for(const x of [-1,1]){const e=.012,X=x*.140,Y=.432,n=norm([-(front(X+e,Y)-front(X-e,Y))/(2*e),-(front(X,Y+e)-front(X,Y-e))/(2*e),1]),s=norm(cross([0,1,0],n)),t=cross(n,s),o=[X,Y,front(X,Y)],rim=k=>{const w=k/28*Math.PI*2;return [add(mul(s,Math.cos(w)),mul(t,Math.sin(w)))][0]},top=add(o,mul(n,.010));
    for(let k=0;k<28;k++){const a=rim(k),b=rim(k+1),A=add(o,mul(a,.023)),B=add(o,mul(b,.023));put(top,A,B,[n,norm(add(n,a)),norm(add(n,b))])}}}
(typeof window!=='undefined'?window:globalThis).KosikaCloth={of,make,draw,clasp,BODY};
})();
