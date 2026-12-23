'use strict';
const $ = id => document.getElementById(id);
const TRACK = Object.freeze({ from: [.72, 1.54, 7.05], to: [.40, 1.54, -.92], look: [0, 1.46, -8.8] });
const STUDIO = Object.freeze([
  {id:'desk'}, {id:'chair',at:[-.67,0,1.19],yaw:18}, {id:'sphere',at:[-.78,.89,-.15],scale:.45},
  {id:'halo',at:[.67,.89,-.16],scale:.7,yaw:18}, {id:'box',at:[.18,.89,-.22],scale:.46,yaw:14},
]);
const currentShot = () => project?.shots.find(shot => shot.id === session.shot);
const initialSession = () => ({ workspace: 'gallery', shot: null, layerByShot: new Map(), viewByShot: new Map() });
let project = null, lastSaved = null, session = initialSession(), history = [], cameraStart = null, pending = false, stageFrame = null;
const geometryCache = new Map();
let inspectorOpen = false;
function message(text = '', error = false) { $('status').textContent = text; $('status').hidden = !text; $('status').classList.toggle('error', error); }
async function send(path, data) {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Kosika could not load the scene.');
  return result;
}
function layersFrom(source, data) {
  const parts = [], groups = [];
  if (source === 'prison-corridor/1') {
    for (const p of takeAsset(data)) {
      const id = 'corridor/' + p.name.toLowerCase().replace(/[^a-z0-9]+/g, '-');
      if (!groups.some(g => g.id === id)) groups.push({ id, name: p.name, yaw: 0, scale: 1 });
      parts.push({ ...p, layerId: id });
    }
  } else if (source==='moss-chair/1') {
    return chairScene(data);
  } else {
    for (const [i,o] of data.objects.entries()) {
      const asset = data.assets[o.id], id = `studio/${i+1}-${o.id}`;
      groups.push({ id, name: asset.title, yaw: o.yaw, scale: o.scale, position: o.at });
      for (const part of takeAsset(asset)) parts.push({ ...part, layerId: id });
    }
  }
  if (!parts.length) throw Error('No geometry was returned for this fixture.');
  return { parts, groups };
}
async function getGeometry(source) {
  if (geometryCache.has(source)) return geometryCache.get(source);
  if(source===SLIP_SOURCE||source===TRAM_SOURCE){const night=source===TRAM_SOURCE;const g=await layeredCityScene(await send(night?'/api/aftertram':'/api/slipstream',{shot:night?'aftertram':'courier'}),source);geometryCache.set(source,g);return g;}
  if(source===TURN_SOURCE){const g=turnScene(await send('/api/wayfinder-turn',{shot:'wayfinder-turn'}));geometryCache.set(source,g);return g;}
  if(source===BODY_SOURCE){const g=await send('/api/body-construction',{shot:'wayfinder'}).then(bodyScene);geometryCache.set(source,g);return g;}
  if(source===WITNESS_SOURCE){const [g]=await Promise.all([send('/api/witness-portrait',{shot:'witness'}).then(witnessScene),getWindLight()]);geometryCache.set(source,g);return g;}
  if(fixture(source)?.mode==='poster'){const key=source===EMBER_SOURCE?'ember':'windward';const [g]=await Promise.all([send('/api/windward-poster',{shot:key}).then(d=>windwardScene(d,key)),getWindLight()]);geometryCache.set(source,g);return g;}
  if(source===LANDING_SOURCE){const g=landingScene(await send('/api/lantern-landing',{shot:'landing'}));geometryCache.set(source,g);return g;}
  if(fixture(source)?.mode==='plate'){
    const data=await send('/api/psycho-prison-stage',{shot:'recognition'});
    if(data.shot!=='recognition'||!svgAsset(data.svg)||!svgAsset(data.values))throw Error('Kosika did not return the Recognition plate.');
    const art={svg:data.svg,values:data.values};geometryCache.set(source,art);return art;
  }
  const data = source === 'prison-corridor/1' ? await send('/api/scene-asset',{ id:'prison' }) : source === 'moss-chair/1' ? await send('/api/upholstery-study',{ palette:'moss' }) : await send('/api/scene-compose',{ objects: STUDIO });
  const g = layersFrom(source,data); geometryCache.set(source,g); return g;
}
function requestScene() {
  if (!stageFrame) stageFrame = requestAnimationFrame(() => { stageFrame = null; drawScene(); });
}
function chrome() {
  const where = session.workspace;
  document.body.classList.toggle('is-stage',where==='stage');
  for (const id of ['gallery','stage','project']) {
    $(id).hidden = where !== id;
    if (where === id) $(`${id}-tab`).setAttribute('aria-current','page'); else $(`${id}-tab`).removeAttribute('aria-current');
  }
  $('save').hidden = $('undo').hidden = where === 'gallery' || !project;
  $('undo').disabled = $('viewport-undo').disabled = !history.length;
  $('undo').title = history.length ? `Undo ${history.at(-1).label}` : '';
  $('open-demo').textContent = project ? 'Resume project ↗' : 'Open sample ↗';
  $('gallery-active').textContent = project ? project.name : 'Workspace test project';
  $('gallery-count').textContent = project ? `${project.shots.length} ${project.shots.length===1?'shot':'shots'} in this session` : 'Ten test shots, including The Witness';
  meshState.active = where === 'stage' && !!currentShot();
}
function buttons(container, stage) {
  const node = $(container); const index = project.shots.findIndex(s=>s.id===session.shot);
  node.replaceChildren(...project.shots.map((shot,i) => {
    const b = document.createElement('button'); b.type='button'; b.dataset.shot=shot.id; b.setAttribute('aria-pressed',String(i===index));
    const n=document.createElement('span'); n.textContent=String(i+1).padStart(2,'0'); const text=document.createElement('b');text.textContent=shot.name;
    b.append(n,text); b.onclick=()=>chooseShot(shot.id, container);
    if (stage) return b;
    const entry=document.createElement('li');entry.append(b);return entry;
  }));
}
function showProject() {
  if (!project) return;
  const count = project.shots.length, shot = currentShot(), i=project.shots.indexOf(shot);
  $('project-name').value=project.name; $('project-summary').textContent=`${count} of ${MAX_SHOTS} shots · saved as a local JSON project`;
  $('project-empty').hidden=!!count; $('shot-actions').hidden=!shot;
  $('add-shot').disabled=$('duplicate-shot').disabled=count>=MAX_SHOTS;
  if (shot) $('shot-name').value=shot.name;
  $('move-up').disabled=i<=0; $('move-down').disabled=i<0||i>=count-1;
  buttons('project-shots',false);
}
function partsCount(id, list) { return list.filter(p=>!id || p.layerId===id).reduce((n,p)=>n+p.faces.length,0); }
function selectLayer(id, setFocus = false) {
  const shot = currentShot(); if (!shot) return;
  const group=meshState.groups.find(g=>g.id===id); meshState.selected = group?.id ?? null;
  session.layerByShot.set(shot.id,meshState.selected);
  const list = $('layer-list');
  for (const b of list.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.layer===meshState.selected));
  $('selection').textContent=group?.name || 'Nothing selected'; $('viewport-selection').textContent=group?.name || 'No selection';
  $('selection-info').textContent=group ? `${partsCount(group.id, meshState.parts).toLocaleString()} triangles` : 'Select an item in Layers or the preview.';
  const active = list.querySelector('[aria-pressed="true"]');
  if (active) {
    const a=active.getBoundingClientRect(), l=list.getBoundingClientRect();
    if (a.top<l.top) list.scrollTop-=l.top-a.top;
    if (a.bottom>l.bottom) list.scrollTop+=a.bottom-l.bottom;
    if (setFocus) active.focus({ preventScroll:true });
  }
  requestScene();
}
function showInspector() {
  $('inspector').hidden=!inspectorOpen || shotView()?.mode!=='solid';
  $('inspector-toggle').setAttribute('aria-expanded',String(!$('inspector').hidden));
}
function syncCamera() {
  const shot=currentShot(); if (!shot) return;
  const f=fixture(shot.source), onTrack=f.mode==='track'; const c=shot.camera;
  meshState.cameraT=onTrack?c.position/100:0; meshState.yaw=onTrack?0:c.position*Math.PI/180; meshState.fov=c.fov;
  $('camera-label').textContent=onTrack?'Camera travel':'Orbit angle'; $('position-value').textContent=`${c.position}${onTrack?'%':'°'}`;
  $('camera-position').min=onTrack?0:-180; $('camera-position').max=onTrack?100:180; $('camera-position').value=c.position;
  $('lens').value=c.fov; $('fov').textContent=`${c.fov}°`; requestScene();
}
function showStage() {
  const s=currentShot(), g=s&&geometryCache.get(s.source);
  $('stage-eyebrow').textContent=project.name; $('stage-title').textContent=s?.name||'Stage';
  $('stage-empty').hidden=!!s;
  syncShotMenu();
  if (!s || !g) {meshState.active=false;syncViewport();return;}
  const f=fixture(s.source);
  if(f.mode==='plate'||f.mode==='poster'){
    inspectorOpen=false;Object.assign(meshState,{active:false,parts:[],groups:[],selected:null,pick:null,styleStudy:null,surfaceGrid:false,landing:false});
    $('layer-list').replaceChildren();syncViewport();return;
  }
  const offsets=new Map(g.groups.filter(row=>row.position).map(row=>[row.id,row.position]));
  Object.assign(meshState,{...g, offsets, pick:null, styleStudy:null, kind:'compose', active:true, projection:f.mode, track:f.mode==='track'?(s.source===LANDING_SOURCE?LANDING_TRACK:TRACK):null, cleanViewport:true, fullViewport:true,
    landing:s.source===LANDING_SOURCE,hidden:shotView().hidden, move:false, pitch:s.source==='moss-chair/1'?.25:.46, zoom:s.source==='moss-chair/1'?1.36:1.15, pan:[0,0] });
  const pts=g.parts.map(p=>({positions:p.positions.map(v=>translate(v,p.layerId))}));
  meshState.bounds=bounds(pts); meshState.floor=pts.reduce((m,p)=>p.positions.reduce((n,v)=>Math.min(n,v[1]),m),Infinity);
  $('triangles').textContent=`${partsCount(null,g.parts).toLocaleString()} triangles`;
  $('layer-count').textContent=g.groups.length;
  const list=$('layer-list'); list.replaceChildren(...g.groups.map(group=>{
    const li=document.createElement('li'), b=document.createElement('button'); b.type='button'; b.dataset.layer=group.id; b.textContent=group.name;
    b.onclick=()=>selectLayer(group.id,true);
    const visibility=document.createElement('button');visibility.type='button';visibility.className='vis-eye';
    function syncVisibility(){const hidden=meshState.hidden.has(group.id);visibility.textContent=hidden?'◌':'◉';visibility.title=hidden?'Show layer':'Hide layer';visibility.setAttribute('aria-label',`${hidden?'Show':'Hide'} ${group.name}`);li.classList.toggle('muted-layer',hidden);}
    visibility.onclick=()=>{const list=shotView().hidden;if(list.has(group.id))list.delete(group.id);else list.add(group.id);syncVisibility();requestScene();};
    syncVisibility();li.append(b,visibility);return li;
  }));
  syncViewport(); selectLayer(session.layerByShot.get(s.id)); syncCamera();
}
function refresh(focus = false) {
  chrome();
  if (session.workspace==='stage') showStage();
  if (session.workspace==='project') showProject();
  if (focus) $(`${session.workspace}-title`).focus();
}
function record(before, label, shot = session.shot) {
  if (JSON.stringify(before)===JSON.stringify(project)) return;
  history.push({project:before,label,shot}); if (history.length>50) history.shift();
  $('undo').disabled=$('viewport-undo').disabled=false; $('undo').title=`Undo ${label}`;
}
function edit(label, change) {
  if (pending || !project) return;
  endCamera(); const before=clone(project), shot=session.shot; change(); record(before,label,shot);
  refresh();
}
function endCamera() {
  if (!cameraStart) return;
  record(cameraStart,'camera change'); cameraStart=null;
}
async function navigate(workspace) {
  if (pending) return;
  if (!project && workspace!=='gallery') return loadDemo(workspace);
  endCamera(); pending=true;
  try {
    const shot=currentShot(); if (workspace==='stage'&&shot) await getGeometry(shot.source);
    session.workspace=workspace; message(); refresh(true);
  } catch(e) {message(e.message,true);}
  finally {pending=false;}
}
async function chooseShot(id, container) {
  if (pending || session.shot===id) return;
  const target=project.shots.find(s=>s.id===id); if (!target) return;
  endCamera(); pending=true;
  try {
    if (session.workspace==='stage') await getGeometry(target.source);
    session.shot=id; message(); refresh();
    [...$(container).querySelectorAll('button')].find(b=>b.dataset.shot===id)?.focus({preventScroll:true});
  } catch(e) {message(e.message,true);}
  finally {pending=false;}
}
async function openProject(data, workspace='project') {
  if (pending) return;
  pending=true;
  try {
    const next=validate(data), shot=next.shots[0];
    if (workspace==='stage' && shot) await getGeometry(shot.source);
    project=next; session=initialSession(); session.workspace=workspace; session.shot=shot?.id||null;
    history=[]; cameraStart=null; lastSaved=JSON.stringify(project); message(); refresh(true);
  } catch(e) {message(e.message,true);}
  finally {pending=false;}
}
function loadDemo(where='stage') {return openProject(makeProject('Workspace test project', [makeShot('prison-corridor/1','threshold'),makeShot('cartographer-studio/1','studio'),makeShot('moss-chair/1','moss-chair'),makeShot('prison-recognition/1','recognition'),makeShot('lantern-landing/1','lantern-landing'),makeShot(WINDWARD_SOURCE,'windward'),makeShot(EMBER_SOURCE,'ember-gate'),makeShot(SLIP_SOURCE,'slipstream-courier'),makeShot(TRAM_SOURCE,'after-the-last-tram'),makeShot(WITNESS_SOURCE,'the-witness'),makeShot(BODY_SOURCE,'the-wayfinder'),makeShot(TURN_SOURCE,'wayfinder-turn')]),where);}
async function undo() {
  if (pending) return;
  endCamera(); const last=history.at(-1); if (!last) return;
  pending=true;
  try {
    const active=last.project.shots.find(s=>s.id===session.shot) || last.project.shots.find(s=>s.id===last.shot) || last.project.shots[0];
    if (active && session.workspace==='stage') await getGeometry(active.source);
    history.pop(); project=last.project; session.shot=active?.id||null; refresh(); message(`Undid ${last.label}.`);
  } catch(e) {message(e.message,true);}
  finally {pending=false;}
}
function download(url,name) { const a=document.createElement('a');a.href=url;a.download=name;a.click(); }
function save() {
  if (pending || !project) return;
  endCamera(); const href=URL.createObjectURL(new Blob([JSON.stringify(project,null,2)+'\n'],{type:'application/json'}));
  download(href,'kosika-workspace.kosika.json'); lastSaved=JSON.stringify(project); setTimeout(()=>URL.revokeObjectURL(href),1000);
}
function exportPNG() {
  if (pending || !currentShot() || session.workspace!=='stage') return;
  if (shotView()?.mode!=='solid') return exportArtwork();
  if (!drawScene({clean:true})) {message('This frame exceeds the solid preview budget.',true);requestScene();return;}
  download(cv.toDataURL('image/png'),shotIsLanding()?'kosika-lantern-landing-3d.png':'kosika-stage.png');requestScene();
}
function canReplace() { return !project || JSON.stringify(project)===lastSaved || confirm('Discard unsaved changes to this project?'); }
window.addEventListener('DOMContentLoaded',()=>{
  new ResizeObserver(requestScene).observe(cv);
  for (const name of ['gallery','stage','project']) $(`${name}-tab`).onclick=()=>navigate(name);
  $('open-demo').onclick=()=>project?navigate('stage'):loadDemo(); $('empty-add').onclick=()=>navigate('project'); $('show-in-stage').onclick=()=>navigate('stage');
  $('new-project').onclick=()=>{ if (!pending && canReplace()) openProject(makeProject('Untitled project')); };
  $('open').onclick=()=>{if(!pending)$('project-file').click();};
  $('project-file').onchange=async event=>{
    const f=event.target.files[0];event.target.value='';if(!f||pending)return;
    if(f.size>32768){message('Project is too large for this prototype.',true);return;}
    try{const next=validate(JSON.parse(await f.text()));if(canReplace())await openProject(next);}catch(e){message(e instanceof SyntaxError?'The file is not valid project JSON.':e.message,true);}
  };
  $('project-name').onchange=e=>{const value=e.target.value.trim();if(validName(value))edit('project rename',()=>project.name=value);else e.target.value=project.name;};
  $('shot-name').onchange=e=>{const shot=currentShot(); if(!shot)return;const value=e.target.value.trim();if(validName(value))edit('shot rename',()=>shot.name=value);else e.target.value=shot.name;};
  $('add-shot').onclick=()=>edit('add shot',()=>{if(project.shots.length<MAX_SHOTS){const s=makeShot($('fixture').value);project.shots.push(s);session.shot=s.id;}});
  $('duplicate-shot').onclick=()=>edit('duplicate shot',()=>{const s=currentShot();if(s && project.shots.length<MAX_SHOTS){const copy=clone(s); copy.id=shotID();copy.name=s.name.slice(0,53)+' copy';project.shots.splice(project.shots.indexOf(s)+1,0,copy);session.shot=copy.id;}});
  for(const [id,by] of [['move-up',-1],['move-down',1]]) $(id).onclick=()=>edit('reorder shots',()=>{const a=project.shots,i=a.indexOf(currentShot());if(i>=0&&a[i+by])[a[i],a[i+by]]=[a[i+by],a[i]];});
  for(const [id,key] of [['camera-position','position'],['lens','fov']]){
    $(id).oninput=e=>{if(pending||!currentShot())return;if(!cameraStart)cameraStart=clone(project);currentShot().camera[key]=e.target.valueAsNumber;syncCamera();};
    $(id).onchange=$(id).onblur=endCamera;
  }
  $('undo').onclick=undo; $('save').onclick=save; $('export').onclick=exportPNG;
  refresh();
});
