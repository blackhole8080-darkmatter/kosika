// Kosika's film figure: the body, head, hair and drawn face the film styles use.
//
// It is built for flat, hard-edged light. A cel tone shows every small lump, so the forms are few
// and planned: a rib cage, a waist, shoulders that slope off the neck, limbs that swell and taper,
// and hair in thin blades that each come to a point. The face is almost smooth, its light is taken from a
// simple egg, and what a viewer reads (lids, iris, brows, mouth) is drawn on it.
//
//   KosikaFigure.shapes(P, look, warrior)   round cones for software/sculpt.js to blend and bind
//   KosikaFigure.loftAt(form, x, y, z)      distance to a form cut from measured sections
//   KosikaFigure.head(x, y, z, look)        distance and material in the head's own frame
//   KosikaFigure.strands(look)              the hair: blades that grow from the scalp, as triangles
//   KosikaFigure.face(dials)                the drawn features: filled strips and ink lines
//   KosikaFigure.feelOf(smile, brow, open)  what the dials add up to: anger, grief, fear, shock, joy
//
// Materials are the sculpt's: 1 skin, 2 cloth, 3 trousers, 4 metal, 5 hair, 6 coat, 7 shirt, 8 shoes.
(function(){
const ap=(m,p)=>[m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]];
const TAU=Math.PI*2,SIZE=.98; // the head, a little under life: the figure stands seven and a half heads high

// ---- the hand
// Five digits of two joints each, on the forearm's own axes: fingers hang down (-y), the palm faces
// the body (-x on the left), the index finger is in front (+z) and the thumb before it. Digits run
// little finger, ring, middle, index, thumb.
const DIGITS=[{at:[.008,-.300,-.0345],fan:-13,l:[.034,.032],r:[.0104,.0082]},{at:[.011,-.309,-.0120],fan:-4.5,l:[.041,.039],r:[.0112,.0088]},{at:[.012,-.312,.0110],fan:3,l:[.045,.041],r:[.0116,.0090]},{at:[.010,-.306,.0335],fan:11,l:[.041,.038],r:[.0114,.0088]},
  {at:[-.002,-.252,.026],l:[.040,.034],r:[.0142,.0104],open:[[-.22,-.70,.68],[-.20,-.86,.46]],shut:[[-.62,-.72,.30],[-.38,-.62,-.68]]}];
const unitOf=v=>{const l=Math.hypot(...v)||1;return v.map(q=>q/l)},mul=(A,B)=>{const o=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)o.push(A[i*3]*B[j]+A[i*3+1]*B[3+j]+A[i*3+2]*B[6+j]);return o};
const rx=d=>{const a=d*TAU/360,c=Math.cos(a),n=Math.sin(a);return [1,0,0,0,c,-n,0,n,c]},rz=d=>{const a=d*TAU/360,c=Math.cos(a),n=Math.sin(a);return [c,-n,0,n,c,0,0,0,1]};
// the turn that brings a digit hanging down to the way d points, by the shortest path
const aim=d=>{const [x,y,z]=unitOf(d),c=-y,k=1/(1+c+1e-9),u=[-z,0,x];return [c+u[0]*u[0]*k,-u[2],u[0]*u[2]*k,u[2],c,-u[0],u[0]*u[2]*k,u[0],c+u[2]*u[2]*k]};
const blendTo=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
// Where each digit's two joints are for a hand from -1 (flat, fingers spread) through 0 (at rest) to 1 (a fist),
// with the index finger straightened by `point`, and the others by `more`: [middle, ring, little, thumb held up,
// the hand bent at the wrist toward its palm, the hand tilted toward the thumb]. Frames on the forearm's axes: [joint, middle joint] a digit.
const NONE=[0,0,0,0,0,0],WRIST=[0,-.240,0];
function digits(side,hand,point,more=NONE){const x=side==='l'?1:-1,shut=Math.max(0,hand),flat=Math.max(0,-hand),out=[],straight=[more[2],more[1],more[0],point];
  DIGITS.forEach((d,i)=>{let r1,r2;const at=[d.at[0]*x,d.at[1],d.at[2]];
    if(i<4){const p=straight[i],rest=[30,25,20,14][i],bend=[34,31,27,22][i],a=(rest*(1-flat)-4*flat+(82-rest)*shut)*(1-p)+2*p,b=(bend*(1-flat)+3*flat+(104-bend)*shut)*(1-p)+6*p,f=d.fan*(.35+.75*flat-.35*shut)*(1-p*.8)+(i>1?p*Math.min(point,more[0])*(i===3?9:-7):0); // two raised together stand apart
      r1=mul(rz(-x*a),rx(-f));r2=mul(r1,rz(-x*b))}
    else{const w=blendTo([-.40,-.80,.45],hand<0?d.open[0]:d.shut[0],Math.abs(hand)),v=blendTo([-.42,-.88,.22],hand<0?d.open[1]:d.shut[1],Math.abs(hand)),up=more[3];if(up>0){w.splice(0,3,...blendTo(w,[-.10,.02,1],up));v.splice(0,3,...blendTo(v,[.04,.26,.96],up))}r1=aim([w[0]*x,w[1],w[2]]);r2=aim([v[0]*x,v[1],v[2]])}
    const mid=ap({r:r1,t:at},[0,-d.l[0],0]);out.push([{r:r1,t:at},{r:r2,t:mid}])});
  return out}
// the open hand the mesh is cut from: wide apart, so no two fingers join
function splayed(side){const x=side==='l'?1:-1;return DIGITS.map((d,i)=>{const at=[d.at[0]*x,d.at[1],d.at[2]],r=i<4?rx(-d.fan):aim([d.open[0][0]*x,d.open[0][1],d.open[0][2]]);return [{r,t:at},{r,t:ap({r,t:at},[0,-d.l[0],0])}]})}
const PALM=x=>[[[0,-.205,0],[0,-.250,.001],.0245,.0235],[[.004*x,-.250,-.013],[.008*x,-.298,-.027],.0195,.0140],[[.004*x,-.250,.004],[.011*x,-.304,-.002],.0190,.0150],[[.003*x,-.250,.015],[.009*x,-.300,.026],.0190,.0145]];
function handForm(side){const x=side==='l'?1:-1,o=PALM(x).map(q=>[...q,16]),J=splayed(side);
  o.push([[-.002*x,-.246,.012],[-.006*x,-.268,.030],.0180,.0140,12]); // the ball of the thumb
  DIGITS.forEach((d,i)=>{const [a,b]=J[i],m=(d.r[0]+d.r[1])/2;o.push([ap(a,[0,.004,0]),b.t,d.r[0],m,5],[b.t,ap(b,[0,-d.l[1],0]),m*1.05,d.r[1],4])});return o}
// which joints a point of the open hand follows: [joint, joint, share of the first]
const near_=(p,a,b)=>{const d=b.map((v,i)=>v-a[i]),q=p.map((v,i)=>v-a[i]),l=d[0]*d[0]+d[1]*d[1]+d[2]*d[2],t=Math.max(0,Math.min(1,(q[0]*d[0]+q[1]*d[1]+q[2]*d[2])/l));return Math.hypot(...q.map((v,i)=>v-d[i]*t))};
function handSkin(side,p){const x=side==='l'?1:-1,J=splayed(side),fore='fore_'+side;let best=1e9,k=-1;
  for(const q of PALM(x))best=Math.min(best,near_(p,q[0],q[1])-Math.min(q[2],q[3]));
  DIGITS.forEach((d,i)=>{const e=near_(p,J[i][0].t,ap(J[i][1],[0,-d.l[1],0]))-d.r[0]*.9;if(e<best){best=e;k=i}});
  const wrist=(()=>{const u=Math.max(0,Math.min(1,(-.222-p[1])/.036));return u*u*(3-2*u)})(),palm='palm_'+side;
  if(k<0){for(let i=0;i<4;i++){const v=J[i][0];if(p[1]<v.t[1]+.004&&Math.abs(p[2]-v.t[2])<.0115){k=i;break}}if(k<0)return [palm,fore,wrist]}
  const d=DIGITS[k],r=J[k][0].r,q=p.map((v,i)=>v-J[k][0].t[i]),s=-(r[1]*q[0]+r[4]*q[1]+r[7]*q[2]),a='f'+side+k,step=(v,e,w)=>{const u=Math.max(0,Math.min(1,(v-e+w)/(2*w)));return u*u*(3-2*u)};
  return s<d.l[0]*.5?[a+'a',palm,step(s,0,.010)]:[a+'b',a+'a',step(s,d.l[0],.009)]}
const HANDS=['l','r'].flatMap(s=>['palm_'+s,...DIGITS.flatMap((_,i)=>['f'+s+i+'a','f'+s+i+'b'])]);
// adds the joints of both hands to a pose; `how` gives {l:[hand,point,more], r:[...]}, or nothing for the open hand
function hands(P,how){for(const s of ['l','r']){const F=P['fore_'+s],J=how?digits(s,...how[s]):splayed(s),more=how&&how[s][2]||NONE,x=s==='l'?1:-1,w=mul(rz(-x*more[4]*62),rx(-more[5]*28)),off=ap({r:w,t:[0,0,0]},WRIST),W={r:mul(F.r,w),t:ap(F,WRIST.map((v,i)=>v-off[i]))};P['palm_'+s]=W; // the hand turns about its wrist
    J.forEach((d,i)=>d.forEach((m,j)=>{P['f'+s+i+'ab'[j]]={r:mul(W.r,m.r),t:ap(W,m.t)}}))}return P}
// What a hand does when no track says: a hand on a hilt is shut; a bent, guarding arm makes a fist; an arm thrown
// out opens the fingers; a hanging one is at rest.
function handOf(P,s,holds){if(holds)return [1,0];const A=P['arm_'+s].r,F=P['fore_'+s].r,C=P.chest.r,dot=(M,N)=>M[1]*N[1]+M[4]*N[4]+M[7]*N[7],soft=(v,a,b)=>{const u=Math.max(0,Math.min(1,(v-a)/(b-a)));return u*u*(3-2*u)};
  const bent=1-dot(A,F),out=1-dot(C,F);return [Math.max(-1,Math.min(1,soft(bent,.45,1.0)-soft(out,.35,.95)*(1-soft(bent,.25,.8)))),0]}

// ---- the cloth
// Where a point of cloth lies on its garment, so trims, patterns and folds can be painted on it and move with it:
// [metres round, metres from the trimmed edge, garment]. Garments: 1 the skirt, 2 the coat's front, 3 a sleeve,
// 4 trousers, 5 the sash's tails, 6 boots, 7 the coat's back (there: across, and up from the middle of the crest).
const LAPEL=[[.044,.505],[.030,.44],[-.010,.34],[-.060,.20],[-.090,.07]];
function clothAt(P,mat,pool,part,p,look){
  const at=n=>{const m=P[n],d=p.map((v,i)=>v-m.t[i]);return [0,1,2].map(i=>m.r[i]*d[0]+m.r[3+i]*d[1]+m.r[6+i]*d[2])};
  if(look&&look.wear)return window.KosikaWardrobe.at(at,look.wear,mat,pool,part); // modern clothes have their own seams
  if(pool===2){const q=at('root'),h=at(q[0]>0?'thigh_l':'thigh_r'),a=Math.atan2(q[0],q[2]),i=Math.max(0,Math.min(8,(Math.abs(a)/Math.PI-.16)/.84*8));return [a*.16,h[1]+(look&&look.robe?.375:.170)+.050*i/8+.020,1]}
  if(pool===1){const q=at('root');return [q[0]-.11,q[1]+.20,5]}
  if(mat===6&&/^(chest|root)$/.test(part)){const q=at('chest');if(q[2]<-.01)return [q[0],q[1]-.27,7];
    let best=9,u=0,run=0,side=1;for(let i=1;i<LAPEL.length;i++){const a=LAPEL[i-1],b=LAPEL[i],d=[b[0]-a[0],b[1]-a[1]],l=Math.hypot(...d),e=[q[0]-a[0],q[1]-a[1]],t=Math.max(i===1?-9:0,Math.min(i===LAPEL.length-1?9:1,(e[0]*d[0]+e[1]*d[1])/(l*l))),k=Math.hypot(e[0]-d[0]*t,e[1]-d[1]*t);if(k<best){best=k;u=run+t*l;side=d[0]*e[1]-d[1]*e[0]>0?1:-1}run+=l}
    return [u,best*side,2]}
  if(mat===6&&/^(arm|fore)_/.test(part)){const q=at('arm_'+part.slice(-1));return [Math.atan2(q[0],q[2])*.05,q[1]+.31,3]}
  if(mat===3){const s=part.slice(-1),q=at((/_[lr]$/.test(part)?'thigh_'+s:'root'));return [Math.atan2(q[0]*(s==='r'?-1:1),q[2])*.06,q[1]+.45,4]}
  if(mat===8&&/^shin_/.test(part)){const q=at(part);return [Math.atan2(q[0],q[2])*.05,-.172-q[1],6]}
  return [0,9,0]}

