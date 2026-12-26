const $=s=>document.getElementById(s),cv=$('stage'),g=cv.getContext('2d');
const labels=['Dust cloud','Molten flow','Trefoil knot','Star crystal'], hints=['Different grains lag and drift in response to a three-axis driver.','Gold streams gather into a rolling surface.','Particles lock to the surface of a closed tube.','Eight ridged faces meet around six points.'];
const n=2400,p=5,fields=Object.values(FORM_DATA).map(x=>Uint8Array.from(atob(x),q=>q.charCodeAt(0))),reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
const m=(a,b,t)=>a+(b-a)*t, clamp=(v,lo=0,hi=1)=>Math.max(lo,Math.min(hi,v)),ease=f=>f*f*(3-2*f);
let prevTime=0, clock=.66,run=!reduce,lastLabel=-1,w=0,h=0;
function draw(t){
 const dpr=Math.min(devicePixelRatio||1,1.5);w=innerWidth;h=innerHeight;if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr)}g.setTransform(dpr,0,0,dpr,0,0);
 const cx=w*.52,cy=h*(w<680?.48:.50),sz=Math.min(w*(w<680?.28:.235),h*.29);
 const bg=g.createRadialGradient(cx*.72,cy*.84,10,cx,cy,Math.max(w,h)*.68);bg.addColorStop(0,'#35494b');bg.addColorStop(.42,'#1b2b32');bg.addColorStop(1,'#0b131a');g.fillStyle=bg;g.fillRect(0,0,w,h);
 const warmth=g.createRadialGradient(w*.80,h*.72,5,w*.80,h*.72,w*.52);warmth.addColorStop(0,'#c9883c24');warmth.addColorStop(1,'#c9883c00');g.fillStyle=warmth;g.fillRect(0,0,w,h);
 const plane=cy+sz*.72;g.strokeStyle='#b2d7d628';g.lineWidth=.65;for(let k=0;k<4;k++){g.beginPath();g.ellipse(cx,plane,sz*(.86+k*.16),sz*(.19+k*.032),0,0,2*Math.PI);g.stroke()}
 let phase=t/3,form=Math.floor(phase),local=phase-form,j=form%4,jj=(j+1)%4;const step=clamp((local-.49)/.47),u=ease(step);
 const rot=.64+t*.235,C=Math.cos(rot),S=Math.sin(rot),cx0=.953,sx0=.303;
 const frame=(tt,count)=>{const q=tt%1*count,k=Math.floor(q);return [k*n*7,((k+1)%count)*n*7,q-k]};const [a,b,f]=frame(t*.39,j===0?12:p),[c,d,k]=frame(t*.39+.283,jj===0?12:p),from=fields[j],to=fields[jj];
 const buffer=new Float32Array(n*5),dep=new Float32Array(80*80);dep.fill(-10);
 const bins=Array.from({length:10},()=>[]),sol=m(j===0?0:1,jj===0?0:1,u);
 for(let i=0;i<n;i++){
  const idx=i*7,mark=i*5,f0=ease(clamp(u+(Math.sin(i*.64)*.13)*Math.sin(u*Math.PI))),I=l=>((m(m(from[a+idx+l],from[b+idx+l],f),m(to[c+idx+l],to[d+idx+l],k),f0))-128)/69;
  let x=I(0),y=I(1),z=I(2);const bridge=.21*Math.sin(Math.PI*f0);x+=bridge*Math.sin(i*4.47);y+=bridge*.69*Math.sin(i*6.21);z+=bridge*Math.cos(i*1.88);
  const X=x*C+z*S,Z=z*C-x*S,Y=y*cx0-Z*sx0,D=Z*cx0+y*sx0, span=sz/(1-D*.093), nx=I(3),ny=I(4),nz=I(5),normal=(nx*C+nz*S)*-.37+ny*.69+(nz*C-nx*S)*.69;
  const light=clamp(.21+I(6)*.37+Math.max(0,normal)*.35+Math.pow(clamp(1-Math.abs(D)),5)*.14);
  const px=cx+X*span,py=cy-Y*span, qx=clamp(Math.floor((px-cx)/(sz*3.6)*80+40),0,79),qy=clamp(Math.floor((py-cy)/(sz*3.6)*80+40),0,79),cell=qx+qy*80;
  dep[cell]=Math.max(D,dep[cell]);buffer[mark]=px;buffer[mark+1]=py;buffer[mark+2]=D;buffer[mark+3]=light;buffer[mark+4]=cell;
 }
 for(let i=0;i<n;i++){const p=i*5,cut=clamp((dep[buffer[p+4]]-buffer[p+2])*.96),value=buffer[p+3]*(1-cut*sol*.72),light=Math.min(9,Math.max(0,Math.floor(value*11))),r=Math.max(.51,sz*.0039)+light*.082;bins[light].push([buffer[p],buffer[p+1],r]);}
 const cols=['#744526','#885837','#a76b42','#be8350','#d29a5b','#eeaa61','#ffc178','#ffd799','#ffe6b0','#fff6d1'];
 g.globalCompositeOperation='screen'; for(let j=0;j<10;j++){g.fillStyle=cols[j];g.globalAlpha=.24+j*.076;g.beginPath();for(const [x,y,r] of bins[j]){g.moveTo(x+r,y);g.arc(x,y,r,0,6.29)}g.fill();}
 for(let j=7;j<10;j++){g.fillStyle=cols[j];g.globalAlpha=.048;g.beginPath();for(const [x,y,r] of bins[j]){g.moveTo(x+r*3,y);g.arc(x,y,r*3,0,6.29);}g.fill();}g.globalCompositeOperation='source-over';g.globalAlpha=1;
 const focus=u>.54?jj:j;if(focus!==lastLabel){lastLabel=focus;$('phaseNum').textContent=`0${focus+1} / 04`; $('form').textContent=labels[focus];$('desc').textContent=hints[focus];for(const b of document.querySelectorAll('[data-form]'))b.setAttribute('aria-pressed',String(+b.dataset.form===focus));}
 $('scrub').value=Math.round(t*100); $('scrub').setAttribute('aria-valuetext',labels[focus]);
}
function play(value){run=value;$('play').textContent=run?'Pause loop':'Play loop';prevTime=0}
$('play').onclick=()=>play(!run);$('scrub').oninput=e=>{play(false);clock=+e.target.value/100;draw(clock)};for(const b of document.querySelectorAll('[data-form]'))b.onclick=()=>{play(false);clock=+b.dataset.form*3+.56;draw(clock)};
function tick(t){if(run&&(t-prevTime>29||!prevTime)){if(prevTime)clock=(clock+Math.min(.07,(t-prevTime)/1000))%12;prevTime=t;draw(clock);}requestAnimationFrame(tick)}
window.morphDemo={at:t=>{play(false);clock=t;draw(clock)},state:()=>({clock,form:lastLabel,run,count:n,phases:p,dustPhases:fields[0].length/(n*7)})};window.addEventListener('resize',()=>draw(clock));play(!reduce);draw(clock);requestAnimationFrame(tick);
