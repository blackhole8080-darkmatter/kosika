'use strict';
const TRAM_SOURCE='after-the-last-tram/1';
const tramDefs=`<linearGradient id="tramSky" x2="0" y2="1"><stop stop-color="#111326"/><stop offset=".37" stop-color="#303350"/><stop offset=".72" stop-color="#3d5269"/><stop offset="1" stop-color="#21354a"/></linearGradient>
<radialGradient id="tramFog"><stop stop-color="#9cdfd7" stop-opacity=".72"/><stop offset=".62" stop-color="#659aac" stop-opacity=".32"/><stop offset="1" stop-color="#6d9bad" stop-opacity="0"/></radialGradient>
<radialGradient id="tramBloom"><stop stop-color="#f579b5" stop-opacity=".64"/><stop offset="1" stop-color="#984b8b" stop-opacity="0"/></radialGradient>
<radialGradient id="tramGold"><stop stop-color="#ffc681" stop-opacity=".71"/><stop offset="1" stop-color="#f7a66f" stop-opacity="0"/></radialGradient>
<linearGradient id="tramWet" x2="0" y2="1"><stop stop-color="#34455e"/><stop offset=".43" stop-color="#354363"/><stop offset=".76" stop-color="#242c46"/><stop offset="1" stop-color="#131827"/></linearGradient>
<linearGradient id="tramGlass" x2="0.9" y2="1"><stop stop-color="#285d6b"/><stop offset=".37" stop-color="#203e57"/><stop offset=".93" stop-color="#121c34"/></linearGradient>
<linearGradient id="tramCoat" x2="0.95" y2=".76"><stop stop-color="#ffd695"/><stop offset=".36" stop-color="#f2a064"/><stop offset=".64" stop-color="#bf685e"/><stop offset="1" stop-color="#613853"/></linearGradient>
<linearGradient id="tramFace" x2="0.84" y2=".6"><stop stop-color="#f9c298"/><stop offset=".6" stop-color="#ba7e7d"/><stop offset="1" stop-color="#7d526d"/></linearGradient>
<linearGradient id="tramKnee" x2=".86" y2=".8"><stop stop-color="#516a86"/><stop offset=".48" stop-color="#2e3e5a"/><stop offset="1" stop-color="#1a2137"/></linearGradient>`;
const tramSvg=(s)=>slipSvg(s,tramDefs);
const tp=spPath,tl=spInk;
const tramGlow=(id,x,y,rx,ry,a=1)=>`<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="url(#${id})" opacity="${a}"/>`;
function tramSky(){return tramSvg(`<rect x="-96" y="-96" width="1152" height="832" fill="url(#tramSky)"/>
 ${tramGlow('tramFog',320,340,486,193,.74)}${tramGlow('tramBloom',822,180,208,228,.55)}${tramGlow('tramGold',155,271,161,96,.15)}
 ${tp('M-102 77Q148 18 308 71Q392 96 549 79T1069 102v97q-184-56-366-33-193 20-330 8-232-63-475 9Z','#171d34','','','opacity=".44"')}
 ${tp('M-99 248q161-51 334-22 86 14 233-10 230-60 612 24-216-24-414-5-208 24-348 20-180-28-417 27Z','#738495','','','opacity=".18"')}
 ${tl('M-40 190q123-22 217-10m28 0 49 7M552 130q152-29 294-20M683 251q134-11 220 0','#a2bbc9',1.4,'opacity=".29"')}
 <rect x="-96" y="-96" width="1152" height="832" fill="url(#slipGrain)" opacity=".62"/>`);}