// ---- forms cut from measured sections
// A trunk, a limb or a face is not a tube: it is wider at one height and deeper at another, and its front and its
// back do not match. So each is given as sections up its own axis, [y, across, forward, half width, depth in front,
// depth behind], with a smooth line drawn through them. `n` is how square a section is: 2 is an ellipse.
function loft(keys,n=2){const K=[...keys].sort((a,b)=>a[0]-b[0]),y0=K[0][0],y1=K[K.length-1][0],N=96,T=new Float32Array((N+2)*5);
  for(let i=0;i<=N+1;i++){const y=y0+(y1-y0)*Math.min(1,i/N);let k=0;while(k<K.length-2&&y>K[k+1][0])k++;
    const a=K[Math.max(0,k-1)],b=K[k],c=K[k+1],d=K[Math.min(K.length-1,k+2)],h=c[0]-b[0],u=(y-b[0])/h;
    for(let q=0;q<5;q++){const m0=(c[q+1]-a[q+1])/((c[0]-a[0])||1)*h,m1=(d[q+1]-b[q+1])/((d[0]-b[0])||1)*h;
      T[i*5+q]=b[q+1]*(1+2*u)*(1-u)*(1-u)+m0*u*(1-u)*(1-u)+c[q+1]*u*u*(3-2*u)+m1*u*u*(u-1)}}
  return {y0,y1,N,T,n}}
const SEC=[0,0,0,0,0];
function section(L,y){const v=Math.max(0,Math.min(1,(y-L.y0)/(L.y1-L.y0)))*L.N,i=Math.floor(v),u=v-i,o=i*5;for(let q=0;q<5;q++)SEC[q]=L.T[o+q]+(L.T[o+5+q]-L.T[o+q])*u;return SEC}
// `most`: a point sure to be farther than this is not worked out, and answers 1e9
function loftAt(L,x,y,z,most=1e9){const q=section(L,y),X=Math.abs(x-q[0]),Z=z-q[1],rz=Z>0?q[3]:q[4],a=X/q[2],b=Math.abs(Z)/rz,n=L.n;
  if((Math.max(a,b)-1)*Math.min(q[2],rz)>most+1e-6)return 1e9;
  let d;if(n===2){const f=Math.hypot(a,b);d=f<.05?-Math.min(q[2],rz):f*(f-1)/Math.hypot(a/q[2],b/rz)}
  else{const f=Math.pow(Math.pow(a,n)+Math.pow(b,n),1/n);d=f<.05?-Math.min(q[2],rz):(f-1)/(Math.pow(f,1-n)*Math.hypot(Math.pow(a,n-1)/q[2],Math.pow(b,n-1)/rz))}
  const e=y<L.y0?L.y0-y:y>L.y1?y-L.y1:0;return e?(d>0?Math.hypot(d,e):Math.max(d,-.02)+e):d}
// how far forward (or, with side -1, back) a form's surface is at a place on it
function depth(L,x,y,side=1){const q=section(L,y),n=L.n,a=Math.min(.985,Math.abs(x-q[0])/q[2]);return q[1]+side*(side>0?q[3]:q[4])*Math.pow(1-Math.pow(a,n),1/n)}

// The build, in metres on a figure 1.8 m tall: seven and a half heads high, the shoulders about twice the waist. The side view is a
// long S: the ribs lean back over the hips, the waist comes forward, the seat and the calves sit behind the line.
const MAN={trunk:[[-.06,0,.006,.134,.086,.088],[.03,0,.013,.122,.083,.073],[.07,0,.013,.121,.085,.073],[.12,0,.010,.130,.094,.081],[.20,0,.003,.153,.110,.101],[.28,0,-.004,.165,.119,.117],[.35,0,-.010,.162,.109,.117],[.405,0,-.016,.136,.086,.100],[.45,0,-.018,.098,.060,.076],[.49,0,-.017,.058,.046,.054]],
  hips:[[-.11,0,-.010,.088,.058,.086],[-.06,0,-.008,.140,.080,.111],[-.01,0,-.002,.146,.088,.108],[.05,0,.006,.137,.087,.090],[.10,0,.012,.127,.084,.076],[.16,0,.013,.122,.083,.073]],
  arm:[[.044,-.040,-.006,.020,.024,.026],[.022,-.030,-.004,.037,.040,.043],[-.020,-.013,-.001,.0485,.053,.054],[-.070,-.004,.001,.0495,.055,.053],[-.115,-.002,.004,.0415,.050,.046],[-.155,-.002,.005,.0385,.048,.044],[-.205,-.002,.004,.0380,.046,.045],[-.255,0,.002,.0350,.038,.040],[-.315,.001,-.002,.0345,.032,.038]],
  fore:[[.02,0,-.002,.034,.032,.036],[-.030,.004,.001,.0410,.038,.037],[-.070,.006,.003,.0425,.040,.037],[-.125,.003,.002,.0355,.036,.032],[-.180,.001,.001,.0275,.031,.028],[-.225,0,0,.0230,.028,.026]],
  thigh:[[.05,.004,.004,.064,.070,.082],[0,.012,.006,.083,.088,.092],[-.08,.014,.010,.086,.094,.084],[-.17,.011,.012,.078,.089,.073],[-.27,.005,.010,.064,.075,.062],[-.36,.000,.006,.052,.059,.053],[-.42,-.002,.006,.048,.053,.048],[-.47,-.001,.004,.047,.050,.045]],
  shin:[[.02,-.001,.004,.047,.048,.045],[-.035,0,.002,.0440,.044,.050],[-.095,.005,-.003,.0520,.040,.064],[-.15,.005,-.004,.0510,.037,.063],[-.22,.002,-.002,.0415,.035,.049],[-.30,0,-.001,.0325,.032,.037],[-.39,0,-.002,.0290,.030,.032],[-.44,0,-.004,.0310,.032,.036]]};
const HER={trunk:[[-.06,0,.006,.128,.078,.088],[.03,0,.015,.103,.071,.064],[.07,0,.015,.100,.071,.063],[.12,0,.012,.107,.077,.068],[.19,0,.004,.123,.088,.082],[.27,0,-.004,.130,.092,.094],[.35,0,-.011,.128,.084,.094],[.405,0,-.016,.110,.069,.083],[.45,0,-.018,.082,.050,.065],[.49,0,-.017,.048,.040,.046]],
  hips:[[-.11,0,-.012,.090,.058,.092],[-.06,0,-.010,.145,.080,.114],[-.01,0,-.004,.145,.082,.108],[.05,0,.006,.126,.078,.085],[.10,0,.014,.110,.073,.068],[.16,0,.015,.101,.071,.063]],
  arm:MAN.arm.map(([y,x,z,a,f,b])=>[y,x-.024*Math.max(0,1+y/.18),z,a*.76,f*.74,b*.74]),fore:MAN.fore.map(([y,x,z,a,f,b])=>{const k=.80+.04*Math.max(0,Math.min(1,(-y-.12)/.1));return [y,x,z,a*k,f*k,b*k]}),
  thigh:MAN.thigh.map(([y,x,z,a,f,b])=>[y,x*.4-.003,z,a*(.95+.05*y),f*.97,b*1.0]),shin:MAN.shin.map(([y,x,z,a,f,b])=>[y,x,z,a*(y<-.38?.90:.88),f*(y<-.38?.92:.91),b*(y<-.38?.92:.91)])};
const widen=(keys,k,ease=0,flip=1)=>keys.map(q=>[q[0],q[1]*flip,q[2],q[3]*k+ease,q[4]*k+ease,q[5]*k+ease]);
const BUILT=new Map(); // the same few builds serve every frame
function build(look){const b=look.bulk||0,her=!!look.woman,k=her+':'+b;if(BUILT.has(k))return BUILT.get(k);
  const M=her?HER:MAN,g=1+.075*b,h=1+.15*b,L={g,h};
  L.trunk=loft(M.trunk.map(q=>{const w=1+.075*b+(b>0?.03*Math.max(0,Math.min(1,(q[0]-.1)/.2)):0);return [q[0],q[1],q[2],q[3]*w,q[4]*w,q[5]*w]}),2.35);L.hips=loft(widen(M.hips,g),2.2);
  for(const [s,x] of [['l',1],['r',-1]])for(const [n,e] of [['bare',0],['cloth',.0055]]){const o={};
    o.arm=loft(widen(M.arm,h,e,x));o.fore=loft(widen(M.fore,h,e,x));o.thigh=loft(widen(M.thigh,g,e,x));o.shin=loft(widen(M.shin,g,e*.7,x));L[n+s]=o}
  L.guard=loft(widen(M.arm,h,.0135));
  BUILT.set(k,L);return L}

// How far in from the rig's own shoulder joints a film figure's shoulders sit, in metres each side. The rig stands
// its arms .47 apart, wide for a person; the hands must stay exactly where a scene put them.
const inset=look=>{const b=look.bulk||0;return (look.woman?.036:.032)-.020*Math.max(0,b)+.004*Math.max(0,-b)};
// Moves both shoulders in on a figure's places (without the figure's name in front). The elbows and hands do not move: the upper arm turns to
// meet its elbow and is drawn out to reach it. In the rest pose (`rest`) the whole arm comes in instead, at its own length.
function settle(P,look,rest){const C=P.chest,d=inset(look),out={...P};
  for(const [s,x] of [['l',1],['r',-1]]){const A=P['arm_'+s],F=P['fore_'+s];if(!A||!F||!C)continue;
    const v=[-x*d*C.r[0],-x*d*C.r[3],-x*d*C.r[6]],t=A.t.map((q,i)=>q+v[i]);
    if(rest){out['arm_'+s]={r:A.r,t};out['fore_'+s]={r:F.r,t:F.t.map((q,i)=>q+v[i])};continue}
    const a=F.t.map((q,i)=>q-A.t[i]),b=F.t.map((q,i)=>q-t[i]),la=Math.hypot(...a),lb=Math.hypot(...b),u=a.map(q=>q/la),w=b.map(q=>q/lb),k=u[0]*w[0]+u[1]*w[1]+u[2]*w[2];
    // the smallest turn that takes the old arm's line to the new one, then the length along the arm (its own y)
    const c=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]],e=1/(1+Math.max(-.99,k)),r=new Array(9),K=lb/la;
    const T=[k+c[0]*c[0]*e,c[0]*c[1]*e-c[2],c[0]*c[2]*e+c[1],c[1]*c[0]*e+c[2],k+c[1]*c[1]*e,c[1]*c[2]*e-c[0],c[2]*c[0]*e-c[1],c[2]*c[1]*e+c[0],k+c[2]*c[2]*e];
    for(let i=0;i<3;i++)for(let j=0;j<3;j++)r[i*3+j]=(T[i*3]*A.r[j]+T[i*3+1]*A.r[3+j]+T[i*3+2]*A.r[6+j])*(j===1?K:1);
    out['arm_'+s]={r,t}}
  return out}

