'use strict';
(() => {
const $n=id=>document.getElementById(id), modal=$n('nexus'), f=$n('nx-form');
const key='kosika.nexus.history.v1';
const stages=['Creativity · Storyboard beat','Maths · Whole frame intervals','Movement · Hinge track','Nexus verifier · Frame-by-frame check'];
const safeHistory=x=>Array.isArray(x)?x.filter(r=>r&&['Night courier','Wayfinder'].includes(r.story)&&['verified','stopped'].includes(r.state)&&[1,2,3].includes(r.beat)&&Number.isInteger(r.intervals)&&r.intervals>=0&&r.intervals<=120).slice(0,5):[];
let recent=[],persistent=true;
try {recent=safeHistory(JSON.parse(localStorage.getItem(key)||'[]'));} catch {persistent=false;}
function holdMemory() {try {if(recent.length)localStorage.setItem(key,JSON.stringify(recent));else localStorage.removeItem(key);}catch{persistent=false;} paintMemory();}
function list(node,strings){node.replaceChildren(...strings.map(s=>{const li=document.createElement('li');li.textContent=s;return li;}));}
function paintMemory(){
 list($n('nx-memory'),recent.map(r=>`${r.story}, beat ${r.beat}: ${r.state}${r.intervals?' · '+r.intervals+' intervals':''}`));
 $n('nx-clear').hidden=!recent.length;
 $n('nx-memory-note').textContent=persistent?'Last five results on this browser. No free-text personal data.':'Storage unavailable. Results last until you reload.';
 if(!recent.length)list($n('nx-memory'),['No tasks recorded.']);
}
const svg=(name,attrs)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',name);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;};
let suggested = null;
async function recap(){
 try {
  const response = await fetch('/api/nexus-recap');
  if(!response.ok)throw Error();
  const r=await response.json();
  $n('nx-recap').textContent=r.headline;
  $n('nx-recap-detail').textContent=r.detail||'';
  $n('nx-recap-next').textContent=r.suggestion||'';
  suggested=['courier','wayfinder'].includes(r.next_story)?r.next_story:null;
  $n('nx-preview-next').hidden=!suggested;
  $n('nx-forget-recap').hidden=r.status!=='ready';
 } catch {
  suggested=null;$n('nx-recap').textContent='Local Nexus recap is unavailable.';
  $n('nx-recap-detail').textContent='';$n('nx-recap-next').textContent='';
  $n('nx-preview-next').hidden=true;$n('nx-forget-recap').hidden=true;
 }
}
$n('nx-preview-next').addEventListener('click',()=>{
 if(suggested){ f.elements.story.value=suggested;f.elements.story.focus(); }
});
$n('nx-forget-recap').addEventListener('click',async()=>{
 if(!window.confirm('Forget the shared Nexus recap on this device? This keeps the separate browser history and Kosi Brain history.'))return;
 try { await send('/api/nexus-recap/clear',{}); await recap(); }
 catch(e) { $n('nx-recap').textContent=e.message; }
});
function badge(state,text){modal.dataset.state=state;$n('nx-badge').textContent=text;}
function drawTrack(r){
 const s=$n('nx-chart'),t=$n('nx-track');s.replaceChildren();
 s.toggleAttribute('hidden',!r);t.hidden=!r;
 if(!r)return;
 const step=342/r.intervals;
 for(const y of [12,38,64])s.append(svg('path',{d:`M9 ${y}h342`,stroke:'#503f29',fill:'none'}));
 const points=r.angles.map((angle,i)=>`${9+i*step},${(65-55*angle/115).toFixed(2)}`);
 s.append(svg('polyline',{points:points.join(' '),stroke:'#ffd28d','stroke-width':2.4,fill:'none'}));
 t.textContent=`${r.angles[0]}° → ${r.angles.at(-1)}° · ${r.angles.length} samples / ${r.intervals} intervals · ${r.end_ms-r.start_ms} ms · peak ${r.peak}° per interval`;
}
$n('nexus-tab').addEventListener('click',()=>{if(!modal.open){modal.showModal();startNexusHud();recap();}});
$n('nx-close').addEventListener('click',()=>modal.close());
$n('nx-clear').addEventListener('click',()=>{recent=[];holdMemory();});
f.addEventListener('submit',async e=>{
 e.preventDefault();const run=$n('nx-run');if(run.disabled)return;
 const task=Object.fromEntries(new FormData(f));task.origin='Nexus';
 for(const k of ['beat','start_deg','end_deg','tick_ms','cap'])task[k]=Number(task[k]);
 run.disabled=true;badge('running','RUNNING COUNCIL');$n('nx-result').textContent='Waiting for Creativity, Maths and Movement.';drawTrack(null);list($n('nx-workers'),[]);list($n('nx-handoffs'),[]);
 try {
   const data=await send('/api/nexus',task);
   if(data.version!=='nexus/1'||!Array.isArray(data.workers)||!Array.isArray(data.plan))throw Error('Unexpected result. No track was accepted.');
   const passed=data.state==='verified'&&data.track;
   list($n('nx-plan'),data.plan);
   $n('nx-result').textContent=data.summary;
   list($n('nx-workers'),data.workers.map(x=>`${x.name}: ${x.state}`));
   list($n('nx-handoffs'),(data.handoffs||[]).map(x=>x.reason));
   drawTrack(passed?data.track:null);
   badge(passed?'verified':'stopped',passed?'VERIFIED TRACK':'STOPPED · NO TRACK');
   recent=[{story:task.story==='courier'?'Night courier':'Wayfinder',beat:task.beat,state:passed?'verified':'stopped',intervals:passed?data.track.intervals:0},...recent].slice(0,5);holdMemory();
 } catch(e){badge('stopped','STOPPED · NO TRACK');$n('nx-result').textContent=e.message;}
 finally {run.disabled=false;recap();}
});
list($n('nx-plan'),stages);paintMemory();
})();