function tramDistant(towers,band){
 const color=band===0?['#4a6375','#506979','#496779','#587385']:['#25394c','#2a4358','#2e4c61','#365467'];
 const edge=band===0?'#637e8b':'#46647b',lit=band===0?'#afd0c8':'#81cfcf', pieces=[];
 for(const {x,y,w,h,side:d,seed:s} of towers.filter(t=>t.band===band).sort((a,b)=>a.y-b.y)){
  const top=y-h,z=d*.42,b=x+w,variant=s%6;
  let mass=variant===1?`M${x} ${y}V${top+16}h${w*.14}v-16h${w*.56}v16h${w*.30}V${y}Z`:
    variant===2?`M${x} ${y}V${top+15}q${w/2} -23 ${w} 0V${y}Z`:
    variant===3?`M${x} ${y}V${top+21}h${w*.38}v-21h${w*.62}V${y}Z`:
    variant===4?`M${x} ${y}V${top+14}l${w*.35} -14h${w*.65}V${y}Z`:`M${x} ${y}V${top}h${w}V${y}Z`;
  pieces.push(tp(`M${b} ${top+(variant===2?15:0)}l${d} -${z}V${y-z}l-${d} ${z}Z`,color[(s+3)%4],edge,.56)+tp(mass,color[s%4],edge,.58));
  if(s%6===0)pieces.push(tl(`M${x+w*.57} ${top}v-${17+s%20}m-4 7h8`,edge,band===0?.7:1.15));
  let panes='',warm='',vents='';const step=band===0?7:11,rows=Math.floor((h-22)/step),cols=w<31?3:w<46?4:6;
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){
   const X=x+4+c*(w-6)/cols,Y=top+19+r*step, seg=`M${X.toFixed(1)} ${Y.toFixed(1)}h${Math.max(1.5,(w-8)/cols*.52).toFixed(1)}`,value=(s+r*17+c*23+r*c*9)%47;
   if(value>35)panes+=seg;else if(value<5)warm+=seg;else if(value>11&&value<24)vents+=seg;
  }
  pieces.push(tl(vents,'#263a52',band===0?.9:1.6,'opacity=".44"')+tl(panes,lit,band===0?.9:1.6,'opacity=".64"')+tl(warm,'#f0c598',band===0?1:1.8,'opacity=".68"'));
  if(band===1&&variant===4)pieces.push(tl(`M${x+5} ${top+31}v${h-37}M${b-5} ${top+15}v${h-18}`,edge,1.12));
  if(band===1&&variant===2)pieces.push(tl(`M${x+7} ${top+13}Q${x+w/2} ${top-2} ${b-7} ${top+13}`, '#80ccd2',1.5,'opacity=".69"'));
 }
 return tramSvg(pieces.join('')+tramGlow('tramFog',330,348+band*72,496,105,band===0?.83:.52)+tramGlow('tramBloom',857,348+band*72,263,88,.29));
}
function tramTerminal(motion=false){
 let s='';const l='#b7dbcd',d='#152235',cold='#344b62';
 // Canal below the roofs, reflection streaks, and a three-span station with a clock tower.
 s+=tp('M-100 456l531-104 113 5-181 70-189 66-274 50z','#294557',d,1.5);
 for(let i=0;i<37;i++){const x=(i*43)%480-26,y=388+(i*29)%89;if(x>375-(y-387)*2.08)continue;s+=tl(`M${x} ${y}l${18+(i*13)%52} -${2+i%4}`,['#a6c5b5','#7e9ab0','#db958a','#a36891'][i%4],.6+i%3*.33,'opacity=".37"');}
 s+=tp('M-95 461L233 374 327 353 490 355l35 31-312 74-308 50Z','#22384b',d,2.4)
 +tp('M-98 467l385-91 95-19 101 2 20 14-165 43-224 59-212 38Z','url(#tramGlass)',d,2.5)
 +tp('M-95 473l297-77 146-31 39-6-43 17L21 471l-116 34z','#496674','','', 'opacity=".62"');
 for(const [a,b,h] of [[-65,453,45],[16,428,39],[93,413,33],[161,397,28],[221,384,24],[273,374,20],[319,364,16],[360,358,12]]){
  s+=tp(`M${a} ${b+30}v-31q12 -${h} 41 -${h/2}v30Z`,'#367485',d,1.8)+tl(`M${a+1} ${b}q12 -${h} 40 -${h/2}m-26 8v23m13-24v18`,l,1.25,'opacity=".65"');
 }
 s+=tl('M-95 473l278-75 164-33 43-7 91 1M-91 516l548-126', '#c4dec5',2.65)+tl('M-95 479l412-99 65-15 99-2','#79bdc2',1.35);
 // A short tram recedes into the curve, with warm windows framed by the midnight blue station.
 s+=tramGlow('tramGold',355,381,106,43,motion?.10:.38)+tp('M288 395l13-20 105-20 64-1 25 13-14 13-73 10-117 25z','#345765',d,1.9)+tp('M300 377l105-20 62-1 25 13-20 3-62 0-116 24z','#c29580',d,1.4)+tp('M299 386l105-21 61-3 15 7-12 5-59 1-114 24z','#182a3e',d,1.35)+tp('M289 396l12-9 17-4-3 23-20 9-8-6z','#677d80',d,1.55)+tl('M294 405l8-2m-6 6 8-2m14-20 12-3m6-1 11-3m7-2 11-2m7-2 12-2m8-2 10-2m8-1 14-1m7 0 11-1m6 0 11 0',motion?'#9c796b':'#ffe4a1',3.0)+tl('M312 407l96-21 68-9','#d77994',1.55,'opacity=".84"');
 s+=tp('M158 418V250l17-12h46l12 14v145l-22 21z',cold,d,2.8)+tp('M158 254l14-27 17-10 16 2 17 11 11 23z','#2a4057',d,2.2)+tp('M177 225l7-19 9-23 9 23 8 21z','#344f63',d,2)+tl('M193 184v-25m-6 10h12','#8aa8aa',1.15)+tp('M217 254l16-3v148l-16 20z','#213344',d,1.5);
 s+=tramGlow('tramGold',191,269,60,54,.67)+`<circle cx="191" cy="269" r="18" fill="#152837" stroke="#ffdb9b" stroke-width="2"/><circle cx="191" cy="269" r="13" fill="#ffcc8a" opacity=".20"/>`+tl('M191 255v3m0 22v3m-14-14h3m22 0h3m-14 0v-8m0 8 7 5','#fff4b2',1.5)+tl('M170 293v114m11-104v93m22-100v94m6-96v95','#9ebbac',1.4,'opacity=".53"')+tp('M171 383v-18q4-8 11 0v15m14-3v-22q6-11 12 0v20','#d09b83',d,1.4);
 s+=tp('M-96 561l200-69 338-78 101-45 37 17-134 78-361 107-181 83Z','url(#tramWet)',d,3)+tl('M-96 556l203-70 333-75 104-44M-80 582l206-79 319-84 94-43M28 599l111-69 324-92 87-47',l,1.7,'opacity=".74"');
 s+=tp('M975 649L733 638 709 592 712 536 765 450 785 390 822 369l235 35v320z','#1e2c42',d,3)+tp('M783 393l39-26 226 33v16l-227-16-58 61z','#556380',d,2)+tp('M821 400l229 15v264l-112 17-55-90-120-144Z','url(#tramGlass)',d,2.2)+tl('M816 412l229 19m-252 12 251 24m-269-3 270 31m-246-3 245 36m-219 1 221 47m-200 4 201 47','#557795',1.7);
 s+=tramGlow('tramBloom',875,460,151,147,motion?.19:.88)+tp('M823 427l68 8-1 46-67-9z','#47334f',motion?'#9b567b':'#e467ac',2)+`<text x="827" y="458" transform="rotate(6 827 458)" font-family="monospace" font-size="16" font-weight="bold" letter-spacing="2" fill="${motion?'#ac788f':'#ffd8ed'}">TRAM</text>`+tl('M828 464l53 6','#f496cf',1,'opacity=".74"')+tl('M893 446l29 3m-27 6 18 2','#ed7bb9',1.3,'opacity=".72"');
 // Wet platform carries the walking figure's weight. Broken reflections are painted, not ray traced.
 s+=tp('M118 695L415 505 558 477 796 466 929 519 1090 679V744H118Z','url(#tramWet)',d,3)+tp('M128 704L424 518 573 491 800 483 920 536 1068 690 1080 738H128Z','#252f45');
 s+=tp('M374 654l60-116 93-23 48-19 82 8-38 26-68 17-46 30-18 48z','#546779','','','opacity=".56"')+tp('M518 663l13-41 42-29 23-39 36-25 46-13 13 22-35 36-39 11-9 44z','#835c72','','','opacity=".51"')+tp('M698 626l17-55 38-28-7-16 103-12 90 49 40 61-115-21-49 24z','#8d5778','','','opacity=".39"');
 const water=['#85cbd4','#d891a7','#d9a481','#8095bb'];
 for(let i=0;i<127;i++){
  const y=511+(i*31)%201,x=405+(i*137)%614-(y-511)*1.02;if(x<420-(y-512)*1.1||x>923+(y-512)*.54)continue;
  s+=tl(`M${x.toFixed(1)} ${y}l${7+(i*17)%71} -${(i*7)%5}`,water[i%4],.55+(i%5)*.29,`opacity="${.24+(i%6)*.063}"`);
 }
 s+=tl('M118 696L415 505 558 477 796 466 929 519 1090 679M222 696l234-160 106-33 237-23 115 50', '#8095a9',2.1)+tl('M530 580q16-8 57-9m-75 12 58-4m86-17 62-6m87-17 45 3m-28 13 91 12', '#fad3af',1.5,'opacity=".69"');
 return tramSvg(s);
}
function tramTraveler(){
 const d='#142036',coat='url(#tramCoat)',pants='url(#tramKnee)',bone='#e9b18c',cold='#8acbce',hot='#ffd38d';
 const p=(v,f,w=2.6)=>tp(v,f,d,w),ink=(v,c=d,w=1.45,a='')=>tl(v,c,w,a),pattern=(v)=>tp(v,'url(#slipDots)');let s='';
 // Rear walking leg carries almost no weight: a straighter knee and smaller lifted heel.
 s+=p('M606 333q20-15 41 1l42 58q12 12 17 33l18 54 12 11-9 24-25-7-12-14-20-54q-4-13-22-27l-55-46z',pants,3.5)
 +tp('M630 354q20 18 37 57l12 14 20 62 12 6-10 9-12-12-22-55-24-26-41-41Z','#425773')
 +ink('M647 375q18 29 23 47l8 6m-1 11 13 32 8 22m-7-58 10 17',cold,1.5,'opacity=".76"')+ink('M664 420l10-3 13 5m-14 6 13-1 11 6m-9 37 6-9')
 +p('M704 490l23-6 15 13 25 8q8 4 3 11l-30 11-25-3-15-11z','#253348',3.3)+p('M700 510q24 8 36 8l34-9v9l-29 13-27-3-15-12z','#121f30',2.3)+ink('M710 507l18 3 18-6m-18-6 8-2m-3 8 10-4',cold,1.5);
 // Lead leg and boot. Heel and sole are built around the pronounced ankle bend.
 s+=p('M577 329q17-12 42 11 11 14 1 38l-28 47q-8 14-13 31l-22 72-14 16-28-12 1-22 21-77q8-31 20-53z',pants,4)
 +tp('M586 350q14 3 23 15l-22 53-13 17-19 63-18 34-12-7 14-51 9-44 17-45z','#647490')
 +tp('M542 439l15 6 19-13-3 17-13 16-16 11-12 26zm-9 76 14-19-6 29-13 8z','#283c59')
 +pattern('M551 437l23-13 4 8-14 29-15 21-11 15z')+ink('M607 370q-17 35-22 55-18 22-28 62l-12 28',cold,1.8,'opacity=".85"')
 +ink('M545 438q5 7 15 6m-13 7 12-2 9-6m-30 32 7-7m-21 44 8-11m18 20 5-9')
 +p('M519 510l22 3 15 10-7 17-9 7-8 17-25 10-35-1q-15-4-11-13 1-4 9-7l28-12z','#1c2a40',3.6)
 +p('M463 563q20 3 35 0l28-8 18-16-4 11-7 13-25 12-35 3-12-6z','#152338',2.35)
 +tp('M501 540l18-21 15 1 14 8-16 10-15 4-13 10-33 8z','#486279')+ink('M472 560l24-5 17-13 18-5m-27 1 18 4m-13-10 21 3m-15-12 21 6',cold,1.7)+ink('M470 570l31-1 28-11',hot,1.2,'opacity=".76"');
 // Raised elbow first, then sleeve roll. The hand shades the brow rather than striking a pose.
 s+=p('M587 208q-25-15-52-2l-44 16-2-27 11-31-23-9-16 34-10 39q-5 24 10 35 13 7 32 0l63-23q28-9 31-32Z',coat,3.6)
 +tp('M475 161l-13 30-9 35 4 20q8 12 24 12l40-16 30-23-47 12-29 12-9-12 10-34 9-28z','#925463')+tp('M476 174l-9 27-8 22 1 14 13 4 14-4-1-16 6-25 6-28z','#efa16c')
 +ink('M477 169l-9 26-9 34 4 13m25-24 18-5m-22 32 21-10 26-10',hot,2)+ink('M457 221l8 7 12-2m-16 8 8 4m28 10 11-12m21 4 16-13')
 +p('M477 155l4-16 9-14 18-17q5-4 8 0 2 5-2 9l-12 13 15-7 24 1q6 2 3 6l-17 3-9 7-19 6-2 19z','url(#tramFace)',2.6)
 +tp('M481 147l10-17 15-16 5-2-11 17-1 10 16-5 11-4 13-1-13 7-12 8-16 5-3 11z','#be777d')+ink('M485 145l10-15m9 7 11-6 12-2m-31 20 13-6',hot,1.25)
 +p('M475 150l22 7 6 6-7 12-24-8z','#655065',2.25)+ink('M476 156l23 9m-23-2 15 6',bone,1.2);
 // The open raincoat. The inner edge and larger folds stay distinct from the silhouette.
 s+=p('M575 189q17-12 41 1l30 24 23 41 1 54-10 54 21 73q7 21 7 40l-44 17-34-26-19-74-16 41-17 30-41 4-43-9 26-37 26-51 16-62 1-56-1-28q-1-27 33-46Z',coat,4)
 +p('M582 203l-20 28 5 38-11 44 3 42 27 16 31-1 24-21 8-49-17-66-28-24z','#28384e',2.7)
 +tp('M571 241l14 14 26 5 16-15 12 32-16 42-25 26-32-1-8-18z','#40536d')+ink('M565 295l17 6 19-1 23-14m-61 26 16 10 13 1m-29 11 10 10 21 5', '#6b8291',1.5)
 +tp('M621 247l10 41-9 48-21 37 8 31 9 24 21 53 9 11 33-16-4-30-22-76 16-60-7-41-20-35z','#a66269')
 +tp('M572 260l-7 64-11 41-21 53-19 39 17 5 16-34 20-44 18-43-4-34z','#8a505e')
 +tp('M554 345l15-21 10 22-11 24-19 36-16 33-26 26-26-6 28-37 24-46z','#e69967')
 +tp('M605 340l16 28-9 31 19 58 14 23 12-2-17-53-3-21 11-31-3-29-16-10z','#e39a72')
 +tp('M646 361l-7 41 8 34 13 32 25 7-3-28-21-73 3-18z','#6e4862')
 +pattern('M669 432l13 42-34 15-17-28 14 13 15-3z')+pattern('M537 423l-6 24-15 18-24-3 8-10z')
 +ink('M566 222q-7 21-1 48l-12 47-10 39-20 44-30 47m138-204 12 31 4 24-2 38-12 26q-7 23 4 44l14 42 14 27',hot,2.15,'opacity=".85"')
 +ink('M554 326l16 10m-24 40q12-5 21-26m-26 47q7-6 16-22m-31 61 15-19m-11 37 19-29m68-51 15-13m-9 35 9 18m-4 11 9 10m16 30 17-1m-15 9 20-2', '#533a55',1.55)
 +ink('M526 401l-11 22-25 34 31 6 28-3m87-8 12 26 28-7',cold,1.45,'opacity=".67"');
 // Collar and the short, asymmetric wind hood. Lapels have contrasting stitch edges.
 s+=p('M555 194l10-21 34-5 22 16 14 18 12 15-13 14-25-8-24-20-11 20-14 16-10-11z',coat,2.9)
 +tp('M565 188l20-9 27 0 12 18-18 7-13-9-17 6-24 28z','#f19567')+ink('M554 226l12-21 12-14 21-4m10 11 17 4 13 15',hot,1.9)
 +p('M589 213l22 25 20-6-6 30-23-3-18-21z','#384958',2)+ink('M589 223l16 16 18-3m-18 12 18-3','#99c9bd',1.35);
 // Carrying arm, elbow gusset, visible hand at the handle, and an old hard-sided tool bag.
 s+=p('M639 217q17-3 28 16l17 45 3 29 13 29-19 19-23-29-11-40-16-29q-8-22 8-40Z',coat,3.5)
 +tp('M650 228l18 29 8 26 4 30 15 30-17-6-15-28-7-24-11-24z','#9b5864')+tp('M636 232l10-8 13 16 10 35 7 32-8 10-14-22-7-35z','#e99b6e')
 +ink('M645 233q18 27 23 56l5 19 15 21',hot,1.9)+ink('M651 266l10 9m11 19 9-7m-15 18 10-3m-5 11 9 1m-2 11 9 1')
 +p('M677 338l18-9 8 12-15 14-8 1z','#695165',2)+ink('M682 343l17-9',bone,1.35)
 +p('M690 350l10-8 9 4 8 13-3 15-5-1-3-13-5 9-6 1-4-6z','url(#tramFace)',2.15)
 +ink('M703 350l6 10-2 8m4-13 4 6',bone,1.2)+p('M677 400l4-29 18-12 23 7 5 22-7 4-6-21-14-4-12 9-3 22z','#213344',2.2)
 +p('M671 384l-10 14-1 59 59 38 68-30-1-61-26-12-57-18z','#2a4956',3.8)
 +p('M661 399l57 23 68-18-26-11-61-17z','#65938f',2.4)+p('M718 423l68-17 1 60-69 29z','#213744',2.6)
 +tp('M667 411l47 20v52l-47-29z','#487078')+p('M679 402l17 7v61l-17-10zm46 20 13-2 1 64-14 7z','#9c695e',1.9)
 +p('M687 421l12 5v11l-12-5z','#ffd08d',1.55)+p('M725 443l13-4v12l-13 6z','#ffd08d',1.55)
 +ink('M667 405l47 21m-47 24 47 30m29-59 37-10m-33 58 31-12',cold,1.65)+ink('M676 444l27 14m58 4 18-7','#6da3a4',1.4);
 // Warm three-quarter planes and subdued eyes. Small creases carry the expression.
 s+=p('M554 135q10-20 34-14l21 12 8 24-6 27-15 19-15-2-18-12-8-15-9-5 7-12z','url(#tramFace)',3.3)
 +tp('M555 158l11-5 13 4-5 15 11 7 10 13-9 9-16-8-10-10-4-10-8-4z','#eaa58e')
 +tp('M592 152l18 1 3 14-10 20-7 12-10 1 2-13 9-13z','#ac7180')
 +ink('M565 154q4-3 11-2m-12 9 7 1m9-6q7-5 15 0m-11 5 8 1m-26 11 5 2m-3 9q5 3 11 2m4 6 7 1', '#614558',1.38)
 +tp('M567 159l4 .35-.7 3-2.9-.5zM586 160l3.9 .6-1 3.3-3.3-.6Z','#203144')
 +ink('M576 156l-5 11 3 3m-14 3 2 5',bone,1.25)+ink('M567 181l9-1', '#6e4259',1.65)
 +p('M551 155l-4-8 8-8-5-6 14-8-2-8 18-4 10-7 19 10 14 1 8 18-2 18-14 22-9 3 1-15-5 1-4-15-9-10-7 7-6-3-10 6-5 8z','#1c2d40',3)
 +tp('M553 146l9-12 13-6 7 1 10-12 16 6 13 1 5 10-19-2-12-4-8 12-9-4-9 9z','#456478')
 +ink('M558 139l13-8h8l13-11 16 4m-46 20 7-6 8-2m24 16 6 9m6 11 13-24',cold,1.32,'opacity=".86"')
 +p('M602 164q6-8 11-3 3 6-3 13l-7 4','#ba7f82',1.75)+ink('M605 167l4-3-1 6',bone,1.3);
 return tramSvg(s);
}
function tramForeground(){
 let s='';const d='#111b2b';
 // Two roof silhouettes frame the lower corners; railings lead into the same station vanishing area.
 s+=tp('M-105 504l102-78 30 5 6 28-84 76 186 18 38 22-204 86-76-34z','#101a2b',d,3)
 +tp('M-105 505l107-82 26 5 4 9-23 1-97 82-17 6z','#5b798b',d,1.4)
 +tp('M-77 570l216-22 36 26-34 24-204 64-43-7z','#1b293b',d,2.25)+tl('M-101 594l231-45 38 22-202 70','#667e92',2.6)
 +tl('M-80 570l215-21m-225 72 228-60 19 10-189 56','#7bdfdb',1.45,'opacity=".80"')
 +tp('M-63 535l58-91 86 22 9 83-107 33z','#25384f',d,2.3)+tp('M-5 446l87 20 9 17-88-11-42 63-17 1z','#4c6178',d,2)
 +tl('M15 475l11 76m7-76 11 70m7-71 11 65m7-62 11 59','#3e5972',2)
 +tp('M792 696l71-79 99-28 92 20 20 46v94H787Z','#141d31',d,4)
 +tp('M796 697l73-69 93-32 92 24v18l-91-26-77 22-65 64z','#5d5e79',d,2.15)+tl('M816 681l54-56 93-31 90 20m-141 19 8 16m18-24 8 18m21-24 7 18m21-14 7 18','#d599a8',1.6)
 +tp('M935 627l-1-107 13-11 15 4 3 106-4 13z','#1c2c40',d,2.5)+tl('M940 620l1-96 9-6','#a67897',2.25)
 +tp('M985 657l-84-22-61 16-39 51 2 28 192-18z','#101a2c',d,2.5)+tl('M804 703l41-51 57-16 84 21','#7897a5',2.45);
 return tramSvg(s);
}