// Each shape: [material, from, to, radius, radius, blend, squash, free, form]. Blend is in thousandths of a
// metre when over 2. Squash [across, deep] flattens a round form. Free says what is meshed by itself: 1 the sash's
// tails, 2 the coat's skirt, 3 and 4 the hands. A form is a loft on one part's axes, in place of the cone.
function shapes(P,look,war){
  const S=[],R=P.root,C=P.chest,b=look.bulk||0,her=look.woman?1:0,B=build(look),g=B.g,h=B.h;
  const add=(m,part,a,part2,c,ra,rb,k=24,sq,free)=>S.push([m,ap(part,a),ap(part2,c),ra,rb,k,sq,free]);
  const form=(m,part,L,k=24,y0=L.y0,y1=L.y1)=>{let r=0;for(let i=0;i<=L.N;i+=4)r=Math.max(r,Math.abs(L.T[i*5])+L.T[i*5+2],Math.abs(L.T[i*5+1])+Math.max(L.T[i*5+3],L.T[i*5+4]));S.push([m,ap(part,[0,y0,0]),ap(part,[0,y1,0]),r,r,k,null,0,{L,m:part,y0,y1}])};
  const ring=(m,part,y,rx,rz,r,n=14,tilt=0,k=4,cz=0)=>{for(let i=0;i<n;i++){const q=j=>{const a=j/n*TAU;return [Math.sin(a)*rx,y+tilt*Math.cos(a),cz+Math.cos(a)*rz]};add(m,part,q(i),part,q(i+1),r,r,k)}};
  // a band laid on the trunk along points [x, y], in front (1) or behind (-1), `out` proud of it
  const band=(m,pts,side,out,r,k=4)=>{const q=pts.map(([x,y])=>[x,y,depth(B.trunk,x,y,side)+side*out]);for(let i=1;i<q.length;i++)add(m,C,q[i-1],C,q[i],r,r,k)};
  if(look.wear&&!war){const cut=(m,part,a,part2,c,ra,rb)=>S.push([m,ap(part,a),ap(part2,c),ra,rb,6,null,0,null,true]);
    window.KosikaWardrobe.shapes({inset:inset(look),P,B,g,h,her,bulk:b,add,form,ring,cut,depth,section,hand:handForm},look.wear);return S}
  const top=war?1:6,front=(x,y)=>depth(B.trunk,x,y,1),back=(x,y)=>depth(B.trunk,x,y,-1);
  form(top,C,B.trunk,30,war?.012:B.trunk.y0);form(war?3:6,R,B.hips,26,B.hips.y0,war?.108:B.hips.y1);if(war)form(1,R,B.hips,20,.106,B.hips.y1);
  if(her)for(const x of [1,-1])add(top,C,[.058*x,.292,front(.058,.292)-.040],C,[.066*x,.312,front(.066,.312)-.046],.053,.044,26);
  for(const [s,x] of [['l',1],['r',-1]]){const A=P['arm_'+s],F=P['fore_'+s],H=P['thigh_'+s],N=P['shin_'+s],O=P['foot_'+s],D=B[(war?'bare':'cloth')+s],sh=(her?.026:0)+inset(look);
    // from the neck down to the point of the shoulder, and the wall of the armpit in front and behind
    add(top,C,[.030*x,.496,-.026],C,[(.172-sh)*x,.432,-.016],.029*g*(her?.82:1),.031*g*(her?.86:1),26);
    add(top,C,[(.120-sh*.4)*x,.375,.020],C,[(.194-sh)*x,.410,.005],.048*g*(her?.88:1),.037*h*(her?.84:1),22);
    add(top,C,[(.130-sh*.4)*x,.345,-.045],C,[(.194-sh)*x,.403,-.018],.045*g*(her?.88:1),.035*h*(her?.84:1),22);
    form(top,A,D.arm,war?14:20);form(top,F,D.fore,war?12:18);
    // the seat
    add(war?3:6,R,[.066*x,-.030,-.048],R,[.080*x,-.075,-.040],.066*g*(her?.93:1),.060*g*(her?.95:1),24);
    if(war){ // bare arms and chest carry their muscles, each a plane of its own
      add(1,C,[.046*x,.322,front(.046,.322)-.030],C,[.128*x,.362,front(.128,.362)-.022],.046*g,.036*g,9); // the chest
      add(1,C,[.050*x,.372,front(.050,.372)-.030],C,[.150*x,.392,.040],.034*g,.030*g,12);
      for(let i=0;i<3;i++){const y=.215-i*.056;add(1,C,[.028*x,y,front(.028,y)-.018],C,[.040*x,y-.006,front(.040,y)-.019],.0255,.0235,7)} // the belly
      add(1,C,[.092*x,.150,front(.092,.150)-.022],R,[.100*x,.125,.050*g],.030,.022,12);                                              // its side
      for(let i=0;i<3;i++)add(1,C,[.128*x,.238-i*.034,front(.128,.238-i*.034)-.010],C,[.150*x,.258-i*.034,.016],.0145,.0115,8);     // the ribs' teeth
      add(1,C,[.070*x,.372,back(.070,.372)+.020],C,[.118*x,.300,back(.118,.300)+.022],.030*g,.030*g,12);                            // shoulder blade
      add(1,C,[.036*x,.300,back(.036,.300)+.026],R,[.034*x,.130,back(.034,.03)+.024],.034*g,.022*g,12);                             // beside the spine
      add(1,C,[.018*x,.452,.034],C,[.160*x,.448,.012],.0085,.0085,10);                                                             // collarbone
      add(1,A,[.004*x,-.115,-.030],A,[.004*x,-.215,-.022],.026*h,.020*h,9);add(1,A,[0,-.135,.026],A,[0,-.225,.022],.028*h,.024*h,8); // the arm, behind and in front
      add(1,F,[.012*x,-.005,.012],F,[.010*x,-.105,.012],.026*h,.022*h,9);
    }
    // the hand is meshed by itself, open and finer than the body, and closed by its own joints
    for(const [a,c,ra,rb,k] of handForm(s))add(1,F,a,F,c,ra,rb,k,null,s==='l'?3:4);
    // forearm guards, and a cuff at each end of them
    const thin=her?.86:1;
    if(look.robe&&!war)for(const r of [.040,.046])ring(7,F,-.205-(r-.040),r*h*.96,r*h*.96,.0075,14); // a robe has a turned-back cuff and no armour
    else if(!war||(look.jewellery||[]).includes('armbands')){
      add(4,F,[.003*x,-.095,.002],F,[0,-.212,0],.0475*h*thin,.0355*h*thin,8);
      for(const [y,r] of [[-.092,.0485],[-.213,.0365]])ring(war?2:7,F,y,r*h*thin*.95,r*h*thin*.95,.0075,14);}
    if(war){ // wide trousers, gathered into the wraps below the knee
      add(3,H,[.006*x,.005,0],H,[.012*x,-.18,.008],.086*g,.086*g,30);add(3,H,[.012*x,-.18,.008],H,[.004*x,-.44,.012],.086*g,.066,30);
      add(3,N,[.004*x,-.02,.008],N,[.006*x,-.17,-.010],.066,.074,26);add(3,N,[.006*x,-.17,-.010],N,[0,-.262,-.004],.072,.045,22);
      form(7,N,B['bare'+s].shin,10,-.24,-.43);for(let i=0;i<5;i++){const q=section(B['bare'+s].shin,-.272-i*.036);ring(7,N,-.272-i*.036,q[2]+.0015,(q[3]+q[4])/2+.0015,.0050,12,.010*(i%2?1:-1),4,q[1]+(q[3]-q[4])/2)}
    }else{ // the top of the leg is the coat's own cloth, so nothing shows where the skirt parts
      const u=look.robe?6:3;form(6,H,D.thigh,24,.05,-.165);form(u,H,D.thigh,24,-.165,-.47);if(look.robe)form(3,H,D.thigh,24,-.36,-.47);
      form(3,N,D.shin,20,.02,-.25);
      // the boot: loose at the top, close at the ankle
      const bt=her?.93:1;add(8,N,[.005*x,-.150,-.014],N,[.002*x,-.250,-.010],.0605*bt,.0500*bt,16);add(8,N,[.002*x,-.250,-.010],N,[0,-.415,-.004],.0490*bt,.0405,18);ring(4,N,-.140,.0590*bt,.0640*bt,.0075,14,.014,4,-.013);
      // the coat's skirt: its panels hang from the belt and ride on the thigh
      for(let i=0;i<9;i++){const a=(.16+i/8*.84)*Math.PI,q=[Math.sin(a),Math.cos(a)],l=(look.robe?-.375:-.185)-.050*(i/8),w=section(B.hips,.03); // from beside the front opening round to the back
        add(6,R,[q[0]*(w[2]-.020)*x,.030,w[1]+q[1]*((q[1]>0?w[3]:w[4])-.018)],H,[(q[0]*(look.robe?.206:her?.184:.192)-.095)*x,l,q[1]*(look.robe?.160:.148)-(q[1]<0?.010:0)],look.robe?.036:.028,look.robe?.026:.023,40,null,2)}
    }
    // the foot: heel, arch, ball and toes, turned out a little from the ankle
    const f=war?1:8,t=war?0:.003;
    add(f,N,[0,-.405,-.004],O,[0,.004,-.012],.036+t,.036+t,18);add(f,O,[0,-.004,-.030],O,[.002*x,-.008,-.042],.030+t,.024+t,16); // heel
    add(f,O,[0,.022,.004],O,[.004*x,.000,.095],.036+t,.026+t,22);add(f,O,[.002*x,-.010,.010],O,[.012*x,-.012,.118],.027+t,.024+t,16);   // the arch and its outer edge
    add(f,O,[-.010*x,-.010,.105],O,[-.012*x,-.014,.158],.024+t,.0175+t,12);add(f,O,[.016*x,-.012,.105],O,[.014*x,-.016,.142],.021+t,.0150+t,12); // the ball, and the toes
    if(war)for(const [z,w,t] of [[.050,.034,.040],[.098,.039,.026]]){const q=[-1,-.6,0,.6,1].map(v=>[v*w+.003*x,-.018+(t+.018)*Math.pow(1-v*v*.98,.5),z]);for(let i=1;i<5;i++)add(8,O,q[i-1],O,q[i],.0062,.0062,4)} // sandal straps over the instep
  }
  if(look.satchel){ // a courier's bag on the left hip, its strap across the chest and the back
    band(8,[[-.125,.440],[-.095,.390],[-.045,.320],[.020,.230],[.074,.130],[.120,.015]],1,.004,.0125);band(8,[[-.125,.440],[-.095,.390],[-.030,.300],[.045,.170],[.100,.060],[.130,.0]],-1,.004,.0125);
    add(8,C,[-.125,.440,front(.125,.440)],C,[-.125,.440,back(.125,.440)],.0125,.0125,4);add(8,C,[.120,.015,front(.12,.015)],C,[.176*g,-.05,.022],.0125,.0125,4);add(8,C,[.130,0,back(.13,0)],C,[.176*g,-.05,-.022],.0125,.0125,4);
    for(const y of [-.105,-.150,-.190])add(8,R,[.244,y,-.066],R,[.244,y,.066],.036,.036,18); // the bag
    add(2,R,[.260,-.088,-.066],R,[.260,-.088,.066],.032,.032,10);add(2,R,[.274,-.120,-.060],R,[.274,-.120,.060],.024,.024,10); // its flap
    add(4,R,[.294,-.150,0],R,[.292,-.166,0],.012,.010,4)}
  const belly=look.robe&&b>0?.020:0;if(belly)add(top,C,[0,.095,.046],R,[0,.085,.040],.098,.096,34,[1.35*g,.86*g]); // the weight of the years, over the belt
  if(look.shawl){ // a broad shawl from the left shoulder to the right hip, front and back, with an end thrown over the shoulder
    const F=[[.150,.455],[.122,.415],[.062,.330],[-.018,.220],[-.085,.110],[-.136,.015]],K=[[.150,.455],[.128,.410],[.066,.320],[-.014,.205],[-.084,.100],[-.136,.015]];
    for(const [w,side] of [[F,1],[K,-1]])for(let j=-2;j<=2;j++){const o=([x,y])=>{const X=(x+.024*j)*g,Y=y+.019*j*(x>.12?.35:1);return [X,Y+(x>.12?.012:0),depth(B.trunk,X,Y,side)+side*(.016+(Y<.16?belly:0)+(j%2?0:.004))]};for(let i=1;i<w.length;i++)add(2,C,o(w[i-1]),C,o(w[i]),.0175,.0175,7)}
    for(let j=0;j<3;j++){const x=(.128+.026*j)*g,z=y=>front(Math.min(x,.135),y)+.020-.006*j;add(2,C,[x,.462-.006*j,.030],C,[x+.004,.300,z(.300)],.0185,.0175,7);add(2,C,[x+.004,.300,z(.300)],C,[x+.002,.085+.020*j,z(.300)-.006],.0175,.0195,7)}}
  // the neck, and the two cords that run from behind the ear to the pit of the throat
  const nk=her?.74:b<0?.88:1+.10*b;add(1,C,[0,.440,-.022],P.head,[0,.055,-.012],.052*nk,.0445*nk,18);
  for(const x of [1,-1]){add(1,C,[.012*x,.462,.030],P.head,[(her?.030:b<0?.038:.044)*x,.052,-.018],.0085,.0125*nk,14)}
  // the belt and its sash, knotted at the left hip with two tails, unless it has long ones (software/cloth.js)
  for(const [y,r,o] of [[.112,.0175,.004],[.086,.0165,.006]]){const q=section(B.hips,y);ring(2,R,y,q[2]+o-.006,(q[3]+q[4])/2+o-.006+belly*.6,r,22,0,4,q[1]+(q[3]-q[4])/2+belly*.6)}
  const wx=(her?-.014:0),wy=.036;add(2,R,[.088+wx,.066+wy,.092],R,[.106+wx,.054+wy,.086],.024,.020,6);
  if(!look.long_sash){add(2,R,[.092+wx,.05+wy,.102],R,[.118,-.09,.162],.016,.020,6,null,1);add(2,R,[.118,-.09,.162],R,[.110,-.23,.180],.020,.010,6,null,1);
  add(2,R,[.098+wx,.05+wy,.098],R,[.146,-.07,.146],.014,.017,6,null,1);add(2,R,[.146,-.07,.146],R,[.158,-.17,.160],.017,.008,6,null,1)}
  if(war){ // a shoulder belt over bare skin, front and back
    band(2,[[.128,.440],[.104,.392],[.070,.335],[.010,.250],[-.060,.150],[-.106,.05]],1,.010,.0165);band(2,[[.128,.440],[.100,.385],[.060,.310],[.000,.215],[-.066,.120],[-.106,.05]],-1,.016,.0165);
    add(2,C,[.128,.440,front(.128,.440)+.010],C,[.127,.458,-.014],.0165,.0165,4);add(2,C,[.127,.458,-.014],C,[.128,.440,back(.128,.440)-.010],.0165,.0165,4)}
  else{ // a standing collar, open at the throat, the shirt under it, and the coat's crossed edge
    const w=her?.88:1;
    for(let i=0;i<13;i++){const q=j=>{const a=.62+j/13*(TAU-1.24);return [Math.sin(a)*.064*w,.500+.022*(1-Math.cos(a))*.5,-.014+Math.cos(a)*.062*w]};add(7,C,q(i),C,q(i+1),.0125,.0125,4)}
    const o=([x,y])=>[x,y,y>.47?.042:front(x,y)+.003+(her&&y>.2&&y<.36?.018:0)],l=LAPEL.map(o),r=[[-.044,.505],[-.032,.44],[-.004,.365]].map(o);
    for(const q of [l,r])for(let i=1;i<q.length;i++)add(7,C,q[i-1],C,q[i],.0100,.0100,4);
    for(const x of [-1,0,1])add(1,C,[.020*x*w,.488,.020],C,[.004*x,.418,front(0,.418)-.004],.020,.011,10);
    if(!her&&!look.robe){ // a shoulder guard: two plates that ride on the left arm
      const A=P.arm_l;form(4,A,B.guard,4,.050,-.044);form(4,A,B.guard,3,-.050,-.098);ring(2,A,-.100,.0500*h+.008,.0540*h+.008,.0070,14)}
  }
  return S;
}

