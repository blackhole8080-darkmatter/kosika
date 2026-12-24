// Kosika's film figure: the body, head, hair and drawn face the film styles use.
//
// It is built for flat, hard-edged light. A cel tone shows every small lump, so the forms are few
// and planned: a rib cage, a waist, shoulders that slope off the neck, limbs that swell and taper,
// and hair in locks that each come to a point. The face is almost smooth, its light is taken from a
// simple egg, and what a viewer reads (lids, iris, brows, mouth) is drawn on it.
//
//   KosikaFigure.shapes(P, look, warrior)   round cones for software/sculpt.js to blend and bind
//   KosikaFigure.head(x, y, z, look)        distance and material in the head's own frame
//   KosikaFigure.face(dials)                the drawn features: filled strips and ink lines
//
// Materials are the sculpt's: 1 skin, 2 cloth, 3 trousers, 4 metal, 5 hair, 6 coat, 7 shirt, 8 shoes.
(function(){
const ap=(m,p)=>[m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]];
const TAU=Math.PI*2,SIZE=1.1; // the head is drawn a tenth larger than life, as heroes are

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
// with the index finger straightened by `point`. Frames on the forearm's axes: [joint, middle joint] a digit.
function digits(side,hand,point){const x=side==='l'?1:-1,shut=Math.max(0,hand),flat=Math.max(0,-hand),out=[];
  DIGITS.forEach((d,i)=>{let r1,r2;const at=[d.at[0]*x,d.at[1],d.at[2]];
    if(i<4){const p=i===3?point:0,rest=[30,25,20,14][i],bend=[34,31,27,22][i],a=(rest*(1-flat)-4*flat+(82-rest)*shut)*(1-p)+2*p,b=(bend*(1-flat)+3*flat+(104-bend)*shut)*(1-p)+6*p,f=d.fan*(.35+.75*flat-.35*shut)*(1-p*.8);
      r1=mul(rz(-x*a),rx(-f));r2=mul(r1,rz(-x*b))}
    else{const w=blendTo([-.40,-.80,.45],hand<0?d.open[0]:d.shut[0],Math.abs(hand)),v=blendTo([-.42,-.88,.22],hand<0?d.open[1]:d.shut[1],Math.abs(hand));r1=aim([w[0]*x,w[1],w[2]]);r2=aim([v[0]*x,v[1],v[2]])}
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
  if(k<0){for(let i=0;i<4;i++){const v=J[i][0];if(p[1]<v.t[1]+.004&&Math.abs(p[2]-v.t[2])<.0115){k=i;break}}if(k<0)return [fore,fore,1]}
  const d=DIGITS[k],r=J[k][0].r,q=p.map((v,i)=>v-J[k][0].t[i]),s=-(r[1]*q[0]+r[4]*q[1]+r[7]*q[2]),a='f'+side+k,step=(v,e,w)=>{const u=Math.max(0,Math.min(1,(v-e+w)/(2*w)));return u*u*(3-2*u)};
  return s<d.l[0]*.5?[a+'a',fore,step(s,0,.010)]:[a+'b',a+'a',step(s,d.l[0],.009)]}
const HANDS=['l','r'].flatMap(s=>DIGITS.flatMap((_,i)=>['f'+s+i+'a','f'+s+i+'b']));
// adds the joints of both hands to a pose; `how` gives {l:[hand,point], r:[hand,point]}, or nothing for the open hand
function hands(P,how){for(const s of ['l','r']){const F=P['fore_'+s],J=how?digits(s,...how[s]):splayed(s);J.forEach((d,i)=>d.forEach((m,j)=>{P['f'+s+i+'ab'[j]]={r:mul(F.r,m.r),t:ap(F,m.t)}}))}return P}
// What a hand does when no track says: a hand on a hilt is shut; a bent, guarding arm makes a fist; an arm thrown
// out opens the fingers; a hanging one is at rest.
function handOf(P,s,holds){if(holds)return [1,0];const A=P['arm_'+s].r,F=P['fore_'+s].r,C=P.chest.r,dot=(M,N)=>M[1]*N[1]+M[4]*N[4]+M[7]*N[7],soft=(v,a,b)=>{const u=Math.max(0,Math.min(1,(v-a)/(b-a)));return u*u*(3-2*u)};
  const bent=1-dot(A,F),out=1-dot(C,F);return [Math.max(-1,Math.min(1,soft(bent,.45,1.0)-soft(out,.35,.95)*(1-soft(bent,.25,.8)))),0]}

// ---- the cloth
// Where a point of cloth lies on its garment, so trims, patterns and folds can be painted on it and move with it:
// [metres round, metres from the trimmed edge, garment]. Garments: 1 the skirt, 2 the coat's front, 3 a sleeve,
// 4 trousers, 5 the sash's tails, 6 boots, 7 the coat's back (there: across, and up from the middle of the crest).
const LAPEL=[[.044,.505,.040],[.030,.44,.088],[-.010,.34,.110],[-.060,.20,.104],[-.090,.07,.082]];
function clothAt(P,mat,pool,part,p,look){
  const at=n=>{const m=P[n],d=p.map((v,i)=>v-m.t[i]);return [0,1,2].map(i=>m.r[i]*d[0]+m.r[3+i]*d[1]+m.r[6+i]*d[2])};
  if(pool===2){const q=at('root'),h=at(q[0]>0?'thigh_l':'thigh_r'),a=Math.atan2(q[0],q[2]),i=Math.max(0,Math.min(8,(Math.abs(a)/Math.PI-.16)/.84*8));return [a*.16,h[1]+(look&&look.robe?.375:.170)+.050*i/8+.020,1]}
  if(pool===1){const q=at('root');return [q[0]-.11,q[1]+.20,5]}
  if(mat===6&&/^(chest|root)$/.test(part)){const q=at('chest');if(q[2]<-.01)return [q[0],q[1]-.27,7];
    let best=9,u=0,run=0,side=1;for(let i=1;i<LAPEL.length;i++){const a=LAPEL[i-1],b=LAPEL[i],d=[b[0]-a[0],b[1]-a[1]],l=Math.hypot(...d),e=[q[0]-a[0],q[1]-a[1]],t=Math.max(i===1?-9:0,Math.min(i===LAPEL.length-1?9:1,(e[0]*d[0]+e[1]*d[1])/(l*l))),k=Math.hypot(e[0]-d[0]*t,e[1]-d[1]*t);if(k<best){best=k;u=run+t*l;side=d[0]*e[1]-d[1]*e[0]>0?1:-1}run+=l}
    return [u,best*side,2]}
  if(mat===6&&/^(arm|fore)_/.test(part)){const q=at('arm_'+part.slice(-1));return [Math.atan2(q[0],q[2])*.05,q[1]+.31,3]}
  if(mat===3){const s=part.slice(-1),q=at((/_[lr]$/.test(part)?'thigh_'+s:'root'));return [Math.atan2(q[0]*(s==='r'?-1:1),q[2])*.06,q[1]+.45,4]}
  if(mat===8&&/^shin_/.test(part)){const q=at(part);return [Math.atan2(q[0],q[2])*.05,-.172-q[1],6]}
  return [0,9,0]}

// Each shape: [material, from, to, radius, radius, blend, squash]. Blend is in thousandths of a
// metre when over 2. Squash [across, deep] flattens a round form: a chest is wider than it is deep. The last says what
// is meshed by itself: 1 the sash's tails, 2 the coat's skirt, 3 and 4 the hands.
function shapes(P,look,war){
  const S=[],R=P.root,C=P.chest,b=look.bulk||0,her=look.woman?1:0,g=(1.03+.09*b)*(1-.05*her),h=(1.10+.12*b)*(1-.10*her); // how heavy the trunk is, and the arms
  const add=(m,part,a,part2,c,ra,rb,k=24,sq,free)=>S.push([m,ap(part,a),ap(part2,c),ra,rb,k,sq,free]);
  const ring=(m,part,y,rx,rz,r,n=14,tilt=0,k=4)=>{for(let i=0;i<n;i++){const q=j=>{const a=j/n*TAU;return [Math.sin(a)*rx,y+tilt*Math.cos(a),Math.cos(a)*rz]};add(m,part,q(i),part,q(i+1),r,r,k)}};
  const top=war?1:6,sleeve=war?1:6,T=[1.24*g,.86*g];
  // the trunk: rib cage, waist, hips
  add(top,C,[0,.33,-.004],C,[0,.17,0],.118,.108,30,T);
  add(top,C,[0,.17,0],C,[0,-.03,.004],.105-.012*her,.090-.014*her,30,[1.18*g,.88*g]);
  if(her){add(top,C,[.052,.285,.066],C,[.062,.300,.050],.050,.046,30);add(top,C,[-.052,.285,.066],C,[-.062,.300,.050],.050,.046,30);add(6,R,[.062,-.015,-.02],R,[-.062,-.015,-.02],.098,.098,34)}
  add(war?3:6,R,[0,.08,.002],R,[0,-.02,0],.094,.108,30,[1.2*g,.92*g]);
  for(const [s,x] of [['l',1],['r',-1]]){const A=P['arm_'+s],F=P['fore_'+s],H=P['thigh_'+s],N=P['shin_'+s],O=P['foot_'+s];
    // the slope from neck to shoulder, the chest, the back
    add(top,C,[.028*x,.485,-.022],C,[.165*x,.425,-.012],.036*g,.042*g,28);
    add(top,C,[.055*x,.325,.050],C,[.120*x,.345,.036],.058*g,.046*g,war?14:26);
    add(top,C,[.118*x,.32,-.030],C,[.080*x,.13,-.016],.056*g,.046,28);
    add(top,C,[.150*x,.405,-.004],C,[.185*x,.400,-.002],.056*g,.054*g,28);
    // the arm: shoulder cap, upper arm, elbow, forearm, wrist
    add(sleeve,A,[-.022*x,-.004,0],A,[-.006*x,-.105,0],.060*h,.050*h,24);
    add(sleeve,A,[-.006*x,-.09,.004],A,[0,-.215,.004],.048*h,.043*h,24);
    add(sleeve,A,[0,-.21,.002],A,[0,-.31,0],.042*h,.037*h,24);
    add(sleeve,F,[0,.004,0],F,[.003*x,-.085,.003],.037*h,.042*h,20);
    add(sleeve,F,[.003*x,-.08,.003],F,[0,-.225,0],.041*h,.028*h,20);
    if(war){ // bare arms and chest carry their muscles, each a separate plane
      add(1,A,[.004*x,-.05,-.028],A,[.002*x,-.19,-.022],.032*h,.026*h,12);
      add(1,A,[-.002*x,-.105,.024],A,[0,-.205,.022],.029*h,.026*h,10);
      for(let i=0;i<3;i++)add(1,C,[.030*x,.215-i*.062,.074-i*.004],C,[.040*x,.200-i*.062,.070-i*.004],.030,.028,8);
      for(let i=0;i<3;i++)add(1,C,[.112*x,.215-i*.036,.046],C,[.128*x,.232-i*.036,.026],.018,.016,8);
      add(1,C,[.022*x,.418,.050],C,[.150*x,.440,.022],.010,.009,10);
    }
    // the hand is meshed by itself, open and finer than the body, and closed by its own joints
    for(const [a,c,ra,rb,k] of handForm(s))add(1,F,a,F,c,ra,rb,k,null,s==='l'?3:4);
    // forearm guards, and a cuff at each end of them
    if(look.robe&&!war)for(const r of [.040,.046])ring(7,F,-.205-(r-.040),r*h*.96,r*h*.96,.0075,14); // a robe has a turned-back cuff and no armour
    else if(!war||(look.jewellery||[]).includes('armbands')){
      add(4,F,[.002*x,-.090,.002],F,[0,-.215,0],.050*h,.036*h,8);
      for(const [y,r] of [[-.088,.050],[-.216,.037]])ring(war?2:7,F,y,r*h*.93,r*h*.93,.0085,14);}
    // the leg: thigh, knee, calf high on the shin, ankle
    if(war){ // wide trousers, gathered into the wraps below the knee
      add(3,H,[-.006*x,.005,0],H,[.012*x,-.20,.004],.086*g,.094*g,30);add(3,H,[.010*x,-.20,.004],H,[.004*x,-.44,.004],.094*g,.078,30);
      add(3,N,[.004*x,-.02,.002],N,[.004*x,-.17,-.006],.080,.082,26);add(3,N,[.004*x,-.17,-.006],N,[0,-.255,0],.080,.046,22);
      add(7,N,[0,-.24,0],N,[0,-.42,0],.049,.039,12);for(let i=0;i<4;i++)ring(7,N,-.265-i*.042,.046-.0025*i,.046-.0025*i,.0055,12,.010*(i%2?1:-1));
    }else{ // the top of the leg is the coat's own cloth, so nothing shows where the skirt parts
      add(6,H,[-.004*x,0,0],H,[0,-.10,.003],.078*g,.0755*g,28);const u=look.robe?6:3;add(u,H,[0,-.10,.003],H,[.004*x,-.20,.006],.0755*g,.073*g,28);add(u,H,[.004*x,-.20,.006],H,[0,-.45,.004],.076*g,.051*g,28);if(look.robe)add(3,H,[.002*x,-.35,.005],H,[0,-.45,.004],.063*g,.052*g,28);
      add(3,N,[0,.004,.006],N,[.003*x,-.13,-.010],.050*g,.054*g,22);add(3,N,[.003*x,-.13,-.010],N,[0,-.36,-.002],.053*g,.036,22);
      add(8,N,[.002*x,-.175,-.006],N,[0,-.42,-.002],.061,.045,14);ring(4,N,-.172,.058,.058,.010,14,.012);
      // the coat's skirt: its panels hang from the belt and ride on the thigh
      for(let i=0;i<9;i++){const a=(.16+i/8*.84)*Math.PI,q=[Math.sin(a),Math.cos(a)],l=(look.robe?-.375:-.170)-.050*(i/8); // from beside the front opening round to the back
        add(6,R,[q[0]*.108*x*g,.030,q[1]*.084*g],H,[(q[0]*(look.robe?.192:.166)-.095)*x,l,q[1]*(look.robe?.158:.140)],look.robe?.040:.032,look.robe?.026:.022,34,null,2)}
    }
    // the foot: heel, instep, ball, toe
    const f=war?1:8,y0=war?.0:.004;
    add(f,N,[0,-.41,0],O,[0,.006,.004],.040,.038,18);add(f,O,[0,-.002+y0,-.030],O,[0,-.006+y0,.02],.030,.034,18);
    add(f,O,[0,.022,.010],O,[.004*x,-.006+y0,.105],.036,.029,20);add(f,O,[.004*x,-.006+y0,.100],O,[.002*x,-.012+y0,.155],.029,.020,16);
    if(war)for(const z of [.03,.075])ring(8,O,.012,.036,.0,.007,8);
  }
  if(look.satchel){ // a courier's bag on the left hip, its strap across the chest and the back
    const q=[[-.120,.462,-.010],[-.095,.430,.062],[-.045,.345,.116],[.020,.235,.124],[.074,.115,.104],[.112,.015,.062],[.146,-.07,.022]],b=[[-.120,.462,-.010],[-.100,.420,-.075],[-.030,.300,-.118],[.045,.170,-.104],[.100,.030,-.060],[.146,-.07,-.022]];
    for(const w of [q,b])for(let i=1;i<w.length;i++)add(8,C,w[i-1].map((v,k)=>k===1?v:v*g),C,w[i].map((v,k)=>k===1?v:v*g),.0135,.0135,4);
    for(const y of [-.105,-.150,-.190])add(8,R,[.222,y,-.066],R,[.222,y,.066],.036,.036,18); // the bag
    add(2,R,[.238,-.088,-.066],R,[.238,-.088,.066],.032,.032,10);add(2,R,[.252,-.120,-.060],R,[.252,-.120,.060],.024,.024,10); // its flap
    add(4,R,[.272,-.150,0],R,[.270,-.166,0],.012,.010,4)}
  if(look.robe&&b>0)add(top,C,[0,.075,.040],R,[0,.075,.030],.098,.096,34,[1.2*g,.80*g]); // the weight of the years, over the belt
  if(look.shawl){ // a broad shawl from the left shoulder to the right hip, front and back, with an end thrown over the shoulder
    const F=[[.150,.468,.000],[.125,.425,.070],[.062,.330,.116],[-.018,.220,.124],[-.085,.110,.112],[-.132,.015,.062]],B=[[.150,.468,.000],[.130,.420,-.066],[.066,.320,-.112],[-.014,.205,-.112],[-.084,.100,-.092],[-.132,.015,-.040]];
    for(const w of [F,B])for(let j=-2;j<=2;j++){const o=v=>[(v[0]+.024*j)*g,v[1]+.019*j*(v[0]>.12?.35:1)+(v[0]>.12?.006:0),v[2]*(1-.05*Math.abs(j))*g*(j%2?.97:1.02)];for(let i=1;i<w.length;i++)add(2,C,o(w[i-1]),C,o(w[i]),.0175,.0175,7)}
    for(let j=0;j<3;j++){const x=.128+.030*j;add(2,C,[x*g,.462-.006*j,.030],C,[(x+.006)*g,.300,(.104-.022*j)*g],.0185,.0175,7);add(2,C,[(x+.006)*g,.300,(.104-.022*j)*g],C,[(x+.004)*g,.085+.020*j,(.112-.020*j)*g],.0175,.0195,7)}}
  // the neck
  add(1,C,[0,.44,-.012],P.head,[0,.055,-.008],.050*g,.044*g,20);
  // the belt and its sash, knotted at the left hip with two tails
  ring(2,R,.075,.118*g,.090*g,.021,20);ring(2,R,.048,.121*g,.093*g,.019,20,0);
  add(2,R,[.082,.062,.086],R,[.100,.052,.084],.026,.022,6);
  add(2,R,[.088,.05,.098],R,[.110,-.09,.162],.016,.020,6,null,1);add(2,R,[.110,-.09,.162],R,[.102,-.23,.180],.020,.010,6,null,1);
  add(2,R,[.094,.05,.096],R,[.138,-.07,.146],.014,.017,6,null,1);add(2,R,[.138,-.07,.146],R,[.150,-.17,.160],.017,.008,6,null,1);
  if(war){ // a shoulder belt over bare skin
    const q=[[.115,.445,.026],[.080,.385,.092],[.010,.275,.116],[-.060,.165,.106],[-.105,.06,.070]];
    for(let i=1;i<q.length;i++)add(2,C,q[i-1].map(v=>v*g**.5),C,q[i].map(v=>v*g**.5),.019,.019,4);
  }else{ // a standing collar, open at the throat, the shirt under it, and the coat's crossed edge
    for(let i=0;i<13;i++){const q=j=>{const a=.62+j/13*(TAU-1.24);return [Math.sin(a)*.062,.500+.022*(1-Math.cos(a))*.5,-.010+Math.cos(a)*.060]};add(7,C,q(i),C,q(i+1),.014,.014,4)}
    const l=[[.044,.505,.040],[.030,.44,.088],[-.010,.34,.110],[-.060,.20,.104],[-.090,.07,.082]],r=[[-.044,.505,.040],[-.032,.44,.088],[-.004,.365,.112]];
    for(const q of [l,r])for(let i=1;i<q.length;i++)add(7,C,q[i-1],C,q[i],.0105,.0105,4);
    add(6,C,[0,.475,-.050],C,[0,.40,-.050],.036,.050,28);
    add(1,C,[0,.47,.020],C,[0,.425,.066],.024,.012,10);
    for(const x of [1,-1]){ // shoulder guards: two plates that ride on the arm
      const A=P['arm_'+(x>0?'l':'r')];if(x<0||her||look.robe)continue;
      add(4,A,[-.040*x,.012,0],A,[-.004*x,-.030,0],.066*h,.063*h,8);add(4,A,[-.012*x,-.045,0],A,[-.002*x,-.098,0],.062*h,.058*h,3);ring(2,A,-.100,.056*h,.056*h,.0075,14)}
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
// a lock of hair: a curve that leaves the scalp full and ends in a point
function lock(a,m,b,r,n=8){const at=u=>a.map((v,i)=>v*(1-u)*(1-u)+2*m[i]*u*(1-u)+b[i]*u*u),w=u=>r*(.72+.9*u*(1-u))*(1-u**2.2)+.0016,o=[];
  for(let i=0;i<n;i++)o.push(cap(at(i/n),at((i+1)/n),w(i/n),w((i+1)/n)));
  let lo=[9,9,9],hi=[-9,-9,-9];for(const p of [a,m,b])p.forEach((v,i)=>{lo[i]=Math.min(lo[i],v-r*1.1);hi[i]=Math.max(hi[i],v+r*1.1)});return {o,lo,hi}}
const both=(a,m,b,r)=>[lock(a,m,b,r),lock([-a[0],a[1],a[2]],[-m[0],m[1],m[2]],[-b[0],b[1],b[2]],r)];
const FRINGE=[lock([-.050,.232,.035],[-.088,.215,.080],[-.080,.138,.080],.023),lock([-.030,.243,.040],[-.056,.236,.116],[-.050,.146,.104],.023),
  lock([-.008,.247,.040],[-.014,.246,.130],[-.024,.140,.113],.021),lock([.012,.247,.040],[.022,.244,.132],[.004,.126,.117],.019),
  lock([.030,.243,.040],[.054,.234,.118],[.034,.147,.110],.022),lock([.050,.232,.035],[.088,.215,.082],[.070,.142,.092],.023)];
const HAIR={
  spiky:[...FRINGE,...both([.074,.185,.020],[.100,.150,.040],[.080,.072,.044],.017),
    lock([-.030,.236,.052],[-.056,.292,.040],[-.120,.262,-.050],.037),lock([-.012,.242,.056],[-.018,.304,.040],[-.062,.306,-.080],.038),lock([.010,.242,.056],[.022,.306,.036],[.034,.316,-.088],.038),lock([.032,.236,.052],[.062,.292,.036],[.122,.268,-.058],.037),
    lock([-.020,.236,.0],[-.036,.312,-.044],[-.078,.300,-.128],.036),lock([.018,.236,.0],[.036,.316,-.050],[.074,.300,-.140],.036),
    lock([.020,.232,-.050],[.040,.292,-.110],[.052,.268,-.176],.034),lock([-.030,.226,-.050],[-.060,.276,-.110],[-.080,.240,-.172],.033),
    ...both([.070,.205,-.020],[.120,.210,-.050],[.136,.158,-.100],.028),...both([.060,.170,-.070],[.098,.150,-.130],[.098,.082,-.158],.029),
    lock([0,.190,-.085],[.006,.190,-.160],[.012,.110,-.186],.032),...both([.036,.110,-.080],[.050,.060,-.120],[.046,.004,-.108],.024),lock([0,.110,-.090],[0,.050,-.128],[-.004,-.010,-.112],.024)],
  short:[...both([.045,.232,.030],[.080,.222,.075],[.074,.165,.082],.021),...both([.018,.246,.035],[.032,.246,.112],[.030,.176,.108],.021),lock([0,.247,.035],[0,.25,.118],[-.006,.172,.112],.019),
    ...both([.074,.180,.015],[.092,.150,.030],[.080,.100,.036],.014),...both([.04,.236,-.01],[.062,.272,-.05],[.074,.236,-.12],.030),lock([0,.246,0],[0,.292,-.05],[0,.256,-.13],.032),...both([.045,.13,-.075],[.062,.08,-.112],[.05,.03,-.1],.022)],
  topknot:[lock([0,.246,-.040],[0,.300,-.058],[0,.292,-.062],.030),lock([0,.285,-.060],[.020,.345,-.085],[.056,.322,-.150],.024),lock([0,.285,-.062],[-.018,.350,-.100],[-.040,.300,-.176],.025),lock([0,.280,-.066],[.004,.320,-.130],[.008,.246,-.186],.026),
    lock([.052,.222,.050],[.092,.205,.080],[.080,.118,.078],.010),lock([-.058,.218,.046],[-.096,.190,.070],[-.084,.098,.066],.012),]};
HAIR.long=[...FRINGE,...both([.074,.19,.02],[.108,.13,.045],[.082,-.02,.040],.021),...both([.04,.238,0],[.07,.285,-.04],[.095,.22,-.12],.034),lock([0,.246,0],[0,.305,-.05],[0,.24,-.14],.036),
  ...both([.066,.18,-.05],[.118,.10,-.09],[.088,-.045,-.085],.032),...both([.03,.15,-.09],[.05,.05,-.15],[.04,-.05,-.12],.034),lock([0,.16,-.09],[0,.06,-.16],[0,-.05,-.13],.034)];
HAIR.braid=HAIR.long;
HAIR.turban=[...both([.076,.165,.012],[.088,.140,.026],[.079,.100,.034],.012),...both([.050,.120,-.076],[.060,.085,-.108],[.050,.045,-.098],.020)]; // what shows below the cloth
const TAIL=[cap([.030,.200,-.110],[.056,.110,-.150],.020,.026),cap([.056,.110,-.150],[.064,.020,-.150],.026,.012)],LONG=[cap([0,.045,.052],[0,-.020,.066],.042,.036),cap([0,-.020,.066],[.004,-.088,.070],.036,.006)];
const SKULL=[0,.162,-.014,.084,.099,.101],JAW=cap([0,.105,.006],[0,.036,.058],.064,.0185),JAWN=cap([0,.105,.006],[0,.030,.060],.060,.0155),CORNER=cap([.046,.078,.008],[.022,.040,.050],.022,.018);
const CHEEK=cap([.040,.092,.046],[.016,.048,.064],.0225,.0175),NOSE=cap([0,.122,.084],[0,.0875,.1035],.0055,.0072),EAR=cap([.082,.128,-.012],[.080,.095,-.004],.014,.010);
// Only the locks near a block of space matter to it: name the block, and the rest are skipped until the next.
let live=null;
function near(lo,hi,look){if(!lo){live=null;return}const g=.03;live=(HAIR[look.hair]||HAIR.short).filter(k=>[0,1,2].every(i=>k.lo[i]-g<hi[i]/SIZE&&k.hi[i]+g>lo[i]/SIZE))}
function head(x,y,z,look){x/=SIZE;y/=SIZE;z/=SIZE;
  const ex=Math.abs(x),heavy=(look.bulk||0)>0;
  let d=ell(x,y-SKULL[1],z-SKULL[2],SKULL[3],SKULL[4],SKULL[5]);
  d=smin(d,ell(x,y-.122,z-.022,.069,.082,.074),.03);      // the plane of the face
  d=smin(d,ball(x,y,z,heavy?JAW:JAWN),.028);
  d=smin(d,ball(ex,y,z,CORNER)+(heavy?0:.004),.022);      // the corner of the jaw
  d=smin(d,ell(ex-.043,y-.098,z-.048,.024,.020,.026),.028); // cheekbone
  d=smin(d,ball(ex,y,z,CHEEK),.026);                        // and the plane from it to the chin
  d=smax(d,-ell(ex-.036,y-.121,z-.112,.024,.014,.018),.014); // the eye sits a little back
  d=smin(d,ball(x,y,z,NOSE),.010);
  d=smin(d,ell(x,y-.061,z-.066,.027,.021,.023),.022);d=smin(d,ell(x,y-.0545,z-.0835,.015,.006,.007),.008); // the mouth's own fullness, then the lower lip
  d=smin(d,ball(ex,y,z,EAR),.006);d=smax(d,-ell(ex-.094,y-.114,z+.002,.007,.013,.009),.004);
  let h=1e9;
  if(look.hair!=='none'){
    h=smax(ell(x,y-SKULL[1]-.002,z-SKULL[2],.092,.107,.110),(.122+.80*z-y)/1.28,.008);   // the scalp, cut to the hairline
    if(look.hair==='topknot'){h+=.0016*Math.cos(Math.atan2(x,.262-y)*26)*Math.min(1,Math.max(0,(y-.13)/.05))}   // combed back in strands
    for(const k of live||HAIR[look.hair]||HAIR.short){if(x<k.lo[0]-.02||x>k.hi[0]+.02||y<k.lo[1]-.02||y>k.hi[1]+.02||z<k.lo[2]-.02||z>k.hi[2]+.02)continue;let q=1e9;for(const c of k.o)q=Math.min(q,ball(x,y,z,c));h=smin(h,q,.007)}}
  const fh=look.facial_hair;
  if(fh==='full_beard'||fh==='short_beard'||fh==='goatee'){const g=fh==='full_beard'?.011:.005;let b=smin(ball(x,y,z,JAW),ball(ex,y,z,CORNER),.02)-g;
    b=smax(b,y-.078-.9*Math.max(0,ex-.03),.01);b=smax(b,-z-.004,.012);b=smax(b,-ell(x,y-.058,z-.092,.021,.010,.03),.006);if(fh==='goatee')b=smax(b,ex-.024,.008);if(look.long_beard){let c=1e9;for(const q of LONG)c=smin(c,ball(x*(1-.10*Math.cos(y*70)),y,z,q),.012);b=smin(b,c+.0016*Math.cos(x*420+y*60),.020);b=smax(b,-ell(x,y-.058,z-.100,.021,.010,.03),.006)}h=Math.min(h,b)}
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
const MO=cap([.004,.070,.093],[.026,.060,.082],.006,.003);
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
const jawOf=(open,brow,smile)=>unit(open)*(.0085+.0035*unit(-brow)+.002*unit(smile));
function face(d){
  const strips=[],lines=[],K=SIZE,N=10,at=(x,y)=>[x*K,y*K],fierce=(d.look.face||{}).brow==='heavy'?1:d.look.woman?.15:.45,small=(d.look.bulk||0)>0?.86:d.look.woman?1.12:1;
  const strip=(a,b,col,dz)=>strips.push({a:a.map(p=>at(...p)),b:b.map(p=>at(...p)),col,dz}),line=(p,w)=>lines.push({pts:p.map(q=>at(...q)),w});
  const shut=unit(d.blink),sm=d.smile,br=d.brow,op=unit(d.open),wd=Math.max(-1,Math.min(1,d.wide||0)),gaze=d.gaze||[0,0];
  const anger=unit(-br)*(1-unit(sm*2)),grief=unit(-sm*1.4)*unit(br*3),shock=unit((br-.45)*2)*(1-unit(sm*1.5)),joy=unit((sm-.72)/.28);
  for(const s of [-1,1]){
    const cx=.0345*s,cy=.1175,w=.0215,h=.0165*small*(1-shut)*(1+.34*unit(br)*(1-grief))*(1-.30*unit(sm))*(1-joy*.95);
    // u runs from the inner corner (-1) to the outer (1). The lid peaks early and the outer corner sits higher
    const X=u=>cx+u*w*s,bow=u=>Math.max(0,1-u*u),tilt=u=>.0022*u-.0030*grief*u,
      up=u=>cy+tilt(u)+h*(.92*Math.pow(bow(u),.62)*(1-.16*u)*(1-.12*anger)-.42*anger*(1-u)*.5*Math.pow(bow(u),.5)-.26*grief*(1+u)*.5*bow(u))-.0022*fierce*(1-u)*bow(u),
      lo=u=>cy+tilt(u)-h*(.52-.20*anger-.22*unit(sm)+.10*shock)*Math.pow(bow(u),.8)*(1+.18*u),us=[];
    for(let i=0;i<=N;i++)us.push(i/N*2-1);
    if(h>.0028){
      strip(us.map(u=>[X(u),up(u)]),us.map(u=>[X(u),lo(u)]),d.white,.0012);
      strip(us.map(u=>[X(u),up(u)]),us.map(u=>[X(u),Math.max(lo(u),up(u)-.0042-.0012*anger)]),mix(d.white,d.skin,.55),.0016); // the lid's shadow on the eye
      const ic=[cx-.0008*s+gaze[0]*.0068,cy+h*(.20-.14*anger)+gaze[1]*.0042],r=.0118*small*(1-.24*shock-.10*anger),disc=(q,ox,oy,col,dz,ry=1.12)=>{const a=[],b=[];for(let i=0;i<=N;i++){const v=i/N*2-1,x=Math.min(cx+w*.97,Math.max(cx-w*.97,ic[0]+ox+v*q)),k=Math.sqrt(Math.max(0,1-v*v))*q*ry,u=Math.max(-1,Math.min(1,(x-cx)/w*s));
        const hi=Math.min(ic[1]+oy+k,up(u)),l=Math.max(ic[1]+oy-k,lo(u));a.push([x,Math.max(hi,l)]);b.push([x,l])}strip(a,b,col,dz)};
      disc(r,0,0,mix(d.iris,d.ink,.62),.0020);disc(r*.84,0,-r*.10,d.iris,.0024);disc(r*.62,0,-r*.42,mix(d.iris,[1,1,1],.38),.0028,.8);disc(r*(.40-.10*shock),0,r*.06,d.pupil,.0032,1.2);
      disc(r*.27,-r*.38,r*.46,[1,1,1],.0040);disc(r*.13,r*.36,-r*.44,[1,1,1],.0040);
      if(grief>.4)disc(r*.30,r*.10,-r*.62,mix(d.iris,[1,1,1],.75),.0036,.5); // wet eyes
      // the upper lid: a brush stroke, thick toward the outside, with a flick past the corner
      const U=[...us,1.16],t=u=>(.0016+.0030*Math.pow((u+1)/2,1.2)*(u>1?0:1))*(1+.35*anger);
      strip(U.map(u=>[X(u),(u>1?cy+tilt(1)+.0030:up(u))+t(u)]),U.map(u=>[X(u),(u>1?cy+tilt(1)+.0026:up(u))-.0008]),d.ink,.0046);
      line(us.slice(4-Math.round(3*anger)).map(u=>[X(u),lo(u)]),1.3+.5*anger);
      if(anger<.6)line(us.slice(2,9).map(u=>[X(u*.95),up(u)+.0068+.0008*u]),1.0); // the fold above it
      if(sm>.3)line(us.slice(3,9).map(u=>[X(u*.8),lo(u)-.0050-.001*bow(u)]),.9);  // a smile lifts the cheek under the eye
    }else{const arc=joy>.3||sm>.3?.0095:-.0045;strip(us.map(u=>[X(u*1.02),cy-.002+arc*bow(u)+.0012*u+.0014+.0012*bow(u)]),us.map(u=>[X(u*1.02),cy-.002+arc*bow(u)+.0012*u-.0006]),d.ink,.0040);
      for(const u of arc<0?[.35,.7]:[.85])line([[X(u),cy-.002+arc*bow(u)],[X(u+.16),cy-.0055+arc*bow(u)+(arc>0?.006:0)]],1.4)}
    // the brow: thick by the nose, a point at the temple
    const by=.1405+(br>0?.0115*br:.0050*br)-.0015*anger,inner=-.0052*fierce*(1-grief)-.0078*anger+.0105*grief,bt=[],bb=[];
    for(let i=0;i<=8;i++){const v=i/8,x=s*(.0125-.0022*anger+(.0475+.0022*anger)*v),y=by+inner*(1-v)*(1-v)+(.0075+.0040*shock-.0030*anger-.0035*grief)*Math.sin(v*2.3)-(.0015+.0060*grief)*v,k=(.0040+.0012*fierce+.0010*anger)*(1-v*.92)*Math.min(1,.55+v*3);bt.push([x,y+k]);bb.push([x,y-k])}
    strip(bt,bb,mix(d.hair,d.ink,d.look.old?.22:.74),.0030);
    if(d.look.old){ // the years: lines out from the eye, one under it, and a crease across the brow
      for(const [a,b] of [[.0045,.0085],[.0005,.0015],[-.0035,-.0070]])line([[s*.0590,cy+a*.6],[s*.0665,cy+b]],1.0);
      line([[s*.0215,cy-.0165],[s*.0340,cy-.0200],[s*.0470,cy-.0165]],1.0);line([[s*.0060,.1660],[s*.0240,.1690+.004*br],[s*.0420,.1650]],1.0);line([[s*.0205,.0850],[s*.0285,.0750],[s*.0310,.0660]],1.1)}
    if(anger>.45){line([[.0050*s,.1330],[.0068*s,.1395],[.0052*s,.1450]],1.0+.8*anger);line([[.0085*s,.0985],[.0125*s,.1015],[.0150*s,.1000]],.8+.5*anger)} // the knot between the brows, the nose drawn up
    if(grief>.4)line([[.0070*s,.1560],[.0150*s,.1590],[.0220*s,.1575]],1.0);
    if(sm>.45||(anger>.5&&op>.05))line([[.0215*s,.0830],[.0275*s,.0740],[.0290*s,.0655]],1.0); // the fold from nose to mouth
  }
  // the nose: its shadow falls away from the light, one short stroke under it, a breath of the bridge
  const q=-(d.lit||-1),bridge=[[.0015,.1080],[.0030,.0980],[.0052,.0890],[.0060,.0835],[.0010,.0790]],fall=[[.0032,.1080],[.0078,.0975],[.0128,.0880],[.0118,.0800],[.0040,.0752]];
  strip(bridge.map(([x,y])=>[x*q,y]),fall.map(([x,y])=>[x*q,y]),d.dark,.0010);
  line([[-.0050-.0012*anger,.0815+.0010*anger],[.0010,.0795],[.0050+.0012*anger,.0822+.0010*anger]],1.4+.4*anger);
  // the mouth. Its corners, how wide it is and how it opens all follow the feeling
  const snarl=anger*unit((op-.03)*9)*(1-unit((op-.35)*4)),mw=.0200*(1+.30*unit(sm)+.10*op+.22*snarl)*(1-.62*shock*op)*(1-.16*grief)*(wd<0?1+.46*wd:1+.16*wd),drop=op*(.0235+.0050*anger+.0030*joy),J=jawOf(op,br,sm)/K,
    cur=u=>MOUTH+sm*.0078*u*u*(1+.2*joy)-.0040*anger*u*u+.0012*Math.cos(u*6)*(1-u*u)*(1-op),T=[],B=[];
  for(let i=0;i<=N;i++){const u=i/N*2-1,box=snarl>.3?Math.pow(1-u**4,.6):Math.pow(1-u*u,.7-.25*joy);
    T.push([u*mw,cur(u)+(snarl*.0035+(.0052*shock+.0030*anger*(1-snarl))*op)*box]);B.push([u*mw,cur(u)-(drop+snarl*.0040)*box])}
  if(op>.04){const inner=T.map((p,i)=>i),clampTo=(y,i)=>Math.max(y,B[i][1]);
    strip(T,B,mix([.42,.08,.10],d.ink,.40),.0016);
    if(drop>.009){const c=B[N/2][1];strip(T.slice(2,-2).map(([x],i)=>[x*.86,clampTo(c+drop*.42*(1-((i+2)/N*2-1)**2),i+2)]),B.slice(2,-2).map(([x,y])=>[x*.86,y]),[.80,.33,.34],.0019)} // the tongue
    if(snarl>.3){const m=inner.map(i=>(T[i][1]+B[i][1])/2);strip(T.slice(1,-1).map(([x,y])=>[x,y-.0008]),B.slice(1,-1).map(([x,y])=>[x,y+.0008]),[.95,.93,.90],.0022);line(m.slice(1,-1).map((y,i)=>[T[i+1][0],y]),1.2);for(const i of [3,4,5,6,7])line([[T[i][0],T[i][1]-.001],[T[i][0],B[i][1]+.001]],.7)} // teeth set together
    else strip(T.slice(1,-1).map(([x,y])=>[x*.96,y-.0002]),T.slice(1,-1).map(([x,y],i)=>[x*.96,clampTo(y-.0046-.0012*joy,i+1)]),[.97,.95,.92],.0022);
    line(B,1.7)}
  line(T,2.0+.5*anger);
  if(sm>.25||anger>.4)for(const s of [-1,1])line([[s*mw*.97,cur(1)+.0002],[s*(mw+.0026),cur(1)+(sm>.25?.0022:-.0030)]],1.6); // the corners, pulled up or down
  const under=MOUTH-.0100-drop-snarl*.003;line([[-.0070,under],[.0070,under]],1.0);
  return {strips,lines,jaw:J*K,from:MOUTH*K}}
// how far a point of the head goes with the chin when the jaw drops: none above the mouth, none at the nape
const step01=(a,b,v)=>{const t=unit((v-a)/(b-a));return t*t*(3-2*t)};
const looseJaw=(x,y,z)=>[3,step01(.066,.040,y/SIZE)*step01(.004,.040,z/SIZE)*step01(.075,.040,Math.abs(x)/SIZE)];

// ---- what hangs loose: hair, the sash's tails, the coat's skirt
//
// Each hangs on a damped spring from the part that carries it, so it is late when that part starts,
// swings past when it stops, and settles. The spring is run over the last second before the frame
// asked for, from the pose itself, so any frame can be drawn alone and always comes out the same.
//
// how freely a vertex swings: [which, 0 at the root to 1 at the tip]. (x, y, z) is in the rest pose,
// from the root joint for cloth and from the head joint for hair.
function looseHair(x,y,z,look){x/=SIZE;y/=SIZE;z/=SIZE;
  // every piece of every lock near the point has a say, by how close it is, so the swing changes smoothly
  let s=0,w=1e-6;for(const k of HAIR[look.hair]||HAIR.short){const n=k.o.length,a=k.o[0],b=k.o[n-1];
    if(x<k.lo[0]-.03||x>k.hi[0]+.03||y<k.lo[1]-.03||y>k.hi[1]+.03||z<k.lo[2]-.03||z>k.hi[2]+.03)continue;
    const reach=Math.min(1,Math.hypot(b[0]+b[3]-a[0],b[1]+b[4]-a[1],b[2]+b[5]-a[2])/.17);
    k.o.forEach((c,i)=>{const t=Math.max(0,Math.min(1,((x-c[0])*c[3]+(y-c[1])*c[4]+(z-c[2])*c[5])*c[6])),e=Math.exp(-Math.max(0,ball(x,y,z,c)+.004)/.006);
      s+=e*reach*Math.max(0,((i+t)/n-.2)/.8)**1.6;w+=e})}
  // the fringe is short and lies on the brow: it only stirs
  return [0,s/w*Math.min(1,Math.max(.22,(.075-z)/.07))]}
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

window.KosikaFigure={jawOf,looseJaw,looseHair,looseCloth,sway,clothAt,hands,handOf,handSkin,HANDS,shapes,head,near,face,smoothNormal,SIZE};
})();
