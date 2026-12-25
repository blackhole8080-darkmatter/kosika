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
function sdTorus(x,y,z,R,r){const q=Math.hypot(x,z)-R;return Math.hypot(q,y)-r}
// the head in its own frame: [distance, material] (1 skin, 4 gold, 5 hair).
// Face structure, haircut, beard, moustache and jewellery are named styles
// from the character kit (see KIT below).
function head(x,y,z,war,hairC,look){
  if(look.film)return window.KosikaFigure.head(x,y,z,look);
  const F=look.face||{};const ex=Math.abs(x);
  const skull=ell(x,y-.15,z+.012,.086,.103,.1);
  let d=smin(skull,rcone(x,y,z,JAW[war?1:0]),.045);
  // jaw: a square jaw grows its corners, a narrow one is pared, a round one softened
  if(F.jaw==='square')d=smin(d,ell(ex-.052,y-.045,z-.03,.026,.03,.04),.02);
  if(F.jaw==='narrow')d=smax(d,ex-.062+.25*(.1-y),.02);
  if(F.jaw==='round')d=smin(d,ell(x,y-.05,z-.03,.07,.05,.055),.03);
  const brow=F.brow==='heavy'?BROW_H:BROW;
  d=smin(d,rcone(ex,y,z,brow),.02);
  const ck=F.cheekbones==='high'?[.05,.108,.062,.03,.017,.022,.018]:[.048,.1,.06,.028,.02,.024,.025];
  d=smin(d,ell(ex-ck[0],y-ck[1],z-ck[2],ck[3],ck[4],ck[5]),ck[6]);
  d=smin(d,ell(ex-.085,y-.12,z+.008,.012,.026,.017),.008); // the ears
  if(F.anime){ // an anime face: a small nose, a pointed chin; the eyes and mouth are drawn on, not carved
    d=smin(d,rcone(x,y,z,NOSES.small),.012);d=smin(d,ell(x,y-.03,z-.062,.022,.022,.02),.03);d=smax(d,ex-.075+.3*(.09-y)*(y<.09?1:0),.02)}
  else{
  d=smin(d,rcone(x,y,z,NOSES[F.nose]||NOSES.straight),.012);
  d=smin(d,ell(ex-.009,y-.091,z-.103-(F.nose==='big'?.004:0),.009*(F.nose==='big'?1.3:F.nose==='small'?.8:1),.007,.008),.008);
  d=smin(d,ell(x,y-.058,z-.093,.021,.008,.01),.01);
  d=Math.max(d,-ell(ex-.036,y-.127,z-.098,.02,.012,.014));
  d=smin(d,ell(x,y-.046,z-.09,.017,.007,.009),.008);}
  // hair: the cap (cut round the face), then the cut's own locks
  const cap=ell(x,y-.16,z+.02,.095,.11,.112);
  const cut=Math.min(ell(x,y-.05,z-.13,.105,.135,.11),sdBox(x,y-.04,z-.1,.12,.06,.1));
  let hr=look.hair==='none'?1e9:Math.max(cap,-cut);
  if(look.hair==='spiky')for(const s of SPIKES)hr=smin(hr,rcone(x,y,z,s),.014); // anime locks: tapered spikes from the crown
  if(look.hair==='topknot'){hr=smin(hr,ell(x,y-.262,z+.035,.038,.034,.038),.02);hr=smin(hr,sdTorus(x,y-.245,z+.035,.032,.008),.01)}
  if(look.hair==='braid'){let px=0,py=.15,pz=-.1;for(let i=0;i<7;i++){const ny=.12-i*.045,nz=-.115-i*.004;hr=smin(hr,ell(x-px*0,y-ny,z-nz,.022-.0015*i,.026,.02-.0012*i),.008)}}
  for(const c of hairC)hr=smin(hr,rcone(x,y,z,c),.025);
  // facial hair: a beard is the jaw grown outward, cut away round the lips
  const fh=look.facial_hair;
  if(fh==='full_beard'||fh==='short_beard'){const g=fh==='full_beard'?.01:.0045;
    let bd=rcone(x,y,z,JAW[1])-g;
    bd=smax(bd,y-0.098,0.012);bd=smax(bd,-z-0.015,0.015);
    bd=smax(bd,-ell(x,y-0.051,z-0.1,0.02,0.011,0.03),0.006);
    hr=smin(hr,bd,0.012)}
  if(fh==='goatee'){let g=ell(x,y-.03,z-.078,.024,.03,.022);g=smax(g,-ell(x,y-0.051,z-0.1,0.02,0.011,0.03),0.006);hr=smin(hr,g,.01)}
  const mo=MOUS[look.moustache];
  if(mo)for(const c of mo)hr=smin(hr,rcone(ex,y,z,c)-.0015,.006);
  let m=hr<d?[hr,5]:[d,1];
  // jewellery in gold
  const J=look.jewellery||[];let gd=1e9;
  if(J.includes('earrings'))gd=Math.min(gd,sdTorus(ex-.09,z+.004,y-.082,.011,.0028));
  if(J.includes('nose_ring'))gd=Math.min(gd,sdTorus(x-.012,z-.1,y-.088,.008,.0018));
  if(J.includes('headband')||J.includes('crown')){
    // a band round the head, tilted to sit on the brow in front
    const yy=y-.19-(z*.25),band=Math.max(Math.abs(yy)-.012,Math.abs(ell(x,0,z+.012,.099,1,.113))-.004);
    gd=Math.min(gd,band);
    if(J.includes('crown'))for(let i=-2;i<=2;i++){const a=i*.42,cx=Math.sin(a)*.1,cz=Math.cos(a)*.108-.012;gd=Math.min(gd,rcone(x,y,z,cone([cx,.2+cz*.25,cz],[cx*1.02,.25+cz*.25+(i===0?.02:0),cz*1.02],.012,.002)))}
  }
  if(gd<m[0])m=[gd,4];
  return m;
}
// spiky anime hair: a fringe over the brow, locks up and back from the crown, wings over the ears
const SPIKES=[[[-.03,.225,.06],[-.05,.165,.118]],[[.03,.225,.06],[.052,.168,.116]],[[0,.235,.065],[.008,.16,.122]],[[-.06,.21,.04],[-.1,.15,.08]],[[.06,.21,.04],[.1,.15,.08]],
  [[0,.25,0],[.02,.32,-.05]],[[.05,.235,-.01],[.115,.285,-.05]],[[-.05,.235,-.01],[-.115,.285,-.05]],[[.08,.19,-.03],[.14,.14,-.06]],[[-.08,.19,-.03],[-.14,.14,-.06]],
  [[0,.21,-.09],[0,.17,-.19]],[[.05,.2,-.08],[.1,.15,-.17]],[[-.05,.2,-.08],[-.1,.15,-.17]],[[0,.24,-.06],[0,.29,-.15]]].map(([a,b2])=>cone(a,b2,.034,.004));