// ---- the head
const smin=(a,b,k)=>{const h=Math.max(k-Math.abs(a-b),0)/k;return Math.min(a,b)-h*h*k*.25},smax=(a,b,k)=>-smin(-a,-b,k);
const ell=(x,y,z,rx,ry,rz)=>{const k0=Math.hypot(x/rx,y/ry,z/rz),k1=Math.hypot(x/(rx*rx),y/(ry*ry),z/(rz*rz));return k0*(k0-1)/(k1||1e-9)};
function ball(x,y,z,c){ // a capsule whose radius runs from one end to the other
  const px=x-c[0],py=y-c[1],pz=z-c[2],t=Math.max(0,Math.min(1,(px*c[3]+py*c[4]+pz*c[5])*c[6]));
  return Math.hypot(px-c[3]*t,py-c[4]*t,pz-c[5]*t)-(c[7]+(c[8]-c[7])*t)}
const cap=(a,b,r1,r2)=>{const d=[b[0]-a[0],b[1]-a[1],b[2]-a[2]];return [...a,...d,1/Math.max(1e-9,d[0]*d[0]+d[1]*d[1]+d[2]*d[2]),r1,r2]};
const TAIL=[cap([.030,.200,-.110],[.056,.110,-.150],.020,.026),cap([.056,.110,-.150],[.064,.020,-.150],.026,.012)],LONG=[cap([0,.045,.052],[0,-.020,.066],.042,.036),cap([0,-.020,.066],[.004,-.088,.070],.036,.006)];
const SKULL=[0,.163,-.014,.0815,.099,.100];
// The face, as sections from the chin up: a brow, a dip at the eyes, cheekbones, lips, the dip under them, a chin.
const FACE=[[.010,.024,.068],[.020,.036,.0835],[.033,.0455,.0895],[.046,.0520,.0868],[.062,.0592,.0893],[.080,.0642,.0885],[.099,.0678,.0890],[.1175,.0702,.0880],[.135,.0732,.0915],[.155,.0755,.0930],[.185,.0740,.0850]];
// What the kit says of a face, in numbers. The same look keeps the same face.
const FACES=new WeakMap();
function faceOf(look){let f=FACES.get(look);if(f)return f;const w=look.face||{},her=look.woman?1:0,big=(look.bulk||0)>0?1:0;
  const jaw=(w.jaw==='square'?1.10:w.jaw==='narrow'?.93:w.jaw==='round'?1.04:1)*(big?1.07:1)*(her?.87:(look.bulk||0)<0?.94:1),chin=(w.jaw==='square'?1.14:w.jaw==='narrow'?.92:1)*(big?1.10:1)*(her?.80:1),high=w.cheekbones==='high'?1:0,n=w.nose;
  const t=(y,a,b)=>{const u=Math.max(0,Math.min(1,(y-a)/(b-a)));return u*u*(3-2*u)};
  f={form:loft(FACE.map(([y,r,z])=>[y,0,0,r*(1-(.070*her+.015*(big?0:1))*t(y,.05,.09)*(1-t(y,.135,.170)))*(1+(jaw-1)*(1-t(y,.040,.118)))*(1+(chin-1)*(1-t(y,.02,.055))),z-(her&&y<.04?.002:0),.058]),2.15),
    floor:her?.0195:big?.0125:.0145,rise:her?.60:big?.40:.47,bone:.0180+.0025*high-.0030*her,boneY:.101+.004*high,
    nose:cap([0,.127,.0860],[0,n==='hooked'?.0855:.0885+.0015*her,.1035+(n==='big'?.004:n==='small'?-.004:n==='hooked'?.002:0)-.0025*her],.0052,(n==='big'?.0088:.0072)-.0010*her),hump:n==='hooked'?cap([0,.112,.1005],[0,.102,.1050],.0055,.0065):null,
    wing:(n==='big'?.0098:.0084)-.0010*her,brow:w.brow==='heavy'||big?.0040:her?0:.0020,lip:her?1.10:1};
  FACES.set(look,f);return f}

// ---- one head, many people
//
// Every head is built, drawn and painted as the same one, and then drawn out into its own person: longer,
// wider, fuller in the lip. So the eyes, the paint, the beard and the hair all go with the bone under them.
// A shape is twelve numbers. unshape gives the place on the common head that a place on this one came from;
// software/styles.js has the same function (unshape in SKIN_VS), and the two must agree.
//   0 how much lower the chin, 1 how much higher the brow, 2 width, 3 jaw, 4 cheekbones, 5 temples,
//   6 chin forward, 7 nose width, 8 nose forward, 9 eyes apart, 10 mouth width, 11 lips
const SHAPES={'long face':[.0085,.004,-.045],'short face':[-.0055,-.002,.030],'wide face':[0,0,.065,.02,.02],'round face':[-.0045,0,.045,.05,.02],'heart face':[.0015,.002,0,-.13,.035,.045],
  'high forehead':[0,.009],'low forehead':[0,-.007],'firm chin':[.002,0,0,.04,0,0,.0065],'soft chin':[-.001,0,0,0,0,0,-.0060],'wide nose':[0,0,0,0,0,0,0,.34],'thin nose':[0,0,0,0,0,0,0,-.22],'long nose':[0,0,0,0,0,0,0,0,.0065],
  'wide set eyes':[0,0,0,0,0,0,0,0,0,.0032],'close set eyes':[0,0,0,0,0,0,0,0,0,-.0030],'wide mouth':[0,0,0,0,0,0,0,0,0,0,.20],'small mouth':[0,0,0,0,0,0,0,0,0,0,-.16],'full lips':[0,0,0,0,0,0,0,0,0,0,.05,.40],'thin lips':[0,0,0,0,0,0,0,0,0,0,0,-.30]};
const PLAIN=new Array(12).fill(0),FORMS=new WeakMap();
function shapeOf(look){let s=FORMS.get(look);if(s)return s;const said=(look.face||{}).shape||[];s=said.length?PLAIN.map((_,i)=>said.reduce((a,k)=>a+((SHAPES[k]||[])[i]||0),0)):PLAIN;FORMS.set(look,s);return s}
const ramp=(a,b,v)=>{const t=Math.min(1,Math.max(0,(v-a)/(b-a)));return t*t*(3-2*t)},hill=(v,w)=>Math.exp(-(v/w)*(v/w));
function unshape(x,y,z,p){const ex=Math.abs(x),low=ramp(-.018,.014,y),fr=ramp(0,.05,z);
  return [x/(1+p[2]*ramp(-.018,.030,y)+p[3]*low*(1-ramp(.040,.095,y))+p[4]*hill(y-.100,.022)*ramp(.02,.05,ex)+p[5]*hill(y-.160,.022)+fr*(p[7]*hill(y-.0865,.011)*hill(x,.016)+p[10]*hill(y-.0615,.012)*hill(x,.024)))
      -Math.sign(x)*p[9]*hill(y-.118,.020)*hill(ex-.034,.022)*ramp(0,.02,ex)*fr,
    y+p[0]*low*(1-ramp(.030,.112,y))-p[1]*ramp(.130,.200,y)-p[11]*(y-.0615)*hill(y-.0615,.012)*hill(x,.022)*fr,
    z-p[6]*low*(1-ramp(.030,.060,y))*fr-p[8]*hill(y-.090,.014)*hill(x,.012)*ramp(.06,.10,z)]}
// a point of the common head, on this one: [x, y, z] in metres from the head's joint
// (hair goes with the skull alone: locks that hang past the jaw do not follow it in)
function shaped(q,look,hair){let p=shapeOf(look);if(p===PLAIN)return q;if(hair)p=p.map((v,i)=>i===1||i===2||i===5?v:0);const a=q.map(v=>v/SIZE),w=[...a];
  for(let n=0;n<30;n++){const u=unshape(w[0],w[1],w[2],p);let e=0;for(let i=0;i<3;i++){const d=a[i]-u[i];w[i]+=d;e+=Math.abs(d)}if(e<1e-7)break}
  return w.map(v=>v*SIZE)}
// and a normal there (w is the place on this head), turned as the bone under it was
function shapedNormal(n,w,look){const p=shapeOf(look);if(p===PLAIN)return n;const c=w.map(v=>v/SIZE),h=5e-4,g=[0,1,2].map(i=>{const a=[...c],b=[...c];a[i]+=h;b[i]-=h;const A=unshape(...a,p),B=unshape(...b,p);return (n[0]*(A[0]-B[0])+n[1]*(A[1]-B[1])+n[2]*(A[2]-B[2]))/(2*h)}),l=Math.hypot(...g)||1;return g.map(v=>v/l)}

