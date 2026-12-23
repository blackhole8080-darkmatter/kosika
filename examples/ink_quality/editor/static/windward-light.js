'use strict';
// Authored proxy volumes and receiver masks in the character card's plane. No mesh or unseen geometry is inferred.
const WIND_LIGHT_DEFAULT=Object.freeze({angle:315,soft:65,power:82});
const WIND_LIGHT_MODES=['plain','styled','copper','moon'];
const windIsPaint=kind=>kind==='copper'||kind==='moon';
const windHex=x=>typeof x==='string'&&/^#[0-9a-f]{6}$/i.test(x);
const WIND_FACE='M208 279 C216 233 252 210 304 205 C372 207 410 249 413 291 L402 330 Q397 360 378 385 C360 406 332 424 303 435 C287 442 257 422 238 402 Q211 379 206 349 C177 352 167 326 176 308 C185 293 196 299 207 306Z';
// The top edge of the cheek mask follows the fringe. A soft-light blend preserves the dark ink.
const WIND_CHEEKS='M210 328 Q221 294 251 263 Q239 287 235 295 Q284 280 323 230 Q316 254 301 277 Q342 265 356 232 Q373 251 393 267 Q403 276 405 294 L396 334 Q382 405 303 431 Q249 413 223 371Z';
const WIND_COAT='M268 468 C231 449 199 460 159 480 C124 499 106 543 118 574 C145 639 166 665 222 695 L166 908 L521 906 L543 790 Q574 651 514 555 C476 510 427 474 379 473 C347 494 328 531 307 537 C279 516 272 498 268 468Z';
const WIND_HAND='M-102 743 Q22 736 71 692 Q103 671 144 662 Q152 617 200 583 L234 561 Q246 552 255 563 Q260 574 247 587 L229 602 L252 589 L278 565 Q288 558 295 567 Q304 577 292 589 L269 613 L294 595 Q307 585 313 594 Q322 606 308 617 L279 640 L302 629 Q313 625 318 634 Q320 645 305 653 L267 671 Q250 682 221 683 Q171 751 76 816 L-100 895Z';
const WIND_HOOD='M163 329 C145 271 175 226 199 209 Q222 172 254 167 C304 128 368 149 396 173 C427 195 445 224 443 258 L425 233 Q444 274 410 316 L406 288 Q405 260 387 241 L396 271 Q368 257 356 232 Q341 264 301 277 Q320 247 323 230 Q282 282 235 295 Q247 278 251 258 Q217 297 210 323 L205 355 Q187 319 189 300Z';
const WIND_WRAP='M241 435 Q289 461 353 438 L364 428 Q380 435 385 456 Q408 460 425 486 L410 512 Q374 500 359 508 Q333 557 268 552 Q231 543 213 514 Q210 488 230 469 Q222 453 241 435Z';
const WIND_FABRIC='M-28 864 Q55 829 115 786 Q178 751 234 770 Q193 788 158 812 Q132 831 128 854 Q252 819 337 805 Q419 788 495 710 Q558 661 676 667 Q571 703 544 752 Q593 714 680 710 L735 744 L701 859 Q529 890 442 960 L-100 999Z';
const WIND_REGIONS=[
 // path, center, radii, response and rotation in the original card
 [WIND_COAT,360,667,227,294,.71,true], [WIND_WRAP,303,487,113,71,.82,true],
 [WIND_HOOD,303,253,145,106,.83,true], [WIND_CHEEKS,304,319,103,115,.92,true],
 [WIND_HAND,206,682,121,116,.63,false],
 [WIND_FABRIC,322,840,320,187,.79,false],
].map(([path,x,y,rx,ry,weight,rotated])=>({path:new Path2D(path),x,y,rx,ry,weight,rotated}));
const WIND_SHAPE={face:new Path2D(WIND_FACE),coat:new Path2D(WIND_COAT),hood:new Path2D(WIND_HOOD),hand:new Path2D(WIND_HAND),wrap:new Path2D(WIND_WRAP),cheeks:new Path2D(WIND_CHEEKS)};
let windLightCache;
const windColor=(hex,alpha)=>hex+Math.round(Math.max(0,Math.min(1,alpha))*255).toString(16).padStart(2,'0');
async function getWindLight() {
 if(windLightCache)return windLightCache;
 const d=await send('/api/windward-light',{shot:'windward'});
 if(d.shot!=='windward'||d.rays?.length!==73||d.rays.some(q=>![q.x,q.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=1.01))||d.penumbra?.length!==21||d.penumbra.some(q=>!(q.blur>=1&&q.blur<=22&&q.reach>=0&&q.reach<=50&&q.density>=0&&q.density<=1))||d.looks?.length!==2||d.looks.some((q,i)=>q.key!==WIND_LIGHT_MODES[i+2]||![q.warm,q.shade,q.ambient].every(windHex)||!(q.gain>0&&q.gain<=1)))throw Error('Kosika did not return the Windward light setup.');
 windLightCache=d;return d;
}
function windTurn(ctx){ctx.translate(326,420);ctx.rotate(-9*Math.PI/180);ctx.translate(-326,-420);}
function windRegionShade(ctx,r,ray,look,power){
 ctx.save();
 if(r===WIND_REGIONS[0]){
  ctx.clip(new Path2D('M-100 -100H740V1000H-100Z '+WIND_HAND),'evenodd');
  windTurn(ctx);ctx.clip(new Path2D('M-100 -100H740V1000H-100Z '+WIND_WRAP),'evenodd');
 }else if(r.rotated)windTurn(ctx);
 ctx.clip(r.path,'evenodd');
 // Express the projected lamp in card coordinates before mapping to the proxy ellipsoid.
 const a=r.rotated?9*Math.PI/180:0, x=ray.x*Math.cos(a)-ray.y*Math.sin(a), y=ray.x*Math.sin(a)+ray.y*Math.cos(a);
 const w=r.weight*power;
 ctx.translate(r.x,r.y);ctx.scale(r.rx,r.ry);
 const falloff=ctx.createLinearGradient(-x,-y,x,y);
 falloff.addColorStop(0,windColor(look.shade,.8*w));falloff.addColorStop(.5,windColor(look.shade,.26*w));falloff.addColorStop(.75,windColor(look.shade,.05*w));falloff.addColorStop(1,windColor(look.shade,0));
 ctx.globalCompositeOperation='multiply';ctx.fillStyle=falloff;ctx.fillRect(-3,-3,6,6);
 const glow=ctx.createRadialGradient(x*.64,y*.64,0,x*.49,y*.49,1.30);
 glow.addColorStop(0,windColor(look.warm,1.1*w));glow.addColorStop(.39,windColor(look.warm,.64*w));glow.addColorStop(.80,windColor(look.ambient,.09*w));glow.addColorStop(1,windColor(look.ambient,0));
 ctx.globalCompositeOperation='soft-light';ctx.fillStyle=glow;ctx.fillRect(-3,-3,6,6);
 ctx.restore();
}
function windCast(ctx,shape,receivers,ray,edge,look,power){
 ctx.save();
 // Each receiver has its own transform and interior cut-outs for the hand and collar.
 for(const [path,rotated,op] of receivers){
  ctx.save();
  if(rotated)windTurn(ctx);ctx.clip(path,op||'nonzero');
  if(rotated){ctx.translate(326,420);ctx.rotate(9*Math.PI/180);ctx.translate(-326,-420);}
  ctx.translate(-ray.x*edge.reach,-ray.y*edge.reach);
  ctx.fillStyle=windColor(look.shade,edge.density*power);ctx.globalCompositeOperation='multiply';ctx.filter=`blur(${edge.blur}px)`;ctx.fill(shape);ctx.restore();
 }
 ctx.restore();
}
const WIND_COAT_RECEIVER=new Path2D(WIND_COAT+' '+WIND_WRAP);
function drawWindLight(ctx,index,settings,finish){
 if(!windLightCache||!settings.power)return;
 const ray=windLightCache.rays[settings.angle/5],edge=windLightCache.penumbra[settings.soft/5],look=windLightCache.looks.find(l=>l.key===finish),power=settings.power/100*look.gain;
 if(index===0){
  // A broad ambient grade and the projected source glow leave the camera/mountain art intact.
  ctx.save();const gx=319+ray.x*178,gy=414+ray.y*235;
  ctx.globalCompositeOperation='multiply';ctx.fillStyle=windColor(look.shade,(finish==='moon'?.76:.29)*power);ctx.fillRect(-100,-100,840,1100);
  const b=ctx.createRadialGradient(gx,gy,2,gx,gy,425);b.addColorStop(0,windColor(look.warm,.57*power));b.addColorStop(.62,windColor(look.ambient,.28*power));b.addColorStop(1,windColor(look.ambient,0));ctx.globalCompositeOperation=finish==='moon'?'screen':'soft-light';ctx.fillStyle=b;ctx.fillRect(-100,-100,840,1100);ctx.restore();
 } else if(index===3){
  for(const r of WIND_REGIONS.slice(0,5))windRegionShade(ctx,r,ray,look,power);
  // Project the hand away from the lamp onto the coat. Keep the source hand out of its own shadow.
  ctx.save();ctx.beginPath();ctx.rect(-100,-100,840,1100);ctx.clip(new Path2D('M-100 -100H740V1000H-100Z '+WIND_HAND),'evenodd');
  windCast(ctx,WIND_SHAPE.hand,[[WIND_COAT_RECEIVER,true,'evenodd']],ray,edge,look,power);ctx.restore();
  // Project the rim/fringe onto the cheek receiver.
  ctx.save();windTurn(ctx);ctx.clip(WIND_SHAPE.face);const a=9*Math.PI/180;
  windCast(ctx,WIND_SHAPE.hood,[[WIND_SHAPE.cheeks,false,'evenodd']],{x:ray.x*Math.cos(a)-ray.y*Math.sin(a),y:ray.x*Math.sin(a)+ray.y*Math.cos(a)},{...edge,reach:edge.reach*.53,blur:edge.blur*.61,density:edge.density*.63},look,power);ctx.restore();
 }else if(index===4){
  windRegionShade(ctx,WIND_REGIONS[5],ray,look,power);
 }
}