const JAW=[cone([0,.11,0],[0,.025,.06],.078,.026),cone([0,.11,0],[0,.025,.06],.078,.03)];
const BROW=cone([0,.152,.083],[.045,.152,.078],.014,.011),BROW_H=cone([0,.154,.086],[.047,.153,.08],.018,.014);
const MOUS={thick:[cone([0.004,0.066,0.1],[0.03,0.055,0.088],0.008,0.005)],thin:[cone([0.004,0.067,0.101],[0.026,0.06,0.092],0.004,0.003)],
  handlebar:[cone([0.004,0.066,0.1],[0.034,0.06,0.086],0.007,0.005),cone([0.034,0.06,0.086],[0.046,0.074,0.07],0.005,0.003)]};
const NOSES={straight:cone([0,.142,.092],[0,.093,.112],.008,.013),small:cone([0,.138,.092],[0,.097,.107],.007,.011),
  big:cone([0,.144,.093],[0,.09,.118],.009,.016),hooked:cone([0,.145,.094],[0,.096,.118],.009,.012)};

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
const EYES={brown:[.36,.19,.10],hazel:[.45,.33,.14],green:[.20,.42,.26],grey:[.44,.48,.52],blue:[.20,.38,.62],black:[.12,.09,.09]};
const CLOTH={red:[.55,.08,.12],saffron:[.85,.42,.08],indigo:[.14,.16,.42],white:[.8,.78,.72],black:[.08,.07,.08],green:[.12,.32,.18],gold:[.75,.55,.18]};
// The character kit: every choice by name. KIT lists what each slot takes.
const KIT={jaw:['narrow','square','round'],cheekbones:['low','high'],nose:['small','straight','big','hooked'],brow:['soft','heavy'],
  hair:['long','short','spiky','topknot','braid','none'],facial_hair:['none','stubble','goatee','short_beard','full_beard'],
  moustache:['none','thin','thick','handlebar'],jewellery:['earrings','necklace','armbands','headband','crown','nose_ring']};
