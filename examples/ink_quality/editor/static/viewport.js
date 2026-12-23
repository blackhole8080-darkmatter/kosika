'use strict';
const MODES={flat:'mode-flat',depth:'mode-depth-view',solid:'mode-solid-view'};
const viewportArt=new Map();
let modeRequest=0, zoomUrl, canvasDrag, renderedSvg;
let witnessPlayback=null,witnessPending=0,witnessLoading=false;
let tramPlayback=null,tramPending=0,tramLoading=false,turnPlayback=null;
function stopTurnPlayback(){if(turnPlayback)cancelAnimationFrame(turnPlayback.id);turnPlayback=null;$('turn-play').textContent='Play turn';syncOnion();}
function showTurnAngle(v){const angle=(v.turnIndex-18)*5;$('turn-angle').value=angle;$('turn-angle-label').textContent=`${angle>0?'+':''}${angle}°`;}
function playWayfinderTurn(){
 const v=shotView();if(!v||currentShot()?.source!==TURN_SOURCE)return;
 if(turnPlayback){stopTurnPlayback();return;}
 const run={id:0,start:performance.now()};turnPlayback=run;$('turn-play').textContent='Pause';
 v.turnIndex=18;showTurnAngle(v);drawWayfinderTurn(v);syncOnion();
 function step(now){
  if(run!==turnPlayback||session.workspace!=='stage'||currentShot()?.source!==TURN_SOURCE||shotView()!==v){stopTurnPlayback();return;}
  const elapsed=Math.max(0,now-run.start),u=Math.min(1,elapsed/1150),next=18+Math.round(18*u*u*(3-2*u));
  if(v.turnIndex!==next){v.turnIndex=next;showTurnAngle(v);drawWayfinderTurn(v);}
  if(u===1)stopTurnPlayback();else run.id=requestAnimationFrame(step);
 }
 run.id=requestAnimationFrame(step);
}
function tramMotionControls(v){
 const g=geometryCache.get(TRAM_SOURCE),idx=v?.tramTime,b=$('tram-play'),seek=$('tram-time');
 b.disabled=!g||tramLoading;seek.disabled=!g||tramLoading;$('tram-still').disabled=idx===null&&!tramLoading;
 b.textContent=tramLoading?'Preparing…':tramPlayback?'Pause':idx!==null&&idx<TRAM_LOOP_SAMPLES?'Resume':'Play neon';
 seek.value=idx??0;$('tram-time-label').textContent=`${((idx??0)/TRAM_LOOP_HZ).toFixed(2)} s`;
}
function stopTramPlayback(){
 ++tramPending;tramLoading=false;if(tramPlayback)cancelAnimationFrame(tramPlayback.raf);tramPlayback=null;
}
function tramPlayable(id,v){return session.workspace==='stage'&&currentShot()?.id===id&&currentShot()?.source===TRAM_SOURCE&&shotView()===v&&!document.hidden;}
async function primeTramMotion(id,v){
 const g=geometryCache.get(TRAM_SOURCE);if(!g||!tramPlayable(id,v))return false;if(g.night)return true;
 const stamp=++tramPending;tramLoading=true;tramMotionControls(v);
 try{g.night=await tramMotionAssets(g);return stamp===tramPending&&tramPlayable(id,v);}
 catch(e){if(stamp===tramPending&&tramPlayable(id,v))message(`Could not prepare the neon loop: ${e.message}`,true);return false;}
 finally{if(stamp===tramPending){tramLoading=false;if(tramPlayable(id,v))tramMotionControls(v);}}
}
async function startTramPlayback(){
 const id=currentShot()?.id,v=shotView();if(!v||!tramPlayable(id,v))return;
 if(tramPlayback){stopTramPlayback();tramMotionControls(v);return;}
 if(!await primeTramMotion(id,v))return;
 const idx=(v.tramTime??0)%TRAM_LOOP_SAMPLES;
 v.tramTime=idx;stageViewSync();
 const playback={start:performance.now()-idx*1000/TRAM_LOOP_HZ,raf:0};tramPlayback=playback;tramMotionControls(v);
 function advance(now){
  if(tramPlayback!==playback||!tramPlayable(id,v)){stopTramPlayback();return;}
  const sample=Math.max(0,Math.floor((now-playback.start)*TRAM_LOOP_HZ/1000+1e-7))%TRAM_LOOP_SAMPLES;
  if(sample!==v.tramTime){v.tramTime=sample;drawTramMotion(v);$('tram-time').value=sample;$('tram-time-label').textContent=`${(sample/TRAM_LOOP_HZ).toFixed(2)} s`;}
  playback.raf=requestAnimationFrame(advance);
 }
 playback.raf=requestAnimationFrame(advance);
}
function witnessMotionControls(v){
 const g=geometryCache.get(WITNESS_SOURCE),idx=v?.witnessTime;
 const b=$('witness-play'),range=$('witness-time'),still=$('witness-still');
 b.disabled=!g||witnessLoading;range.disabled=!g||witnessLoading;still.disabled=idx===null&&!witnessLoading;
 b.textContent=witnessLoading?'Preparing…':witnessPlayback?'Pause':idx!==null&&idx<48?'Resume':'Play beat';
 range.value=idx??0;$('witness-time-label').textContent=idx===null?'0.00 s':`${(g.acting[idx].ms/1000).toFixed(2)} s`;
 $('witness-expression').disabled=idx!==null;
}
function stopWitnessPlayback(){
 ++witnessPending;witnessLoading=false;
 if(witnessPlayback)cancelAnimationFrame(witnessPlayback.raf);
 witnessPlayback=null;syncOnion();
}
function witnessPlayable(id,v){return session.workspace==='stage'&&currentShot()?.id===id&&currentShot()?.source===WITNESS_SOURCE&&shotView()===v&&!document.hidden;}
async function primeWitnessMotion(id,v){
 const g=geometryCache.get(WITNESS_SOURCE);if(!g||!witnessPlayable(id,v))return false;
 if(g.motion)return true;
 const stamp=++witnessPending;witnessLoading=true;witnessMotionControls(v);
 try{g.motion=await witnessMotionAssets(g);return stamp===witnessPending&&witnessPlayable(id,v);}
 catch(e){if(stamp===witnessPending&&witnessPlayable(id,v))message(`Could not prepare the facial beat: ${e.message}`,true);return false;}
 finally{if(stamp===witnessPending){witnessLoading=false;if(witnessPlayable(id,v))witnessMotionControls(v);}}
}
async function startWitnessPlayback(){
 const id=currentShot()?.id,v=shotView();if(!v||!witnessPlayable(id,v))return;
 if(witnessPlayback){stopWitnessPlayback();witnessMotionControls(v);return;}
 if(!await primeWitnessMotion(id,v))return;
 const initial=v.witnessTime===null||v.witnessTime>=48?0:v.witnessTime;
 v.witnessTime=initial;stageViewSync();
 const playback={start:performance.now()-initial*1000/24,raf:0};witnessPlayback=playback;witnessMotionControls(v);syncOnion();
 function advance(now){
  if(witnessPlayback!==playback||!witnessPlayable(id,v)){stopWitnessPlayback();return;}
  const sample=clampView(Math.floor((now-playback.start)*24/1000+1e-7),0,48);
  if(sample!==v.witnessTime){v.witnessTime=sample;drawWitnessMotion(v);$('witness-time').value=sample;$('witness-time-label').textContent=`${(sample/24).toFixed(2)} s`;}
  if(sample===48){stopWitnessPlayback();witnessMotionControls(v);}
  else playback.raf=requestAnimationFrame(advance);
 }
 playback.raf=requestAnimationFrame(advance);
}
function shotView() {
  const shot=currentShot(); if(!shot)return null;
  if(!session.viewByShot.has(shot.id))session.viewByShot.set(shot.id,{mode:isPlateShot(shot)?'flat':shotIsPoster(shot)?'depth':'solid',tool:'select',depth:shotIsLanding(shot)||shotIsPoster(shot)?19:0,zoom:100,x:0,y:0,hidden:new Set(),finish:shotIsCity(shot)?'energy':shotIsPoster(shot)?'copper':'styled',energy:80,expression:'resolve',witnessEnergy:WITNESS_ENERGY,witnessGuides:false,witnessTime:null,tramTime:null,bodyBuild:'lean',bodyGuides:false,turnGuides:false,turnIndex:18,surfaceGrid:false,values:false,windLight:shotIsPoster(shot)?{...WIND_LIGHT_DEFAULT}:null});
  return session.viewByShot.get(shot.id);
}
function isPlateShot(shot=currentShot()) {return shot?.source==='prison-recognition/1';}
function shotIsLanding(shot=currentShot()){return shot?.source===LANDING_SOURCE;}
function shotIsPoster(shot=currentShot()){return fixture(shot?.source)?.mode==='poster';}
function shotIsCity(shot=currentShot()){return shot?.source===SLIP_SOURCE||shot?.source===TRAM_SOURCE;}
function hasPlate() {return currentShot()?.source==='prison-corridor/1';}
function enablesMode(mode) {return isPlateShot()?mode==='flat':shotIsPoster()?mode==='depth':shotIsLanding()?mode!=='flat':mode==='solid'||hasPlate();}
function clampView(v,min,max) {return Math.min(max,Math.max(min,v));}
function syncShotMenu() {
  const select=$('viewport-shot'); select.replaceChildren(...project.shots.map((s,i)=>{
    const o=document.createElement('option');o.value=s.id;o.textContent=`${String(i+1).padStart(2,'0')} · ${s.name}`;return o;
  }));
  if(currentShot())select.value=session.shot;
}
function setViewportImage(svg) {
  if(!svg||svg===renderedSvg)return;
  const old=zoomUrl; renderedSvg=svg; zoomUrl=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
  $('viewport-image').src=zoomUrl;if(old)URL.revokeObjectURL(old);
}
function stageViewSync() {
  const v=shotView(); if(!v)return;
  if(v.mode==='flat'){
    const x=`${v.x}px`,y=`${v.y}px`;const el=$('viewport-image');
    el.style.transform=`translate(${x},${y}) scale(${v.zoom/100})`;
    $('flat-zoom').value=v.zoom;$('flat-value').textContent=`${v.zoom}%`;
    el.alt=isPlateShot()?'Psycho Society: Recognition, anime corridor two-shot':'Threshold still';
    const plate=isPlateShot()?geometryCache.get(currentShot().source):null;
    setViewportImage(plate?(v.values?plate.values:plate.svg):viewportArt.get('flat'));
  }else if(v.mode==='depth'){
    $('viewport-image').style.transform='none';
    $('depth-position').value=v.depth;$('depth-value').textContent=`${Math.round(shotIsLanding()||shotIsPoster()?(v.depth<=19?v.depth*50/19:50+(v.depth-19)*2.5):v.depth*100/39)}%`;
    if(shotIsLanding())try{drawLandingCards(v.depth);}catch(e){message(e.message,true);}
    else if(shotIsCity()){if(currentShot()?.source!==TRAM_SOURCE||v.tramTime===null||!drawTramMotion(v))drawSlipstream(v.depth,v.finish,v.energy,currentShot().source);}
    else if(currentShot()?.source===WITNESS_SOURCE){if(v.witnessTime===null||!drawWitnessMotion(v))drawWitness(v.depth,v.finish,v.windLight,v.expression,v.witnessEnergy,v.witnessGuides);}
    else if(currentShot()?.source===BODY_SOURCE)drawBody(v);
    else if(currentShot()?.source===TURN_SOURCE)drawWayfinderTurn(v);
    else if(shotIsPoster())drawWindward(v.depth,v.finish,v.windLight,currentShot().source);
    else setViewportImage(viewportArt.get('depth')?.[v.depth]);
  }
  syncOnion();
}
function syncWindControls(v){
 $('wind-sketch').hidden=currentShot()?.source!==EMBER_SOURCE;
 $('wind-finish').value=v.finish;
 const menu=$('wind-light-menu');menu.hidden=!windIsPaint(v.finish);if(menu.hidden)menu.open=false;
 for(const k of ['angle','soft','power']){
  $(`wind-${k}`).value=v.windLight[k];$(`wind-${k}-label`).textContent=`${v.windLight[k]}${k==='angle'?'°':'%'}`;
 }
}
function syncQuickViews(v) {
  const wrap=$('quick-views');wrap.replaceChildren();if(!v)return;
  const tool=(face,label,act)=>{const b=document.createElement('button');b.textContent=face;b.title=label;b.setAttribute('aria-label',label);b.onclick=act;wrap.append(b);};
  if(v.mode==='solid'){
    if(fixture(currentShot().source).mode==='track'){
      for(const [name,label,value] of [['0','Start of camera move',0],['½','Middle of camera move',50],['1','End of camera move',100]])tool(name,label,()=>commitSolid('position',value));
    }else{
      for(const [name,label,value] of [['Z','Front angle',0],['X','Side angle',90],['◇','Default three-quarter angle',fixture(currentShot().source).initial]])tool(name,label,()=>commitSolid('position',value));
    }
    const grid=document.createElement('button');grid.type='button';grid.textContent='▦';grid.title='Surface grid (viewport only)';grid.setAttribute('aria-label','Surface grid');grid.setAttribute('aria-pressed',String(v.surfaceGrid));grid.onclick=()=>{v.surfaceGrid=!v.surfaceGrid;meshState.surfaceGrid=v.surfaceGrid;grid.setAttribute('aria-pressed',String(v.surfaceGrid));requestScene();};wrap.append(grid);
  }else if(v.mode==='depth'){
    tool('‹','Step depth camera back',()=>{v.depth=clampView(v.depth-1,0,39);stageViewSync();});
    tool('›','Step depth camera forward',()=>{v.depth=clampView(v.depth+1,0,39);stageViewSync();});
  }else{
    tool('−','Zoom out',()=>{v.zoom=clampView(v.zoom-10,75,240);stageViewSync();});
    tool('+','Zoom in',()=>{v.zoom=clampView(v.zoom+10,75,240);stageViewSync();});
  }
}
function syncViewport() {
  const shot=currentShot(),v=shotView(),mode=v?.mode||'solid';
  $('studio').hidden=$('viewport-bottom').hidden=$('viewport-tools').hidden=$('mode-bar').hidden=$('quick-views').hidden=!shot;
  const isChair=shot?.source==='moss-chair/1'&&mode==='solid';
  $('finish-modes').hidden=!isChair;
  const slip=shotIsCity(shot),witness=shot?.source===WITNESS_SOURCE,body=shot?.source===BODY_SOURCE,turn=shot?.source===TURN_SOURCE;
  $('turn-modes').hidden=!turn;
  if(turn){showTurnAngle(v);$('turn-guides').setAttribute('aria-pressed',String(v.turnGuides));}else stopTurnPlayback();
  $('body-modes').hidden=!body;
  if(body){$('body-build').value=v.bodyBuild;$('body-guides').setAttribute('aria-pressed',String(v.bodyGuides));}
  $('witness-modes').hidden=$('witness-motion').hidden=!witness;
  if(witness)witnessMotionControls(v);else stopWitnessPlayback();
  if(witness){$('witness-guides').setAttribute('aria-pressed',String(v.witnessGuides));$('witness-expression').value=v.expression;$('witness-energy').value=v.witnessEnergy;$('witness-energy-label').textContent=`${v.witnessEnergy}%`;}
  $('poster-modes').hidden=!shotIsPoster()||slip||body||turn; $('slip-modes').hidden=!slip;
  $('tram-motion').hidden=shot?.source!==TRAM_SOURCE;
  if(shot?.source===TRAM_SOURCE)tramMotionControls(v);else stopTramPlayback();
  if(slip){$('slip-finish').value=v.finish;$('slip-amount-wrap').hidden=v.finish!=='energy';$('slip-amount').value=v.energy;$('slip-amount-label').textContent=`${v.energy}%`;}
  if(shotIsPoster()&&!slip&&!body&&!turn)syncWindControls(v);else $('wind-light-menu').open=false;
  $('plate-modes').hidden=!isPlateShot();
  if(v){$('plate-values').setAttribute('aria-pressed',String(v.values));$('plate-color').setAttribute('aria-pressed',String(!v.values));}
  meshState.surfaceGrid=mode==='solid'&&!!v?.surfaceGrid;
  meshState.styleStudy=isChair?{...geometryCache.get(shot.source).upholstery,finish:v.finish}:null;
  for(const name of ['plain','styled'])$(`finish-${name}`).setAttribute('aria-pressed',String(v?.finish===name));
  if(!shot){$('inspector').hidden=true;meshState.active=false;return;}
  const cards=(shotIsLanding()||shotIsPoster())&&mode==='depth';
  $('viewport-body').classList.toggle('poster-frame',shotIsPoster()&&!slip);
  $('viewport-body').classList.toggle('slip-frame',slip);
  $('viewport-body').classList.toggle('film-frame',shotIsLanding());cv.hidden=mode!=='solid';$('depth-cards').hidden=!cards;$('viewport-image').hidden=mode==='solid'||cards;meshState.active=mode==='solid';
  for(const [k,id] of Object.entries(MODES)){
    const b=$(id);b.setAttribute('aria-pressed',String(k===mode));b.disabled=!enablesMode(k);
    b.title=b.disabled?'This dimension is not available for this shot':{flat:'2D still',depth:'2.5D camera push',solid:'3D mesh stage'}[k];
    $(`dock-${k}`).hidden=k!==mode;
  }
  $('viewport-meta').hidden=mode!=='solid';$('vp-select').hidden=mode!=='solid';
  const drag=mode!=='solid'||v.tool==='drag';$('vp-drag').setAttribute('aria-pressed',String(drag));$('vp-select').setAttribute('aria-pressed',String(!drag));
  $('viewport-body').classList.toggle('drag-tool',drag);$('vp-drag').title=mode==='flat'?'Pan the artwork':mode==='depth'?'Scrub the depth move':'Drag camera';
  if(mode!=='solid')inspectorOpen=false; showInspector(); syncQuickViews(v);stageViewSync(); if(meshState.active)requestScene();
}
const svgAsset=x=>typeof x==='string'&&x.startsWith('<svg')&&x.length<750000;
async function prepareArt(mode) {
  if(viewportArt.has(mode))return;
  if(mode==='flat'){
    const v=await send('/api/psycho-prison-greeting',{shot:'threshold',finish:'cel'});
    if(v.shot!=='threshold'||!svgAsset(v.svg))throw Error('Kosika did not return the Threshold still.');
    viewportArt.set(mode,v.svg);
  }else{
    const v=await send('/api/psycho-prison-threshold-depth',{shot:'threshold'});
    if(v.shot!=='threshold'||v.fps!==25||!Array.isArray(v.frames)||v.frames.length!==40||v.frames.some((x,i)=>x.frame!==i*2||x.hold!==2||!svgAsset(x.svg)))throw Error('Kosika did not return the 40-frame depth preview.');
    viewportArt.set(mode,v.frames.map(x=>x.svg));
  }
}
async function changeViewport(mode) {
  if(pending||!currentShot()||!enablesMode(mode)||isPlateShot())return;
  const shot=currentShot().id, ticket=++modeRequest;
  if(mode==='solid'){
    shotView().mode=mode;message();syncViewport();return;
  }
  if(shotIsLanding()||shotIsPoster()){shotView().mode='depth';message();syncViewport();return;}
  if(!viewportArt.has(mode))message(mode==='flat'?'Loading 2D artwork…':'Loading 2.5D camera frames…');
  try{
    await prepareArt(mode);
    if(ticket!==modeRequest||session.workspace!=='stage'||currentShot()?.id!==shot)return;
    shotView().mode=mode;message();syncViewport();
  }catch(e){if(ticket===modeRequest&&session.workspace==='stage'&&currentShot()?.id===shot)message(e.message,true);}
}
function commitSolid(key,value) {
  if(pending||!currentShot()||shotView()?.mode!=='solid')return;
  message();endCamera();cameraStart=clone(project);currentShot().camera[key]=value;syncCamera();endCamera();
}
function exportArtwork() {
  if(shotIsPoster()){const s=currentShot().source;if(geometryCache.has(s))download($('depth-cards').toDataURL('image/png'),s===TURN_SOURCE?`kosika-wayfinder-turn-${(shotView().turnIndex-18)*5}${shotView().turnGuides?'-guides':''}.png`:s===BODY_SOURCE?`kosika-wayfinder-${shotView().bodyBuild}${shotView().bodyGuides?'-guides':''}.png`:s===WITNESS_SOURCE?(shotView().witnessTime!==null?`kosika-the-witness-motion-${String(shotView().witnessTime).padStart(2,'0')}${shotView().witnessGuides?'-guides':''}.png`:shotView().witnessGuides?'kosika-the-witness-guides.png':'kosika-the-witness.png'):s===TRAM_SOURCE?(shotView().tramTime===null?'kosika-after-the-last-tram.png':`kosika-tram-neon-${String(shotView().tramTime).padStart(2,'0')}.png`):s===SLIP_SOURCE?'kosika-slipstream-courier.png':s===EMBER_SOURCE?'kosika-ember-gate-poster.png':'kosika-windward-poster.png');return;}
  if(shotIsLanding()){
    if(landingCards&&shotView().mode==='depth')download($('depth-cards').toDataURL('image/png'),'kosika-lantern-landing-25d.png');return;
  }
  const im=$('viewport-image'),v=shotView();if(!im.complete||!im.naturalWidth||!v)return;
  const buffer=document.createElement('canvas');buffer.width=960;buffer.height=540;
  buffer.getContext('2d').drawImage(im,0,0,960,540);download(buffer.toDataURL('image/png'),isPlateShot()?`kosika-recognition-${v.values?'values':'color'}.png`:v.mode==='flat'?'kosika-2d-still.png':'kosika-2-5d-frame.png');
}
function resetViewport() {
  const v=shotView();if(!v)return;
  if(v.mode==='solid'){
    endCamera();cameraStart=clone(project);const s=currentShot();s.camera={position:fixture(s.source).initial,fov:fixture(s.source).fov??55};syncCamera();endCamera();
  }else{
    Object.assign(v,{depth:shotIsLanding()||shotIsPoster()?19:0,zoom:100,x:0,y:0,hidden:new Set(),finish:shotIsPoster()?v.finish:'styled'});if(shotIsPoster()){v.windLight={...WIND_LIGHT_DEFAULT};syncWindControls(v);}stageViewSync();
  }
}
function pickFromCanvas(e) {
  const r=cv.getBoundingClientRect(),x=Math.floor((e.clientX-r.left)*cv.width/r.width),y=Math.floor((e.clientY-r.top)*cv.height/r.height);
  if(x<0||y<0||x>=cv.width||y>=cv.height)return;
  const i=meshState.pick?.[y*cv.width+x];selectLayer(i>=0?meshState.groups[i]?.id:null);
}
function startDrag(e) {
  const v=shotView(),shot=currentShot();if(pending||!v||e.button!==0||e.isPrimary===false)return;
  if(v.mode==='solid'&&v.tool!=='drag'){pickFromCanvas(e);return;}
  endCamera();canvasDrag={id:e.pointerId,shot:shot.id,mode:v.mode,sx:e.clientX,sy:e.clientY,x:v.x,y:v.y,depth:v.depth,position:shot.camera.position};e.currentTarget.setPointerCapture(e.pointerId);
}
function dragView(e) {
  const d=canvasDrag,v=shotView();if(!d||d.id!==e.pointerId||v?.mode!==d.mode||currentShot()?.id!==d.shot)return;
  const dx=e.clientX-d.sx,dy=e.clientY-d.sy;
  if(v.mode==='flat'){v.x=clampView(d.x+dx,-cv.parentElement.clientWidth*.76,cv.parentElement.clientWidth*.76);v.y=clampView(d.y+dy,-cv.parentElement.clientHeight*.76,cv.parentElement.clientHeight*.76);stageViewSync();}
  else if(v.mode==='depth'){v.depth=clampView(d.depth+Math.round(dx/Math.max(4,e.currentTarget.clientWidth/90)),0,39);stageViewSync();}
  else if(Math.abs(dx)>2){
    const s=currentShot(), corridor=fixture(s.source).mode==='track';if(!cameraStart)cameraStart=clone(project);
    s.camera.position=clampView(d.position+Math.round(dx*(corridor?.18:.34)),corridor?0:-180,corridor?100:180);syncCamera();
  }
}
function finishDrag(e){if(canvasDrag?.id===e.pointerId){canvasDrag=null;endCamera();}}
window.addEventListener('DOMContentLoaded',()=>{
  for(const [mode,id] of Object.entries(MODES))$(id).onclick=()=>changeViewport(mode);
  $('stage-home').onclick=()=>{stopWitnessPlayback();stopTramPlayback();stopTurnPlayback();navigate('gallery');};$('stage-project').onclick=()=>{stopWitnessPlayback();stopTramPlayback();stopTurnPlayback();navigate('project');};
  $('viewport-shot').onchange=async e=>{stopWitnessPlayback();stopTramPlayback();stopTurnPlayback();++modeRequest;await chooseShot(e.target.value,'stage-shots');if(currentShot())$('viewport-shot').value=session.shot;};
  $('viewport-undo').onclick=undo;
  for(const name of ['plain','styled'])$(`finish-${name}`).onclick=()=>{const v=shotView();if(v){v.finish=name;syncViewport();}};
  $('slip-finish').onchange=e=>{const v=shotView();if(v&&shotIsCity()&&SLIP_MODES.includes(e.target.value)){v.finish=e.target.value;syncViewport();}};
  $('slip-amount').oninput=e=>{const v=shotView();if(v&&shotIsCity()){v.energy=clampView(+e.target.value,0,100);$('slip-amount-label').textContent=`${v.energy}%`;stageViewSync();}};
  $('turn-angle').oninput=e=>{const v=shotView(),angle=e.target.valueAsNumber;if(currentShot()?.source===TURN_SOURCE&&v&&Number.isFinite(angle)){stopTurnPlayback();v.turnIndex=clampView(18+Math.round(angle/5),0,36);showTurnAngle(v);drawWayfinderTurn(v);syncOnion();}};
  $('turn-play').onclick=playWayfinderTurn;
  $('turn-guides').onclick=()=>{const v=shotView();if(currentShot()?.source===TURN_SOURCE&&v){v.turnGuides=!v.turnGuides;$('turn-guides').setAttribute('aria-pressed',String(v.turnGuides));drawWayfinderTurn(v);}};
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stopTurnPlayback();});
  $('body-build').onchange=e=>{const v=shotView();if(currentShot()?.source===BODY_SOURCE&&v&&['lean','broad'].includes(e.target.value)){v.bodyBuild=e.target.value;stageViewSync();}};
  $('body-guides').onclick=()=>{const v=shotView();if(currentShot()?.source===BODY_SOURCE&&v){v.bodyGuides=!v.bodyGuides;$('body-guides').setAttribute('aria-pressed',String(v.bodyGuides));stageViewSync();}};
  $('tram-play').onclick=startTramPlayback;
  $('tram-time').oninput=async e=>{
   const v=shotView(),id=currentShot()?.id,target=e.target.valueAsNumber;
   if(!v||!tramPlayable(id,v)||!Number.isInteger(target))return;
   stopTramPlayback();const g=geometryCache.get(TRAM_SOURCE);
   if(!g.night&&!await primeTramMotion(id,v))return;
   v.tramTime=clampView(target,0,TRAM_LOOP_SAMPLES);tramMotionControls(v);stageViewSync();
  };
  $('tram-still').onclick=()=>{const v=shotView();if(currentShot()?.source===TRAM_SOURCE&&v){stopTramPlayback();v.tramTime=null;tramMotionControls(v);stageViewSync();}};
  document.addEventListener('visibilitychange',()=>{if(document.hidden){stopTramPlayback();if(session.workspace==='stage'&&currentShot()?.source===TRAM_SOURCE)tramMotionControls(shotView());}});
  $('witness-play').onclick=startWitnessPlayback;
  $('witness-time').oninput=async e=>{
   const v=shotView(),id=currentShot()?.id,target=e.target.valueAsNumber;
   if(!v||!witnessPlayable(id,v)||!Number.isInteger(target))return;
   stopWitnessPlayback();const g=geometryCache.get(WITNESS_SOURCE);
   if(!g.motion&&!await primeWitnessMotion(id,v))return;
   v.witnessTime=clampView(target,0,48);witnessMotionControls(v);stageViewSync();
  };
  $('witness-still').onclick=()=>{const v=shotView();if(currentShot()?.source===WITNESS_SOURCE&&v){stopWitnessPlayback();v.witnessTime=null;witnessMotionControls(v);stageViewSync();}};
  document.addEventListener('visibilitychange',()=>{if(document.hidden){stopWitnessPlayback();if(session.workspace==='stage'&&currentShot()?.source===WITNESS_SOURCE)witnessMotionControls(shotView());}});
  $('witness-expression').onchange=e=>{const v=shotView();if(v&&currentShot()?.source===WITNESS_SOURCE&&WITNESS_EXPRESSION.includes(e.target.value)){v.expression=e.target.value;stageViewSync();}};
  $('witness-guides').onclick=()=>{const v=shotView();if(v&&currentShot()?.source===WITNESS_SOURCE){v.witnessGuides=!v.witnessGuides;$('witness-guides').setAttribute('aria-pressed',String(v.witnessGuides));stageViewSync();}};
  $('witness-energy').oninput=e=>{const v=shotView();if(v&&currentShot()?.source===WITNESS_SOURCE){v.witnessEnergy=clampView(e.target.valueAsNumber,0,100);$('witness-energy-label').textContent=`${v.witnessEnergy}%`;stageViewSync();}};
  $('wind-finish').onchange=e=>{const v=shotView();if(v&&shotIsPoster()&&(WIND_LIGHT_MODES.includes(e.target.value)||(currentShot().source===EMBER_SOURCE&&e.target.value==='sketch'))){v.finish=e.target.value;syncViewport();}};
  for(const k of ['angle','soft','power'])$(`wind-${k}`).oninput=e=>{const v=shotView();if(v&&shotIsPoster()){v.windLight[k]=e.target.valueAsNumber;syncWindControls(v);stageViewSync();}};
  $('wind-light-reset').onclick=()=>{const v=shotView();if(v&&shotIsPoster()){v.windLight={...WIND_LIGHT_DEFAULT};syncWindControls(v);stageViewSync();}};
  for(const [id,values] of [['plate-values',true],['plate-color',false]])$(id).onclick=()=>{const v=shotView();if(v&&isPlateShot()){v.values=values;syncViewport();}};
  $('viewport-more').addEventListener('toggle',()=>{if($('viewport-more').open&&currentShot()?.source===WITNESS_SOURCE)$('wind-light-menu').open=false;});
  $('viewport-save').onclick=()=>{save();$('viewport-more').open=false;};
  $('viewport-open').onclick=()=>{$('open').click();$('viewport-more').open=false;};
  $('viewport-fullscreen').onclick=async()=>{
    $('viewport-more').open=false;
    try{if(document.fullscreenElement)await document.exitFullscreen();else if(document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen();else message('This browser does not support browser full screen. The viewport already fills the editor window.');}
    catch {message('Full screen is unavailable in this browser.');}
  };
  $('vp-select').onclick=()=>{const v=shotView();if(v){v.tool='select';syncViewport();}};
  $('vp-drag').onclick=()=>{const v=shotView();if(v){v.tool='drag';syncViewport();}};
  $('vp-reset').onclick=resetViewport;
  $('inspector-toggle').onclick=()=>{inspectorOpen=!inspectorOpen;showInspector();if(inspectorOpen)selectLayer(meshState.selected);};
  $('layers-close').onclick=()=>{inspectorOpen=false;showInspector();$('inspector-toggle').focus();};
  $('flat-zoom').oninput=e=>{const v=shotView();if(v){v.zoom=e.target.valueAsNumber;stageViewSync();}};
  $('depth-position').oninput=e=>{const v=shotView();if(v){v.depth=e.target.valueAsNumber;stageViewSync();}};
  const surface=$('viewport-body');surface.onpointerdown=startDrag;surface.onpointermove=dragView;surface.onpointerup=surface.onpointercancel=surface.onlostpointercapture=finishDrag;
  surface.onwheel=e=>{const v=shotView();if(v?.mode==='flat'){e.preventDefault();v.zoom=clampView(v.zoom+(e.deltaY>0?-5:5),75,240);stageViewSync();}};
  document.addEventListener('keydown', e=>{
    if(e.key==='Escape'&&session.workspace==='stage'){
      inspectorOpen=false;showInspector();$('viewport-more').open=false;$('lens-menu').open=false;$('wind-light-menu').open=false;
    }
  });
});
