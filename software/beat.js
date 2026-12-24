// Finds the beats in a piece of music, so a film can be cut to it. No library and no model: it listens for
// moments where new sound starts, works out how far apart they usually are, and then walks through the
// track choosing the beats that fall on the strongest of them while staying close to that pace, so music
// played by hand, which speeds up and slows down a little, is followed too.
//
//   KosikaBeat.find(samples, rate, hint) gives {bpm, beats, sure}
//     samples   one channel of sound, a Float32Array; about 22,050 a second is plenty
//     hint      a tempo to look near, or 0
//     beats     seconds, one for each beat; empty when there is no clear beat
//     sure      how much stronger the sound's starts are on the beats than between them: 1 is no beat at all
(function(root){
  function fft(re,im){const n=re.length;for(let i=1,j=0;i<n;i++){let b=n>>1;for(;j&b;b>>=1)j^=b;j^=b;if(i<j){let t=re[i];re[i]=re[j];re[j]=t;t=im[i];im[i]=im[j];im[j]=t}}
    for(let len=2;len<=n;len<<=1){const a=-2*Math.PI/len,h=len>>1;for(let k=0;k<h;k++){const c=Math.cos(a*k),s=Math.sin(a*k);for(let i=k;i<n;i+=len){const p=i+h,x=re[p]*c-im[p]*s,y=re[p]*s+im[p]*c;re[p]=re[i]-x;im[p]=im[i]-y;re[i]+=x;im[i]+=y}}}}
  // how much new sound starts at each step: the rise in loudness, summed over 24 bands from low to high
  function starts(x,rate){const N=1024,hop=Math.round(rate/100),n=Math.max(0,Math.floor((x.length-N)/hop)),win=Float32Array.from({length:N},(_,i)=>.5-.5*Math.cos(2*Math.PI*i/N)),B=24,
      edge=Array.from({length:B+1},(_,b)=>Math.max(b+1,Math.round(40*Math.pow(Math.min(9000,rate*.45)/40,b/B)*N/rate))),out=new Float32Array(n),re=new Float32Array(N),im=new Float32Array(N);let was=null;
    for(let f=0;f<n;f++){for(let i=0;i<N;i++){re[i]=x[f*hop+i]*win[i];im[i]=0}fft(re,im);const now=new Float32Array(B);
      for(let b=0;b<B;b++){let s=0;for(let k=edge[b];k<Math.max(edge[b]+1,edge[b+1]);k++)s+=re[k]*re[k]+im[k]*im[k];now[b]=Math.log(1+300*Math.sqrt(s)/N*4)}
      if(was)for(let b=0;b<B;b++)out[f]+=Math.max(0,now[b]-was[b]);was=now}
    // against what is usual around it, so a quiet verse counts as much as a loud chorus
    const w=40,sum=new Float64Array(n+1);for(let i=0;i<n;i++)sum[i+1]=sum[i]+out[i];const flat=new Float32Array(n);let sq=0;
    for(let i=0;i<n;i++){const a=Math.max(0,i-w),b=Math.min(n,i+w+1);flat[i]=Math.max(0,out[i]-(sum[b]-sum[a])/(b-a));sq+=flat[i]*flat[i]}
    const d=Math.sqrt(sq/Math.max(1,n))||1;for(let i=0;i<n;i++)flat[i]/=d;
    // a start is seen when it reaches the middle of the window's rise, a little before the window's centre
    return {flat,hop,at:i=>(i*hop+N*.70)/rate}}
  function find(x,rate,hint){const none={bpm:0,beats:[],sure:0},S=starts(x,rate),o=S.flat,n=o.length,fps=rate/S.hop;if(n<fps*2)return none;
    const soft=new Float32Array(n);for(let i=0;i<n;i++)soft[i]=.25*(o[i-1]||0)+.5*o[i]+.25*(o[i+1]||0);
    // the pace: how well the starts match themselves one, two and four beats later
    const ac=new Float32Array(Math.min(n,Math.round(fps*6.5)));for(let L=1;L<ac.length;L++){let s=0;for(let i=L;i<n;i++)s+=soft[i]*soft[i-L];ac[L]=s/(n-L)}
    const near=L=>{const i=Math.floor(L),u=L-i;return i+1<ac.length?ac[i]*(1-u)+ac[i+1]*u:0};let best=0,pace=0;
    for(let bpm=50;bpm<=210;bpm+=.25){const L=60*fps/bpm,c=hint>0?hint:112,w=Math.exp(-.5*Math.pow(Math.log2(bpm/c)/(hint>0?.12:.75),2)),v=w*(near(L)+.6*near(2*L)+.4*near(4*L));if(v>best){best=v;pace=L}}
    if(!pace)return none;
    // the walk: each beat's worth is its own start plus the best beat about one pace before it
    const worth=new Float32Array(n),from=new Int32Array(n).fill(-1),lo=Math.round(pace*.6),hi=Math.round(pace*1.6),pull=new Float32Array(hi+1);for(let d=lo;d<=hi;d++)pull[d]=-110*Math.pow(Math.log(d/pace),2);
    for(let i=0;i<n;i++){let top=0,at=-1;for(let d=lo;d<=hi&&d<=i;d++){const v=worth[i-d]+pull[d];if(v>top){top=v;at=i-d}}worth[i]=soft[i]+top;from[i]=at}
    let end=n-1;for(let i=Math.max(0,n-Math.ceil(pace*1.2));i<n;i++)if(worth[i]>worth[end])end=i;
    let walk=[];for(let i=end;i>=0;i=from[i])walk.push(i);walk.reverse();
    // no beats in the silence before the music and after it
    let loud=0;const level=i=>{let s=0;const a=Math.max(0,i*S.hop-S.hop*8),b=Math.min(x.length,i*S.hop+1024+S.hop*8);for(let k=a;k<b;k++)s+=x[k]*x[k];return Math.sqrt(s/(b-a))};for(const i of walk)loud=Math.max(loud,level(i));
    while(walk.length&&level(walk[0])<loud*.01)walk.shift();while(walk.length&&level(walk[walk.length-1])<loud*.01)walk.pop();
    if(walk.length<4)return none;
    const peak=i=>Math.max(soft[i-2]||0,soft[i-1]||0,soft[i],soft[i+1]||0,soft[i+2]||0);let on=0,off=0;for(const i of walk)on+=peak(i);for(let k=1;k<walk.length;k++)for(const u of [.2,.35,.65,.8])off+=peak(Math.round(walk[k-1]+(walk[k]-walk[k-1])*u));
    const sure=(on/walk.length)/Math.max(1e-6,off/(walk.length-1)/4),gaps=walk.slice(1).map((v,k)=>v-walk[k]).sort((a,b)=>a-b),mean=(walk[walk.length-1]-walk[0])/(walk.length-1);
    return {bpm:60*fps/(gaps.length>8?mean:gaps[gaps.length>>1]),beats:sure<2.1?[]:walk.map(S.at),sure}}
  root.KosikaBeat={find};
})(typeof window!=='undefined'?window:globalThis);