function words(text){
  const w=' '+String(text||'').toLowerCase().replace(/[^a-z ]/g,' ').replace(/mustache/g,'moustache')+' ',has=k=>w.includes(' '+k+' ');
  const L={muscle:.8,bulk:0,hair:'long',facial_hair:'full_beard',moustache:'thick',face:{},jewellery:['necklace','armbands'],skin:SKIN.brown,cloth:CLOTH.red,trousers:[.16,.14,.2],hairC:[.08,.05,.06]};
  if(has('broad')||has('mighty')||has('giant')||has('huge')){L.muscle=1.15;L.bulk=1}
  if(has('strong')||has('warrior'))L.muscle=Math.max(L.muscle,.9);
  if(has('lean')||has('slim')||has('young')||has('scout')){L.muscle=.45;L.bulk=-.6}
  L.said={}; // colours the words name, which the film styles mix into their own
  if(has('old')||has('elder')||/ gr[ae]y (?!eyes )/.test(w)){L.said.hair=[.86,.84,.88];L.said.eyes=[.42,.24,.12];L.old=has('old')||has('elder');L.hairC=[.55,.53,.5];L.muscle=Math.min(L.muscle,.5)}
  // facial hair
  if(has('clean')||has('shaven')||has('beardless')){L.facial_hair='none';L.moustache='none'}
  if(has('stubble'))L.facial_hair='stubble';
  if(has('goatee'))L.facial_hair='goatee';
  if(w.includes('short beard')||w.includes('trimmed beard'))L.facial_hair='short_beard';
  if(w.includes('full beard')||w.includes('long beard'))L.facial_hair='full_beard';
  if(w.includes('no moustache'))L.moustache='none';else if(has('handlebar'))L.moustache='handlebar';else if(w.includes('thin moustache'))L.moustache='thin';else if(has('moustache'))L.moustache='thick';
  // hair
  if(has('bald'))L.hair='none';else if(has('topknot')||has('bun'))L.hair='topknot';else if(has('braid')||has('braided'))L.hair='braid';else if(has('spiky')||w.includes('spiky hair'))L.hair='spiky';else if(w.includes('short hair'))L.hair='short';else if(w.includes('long hair'))L.hair='long';
  // face
  if(w.includes('square jaw')||w.includes('strong jaw'))L.face.jaw='square';if(w.includes('narrow jaw')||w.includes('thin face'))L.face.jaw='narrow';if(w.includes('round face')||w.includes('round jaw'))L.face.jaw='round';
  if(w.includes('high cheekbones'))L.face.cheekbones='high';
  for(const n of ['small','big','hooked'])if(w.includes(n+' nose'))L.face.nose=n;
  if(w.includes('heavy brow')||w.includes('stern'))L.face.brow='heavy';
  for(const n of ['wide','narrow','sharp','tired'])if(w.includes(n+' eyes'))L.face.eyes=n;
  if(window.KosikaFigure)L.face.shape=Object.keys(window.KosikaFigure.SHAPES).filter(k=>w.includes(' '+k+' ')); // the bone under it (software/figure.js)
  for(const n in EYES)if(w.includes(' '+n+' eyes ')||n==='grey'&&w.includes(' gray eyes '))L.said.eyes=EYES[n];
  for(const n of ['big','small','pointed'])if(w.includes(' '+n+' ears '))L.face.ears=n;
  if(has('anime'))L.face.anime=true;
  if(has('woman')||has('girl')){L.woman=true;L.facial_hair='none';L.moustache='none';L.muscle=Math.min(L.muscle,.5);if(!L.face.jaw)L.face.jaw='narrow'} // a slighter build and a finer face in the film styles
  for(const k of ['satchel','turban','shawl','robe'])if(has(k))L[k]=true; // garments of the film styles; a robe is the coat worn long
  if(L.turban){L.hair='turban';L.jewellery=L.jewellery.filter(j=>j!=='headband')}
  if(w.includes('long beard')&&!L.woman)L.long_beard=true;
  if(w.includes('long sash'))L.long_sash=true;
  const wear=window.KosikaWardrobe&&!has('warrior')?window.KosikaWardrobe.of(text):null; // modern clothes (software/wardrobe.js)
  if(wear){L.wear=wear;
    if(!/ (beard|stubble|goatee|moustache|handlebar) /.test(w)){L.facial_hair='none';L.moustache='none'} // dressed for today, a face is shaven unless a beard is asked for
    if(!/ (old|elder) /.test(w)&&!/ gr[ae]y (hair|beard) /.test(w)){delete L.said.hair;delete L.said.eyes;L.hairC=[.08,.05,.06]} // grey may be the trousers
    const c=window.KosikaWardrobe.colours(wear);for(const k in c)if(c[k])L.said[k]=c[k]}
  if(has('film'))L.film=true; // the film styles' own body, head and hair (software/figure.js)
  // jewellery: named pieces are added; "no jewellery" takes all off
  if(w.includes('no jewellery')||w.includes('no jewelry'))L.jewellery=[];
  for(const j of ['earrings','necklace','armbands','headband','crown'])if(has(j)||has(j.replace(/s$/,'')))if(!L.jewellery.includes(j))L.jewellery.push(j);
  if(w.includes('nose ring'))L.jewellery.push('nose_ring');
  for(const k in SKIN)if(has(k)&&(w.includes(k+' skin')||w.includes(k+'-skinned')||w.includes(k+' skinned')))L.skin=L.said.skin=SKIN[k];
  for(const k in CLOTH)if(w.includes(k+' cloth')||w.includes(k+' sash')||w.includes(k+' robe')||w.includes(k+' scarf'))L.cloth=L.said.cloth=CLOTH[k];
  for(const k in CLOTH)if(w.includes(k+' coat'))L.said.coat=CLOTH[k];
  for(const k in CLOTH)if(w.includes(k+' cloak')||w.includes(k+' cape'))L.said.cloak=CLOTH[k]; // drawn by software/cloth.js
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
  // gold the kit leaves off: the necklace (on the chest, near the neck) and
  // the arm bands and wrist cuffs (on the arms)
  const J=look.jewellery||[],local=(m,p)=>{const d=V.sub(p,m.t),r=m.r;return [r[0]*d[0]+r[3]*d[1]+r[6]*d[2],r[1]*d[0]+r[4]*d[1]+r[7]*d[2],r[2]*d[0]+r[5]*d[1]+r[8]*d[2]]};
  const offGold=(s,Q)=>{if(s[0]!==4)return false;const q=local(Q.chest,s[1]);
    if(!J.includes('necklace')&&q[1]>0.36&&Math.abs(q[0])<0.12)return true;
    if(!J.includes('armbands')&&(Math.abs(q[0])>0.17||q[1]<-0.1)&&q[1]>-0.5)return true;return false};
  const film=look.film?window.KosikaFigure:null,base=film?(look.long_beard?.13:.02):.02; // how far under the head's joint its finer mesh begins
  const all=Q=>film?film.shapes(Q,look,war):KP.shapes(Q,0,costume,null).filter(s=>!loose(s,Q)&&!offGold(s,Q)).map(grow).concat(anatomy(Q,costume,look));
  const P=film?film.settle(restPose(parts),look,true):restPose(parts),S=all(P),own=owners(parts,P,costume,all);
  const hairC=look.hair==='none'||look.hair==='spiky'?[]:KP.hair(look.hair==='long'?'warrior':'jacket').map(h=>cone(h[0],h[1],h[2],h[3]));
  const H=P.head,hT=H.t,hRt=tr3(H.r);
  // every shape with its box, its material, its blend and its owners
  const C=S.map((s,i)=>{const q=s[6],c=q?cone([s[1][0]/q[0],s[1][1],s[1][2]/q[1]],[s[2][0]/q[0],s[2][1],s[2][2]/q[1]],s[3],s[4]):cone(s[1],s[2],s[3],s[4]);c.q=q;c.free=s[7]||0;if(s[8]){const m=s[8].m;c.form=s[8];c.inv=[...tr3(m.r)];c.at=m.t}c.mat=s[0];c.cut=!!s[9];c.k=s[5]>2?s[5]/1000:s[5]===2?.016:s[5]?.004:.035;c.own=own[i];
    const r=Math.max(s[3],s[4])*(q?Math.max(1,q[0],q[1]):1)+c.k;c.lo=[Math.min(s[1][0],s[2][0])-r,Math.min(s[1][1],s[2][1])-r,Math.min(s[1][2],s[2][2])-r];c.hi=[Math.max(s[1][0],s[2][0])+r,Math.max(s[1][1],s[2][1])+r,Math.max(s[1][2],s[2][2])+r];if(!q&&!s[8]){const w=Math.max(s[3],s[4]);c.box=[0,1,2].map(i=>Math.min(s[1][i],s[2][i])-w).concat([0,1,2].map(i=>Math.max(s[1][i],s[2][i])+w))}return c});
  const headLo=V.sub(hT,film?[.18,.06+base,.24]:[.18,.05,.2]),headHi=V.add(hT,film?[.18,.42,.2]:[.18,.36,.2]);
  const inForm=(x,y,z,c,most)=>{const r=c.inv,X=x-c.at[0],Y=y-c.at[1],Z=z-c.at[2],f=c.form,v=r[3]*X+r[4]*Y+r[5]*Z,lo=Math.min(f.y0,f.y1),hi=Math.max(f.y0,f.y1),e=v<lo?lo-v:v>hi?v-hi:0;if(e-.02>most)return 1e9;const d=film.loftAt(f.L,r[0]*X+r[1]*Y+r[2]*Z,Math.max(lo,Math.min(hi,v)),r[6]*X+r[7]*Y+r[8]*Z,most);return e?(d>0?Math.hypot(d,e):Math.max(d,-.02)+e):d}; // a form cut from sections, on its own part's axes
  const toShape=(x,y,z,c,most=1e9)=>c.form?inForm(x,y,z,c,most):c.q?rcone(x/c.q[0],y,z/c.q[1],c)*Math.min(1,c.q[0],c.q[1]):rcone(x,y,z,c); // a flattened form is a round one seen squashed
  let near=[],withHead=true;
  // a round cone is never nearer than the box around it, so one that cannot reach what is already found is passed over
  const beyond=(x,y,z,c)=>{const a=c.box,X=x<a[0]?a[0]-x:x>a[3]?x-a[3]:0,Y=y<a[1]?a[1]-y:y>a[4]?y-a[4]:0,Z=z<a[2]?a[2]-z:z>a[5]?z-a[5]:0;return X*X+Y*Y+Z*Z};
  const best=new Float64Array(11);
  const evalAt=(x,y,z)=>{ // distance and material at a point, from the shapes in `near`
    best.fill(1e9);let cuts=null;
    for(const c of near){let far=1e9;if(!c.cut){far=Math.max(0,best[c.mat]+c.k);if(c.box&&far<1e8&&beyond(x,y,z,c)>far*far*1.000001+1e-12)continue}const d=toShape(x,y,z,c,far);if(c.cut)(cuts||(cuts=[])).push(c.mat,d);else best[c.mat]=smin(best[c.mat],d,c.k)}
    if(cuts)for(let i=0;i<cuts.length;i+=2)best[cuts[i]]=Math.max(best[cuts[i]],-cuts[i+1]); // an opening is taken out of its own cloth alone
    let m=0,dm=1e9;for(let q=1;q<11;q++)if(best[q]<dm){dm=best[q];m=q}
    if(withHead&&x>headLo[0]&&x<headHi[0]&&y>headLo[1]&&y<headHi[1]&&z>headLo[2]&&z<headHi[2]){
      const rx=x-hT[0],ry=y-hT[1],rz=z-hT[2];
      const hd=head(hRt[0]*rx+hRt[1]*ry+hRt[2]*rz,hRt[3]*rx+hRt[4]*ry+hRt[5]*rz,hRt[6]*rx+hRt[7]*ry+hRt[8]*rz,war,hairC,look);
      if(hd[0]<dm){dm=hd[0];m=hd[1]}
    }
    return [dm,m];
  };
  // cloth that hangs loose is meshed by itself (1 the sash, 2 the skirt), so it can swing clear of the body
  let pool=0;
  let among=C;const blocksNear=(x0,y0,z0,x1,y1,z1,pad)=>among.filter(c=>c.free===pool&&c.lo[0]<x1+pad&&c.hi[0]>x0-pad&&c.lo[1]<y1+pad&&c.hi[1]>y0-pad&&c.lo[2]<z1+pad&&c.hi[2]>z0-pad);
  // one region of the field meshed by surface nets: a vertex per cell the
  // surface crosses (at the mean of its edge crossings), a quad per grid
  // edge it crosses
  function net(lo,hi,step,head){
    withHead=head;
    const nx=Math.ceil((hi[0]-lo[0])/step)+1,ny=Math.ceil((hi[1]-lo[1])/step)+1,nz=Math.ceil((hi[2]-lo[2])/step)+1;
    const B=8,told=new Uint8Array(729),block=new Float32Array(729),sure=new Uint8Array(nx*ny*nz),bx_=Math.ceil(nx/B),by_=Math.ceil(ny/B),live=new Uint8Array(bx_*by_*Math.ceil(nz/B)),idle=(i,j,k)=>!live[((k>>3)*by_+(j>>3))*bx_+(i>>3)],field=new Float32Array(nx*ny*nz).fill(1),idx=(i,j,k)=>(k*ny+j)*nx+i;
    for(let bk=0;bk<nz;bk+=B)for(let bj=0;bj<ny;bj+=B)for(let bi=0;bi<nx;bi+=B){
      const x0=lo[0]+bi*step,y0=lo[1]+bj*step,z0=lo[2]+bk*step,x1=x0+B*step,y1=y0+B*step,z1=z0+B*step;
      near=blocksNear(x0,y0,z0,x1,y1,z1,0.04);
      const inHead=head&&!(x1<headLo[0]||x0>headHi[0]||y1<headLo[1]||y0>headHi[1]||z1<headLo[2]||z0>headHi[2]);
      if(!near.length&&!inHead)continue;
      const cd=evalAt((x0+x1)/2,(y0+y1)/2,(z0+z1)/2)[0];
      if(Math.abs(cd)>B*step*0.9){for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++){const at=idx(i,j,k);field[at]=cd;sure[at]=0}continue}
      for(let c=-1;c<2;c++)for(let b=-1;b<2;b++)for(let a=-1;a<2;a++){const I=bi/B+a,J=bj/B+b,K=bk/B+c;if(I>=0&&J>=0&&K>=0&&I<bx_&&J<by_&&K*B<nz)live[(K*by_+J)*bx_+I]=1} // this block and those round it
      // inside a block the surface touches, halve and halve again: only the points beside the surface are worked out
      told.fill(0);const e=B+1,halve=(i0,j0,k0,n)=>{
        if(i0>=nx-bi||j0>=ny-bj||k0>=nz-bk)return;
        if(n<B){const c=evalAt(x0+(i0+n/2)*step,y0+(j0+n/2)*step,z0+(k0+n/2)*step)[0];
          if(Math.abs(c)>n*step*.95){for(let k=k0;k<=k0+n;k++)for(let j=j0;j<=j0+n;j++)for(let i=i0;i<=i0+n;i++){const q=(k*e+j)*e+i;if(!told[q]){told[q]=1;block[q]=c}}return}}
        if(n>2){const h=n/2;for(let q=0;q<8;q++)halve(i0+(q&1)*h,j0+(q>>1&1)*h,k0+(q>>2)*h,h);return}
        for(let k=k0;k<=k0+n;k++)for(let j=j0;j<=j0+n;j++)for(let i=i0;i<=i0+n;i++){const q=(k*e+j)*e+i;if(told[q]<2){told[q]=2;block[q]=evalAt(lo[0]+(bi+i)*step,lo[1]+(bj+j)*step,lo[2]+(bk+k)*step)[0]}}};
      halve(0,0,0,B);
      for(let k=bk;k<Math.min(nz,bk+B+1);k++)for(let j=bj;j<Math.min(ny,bj+B+1);j++)for(let i=bi;i<Math.min(nx,bi+B+1);i++){const q=((k-bk)*e+j-bj)*e+i-bi,at=idx(i,j,k);if(told[q]===2){field[at]=block[q];sure[at]=1}else if(!sure[at])field[at]=block[q]} // a worked-out value is never replaced by a rough one

    }
    const vid=new Int32Array(nx*ny*nz).fill(-1),pos=[];
    const E=[[0,1],[2,3],[4,5],[6,7],[0,2],[1,3],[4,6],[5,7],[0,4],[1,5],[2,6],[3,7]];
    const O=[[0,0,0],[1,0,0],[0,1,0],[1,1,0],[0,0,1],[1,0,1],[0,1,1],[1,1,1]];
    const g=new Float32Array(8);
    for(let k=0;k<nz-1;k++)for(let j=0;j<ny-1;j++)for(let i=0;i<nx-1;i++){
      if(!(i&7)&&idle(i,j,k)){i+=7;continue} // nothing of the surface in this block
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
      if(!(i&7)&&idle(i,j,k)){i+=7;continue}
      const inside=field[idx(i,j,k)]<0;
      if(inside!==(field[idx(i+1,j,k)]<0))quad(vid[idx(i,j-1,k-1)],vid[idx(i,j,k-1)],vid[idx(i,j,k)],vid[idx(i,j-1,k)],!inside);
      if(inside!==(field[idx(i,j+1,k)]<0))quad(vid[idx(i-1,j,k-1)],vid[idx(i-1,j,k)],vid[idx(i,j,k)],vid[idx(i,j,k-1)],!inside);
      if(inside!==(field[idx(i,j,k+1)]<0))quad(vid[idx(i-1,j-1,k)],vid[idx(i,j-1,k)],vid[idx(i,j,k)],vid[idx(i-1,j,k)],!inside);
    }
    return {pos,tri,step,head,pool};
  }
  // the body at `step`; the head (face, beard, hair) finer, where detail shows
  let lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];for(const c of C)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],c.lo[k]);hi[k]=Math.max(hi[k],c.hi[k])}
  const pad=[step*3,step*3,step*3],hs=opt.headStep||step*(film?0.48:0.42);
  const parts2=[net(V.sub(lo,pad),V.add(hi,pad),step,false),net(V.sub([headLo[0],hT[1]-base,headLo[2]],[hs,0,hs]),V.add(headHi,[hs,hs,hs]),hs,true)];
  for(const g of [1,2]){const own=C.filter(c=>c.free===g);if(!own.length)continue;pool=g;const st=step*(g===1?.6:.8),e=[st*3,st*3,st*3];
    parts2.push(net(V.sub([0,1,2].map(k=>Math.min(...own.map(c=>c.lo[k]))),e),V.add([0,1,2].map(k=>Math.max(...own.map(c=>c.hi[k]))),e),st,false))}
  for(const g of [3,4]){const own=C.filter(c=>c.free===g);if(!own.length)continue;pool=g;const st=step*.46,e=[st*3,st*3,st*3]; // the hands, finer still
    parts2.push(net(V.sub([0,1,2].map(k=>Math.min(...own.map(c=>c.lo[k]))),e),V.add([0,1,2].map(k=>Math.max(...own.map(c=>c.hi[k]))),e),st,false))}
  pool=0;
  const pos=[],tri=[],stepOf=[],poolOf=[];
  // inside the head's finer region the body's coarser copy is dropped, so the two never fight for a pixel
  const inFine=(q,i)=>{const x=q.pos[i*3],y=q.pos[i*3+1],z=q.pos[i*3+2],m=step*2;return x>headLo[0]+m&&x<headHi[0]-m&&y>hT[1]-base+m&&z>headLo[2]+m&&z<headHi[2]-m};
  for(const q of parts2){const off=pos.length/3;for(const v of q.pos)pos.push(v);
    for(let i=0;i<q.tri.length;i+=3){const [a,b,c]=[q.tri[i],q.tri[i+1],q.tri[i+2]];if(film&&!q.head&&!q.pool&&inFine(q,a)&&inFine(q,b)&&inFine(q,c))continue;tri.push(a+off,b+off,c+off)}for(let v=0;v<q.pos.length/3;v++){stepOf.push(q.head?1:0);poolOf.push(q.pool)}}
  // per vertex: normal and material from the field itself, an ambient
  // occlusion baked from how much shape is near, and the parts it follows
  const nv=pos.length/3,nrm=new Float32Array(nv*3),ao=new Float32Array(nv),mat=new Float32Array(nv),bone=new Float32Array(nv*2),wgt=new Float32Array(nv);
  const names=parts.map(p=>p.name).concat(film?film.HANDS:[]),bi=n=>names.indexOf(n),swing=film?new Float32Array(nv*2):null,cloth=film?new Float32Array(nv*3):null,rT=P.root.t;
  let cell='';
  for(let v=0;v<nv;v++){
    const x=pos[v*3],y=pos[v*3+1],z=pos[v*3+2];{const a=Math.floor(x*20),b=Math.floor(y*20),c=Math.floor(z*20),key=a+','+b+','+c+','+poolOf[v];if(key!==cell){cell=key;pool=poolOf[v];among=C;among=blocksNear(a/20,b/20,c/20,(a+1)/20,(b+1)/20,(c+1)/20,.081)}} // neighbours share a short list
    withHead=!!stepOf[v];pool=poolOf[v];const e=(withHead?hs*.5:pool>2?step*.23:step*(film?1.1:.5));
    near=blocksNear(x,y,z,x,y,z,0.08);
    const dx=evalAt(x+e,y,z)[0]-evalAt(x-e,y,z)[0],dy=evalAt(x,y+e,z)[0]-evalAt(x,y-e,z)[0],dz=evalAt(x,y,z+e)[0]-evalAt(x,y,z-e)[0];
    const l=Math.hypot(dx,dy,dz)||1;nrm[v*3]=dx/l;nrm[v*3+1]=dy/l;nrm[v*3+2]=dz/l;
    const here=evalAt(x,y,z);mat[v]=here[1];
    if(film&&withHead&&here[1]===1&&y>hT[1]+.03){const n=film.smoothNormal([nrm[v*3],nrm[v*3+1],nrm[v*3+2]],x-hT[0],y-hT[1],z-hT[2]);nrm.set(n,v*3)}
    ao[v]=Math.min(1,Math.max(0,.45+evalAt(x+nrm[v*3]*.06,y+nrm[v*3+1]*.06,z+nrm[v*3+2]*.06)[0]*9));
    // the head and its hair follow the head; the neck blends into it
    if(x>headLo[0]&&x<headHi[0]&&z>headLo[2]&&z<headHi[2]&&y>hT[1]-.01-base&&((here[1]===1&&y>hT[1]-.03)||here[1]===5||(film&&y>hT[1]+.2)||(film&&look.turban&&here[1]===2&&(y>hT[1]+.09||z<hT[2]-.105)))&&(!film||here[1]===5||Math.abs(x-hT[0])<.10||y>hT[1]+.05)){
      const w=here[1]===5&&film?1:Math.min(1,Math.max(0,(y-hT[1]+.03)/.05));bone[v*2]=bi('head');bone[v*2+1]=bi('chest');wgt[v]=w;if(film){const q=film.looseJaw(x-hT[0],y-hT[1],z-hT[2]);swing.set(q,v*2)}continue}
    if(pool>2){const s=pool===3?'l':'r',F=P['fore_'+s],q=film.handSkin(s,local(F,[x,y,z]));bone[v*2]=bi(q[0]);bone[v*2+1]=bi(q[1]);wgt[v]=q[2];continue}
    if(pool)swing.set(film.looseCloth(pool,y-rT[1]),v*2);
    if(pool===2&&look.wear){const q=local(P.root,[x,y,z]),s=q[0]>0?'thigh_l':'thigh_r',e=(a,b,v)=>{const u=Math.max(0,Math.min(1,(v-a)/(b-a)));return u*u*(3-2*u)}; // a hem leaves the hip little by little, and hangs from it between the legs
      bone[v*2]=bi(s);bone[v*2+1]=bi('root');{const out_=e(.03,.12,Math.abs(q[0]));wgt[v]=e(-.01,.26-.12*out_,-q[1])*(.45+.55*out_)};cloth.set(film.clothAt(P,here[1],pool,s,[x,y,z],look),v*3);continue}
    // elsewhere: the two nearest shapes' owners, blended by distance
    let d1=1e9,d2=1e9,o1='chest',o2='chest';
    for(const c of near){if(c.cut)continue;const d=toShape(x,y,z,c);
      const X=c.q?x/c.q[0]:x,Z=c.q?z/c.q[1]:z,t=Math.max(0,Math.min(1,((X-c.a[0])*c.ba[0]+(y-c.a[1])*c.ba[1]+(Z-c.a[2])*c.ba[2])/Math.max(c.l2,1e-8)));const o=t<.5?c.own[0]:c.own[1];
      if(d<d1){if(o!==o1){d2=d1;o2=o1}d1=d;o1=o}else if(d<d2&&o!==o1){d2=d;o2=o}}
    const w=o1===o2?1:Math.min(1,Math.max(.5,.5+(d2-d1)/(film&&(/^arm/.test(o1)||/^arm/.test(o2))?.10:.06))); // a shoulder turns over a wider span
    bone[v*2]=bi(o1);bone[v*2+1]=bi(o2);wgt[v]=w;if(film)cloth.set(film.clothAt(P,here[1],pool,o1,[x,y,z],look),v*3);
  }
  among=C;
  // where two materials meet, cut the triangles along the true seam, so a strap or a hem has a clean
  // edge instead of the grid's teeth. Each cut makes two points in one place, one of each material.
  const X={mat:[],nrm:[],ao:[],bone:[],wgt:[],loose:[],cloth:[]};
  if(film){const cut=new Map(),out=[];
    const seam=(a,b)=>{const key=a<b?a*nv+b:b*nv+a,o=cut.get(key);if(o)return a<b?o:[o[1],o[0]];
      const [p,q]=a<b?[a,b]:[b,a],P0=[pos[p*3],pos[p*3+1],pos[p*3+2]],P1=[pos[q*3],pos[q*3+1],pos[q*3+2]];withHead=!!stepOf[p];pool=poolOf[p];near=blocksNear(P0[0],P0[1],P0[2],P0[0],P0[1],P0[2],.06);
      let lo=0,hi=1;const at=t=>P0.map((v,i)=>v+(P1[i]-v)*t);for(let i=0;i<7;i++){const t=(lo+hi)/2,w=at(t);if(evalAt(w[0],w[1],w[2])[1]===mat[p])lo=t;else hi=t}
      const t=Math.min(.97,Math.max(.03,(lo+hi)/2)),c=at(t),n=[0,1,2].map(i=>nrm[p*3+i]*(1-t)+nrm[q*3+i]*t),l=Math.hypot(...n)||1,near_=t<.5?p:q,r=[];
      for(const m of [mat[p],mat[q]]){r.push(pos.length/3);pos.push(...c);X.mat.push(m);X.nrm.push(n[0]/l,n[1]/l,n[2]/l);X.ao.push(ao[p]*(1-t)+ao[q]*t);X.bone.push(bone[near_*2],bone[near_*2+1]);X.wgt.push(wgt[near_]);const lp=swing[p*2+1]>swing[q*2+1]?p:q;X.loose.push(swing[lp*2],swing[lp*2+1]*.5);X.cloth.push(...(withHead?[0,9,0]:film.clothAt(P,m,pool>2?0:pool,names[bone[(m===mat[p]?p:q)*2]],c,look)))}
      cut.set(key,r);return a<b?r:[r[1],r[0]]};
    for(let i=0;i<tri.length;i+=3){let a=tri[i],b=tri[i+1],c=tri[i+2];const A=mat[a],B=mat[b],E=mat[c];
      if((A===B&&B===E)||(A!==B&&B!==E&&A!==E)){out.push(a,b,c);continue}
      if(A===E)[a,b,c]=[b,c,a];else if(A===B)[a,b,c]=[c,a,b]; // a is now the odd one out
      const [ab,ba]=seam(a,b),[ac,ca]=seam(a,c);out.push(a,ab,ac,ba,b,c,ba,c,ca)}
    tri.length=0;for(const v of out)tri.push(v)}
  // the hair itself: blades that grow from the scalp and follow the head (software/figure.js)
  // and the ears, skin like the rest; then the whole head is drawn out into this person's
  if(film){const e=film.ears(look),off=pos.length/3,n=e.pos.length/3;
    for(let v=0;v<n;v++){pos.push(...ap(H,e.pos.slice(v*3,v*3+3)));X.nrm.push(...ap({r:H.r,t:[0,0,0]},e.nrm.slice(v*3,v*3+3)));X.mat.push(1);X.ao.push(1);X.bone.push(bi('head'),bi('chest'));X.wgt.push(1);X.loose.push(0,0);X.cloth.push(e.paint[v*2],e.paint[v*2+1],-1)}
    for(const i of e.tri)tri.push(i+off)}
  if(film){const h=film.strands(look),off=pos.length/3,n=h.pos.length/3,head_=bi('head'),chest=bi('chest');
    for(let v=0;v<n;v++){const p=h.pos.slice(v*3,v*3+3),q=h.nrm.slice(v*3,v*3+3);pos.push(...ap(H,p));X.nrm.push(...ap({r:H.r,t:[0,0,0]},q));X.mat.push(5);X.ao.push(h.ao[v]);X.bone.push(head_,chest);X.wgt.push(1);X.loose.push(h.loose[v*2],h.loose[v*2+1]);X.cloth.push(h.along[v*2],h.along[v*2+1],0)}
    for(const i of h.tri)tri.push(i+off)}
  pool=0;
  const join=(a,b)=>{if(!b.length)return a;const o=new Float32Array(a.length+b.length);o.set(a);o.set(b,a.length);return o};
  if(film&&film.shapeOf(look).some(v=>v)){const back={r:hRt,t:[0,0,0]},on={r:H.r,t:[0,0,0]};
    for(let v=0;v<pos.length/3;v++){const x=v<nv?-1:v-nv;if(v<nv?!stepOf[v]:pos[v*3+1]<hT[1]-base-.05||X.bone[x*2]!==bi('head'))continue;
      {const m=x<0?mat[v]:X.mat[x];if(m!==1&&m!==5&&pos[v*3+1]<hT[1]+.06)continue} // a collar stays where it was cut
      const N=x<0?nrm:X.nrm,k=x<0?v*3:x*3,p=ap(back,V.sub([pos[v*3],pos[v*3+1],pos[v*3+2]],hT)),w=film.shaped(p,look,x>=0&&X.mat[x]===5&&X.cloth[x*3]>.9),q=V.add(ap(on,w),hT),m=ap(on,film.shapedNormal(ap(back,[N[k],N[k+1],N[k+2]]),w,look));
      for(let i=0;i<3;i++){pos[v*3+i]=q[i];N[k+i]=m[i]}}}
  const all_={nrm:join(nrm,X.nrm),ao:join(ao,X.ao),mat:join(mat,X.mat),bone:join(bone,X.bone),wgt:join(wgt,X.wgt),...(film?{loose:join(swing,X.loose),cloth:join(cloth,X.cloth)}:{})},nAll=pos.length/3;
  // every vertex's own colour: this character's skin, cloth and hair
  const col=new Float32Array(nAll*3);
  for(let v=0;v<nAll;v++){const m=all_.mat[v],c=m===1?look.skin:m===2?look.cloth:m===3?look.trousers:m===4?[.95,.7,.25]:m===5?look.hairC:[.1,.08,.08];col.set(c,v*3)}
  // the face's front surface: for a point (x, y) on the head (from the head joint, the head's own
  // axes), how far forward the skin or beard is, found by marching in from the front. Faces are
  // drawn on this, so eyes, brows and mouth sit on the sculpted face, not on a ball.
  const bareLook=look.film?{...look,hair:'none',turban:false,jewellery:[]}:look; // a lock of hair passes in front of a brow, so the brow is drawn on the skin under it
  const fz=new Map(),faceZ=(x,y)=>{const k=Math.round(x*1e4)+':'+Math.round(y*1e4);if(fz.has(k))return fz.get(k);
    const lk=y>.078?bareLook:look;let z=.2,prev=head(x,y,z,war,hairC,lk)[0];for(;z>-.05;z-=.003){const d=head(x,y,z-.003,war,hairC,lk)[0];if(d<0){let lo=z-.003,hi=z;for(let i=0;i<10;i++){const mz=(lo+hi)/2;if(head(x,y,mz,war,hairC,lk)[0]<0)lo=mz;else hi=mz}z=(lo+hi)/2;break}prev=d}
    fz.set(k,z);return z};
  return {pos:new Float32Array(pos),...all_,col,look,faceZ,index:nAll>65535?new Uint32Array(tri):new Uint16Array(tri),count:tri.length,verts:nAll,restPose:film?film.hands(P):P,parts:names,costume};
}

// Per-part matrices for a pose: x' = R_p R_rest^T (x - t_rest) + t_p, as
// three rows (r0 r1 r2 t) per part, ready for a vec4 uniform array.
function skin(body,P){
  const out=new Float32Array(body.parts.length*12);
  body.parts.forEach((n,i)=>{const R0=body.restPose[n],R1=P[n]||R0;const r=m3(R1.r,tr3(R0.r));const t=V.sub(R1.t,ap({r,t:[0,0,0]},R0.t));
    out.set([r[0],r[1],r[2],t[0],r[3],r[4],r[5],t[1],r[6],r[7],r[8],t[2]],i*12)});
  return out;
}

window.KosikaSculpt={build,skin,restPose,words,KIT};
})();
