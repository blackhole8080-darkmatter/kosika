'use strict';
const $=id=>document.getElementById(id);
const demos={salt:{seed:2,premise:'A cartographer follows a quiet portrait coastline with an apprentice. | Salt Letters'},flood:{seed:8,premise:'A mechanic teams up with a pilot and a medic for an urgent wide evacuation. | The Wheels Before the Endless Flood'},glass:{seed:4,premise:'A gardener opens a hopeful square greenhouse with a translator. | The Glass Orchard'}};
const names={background:['Background','canvas'],lead:['Lead subject','user'],support:['Supporting cast','shape'],lettering:['Title lettering','type']};
const lightNames={...names,lead:['Skin and cloth','shape'],support:['Glass and metal','shape']};
const lanternNames={...names,support:['Foreground rocks','shape']};
function roles(){if(state.render?.study==='lantern')return lanternNames;return state.render?.schema==='lighting-canvas/0.1'?lightNames:names;}
const defaults=()=>({visible:true,opacity:100,x:0,y:0});
const state={id:null,source:null,render:null,files:null,role:'lettering',edits:{},mode:'full',pending:false,engine:null,project:null,tool:"poster"};
function icon(n){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');const use=document.createElementNS(svg.namespaceURI,'use');use.setAttribute('href',`#i-${n}`);svg.setAttribute('aria-hidden','true');svg.append(use);return svg;}
function status(message,error=false){const node=$(state.tool==='light'?'light-status':state.tool==='epic'?'epic-status':'form-status');node.textContent=message;node.classList.toggle('error',error);}
function busy(active){state.pending=active;$('stage').classList.toggle('pending',active);for(const n of ['render','variant','apply-edit','reset-edit','mode-poster','mode-light','mode-epic','epic-render','mode-3d','mode-depth','light-render'])$(n).disabled=active;for(const button of document.querySelectorAll('.sample, .layer-row button'))button.disabled=active;}
function safeCap(t){return t ? t[0].toUpperCase()+t.slice(1):'';}
async function api(url,data){const options=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)};const result=await fetch(url,options);const json=await result.json();if(!result.ok)throw new Error(json.error||'Request failed');return json;}
function url(file,id=state.id){return '/out/'+id+'/'+file;}
function preview(){if(!state.id)return;const isPhone=state.mode==='phone';$('phone-view').setAttribute('aria-pressed',isPhone);$('full-view').setAttribute('aria-pressed',!isPhone);$('stage').classList.toggle('phone',isPhone);$('art').src=url(isPhone?'phone.png':'editable.svg');$('art').alt=state.render.brief.title+' poster preview';$('art').hidden=false;$('empty').hidden=true;$('stage-meta').textContent=isPhone?'EXACT PHONE PNG':'EDITABLE SVG';$('stage-foot').textContent=(isPhone?state.files.phone.size:state.files.full.size).replace('x',' × ')+' px   ·   '+state.render.brief.ratio;$('full-size').textContent=state.files.full.size.replace('x','×');for(const [key,file] of [['svg','editable.svg'],['full','full.png'],['phone','phone.png']]){$('download-'+key).href=url(file)+'?download=1';}$('header-export').disabled=false;$('save-project').disabled=false;}
function draftAudit(data){const notes=data.audit??[];if(data.schema==='epic-canvas/0.1'){$('drafts').replaceChildren();$('audit-title').textContent='Study notes';$('audit-count').textContent=data.note?data.note:data.study==='lantern'?`${data.refined?'REFINED':'BASE'} · ${data.strokes} BRUSH MARKS · LAMP ${Math.round(data.strength*100)}%`:`${data.painted?'PAINTERLY':'CONTROL'} · ${data.figures} PROJECTED FIGURES`;return;}if(data.schema==='lighting-canvas/0.1'){const out=$('drafts');out.replaceChildren();$('audit-title').textContent='Light measurements';$('audit-count').textContent='METAL · SHADER SAMPLE RGB';if(!data.lit){$('audit-count').textContent='FLAT ALBEDO CONTROL';return;}for(const [key,label] of [['near','Left face'],['far','Right face']]){const t=document.createElement('div');t.className='draft';const title=document.createElement('strong');title.textContent=label;const note=document.createElement('small');note.textContent='RGB '+Object.values(data[key]).join(' / ');t.append(title,note);out.append(t);}return;}const ready=notes.filter(v=>!v.reason).length;$('audit-title').textContent=data.schema==='lighting-canvas/0.1'?'Light measurements':'Draft review';$('audit-count').textContent=notes.length?`${ready} viable · ${notes.length-ready} rejected${data.contrast?' · title '+data.contrast.title.toFixed(1)+':1':''}`:'No layout drafts';const list=$('drafts');list.replaceChildren();for(const v of notes){const tile=document.createElement('div');tile.className='draft'+(v.reason?' reject':'')+(v.name===data.selected?' pick':'');const caption=document.createElement('strong');caption.textContent=safeCap(v.name);const note=document.createElement('small');note.textContent=v.name===data.selected?'SELECTED':v.reason||`score ${v.score.toFixed(2)}`;tile.append(caption,note);list.append(tile);}}
function layerRows(){const dest=$('layers');dest.replaceChildren();$('layer-count').textContent=state.id?'04':'0';if(!state.id)return;for(const role of (state.files.roles??[]).slice().reverse()){const row=document.createElement('div');row.className='layer-row'+(state.role===role?' current':'')+(state.edits[role]?.visible===false?' dim':'');const label=document.createElement('button');label.type='button';label.className='layer-name';label.disabled=state.pending;label.dataset.role=role;label.setAttribute('aria-pressed',state.role===role);label.append(icon(roles()[role][1]),document.createTextNode(roles()[role][0]));label.addEventListener('click',()=>selectLayer(role));const eye=document.createElement('button');eye.type='button';eye.className='eye';eye.disabled=state.pending;eye.dataset.eye=role;const visible=state.edits[role]?.visible!==false;eye.setAttribute('aria-label',`${visible?'Hide':'Show'} ${roles()[role][0]}`);eye.append(icon(visible?'eye':'eyeoff'));eye.addEventListener('click',()=>apply({...(state.edits[role]||defaults()),visible:!visible},role));row.append(label,eye);dest.append(row);}}
function selectLayer(role){state.role=role;layerRows();const opts=state.edits[role]||defaults();$('color-row').hidden=role!=='lettering';$('color').value=opts.color||'#f7eed8';$('color-code').textContent=$('color').value.toUpperCase();$('offset-x').value=opts.x;$('offset-y').value=opts.y;$('opacity').value=opts.opacity;$('role-label').textContent=roles()[role][0].toUpperCase();}
function loaded(data){state.id=data.id;state.source=data.id;state.render=data;state.files=data.files;state.edits={};$('doc-title').textContent=data.brief.title;$('doc-subtitle').textContent=data.schema==='lighting-canvas/0.1'?data.detail:data.schema==='epic-canvas/0.1'&&data.note?'Original anime shot · computed light and motion':data.schema==='epic-canvas/0.1'?safeCap(data.palette)+' · '+(data.painted?'Painterly treatment':'Refined control')+' · Original 2D study':safeCap(data.brief.mood)+' · '+safeCap(data.brief.lead)+' + '+data.brief.support+' · '+safeCap(data.palette)+' palette';$('render-stats').textContent=(state.engine?`${state.engine} · `:'')+`${data.elapsed_ms} ms`;$('props-body').inert=false;preview();selectLayer('lettering');draftAudit(data);status(data.schema==='lighting-canvas/0.1'?'Lighting rendered.':data.schema==='epic-canvas/0.1'?'Study rendered.':'Rendered from the brief.');}
async function generate(){if(state.pending||!$('render-form').reportValidity())return;const p={premise:$('premise').value,seed:$('seed').valueAsNumber,lit:!$('poster-flat').checked,palette:$('palette').value,hierarchy:!$('flat-hierarchy').checked,depth:!$('poster-no-depth').checked,articulated:$('poster-actor').checked,wind:$('poster-wind').valueAsNumber,grain:$('poster-grain').valueAsNumber,setting:$('poster-setting').value,staging:$('poster-staging').checked};busy(true);status('Rendering with Kosika…');try{const data=await api('/api/render',p);if(data.status==='needs_input'){status(safeCap(data.brief.status)+'. Previous art stays on the canvas.',true);return;}state.project=p;loaded(data);}catch(err){status(err.message,true);}finally{busy(false);}}
async function apply(next,role=state.role){if(!state.source||state.pending)return;const edits={...state.edits,[role]:next};busy(true);status('Applying layer edit…');try{const data=await api('/api/edit',{id:state.source,edits});state.edits=edits;state.id=data.id;state.files=data.files;preview();selectLayer(state.role);status(`Updated ${roles()[role][0].toLowerCase()}. Exports refreshed.`);$('render-stats').textContent=`Edit · ${data.elapsed_ms} ms`;}catch(err){status(err.message,true);}finally{busy(false);}}
function describeLight(data,request){return {...data,lit:request.lit,brief:{title:data.title,ratio:'Lighting study',ready:true}};}
function selectTool(tool,run=true){
  state.tool=tool;const light=tool==='light',scene=tool==='scene',depth=tool==='depth',epic=tool==='epic';
  for(const [id,yes] of [['mode-poster',tool==='poster'],['mode-light',light],['mode-epic',epic],['mode-3d',scene],['mode-depth',depth]]){$(id).classList.toggle('active',yes);$(id).setAttribute('aria-pressed',yes);}
  $('light-form').hidden=!light;$('epic-form').hidden=!epic;$('render-form').hidden=tool!=='poster';$('poster-samples').hidden=tool!=='poster';
  if(typeof displayScene==='function')displayScene(scene);
  if(typeof displayDepth==='function')displayDepth(depth);
  if(scene){if(run&&!meshState.parts.length)generateMesh();return;}
  if(depth){if(run&&!depthState.art)buildDepth();return;}
  $('header-export').disabled=!state.id;
  if(run)(light?generateLight:epic?generateEpic:generate)();
}
async function generateLight(){
  if(state.pending||!$('light-form').reportValidity())return;
  const p={scene:$('light-scene').value,azimuth:$('light-azimuth').valueAsNumber,elevation:$('light-elevation').valueAsNumber,lit:!$('light-flat').checked};
  for(const k of ['key','fill','rim','bounce'])p[k]=$('gain-'+k).valueAsNumber;
  busy(true);status('Rendering shared light…');
  try{const data=await api('/api/lighting',p);state.project=p;loaded(describeLight(data,p));}catch(err){status(err.message,true);}finally{busy(false);}
}
async function generateEpic(){
  if(state.pending||!$('epic-form').reportValidity())return;
  const base={seed:$('epic-seed').valueAsNumber,painted:$('epic-painted').checked};
  const shot=$('epic-scene').value;
  const p=ANIME_SHOTS[shot]?{study:shot,seed:base.seed,dial:$('anime-dial').valueAsNumber,effects:$('anime-effects').checked}:$('epic-scene').value==='lantern'?{...base,study:'lantern',strength:$('lantern-strength').valueAsNumber,refined:$('lantern-refined').checked}:{...base,palette:$('epic-palette').value,depth:$('epic-depth').checked};
  busy(true);status('Rendering the study…');
  try{const data=await api('/api/epic-study',p);state.project=p;loaded(data);}catch(err){status(err.message,true);}finally{busy(false);}
}
const ANIME_SHOTS={close:['Key light','Comic print'],street:['Sun angle','Backlight, rims and shadows'],leap:['Moment','Motion marks'],city:['Camera pitch','Sun behind the city'],poster:['Head turn','Looming foe and glow'],moonposter:['Head turn','Ink shards'],views:['Head turn','Construction overlay'],pose:['Key light','Construction overlay'],swatch:['Moon or lantern','Four material rules'],materials:['Moon or lantern','Four material rules']};
function epicControls(){const shot=$('epic-scene').value,anime=!!ANIME_SHOTS[shot],lantern=shot==='lantern';$('anime-settings').hidden=!anime;$('anime-dial-name').textContent=anime?ANIME_SHOTS[shot][0]:'';$('anime-effects-name').textContent=anime?ANIME_SHOTS[shot][1]:'';$('anime-dial-read').textContent=Math.round($('anime-dial').valueAsNumber*100)+'%';$('lantern-settings').hidden=!lantern;$('standard-settings').hidden=lantern||anime;$('epic-painted').closest('label').style.display=anime?'none':'';$('lantern-gain').textContent=Math.round($('lantern-strength').valueAsNumber*100)+'%';}
$('epic-scene').addEventListener('change',epicControls);
$('lantern-strength').addEventListener('input',epicControls);
$('anime-dial').addEventListener('input',epicControls);
$('mode-epic').addEventListener('click',()=>selectTool('epic'));
$('epic-form').addEventListener('submit',e=>{e.preventDefault();generateEpic();});
$('mode-poster').addEventListener('click',()=>selectTool('poster'));
$('mode-light').addEventListener('click',()=>selectTool('light'));
$('light-form').addEventListener('submit',e=>{e.preventDefault();generateLight();});
$('light-azimuth').addEventListener('input',()=>{$('angle-read').textContent=$('light-azimuth').value+'°';});
function loadDemo(name,run=true){const preset=demos[name];$('premise').value=preset.premise;$('seed').value=preset.seed;for(const b of document.querySelectorAll('.sample'))b.classList.toggle('chosen',b.dataset.demo===name);if(run)generate();}
$('render-form').addEventListener('submit',e=>{e.preventDefault();generate();});$('variant').addEventListener('click',()=>{$('seed').value=$('seed').valueAsNumber>2147483642?0:($('seed').valueAsNumber||0)+5;generate();});
for(const b of document.querySelectorAll('.sample'))b.addEventListener('click',()=>loadDemo(b.dataset.demo));
$('premise').addEventListener('input',()=>{for(const b of document.querySelectorAll('.sample.chosen'))b.classList.remove('chosen');});
$('full-view').addEventListener('click',()=>{state.mode='full';preview();});$('phone-view').addEventListener('click',()=>{state.mode='phone';preview();});
$('color').addEventListener('input',()=>{$('color-code').textContent=$('color').value.toUpperCase();});
$('apply-edit').addEventListener('click',()=>{const fields=['opacity','offset-x','offset-y'];if(fields.some(f=>!$(f).reportValidity()))return;const options={visible:state.edits[state.role]?.visible!==false,opacity:$('opacity').valueAsNumber,x:$('offset-x').valueAsNumber,y:$('offset-y').valueAsNumber};if(state.role==='lettering')options.color=$('color').value;apply(options);});
$('reset-edit').addEventListener('click',()=>apply(defaults()));
$('header-export').addEventListener('click',()=>{if(state.tool==='scene'){$('scene-download').focus();return;}if(state.tool==='depth'){$('depth-download').focus();return;}$('exports').focus();$('exports').scrollIntoView({block:'nearest',behavior:'smooth'});if(state.id)$('download-svg').focus({preventScroll:true});});
$('toggle-inspector').addEventListener('click',()=>{$('inspector').focus();$('inspector').scrollIntoView({block:'nearest',behavior:'smooth'});});
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();(state.tool==='depth'?buildDepth:state.tool==='scene'?generateMesh:state.tool==='light'?generateLight:state.tool==='epic'?generateEpic:generate)();}});