// ---- the ear
//
// Too fine for the head's grid, so it is a surface of its own: rings from the middle of the ear out to its
// rolled edge, and back behind it to the head. Across (a, forward) and up (b) in the ear's own plane.
const EAR={at:[.0800,.1095,-.0120],out:.50,back:.17,rings:15,round:44,sizes:{big:1.20,small:.84,pointed:1.06}};
// its outline at an angle, from the front (0) up over the top: broad above, narrow at the lobe
function earEdge(q,point){const c=Math.cos(q),s=Math.sin(q);return [c*(c>0?.0125:.0185)*(1-.34*ramp(0,1,-s)),s*(s>0?.0305:.0290)+point*.020*Math.max(0,s)**9]}
// how far the ear stands out of its plane there: the rolled rim, the groove, the inner fold, the bowl, the flap
// before the hole and the lobe; and with it how light or dark the place is
function earForm(a,b,r,q){const s=Math.sin(q),c=Math.cos(q),rim=ramp(-.62,-.25,s)*(1-.75*ramp(.55,1,c)*ramp(.35,-.1,s)),bowl=Math.exp(-((((a-.0010)/.0088)**2+((b+.0035)/.0120)**2)**1.6)),
    fold=hill(r-.60,.13)*ramp(-.25,.45,-c)*ramp(-.80,-.30,s)*(1-.45*ramp(.55,1,s)),groove=hill(r-.785,.075)*rim,flap=hill(a-.0095,.0036)*hill(b+.0030,.0062),lobe=hill(b+.0225,.0085)*(1-ramp(.75,1,r));
  return [.0036*hill(r-.93,.085)*rim+.0030*fold-.0012*groove-.0078*bowl+.0050*flap+.0022*lobe,.20*hill(r-.93,.07)*rim+.18*fold-.62*groove-1.05*bowl*(1-.8*flap)+.22*lobe+.25*flap]}
function ears(look){const o={pos:[],nrm:[],paint:[],tri:[]},kind=(look.face||{}).ears,k=(EAR.sizes[kind]||1)*(look.woman?.93:1)*(look.old?1.08:1),pt=kind==='pointed'?1:0,R=EAR.rings,N=EAR.round,so=Math.sin(EAR.out),co=Math.cos(EAR.out),sb=Math.sin(EAR.back);
  for(const side of [1,-1]){const base=o.pos.length/3,put=(a,b,h)=>{const f=a-b*sb; // it leans back as it rises, and its back edge stands off the head
      return [side*(EAR.at[0]-f*so+h*co+pt*Math.max(0,b-.020)*.25)*SIZE,(EAR.at[1]+b)*SIZE,(EAR.at[2]+f*co+h*so)*SIZE]};
    for(let i=0;i<=R+4;i++)for(let j=0;j<N;j++){const q=j/N*2*Math.PI,e=earEdge(q,pt),r=i<=R?(i/R)**.8:[.985,.90,.74,.52][i-R-1],a=e[0]*r,b=e[1]*r;
      let [h,d]=earForm(a,b,Math.min(1,r),q);if(i>R){h=[-.0016,-.0046,-.0085,-.0200][i-R-1];d=-.25-.12*(i-R)}else if(i===R)h*=.55;
      o.pos.push(...put(a*k,b*k,h*k));o.paint.push(d,.30+.25*ramp(.7,1,r))}
    const F=[];for(let i=0;i<R+4;i++)for(let j=0;j<N;j++){const n=(j+1)%N,A=base+i*N+j,B=base+i*N+n,C=A+N,D=B+N;if(side<0)F.push(A,C,B,B,C,D);else F.push(A,B,C,B,D,C)}
    const g=new Float64Array((R+5)*N*3),P=v=>o.pos.slice(v*3,v*3+3);
    for(let i=0;i<F.length;i+=3){const [A,B,C]=[P(F[i]),P(F[i+1]),P(F[i+2])],u=B.map((v,m)=>v-A[m]),w=C.map((v,m)=>v-A[m]),n=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]];for(let c=0;c<3;c++)for(let m=0;m<3;m++)g[(F[i+c]-base)*3+m]+=n[m]}
    for(let m=0;m<3;m++){let sum=0;for(let j=0;j<N;j++)sum+=g[j*3+m];for(let j=0;j<N;j++)g[j*3+m]=sum} // the middle is one point
    for(let v=0;v<g.length;v+=3){const l=Math.hypot(g[v],g[v+1],g[v+2])||1;o.nrm.push(g[v]/l,g[v+1]/l,g[v+2]/l)}
    o.tri.push(...F)}
  return o}
// hair grows round the ear, not over it: above 0 beside it
const byEar=(x,y,z)=>Math.abs(x)>.045?.036*(1-Math.hypot((z+.0100)/.0270,(y-.1060)/.0400)):-1;
const jawForm=(f,x,y,z)=>smax(loftAt(f.form,x,y,z),(f.floor+f.rise*(.072-z)-y)/Math.hypot(1,f.rise),.016);
function head(x,y,z,look){x/=SIZE;y/=SIZE;z/=SIZE;
  const ex=Math.abs(x),f=faceOf(look);
  let d=ell(x,y-SKULL[1],z-SKULL[2],SKULL[3],SKULL[4],SKULL[5]);
  const jaw=jawForm(f,x,y,z);d=smin(d,jaw,.022);
  d=smin(d,ell(ex-.0440,y-f.boneY+.001,z-.0455,f.bone-.0010,.0165,.0215),.034);     // cheekbone
  if(f.brow)d=smin(d,ell(ex-.028,y-.1400,z-.0800,.0300,.0070,.0090+f.brow),.012); // the ridge of the brow
  d=smax(d,-ell(ex-.0355,y-.1205,z-.110,.0225,.0125,.0205),.012);     // the eye sits back under it
  d=smin(d,ball(x,y,z,f.nose),.011);if(f.hump)d=smin(d,ball(x,y,z,f.hump),.008);d=smin(d,ell(ex-.0072,y-.0850,z-.0965,f.wing*.62,.0062,.0085),.005); // the bridge, the tip and the wings of the nose
  d=smin(d,ell(x,y-.0655,z-.0855,.0170,.0036*f.lip,.0072),.007);d=smin(d,ell(x,y-.0560,z-.0845,.0135,.0044*f.lip,.0078),.007); // two lips
  d=smax(d,-ell(ex-.0800,y-.1065,z+.0110,.0150,.0125,.0100),.003); // room behind the ear's bowl
  let h=1e9;
  if(look.hair!=='none'){
    h=smax(ell(x,y-SKULL[1]-.002,z-SKULL[2],.092,.107,.110),(.124+.80*z-y+(look.hair==='topknot'?0:.0050*Math.sin(x*95+.9)+.0028*Math.sin(x*230)-1.6*x*x))/1.32,.008);h=smax(h,byEar(x,y,z),.004);   // the scalp, cut to a hairline that is never a ruled one
    if(look.hair==='topknot'){h+=.0010*Math.cos(Math.atan2(x,.262-y)*26)*Math.min(1,Math.max(0,(y-.13)/.05))}}   // combed back in strands
  const fh=look.facial_hair;
  if(fh==='full_beard'||fh==='short_beard'||fh==='goatee'){ // a beard is the jaw grown outward: from the ear down the cheek, and clear of the lips
    const g=fh==='full_beard'?.0095:.0045;let b=jaw-g;const line=Math.max(.0480+.78*Math.max(0,.060-z),.0735-2.4*Math.max(0,ex-.0235));
    b=smax(b,(y-line)/1.08,.006);b=smax(b,-z-.012,.010);b=smax(b,-ell(x,y-.0600,z-.096,.0225,.0118,.03),.004);if(fh==='goatee')b=smax(b,ex-.024,.008);if(look.long_beard){let c=1e9;for(const q of LONG)c=smin(c,ball(x*(1-.10*Math.cos(y*70)),y,z,q),.012);b=smin(b,c+.0016*Math.cos(x*420+y*60),.020);b=smax(b,-ell(x,y-.058,z-.100,.021,.010,.03),.006)}h=Math.min(h,b)}
  if(look.moustache&&look.moustache!=='none')h=Math.min(h,look.long_beard?smin(ball(ex,y,z,OLD[0]),ball(ex,y,z,OLD[1]),.006)+.0008*Math.cos(ex*700+y*300):ball(ex,y,z,MO));
  let m=h<d?[h,5]:[d,1];
  if(look.hair==='topknot'){const t=Math.hypot(Math.hypot(x,z+.058)-.021,y-.276)-.008;if(t<m[0])m=[t,2]}
  if(look.turban){ // wound cloth: folds that cross in a V over the brow, a loose end down the back, and a gold pin
    const rise=(y-.150-.30*z)/1.044,f=(y-.13+.62*ex-.10*z)*132,fold=.0042*Math.abs(Math.sin(f));
    let b=ell(x,y-.212-.10*z,z+.016,.113,.080,.124)-fold+.002;b=smax(b,-rise,.012);b=smin(b,ell(ex-.012,y-.262,z+.030,.074,.036,.080)-.6*fold,.014);
    for(const c of TAIL)b=smin(b,ball(x,y,z,c)+.0016*Math.cos(x*260),.012);if(b<m[0])m=[b,2];
    const p=ell(x,y-.216,z-.113,.0125,.0175,.009);if(p<m[0])m=[p,4]}
  if((look.jewellery||[]).includes('headband')){const b=Math.max(Math.abs(y-.185-.25*z)-.011,Math.abs(ell(x,0,z-SKULL[2],.0935,1,.1115))-.004);if(b<m[0])m=[b,2]}
  m[0]*=SIZE;return m}
const MO=cap([.0035,.0735,.0930],[.0255,.0625,.0800],.0042,.0018);
// an old man's moustache sweeps past the corners of the mouth and down into the beard
const OLD=[cap([.003,.0735,.0925],[.031,.0660,.0795],.0052,.0072),cap([.031,.0660,.0795],[.041,.0380,.0700],.0072,.0055)];
// the light on a face is an egg's, with a little of the real form left in
function smoothNormal(n,x,y,z){x/=SIZE;y=y/SIZE-.115;z=z/SIZE-.004;if(z<-.03)return n;
  let e=[x/.0062,y/.0170,z/.0088],l=Math.hypot(...e)||1;e=e.map(v=>v/l);const k=.80*Math.min(1,(z+.03)/.03);const o=[0,1,2].map(i=>n[i]*(1-k)+e[i]*k);l=Math.hypot(...o)||1;return o.map(v=>v/l)}

// ---- the drawn face. Points are [x, y] from the head joint; the viewport presses them onto the head.
// d: {blink, smile, brow, open, wide, gaze, lit, look, white, iris, pupil, ink, hair, skin, dark}. gaze is [across, up],
// -1 to 1; lit says which side the light comes from (-1 or 1); dark is the skin's deepest tone.
// Returns {strips:[{a, b, col, dz}], lines:[{pts, w}], jaw}: jaw is how far the chin drops, in metres.
// wide is the lips in speech: -1 pursed as for oo, 1 spread as for ee.
//
// The four dials are read together, as a feeling. Brows down with no smile is anger: the lids flatten under
// them, the lower lid tightens, the brow knots, and a part-open mouth bares its teeth. Brows up with a
// frown is grief, brows up alone is shock, and a full smile shuts the eyes into arcs.
const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t),unit=v=>Math.min(1,Math.max(0,v)),MOUTH=.0615;
const jawOf=(open,brow,smile)=>unit(open)*(.0085+.0060*unit(-brow)+.002*unit(smile));
// what the dials add up to, each 0 to 1. The drawing and the painted skin (software/styles.js) both read it, so
// a cheek lifts and a brow creases with the lines drawn over them. A frown under raised brows is fear if the mouth is open.
function feelOf(smile,brow,open){const fear=unit(brow*1.6)*unit(-smile*2)*unit((open-.12)*4)*(1-unit((-smile-.7)*4));
  return {anger:unit(-brow)*(1-unit(smile*2)),grief:unit(-smile*1.4)*unit(brow*3)*(1-fear),fear,shock:Math.max(fear*.9,unit((brow-.45)*2)*(1-unit(smile*1.5))*(1-unit(-smile*2.5))),joy:unit((smile-.72)/.28)}}
