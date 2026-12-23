'use strict';
(()=>{
 const at=id=>document.getElementById(id), mode=at('mode'), data=at('data'), frame=at('preview'), status=at('status'), save=at('save'), go=at('render');
 let seq=0;
 function clear(){frame.hidden=true;frame.removeAttribute('src');save.hidden=true;save.removeAttribute('href');}
 async function render(){
  const rev=++seq;clear();go.disabled=true;status.textContent='Kosika is laying out the edition…';
  try{
   const content=JSON.parse(data.value);
   const r=await fetch('/api/knowledge-house',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(content)});
   const d=await r.json();if(rev!==seq)return;if(!r.ok)throw Error(d.error||'Could not render.');
   if(!/^\/out\/knowledge\/[a-f0-9]{24}$/.test(d.preview))throw Error('No edition preview returned.');
   frame.src=d.preview;frame.hidden=false;save.href=d.preview+'?download=1';save.hidden=false;
   status.textContent=`Rendered ${d.count} ${d.count===1?'topic':'topics'}.`;
  }catch(e){if(rev===seq)status.textContent=e instanceof SyntaxError?'Check that the edition is valid JSON.':e.message;}
  finally{if(rev===seq)go.disabled=false;}
 }
 async function loadSample(){
  const rev=++seq;clear();go.disabled=true;
  try{
   const r=await fetch(`/knowledge-${mode.value}.json`);if(!r.ok)throw Error('Sample could not load.');
   const next=await r.json();if(rev!==seq)return;data.value=JSON.stringify(next,null,2);void render();
  }catch(e){if(rev===seq){status.textContent=e.message;go.disabled=false;}}
 }
 function size(phone){frame.classList.toggle('phone',phone);at('phone').setAttribute('aria-pressed',phone);at('desktop').setAttribute('aria-pressed',!phone);}
 mode.onchange=()=>{if(data.dataset.dirty==='yes'&&!confirm('Replace the edited topic data with the selected sample?')){mode.value=mode.dataset.current;return;}mode.dataset.current=mode.value;data.dataset.dirty='no';void loadSample();};
 data.oninput=()=>{++seq;clear();go.disabled=false;status.textContent='Render the edited data to refresh the preview.';data.dataset.dirty='yes';};
 go.onclick=()=>void render();at('desktop').onclick=()=>size(false);at('phone').onclick=()=>size(true);mode.dataset.current=mode.value;void loadSample();
})();
