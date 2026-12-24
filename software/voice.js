// Kosika's voice: speaks a line that std/software_speech.kos planned, from numbers alone.
//
//   KosikaVoice.speak(line, rate)   a Float32Array, the same every time
//
// line: {hz, tract, age, phones: [{p, t, dur, up}]}. It works as a throat does. A buzz from the vocal
// cords, or breath, or both, passes through five resonances (formants) whose places say which vowel is
// heard; the hiss of s, f or sh is noise shaped by its own resonances. No recording and no model is
// used. The method, and the starting values for the American sounds, follow Dennis Klatt's published
// synthesizer (Journal of the Acoustical Society of America 67, 1980).
(function(root){
const TAU=Math.PI*2,mix=(a,b,u)=>a+(b-a)*u,soft=u=>{u=Math.min(1,Math.max(0,u));return u*u*(3-2*u)};
// Vowels and the sounds like them: the first three resonances and their widths, and where they move to
const V={IY:[[310,2020,2960,55,180,350],[290,2090,3000,60,200,400]],IH:[[400,1800,2570,50,100,140],[460,1640,2590,55,100,140]],EY:[[480,1720,2520,70,100,200],[330,2050,2620,55,100,200]],EH:[[530,1680,2500,60,90,180],[600,1560,2530,60,90,190]],
  AE:[[640,1680,2450,70,140,280],[660,1520,2470,70,120,280]],AA:[[720,1190,2600,110,70,160],[690,1210,2600,110,70,160]],AO:[[590,930,2570,90,90,90],[620,1010,2600,90,100,90]],AH:[[620,1220,2550,80,60,140],[600,1250,2550,80,60,140]],
  AX:[[490,1420,2500,70,80,140],[480,1430,2500,70,80,140]],OW:[[540,1080,2320,80,70,80],[440,870,2300,80,70,80]],UH:[[450,1100,2350,80,100,80],[490,1170,2390,80,100,80]],UW:[[340,1180,2220,65,110,140],[310,920,2200,65,110,140]],
  ER:[[470,1270,1560,90,60,110],[430,1310,1570,90,60,110]],AY:[[680,1190,2550,100,70,180],[390,1930,2580,70,100,200]],AW:[[680,1250,2550,80,70,140],[410,900,2350,80,80,80]],OY:[[540,930,2400,80,100,130],[350,1860,2480,60,120,180]],
  W:[[290,640,2180,55,80,60]],Y:[[265,2120,3020,45,200,400]],R:[[320,1090,1450,70,100,120]],L:[[350,1000,2850,60,90,200]],
  M:[[280,1150,2130,50,150,200]],N:[[280,1500,2480,50,150,220]],NG:[[280,2050,2700,50,150,250]]};
// The places a closed or hissing mouth pulls the resonances to, the loudness of its noise at each
// resonance from the second to the sixth and straight past them all, in decibels, and its voicing
const C={P:[[400,1000,2150,200,140,200],[0,0,0,0,0,60],0],B:[[220,1000,2150,60,110,130],[0,0,0,0,0,56],1],T:[[400,1680,2650,250,120,220],[0,30,45,58,64,0],0],D:[[220,1680,2650,60,100,170],[0,40,52,55,54,0],1],
  K:[[320,1900,2650,220,150,280],[56,46,46,46,0,0],0],G:[[220,1900,2650,60,150,250],[52,42,42,42,0,0],1],F:[[340,1050,2120,180,120,150],[0,0,0,0,0,57],0],V:[[230,1050,2120,60,90,120],[0,0,0,0,0,51],1],
  TH:[[320,1290,2560,180,90,180],[0,0,0,0,30,51],0],DH:[[270,1290,2560,60,80,170],[0,0,0,0,24,44],1],S:[[320,1420,2560,180,80,180],[0,0,0,36,60,0],0],Z:[[250,1420,2560,65,60,170],[0,0,0,32,54,0],1],
  SH:[[310,1820,2720,180,100,260],[0,58,54,50,46,0],0],ZH:[[260,1820,2720,65,90,250],[0,52,48,44,40,0],1],CH:[[340,1800,2780,180,90,260],[0,58,56,54,46,0],0],JH:[[250,1800,2780,60,80,250],[0,50,50,48,44,0],1],HH:[[500,1500,2500,180,120,180],[0,0,0,0,0,0],0]};
const STOP={P:.062,B:.012,T:.066,D:.016,K:.074,G:.022,CH:.075,JH:.055},NASAL={M:1,N:1,NG:1};
const name=p=>p.replace(/\d/g,''),kind=p=>p==='AH0'?'AX':name(p),db=v=>v>0?Math.pow(10,(v-60)/20):0;

// The plan of the mouth: for every 4 ms, where the resonances are and how loud each source is.
function mouth(line){
  const H=.004,ph=line.phones.filter(p=>p.p==='_'||V[kind(p.p)]||C[name(p.p)]),n=ph.length,end=n?ph[n-1].t+ph[n-1].dur:0,N=Math.ceil((end+.12)/H),F=[];
  const place=(p,u)=>{const k=kind(p.p);if(V[k]){const a=V[k][0],b=V[k][1]||a,w=soft((u-.28)/.60);return a.map((v,i)=>mix(v,b[i],w))}return C[name(p.p)]?C[name(p.p)][0]:null};
  // a sound with no place of its own takes its neighbour's: h is a breath through the next vowel
  const spot=(i,u)=>{const p=ph[i];if(!p)return null;if(name(p.p)==='HH'&&ph[i+1]&&ph[i+1].p!=='_'){const q=place(ph[i+1],0);if(q)return [q[0]+60,q[1],q[2],160,120,180]}
    if((name(p.p)==='K'||name(p.p)==='G')){const q=ph[i+1]&&place(ph[i+1],0)||ph[i-1]&&place(ph[i-1],1);if(q){const c=C[name(p.p)][0];return [c[0],Math.min(2250,Math.max(1050,q[1]*1.06+120)),Math.max(2150,Math.min(2800,q[1]*.5+1500)),c[3],c[4],c[5]]}}
    return place(p,u)};
  let j=0;
  for(let f=0;f<N;f++){const t=f*H;while(j<n-1&&t>=ph[j].t+ph[j].dur)j++;
    const p=ph[j],a=p?t-p.t:0,b=p?p.t+p.dur-t:0,k=p?name(p.p):'_',done=!p||t>end;
    let R=spot(j,p?a/p.dur:0);
    // the mouth is always on its way: each sound leans towards the ones beside it
    const ease=(q,near)=>{const s=ph[q];if(!s)return;const o=spot(q,q<j?1:0);if(!o)return;if(!R){R=o;return}const w=V[k]&&!NASAL[k]?.030:.024,g=.5*(1-soft(near/w));if(g>0)R=R.map((v,i)=>mix(v,o[i],g))};
    ease(j-1,a);ease(j+1,b);if(!R)R=F.length?F[f-1].R:[500,1500,2500,80,100,150];
    let voice=0,breath=0,hiss=0,noise=null,nose=0;
    const st=STOP[k];
    if(done||k==='_'){voice=0}
    else if(NASAL[k]){voice=.62;nose=1}
    else if(V[k]&&k.length>1||kind(p.p)==='AX'){const s=/1/.test(p.p)?1:/0/.test(p.p)?.74:.88;voice=s*Math.min(1,.55+a/.05,.42+b/.07)}
    else if(V[k])voice=k==='R'||k==='L'?.85:.70;
    else if(k==='HH'){breath=.55;voice=.10}
    else if(st){ // shut, then a burst, then breath until the voice comes back
      const c=C[k],shut=Math.max(.02,p.dur-st),after=ph[j+1],soft1=j>0&&name(ph[j-1].p)==='S',last=!after||after.p==='_';
      if(a<shut){voice=c[2]?.17*Math.min(1,(shut-a)/.02):0;R=[c[2]?190:R[0],R[1],R[2],R[3],R[4],R[5]]}
      else{const q=a-shut;noise=c[1];if(k==='CH'||k==='JH')hiss=Math.min(1,q/.012)*Math.min(1,b/.018);else hiss=Math.exp(-q/(c[2]?.006:.011))*(last?.6:1);
        if(!c[2]&&k!=='CH')breath=(soft1?.12:.50)*Math.min(1,q/.012)*(last?.35:1);if(c[2])voice=.35}}
    else{const c=C[k];noise=c[1];hiss=Math.min(1,a/.028)*Math.min(1,.15+b/.030);voice=c[2]?.36:0}
    if(!done&&p&&V[k]&&(name((ph[j-1]||{p:''}).p) in STOP)&&!C[name(ph[j-1].p)][2]&&a<.02)breath=Math.max(breath,.3*(1-a/.02));
    const near=q=>ph[q]&&NASAL[name(ph[q].p)];if(!nose&&V[k]){if(near(j+1))nose=.5*(1-soft(b/.07));if(near(j-1))nose=Math.max(nose,.5*(1-soft(a/.04)))}
    F.push({R,voice,breath,hiss,noise,nose})}
  // no source jumps: a little smoothing, except where a burst must be sudden
  for(const key of ['voice','breath','nose']){let y=0;const q=F.map(f=>f[key]);for(let i=0;i<N;i++){const s=((q[i-1]??q[i])+2*q[i]+(q[i+1]??q[i]))/4;y=s;F[i][key]=y}}
  // the voice's pitch: it glides through the middle of each voiced sound
  const pts=ph.filter(p=>p.p!=='_').map(p=>[p.t+p.dur*.5,p.up]);let q=0;
  for(let i=0;i<N;i++){const t=i*H;while(q<pts.length-1&&pts[q+1][0]<t)q++;const A=pts[q],B=pts[q+1];F[i].up=!A?0:!B||t<A[0]?A[1]:mix(A[1],B[1],soft((t-A[0])/(B[0]-A[0])))}
  let y=F.length?F[0].up:0;for(const f of F){y+=(f.up-y)*.16;f.up=y}
  return {F,H,end}}

function speak(line,rate){
  const {F,H,end}=mouth(line),N=Math.ceil((end+.10)*rate),out=new Float32Array(N);if(!F.length)return out;
  let s=((line.words||'').length*7919+Math.round(line.hz)*31+12345)>>>0;const rnd=()=>{s^=s<<13;s>>>=0;s^=s>>>17;s^=s<<5;s>>>=0;return s/2147483648-1};
  const tract=1/(line.tract||1),age=line.age||0,hz=line.hz||120,high=hz>165;
  // one resonance, as Klatt writes it: y = a x + b y1 + c y2
  const res=()=>{let a=1,b=0,c=0,y1=0,y2=0;return {set(f,bw,peak){const r=Math.exp(-Math.PI*bw/rate);c=-r*r;b=2*r*Math.cos(TAU*Math.min(f,rate*.46)/rate);a=peak?(1-r)*2:1-b-c},go(x){const y=a*x+b*y1+c*y2;y2=y1;y1=y;return y}}};
  const zero=()=>{let a=1,b=0,c=0,x1=0,x2=0;return {set(f,bw){const r=Math.exp(-Math.PI*bw/rate),C=-r*r,B=2*r*Math.cos(TAU*f/rate),A=1-B-C;a=1/A;b=-B/A;c=-C/A},go(x){const y=a*x+b*x1+c*x2;x2=x1;x1=x;return y}}};
  const T=[res(),res(),res(),res(),res()],NP=res(),NZ=zero(),P=[res(),res(),res(),res(),res()],tilt=res();
  const F4=3350*tract,F5=4150*tract,F6=5200*Math.min(1.12,tract);
  let phase=0,T0=1,shake=0,strong=1,last=0,g=0,prev=0,hp=0,hpx=0;tilt.set(0,high?6000:7000);
  const step=Math.round(H*rate),now={voice:0,breath:0,hiss:0};
  for(let i=0;i<N;i++){
    const fi=Math.min(F.length-1,Math.floor(i/step)),f=F[fi],n=F[Math.min(F.length-1,fi+1)],u=(i%step)/step;
    if(i%16===0){const R=f.R.map((v,k)=>mix(v,n.R[k],u));
      T[0].set(Math.max(R[0]*Math.pow(tract,.6),hz*(high?1.05:1)),R[3]*1.25);T[1].set(R[1]*tract,R[4]);T[2].set(R[2]*tract,R[5]);T[3].set(F4,260);T[4].set(F5,330);
      const nose=mix(f.nose,n.nose,u);NP.set(270,100);NZ.set(270+190*nose,100);
      P[0].set(R[1]*tract,R[4]*1.1,1);P[1].set(R[2]*tract,R[5]*1.1,1);P[2].set(F4,280,1);P[3].set(F5*1.02,340,1);P[4].set(F6,900,1)}
    // the cords: open for part of each cycle, then snapping shut, with the unevenness of a real throat
    const up=mix(f.up,n.up,u);
    if(phase>=1){phase-=1;shake=shake*.55+rnd()*(.0065+.008*age);strong=1+rnd()*(.035+.07*age)}
    const pitch=hz*Math.pow(2,up/12)*(1+shake+.022*age*Math.sin(TAU*5.3*i/rate)+.004*Math.sin(TAU*2.7*i/rate));phase+=pitch/rate;
    const open=high?.66:.58,w=phase%1/open;g=w<1?w*w*(1-w)*6.75:0; // Rosenberg's shape: a slow rise and a quick fall
    const flow=(g-last)*rate/pitch*.16;last=g;
    now.voice+=(mix(f.voice,n.voice,u)-now.voice)*.012;now.breath+=(f.breath-now.breath)*.01;now.hiss+=(f.hiss-now.hiss)*(f.hiss>now.hiss?.05:.01);
    const air=rnd(),buzz=tilt.go(flow)*now.voice*strong,sigh=air*(now.breath*.10+now.voice*(high?.012:.007)*(1+age)*(w<1?1:.35));
    let x=NZ.go(NP.go(buzz+sigh));for(let k=4;k>=0;k--)x=T[k].go(x);
    // the hiss does not go through the throat: it is made at the teeth and lips
    let h=0;if(now.hiss>.001){const A=(f.noise||now.noise||[]);now.noise=A;const v=rnd()*now.hiss*(now.voice>.05?.62+.38*(w<1?1:-.4):1);let sign=1;for(let k=0;k<5;k++){if(A[k])h+=sign*P[k].go(v)*db(A[k])*[.9,.8,.9,1,1.6][k];sign=-sign}h+=v*db(A[5]||0)*.10}
    const y=x*.30+h*.24;hp=.995*(hp+y-hpx);hpx=y;out[i]=hp*Math.min(1,(N-i)/(rate*.03));prev=y}
  // one loudness for every line, with its peaks held down so that quiet sounds are heard
  let e=0,c=0;for(const v of out)if(Math.abs(v)>1e-4){e+=v*v;c++}const k=.17/Math.sqrt(e/(c||1)||1);for(let i=0;i<N;i++)out[i]=Math.tanh(out[i]*k*1.1)*.95;
  return out}
root.KosikaVoice={speak,mouth};
})(typeof window!=='undefined'?window:globalThis);