function face(d){
  const strips=[],lines=[],K=SIZE,N=16,at=(x,y)=>[x*K,y*K],fierce=(d.look.face||{}).brow==='heavy'?1:d.look.woman?.15:.45,small=((d.look.bulk||0)>0?.66:d.look.woman?1.04:(d.look.bulk||0)<0?.82:.74)*({wide:1.18,narrow:.80,sharp:.86,tired:.84}[(d.look.face||{}).eyes]||1),slant={sharp:.0022,tired:-.0016}[(d.look.face||{}).eyes]||0,soft=d.look.woman?1:0;
  const strip=(a,b,col,dz)=>strips.push({a:a.map(p=>at(...p)),b:b.map(p=>at(...p)),col,dz}),line=(p,w)=>lines.push({pts:p.map(q=>at(...q)),w});
  const shut=unit(d.blink),sm=d.smile,br=d.brow,op=unit(d.open),wd=Math.max(-1,Math.min(1,d.wide||0)),gaze=d.gaze||[0,0];
  const {anger,grief,fear,shock,joy}=feelOf(sm,br,op),skew=Math.max(-1,Math.min(1,d.skew||0)),weep=grief*unit((-sm-.75)*5);
  for(const s of [-1,1]){const side=skew*s; // one side of the face may do more than the other
    const cx=.0335*s,cy=.1170,w=.0196+.0014*soft,h=.0165*small*(1-shut)*(1+(.34-.20*soft)*unit(br)*(1-grief)+.16*side)*(1-.30*unit(sm))*(1-joy*.95);
    // u runs from the inner corner (-1) to the outer (1). The lid peaks early and the outer corner sits higher
    const X=u=>cx+u*w*s,bow=u=>Math.max(0,1-u*u),tilt=u=>(.0016+slant)*u-.0030*grief*u,
      up=u=>cy+tilt(u)+h*(.92*Math.pow(bow(u),.62)*(1-.16*u)*(1-.12*anger)-.42*anger*(1-u)*.5*Math.pow(bow(u),.5)-.26*grief*(1+u)*.5*bow(u))-.0022*fierce*(1-u)*bow(u),
      lo=u=>cy+tilt(u)-h*(.52-.20*anger-.22*unit(sm)+.10*shock)*Math.pow(bow(u),.8)*(1+.18*u),us=[];
    for(let i=0;i<=N;i++)us.push(i/N*2-1);
    if(h>.0028){
      strip(us.map(u=>[X(u),up(u)]),us.map(u=>[X(u),lo(u)]),d.white,.0012);
      strip(us.map(u=>[X(u),up(u)]),us.map(u=>[X(u),Math.max(lo(u),up(u)-.0012-h*(.17+.07*anger))]),mix(d.white,d.dark,.42),.0016); // the lid's shadow on the eye
      const ic=[cx-.0008*s+gaze[0]*.0068,cy+h*(.20-.14*anger)+gaze[1]*.0042],r=(.0120+.0012*soft)*(.50+.50*small)*(1-(.24-.10*soft)*shock-(.12-.05*soft)*fear-.10*anger),disc=(q,ox,oy,col,dz,ry=1.12)=>{const a=[],b=[];for(let i=0;i<=N;i++){const v=-Math.cos(i/N*Math.PI),x=Math.min(cx+w*.97,Math.max(cx-w*.97,ic[0]+ox+v*q)),k=Math.sqrt(Math.max(0,1-v*v))*q*ry,u=Math.max(-1,Math.min(1,(x-cx)/w*s));
        const hi=Math.min(ic[1]+oy+k,up(u)),l=Math.max(ic[1]+oy-k,lo(u));a.push([x,Math.max(hi,l)]);b.push([x,l])}strip(a,b,col,dz)};
      disc(r,0,0,mix(d.iris,d.ink,.62),.0020);disc(r*.84,0,-r*.10,d.iris,.0024);disc(r*.84,0,r*.46,mix(d.iris,d.ink,.46),.0026,.78);disc(r*.66,0,-r*.46,mix(d.iris.map(v=>Math.min(1,v*1.45+.03)),[1,.9,.7],.10),.0027,.62);disc(r*.40,0,-r*.62,mix(d.iris.map(v=>Math.min(1,v*1.9+.06)),[1,.95,.8],.22),.0029,.42);disc(r*(.40-.10*shock),0,r*.06,d.pupil,.0032,1.2);
      disc(r*.29,-r*.34*(d.lit||-1)*-1,r*.36,[1,1,1],.0040);disc(r*.12,r*.38*(d.lit||-1)*-1,-r*.40,[1,1,1],.0040);
      if(grief>.4)disc(r*.30,r*.10,-r*.62,mix(d.iris,[1,1,1],.75),.0036,.5); // wet eyes
      // the upper lid: a brush stroke, thick toward the outside, with a flick past the corner
      const U=[...us,1.08,1.17],t=u=>(.0020+(.0034+.0011*soft)*Math.pow((u+1)/2,1.2)*(u>1?0:1))*(1+.35*anger);
      strip(U.map(u=>[X(u),u>1?cy+tilt(1)+(u>1.1?.0036:.0034):up(u)+t(u)]),U.map(u=>[X(u),u>1?cy+tilt(1)+(u>1.1?.0035:.0008):up(u)-.0008]),d.ink,.0046);
      line(us.slice(8-Math.round(5*anger)).map(u=>[X(u),lo(u)]),1.1+.6*anger);
      if(soft)for(const [u,l] of [[.62,.0030],[.84,.0036]])line([[X(u),lo(u)],[X(u+.10),lo(u)-l]],1.0); // her lower lashes
      if(anger<.6)line(us.slice(3,16).map(u=>[X(u*.95),up(u)+.0046+.0010*small+.0010*u]),1.1); // the fold above it
      if(sm>.3)line(us.slice(4,14).map(u=>[X(u*.8),lo(u)-.0050-.001*bow(u)]),.9);  // a smile lifts the cheek under the eye
    }else{const arc=joy>.3||sm>.3?.0095:-.0045;strip(us.map(u=>[X(u*1.02),cy-.002+arc*bow(u)+.0012*u+.0014+.0012*bow(u)]),us.map(u=>[X(u*1.02),cy-.002+arc*bow(u)+.0012*u-.0006]),d.ink,.0040);
      for(const u of arc<0?[.35,.7]:[.85])line([[X(u),cy-.002+arc*bow(u)],[X(u+.16),cy-.0055+arc*bow(u)+(arc>0?.006:0)]],1.4)}
    // the brow: thick by the nose, a point at the temple
    const by=.1375+.0030*soft+(br>0?.0115*br:.0050*br)-.0015*anger+.0062*side,inner=(-.0052*fierce+.0016*soft)*(1-Math.max(grief,fear))-.0078*anger+.0105*grief+.0080*fear,bt=[],bb=[];
    for(let i=0;i<=8;i++){const v=i/8,x=s*(.0125-.0022*anger+(.0475+.0022*anger)*v),y=by+inner*(1-v)*(1-v)+(.0075+.0040*shock-.0030*anger-.0035*grief)*Math.sin(v*2.3)-(.0015+.0060*grief)*v,k=(.0040+.0012*fierce+.0010*anger-.0013*soft+.0008*(small<1?1:0))*(1-v*.92)*Math.min(1,.55+v*3);bt.push([x,y+k]);bb.push([x,y-k])}
    strip(bt,bb,mix(d.hair,d.ink,d.look.old?.22:.74),.0068);
    if(d.look.old){ // the years: lines out from the eye, one under it, and a crease across the brow
      for(const [a,b] of [[.0045,.0085],[.0005,.0015],[-.0035,-.0070]])line([[s*.0590,cy+a*.6],[s*.0665,cy+b]],1.0);
      line([[s*.0215,cy-.0165],[s*.0340,cy-.0200],[s*.0470,cy-.0165]],1.0);line([[s*.0060,.1660],[s*.0240,.1690+.004*br],[s*.0420,.1650]],1.0);line([[s*.0205,.0850],[s*.0285,.0750],[s*.0310,.0660]],1.1)}
    if(anger>.45){line([[.0056*s,.1340],[.0066*s,.1385],[.0060*s,.1420]],.7+.5*anger);if(op>.05)line([[.0085*s,.0985],[.0125*s,.1015],[.0150*s,.1000]],.8+.5*anger)} // the knot between the brows, the nose drawn up
    if(grief>.4)line([[.0070*s,.1560],[.0150*s,.1590],[.0220*s,.1575]],1.0);
    if(weep>.1){const x=u=>cx+u*w*s,run=[[x(.30),cy-h*.62],[x(.36),.0960],[x(.30),.0800],[x(.19),.0660],[x(.17),.0630],[x(.16),.0612]],q=[.0010,.0016,.0014,.0023,.0020,.0002].map(v=>v*(.6+.4*weep)),wet=mix(d.skin,[.86,.95,1],.72); // tears gather on the lid and run down the cheek
      strip(us.map(u=>[X(u*.8),lo(u*.8)+.0016]),us.map(u=>[X(u*.8),lo(u*.8)-.0010]),[.90,.97,1],.0044);strip(run.map(([a,y],i)=>[a-q[i],y]),run.map(([a,y],i)=>[a+q[i],y]),wet,.0030);strip(run.map(([a,y],i)=>[a-q[i]*.5,y]),run.map(([a,y],i)=>[a-q[i]*.1,y]),[1,1,1],.0034)}
    if(fear>.5&&s===(d.lit||-1)){const a=.0560*s,b=.1500;strip([[a-.0004,b+.0060],[a-.0019,b],[a-.0021,b-.0030],[a-.0008,b-.0052]],[[a+.0004,b+.0060],[a+.0019,b],[a+.0021,b-.0030],[a+.0008,b-.0052]],mix(d.skin,[.88,.96,1],.75),.0040)} // a bead of sweat
    if((sm>.45&&!soft)||side*sm>.2||(anger>.5&&op>.05))line([[.0215*s,.0830],[.0275*s,.0740],[.0290*s,.0655]],1.0); // the fold from nose to mouth
  }
  // the nose: one short stroke under it. Its form is modelled and lit (software/styles.js), not drawn
  line([[-.0050-.0012*anger,.0815+.0010*anger],[.0010,.0795],[.0050+.0012*anger,.0822+.0010*anger]],1.4+.4*anger);
  // the mouth. Its corners, how wide it is and how it opens all follow the feeling
  const snarl=anger*unit((op-.03)*9)*(1-unit((op-.35)*4)),mw=(.0185-.0017*soft)*(1+.38*unit(sm)+.10*op+.22*snarl+.34*fear)*(1-.62*shock*op*(1-fear))*(1-.16*grief)*(wd<0?1+.46*wd:1+.16*wd),drop=op*(.0235+.0085*anger+.0030*joy),J=jawOf(op,br,sm)/K,
    cur=u=>MOUTH+sm*(sm>0?.0096:.0078)*u*u*(1+.2*joy)+skew*.0058*u*Math.abs(u)-.0040*anger*u*u+.0012*Math.cos(u*6)*(1-u*u)*(1-op),T=[],B=[];
  for(let i=0;i<=N;i++){const u=i/N*2-1,box=snarl>.3?Math.pow(1-u**4,.6):Math.pow(1-u*u,.7-.25*joy);
    T.push([u*mw,cur(u)+(snarl*.0035+(.0052*shock+.0030*anger*(1-snarl))*op)*box]);B.push([u*mw,cur(u)-(drop+snarl*.0040)*box])}
  if(op>.04){const inner=T.map((p,i)=>i),clampTo=(y,i)=>Math.max(y,B[i][1]);
    strip(T,B,mix([.42,.08,.10],d.ink,.40),.0016);
    if(drop>.009){const c=B[N/2][1];strip(T.slice(3,-3).map(([x],i)=>[x*.86,clampTo(c+drop*.42*(1-((i+3)/N*2-1)**2),i+3)]),B.slice(3,-3).map(([x,y])=>[x*.86,y]),[.80,.33,.34],.0019)} // the tongue
    if(snarl>.3){const m=inner.map(i=>(T[i][1]+B[i][1])/2);strip(T.slice(1,-1).map(([x,y])=>[x,y-.0008]),B.slice(1,-1).map(([x,y])=>[x,y+.0008]),[.95,.93,.90],.0022);line(m.slice(1,-1).map((y,i)=>[T[i+1][0],y]),1.2);for(const i of [5,6,8,10,11])line([[T[i][0],T[i][1]-.001],[T[i][0],B[i][1]+.001]],.7)} // teeth set together
    else strip(T.slice(1,-1).map(([x,y])=>[x*.96,y-.0002]),T.slice(1,-1).map(([x,y],i)=>[x*.96,clampTo(y-.0046-.0012*joy,i+1)]),[.97,.95,.92],.0022);
    if(anger>.5&&op>.6)strip(B.slice(2,-2).map(([x,y],i)=>[x*.94,Math.min(T[i+2][1],y+.0044)]),B.slice(2,-2).map(([x,y])=>[x*.94,y+.0004]),[.93,.90,.86],.0023); // a shout shows the lower teeth too
    line(B,1.7)}
  if(soft){const lip=mix(d.skin,[.62,.16,.20],.34),e=u=>Math.pow(Math.max(0,1-u*u),.8),V=T.map((_,i)=>i/N*2-1); // her lips are a tone redder than the skin
    strip(V.map((u,i)=>[T[i][0]*.92,T[i][1]+.0034*e(u)*(1-.30*Math.exp(-u*u*30))]),V.map((_,i)=>[T[i][0]*.92,T[i][1]]),lip,.0013);strip(V.map((_,i)=>[B[i][0]*.88,B[i][1]]),V.map((u,i)=>[B[i][0]*.88,B[i][1]-.0044*e(u)]),mix(lip,[1,1,1],.10),.0013)}
  line(T,2.0+.5*anger);
  if(sm>.25||anger>.4)for(const s of [-1,1])line([[s*mw*.97,cur(s)+.0002],[s*(mw+.0026),cur(s)+(sm>.25?.0022:-.0030)]],1.6); // the corners, pulled up or down
  const under=MOUTH-.0100-.0012*soft-drop-snarl*.003;line([[-.0070,under],[.0070,under]],1.0);
  return {strips,lines,jaw:J*K,from:MOUTH*K}}