function saveProject(){if(!state.id||!state.project||state.pending)return;const body={schema:'kosika-editor-project/1',tool:state.render.schema==='lighting-canvas/0.1'?'light':state.render.schema==='epic-canvas/0.1'?'epic':'poster',request:state.project,edits:state.edits,view:state.mode};const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(body,null,2)+'\n'],{type:'application/json'}));const name=state.render.brief.title.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')||'poster';link.download=name+'.kosika.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);status('Project saved as editable settings.');}
async function openProject(file){
  if(!file||state.pending)return;busy(true);
  try{
    if(file.size>32768)throw new Error('That project file is too large.');
    const p=JSON.parse(await file.text());
    const tool=p.tool||'poster';
    if(p?.schema!=='kosika-editor-project/1'||!['poster','light','epic'].includes(tool)||!p.request||!p.edits||Array.isArray(p.edits)||typeof p.edits!=='object'||!['full','phone'].includes(p.view))throw new Error('Not a supported Kosika project.');
    status('Opening Kosika project…');
    const raw=await api(tool==='light'?'/api/lighting':tool==='epic'?'/api/epic-study':'/api/render',p.request);
    const original=tool==='light'?describeLight(raw,p.request):raw;
    if(original.status!=='rendered')throw new Error('This project brief no longer validates.');
    const changed=Object.keys(p.edits).length?await api('/api/edit',{id:original.id,edits:p.edits}):null;
    selectTool(tool,false);
    if(tool==='light'){const a=p.request;$('light-scene').value=a.scene;$('light-azimuth').value=a.azimuth;$('angle-read').textContent=a.azimuth+'°';$('light-elevation').value=a.elevation;$('light-flat').checked=!a.lit;for(const k of ['key','fill','rim','bounce'])$('gain-'+k).value=a[k];}else if(tool==='epic'){const a=p.request;$('epic-seed').value=a.seed;$('epic-painted').checked=a.painted;$('epic-scene').value=ANIME_SHOTS[a.study]||a.study==='lantern'?a.study:'standard';if(ANIME_SHOTS[a.study]){$('anime-dial').value=a.dial;$('anime-effects').checked=a.effects;}else if(a.study==='lantern'){$('lantern-strength').value=a.strength;$('lantern-refined').checked=a.refined;}else{$('epic-palette').value=a.palette;$('epic-depth').checked=a.depth;}epicControls();}else{$('premise').value=p.request.premise;$('seed').value=p.request.seed;$('poster-flat').checked=p.request.lit===false;$('palette').value=p.request.palette||'auto';$('flat-hierarchy').checked=p.request.hierarchy===false;$('poster-no-depth').checked=p.request.depth===false;$('poster-actor').checked=p.request.articulated===true;$('poster-wind').value=p.request.wind??.45;$('poster-grain').value=p.request.grain??0;$('poster-setting').value=p.request.setting??'auto';$('poster-staging').checked=p.request.staging===true;}
    for(const b of document.querySelectorAll('.sample.chosen'))b.classList.remove('chosen');
    state.project=p.request;state.mode=p.view;loaded(original);
    if(changed){state.edits=p.edits;state.id=changed.id;state.files=changed.files;preview();selectLayer('lettering');}
    status('Project opened. Layer edits restored.');
  }catch(err){status(err.message,true);}finally{busy(false);$('open-project-file').value='';}
}
$('open-project').addEventListener('click',()=>$('open-project-file').click());
$('open-project-file').addEventListener('change',e=>openProject(e.target.files[0]));
$('save-project').addEventListener('click',saveProject);

loadDemo('salt',false);api('/api/health').then(data=>{state.engine=data.engine;$('engine').lastChild.textContent=' '+data.engine.toUpperCase()+' ENGINE';generate();}).catch(()=>{$('engine').lastChild.textContent=' OFFLINE';$('engine').classList.add('off');status('Start the local server and reload.',true);});
