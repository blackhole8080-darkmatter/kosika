// Plays a Kosika sound plan (std/software_sound.kos): every sound is worked out from its numbers here,
// with no recorded samples, so a film's sound is Kosika's own.
//
//   KosikaSound.render(plan, rate) gives {left, right, rate}: two Float32Arrays, the same every time
//   KosikaSound.render(plan, rate, true) leaves it at the level the plan says, for mixing into a film
//   KosikaSound.wav({left, right, rate}) gives the bytes of a 16-bit stereo WAV file
//
// A plan is {seconds, sounds: [{kind, t, dur, hz, from, gain, pan, curve}]}. Wind, cloth and flutter are
// filtered noise that follows a curve; steps, thuds and paper are short bursts; drone, string, bell and
// drum are sums of ringing partials; the flute is a breathy tone that slides between its notes. A plan with
// lines in it is spoken by software/voice.js, and everything else makes room for the words.
(function(root){
  const TAU=Math.PI*2;
  const noise=seed=>{let s=(seed*2654435761+12345)>>>0;return ()=>{s^=s<<13;s>>>=0;s^=s>>>17;s^=s<<5;s>>>=0;return s/2147483648-1}};
  // a curve of {t, v} read at t, walking forward
  const reader=keys=>{let i=0;return t=>{if(!keys||!keys.length)return 1;while(i<keys.length-1&&keys[i+1].t<=t)i++;const a=keys[i],b=keys[i+1];if(!b||t<=a.t)return a.v;const u=(t-a.t)/(b.t-a.t);return a.v+(b.v-a.v)*u*u*(3-2*u)}};
  // a two-pole filter whose middle can move while it runs: gives low, band and high
  const filter=rate=>{let lo=0,bd=0;return (x,hz,q)=>{const f=2*Math.sin(Math.PI*Math.min(hz,rate/6.5)/rate),hi=x-lo-q*bd;bd+=f*hi;lo+=f*bd;return [lo,bd,hi]}};
  // ringing partials: [times the pitch, how loud, how fast it dies]
  const RING={
    drone:[1,2,3,4,5,6,7,8,9,10,11,12].map(n=>[n*(1+.00018*n*n),[.9,.7,.62,.52,.44,.38,.30,.26,.2,.16,.12,.1][n-1],.55+.10*n]),
    string:[1,2,3,4,5,6,8].map(n=>[n*(1+.0004*n*n),1/Math.pow(n,1.15),2.0+1.1*n]),
    bell:[[1,1,1.0],[2.01,.55,1.5],[2.76,.42,2.1],[5.40,.22,3.6],[8.93,.10,6]],
    clash:[[1,1,2.6],[1.52,.8,3.1],[2.31,.7,3.9],[3.17,.5,5],[4.63,.4,6.5],[6.21,.3,9]]};
  function render(plan,rate=48000,raw=false){
    const N=Math.ceil(plan.seconds*rate),dry=[new Float32Array(N),new Float32Array(N)],wet=[new Float32Array(N),new Float32Array(N)];
    (plan.sounds||[]).forEach((s,n)=>{
      const i0=Math.max(0,Math.round(s.t*rate)),i1=Math.min(N,Math.round((s.t+s.dur)*rate));if(i1<=i0)return;
      const a=(s.pan+1)*Math.PI/4,gl=Math.cos(a)*1.414,gr=Math.sin(a)*1.414,rnd=noise(n+7),rnd2=noise(n+1009),music=!!RING[s.kind]||s.kind==='flute'||s.kind==='drum',send=music?.42:s.kind==='wind'?0:.20;
      const put=(i,l,r)=>{l*=s.gain*gl;r*=s.gain*gr;dry[0][i]+=l;dry[1][i]+=r;wet[0][i]+=l*send;wet[1][i]+=r*send};
      const end=i=>Math.min(1,(i1-i)/(rate*.02)); // nothing stops with a click
      if(s.kind==='wind'){const c=reader(s.curve),L=filter(rate),R=filter(rate),L2=filter(rate),R2=filter(rate);let pl=0,pr=0;
        for(let i=i0;i<i1;i++){const t=i/rate,v=c(t),g=v*(1+.30*Math.sin(t*.9+1)*Math.sin(t*.37)),hz=s.hz*(.55+1.5*v+.22*Math.sin(t*.61));pl=pl*.96+rnd()*.20;pr=pr*.96+rnd2()*.20;
          const w=.5+1.4*v,l=L(pl,hz,.8)[1]*w+L2(rnd()*.10,hz*3.1,.35)[1]*v*v*.9,r=R(pr,hz*1.07,.8)[1]*w+R2(rnd2()*.10,hz*2.9,.35)[1]*v*v*.9;put(i,l*g*1.5,r*g*1.5)}}
      else if(s.kind==='cloth'||s.kind==='flutter'){const c=reader(s.curve),F=filter(rate);let ph=0;const lo=s.kind==='cloth'?900:1900;
        for(let i=i0;i<i1;i++){const t=i/rate,v=c(t);ph+=s.hz*(.6+.8*v)*(1+.35*Math.sin(t*2.3+n)*Math.sin(t*5.1))/rate;const f=ph-Math.floor(ph),env=Math.pow(1-f,3)*Math.min(1,f*14)*(.55+.45*Math.sin(Math.floor(ph)*12.9898)),x=F(rnd(),lo*(.8+.7*v),.9)[1]*env*v*(s.kind==='cloth'?3:2.6);put(i,x,x)}}
      else if(s.kind==='step'||s.kind==='thud'){const big=s.kind==='thud',F=filter(rate),G=filter(rate);let ph=0;
        for(let i=i0;i<i1;i++){const u=(i-i0)/rate,hz=s.hz*(1+(big?1.6:.7)*Math.exp(-u*(big?30:60)));ph+=hz/rate;
          const body=Math.sin(ph*TAU)*Math.exp(-u*(big?7:26))*Math.min(1,u*600),scuff=F(rnd(),big?520:1100,.9)[1]*Math.exp(-u*(big?16:34)),grit=big?G(rnd()*(rnd2()>.93?2.4:.12),2600,.7)[1]*Math.exp(-u*5)*.5:0,x=(body*(big?1.1:1.3)+scuff*(big?.9:1.5)+grit)*end(i);put(i,x,x)}}
      else if(s.kind==='paper'){const F=filter(rate),at=Array.from({length:7},(_,k)=>k/7*s.dur*(.8+.3*rnd()));
        for(let i=i0;i<i1;i++){const u=(i-i0)/rate;let e=0;at.forEach((q,k)=>{if(u>q)e+=Math.exp(-(u-q)*(38+k*9))*(.5+.5*((k*37)%5)/5)});const x=F(rnd(),3300,.6)[1]*e*2*end(i);put(i,x,x)}}
      else if(s.kind==='drum'){let ph=0,p2=0;const F=filter(rate);for(let i=i0;i<i1;i++){const u=(i-i0)/rate,hz=s.hz*(1+.55*Math.exp(-u*24));ph+=hz/rate;p2+=hz*1.98/rate;const x=(Math.sin(ph*TAU)*Math.exp(-u*5.2)+.35*Math.sin(p2*TAU)*Math.exp(-u*9)+F(rnd(),1500,.8)[1]*Math.exp(-u*90)*.7)*Math.min(1,u*900)*end(i);put(i,x,x)}}
      else if(s.kind==='flute'){let ph=0;const F=filter(rate),from=s.from>0?s.from:s.hz*.97,len=s.dur;
        for(let i=i0;i<i1;i++){const u=(i-i0)/rate,slide=1-Math.exp(-u*(s.from>0?20:34)),vib=1+.0055*Math.sin(TAU*5.1*u)*Math.min(1,Math.max(0,(u-.28)*2.5)),hz=from*Math.pow(s.hz/from,slide)*vib;ph+=hz/rate;
          const env=Math.min(1,u/.075)*Math.min(1,Math.max(0,len-u)/.10)*(.84+.16*Math.sin(TAU*5.1*u+.6)*Math.min(1,Math.max(0,(u-.3)*2))),w=ph*TAU;
          const x=(Math.sin(w)+.26*Math.sin(2*w+.4)+.13*Math.sin(3*w)+.04*Math.sin(4*w)+F(rnd(),hz*2.1,.30)[1]*(.11+.35*Math.exp(-u*22)))*env*.62;put(i,x,x)}}
      else if(RING[s.kind]){const parts=RING[s.kind],k=s.kind,norm=1/parts.reduce((q,p)=>q+p[1],0)*2.1,ps=parts.filter(p=>p[0]*s.hz<rate*.42).map((p,j)=>({w:TAU*p[0]*s.hz/rate,g:p[1]*norm,d:p[2],j}));
        for(let i=i0;i<i1;i++){const m=i-i0,u=m/rate,att=Math.min(1,u*(k==='drone'?60:700));let l=0,r=0;
          for(const p of ps){let e=p.g*Math.exp(-u*p.d*(k==='drone'?.9:1));
            if(k==='drone')e*=.45+.75*Math.pow(.5+.5*Math.sin(u*(1.9+.23*p.j)-p.j*.75),2); // the buzz that climbs a tanpura's string
            const x=Math.sin(p.w*m+p.j)*e,y=k==='string'||k==='drone'?Math.sin(p.w*1.0016*m+p.j*2)*e:x;l+=x*.62+y*.38;r+=x*.38+y*.62}
          put(i,l*att*end(i),r*att*end(i))}}
    });
    // the voices: up close, with a little of the room, and the rest of the sound a step back while they speak
    if((plan.lines||[]).length){const back=new Float32Array(N).fill(1),said=[new Float32Array(N),new Float32Array(N)],echo=new Float32Array(N);
      for(const l of plan.lines){const v=root.KosikaVoice.speak(l,rate),i0=Math.round(l.t*rate),a=((l.pan||0)*.6+1)*Math.PI/4,gl=Math.cos(a)*2.7*l.gain,gr=Math.sin(a)*2.7*l.gain;
        for(let i=0;i<v.length&&i0+i<N;i++){said[0][i0+i]+=v[i]*gl;said[1][i0+i]+=v[i]*gr;echo[i0+i]+=v[i]*l.gain*.10}
        for(let i=Math.max(0,i0-rate*.25|0);i<Math.min(N,i0+v.length+rate*.4);i++){const u=Math.min((i-i0+rate*.25)/(rate*.25),(i0+v.length+rate*.4-i)/(rate*.4),1);back[i]=Math.min(back[i],1-.76*u*u*(3-2*u))}}
      for(let c=0;c<2;c++)for(let i=0;i<N;i++){dry[c][i]=dry[c][i]*back[i]+said[c][i];wet[c][i]=wet[c][i]*back[i]+echo[i]}}
    // the room: eight delays feeding each other, darker each time round
    const D=[1557,1617,1491,1422,1277,1356,1188,1116].map(d=>Math.round(d*2.1*rate/48000)),B=D.map(d=>new Float32Array(d)),P=D.map(()=>0),lp=D.map(()=>0);
    const out=[new Float32Array(N),new Float32Array(N)];
    for(let i=0;i<N;i++){let sum=0;const v=[];for(let k=0;k<8;k++){v[k]=B[k][P[k]];sum+=v[k]}
      let l=0,r=0;for(let k=0;k<8;k++){const y=v[k]-sum*.25;lp[k]+=(y-lp[k])*.46;B[k][P[k]]=(k%2?wet[1][i]:wet[0][i])*.5+lp[k]*.86;if(++P[k]===D[k])P[k]=0;if(k%2)r+=v[k];else l+=v[k]}
      out[0][i]=dry[0][i]+l*.42;out[1][i]=dry[1][i]+r*.42}
    if(raw)return {left:out[0],right:out[1],rate};
    // one level for the whole film, with a soft ceiling, and gentle ends
    let peak=0;for(const c of out)for(let i=0;i<N;i++)peak=Math.max(peak,Math.abs(c[i]));const g=peak>0?1.15/peak:0,fi=rate*.25,fo=rate*Math.min(1.2,plan.seconds*.2);
    for(const c of out)for(let i=0;i<N;i++)c[i]=Math.tanh(c[i]*g)*Math.min(1,i/fi,(N-1-i)/fo);
    return {left:out[0],right:out[1],rate}}
  function wav({left,right,rate}){const n=left.length,b=new DataView(new ArrayBuffer(44+n*4)),text=(o,s)=>{for(let i=0;i<s.length;i++)b.setUint8(o+i,s.charCodeAt(i))};
    text(0,'RIFF');b.setUint32(4,36+n*4,true);text(8,'WAVEfmt ');b.setUint32(16,16,true);b.setUint16(20,1,true);b.setUint16(22,2,true);b.setUint32(24,rate,true);b.setUint32(28,rate*4,true);b.setUint16(32,4,true);b.setUint16(34,16,true);text(36,'data');b.setUint32(40,n*4,true);
    for(let i=0;i<n;i++){b.setInt16(44+i*4,Math.max(-1,Math.min(1,left[i]))*32767,true);b.setInt16(46+i*4,Math.max(-1,Math.min(1,right[i]))*32767,true)}return new Uint8Array(b.buffer)}
  root.KosikaSound={render,wav};
})(typeof window!=='undefined'?window:globalThis);