// how far a point of the head goes with the chin when the jaw drops: none above the mouth, none at the nape
const step01=(a,b,v)=>{const t=unit((v-a)/(b-a));return t*t*(3-2*t)};
const looseJaw=(x,y,z)=>[3,step01(.066,.040,y/SIZE)*step01(.004,.040,z/SIZE)*step01(.075,.040,Math.abs(x)/SIZE)];

// ---- hair
//
// The scalp is a thin dark cap on the skull. The hair on it is blades: long flat shapes that leave the
// scalp full and end in a point. A clump is a few blades that start side by side, lean together and stop
// at different lengths, and now and then one hair strays. Clumps lie over each other in layers, from
// the nape up to the crown, as a haircut does. All in the head's own metres, before SIZE.
const ROUND=6,LONG_=9; // points round a blade, and pieces along it
const some=n=>{const s=Math.sin(n*127.1+11.7)*43758.5453;return s-Math.floor(s)}; // the same head always grows the same hair
const CAP=[0,.165,-.014,.0935,.1085,.1115];
// a smooth path through points
const through=Q=>u=>{const n=Q.length-1,f=Math.min(n-1e-6,Math.max(0,u*n)),i=Math.floor(f),t=f-i,p1=Q[i],p2=Q[i+1],p0=Q[i-1]||p1.map((v,k)=>2*v-p2[k]),p3=Q[i+2]||p2.map((v,k)=>2*v-p1[k]);
  return p1.map((v,k)=>.5*(2*v+(p2[k]-p0[k])*t+(2*p0[k]-5*v+4*p2[k]-p3[k])*t*t+(3*v-p0[k]-3*p2[k]+p3[k])*t*t*t))};
const bend=(a,m,b)=>u=>a.map((v,i)=>v*(1-u)*(1-u)+2*m[i]*u*(1-u)+b[i]*u*u);
// a place on the scalp: round from the front (0) over the figure's left, and down from the crown, in degrees; off it by `up`
const TILT=.34; // the crown lies behind the top of the head
function scalp(round,down,up=0){const a=round*Math.PI/180,d=down*Math.PI/180,x=Math.sin(d)*Math.sin(a),z0=Math.sin(d)*Math.cos(a),y0=Math.cos(d),y=y0*Math.cos(TILT)+z0*Math.sin(TILT),z=z0*Math.cos(TILT)-y0*Math.sin(TILT);
  const l=1/Math.hypot(x/CAP[3],y/CAP[4],z/CAP[5])+up;return [CAP[0]+x*l,CAP[1]+y*l,CAP[2]+z*l]}
const hairline=p=>Math.max(.121+.80*p[2]-p[1],byEar(...p)); // above 0, the point is below where hair grows
const edgeOf=round=>{let d=20;while(d<150&&hairline(scalp(round,d))<0)d+=1;return d};
// clump: {at: its path, r: half its width, n: blades, flat: how flat it lies, stray, tight: how far it closes to a point}
const clump=(at,r,o={})=>({at,r,n:o.n||Math.max(2,Math.round(r/.0052)),flat:o.flat===undefined?.45:o.flat,stray:o.stray===undefined?1:o.stray,tight:o.tight===undefined?.72:o.tight,even:o.even||0,fine:o.fine||0,close:o.close||0,steps:o.steps||LONG_});
const pair=(a,m,b,r,o)=>[clump(bend(a,m,b),r,o),clump(bend([-a[0],a[1],a[2]],[-m[0],m[1],m[2]],[-b[0],b[1],b[2]]),r,o)];
// layers combed down from the crown. Each stops at the hairline or short of it, its ends lifting a little.
function layers(rows,open=0){const o=[];rows.forEach(([from,to,count,r,lift],j)=>{for(let i=0;i<count;i++){const w=some(j*41+i*7.3),round=(i+(j%2)*.5+.35*(w-.5))*360/count,face=Math.min(round,360-round);
    if(face<open)continue;const end=Math.min(edgeOf(round)+3,to*(.93+.14*some(j*17+i*3.1)));if(end<from+14)continue;const side=round+9*(some(j*5+i)-.5);
    o.push(clump(through([0,.25,.5,.75,1].map(u=>scalp(round+(side-round)*u,from+(end-from)*u,.002+.0035*j+lift*u**3))),r,{flat:.22,stray:j>0?1:0,tight:.4}))}});return o}
// long hair that leaves the skull and falls: round, from, how low it ends, how far out, r
const fall=(round,from,low,out,r,o)=>{const a=scalp(round,from,.006),b=scalp(round,Math.max(from+20,70),.012),c=scalp(round,96,.013+out*.3),s=Math.sin(round*Math.PI/180),k=Math.cos(round*Math.PI/180);
  return clump(through([a,b,c,[c[0]*.92+s*out*.8,(c[1]+low)/2+.01,c[2]*.97+k*out],[c[0]*.74+s*out,low,c[2]*.93+k*out*1.3]]),r,o)};
const swept=[clump(bend([.018,.252,.050],[-.036,.258,.128],[-.076,.142,.092]),.019),clump(bend([.012,.253,.055],[-.016,.250,.136],[-.047,.131,.107]),.014),clump(bend([.016,.253,.055],[.006,.252,.138],[-.018,.148,.118]),.013),clump(bend([.014,.252,.056],[.008,.230,.133],[.008,.130,.117]),.007),
  clump(bend([.022,.252,.050],[.064,.256,.115],[.079,.150,.088]),.018),clump(bend([.024,.252,.054],[.040,.242,.132],[.051,.142,.105]),.013),clump(bend([-.052,.230,.036],[-.098,.212,.068],[-.086,.104,.066]),.013),clump(bend([.054,.230,.036],[.097,.212,.068],[.087,.112,.066]),.012)];
const parted=[clump(bend([-.004,.254,.046],[-.060,.260,.120],[-.083,.104,.080]),.019),clump(bend([-.004,.254,.052],[-.034,.248,.134],[-.056,.132,.104]),.013),clump(bend([.000,.254,.052],[.012,.254,.136],[.030,.140,.114]),.011),clump(bend([.002,.254,.052],[.034,.258,.126],[.063,.122,.098]),.014),
  clump(bend([.006,.254,.046],[.074,.256,.106],[.087,.094,.072]),.018),clump(bend([-.004,.252,.056],[-.012,.234,.134],[-.022,.134,.117]),.006)];
const NAPE=[[-40,.040],[-24,.020],[-8,.012],[8,.016],[24,.022],[40,.038]].map(([r,low],i)=>{const a=180+r,p=scalp(a,88,.002),q=scalp(a,104,.005);return clump(through([p,q,[q[0]*.86,(q[1]+low)/2,q[2]*.96],[q[0]*.74,low-.012,q[2]*.92-.004]]),.0155,{tight:.8})});
const HAIR={
  short:()=>[...layers([[62,140,20,.0165,.004],[34,96,17,.0165,.008],[3,60,11,.0165,.006]]),...NAPE,...pair([.074,.186,.022],[.096,.156,.036],[.082,.100,.038],.011),
    clump(bend([.040,.250,.040],[.084,.240,.092],[.080,.142,.090]),.0165),clump(bend([-.040,.250,.040],[-.080,.240,.096],[-.074,.148,.094]),.0165),clump(bend([.022,.258,.044],[.046,.258,.126],[.046,.146,.110]),.0150),clump(bend([-.018,.258,.044],[-.030,.260,.130],[-.043,.154,.113]),.0150),clump(bend([.006,.259,.044],[.014,.262,.136],[.012,.142,.121]),.0135),clump(bend([-.004,.259,.044],[-.008,.258,.138],[-.018,.156,.121]),.0110)],
  spiky:()=>[...swept,...layers([[62,140,18,.0170,.008],[34,92,15,.0165,.016]]),...NAPE,
    // each spike runs along the scalp first, then peels away to one point: up and back over the crown, out and down at the nape
    ...[[-40,8,54,.050],[-18,4,40,.062],[6,2,36,.066],[30,4,44,.060],[54,10,58,.048],[-78,16,62,.056],[80,16,64,.054],[-108,14,56,.066],[110,14,58,.064],[-140,8,50,.074],[142,8,52,.072],[176,6,48,.078],
      [-92,42,88,.044],[94,42,90,.042],[-122,40,84,.060],[124,40,86,.058],[-152,38,82,.070],[154,38,84,.068],[182,36,80,.074],[-136,70,108,.040],[138,70,110,.040],[-166,68,108,.046],[168,68,110,.044]]
      .map(([round,a,b,out],i)=>{const p=scalp(round,a,.001),q=scalp(round,(a+b)/2,.008),r_=scalp(round,b-4,.020+out*.18),back=[0,b<70?.012:-.006,b<70?-.030:-.014],e=scalp(round+8*(some(i+2)-.5),b+16,out*1.15).map((v,k)=>v+back[k]);return clump(through([p,q,r_,e]),.0235+.004*some(i),{n:8,flat:.34,tight:.93,stray:i%2,close:1})})],
  long:()=>[...parted,...layers([[60,140,20,.0160,.002],[3,74,13,.0170,.004]]),
    ...[62,84,106,128,150,170,-170,-150,-128,-106,-84,-62].map((r,i)=>fall(r,46,(Math.abs(r)>120?-.086:-.030)-.022*some(i+3),.012,.0190)),
    ...[74,98,122,146,168,190,214,238,262,286].map((r,i)=>fall(r,24,(Math.abs(r-180)<60?-.100:-.040)-.026*some(i+9),.022,.0165,{tight:.7})),...[136,158,180,202,224].map((r,i)=>fall(r,66,-.074-.02*some(i+20),-.004,.0200)),...pair([.070,.205,.032],[.112,.140,.054],[.086,-.012,.050],.013,{tight:.72})],
  topknot:()=>[...Array.from({length:30},(_,i)=>{const round=(i+.5)*12,e=edgeOf(round);return clump(u=>{const p=scalp(round*(1-u*.1)+(u*.1)*180,e*(1-u)+2*u,.0008+.004*u),k=[0,.268,-.058],w=Math.max(0,(u-.72)/.28);return p.map((v,j)=>v+(k[j]-v)*w*w)},.0092,{n:3,flat:.16,stray:0,tight:.35,even:1,fine:1})}), // combed up from the hairline
    ...[[.052,.330,-.146],[-.042,.320,-.170],[.008,.268,-.196],[-.012,.346,-.128],[.034,.292,-.184]].map((e,i)=>clump(bend([(some(i)-.5)*.012,.280,-.060],[e[0]*.35,.352+.01*some(i+4),-.092],e),.0145,{flat:.7,tight:.85})),
    clump(bend([.056,.224,.054],[.096,.206,.084],[.083,.112,.080]),.0065,{tight:.75}),clump(bend([-.062,.218,.050],[-.100,.190,.074],[-.086,.092,.068]),.0075,{tight:.75})],
  turban:()=>[...pair([.080,.168,.014],[.094,.140,.028],[.083,.092,.036],.010),...[120,144,168,-168,-144,-120].map((r,i)=>clump(through([scalp(r,58,-.004),scalp(r,84,.004),scalp(r,100,.007),[Math.sin(r*Math.PI/180)*.066,.022-.016*some(i),-.030+.092*Math.cos(r*Math.PI/180)]]),.0185))], // what shows below the cloth
  braid:()=>[...parted,...layers([[60,140,20,.0160,.001],[3,74,13,.0170,.002]]),...[70,94,118,142,166,-166,-142,-118,-94,-70].map(r=>clump(through([scalp(r,44,.006),scalp(r,78,.008),scalp(r+(r>0?1:-1)*(180-Math.abs(r))*.45,104,.007),[r*.00006,.058,-.124]]),.0165,{flat:.25,stray:0,tight:.45})),
    ...[0,1,2].map(j=>clump(u=>{const t=(u*3.2+j/3)*2*Math.PI,s=1-.35*u;return [Math.sin(t)*.0145*s,.066-.225*u,-.130-.030*Math.sin(u*2.6)+Math.sin(2*t)*.0065*s]},.0125,{n:4,flat:.75,stray:0,tight:.12,even:1,steps:30})),
    ...[-1,0,1].map(j=>clump(bend([j*.004,-.150,-.142],[j*.012,-.180,-.146],[j*.013,-.215,-.136]),.0085,{tight:.7}))]};
