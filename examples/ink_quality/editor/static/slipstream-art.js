'use strict';
// Original city plate. Coordinates use the 960×640 composition plus 96 px overscan on every side.
const SLIP_SOURCE='slipstream-courier/1', SLIP_W=960, SLIP_H=640, SLIP_PAD=96;
const slipPal=[
 [['#ab788d','#b7828a','#bd8b91','#a67b94','#c79799'],['#d5a196','#d09999','#c89294'],'#fbc4a0','#d4a09d'],
 [['#695776','#775d7e','#8c6584','#8c6b8e','#675976'],['#a77695','#9e708a','#a87c96'],'#f7b5a3','#83607d'],
 [['#25273c','#263452','#393651','#304163','#2d304a'],['#534b67','#64506f','#464267'],'#ffe5aa','#8790b0']
];
const slipDefs=`<linearGradient id="slipSky" x2="0" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#29284e"/><stop offset=".34" stop-color="#a25a82"/><stop offset=".62" stop-color="#f4a47d"/><stop offset=".79" stop-color="#ffc995"/><stop offset="1" stop-color="#e6838e"/></linearGradient>
<radialGradient id="slipGlow"><stop stop-color="#fff4c6"/><stop offset=".39" stop-color="#ffd780" stop-opacity=".73"/><stop offset="1" stop-color="#ffd780" stop-opacity="0"/></radialGradient>
<linearGradient id="slipHaze" x2="0" y2="1"><stop stop-color="#f9b69b" stop-opacity="0"/><stop offset=".85" stop-color="#fbbca5" stop-opacity=".70"/><stop offset="1" stop-color="#f9b69b" stop-opacity="0"/></linearGradient>
<radialGradient id="slipMist"><stop stop-color="#ffd5ad" stop-opacity=".48"/><stop offset="1" stop-color="#ffbfaa" stop-opacity="0"/></radialGradient>
<linearGradient id="slipRail" x2="0" y2="1"><stop stop-color="#6b6687"/><stop offset=".56" stop-color="#45435f"/><stop offset="1" stop-color="#151930"/></linearGradient>
<linearGradient id="slipPaper" x2=".96" y2=".84"><stop stop-color="#fff3be"/><stop offset=".4" stop-color="#f5d9ae"/><stop offset="1" stop-color="#a16b93"/></linearGradient>
<linearGradient id="slipRed" x2="1" y2="1"><stop stop-color="#ffe588"/><stop offset=".12" stop-color="#ffc376"/><stop offset=".42" stop-color="#f87764"/><stop offset=".77" stop-color="#b83f69"/><stop offset="1" stop-color="#783656"/></linearGradient>
<linearGradient id="slipSuit" x2=".88" y2=".6"><stop stop-color="#52719d"/><stop offset=".29" stop-color="#2d4971"/><stop offset=".76" stop-color="#172137"/><stop offset="1" stop-color="#2a2946"/></linearGradient>
<pattern id="slipDots" width="5" height="5" patternUnits="userSpaceOnUse"><circle cx="1.4" cy="1.4" r=".9" fill="#211a36" opacity=".42"/></pattern>
<pattern id="slipGrain" width="53" height="47" patternUnits="userSpaceOnUse"><path d="M1 7h2m13 5h1m8 19h3m4-15h1m14 24h2m-39-6h3m3-13h1m30-16h1m-25 5h3m7 38h1m-23-9h1m28-8h3m18-13h1" stroke="#fff1d0" opacity=".45" stroke-width=".7"/><path d="M2 30h1m5-13h2m5 23h2m2-19h1m13-16h2m7 24h3m-15 9h1m12-33h2m4 19h2" stroke="#18192c" opacity=".52" stroke-width=".8"/></pattern>`;
const slipSvg=(body,defs='')=>`<svg xmlns="http://www.w3.org/2000/svg" width="1152" height="832" viewBox="-96 -96 1152 832"><defs>${slipDefs}${defs}</defs>${body}</svg>`;
const spPath=(d,fill,stroke='',sw=1,other='')=>`<path d="${d}" fill="${fill}" ${stroke?`stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"`:''} ${other}/>`;
const spInk=(d,c='#191a2d',w=1.5,other='')=>spPath(d,'none',c,w,other);
function slipSky(){return slipSvg(`<rect x="-96" y="-96" width="1152" height="832" fill="url(#slipSky)"/><circle cx="642" cy="259" r="269" fill="url(#slipGlow)"/><circle cx="643" cy="260" r="70" fill="#ffdca0" opacity=".60"/><circle cx="643" cy="260" r="65" fill="#ffebba" opacity=".68"/>
${spPath('M-110 120 Q45 73 218 114T586 117Q420 137 341 123T112 147T-110 155Z','#df867f','','', 'opacity=".34"')}
${spPath('M358 191q92-29 213-20t202-20l208-23 135 19q-136 24-198 25t-199 20q-120 17-361-1z','#ffcc9c','','','opacity=".54"')}
${spPath('M-109 231q156-59 222-30t227 19q-93 26-213 15t-236 31Z','#e48e8f','','','opacity=".72"')}
${spPath('M486 289q146-14 208-29t218-18l159 14q-144 1-221 17l-154 23z','#f9bc9f','','','opacity=".65"')}
${spInk('M108 177q130-14 254-11M717 208l181-26M154 258q89-9 139-8M536 238l58-7','#ffe0a7',1.6,'opacity=".51"')}
<rect x="-96" y="-96" width="1152" height="832" fill="url(#slipGrain)" opacity=".60"/>`);}
function slipTower(t){
 const {band:b,seed:s,side:d,w,h,x,y}=t,top=y-h,u=s%5,k=u===1?9:u===2?14:3,ink=b===2?'#171b32':b===1?'#775675':'#9b7387';
 const [front,side,lit,frame]=slipPal[b],a=front[s%5],z=side[(s+1)%3],xx=x+w,roof=x+d,D=Math.min(35,d*.39),YY=y-D,TT=top-D;
 let el=spPath(`M${x} ${top}l${d} -${D}h${w}l-${d} ${D}Z`,z,ink,b===2?1.5:.45)+
 spPath(`M${xx} ${top}l${d} -${D}V${YY}l-${d} ${D}Z`,z,ink,b===2?1.45:.5)+
 spPath(`M${x} ${y}V${top}h${w}V${y}Z`,a,ink,b===2?1.7:.45);
 if(u===1||u===2)el+=spPath(`M${x+w*.14} ${top}v-${k}l${d*.5} -${D*.5}h${w*.58}v${k}l-${d*.5} ${D*.5}Z`,z,ink,.65);
 if(s%8===1)el+=spInk(`M${roof+w*.45} ${TT}v-${b===2?28:13}m-3 5h6`,ink,b===2?1.3:.6);
 const rows=Math.min(31,Math.floor((h-5)/(b===2?12:b===1?8:5))),cols=Math.min(8,Math.max(2,Math.round(w/(b===2?11:b===1?8:5)))), pitch=w/(cols+.48),dy=b===2?12:b===1?8:5;
 let on='',off='',slant='';
 for(let j=0;j<rows;j++)for(let q=0;q<cols;q++){
  const X=+(x+(q+.37)*pitch).toFixed(1),Y=+(top+j*dy+dy*.73).toFixed(1),sl=+(pitch*(b===2?.54:.55)).toFixed(1);const val=(s+j*17+q*11+j*q*3)%31;
  if(val>17)on+=`M${X} ${Y}h${sl}`;else if(val>4)off+=`M${X} ${Y}h${sl}`;
 }
 for(let j=0;j<rows;j++){const Y=+(top+j*dy+dy*.73-D*.3).toFixed(1);if((s+j*13)%17>5)slant+=`M${+(xx+d*.28).toFixed(1)} ${Y}l${+(d*.46).toFixed(1)} -${+(D*.46).toFixed(1)}`;}
 el+=spInk(off,ink,b===2?3:1.5,'opacity=".69"')+spInk(on,lit,b===2?2.4:b===1?1.65:.75,`opacity="${b===2?.79:b===1?.59:.62}"`)+spInk(slant,b===2?'#d69b8e':lit,b===2?1.85:.8,'opacity=".53"');
 if(b===2){
  el+=spInk(`M${x+2} ${y}V${top+1}h${w-1}M${xx+d-1} ${TT+1}l-${d-1} ${D}`,frame,.85,'opacity=".63"');
  if(s%5===1)el+=spInk(`M${x+w*.15} ${top+15}V${y}M${x+w*.83} ${top+6}V${y}M${x+3} ${top+21}h${w-6}m-${w-6} 5h${w-6}`,frame,1.55,'opacity=".69"');
  if(s%5===3)el+=spPath(`M${x+w*.63} ${top}h${w*.21}V${y}h-${w*.21}Z`,'#8290a5','','','opacity=".24"')+spInk(`M${x+w*.69} ${top+4}V${y}`, '#ec997f',1.15,'opacity=".65"');
  if(s%8===5)el+=spPath(`M${x+4} ${top-2}v-11l6 -4h${w*.24}V${top-2}z`,z,ink,1.15)+spInk(`M${x+8} ${top-13}h${w*.27}`,lit,1.2,'opacity=".85"');
  if(s%6===0)el+=`<rect x="${x+w*.12}" y="${top+21}" width="${w*.60}" height="11" rx="1" fill="${s%2?'#61ddd6':'#ffc679'}" opacity=".82"/>${spInk(`M${x+w*.20} ${top+25}h${w*.40}m-${w*.40} 3h${w*.28}`,'#193350',1.2)}`;
 }
 return el;
}
const slipLandmark=(x,y,w,h,f,back)=>`<g>${spPath(`M${x} ${y}v-${h-20}l${w*.18} -21h${w*.74}l${w*.08} 21V${y}Z`,f,'#c1909b',.8)}${spPath(`M${x+w*.08} ${y}v-${h-29}h${w*.06}v${h-29}z M${x+w*.65} ${y}v-${h-15}h${w*.15}v${h-15}Z`,back)}${spInk(Array.from({length:12},(_,i)=>`M${x+4} ${y-15-i*(h-31)/12}h${w-9}`).join(''),back,1.75)}${spInk(`M${x+w*.48} ${y-h}v-22`,'#d7a99f',1.2)}</g>`;
function slipCity(towers,b){
 const hs=[324,402,552][b],lines=b===0?`<path d="M-104 355L343 337 558 345 651 330 1059 348V442H-104Z" fill="#b78898"/>${slipLandmark(316,350,25,151,'#af8698','#cf9c99')}${slipLandmark(769,350,39,167,'#b48a99','#d7a59d')}${slipLandmark(822,348,29,131,'#aa809c','#d5a399')}`:'';
 let scene=lines+towers.filter(x=>x.band===b).sort((x,y)=>x.y-y.y).map(slipTower).join('');
 if(b===0)scene+=`<rect x="-96" y="${hs-83}" width="1152" height="160" fill="url(#slipHaze)" opacity=".66"/><ellipse cx="376" cy="342" rx="430" ry="72" fill="url(#slipMist)" opacity=".60"/><ellipse cx="707" cy="328" rx="288" ry="62" fill="url(#slipMist)" opacity=".48"/>`;
 if(b===1)scene+=`${spPath('M-100 432Q217 408 411 386 Q532 372 647 383 L1065 415v15Q762 398 596 397T-100 462z','#bd8993','#785779',1.6)}${spInk('M-110 433Q217 408 411 386 Q532 372 647 383 L1065 415','#eeb5a3',1.9)}${spInk('M111 440v38m142-56v41m525-63v49m103-41v54','#7f6589',3.6)}<rect x="-96" y="${hs-59}" width="1152" height="121" fill="url(#slipHaze)" opacity=".38"/><ellipse cx="579" cy="421" rx="482" ry="64" fill="url(#slipMist)" opacity=".60"/>`;
 if(b===2)scene+=`${spPath('M-106 618L248 559 572 381 626 375 453 547 416 633 -106 753Z','url(#slipRail)','#211e34',3)}${spPath('M-106 640L265 570 585 384 596 383 302 594 -106 699Z','#171e35')}${spPath('M-91 695L223 619 475 452 461 473 235 647 -91 744Z','#303953')}
 ${spInk('M-91 700L227 622 477 451','#e27679',1.6,'opacity=".7"')}${spInk('M-109 617L248 558 577 381M-93 659L275 580 589 383M-75 685L291 592 601 381','#d6b393',2.5)}${spInk('M13 647l15 36m18-44 15 35m8-42 14 36m27-47 13 34m25-45 12 36m25-44 13 33m22-42 10 32m14-36 11 30m9-36 9 25m3-31 9 27m11-38 9 23m8-36 7 23m9-32 7 21m13-34 6 19m10-27 5 15m18-27 4 14m28-32 3 10m25-30 4 13m20-26 3 9','#433d5a',3.4)}
 ${spPath('M907 402l37-108 20-13 60 15 29 317-144 41-52-66z','#20263b','#19192c',2)}${spInk('M913 408l35-107 16-11 55 13M913 425l46-82 68 11M901 455l61-73 68 5M885 486l75-74 73 9M874 521l88-73 75 4M864 556l98-74 83 1M864 588l96-69 87-3','#485175',1.8)}${spInk('M951 301l10 278 67-5','#935f7e',2)}${spPath('M949 298l19-13 25 8-2 25-35 12Z','#505071','#1c243a',1.7)}${spInk('M963 304l22-9m-22 14 22-10m-22 15 22-10m-22 15 22-10','#fac493',1.55)}${spInk('M981 338l28 3m-26 19 26 3m-24 54 30 2m-29 43 30-1m-29 36h27','#e1a979',2.7)}`;
 return slipSvg(scene);
}
function slipFigure(){
 const edge='#171b30', deep='#19263f', light='#ffd58c', sea='#72e2d9', coat='url(#slipRed)', paper='url(#slipPaper)',cloth='url(#slipSuit)';
 const p=(d,c,w=3)=>spPath(d,c,edge,w),line=(d,c=edge,w=1.8)=>spInk(d,c,w);
 const mask=(d)=>spPath(d,'url(#slipDots)');let s='';
 // The trailing boot, pants and reaching arm sit behind the torso. Each pose curve is authored.
 s+=p('M284 430l12-26 33-17 18 9 3 19-13 9-19 4-15 18-27 9-12-6c-2-7 8-11 20-19Z',deep,4)+p('M270 446l27-8 16-15 27-8 7 6-17 13-16 5-13 14-25 7-14-7z',paper,2)+line('M291 431l15-3 7-11m-3-4 10 3',sea,2.6);
 s+=p('M504 326q-25-14-51 2l-48 35q-13 17-35 19l-43 13-10 17 21 13 60-9q23-5 41-19l61-28q25-20 4-43Z',cloth,4)+spPath('M480 329q-35 8-66 46-18 23-73 27l6 9 47-6 33-17 68-32Z','#56729a')+line('M479 339q-15 9-44 34l-19 16q-17 16-75 22',sea,2.5)+line('M413 389l-12-1m23 10 3-17');
 s+=p('M560 215q-16-13-39-2l-56 26-29 12-50-8-21 11 11 15 54 11c20 4 37 2 53-6l60-25q25-9 17-34Z',coat,4)+spPath('M536 225q-54 25-89 41-10 1-33-3l-36-4 3 9 50 11q23 3 52-9l55-25z','#97506c')+line('M522 218l-71 38-11 3-48-7',light,3)+p('M388 244l-27-4-15 6-18 12q-5 8 1 8l15-7 10 1-8 11q1 7 7 3l18-10 18-1z',deep,2.6)+line('M335 258l20-10 16 1',sea,1.5);
 // Silk wind tails, receding behind the body, then a back-slung mail bag.
 s+=p('M571 188q-42-19-92-9-47 10-105 3-30-4-56-21 17 25 57 41 33 14 89 2-33 22-79 27 67 9 117-19 28-10 67-4Z',coat,3)+spPath('M323 165q64 34 140 20l50-1q-51 10-70 16-65 9-120-35z','#ffe39a')+line('M386 232q62-8 105-26l49-9','#fd8c73',2);
 s+=p('M478 249l-42 35q-13 11-17 31l-6 39q-2 14 18 17l47 4 35-37-4-44z',paper,3)+p('M424 308l53 19 23-26-27-21-37 9z',coat,2.5)+spPath('M420 347l50 10 17-10-20 25-39-3z','#905578')+line('M427 348l33 8m-37-13 24 6M440 286l34-20',light,2)+p('M435 319l15 3-2 9-16-4z',deep,1.4)+line('M433 324l13 3',sea,1.3);
 // Front leg. Raised knee, then a raked shin and large near shoe show foreshortening.
 s+=p('M516 308q-27-11-48 1l-62 35q-22 12-19 33 3 13 21 23l56 38 14 33 30-5 6-31q-1-12-12-20l-45-42 66-15q38-13 28-34-14-15-35-16Z',cloth,5)
 +spPath('M394 358q29-18 88-36l37 0-9 12-52 27-27 4 28 21 24 25 14 20-2 18-13-9-28-29-48-27-12-13z','#546b98')+spPath('M391 375q33 4 52 17l24 27 19 15-8 13-18-13-58-37z','#332d54')
 +mask('M424 386l28 8 29 35 14 5-10 19-21-16-43-37z')+line('M399 363q19-13 56-23l26-11m-80 48q20 13 34 15m47 20 13 14 5 10-4 21',sea,2.2)+line('M424 356l13 8 16 3m-39 15 11-5m45 31 4-10m23 27 8-1',edge,2)+p('M477 446l25-2 8-10 5 19-3 20-29 7z',coat,3);
 s+=p('M481 468l29-14q3 18 12 24l14 13 22 15q10 8 4 19l-26 8-32-8-38-23q-6-7-2-15Z',paper,4)
 +p('M465 498q38 19 68 24l30-8 1 10q-25 16-48 11-34-10-53-24z',deep,3)+spPath('M483 471l22-9 10 18-18 14-25-9z',coat)+spPath('M525 501q14 13 33 12l-21 9-21-5z','#c77f90')+line('M499 478l14-7m-11 14 16-9m-12 16 16-9m-11 15 16-9',edge,2.4)+line('M471 500q31 18 51 23l14 3 25-9',sea,2.1)+line('M473 512l9 3m6 4 10 4m4 2 8 3','#577a9c',1.6);
 // Upwind shoulder and long leading arm. White jacket panels, harness, and ribbing.
 s+=p('M566 196q-24-1-49 23l-26 24-13 38-1 31q8 25 47 31 25 7 29-11l13-46 32-34q8-15 3-36Z',coat,4.3)
 +p('M555 203q-15 4-32 21l-24 26-13 39 3 21 25 19 19 5 16-39 25-20 18-45-13-14Z',paper,2.3)
 +spPath('M496 264l23 12 26-12 22-25 17-17 7 10-10 30-28 31-19 41-25-8-3-16-20-14z','#a97490')
 +spPath('M493 280l17 7 2 25 22 17-19 0-24-16z','#6c597e')+mask('M519 294l27-19 29-35 9 2-11 25-20 28-16 35-13-6z')+line('M499 260l21 11 24-15 26-32M502 290l8 19 18 14',light,2.6)
 +p('M550 201q-11 3-18 10l9 13q-31 41-60 63l-4 16 11 8 16-12q34-29 64-69l14-15z',deep,2.4)
 +line('M553 214q-37 63-70 82',sea,2.7)+p('M514 250l14 9-11 14-13-9z',paper,1.6)+line('M509 261l9 5 6-8',edge,1.4)+line('M533 273l18-2 8-12m-46 47 10 7 11 3');
 s+=p('M578 217q10-9 31-17l37-24 24-34 21 8q-4 25-21 45l-53 46q-15 14-32 10-17-5-7-34Z',coat,4.4)
 +spPath('M586 222q25-9 61-39l23-34 8 6-21 37-53 46-18 4z',paper)+spPath('M618 232l40-36 23-38 7-2-10 28-34 34-29 25-25 7z','#a94e73')
 +line('M587 224q21-7 56-35l17-23m8-10 17 7',light,2.4)+line('M611 215l7 12m34-39 12 7m-81 41 14 7',edge,1.9)
 +p('M667 147l9-18-1-15q0-8 4-8l6 17 8-15 7-21q5-5 7 1l-5 23 14-22q6-3 6 4l-10 21 15-12q6-2 5 5l-15 18 16-6q6 1 2 6l-24 16-14 3-7 13z',deep,3.2)
 +line('M690 129l15 3 9-8m-15-11 5 3m1 5 6-5m-34 20 11 7',sea,1.8)+spPath('M675 140l14 5 18 5-13 11-23-11z',paper,edge,1.4);
 // Profile with a visible face: nose, goggles, ear and swept-back hair.
 s+=p('M555 200l8-33 32-3 11 16-9 18-12 17-15 3z','#9c5261',3)+p('M559 195q-8 3-16 11l6 15 21 7 26-14 4-15-11-9-10 9-15 2z',coat,2.7)+line('M555 209q17 10 34-4m-36 10 7 4',light,2.1)
 +p('M560 167q-6-24 15-41 23-16 43-4 12 9 12 25l1 10 10 15-9 5-1 10-13 11-16-2-20-14-16 0z','#ec9d76',3.4)
 +spPath('M611 149l13-3 5 13 9 13-9 4-5 11-12 5-10-7 9-10z','#ffce94')+spPath('M572 162l19-12 7 12 4 21 15 13-17 1-20-15-16 0z','#b6606d')
 +p('M567 177q-13-6-21-24l-14-9 11-4-5-11 18-3-3-13 20 1 4-12 18 6 19-2 16 9 6 16-16-3-11 12-16-1-8 14-7 0-8 18Z',deep,3.5)
 +spPath('M548 139l17-7 2-9 18 2 10-13 18-1 15 8-28 4-13 12-18 2-10 9z','#3d5474')+line('M555 130l17-1 4-8 13 3 11-10 15-1m-61 26 16-5 9 2m-24 11 10-3',sea,1.3)
 +p('M580 160q-10-4-12 5-1 9 8 13l8-4', '#d9856e',2)+line('M574 166l5 1 1 5m40 11 9-2', '#672e50',1.6)
 +p('M579 153l31-11 16-1 3 11-5 11-13 2-7-11-22 7z',deep,2.3)+spPath('M609 148l15-3-1 9-4 6-7 1z',sea)+line('M610 149l11-4',light,1.6)+line('M630 172l7-1', '#ffe9a2',1.35);
 return slipSvg(s);
}
function slipForeground(){return slipSvg(`${spPath('M-101 685L121 584 210 566 238 577 216 595 -103 769Z','#151b33','#11152a',4)}${spPath('M-101 683L121 584 210 566 238 577 226 584 196 579 133 596 -101 710Z','#6c506d','#25233d',1.8)}${spInk('M-100 693L126 590 207 571m-113 67 14 47m73-88 12 34','#f1b07a',2.5)}${spPath('M861 653l106-84 62-13 40 19v167H791z','#151b33','#11152a',3)}${spInk('M861 653l106-84 62-13 40 19','#d18385',3)}${spInk('M903 640l24-40m14 12 35-42','#41587a',2)}`);}
