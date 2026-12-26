const $=s=>document.getElementById(s),c=$('field'),g=c.getContext('2d');
let active=null,workerUrl='',caseId='dual',job=0,result=null,mode='points',status='idle',frame=0,play=false,last=0,timer=0,yaw=.60,pitch=.79,drag=null,steps=0,spacing=.036,metrics={};
const reduced=matchMedia('(prefers-reduced-motion:reduce)').matches;
function closeWorker(){if(active)active.terminate();if(workerUrl)URL.revokeObjectURL(workerUrl);active=null;workerUrl='';clearTimeout(timer)}
function busyMessage(s){$('state').textContent=s;}
function valid(p){
 const check=v=>{if(!v)throw Error('Unexpected model data')};
 check(p.schema==='kosika.science.shallow-water/v2'&&p.nx===32&&p.ny===24&&p.frames.length===65);
 const vs=p.frames.map(r=>r.volume), init=vs[0];let maxCfl=0,maxPeak=0,minDepth=Infinity,crest=-Infinity,tracerTravel=0,peakTraceSpeed=0,prev=null,initial=null,prevTime=0;
 for(const r of p.frames){check(Number.isFinite(r.volume)&&r.volume>0&&r.surface.length===768&&r.surface.every(Number.isFinite)&&r.traces.length===768&&r.traces.every(q=>[q.x,q.y,q.z].every(Number.isFinite)&&q.x>=0&&q.y>=0&&q.x<=31&&q.y<=23));maxCfl=Math.max(maxCfl,r.cfl);maxPeak=Math.max(maxPeak,r.peak);minDepth=Math.min(minDepth,r.minimum);crest=Math.max(crest,...r.surface);if(prev){check(r.t>prevTime);tracerTravel=Math.max(tracerTravel,...r.traces.map((q,i)=>Math.hypot(q.x-initial[i].x,q.y-initial[i].y)));peakTraceSpeed=Math.max(peakTraceSpeed,...r.traces.map((q,i)=>Math.hypot(q.x-prev[i].x,q.y-prev[i].y)*p.cell/(r.t-prevTime)));}else initial=r.traces;prev=r.traces;prevTime=r.t;}
 const drift=Math.max(...vs.map(v=>Math.abs(v-init)/init));check(drift<1e-8&&maxCfl<1&&minDepth>0&&tracerTravel>.05);
 return {drift,maxCfl,maxPeak,minDepth,crest,tracerTravel,peakTraceSpeed,volume:init};
}
function finished(p){metrics=valid(p);result=p;status='ready';busyMessage('KOSIKA RUN VERIFIED');$('play').disabled=$('scrub').disabled=false; frame=6;spacing=p.cell;steps=p.frames.length;updateTime();$('stamp').textContent='65 SAMPLES / 768 TRACERS';$('metrics').textContent=`Run ${job} · 32 × 24 finite-volume cells\nStart volume: ${(metrics.volume*1000).toFixed(3)} L\nPeak volume drift: ${(metrics.drift*100).toExponential(2)} %\nPeak speed: ${metrics.maxPeak.toFixed(3)} m/s\nCFL maximum: ${metrics.maxCfl.toFixed(3)} (< 1)\nMax tracer displacement: ${(metrics.tracerTravel*spacing*1000).toFixed(1)} mm\nMax sampled tracer speed: ${(metrics.peakTraceSpeed*1000).toFixed(1)} mm/s`;paint()}
function build(k){closeWorker();setPlay(false);job++;const token=job;caseId=k;result=null;metrics={};status='building';frame=0;$('metrics').textContent='No published run.';$('stamp').textContent='COMPUTING NATIVE MODEL';$('clock').textContent='—';$('play').disabled=$('scrub').disabled=true;busyMessage('KOSIKA COMPUTING…');for(const b of document.querySelectorAll('[data-case]'))b.setAttribute('aria-pressed',String(b.dataset.case===k));paint();try{
 const source=k==='single'?SOURCE.replace('x:0-0.245,y:0-0.055,mm:14,pair:true','x:0-0.190,y:0-0.095,mm:10,pair:false'):SOURCE;
 workerUrl=URL.createObjectURL(new Blob([EXEC,'\n',WORKER],{type:'text/javascript'}));active=new Worker(workerUrl);const raw=Uint8Array.from(atob(WASM),c=>c.charCodeAt(0));
 const fail=()=>{if(token!==job)return;closeWorker();status='error';busyMessage('RESULT WITHHELD');$('stamp').textContent='TRY A NEW RELEASE';paint()};
 active.onmessage=({data:h})=>{if(token!==job||status!=='building')return;if(h.ready){active.postMessage({job:token,module:'surface'});return}if(h.error||h.result?.error){window.basinError=h.error||h.result.error;fail();return}try{finished(h.result);closeWorker()}catch(e){window.basinError=e.message;fail()}};active.onerror=fail;timer=setTimeout(fail,100000);active.postMessage({start:true,sources:{surface:source},wasm:raw.buffer},[raw.buffer]);
 }catch(e){closeWorker();status='error';busyMessage('OFFLINE ENGINE UNAVAILABLE');window.basinError=e.message;}}
