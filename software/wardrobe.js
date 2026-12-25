// Kosika's wardrobe: modern clothes for the film figure (software/figure.js).
//
// A figure is dressed in kit words. Each garment is cut a little larger than the body under it, so
// a jacket stands off a shirt, a sleeve bags above its cuff and jeans stack on a shoe:
//
//   outside   "bomber jacket", "hoodie", "overcoat", "kurta", "dress", "blazer"
//   under     "t shirt", "shirt" (with a collar): what shows in an open jacket, or is worn alone
//   legs      "jeans", "wide trousers", "trousers", "pleated skirt"; a dress leaves them bare
//   feet      "trainers", "loafers", or plain shoes; "knee socks" with a skirt
//   extras    "tie", "scarf", "headphones", "watch", "chain"
//
// A colour goes before the thing it dyes: "yellow bomber jacket, white t shirt, blue jeans".
//
//   KosikaWardrobe.of(words)            what the words put on, and the colours they name; null when nothing modern
//   KosikaWardrobe.shapes(tools, wear)  adds the garments' shapes, for software/sculpt.js to blend and bind
//   KosikaWardrobe.at(where, wear, ...) where a point lies on its garment: [metres round, metres along, garment]
//
// Materials are the figure's: 1 skin, 2 cloth (scarf), 3 legs, 4 metal, 6 outside, 7 shirt and soles, 8 shoes.
// Garments start at 10, and are painted in software/styles.js: 10 knitted rib, 11 the front of the body,
// 12 a sleeve, 13 a leg, 14 a shoe, 15 a sole, 16 a hanging skirt, 17 the back of the body, 18 a scarf,
// 19 the shirt's front, 20 its sleeve, 22 its back, 23 a tie, 24 a pleated skirt.
(function(){
const DYE={red:[.70,.07,.10],crimson:[.55,.03,.09],orange:[.92,.36,.06],saffron:[.90,.46,.08],yellow:[.95,.70,.10],olive:[.30,.32,.14],green:[.10,.38,.22],teal:[.05,.42,.45],
  blue:[.12,.27,.62],navy:[.07,.10,.26],indigo:[.17,.16,.46],purple:[.36,.16,.52],pink:[.92,.42,.56],white:[.92,.90,.86],cream:[.88,.80,.64],grey:[.44,.45,.50],black:[.07,.07,.09],brown:[.36,.21,.12],tan:[.68,.50,.32],denim:[.17,.27,.46]};
const NAMES={outer:[['jacket','bomber jacket|bomber|jacket'],['hoodie','hoodie'],['overcoat','overcoat|trench coat|long coat'],['kurta','kurta'],['dress','dress'],['blazer','blazer']],
  under:[['tee','t shirt|tshirt|tee'],['shirt','shirt']],legs:[['skirt','pleated skirt|skirt'],['jeans','jeans'],['wide','wide trousers'],['slim','trousers|chinos']],feet:[['trainers','trainers|sneakers'],['loafers','loafers|plain shoes|shoes']]};
function of(text){
  const w=' '+String(text||'').toLowerCase().replace(/[^a-z ]/g,' ').replace(/ +/g,' ')+' ',W={said:{}};let any=false;
  const find=(slot,list)=>{for(const [n,all] of list)for(const word of all.split('|')){const i=w.indexOf(' '+word+' ');if(i<0)continue;any=true;W[slot]=n;
    const before=w.slice(0,i).trim().split(' ').pop();if(DYE[before])W.said[slot]=DYE[before];return}};
  for(const slot in NAMES)find(slot,NAMES[slot]);
  if(!any)return null;
  for(const k of ['tie','scarf','headphones','watch','chain'])if(w.includes(' '+k+' ')){W[k]=true;for(const c in DYE)if(w.includes(' '+c+' '+k+' '))W.said[k]=DYE[c]}
  for(const c in DYE)if(w.includes(' '+c+' hair '))W.said.hair=DYE[c];
  if(w.includes(' knee socks '))W.socks=true;
  if(W.feet==='loafers')W.feet=null;
  if(W.outer==='blazer'&&!W.under)W.under='shirt';
  if(!W.legs&&W.outer!=='dress')W.legs='slim';
  if(W.legs==='jeans'&&!W.said.legs)W.said.legs=DYE.denim;
  if(!W.said.feet)W.said.feet=W.feet?DYE.white:[.16,.09,.06];
  return W}
// the colours by the film styles' own slots
const colours=W=>({coat:W.said.outer,shirt:W.said.under,legs:W.said.legs,shoes:W.said.feet,cloth:W.said.scarf||W.said.tie,hair:W.said.hair});

// a form let out: `out(y)` more all round, and drawn toward a set width where `to(y)` gives [width, share]
const ease=(L,out,to)=>{const T=Float32Array.from(L.T);for(let i=0;i<=L.N+1;i++){const y=L.y0+(L.y1-L.y0)*Math.min(1,i/L.N),e=typeof out==='number'?out:out(y),g=to&&to(y);
  for(let q=2;q<5;q++){T[i*5+q]+=e;if(g)T[i*5+q]+=(g[0]-T[i*5+q])*g[1]}}return {...L,T}};
const step=(a,b,v)=>{const u=Math.max(0,Math.min(1,(v-a)/(b-a)));return u*u*(3-2*u)},bump=(v,at,w)=>Math.exp(-Math.pow((v-at)/w,2));
const LONG={overcoat:-.40,kurta:-.36,dress:-.30},SKIRT=-.25;

function shapes(k,W){
  const {inset,P,B,g,h,her,add,form,ring,cut,depth,section,hand}=k,R=P.root,C=P.chest,out=W.outer,blazer=out==='blazer',open=out==='jacket'||out==='overcoat'||blazer,top=out?6:7,TAU=Math.PI*2;
  const bare=!out,collar=W.under==='shirt',pants=W.legs&&W.legs!=='skirt',full=out&&out!=='dress',thick=out==='hoodie'?.020:out==='jacket'?.019:out==='overcoat'?.017:blazer?.013:.007;
  const under=ease(B.trunk,.006),shirtHips=ease(B.hips,.010);
  // the shirt: all of it when it is worn alone, and what shows in an open front otherwise
  if(open||bare){form(7,C,under,26);if(bare&&collar)form(7,R,ease(B.hips,.009),22,.040,B.hips.y1);else if(bare||out==='jacket')form(7,R,bare?ease(B.hips,.016):shirtHips,22,bare?-.050:.0,B.hips.y1)}
  // the body of the garment
  const bag=y=>out==='jacket'?.010*bump(y,.02,.07):out==='hoodie'?.013*bump(y,.03,.08):blazer?.016*step(.12,-.08,y):0,outer=out?ease(B.trunk,y=>thick*(1-.45*step(.38,.49,y))+bag(y)):under;
  if(out){form(6,C,outer,26,B.trunk.y0,open?.475:B.trunk.y1-.012);
    const low=out==='hoodie'?-.010:blazer?-.062:.030;form(6,R,ease(B.hips,y=>thick+bag(y-.10)),24,low,B.hips.y1)}
  if(!W.legs)form(6,R,ease(B.hips,.004),22);else form(3,R,ease(B.hips,.003),22,B.hips.y0,.075);
  if(her)for(const x of [1,-1]){const e=out?thick*.7:.004,f=y=>depth(B.trunk,.06,y,1);add(top,C,[.056*x,.292,f(.292)-.044+e],C,[.064*x,.312,f(.312)-.050+e],.053,.045,30);if(open)add(7,C,[.054*x,.292,f(.292)-.044],C,[.060*x,.312,f(.312)-.050],.053,.044,30)}
  for(const [s,x] of [['l',1],['r',-1]]){const A=P['arm_'+s],F=P['fore_'+s],H=P['thigh_'+s],N=P['shin_'+s],O=P['foot_'+s],D=B['bare'+s],sh=(her?.018:0)+(inset||0),sleeve=full||out==='kurta'||(bare&&collar);
    // the shoulder, from the neck to the point, and the wall of the armpit in front and behind
    const e=out?thick*.62:.005,slim=out==='dress';
    add(top,C,[.034*x,.486,-.026],C,[(.176-sh)*x,.434,-.016],.028*g+e*.7,.033*g+e*(slim?.2:1),24);
    add(top,C,[.118*x,.372,.020],C,[((slim?.176:.194)-sh)*x,.408,.006],.050*g+e,.038*h+e*(slim?0:1),24);
    add(top,C,[.128*x,.342,-.043],C,[((slim?.176:.194)-sh)*x,.402,-.018],.046*g+e,.036*h+e*(slim?0:1),24);
    // the seat
    add(W.legs?3:6,R,[.066*x,-.030,-.046],R,[.080*x,-.075,-.040],.066*g+.002,.060*g+.002,26);
    if(sleeve){ // a sleeve bags at the elbow and above its cuff
      const E=out==='kurta'?.009:out==='overcoat'?.013:out==='blazer'?.008:bare?.007:.014;
      form(top,A,ease(D.arm,y=>E+.004*bump(y,-.25,.05)),18);
      form(top,F,ease(D.fore,y=>E+(out==='jacket'||out==='hoodie'?.009*bump(y,-.165,.045):.004*step(-.10,-.22,y))),18,D.fore.y0+(out==='jacket'||out==='hoodie'?.022:.008));
      for(let i=0;i<3;i++){const y=-.262-i*.024;if(out!=='kurta'||i<2)ring(top,A,y,(.0400+E)*h,(.0425+E)*h,.0075,12,.011*(i%2?-1:1),9)} // creases that gather in the crook of the arm
      for(let i=0;i<2;i++)ring(top,F,-.030-i*.030,(.0425+E)*h,(.0405+E)*h,.0070,12,.010*(i%2?1:-1),9);
      if(out==='jacket'||out==='hoodie'){for(let i=0;i<4;i++)ring(6,F,-.196-i*.0085,.0310*h*(her?.88:1),.0335*h*(her?.88:1),.0066,14,0,5)}
      else if(bare)for(let i=0;i<4;i++)ring(7,F,-.196-i*.0085,.0330*h*(her?.88:1),.0355*h*(her?.88:1),.0050,14,0,5); // a buttoned cuff
      else ring(6,F,-.214,(.0275+E)*h*(her?.9:1),(.0300+E)*h*(her?.9:1),.0048,14,0,4);
      if(blazer)for(let i=0;i<2;i++)ring(7,F,-.222-i*.006,(.0275+E-.003)*h*(her?.9:1),(.0300+E-.003)*h*(her?.9:1),.0042,14,0,4); // the shirt's cuff shows
    }else if(!slim){ // a short sleeve, wide at its hem, on a bare arm
      form(7,A,ease(D.arm,y=>.007+.009*step(-.03,-.17,y)),20,-.168);ring(7,A,-.166,(.0415+.015)*h*(her?.82:1),(.0470+.015)*h*(her?.82:1),.0042,14,0,4);
      form(1,A,D.arm,14,D.arm.y0,-.11);form(1,F,D.fore,16);
    }else{form(1,A,D.arm,18);form(1,F,D.fore,16)}
    for(const [a,c,ra,rb,q] of hand(s))add(1,F,a,F,c,ra,rb,q,null,s==='l'?3:4);
    if(slim)add(1,C,[.150*x,.405,-.004],C,[(.200-sh)*x,.415,0],.036*h,.040*h,20);
    // the leg
    if(pants){const wide=W.legs==='wide',jean=W.legs==='jeans',e1=wide?.012:jean?.006:.004,hem=wide?[.082,.95]:jean?[.0575,.80]:[.0470,.70];
      form(3,H,ease(D.thigh,e1,y=>y>-.18?[.066,.80*step(-.18,-.035,y)]:wide?[.088,.75*step(-.18,-.40,y)]:null),26,D.thigh.y0,-.030);
      form(3,N,ease(D.shin,e1,y=>[hem[0]*(her?.95:1),hem[1]*step(-.02,-.26,y)]),22,-.405);
      const r=hem[0]*(her?.95:1);
      if(!wide)for(let i=0;i<(jean?3:2);i++)ring(3,N,-.318-i*.030,r-.001,r-.001,.0085,14,.012*(i%2?1:-1),10,-.002); // it stacks on the shoe
      for(let i=0;i<2;i++)ring(3,N,.012-i*.034,.0500*g+e1,.0480*g+e1,.0070,12,-.012*(i%2?-1:1),10,-.001); // creases behind the knee
      ring(3,N,-.401,r-.002,r-.002,.0060,16,0,4);
      if(jean)for(let i=0;i<3;i++)ring(3,N,-.372-i*.011,r+.003,r+.003,.0062,16,0,5); // the turn-up
    }else{form(1,H,D.thigh,22,D.thigh.y0,-.05);form(1,N,D.shin,20);
      if(W.socks){form(7,N,ease(D.shin,.005),18,D.shin.y0,-.055);ring(7,N,-.060,section(D.shin,-.060)[2]+.004,(section(D.shin,-.060)[3]+section(D.shin,-.060)[4])/2+.004,.0050,16,0,4,(section(D.shin,-.060)[3]-section(D.shin,-.060)[4])/2)}}
    // the shoe: the foot let out a little, on a sole of its own
    const t=.005,up=W.feet?.011:0;add(8,O,[0,.012+up,-.022],O,[0,.004+up,-.036],.036+t,.032+t,16);
    if(pants)add(3,N,[0,-.37,-.004],N,[0,-.40,-.004],.034,.034,8);else add(W.socks?7:1,N,[0,-.40,-.004],O,[0,.006,-.008],.034,.032,16);
    if(W.feet)ring(8,O,.040,.0400,.0440,.0100,14,0,6,-.012);
    add(8,O,[0,.022,.004],O,[.004*x,.002+up,.092],.036+t,.027+t,20);add(8,O,[.002*x,-.004+up,.010],O,[.010*x,-.006+up,.112],.030+t,.027+t,16);
    add(8,O,[-.008*x,-.006+up,.105],O,[-.006*x,-.008+up,.146],.026+t,.0195+t,14);add(8,O,[.014*x,-.008+up,.105],O,[.012*x,-.010+up,.136],.022+t,.0165+t,14);
    if(W.feet){add(7,O,[.001*x,-.0145,-.046],O,[.003*x,-.0145,.060],.0165,.0160,10,[2.50,1.5]);add(7,O,[.003*x,-.0145,.060],O,[.002*x,-.0140,.148],.0160,.0155,10,[2.55,1.5]);
      for(let i=0;i<4;i++){const z=.036+i*.017,y=.0600-i*.0080;add(7,O,[-.019,y-.004,z],O,[.019,y-.004,z+.004],.0036,.0036,3)}} // laces
    else add(8,O,[.001*x,-.022,-.045],O,[.002*x,-.022,.150],.0095,.0095,6,[3.3,1.6]);
    if(W.legs==='skirt'){const n=15,w=section(B.hips,.06); // knife pleats, held at the waist, that ride on the thigh
      for(let i=0;i<n;i++){const a=(.03+i/(n-1)*.94)*Math.PI,q=[Math.sin(a),Math.cos(a)],f=i%2?.010:0;
        add(3,R,[q[0]*(w[2]-.014)*x,.075,w[1]+q[1]*((q[1]>0?w[3]:w[4])-.014)],H,[(q[0]*(.205+f)-.095)*x,SKIRT,q[1]*(.165+f)+(q[1]>0?.014:-.010)],.018,.017,34,null,2)}}
    // what hangs below the waist: panels held at the hip that ride on the thigh
    if(LONG[out]){const closed=out!=='overcoat',l0=LONG[out],n=15,flare=out==='dress'?.245:out==='kurta'?.178:.212;
      for(let i=0;i<n;i++){const a=((closed?.03:.15)+i/(n-1)*(closed?.94:.85))*Math.PI,q=[Math.sin(a),Math.cos(a)],w=section(B.hips,.03),fold=i%2?.008:0;
        add(6,R,[q[0]*(w[2]+thick-.032)*x,.050,w[1]+q[1]*((q[1]>0?w[3]:w[4])+thick-.030)],H,[(q[0]*(flare+fold)-.095)*x,l0+0,q[1]*(flare*.80+fold)+(q[1]>0?.018:-.006)],.022,.022,46,null,2)}}
  }
  if(LONG[out]&&out!=='overcoat')for(const d of [1,-1])for(const x of [-.045,0,.045]){const w=section(B.hips,.03),fl=out==='dress'?.245:.178; // and in the middle, between the legs
    add(6,R,[x,.045,w[1]+d*((d>0?w[3]:w[4])+thick-.030)],R,[x*1.5,-.02+LONG[out],d*fl*.82+(d>0?.018:-.006)],.022,.022,46,null,2)}
  if(W.legs==='skirt')for(const d of [1,-1])for(const x of [-.045,0,.045]){const w=section(B.hips,.06);
    add(3,R,[x,.070,w[1]+d*((d>0?w[3]:w[4])-.014)],R,[x*1.4,-.02+SKIRT,d*.168+(d>0?.014:-.010)],.018,.017,34,null,2)}
  // the hem of a short garment: a knitted band that grips
  if(out==='jacket'||out==='hoodie')for(let i=0;i<5;i++){const y=(out==='jacket'?.034:-.004)-i*.0095,q=section(B.hips,y),e=thick-.006;ring(6,R,y,q[2]+e,(q[3]+q[4])/2+e,.0074,26,0,5,q[1]+(q[3]-q[4])/2)}
  if(bare&&!collar)ring(7,R,-.048,section(B.hips,-.05)[2]+.012,(section(B.hips,-.05)[3]+section(B.hips,-.05)[4])/2+.012,.0055,24,0,5,-.013);
  // the open front, cut out of the outer cloth alone, so it keeps an edge and the shirt shows inside it
  if(open){const f=y=>depth(outer,0,y,1),wide=blazer?[.078,.036,.004]:out==='jacket'?[.074,.050,.040]:[.090,.062,.048];
    cut(6,C,[0,.53,f(.45)+.010],C,[0,.33,f(.33)+.012],wide[0],wide[1]);cut(6,C,[0,.33,f(.33)+.012],C,[0,blazer?.150:.06,f(blazer?.150:.06)+.014],wide[1],wide[2]);if(blazer)cut(6,R,[0,-.035,.150],R,[0,-.090,.150],.004,.045);else cut(6,C,[0,.06,f(.06)+.014],R,[0,-.09,.125],wide[2],wide[2]*(out==='jacket'?1:1.25))}
  // the neck of it
  const w=her?.88:1,round=(m,a0,a1,n,y,rx,rz,r,up=.018,q=5,cz=-.014)=>{const p=i=>{const a=a0+i/n*(a1-a0);return [Math.sin(a)*rx*w,y+up*(1-Math.cos(a))*.5,cz+Math.cos(a)*rz*w]};for(let i=0;i<n;i++)add(m,C,p(i),C,p(i+1),r,r,q)};
  if(out!=='kurta'&&out!=='dress'&&!collar)round(7,0,TAU,18,.470,.066,.060,.0068,.028,5,-.008); // the shirt's own neck
  if(collar&&out!=='kurta'&&out!=='dress'&&out!=='hoodie'){ // a shirt's collar: a band, folded over to two points
    for(let i=0;i<3;i++)round(7,.12,TAU-.12,18,.478+i*.0075,.064,.058,.0070,.026,6,-.010);
    round(7,.70,TAU-.70,14,.480,.074,.067,.0075,.030,7,-.010);
    for(const x of [1,-1]){const z=(X,y)=>depth(under,X,y,1);for(let i=0;i<6;i++)add(7,C,[(.013+i*.0095)*x,.484+i*.0040,.054-i*.0075],C,[(.036+i*.0068)*x,.418+i*.0105,z(.036+i*.0068,.418+i*.0105)+.008],.0085,.0082,7)}}
  if(W.tie){const o=(y,e)=>depth(under,0,y,1)+e; // the knot and the blade
    add(2,C,[0,.470,.058],C,[0,.442,o(.442,.013)],.0135,.0095,5);
    const Y=blazer?[.440,.395,.350,.305,.260,.215,.190]:[.440,.395,.350,.300,.250,.200,.150]; // it lies on the shirt all the way down
    for(const j of [-1,0,1]){for(let i=0;i<6;i++)add(2,C,[j*(.005+i*.0018),Y[i],o(Y[i],.010)],C,[j*(.0068+i*.0018),Y[i+1],o(Y[i+1],.010)],.0066,.0068,7);if(!blazer)add(2,C,[j*.0158,.150,o(.150,.010)],C,[0,.112,o(.112,.009)],.0068,.0060,7)}}
  if(bare&&collar&&pants){const y=.050,q=section(B.hips,y);for(let i=0;i<3;i++)ring(8,R,y-.007+i*.007,q[2]+.014,(q[3]+q[4])/2+.014,.0066,30,0,4,q[1]+(q[3]-q[4])/2);add(4,R,[-.011,y,q[1]+q[3]+.020],R,[.011,y,q[1]+q[3]+.020],.0085,.0085,3)} // a belt
  if(out==='jacket')for(let i=0;i<4;i++)round(6,.78,TAU-.78,20,.484+i*.0070,.074-i*.0015,.068-i*.0015,.0085,.022,9); // a rib that stands up
  if(out==='overcoat'||blazer){ // a notched collar and its lapels, folded back on the chest
    round(6,.95,TAU-.95,14,blazer?.478:.492,.080,.074,blazer?.0090:.0135,.030,8);
    for(const x of [1,-1]){const o=(X,y,e)=>[X*x,y,depth(outer,X,y,1)+e];
      for(let i=0;i<4;i++){const a=o(.066+i*.012,.452-i*.006,.006),b=blazer?o(.010+i*.006,.150+i*.034,.005):o(.050+i*.001,.250+i*.028,.007);add(6,C,a,C,b,blazer?.0072:.0100,.0065-(blazer?.0015:0),8)}
      add(6,C,o(.062,.482,.004),C,o(.108,.452,.007),.0110,.0075,7)}}
  if(out==='hoodie'){ // the hood, lying down: a thick roll round the neck and a pouch behind it
    round(6,.55,TAU-.55,16,.470,.088,.080,.0220,.034,16);
    for(const [X,y,z,r] of [[0,.470,-.108,.040],[0,.420,-.128,.040],[0,.372,-.122,.026]])add(6,C,[-.052+X,y,z+.010],C,[.052+X,y,z+.010],r,r,26);
    for(const x of [1,-1]){const z=y=>depth(outer,.038,y,1)+.004,p=[.440,.405,.370,.335,.302-.018*x].map((y,i)=>[(.041-.0008*i)*x,y,z(y)+(i?0:.004)]);for(let i=1;i<5;i++)add(7,C,p[i-1],C,p[i],.0054,.0054,2);add(4,C,p[4],C,[p[4][0],p[4][1]-.016,z(p[4][1]-.016)],.0064,.0060,2)}}
  if(out==='kurta')for(let i=0;i<3;i++)round(6,.10,TAU-.10,18,.474+i*.008,.063,.058,.0088,.024,10,-.010); // a band collar
  if(out==='jacket'){for(const x of [1,-1])add(4,C,[.0525*x,.052,depth(outer,.052,.052,1)+.002],C,[.0525*x,.030,depth(outer,.052,.040,1)+.003],.0044,.0034,2)} // the zip's pull
  // neck and throat
  const nk=her?.80:1+.10*(k.bulk||0);add(1,C,[0,.440,-.022],P.head,[0,.055,-.012],.052*nk,.0445*nk,18);
  for(const x of [1,-1])add(1,C,[.012*x,.462,.030],P.head,[(her?.033:.044)*x,.052,-.018],.0085,.0125*nk,14);
  if(out==='dress')cut(6,C,[0,.50,.055],C,[0,.375,depth(outer,0,.375,1)+.004],.064,.012); // an open neck, cut to a point
  if(out==='dress')form(1,C,B.trunk,20,.30)
  if(W.scarf){for(let i=0;i<3;i++)round(2,0,TAU,16,.470+i*.021,.086-i*.007,.082-i*.006,.0195,.016,9);
    const z=y=>depth(outer,.05,y,1)+.012;for(const j of [0,1]){const X=.040+.026*j;add(2,C,[X,.462,z(.44)],C,[X+.006,.300,z(.300)],.0175,.0175,10);add(2,C,[X+.006,.300,z(.300)],C,[X+.004,.130,z(.130)+.004],.0175,.0165,10)}}
  if(W.headphones){round(8,.75,TAU-.75,16,.500,.098,.092,.0072,.020,4);for(const x of [1,-1]){add(8,C,[.066*x,.488,.060],C,[.078*x,.486,.072],.031,.029,6);add(4,C,[.0745*x,.487,.083],C,[.0785*x,.486,.090],.016,.014,3)}}
  if(W.watch){const F=P.fore_l,q=section(B.barel.fore,-.205),r=full||out==='kurta'?.018:.003;ring(8,F,-.222,q[2]+r*.3,q[3]+r*.3,.0062,16,0,3);add(4,F,[q[2]+.004,-.216,0],F,[q[2]+.004,-.228,0],.0135,.0135,3)}
}

// Where a point lies on its garment, so seams, ribs, pockets and folds can be painted on it and move with it.
function at(on,W,mat,pool,part,root){
  if(pool===2&&mat===3){const q=on('root'),h=on(q[0]>0?'thigh_l':'thigh_r');return [r_(Math.atan2(q[0],q[2]))*.18,h[1]-SKIRT+.016,24]}
  if(pool===2){const q=on('root'),h=on(q[0]>0?'thigh_l':'thigh_r');return [r_(Math.atan2(q[0],q[2]))*.18,h[1]-LONG[W.outer]+.021,16]}
  if(pool)return [0,9,0];
  const arm=/^(arm|fore)_/.test(part),leg=/^(thigh|shin)_/.test(part),s=part.slice(-1),top=W.outer?6:7;
  if(mat===6||mat===7){
    if(mat===7&&W.socks&&(leg||(/^foot_/.test(part)&&on('foot_'+s)[1]>.03))){const q=on('shin_'+s);return [r_(Math.atan2(q[0],q[2]))*.045,.40+q[1],10]}
    if(/^foot_/.test(part)||(mat===7&&leg)){const q=on('foot_'+s);return [q[2],q[1]+.032,15]}
    if(arm){const f=on('fore_'+s),q=on('arm_'+s);if(mat===6&&(W.outer==='jacket'||W.outer==='hoodie')&&f[1]<-.186)return [r_(Math.atan2(f[0],f[2]))*.034,-f[1]-.186,10];return [r_(Math.atan2(q[0],q[2]))*.05,q[1]+.31,mat===7&&W.under!=='shirt'?20:12]}
    const q=on('chest'),r=on('root');
    if(mat===6&&W.outer==='jacket'&&(r[1]<.041||(q[1]>.476&&Math.hypot(q[0],q[2]+.014)<.098)))return [r_(Math.atan2(q[0],q[2]))*(r[1]<.041?.15:.075),r[1]<.041?.041-r[1]:q[1]-.476,10];
    if(mat===6&&W.outer==='hoodie'&&r[1]<.003)return [r_(Math.atan2(q[0],q[2]))*.15,.003-r[1],10];
    return [q[0],q[1],mat===7?(q[2]<-.012?22:19):q[2]<-.012?17:11]}
  if(mat===3&&W.legs==='skirt'){const q=on('root'),h=on(q[0]>0?'thigh_l':'thigh_r');return [r_(Math.atan2(q[0],q[2]))*.18,h[1]-SKIRT+.016,24]}
  if(mat===3){const q=on(leg?'thigh_'+s:'root'),n=leg?on('shin_'+s):q;return leg?[r_(Math.atan2(q[0],q[2]))*.075,n[1]+.45,13]:[Math.atan2(r_(q[0]),q[2])*.12,q[1]+.92,13]}
  if(mat===8&&/^(foot|shin)_/.test(part)){const q=on('foot_'+s);return [q[2],q[1],14]}
  if(mat===2&&W.tie&&!W.scarf){const q=on('chest');return [q[0],q[1],23]}
  if(mat===2){const q=on('chest');return [q[0],q[1],18]}
  return [0,9,0]}
const r_=Math.abs;
// what the painter needs to know: the outside garment, the legs, and whether the shoes are trainers
// how far below the hip joint a long garment ends (0: nothing long is worn), so what is under it can lie flat
const hem=W=>LONG[W.outer]||0;
const dials=W=>[['jacket','hoodie','overcoat','kurta','dress','blazer'].indexOf(W.outer)+1,['jeans','slim','wide','skirt'].indexOf(W.legs)+1,(W.feet?1:0)+(W.chain?2:0)+(W.under==='shirt'?4:0)];
window.KosikaWardrobe={hem,of,dials,colours,shapes,at,DYE};
})();
