// Kosika's life in a body: what a figure does between and around its key poses.
//
// A pose made of joint turns is still: both legs carry the same weight, the whole trunk turns as one
// block, and every part starts and stops on the same frame. A scene that has a "life" prop (sw_life in
// std/software.kos) gets the rest here, worked out from its own tracks at the moment it is drawn:
//
//   weight     standing, the hips move over one leg and tilt, the chest tilts back the other way, the
//              free foot rests a little forward and turned out, and the weight drifts as time passes
//   overlap    the head goes first, the chest follows, and the arms trail; each swings a little past
//              the pose and settles
//   speech     the head moves with the words: down a little on each strong one (std/software_speech.kos)
//   wind-up    a quick move is preceded by a small one the other way
//
// A fighter needs more than life. A scene with a "power" prop (sw_power) gets fight stances from the same tracks:
//
//   stance     hips low between the feet, the back foot set wide, flat and turned out, the front one ahead, the hips
//              turned side-on under the shoulders and the free arm held out against the sword
//   strike     before a fast cut the weight goes back and the body coils; with it the hips drive forward and down,
//              the trunk goes in after the blade and the free arm is thrown back
//
// It lets go wherever the figure leaps, falls or lies down. The sword hand goes down and forward with
// its shoulder and no other way, so the blade keeps its line and blades that met still meet.
//
// With life, the feet stay where the tracks put them, and so does a hand on a sword, on the floor or passing
// something over: the legs and arms are solved again to reach. Nothing here keeps a memory, so any
// frame can be drawn by itself. Samples never cross a camera cut.
//
//   KosikaLife.make(scene, value, plain)   value(part, axis, t, otherwise) reads a track, plain(t) is the
//                                          pose from the tracks alone; gives back t => the living pose
(function(){
const D=Math.PI/180,clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),soft=(v,a,b)=>{const u=clamp((v-a)/(b-a),0,1);return u*u*(3-2*u)};
const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul=(a,s)=>[a[0]*s,a[1]*s,a[2]*s],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],
  cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],len=a=>Math.hypot(a[0],a[1],a[2]),norm=a=>mul(a,1/(len(a)||1)),lerp=(a,b,u)=>add(a,mul(sub(b,a),u));
const m3=(a,b)=>{const o=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)o.push(a[i*3]*b[j]+a[i*3+1]*b[3+j]+a[i*3+2]*b[6+j]);return o};
const ap=(m,p)=>[m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]];
const compose=(P,l)=>({r:m3(P.r,l.r),t:ap(P,l.t)});
function rot(x,y,z){const cx=Math.cos(x*D),sx=Math.sin(x*D),cy=Math.cos(y*D),sy=Math.sin(y*D),cz=Math.cos(z*D),sz=Math.sin(z*D);return m3([cz,-sz,0,sz,cz,0,0,0,1],m3([cy,0,sy,0,1,0,-sy,0,cy],[1,0,0,0,cx,-sx,0,sx,cx]))}
// the smallest turn that takes direction a to direction b
function turn(a,b){const v=cross(a,b),c=dot(a,b);if(c<-.9999)return [1,0,0,0,1,0,0,0,1];const k=1/(1+c),[x,y,z]=v;return [c+x*x*k,x*y*k-z,x*z*k+y,x*y*k+z,c+y*y*k,y*z*k-x,x*z*k-y,y*z*k+x,c+z*z*k]}
// Two bones from `top` to `end`: turns both, by as little as it takes, so the limb ends at `to`. The joint between keeps to its side, or bends towards `tip` by the share `firm`.
function reach(top,mid,end,to,upper,lower,tip,firm){
  const d=sub(to,top.t),l=clamp(len(d),Math.abs(upper-lower)+.01,(upper+lower)*.9995),n=norm(d),along=clamp((upper*upper-lower*lower+l*l)/(2*l),-upper,upper),out=Math.sqrt(Math.max(0,upper*upper-along*along));
  const was=sub(mid.t,top.t);let side=sub(was,mul(n,dot(was,n)));if(len(side)<.004)side=tip;else if(firm)side=lerp(norm(side),tip,firm);side=norm(sub(side,mul(n,dot(side,n))));
  const joint=add(top.t,add(mul(n,along),mul(side,out))),goal=add(top.t,mul(n,l));
  return [{r:m3(turn(norm(was),norm(sub(joint,top.t))),top.r),t:top.t},{r:m3(turn(norm(sub(end,mid.t)),norm(sub(goal,joint))),mid.r),t:joint},goal]}

