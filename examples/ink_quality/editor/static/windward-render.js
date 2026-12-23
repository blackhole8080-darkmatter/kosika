'use strict';
const WINDWARD_SOURCE='windward-poster/1', WW=640, WH=900, WP=100;
async function windwardScene(data,key='windward') {
 const validCard=c=>c&&Number.isFinite(c.x)&&Math.abs(c.x)<=60&&Number.isFinite(c.y)&&Math.abs(c.y)<=40&&Number.isFinite(c.scale)&&c.scale>.75&&c.scale<1.25;
 if(data.shot!==key||data.frames?.length!==40||data.frames.some((f,i)=>f.index!==i||f.cards?.length!==5||!f.cards.every(validCard))||data.specks?.length!==420||data.specks.some(p=>![p.x,p.y,p.r,p.alpha].every(Number.isFinite)||p.r<0||p.r>4||p.alpha<0||p.alpha>1))throw Error('Kosika did not return the Windward depth and ink plan.');
 async function decode(mode){const art=key==='ember'?emberArt(mode):windwardArt(mode==='styled');return Promise.all(art.map(async svg=>{
  const url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));const image=new Image();
  try {image.src=url;await image.decode();return image;} finally {URL.revokeObjectURL(url);}
 }));}
 const [styled,plain,sketch]=await Promise.all([decode('styled'),decode('plain'),key==='ember'?decode('sketch'):null]);
 return {frames:data.frames,specks:data.specks,styled,plain,sketch};
}
function drawWindward(depth,finish,light,source=WINDWARD_SOURCE){
 const art=geometryCache.get(source);if(!art)return false;
 const cards=art.frames[depth]?.cards;if(!cards)return false;
 const canvas=$('depth-cards');if(canvas.width!==WW||canvas.height!==WH){canvas.width=WW;canvas.height=WH;}
 const ctx=canvas.getContext('2d');ctx.fillStyle='#0e1728';ctx.fillRect(0,0,WW,WH);
 for(const [i,c] of cards.entries()){
  const x=WW/2+c.x-(WW/2+WP)*c.scale,y=WH/2+c.y-(WH/2+WP)*c.scale;
  ctx.drawImage(art[finish==='plain'||finish==='sketch'?finish:'styled'][i],x,y,(WW+WP*2)*c.scale,(WH+WP*2)*c.scale);
  if(windIsPaint(finish)&&(i===0||i===3||i===4)){
   ctx.save();ctx.translate(x+WP*c.scale,y+WP*c.scale);ctx.scale(c.scale,c.scale);
   (source===EMBER_SOURCE?drawEmberLight:drawWindLight)(ctx,i,light,finish);ctx.restore();
  }
 }
 if(source===EMBER_SOURCE){
  if(finish!=='sketch'&&finish!=='plain'){
   const drift=cards[4];for(const p of art.specks){
    ctx.globalAlpha=p.alpha*.75;ctx.fillStyle=p.r>1.35?'#ffce79':'#df7345';
    ctx.beginPath();ctx.ellipse(p.x+drift.x*.82,p.y+drift.y*.78,p.r*.75,p.r*1.39,.42,0,Math.PI*2);ctx.fill();
   }ctx.globalAlpha=1;
  }
  drawEmberTitle(ctx,finish==='sketch');return true;
 }
 if(finish==='styled'){
  // Kosika's deterministic specks are applied as an ink-on-paper pass, not world-space snow.
  for(const p of art.specks){ctx.globalAlpha=p.alpha;ctx.fillStyle=p.r>.9?'#f5a273':'#ede2b0';ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,2*Math.PI);ctx.fill();}
  ctx.globalAlpha=1;
 }
 // The hand-lettered layout stays locked to the frame. It isn't part of any depth card.
 ctx.fillStyle='#fff0be';ctx.font='600 14px sans-serif';ctx.letterSpacing='4px';ctx.fillText('THE LAST CROSSING',32,58);
 ctx.font='bold 78px Georgia, serif';ctx.letterSpacing='2px';ctx.fillStyle='#24192c';ctx.fillText('WINDWARD',28,861);
 ctx.fillStyle='#ffe5a9';ctx.fillText('WINDWARD',25,855);
 ctx.letterSpacing='3px';ctx.font='600 11px sans-serif';ctx.fillStyle='#ffe8be';ctx.fillText('KOSIKA SOFTWARE   /   DEPTH POSTER STUDY',31,878);
 ctx.letterSpacing='0px';
 return true;
}

function drawEmberTitle(ctx,sketch){
 ctx.save();
 const d=sketch?'#4f3e37':'#ffe6b6';
 ctx.fillStyle=d;ctx.font='600 11px sans-serif';ctx.letterSpacing='4px';ctx.fillText('THE KEEPER OF THE LAST CITY',27,57);
 ctx.letterSpacing='1.5px';ctx.font='bold 73px Georgia, serif';
 if(!sketch){ctx.fillStyle='#2a192b';ctx.fillText('EMBER GATE',28,855);}
 ctx.fillStyle=d;ctx.fillText('EMBER GATE',25,849);
 ctx.letterSpacing='3px';ctx.font='600 10px sans-serif';ctx.fillText('KOSIKA SOFTWARE  /  EPIC FANTASY STUDY',29,873);
 ctx.restore();
}