// Light shapes belong to the station card. Their timing and opacity arrive separately from Kosika.
const TRAM_NEON_ASSETS=[
 {key:'sign',crop:[691,312,369,370],art:()=>{
  const rim='M823 427l68 8-1 46-67-9z',under='M828 464l53 6M893 446l29 3m-27 6 18 2';
  return tramGlow('tramBloom',862,458,157,115,1)+tramGlow('tramBloom',855,528,119,92,.62)
   +tp(rim,'#7d345d','#fa58b1',6,'opacity=".47"')+tp(rim,'none','#ff8acb',2.35)
   +`<text x="827" y="458" transform="rotate(6 827 458)" font-family="monospace" font-size="16" font-weight="bold" letter-spacing="2" fill="#fff0f8">TRAM</text>`
   +tl(under,'#ff8cd0',2.2)+tl('M792 509l50-3m-45 13 89 2m-106 15 57-1m-87 14 68 2m-43 13 96 4m-63 8 69 2m-81 15 46-2m-109 23 87-5m32-3 65 2','#f877bd',2,'opacity=".49"')
   +tl('M801 529l31 1m14 10 69 4m-133 34 36-2m41 16 28-2','#ffafda',1.05,'opacity=".78"');
 }},
 {key:'tube',crop:[-96,277,673,310],art:()=>{
  const rails='M-66 455l107-30m14-4 92-24m92-24 127-24m24-6 86-3';
  return tramGlow('tramFog',139,422,237,91,.82)+tramGlow('tramFog',358,364,145,58,.65)
   +tl(rails,'#3bdfd3',10,'opacity=".20"')+tl(rails,'#69f7e5',4.4,'opacity=".70"')+tl(rails,'#c8fff4',1.6)
   +tl('M-54 482l51-12m16-11 54-12m30-3 56-15m84-12 46-10m-126 64 101-25m-86 48 86-21m-209 61 53-12m148-33 175-44','#73e8e4',1.7,'opacity=".41"');
 }},
 {key:'carriage',crop:[230,326,320,172],art:()=>{
  const lamps='M294 405l8-2m-6 6 8-2m14-20 12-3m6-1 11-3m7-2 11-2m7-2 12-2m8-2 10-2m8-1 14-1m7 0 11-1m6 0 11 0';
  return tramGlow('tramGold',388,386,141,54,.9)+tramGlow('tramGold',301,407,59,37,.76)+tl(lamps,'#ffa55c',7.2,'opacity=".63"')+tl(lamps,'#fff5bb',3.2)
   +tl('M314 421l54-12m14-2 55-9m-144 43 52-12m49-6 68-12m-252 72 56-20m4-7 53-12','#ffbd83',1.9,'opacity=".68"');
 }},
];
function tramNeonSvg(def){const [x,y,w,h]=def.crop;return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${x} ${y} ${w} ${h}"><defs>${tramDefs}</defs>${def.art()}</svg>`;}