// How a hanging mass answers a move: a spring that gives way, passes the mark a little and settles. SPRING[i] is
// the share of the answer that comes from the pose i * STEP seconds back.
const W=11,Z=.5,N=18,STEP=.04,WD=W*Math.sqrt(1-Z*Z),answer=q=>1-Math.exp(-Z*W*q)*(Math.cos(WD*q)+Z*W/WD*Math.sin(WD*q)),SPRING=[];
{let s=0;for(let i=0;i<N;i++){const v=answer((i+1)*STEP)-answer(i*STEP);SPRING.push(v);s+=v}for(let i=0;i<N;i++)SPRING[i]/=s}
const DELAY=SPRING.reduce((s,v,i)=>s+v*i*STEP,0);
// how far each part is behind the pose, in seconds: the head leads, the hands come last
const LAG={head:-.05,chest:.02,arm_l:.06,arm_r:.06,fore_l:.10,fore_r:.10};
const drift=(t,seed,rate)=>.6*Math.sin(t*rate+seed*2.4)+.4*Math.sin(t*rate*1.73+seed*5.1+1);

const SURGE=.12; // how long, in seconds, a body takes to gather for a cut, and to go into it
const SOLE=.05; // how high an ankle is over a flat sole, on a figure of size 1
function make(scene,value,plain){
  const roots=scene.parts.filter(p=>p.name==='root'||p.name.endsWith('.root')).map(p=>p.name.slice(0,-4)),lives=scene.props.filter(p=>p.kind==='life'&&roots[Math.round(p.at[0])]!==undefined);
  const powers=scene.props.filter(p=>p.kind==='power'&&roots[Math.round(p.at[0])]!==undefined);
  if(!lives.length&&!powers.length)return plain;
  const cuts=[];for(let i=1;i<scene.camera.length;i++){const a=scene.camera[i-1].t,b=scene.camera[i].t;if(b-a<.02)cuts.push([a,b])}
  const within=t=>{let lo=0,hi=scene.seconds;for(const [a,b] of cuts){if(t>=b-1e-6)lo=b;else{hi=a;break}}return [lo,Math.max(lo,hi)]};
  const joints={};for(const p of scene.parts)joints[p.name]=p.joint;
  const moves={};for(const tr of scene.tracks)moves[tr.part+'.'+tr.axis]=tr.keys.length>1;
  const seen=new Map(),plainAt=t=>{const k=Math.round(t*1e5);if(!seen.has(k)){if(seen.size>400)seen.clear();seen.set(k,plain(t))}return seen.get(k)};
  // a track as the body follows it: the wind-up looks ahead, the spring looks back
  function follow(part,axis,t,lag,span){if(!moves[part+'.'+axis])return value(part,axis,t,0);
    const at=q=>value(part,axis,clamp(q,span[0],span[1]),0),lead=q=>{const v=at(q);return v-.17*((at(q+.07)+at(q+.14)+at(q+.21))/3-v)},from=t+DELAY-lag;
    let s=0;for(let i=0;i<N;i++)s+=SPRING[i]*lead(from-i*STEP);return s}
  // 1 while both feet carry a still figure, 0 while it walks, leaps or falls
  function stands(pre,t,span,size){let s=0;const q=[-.30,-.15,0,.15,.30];for(const e of q){const a=clamp(t+e,span[0],span[1]),b=clamp(a+.08,span[0],span[1]),c=Math.max(span[0],b-.08),P=plainAt(a),A=plainAt(b)[pre+'root'].t,B=plainAt(c)[pre+'root'].t,v=b>c?len(sub(A,B))/(b-c):0;
      const l=P[pre+'foot_l'].t,r=P[pre+'foot_r'].t,hip=P[pre+'root'].t[1]-Math.min(l[1],r[1]);
      s+=(1-soft(v,.12,.45))*(1-soft(Math.max(l[1],r[1]),.10*size,.17*size))*soft(hip,.76*size,.88*size)}return s/q.length}
  // how firmly a hand must stay where the tracks put it
  function holds(pre,side,t,P,size){let k=1-soft(ap(P[pre+'fore_'+side],[0,-.33*size,0])[1],.10,.30);const who=roots.indexOf(pre);
    for(const p of scene.props){if(p.kind==='sword'&&side==='r'&&Math.round((p.at||[])[0]||0)===who)k=1;
      if(p.kind!=='letter')continue;const mine=Math.round(p.at[0])===who&&(p.at[1]?'l':'r')===side;if(!mine)continue;
      for(const o of scene.props)if(o!==p&&o.kind==='letter'){if(Math.abs(p.t1-o.t0)<.05)k=Math.max(k,1-soft(Math.abs(t-p.t1),.12,.55));if(Math.abs(o.t1-p.t0)<.05)k=Math.max(k,1-soft(Math.abs(t-p.t0),.12,.55))}}
    return k}
  // 1 for a figure whose poses put its weight on one leg already, as those of std/software_stance.kos do: life then
  // only lets the weight drift, and does not push the hips over the other leg and stand the figure up straight
  const poised={};for(const pre of roots)poised[pre]=scene.tracks.some(tr=>tr.part===pre+'root'&&tr.axis==='z'&&tr.keys.some(k=>Math.abs(k.v)>3&&Math.abs(k.v)<15))?1:0;
  function enliven(out,f,t){
    const who=Math.round(f.at[0]),pre=roots[who],P=out,amount=f.size*soft(t,f.t0-.001,f.t0+(f.t0>0?.4:0))*(f.t1>=scene.seconds?1:1-soft(t,f.t1-.4,f.t1));if(!(amount>0))return;
    const raw={};for(const p of scene.parts)if(p.name.startsWith(pre)&&!p.name.slice(pre.length).includes('.'))raw[p.name.slice(pre.length)]=P[p.name];
    const J=n=>joints[pre+n],up=-J('fore_l')[1],size=up/.31,span=within(t),side=f.at[1]<0?-1:1,seed=who*3.7+1,g=amount*stands(pre,t,span,size),v=(n,x)=>value(pre+n,x,t,0);
    // the hips: over the leg that carries the figure, higher on that side, turned a little
    const own=poised[pre],w=side*(.78*(1-own)+.22*drift(t,seed,.55)),R=raw.root,right=[R.r[0],R.r[3],R.r[6]],fwd=[R.r[2],R.r[5],R.r[8]];
    const hipsIn=rot(0,-6*w*g,6.5*w*g);let root={r:m3(R.r,hipsIn),t:add(R.t,add(mul(right,.062*w*g*size),mul(fwd,.006*drift(t,seed+2,.8)*g*size)))};
    // the feet: the free one a little forward and out, both turned out
    const feet={};for(const s of ['l','r']){const x=s==='l'?1:-1,free=x!==side,A=raw['foot_'+s],go=free?g*(1-own):0;feet[s]={t:add(A.t,add(mul(right,x*.05*go*size),mul(fwd,.11*go*size))),r:m3(rot(0,x*(free?28:8)*g*(1-own),0),A.r)}}
    const long=-(J('shin_l')[1]+J('foot_l')[1]),hipOf=s=>ap(root,J('thigh_'+s)),carry=side>0?'l':'r';
    if(g>0){ // the leg that carries is nearly straight, and neither has to stretch
      for(let i=0;i<3;i++){const d=sub(hipOf(carry),feet[carry].t),flat=Math.hypot(d[0],d[2]),want=Math.sqrt(Math.max(0,(long*.997)**2-flat*flat));root.t=add(root.t,[0,(want-d[1])*.7*g*(1-own),0])}
      for(const s of ['l','r']){const d=sub(hipOf(s),feet[s].t),flat=Math.hypot(d[0],d[2]),most=Math.sqrt(Math.max(0,(long*.998)**2-flat*flat));if(d[1]>most)root.t=add(root.t,[0,most-d[1],0])}}
    P[pre+'root']=root;
    for(const s of ['l','r']){const top={r:m3(m3(root.r,[R.r[0],R.r[3],R.r[6],R.r[1],R.r[4],R.r[7],R.r[2],R.r[5],R.r[8]]),raw['thigh_'+s].r),t:hipOf(s)};
      const T=g>0?top:raw['thigh_'+s],mid=ap({r:T.r,t:T.t},J('shin_'+s)),turnBy=m3(T.r,(m=>[m[0],m[3],m[6],m[1],m[4],m[7],m[2],m[5],m[8]])(raw['thigh_'+s].r)),low={r:m3(turnBy,raw['shin_'+s].r),t:mid};
      if(g>0){const [a,b,e]=reach(T,low,ap(low,J('foot_'+s)),feet[s].t,-J('shin_'+s)[1],-J('foot_'+s)[1],(m=>[m[2],0,m[8]])(feet[s].r),Math.min(1,g*1.5));P[pre+'thigh_'+s]=a;P[pre+'shin_'+s]=b;P[pre+'foot_'+s]={r:feet[s].r,t:e}}}
    // the trunk and arms, each a little after the one before
    const eased=(n,x)=>{const a=v(n,x);return a+amount*(follow(pre+n,x,t,LAG[n],span)-a)},yaw=v('root','y'),wind=amount*clamp(follow(pre+'root','y',t,.05,span)-yaw,-22,22),look=amount*clamp(value(pre+'root','y',clamp(t+.14,...span),0)-yaw,-25,25);
    const whole=Object.fromEntries(Object.entries(raw).map(([n,m])=>[pre+n,m])),held={l:holds(pre,'l',t,whole,size),r:holds(pre,'r',t,whole,size)},lean=4.5*g*Math.max(held.l,held.r); // a figure leans in to what it holds out
    // a head beats time to its words: the openness of the mouth, smoothed over a third of a second
    const words=v('head','talk'),beat=words>0?words*amount*(([-.12,-.06,0,.06,.12].reduce((s,d)=>s+value(pre+'head','say',t+d,0),0)/5)-.28)*13:0;
    const q=(n,r)=>amount*drift(t,seed+n,r),chest=compose(root,{r:rot(eased('chest','x')+lean+.9*q(1,.9),eased('chest','y')+wind*.7+10*w*g+1.0*q(2,.6),eased('chest','z')-10.5*w*g+.6*q(3,.7)),t:J('chest')});P[pre+'chest']=chest;
    P[pre+'head']=compose(chest,{r:rot(eased('head','x')+beat-lean*.7+1.6*q(4,1.1),eased('head','y')+look-wind*.7-3.5*w*g+2.6*q(5,.75),eased('head','z')+6*w*g+1.6*q(6,.65)),t:J('head')});
    for(const s of ['l','r']){const x=s==='l'?1:-1,hang=4*w*g*.7,far=x===side?0:1;
      const arm=compose(chest,{r:rot(eased('arm_'+s,'x')+1.8*q(7+x,.8)-wind*.25*x,eased('arm_'+s,'y'),eased('arm_'+s,'z')+hang+1.1*q(9+x,.6)),t:J('arm_'+s)});
      const fore=compose(arm,{r:rot(eased('fore_'+s,'x')-(2+4*far)*g+2.4*q(11+x,.9),eased('fore_'+s,'y'),eased('fore_'+s,'z')),t:J('fore_'+s)});
      const k=held[s],wrist=[0,-.33*size,0];
      if(k>0){const now=ap(fore,wrist),goal=lerp(now,ap(raw['fore_'+s],wrist),k),[a,b]=reach(arm,fore,now,goal,up,.33*size,mul(fwd,-1));P[pre+'arm_'+s]=a;P[pre+'fore_'+s]=b}
      else{P[pre+'arm_'+s]=arm;P[pre+'fore_'+s]=fore}}
  }
  // ---- power
  const inv=m=>[m[0],m[3],m[6],m[1],m[4],m[7],m[2],m[5],m[8]],bell=(q,w)=>Math.exp(-q*q/(2*w*w));
  // how fast the end of the blade goes at time t, in the tracks alone, from 0 (still) to 1 (a full cut)
  const quick=new Map();function speed(pre,t,span,size){const k=pre+Math.round(t*1e4)+'|'+span[0];if(quick.has(k))return quick.get(k);
    const tip=q=>{const F=plainAt(q)[pre+'fore_r'],a=(11.53+value(pre+'fore_r','wrist',q,0))*D;return ap(F,[0,-.33*size-Math.sin(a),Math.cos(a)])},a=clamp(t-.02,...span),b=clamp(t+.02,...span),v=b>a?soft(len(sub(tip(b),tip(a)))/(b-a),4,13):0;
    if(quick.size>4000)quick.clear();quick.set(k,v);return v}
  // the middle of f around time t, over about w seconds each way. It is read on a fixed grid, fine enough that no
  // spike falls between two readings, so it changes smoothly from one frame to the next
  const GRID=1/60,about=(f,t,w)=>{let s=0,n=0;for(let i=Math.ceil((t-3*w)/GRID);i*GRID<=t+3*w;i++){const k=bell(i*GRID-t,w);s+=k*f(i*GRID);n+=k}return s/n};
  // 1 while the figure is on its feet, 0 in the air, falling or down
  function footed(pre,t,span,size){return about(e=>{const q=clamp(e,...span),P=plainAt(q),R=P[pre+'root'],low=Math.min(P[pre+'foot_l'].t[1],P[pre+'foot_r'].t[1]);
    return soft(R.r[4],.80,.96)*(1-soft(low,.10*size,.20*size))*soft(R.t[1],.60*size,.80*size)},t,.10)}
  function empower(P,f,t){
    const who=Math.round(f.at[0]),pre=roots[who],span=within(t),amount=f.size*soft(t,f.t0-.001,f.t0+(f.t0>0?.4:0))*(f.t1>=scene.seconds?1:1-soft(t,f.t1-.4,f.t1));if(!(amount>0))return;
    const J=n=>joints[pre+n],up=-J('fore_l')[1],size=up/.31,G=amount*footed(pre,t,span,size);
    const hit=amount*Math.min(1,1.25*about(e=>speed(pre,clamp(e,...span),span,size),t-.03,SURGE)),coil=amount*Math.min(1,1.25*about(e=>speed(pre,clamp(e,...span),span,size),t+.34,SURGE))*(1-Math.min(1,hit));
    const raw={};for(const p of scene.parts)if(p.name.startsWith(pre)&&!p.name.slice(pre.length).includes('.'))raw[p.name.slice(pre.length)]=P[pre+p.name.slice(pre.length)];
    const R=raw.root,yaw=value(pre+'root','y',t,0),face=rot(0,yaw,0),fwd=[face[2],0,face[8]],right=[face[0],0,face[6]];
    // where the feet stand: the same shift all through a fight, so a foot that was planted still is
    const feet={};for(const s of ['l','r']){const back=s==='r',A=raw['foot_'+s],go=add(mul(fwd,(back?-.15:.09)*size*G),mul(right,(back?-.06:.03)*size*G)),toe=back?-52:6;
      const flat=G*(1-soft(A.t[1],.10*size,.24*size))*(back?1-.65*hit:1),was=norm([A.r[2],A.r[5],A.r[8]]),out=rot(0,toe*G,0),level=m3(out,face);
      // the sole comes down flat from wherever the tracks tipped it
      const tipped=m3(rot(0,toe*G,0),A.r),dir=norm(lerp([tipped[2],tipped[5],tipped[8]],[level[2],level[5],level[8]],flat)),x0=norm(lerp([tipped[0],tipped[3],tipped[6]],[level[0],level[3],level[6]],flat)),y=norm(cross(dir,x0)),x=cross(y,dir);
      const h=lerp([0,A.t[1],0],[0,Math.min(A.t[1],SOLE*size),0],flat)[1];feet[s]={t:[A.t[0]+go[0],h,A.t[2]+go[2]],r:[x[0],y[0],dir[0],x[1],y[1],dir[1],x[2],y[2],dir[2]]}}
    // the hips: low, side-on, and thrown into the cut
    const high=soft(R.t[1],.70*size,.90*size),drop=(.105*high+.05*hit+.03*coil)*G*size,turnTo=(-24+20*hit-8*coil)*G,push=(.03+.13*hit-.09*coil)*G*size;
    const root={r:m3(rot(0,turnTo,0),R.r),t:add(R.t,add(mul(fwd,push-.02*size*G),[0,-drop,0]))},hipOf=s=>ap(root,J('thigh_'+s)),long=-(J('shin_l')[1]+J('foot_l')[1]);
    for(let i=0;i<2;i++)for(const s of ['l','r']){const d=sub(hipOf(s),feet[s].t),side=Math.hypot(d[0],d[2]),most=Math.sqrt(Math.max(0,(long*.992)**2-side*side));if(d[1]>most&&G>0)root.t=add(root.t,[0,(most-d[1])*Math.min(1,G*1.6),0])}
    P[pre+'root']=root;
    for(const s of ['l','r']){const T={r:m3(m3(root.r,inv(R.r)),raw['thigh_'+s].r),t:hipOf(s)},low={r:m3(m3(T.r,inv(raw['thigh_'+s].r)),raw['shin_'+s].r),t:ap(T,J('shin_'+s))};
      const F=feet[s].r,knee=norm([F[2],.0,F[8]]),[a,b,e]=reach(T,low,ap(low,J('foot_'+s)),lerp(raw['foot_'+s].t,feet[s].t,1),-J('shin_'+s)[1],-J('foot_'+s)[1],knee,Math.min(1,G*1.3));P[pre+'thigh_'+s]=a;P[pre+'shin_'+s]=b;P[pre+'foot_'+s]={r:F,t:e}}
    // the trunk keeps its own turn in the world and leans along the blade's way; the face stays on the other fighter
    const lean=(5+13*hit-11*coil)*G,side=(5*hit-6*coil-3)*G,more=(12*hit-16*coil-4)*G,about3=m3(face,m3(rot(lean,more,side),inv(face)));
    const chest={r:m3(about3,raw.chest.r),t:ap(root,J('chest'))};P[pre+'chest']=chest;
    const nod=m3(face,m3(rot(-lean*.75,-more*.8,-side*.6),inv(face)));P[pre+'head']={r:m3(nod,m3(about3,raw.head.r)),t:ap(chest,J('head'))};
    for(const s of ['l','r']){const x=s==='l'?1:-1,w=raw['arm_'+s].r,k=G*(s==='l'?1:0),swing=m3(face,m3(rot((34*hit-30*coil-14)*k,0,(12+10*hit)*k*x),inv(face)));
      const arm={r:m3(swing,m3(about3,w)),t:ap(chest,J('arm_'+s))},fore={r:m3(m3(m3(arm.r,inv(w)),raw['fore_'+s].r),rot(-(14-10*hit)*k,0,0)),t:ap(arm,J('fore_'+s))};
      if(s==='l'){P[pre+'arm_l']=arm;P[pre+'fore_l']=fore;continue}
      const wrist=[0,-.33*size,0],sunk=sub(arm.t,raw.arm_r.t),goal=add(ap(raw.fore_r,wrist),add([0,sunk[1]*.92,0],mul(fwd,.7*dot(sunk,fwd)))),[a,b]=reach(arm,fore,ap(fore,wrist),goal,up,.33*size,mul(fwd,-1));P[pre+'arm_r']=a;
P[pre+'fore_r']=b}
  }
  const done=new Map();
  return t=>{const k=Math.round(t*1e5);if(done.has(k))return {...done.get(k)};const out={...plainAt(t)};for(const f of lives)if(t>=f.t0-1e-6&&t<=f.t1+1e-6)enliven(out,f,t);for(const f of powers)if(t>=f.t0-1e-6&&t<=f.t1+1e-6)empower(out,f,t);if(done.size>200)done.clear();done.set(k,out);return {...out}};
}
(typeof window!=='undefined'?window:globalThis).KosikaLife={make,reach,DELAY};
})();