function updateTime(){const a=Math.floor(frame),t=result?result.frames[a].t+(result.frames[Math.min(steps-1,a+1)].t-result.frames[a].t)*(frame-a):0;$('clock').textContent=result?t.toFixed(2):'—';$('scrub').value=Math.round(frame);$('scrub').setAttribute('aria-valuetext',t.toFixed(2)+' seconds');}
function setPlay(go){play=go;$('play').textContent=go?'Pause':'Play';last=0;if(go)requestAnimationFrame(tick)}
function tick(t){if(!play)return;if(last){frame+=Math.min(60,t-last)/75;if(frame>=steps-1){frame=steps-1;setPlay(false)}}last=t;updateTime();paint();if(play)requestAnimationFrame(tick)}
function setMode(k){mode=k;$('particles').setAttribute('aria-pressed',String(k==='points'));$('mesh').setAttribute('aria-pressed',String(k==='mesh'));$('tracerView').setAttribute('aria-pressed',String(k==='trails'));$('scales').hidden=k==='trails';paint()}
document.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>build(b.dataset.case));$('particles').onclick=()=>setMode('points');$('mesh').onclick=()=>setMode('mesh');$('tracerView').onclick=()=>setMode('trails');$('play').onclick=()=>{if(!play&&frame>=steps-1)frame=0;setPlay(!play)};$('scrub').oninput=e=>{setPlay(false);frame=+e.target.value;updateTime();paint()};$('stop').onclick=()=>{setPlay(false);if(status==='building'){closeWorker();job++;result=null;status='stopped';busyMessage('STOPPED · NO RESULT');$('stamp').textContent='NO RESULT RELEASED';paint()}};
$('reset').onclick=()=>{yaw=.60;pitch=.79;paint()};c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]};c.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.008;pitch=Math.max(.29,Math.min(1.27,pitch+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];paint()};c.onlostpointercapture=()=>drag=null;
const blend=(a,b,q)=>a+(b-a)*q;const cool=[113,164,255],mid=[88,231,216],hot=[255,186,108];
const fieldSplats=Array.from({length:63*47},(_,k)=>{const ix=k%63,iy=Math.floor(k/63),x=Math.max(0,Math.min(31,ix*.5+(ix%2)*.10*Math.sin(k*19))),y=Math.max(0,Math.min(23,iy*.5+(iy%2)*.10*Math.cos(k*23)));const xi=Math.min(30,Math.floor(x)),yi=Math.min(22,Math.floor(y));return [x,y,yi*32+xi,x-xi,y-yi]});
const palettes=[cool,mid,hot].map(rgb=>{const sprite=document.createElement('canvas');sprite.width=sprite.height=32;const ctx=sprite.getContext('2d'),b=ctx.createRadialGradient(16,16,0,16,16,16);b.addColorStop(0,`rgba(${rgb.join(',')},.97)`);b.addColorStop(.19,`rgba(${rgb.join(',')},.88)`);b.addColorStop(.37,`rgba(${rgb.join(',')},.36)`);b.addColorStop(1,`rgba(${rgb.join(',')},0)`);ctx.fillStyle=b;ctx.fillRect(0,0,32,32);return sprite});
function color(v,alpha){const t=Math.max(-1,Math.min(1,v/14000));const hue=t<0?cool:hot;const a=Math.abs(t);return `rgba(${mid.map((v,i)=>Math.round(blend(v,hue[i],a))).join(',')},${alpha})`}
function paint(){const w=innerWidth,h=innerHeight,d=Math.min(2,devicePixelRatio||1);if(c.width!==Math.round(w*d)||c.height!==Math.round(h*d)){c.width=Math.round(w*d);c.height=Math.round(h*d)}g.setTransform(d,0,0,d,0,0);const cx=w*.50,cy=h*(w<600?.50:.525),u=Math.min(w*(w<600?.0255:.021),h*.0241),sn=Math.sin(yaw),cs=Math.cos(yaw),tp=Math.sin(pitch),cp=Math.cos(pitch),bg=g.createRadialGradient(cx,cy,4,cx,cy,Math.max(w,h)*.68);bg.addColorStop(0,'#142d36');bg.addColorStop(.55,'#0b1523');bg.addColorStop(1,'#050b15');g.fillStyle=bg;g.fillRect(0,0,w,h);
 const pr=(x,y,z)=>{x=(x-15.5)*.89;y=(y-11.5)*.89;const a=cs*x-sn*y,b=sn*x+cs*y, zz=z*8/(spacing*1e6);const f=u/(1-b*.008);return [cx+a*f,cy+(b*tp-zz*cp)*f,b]};
 const line=(a,b,cl,wi)=>{g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.lineWidth=wi;g.strokeStyle=cl;g.stroke()};
 const dot=(q,r,co)=>{g.beginPath();g.arc(q[0],q[1],r,0,Math.PI*2);g.fillStyle=co;g.fill()};const walls=[[-.5,-.5],[31.5,-.5],[31.5,23.5],[-.5,23.5]];
 for(let j=0;j<4;j++){const a=walls[j],b=walls[(j+1)%4];line(pr(...a,-9000),pr(...b,-9000),'#6dabb077',.9);line(pr(...a,-9000),pr(...a,0),'#6dabb062',.85);line(pr(...a,0),pr(...b,0),'#74aba85e',1);}
 for(let i=0;i<=32;i+=4)line(pr(i-.5,-.5,-9000),pr(i-.5,23.5,-9000),'#57889627',.6);
 for(let j=0;j<=24;j+=4)line(pr(-.5,j-.5,-9000),pr(31.5,j-.5,-9000),'#57889627',.6);
 if(!result)return;
 const ix=Math.floor(frame),n=Math.min(ix+1,steps-1),q=frame-ix,A=result.frames[ix],B=result.frames[n];const hz=A.surface.map((v,i)=>blend(v,B.surface[i],q)), points=hz.map((z,i)=>pr(i%32,Math.floor(i/32),z));
 if(mode==='mesh'){for(let i=0;i<points.length;i++){if(i%32)line(points[i-1],points[i],color(hz[i],.68),.87);if(i>=32)line(points[i-32],points[i],color(hz[i],.51),.72)}return}
 const trailsOnly=mode==='trails';const scan=trailsOnly?[]:fieldSplats.map(([x,y,k,dx,dy])=>{const z=blend(blend(hz[k],hz[k+1],dx),blend(hz[k+32],hz[k+33],dx),dy);return [pr(x,y,z),z]});
 scan.sort((a,b)=>a[0][2]-b[0][2]);
 g.globalCompositeOperation='screen';
 const size=Math.max(2.1,Math.min(7.4,w/166));
 for(const [p,z] of scan){const v=Math.min(1,Math.abs(z)/7200),near=Math.max(.35,Math.min(1,(p[2]+24)/36)),r=size*(.65+.45*near+.33*v),pal=z<0?0:2;g.globalAlpha=(.15+.70*v)*(.57+.43*near);g.drawImage(palettes[pal],p[0]-r,p[1]-r,r*2,r*2);if(v<.68){g.globalAlpha=(.68-v)*(.33+.33*near);g.drawImage(palettes[1],p[0]-r,p[1]-r,r*2,r*2)}}
 g.globalAlpha=1;
 const scale=Math.max(.55,Math.min(1.45,w/960));
 for(let i=0;i<A.traces.length;i++){const a=A.traces[i],b=B.traces[i];const p=pr(blend(a.x,b.x,q),blend(a.y,b.y,q),blend(a.z,b.z,q));const near=Math.max(.29,Math.min(1,(p[2]+24)/36));if(ix>0&&i%(trailsOnly?2:4)===0){let prev=p;for(let j=1;j<=Math.min(12,ix);j+=2){const v=result.frames[ix-j].traces[i],n=pr(v.x,v.y,v.z);if(Math.hypot(n[0]-prev[0],n[1]-prev[1])>.22)line(prev,n,`rgba(216,251,244,${((trailsOnly?.58:.34)-j*.019)*near})`,scale*(trailsOnly?1.09:.80));prev=n;}}dot(p,scale*1.95,`rgba(180,249,240,${near*.10})`);dot(p,scale*(.55+.37*near),`rgba(235,255,244,${near*.75})`);}
 g.globalCompositeOperation='source-over';
}
window.basinCheck=()=>({status,caseId,job,frame,play,mode,surfaceSplats:fieldSplats.length,metrics,length:result?.frames.length||0,initial:result?.frames[0].surface.slice(0,50),probe:result?.frames[20]?.surface[345],trail:result?.frames[30]?.traces[200]});window.addEventListener('resize',paint);build('dual');
