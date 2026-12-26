let edgePreviewUntil=0,edgeKey='';
function setEdgeRoles(roles){
 const layer=$('agentLight'),root=document.documentElement,theme=root.dataset.theme||'classic';
 const clean=[...new Set(roles)].filter(r=>['kosi','medic','nexus'].includes(r));const key=theme+':'+clean.join(',');
 if(key===edgeKey)return;edgeKey=key;layer.dataset.role=clean[0]||'';layer.dataset.overlap=String(clean.length>1);
 if(clean.length>1){const css=getComputedStyle(root),slots={kosi:'--agent-one',medic:'--medic-tone',nexus:'--agent-two'},fallback={kosi:'#e6ad6b',medic:'#b7ece1',nexus:'#bd80ff'};
  const colors=clean.map(r=>css.getPropertyValue(slots[r]).trim()||fallback[r]);layer.style.setProperty('--multi-edge','linear-gradient(115deg,'+colors.join(',')+')');
 }else layer.style.removeProperty('--multi-edge');
}
$('previewOverlap').onclick=()=>{showRoster(false);if(!['compute','reviewing','assembling'].includes(stage))edgePreviewUntil=performance.now()+4800;};