// The blades of a haircut as triangles: positions in metres from the head's joint, a normal, how open each
// point is to the light, how freely it swings, and what the painter needs: [1 + the blade's tone, along].
function strands(look){const o={pos:[],nrm:[],ao:[],loose:[],along:[],tri:[]};if(look.hair==='none'||look.turban&&look.hair!=='turban')return o;
  const add=(a,b,k)=>a.map((v,i)=>v+b[i]*k),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],unit=a=>{const l=Math.hypot(...a)||1;return a.map(v=>v/l)},cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  (HAIR[look.hair]||HAIR.short)().forEach((c,ci)=>{
    // the clump's own frame along its path: ahead, away from the head, and across
    const S=c.steps,N=S*2,F=[];for(let i=0;i<=N;i++){const u=i/N,p=c.at(u),d=unit(add(c.at(Math.min(1,u+.3/N)),c.at(Math.max(0,u-.3/N)),-1));let out=add(p,[0,Math.min(CAP[1]+.02,Math.max(.03,p[1])),CAP[2]],-1);out=unit(add(out,d,-dot(out,d)));if(i){const w=F[i-1].out;out=unit(add(out.map(v=>v*.35),w,.65));out=unit(add(out,d,-dot(out,d)))}F.push({p,d,out,side:cross(d,out)})}
    const reach=Math.min(1,Math.hypot(...add(F[N].p,F[0].p,-1))/.17),total=c.n+c.stray;
    for(let b=0;b<total;b++){const s0=some(ci*13.7+b*3.3),s1=some(ci*5.1+b*9.7),stray=b>=c.n,s=stray?(s0>.5?1:-1)*(.9+.5*s1):c.n>1?(b/(c.n-1)*2-1):0;
      const stop=stray?.80+.18*s1:c.even?1:1-(c.close?.34*Math.abs(s)*(.6+.4*s0):.30*s0*Math.abs(s)+.10*s1),wide=stray?.0011:c.r*(c.even&&c.n>2?.96/Math.sqrt(c.n):c.n>2?1.42/Math.sqrt(c.n):.85)*(.84+.32*s1),base=o.pos.length/3,tone=stray?.9:s1;
      for(let i=0;i<=S;i++){const u=i/S,g=u*stop*N,j=Math.min(N-1,Math.floor(g)),t=g-j,A=F[j],B=F[j+1],mixed=k=>A[k].map((v,q)=>v+(B[k][q]-v)*t),out=unit(mixed('out')),side=unit(mixed('side')),q=u*stop;
        const gather=(1-c.tight*q**1.4)*(stray?1+.5*q:1),across=s*c.r*.82*gather+(s0-.5)*c.r*.42*q*(1-c.even),dome=Math.sqrt(Math.max(0,1-Math.min(1,s*s)))*c.r*c.flat*gather+(b%2)*.0012;
        const p=add(add(mixed('p'),side,across),out,dome),w=wide*(stray?1:c.fine?Math.min(1,.03+3.4*u):Math.min(1,.38+4.2*u))*(1-u**(c.even?6:2.1))**.85+.0003;
        for(let k=0;k<ROUND;k++){const a=k/ROUND*2*Math.PI,x=Math.cos(a),y=Math.sin(a);const v=add(add(p,side,x*w),out,y*w*(stray?1:.42));o.pos.push(...v.map(e=>e*SIZE));
          // it is lit as part of its clump, with its own round edge
          const n=unit(add(add(out.map(e=>e*.55),side,x*.75+s*.30),out,y*.75));o.nrm.push(...n);
          o.ao.push(Math.min(1,.62+.38*Math.min(1,q*2.2))*(y<-.2?.75:1));o.loose.push(0,reach*Math.max(0,(q-.2)/.8)**1.6*Math.min(1,Math.max(.22,(.075-p[2])/.07)));o.along.push(1+.98*tone,q)}
        if(i)for(let k=0;k<ROUND;k++){const e=base+(i-1)*ROUND,k2=(k+1)%ROUND;o.tri.push(e+k,e+k2,e+ROUND+k,e+k2,e+ROUND+k2,e+ROUND+k)}}}});
  return o}

// ---- what hangs loose: hair, the sash's tails, the coat's skirt
//
// Each hangs on a damped spring from the part that carries it, so it is late when that part starts,
// swings past when it stops, and settles. The spring is run over the last second before the frame
// asked for, from the pose itself, so any frame can be drawn alone and always comes out the same.
//
// how freely a vertex swings: [which, 0 at the root to 1 at the tip]. (x, y, z) is in the rest pose,
// from the root joint for cloth and from the head joint for hair.
const looseCloth=(which,y)=>which===1?[1,Math.max(0,Math.min(1,(.040-y)/.26))]:[2,Math.max(0,Math.min(1,-y/.20))**1.3];
// what each hangs from (a part and a point on it), the way it hangs there, how long it is, how stiff and
// how damped its middle and its tip are, how far gravity turns it, and how much the wind does
const LOOSE=[{part:'head',at:[0,.20,-.10],way:[0,-.35,-.94],len:.17,k:[190,95],c:[15,8.5],fall:.10,wind:.010,most:.095},
  {part:'root',at:[.10,.04,.09],way:[.05,-.98,.16],len:.27,k:[120,58],c:[9,5.5],fall:.75,wind:.016,most:.20},
  {part:'root',at:[0,.0,0],way:[0,-1,0],len:.20,k:[210,120],c:[17,11],fall:.18,wind:.006,most:.075}];
const HZ=96,BACK=1.25;
// poseAt(t) gives every part's place; pre names the figure; wind is [x, z]. Returns six offsets in the
// world: middle and tip of the hair, the sash and the skirt
function sway(poseAt,pre,t,wind,seed){
  const FPS=24,first=Math.floor((t-BACK)*FPS),last=Math.ceil(t*FPS),P=[];for(let i=first;i<=last;i++)P.push(poseAt(Math.max(0,i/FPS)));
  const out=[];
  LOOSE.forEach((L,n)=>{const A=P.map(p=>ap(p[pre+L.part],L.at)),anchor=q=>{const f=Math.max(0,Math.min(A.length-1.0001,q*FPS-first)),i=Math.floor(f),u=f-i; // a smooth path through the samples
      const p0=A[Math.max(0,i-1)],p1=A[i],p2=A[i+1],p3=A[Math.min(A.length-1,i+2)];
      return [0,1,2].map(j=>.5*(2*p1[j]+(p2[j]-p0[j])*u+(2*p0[j]-5*p1[j]+4*p2[j]-p3[j])*u*u+(3*p1[j]-p0[j]-3*p2[j]+p3[j])*u*u*u))};
    const R=poseAt(t)[pre+L.part].r,turn=v=>[R[0]*v[0]+R[1]*v[1]+R[2]*v[2],R[3]*v[0]+R[4]*v[1]+R[5]*v[2],R[6]*v[0]+R[7]*v[1]+R[8]*v[2]],way=turn(L.way);
    for(let j=0;j<2;j++){const k=L.k[j],c=L.c[j],s0=first/FPS,N=Math.max(1,Math.round((t-s0)*HZ)),h=(t-s0)/N;let a=anchor(s0),x=[...a],v=[0,0,0];
      for(let i=1;i<=N;i++){const b=anchor(s0+i*h);for(let q=0;q<3;q++){const va=(b[q]-a[q])/h;v[q]+=h*(-k*(x[q]-b[q])-c*(v[q]-va*.35));x[q]+=h*v[q]}a=b}
      // late by the spring, turned toward the ground, stirred by the wind
      const gust=.6+.4*Math.sin(t*2.1+seed*1.7),w=L.wind*(.4+.6*j);
      let d=[0,1,2].map(q=>x[q]-a[q]+(q===1?-1:0)*L.len*L.fall-way[q]*L.len*L.fall+w*(q===1?.5*Math.sin(t*7.3+seed+n):wind[q?1:0]*(1+gust)+.7*Math.sin(t*(5.1+q)+seed*2+n*1.3-j*.8)));
      // it swings about its root and does not stretch: keep its length, and stop where the body is
      const l=Math.hypot(...d),m=L.most*(.55+.45*j);if(l>1e-6)d=d.map(q=>q*m*Math.tanh(l/m)/l);
      const e=way.map((q,i)=>q*L.len+d[i]),r=L.len/(Math.hypot(...e)||1);d=e.map((q,i)=>q*r-way[i]*L.len);
      const f=turn([0,0,1]),into=d[0]*f[0]+d[1]*f[1]+d[2]*f[2],stop=n===0?.03:n===1?-.035:-9; // hair does not blow through the face, nor a sash through the thigh
      if(n===0&&into>stop)d=d.map((q,i)=>q-f[i]*(into-stop));if(n===1&&into<stop)d=d.map((q,i)=>q-f[i]*(into-stop));
      out.push(...d)}});
  return new Float32Array(out)}

// The figure's proportions, measured on the forms themselves and in metres: what a test holds them to.
function measure(look){const B=build(look),f=faceOf(look),at=(L,y)=>[...section(L,y)],arm=at(B.barel.arm,-.02),crown=SKULL[1]+SKULL[4],w=at(B.trunk,.03),c=at(B.trunk,.28),s=at(B.hips,-.04),calf=at(B.barel.shin,-.12),ankle=at(B.barel.shin,-.36);
  return {heads:(1.55+crown*SIZE)/((crown-f.floor)*SIZE),shoulders:2*(.235-inset(look)+arm[0]+arm[2]),waist:2*w[2],hips:2*s[2],chest:c[3]+c[4],middle:w[3]+w[4],seat:s[4]-s[1],small:w[4]-w[1],calf:calf[3]+calf[4],ankle:ankle[3]+ankle[4],
    nose:f.nose[2]+f.nose[5]+f.nose[8]-at(f.form,.062)[3],chin:at(f.form,.030)[3]-at(f.form,.046)[3],jaw:at(f.form,.050)[2]/at(f.form,.115)[2]}}

window.KosikaFigure={settle,inset,SHAPES,shapeOf,unshape,shaped,shapedNormal,ears,measure,loftAt,build,section,jawOf,feelOf,looseJaw,strands,looseCloth,sway,clothAt,hands,handOf,handSkin,HANDS,shapes,head,face,smoothNormal,SIZE};
})();
