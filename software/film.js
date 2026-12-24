// Joins shots into a film from a plan (std/software_film.kos): which picture is seen at a moment and how
// two of them mix, and one soundtrack out of every shot's own sound and the music. Only sums, no files,
// so the same code can run in a page; software/film.mjs reads and writes the files.
//
//   KosikaFilm.at(film, t)          what is on the screen at t: {main, under, mix, join, dark, white, close, titles}
//   KosikaFilm.paint(out, W, H, now, a, b)   one frame, from the main shot's frame a and the one under it b (rgb24)
//   KosikaFilm.letter(out, W, H, card, alpha)   a title card {y, h, rgba} laid on it
//   KosikaFilm.mix(film, sources, music, words, rate)   {left, right, rate}
(function(root){
  const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v)),ease=u=>{u=clamp(u);return u*u*(3-2*u)},EPS=1e-6;
  function at(film,t){const C=film.clips;let i=0;while(i+1<C.length&&C[i+1].at<=t+EPS)i++;
    const c=C[i],n=C[i+1],u=c.over>0?(t-c.at)/c.over:1,now={main:{clip:i,t:c.from+t-c.at},under:null,mix:1,join:'cut',dark:0,white:0,close:0,titles:[]};
    if(i&&u<1){
      if(c.join==='dissolve'||c.join==='wipe'){const p=C[i-1];now.under={clip:i-1,t:p.from+t-p.at};now.mix=c.join==='wipe'?ease(u):u;now.join=c.join}
      if(c.join==='flash')now.white=.9*Math.pow(1-u,2.2);
      if(c.join==='black')now.dark=1-ease(u*2)}
    // the shot before a "black" goes dark over the first half
    if(n&&n.join==='black'&&n.over>0)now.dark=Math.max(now.dark,1-ease((n.at-t)*2/n.over));
    if(film.open>0)now.dark=Math.max(now.dark,1-ease(t/film.open));
    if(film.close>0)now.close=1-ease((film.seconds-1/film.fps-t)/film.close);
    (film.titles||[]).forEach((s,k)=>{const v=t-s.t;if(v<-EPS||v>=s.dur)return;const f=Math.min(s.place==='caption'?.08:.35,s.dur/3);now.titles.push({k,alpha:ease((v+1/film.fps)/f)*ease((s.dur-v)/f)})});
    return now}
  function paint(out,W,H,now,a,b){const n=W*H*3,k=1-now.dark,w=now.white*255,keep=k*(1-now.white);
    if(!b||!now.under){if(k===1&&!now.white)out.set(a);else for(let i=0;i<n;i++)out[i]=a[i]*keep+w+.5;return out}
    if(now.join==='dissolve'){const m=now.mix*keep,q=(1-now.mix)*keep;for(let i=0;i<n;i++)out[i]=a[i]*m+b[i]*q+w+.5;return out}
    // a wipe: the new shot comes in from the right behind a soft slanted edge
    const soft=W*.06,slant=.18,edge=W+soft-(W+2*soft+slant*H)*now.mix;
    for(let y=0,i=0;y<H;y++)for(let x=0;x<W;x++,i+=3){const m=clamp((x-edge-slant*(y-0))/soft+.5),q=1-m;for(let c=0;c<3;c++)out[i+c]=(a[i+c]*m+b[i+c]*q)*keep+w+.5}
    return out}
  function letter(out,W,H,card,alpha){const from=Math.max(0,card.y),to=Math.min(H,card.y+card.h);for(let y=from,o=from*W*3,j=(from-card.y)*W*4;y<to;y++)for(let x=0;x<W;x++,o+=3,j+=4){const a=card.rgba[j+3]*alpha/255;if(a)for(let c=0;c<3;c++)out[o+c]=out[o+c]*(1-a)+card.rgba[j+c]*a+.5}return out}
  const shut=(out,k)=>{if(k>0)for(let i=0;i<out.length;i++)out[i]=out[i]*(1-k)+.5;return out};

  // sources[file] = {left, right}: a shot's own sound from its first second. music = {left, right, from}: played
  // from its `from` second at the film's start. words = [{t, dur}]: when somebody speaks, in the film's time.
  function mix(film,sources,music,words,rate){const N=Math.ceil(film.seconds*rate),out=[new Float32Array(N),new Float32Array(N)],C=film.clips;
    C.forEach((c,i)=>{const s=sources[c.file];if(!s||!(c.gain>0))return;const n=C[i+1],len=c.to-c.from;
      // sounds overlap a little at a cut, and as long as the picture does in a dissolve
      const head=i?Math.max(.06,c.join==='cut'||c.join==='flash'?0:c.over):.02,rest=n?Math.max(.12,n.join==='dissolve'||n.join==='wipe'?n.over:0):0,a=Math.round(c.at*rate),b=Math.min(N,Math.round((c.at+len+rest)*rate)),off=Math.round(c.from*rate);
      for(let k=a;k<b;k++){const j=k-a+off;if(j>=s.left.length)break;const t=(k-a)/rate,g=c.gain*Math.sin(clamp(t/head)*Math.PI/2)*(rest?Math.sin(clamp((len+rest-t)/rest)*Math.PI/2):1);out[0][k]+=s.left[j]*g;out[1][k]+=s.right[j]*g}});
    if(music){const gain=film.music.gain,o=Math.round((music.from||0)*rate),back=new Float32Array(N).fill(1),D=.68;
      for(const w of words||[])for(let i=Math.max(0,Math.round((w.t-.25)*rate));i<Math.min(N,(w.t+w.dur+.45)*rate);i++){const t=i/rate;back[i]=Math.min(back[i],1-D*ease(Math.min((t-w.t+.25)/.25,(w.t+w.dur+.45-t)/.45)))}
      for(let i=0;i<N&&i+o<music.left.length;i++){const g=gain*back[i]*(o?Math.min(1,i/(rate*.05)):1);out[0][i]+=music.left[i+o]*g;out[1][i]+=music.right[i+o]*g}}
    // one level for the whole film: the loud parts at about the same loudness whatever went in, under a soft ceiling
    const w=Math.round(rate*.4),parts=[];for(let i=0;i+w<=N;i+=w){let s=0;for(let k=i;k<i+w;k++)s+=out[0][k]*out[0][k]+out[1][k]*out[1][k];parts.push(s/w/2)}
    const top=Math.max(...parts,0),heard=parts.filter(p=>p>top*.01),rms=Math.sqrt(heard.reduce((s,p)=>s+p,0)/Math.max(1,heard.length)),g=rms>0?.13/rms:0,fo=Math.max(.05,film.close)*rate;
    for(const c of out)for(let i=0;i<N;i++){const v=c[i]*g,m=Math.abs(v),q=m>.6?.6+.36*Math.tanh((m-.6)/.36):m;c[i]=Math.sign(v)*q*Math.min(1,i/(rate*.02))*Math.min(1,(N-1-i)/fo)}
    return {left:out[0],right:out[1],rate}}
  // how loud a stretch of sound is where it is loud
  function loud(s,rate,from,to){const a=Math.max(0,Math.round(from*rate)),b=Math.min(s.left.length,Math.round(to*rate)),w=Math.round(rate*.4),p=[];for(let i=a;i+w<=b;i+=w){let q=0;for(let k=i;k<i+w;k++)q+=s.left[k]*s.left[k]+s.right[k]*s.right[k];p.push(q/w/2)}p.sort((x,y)=>x-y);return p.length?Math.sqrt(p[Math.floor(p.length*.8)]):0}
  root.KosikaFilm={at,paint,letter,shut,mix,loud};
})(typeof window!=='undefined'?window:globalThis);
