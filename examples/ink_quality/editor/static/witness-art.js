'use strict';
const WITNESS_SOURCE='witness-portrait/1';
const witnessShape={
 neck:'M208 514Q269 576 340 605Q389 620 448 570L450 649Q454 669 491 683L536 711L443 793L285 783L166 707Q214 678 223 644Z',
 hair:'M147 392Q135 362 139 312C132 278 137 220 165 181Q151 171 138 177Q153 148 198 136Q202 103 239 83Q236 97 234 104C272 72 318 58 355 70Q343 76 343 82C394 62 456 87 477 116Q498 116 518 137Q538 165 525 193Q558 211 558 264Q557 244 543 233C555 264 546 335 518 375L507 389Q514 338 490 292Q474 274 466 239Q455 253 454 278Q425 262 407 217Q398 244 374 264Q385 239 377 214Q345 249 312 262L290 274Q299 252 307 237Q277 266 248 276L216 301Q204 318 197 350L188 404L177 423Q174 377 156 374Z',
 coat:'M215 654Q149 671 89 699L-76 812L-106 1006H749L737 825Q698 755 585 711L461 654Q428 703 371 720Q290 714 215 654Z',
 collar:'M163 683Q175 673 215 650Q254 682 288 702Q323 725 372 735L401 764L462 658Q499 679 528 700L538 724L476 794L436 854L363 846L293 815L189 769L137 727Z',
};
const wDef=`<linearGradient id="wWall" x2=".74" y2="1"><stop stop-color="#18182a"/><stop offset=".42" stop-color="#3c283e"/><stop offset=".81" stop-color="#1a2c3a"/><stop offset="1" stop-color="#111926"/></linearGradient>
<linearGradient id="wSkin" x2=".91" y2=".59"><stop stop-color="#785462"/><stop offset=".18" stop-color="#a77170"/><stop offset=".43" stop-color="#d79c80"/><stop offset=".67" stop-color="#dba082"/><stop offset=".88" stop-color="#a66972"/><stop offset="1" stop-color="#795367"/></linearGradient>
<radialGradient id="wCheek"><stop stop-color="#ffce9b" stop-opacity=".79"/><stop offset=".58" stop-color="#e2a08c" stop-opacity=".46"/><stop offset="1" stop-color="#d4888b" stop-opacity="0"/></radialGradient>
<radialGradient id="wBlush"><stop stop-color="#875268" stop-opacity=".59"/><stop offset="1" stop-color="#8c4b62" stop-opacity="0"/></radialGradient>
<radialGradient id="wHalo"><stop stop-color="#dc876f" stop-opacity=".58"/><stop offset="1" stop-color="#994f71" stop-opacity="0"/></radialGradient>
<radialGradient id="wBlueHalo"><stop stop-color="#88d2c3" stop-opacity=".48"/><stop offset="1" stop-color="#417787" stop-opacity="0"/></radialGradient>
<linearGradient id="wSide" x2="1" y2=".68"><stop stop-color="#704455"/><stop offset=".66" stop-color="#84576d"/><stop offset="1" stop-color="#985e69" stop-opacity=".19"/></linearGradient>
<linearGradient id="wHair" x2=".56" y2=".96"><stop stop-color="#413346"/><stop offset=".31" stop-color="#273142"/><stop offset=".64" stop-color="#1d2337"/><stop offset="1" stop-color="#111725"/></linearGradient>
<linearGradient id="wInk" x2=".83" y2=".81"><stop stop-color="#5e4e63"/><stop offset=".28" stop-color="#485469"/><stop offset=".68" stop-color="#2a3e53"/><stop offset="1" stop-color="#16243a"/></linearGradient>
<linearGradient id="wCloth" x2=".78" y2="1"><stop stop-color="#3e646a"/><stop offset=".45" stop-color="#233e50"/><stop offset=".86" stop-color="#16273c"/><stop offset="1" stop-color="#131d2c"/></linearGradient>
<linearGradient id="wNeckShade" x2=".77" y2=".95"><stop stop-color="#68465d"/><stop offset=".55" stop-color="#82596e" stop-opacity=".84"/><stop offset="1" stop-color="#aa6373" stop-opacity=".27"/></linearGradient>
<linearGradient id="wEdge" x2=".8" y2=".85"><stop stop-color="#af7180"/><stop offset=".4" stop-color="#744864"/><stop offset="1" stop-color="#332939"/></linearGradient>
<linearGradient id="wIvory" x2="0" y2="1"><stop stop-color="#5b525f"/><stop offset=".36" stop-color="#a7928c"/><stop offset=".79" stop-color="#dbbca1"/><stop offset="1" stop-color="#ba8a83"/></linearGradient>
<radialGradient id="wIris" cy="63%"><stop stop-color="#efbf7c"/><stop offset=".47" stop-color="#a88360"/><stop offset=".75" stop-color="#6d705d"/><stop offset="1" stop-color="#2a414a"/></radialGradient>
<linearGradient id="wLips" x2=".23" y2="1"><stop stop-color="#63404f"/><stop offset=".46" stop-color="#976569"/><stop offset=".58" stop-color="#b67b73"/><stop offset="1" stop-color="#cc9079"/></linearGradient>
<pattern id="wWeave" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0 1h3m0 3h3M2 0v6" stroke="#a2b7ac" stroke-width=".42" fill="none" opacity=".41"/></pattern>
<pattern id="wGrain" width="93" height="71" patternUnits="userSpaceOnUse"><rect width="93" height="71" filter="url(#wGrainFilter)" opacity=".124"/></pattern><filter id="wGrainFilter"><feTurbulence type="fractalNoise" baseFrequency=".62" numOctaves="3" seed="73" stitchTiles="stitch"/><feColorMatrix type="saturate" values="0"/></filter>`;
const whInk='#222038',whTeal='#819f9c',whGold='#f5c290';
const whG=(id)=>`url(#${id})`;
const whP=(d,fill,stroke='none',w=1,op=1)=>`<path d="${d}" fill="${fill}" stroke="${stroke}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" opacity="${op}"/>`;
const whL=(d,stroke=whInk,w=1.3,op=1)=>whP(d,'none',stroke,w,op);
const whC=(x,y,r,f,edge='none',w=1,op=1)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" stroke="${edge}" stroke-width="${w}" opacity="${op}"/>`;
const whO=(x,y,rx,ry,fill,op=1)=>`<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}" opacity="${op}"/>`;
const whSvg=(body,defs='')=>`<svg xmlns="http://www.w3.org/2000/svg" width="840" height="1100" viewBox="-100 -100 840 1100"><defs>${wDef}${defs}</defs>${body}</svg>`;
function witnessWall(){return whSvg(`<rect x="-100" y="-100" width="840" height="1100" fill="url(#wWall)"/>${whO(220,336,392,399,whG('wHalo'),.77)}${whO(496,469,296,355,whG('wBlueHalo'),.73)}${whP('M-110 165L740 44v83L-110 323z','#7a5060','none',0,.27)}${whP('M-110 651L740 514v94L-110 879z','#62667a','none',0,.23)}${whP('M-110 742L740 616v256L-110 1001z','#101b27','none',0,.70)}<rect x="-100" y="-100" width="840" height="1100" fill="url(#wGrain)" opacity=".7"/>`);}
function witnessHall(){
 let s='';for(let i=0;i<7;i++){
  const x=i*116-111;s+=whP(`M${x} 262l9 -3v492l-9 5z`,'#232837','none',1,.60)+whL(`M${x+11} 273v434m-1-124 79-14m-79-7 67-13`,'#ba8d90',1.25,.28);
 }
 s+=whP('M-108 247L750 103v43l-858 172z','#1e2332','none',1,.85)+whL('M-100 289L742 129m-842 179 842-169','#dba28c',2.4,.49)+whO(51,328,69,214,whG('wHalo'),.86)+whO(596,466,72,217,whG('wBlueHalo'),1);
 s+=whP('M41 282l10-2v315l-10 4zm549-73 11-2v405l-11 3z','#608281','none',0,.72)+whL('M45 285v286m550-353v389','#c1ccc1',2.4,.71);
 s+=whP('M-105 712L735 544v50L-105 802z','#182635','#414559',2,.78)+whL('M-105 708L734 541m-839 194 839-180','#837078',2,.43);
 return whSvg(s);
}
function witnessCoat(){
 const {coat,neck,collar}=witnessShape,L='#b4bbaa';let s='';
 s+=whP(coat,whG('wCloth'),whInk,3.9)+whP(neck,whG('wSkin'),whInk,3.1)
 +whP('M209 524Q255 573 338 607Q391 624 444 577L434 628Q419 665 393 679Q366 695 321 678Q262 655 227 619Z',whG('wNeckShade'),'none',1,.83)
 +whP('M244 588Q286 633 330 647L370 685L358 728L278 698L231 659Z','#b77876','none',1,.62)
 +whO(390,651,64,88,whG('wCheek'),.53)+whL('M393 640q-13 39-27 57m44-50q-3 22-16 35','#704959',2.1,.70)
 +whP('M174 685Q92 714 63 735L-71 831L-105 994H20L114 947L219 922L281 855Z','#253d50','none',0,1)
 +whP('M-104 897L49 793L160 752L202 783L126 813L19 880L-85 943Z','#507071','none',0,.74)
 +whP('M-98 955Q93 831 176 825Q229 813 257 836L203 894L91 935L27 997H-98Z','#142c3e')
 +whP('M538 721L648 761L717 815L745 910L705 892L650 818L590 795L494 793Z','#4a6570','none',0,.73)
 +whP('M531 775Q589 783 665 836L742 937V1003H685L585 920L504 911L442 859Z','#121f31','none',0,.94)
 +whP('M-98 824L173 708 269 774 411 872 539 840 743 831V1000H-98Z',whG('wWeave'),'none',1,.60)
 +whL('M-102 942L3 876 76 837 164 810m-112 140 61-37 98-42m312-103 56 12 56 30 39 48m-111-24 45 22 46 59m-218-44 88 49 73 70',L,1.75,.38)
 +whL('M-95 921L51 826 119 796m384-15 71 8 52 27 27 32m-465-20 42 1 31 13', '#17263a',4.6,.58)
 +whP(collar,whG('wInk'),whInk,3.7)
 +whP('M163 682L213 652Q250 691 289 710Q326 731 365 739L398 765L380 786L325 780L271 737L202 710L163 734L139 726Z',whG('wEdge'))
 +whP('M395 762L459 659L488 676L511 706L467 765L439 830L391 842L357 815Z','#223548',whInk,2.3)
 +whP('M459 664L481 681L482 697L434 772L409 800L383 806L410 765Z','#666276','none',0,.66)
 +whL('M218 660Q268 713 360 736L394 762m66-95 20 17-22 38-34 56m-276-62 52-26 75 40 56 50 36 14m69 32 36-78 50-50', '#e1b89c',1.35,.81)
 +whL('M146 744l74 30 50 27m195-27 52-62m-118 121 40-21', '#95c6bc',1.65,.55)
 +whP('M334 777L359 783L375 820L365 838L348 833L331 805Z','#b98b69',whInk,2.3)
 +whP('M343 787l11 4 10 23-5 7-11-6-8-20z','#efc694',whInk,1.5)
 +whP('M206 728l19 9 3 15-24-11z','#d7ae89',whInk,1.45)+whP('M478 704l17 10-11 13-16-12z','#d7ae89',whInk,1.45)
 +`<rect x="-100" y="-100" width="840" height="1100" fill="url(#wGrain)" clip-path="url(#wCoatClip)" opacity=".69"/>`;
 return whSvg(s,`<clipPath id="wCoatClip"><path d="${coat}"/></clipPath>`);
}
function witnessIris(cx,cy,n,pupil){
 const dark='#212e3c',c0=n?'#ebba77':'#e3b780';let a=whC(cx,cy,n,whG('wIris'),dark,2);
 for(let i=0;i<30;i++){
  const r1=n*(.54+(i*19)%25/151),r2=n*(.77+(i*13)%17/83),t=i*Math.PI/15,dx=Math.cos(t),dy=Math.sin(t);
  a+=whL(`M${(cx+dx*r1).toFixed(1)} ${(cy+dy*r1).toFixed(1)}L${(cx+dx*r2).toFixed(1)} ${(cy+dy*r2).toFixed(1)}`,i%4===0?'#eef3c3':c0,i%4===0?.9:.62,.55);
 }
 a+=whC(cx,cy,pupil,'#25253a')+whO(cx-4.8,cy-7.3,4,3.4,'#fff1ce',.89)+whC(cx+6.4,cy+4.8,1.65,'#b1dfd8','none',1,.86)+whL(`M${cx-8} ${cy+11}q6 6 13 2`,'#e6c990',1.1,.66);
 return a;
}
// Landmarks are supplied by Kosika. These curve handles and marks are drawn once in local coordinates.
function witnessConstruction(f){
 const A=f.axis,L=f.temple.left,R=f.temple.right,C=f.cheek,J=f.jaw,K=f.chinCurve;
 const mid=(f.crown.y+L.y)/2;const Y=f.chin.y;
 const face=`M${A} ${f.crown.y}C${L.x+63} ${f.crown.y} ${L.x} ${mid} ${L.x} ${L.y}Q${C.left.x-3} ${C.left.y-38} ${C.left.x} ${C.left.y}C${C.left.x+3} ${J.left.y-39} ${J.left.x-35} ${J.left.y-13} ${J.left.x} ${J.left.y}Q${K.left.x-19} ${K.left.y-8} ${K.left.x} ${K.left.y}Q${A-26} ${Y} ${A} ${Y}Q${A+26} ${Y} ${K.right.x} ${K.right.y}Q${K.right.x+19} ${K.right.y-8} ${J.right.x} ${J.right.y}C${J.right.x+35} ${J.right.y-13} ${C.right.x-3} ${J.right.y-39} ${C.right.x} ${C.right.y}Q${C.right.x+3} ${C.right.y-38} ${R.x} ${R.y}C${R.x} ${mid} ${R.x-63} ${f.crown.y} ${A} ${f.crown.y}Z`;
 const N=f.noseWing,U=f.noseRoot,T=f.noseTip,B=f.noseBase;
 const nose=`M${A} ${U.y}C${A-8} ${U.y+22} ${A-5} ${T.y-30} ${A-17} ${T.y-11}Q${N.left.x-6} ${N.left.y-4} ${N.left.x} ${N.left.y}Q${N.left.x+6} ${B.y+5} ${A} ${B.y}Q${N.right.x-6} ${B.y+5} ${N.right.x} ${N.right.y}Q${N.right.x+6} ${N.right.y-4} ${A+17} ${T.y-11}C${A+5} ${T.y-30} ${A+8} ${U.y+22} ${A} ${U.y}Z`;
 const width=f.innerEye.left.x-f.outerEye.left.x, half=width/2;
 const guard=f=>`M${f.x-half-3} ${f.y}Q${f.x} ${f.y-32} ${f.x+half+3} ${f.y}Q${f.x} ${f.y+31} ${f.x-half-3} ${f.y}Z`;
 return {face,nose,eyes:guard(f.eye.left)+' '+guard(f.eye.right),half};
}
function witnessBalancedEyes(mode,f,g,a){
 const H=g.half,U=mode==='unease', Y=a?a.upper:U?-36:-23,D=a?a.lower:U?31:22;
 const mix=a?a.shift:Number(U), blink=a?a.blink:0;
 const tone=(x,y)=>x+(y-x)*mix;
 const upper=[Y, Y*.63+3*blink, Y*.56+5*blink],lower=[D*.73+3.5*blink,D*.60+3.2*blink,D*.63+4.4*blink];
 const path=`M${-H} 0Q-21 ${upper[0]} 0 ${upper[1]}Q22 ${upper[2]} ${H} 0Q23 ${lower[0]} 0 ${lower[1]}Q-23 ${lower[2]} ${-H} 0Z`;
 const lid=`M${-H-2} -1Q-23 ${Y-2} 0 ${Y*.65+3*blink}Q22 ${Y*.56+5*blink} ${H} 0`;
 const brow=`M-49 ${tone(-2,9)}Q${tone(-27,-32)} ${tone(-15,-8)} ${tone(-9,-14)} -12Q${tone(15,9)} ${tone(-11,-18)} ${tone(42,40)} ${tone(8,-7)}Q${tone(46,45)} ${tone(13,-3)} 42 ${tone(18,4)}Q11 ${tone(1,-8)} ${tone(-12,-11)} ${tone(-1,-2)}Q${tone(-28,-25)} ${tone(-5,0)} -49 ${tone(-2,9)}Z`;
 let s='';
 for(const [side,sign] of [['left',1],['right',-1]]){
  const c=f.eye[side],b=f.brow[side],dy=b.y-c.y,id='w-eye-'+side;
  // Catchlight intentionally uses the same screen side in both eyes, while the anatomy mirrors.
  const sprite=witnessIris(0,a?a.irisY:U?-1:0,f.iris,a?a.pupil:U?8.3:10.4);
  const iris=sign===1?sprite:`<g transform="scale(-1 1)">${sprite}</g>`;
  s+=`<g transform="translate(${c.x} ${c.y}) scale(${sign} 1)"><defs><clipPath id="${id}"><path d="${path}"/></clipPath></defs>`
   +whP(`M${-H-9} 4Q-30 ${Y-9} 0 ${Y-10}Q30 ${Y-5} ${H+12} 9Q20 28 0 27Q-28 25 ${-H-9} 4Z`,'#8a556c','none',1,.49)
   +whL(`M-36 ${tone(-10,-17)}Q-6 ${Y-8} 29 ${tone(-12,-18)}`,'#674158',1.35,.7*(1-blink*.5))
   +(blink>.965?'':whP(path,whG('wIvory'),whInk,2.1)+`<g clip-path="url(#${id})">${iris}</g>`)+whL(lid,'#2b2034',4.1)
   +whL('M-41 -1q-6-1-10-7m17 2q-8-2-10-8','#312334',1.55,.93)
   +whL('M-33 11q19 12 37 9m9 0q12-1 20-7','#e6a889',1.2,.72*(1-blink))
   +`<g transform="translate(0 ${dy})">`+whP(brow,'#3a2c42')
   +whL(`M${tone(-37,-35)} ${tone(-4,0)}l9 ${tone(-4,-5)}m${tone(-2,-4)} 5 11 ${tone(-5,-7)}m${tone(2,4)} ${tone(4,3)} ${tone(14,13)} ${tone(-2,-5)}m${tone(15,19)} ${tone(6,1)} ${tone(14,17)} ${tone(5,3)}`,'#987685',.74,.72)+'</g></g>';
 }
 return s;
}
function witnessMouth(mode,f,a){
 if(a&&a.shift>0&&a.shift<1){
  const M=f.mouth.right.x-f.axis,D=a.mouth;
  return `<g transform="translate(${f.axis} ${f.lip.y})">`
   +whP(`M${-M} 0Q-22 -8 -12 -8Q-5 -10 0 -6Q5 -10 12 -8Q22 -8 ${M} 0Q28 ${11+D*.54} 0 ${12+D*.54}Q-28 ${11+D*.54} ${-M} 0Z`,whG('wLips'))
   +whP(`M${-M+3} 0Q-24 ${2-D*.45} 0 ${2-D*.18}Q24 ${2-D*.45} ${M-3} 0Q24 ${3+D*.63} 0 ${3+D*.72}Q-24 ${3+D*.63} ${-M+3} 0Z`,'#51394c',whInk,1.25)
   +whL(`M-19 ${2+D*.05}q19 1 38 0`,'#dfb69c',2.1,.76*a.shift)
   +whL('M-18 8q18 4 36 0m-33 25q15-5 33-3','#e9a892',1.5,.67)+'</g>';
 }
 const U=mode==='unease',M=f.mouth.right.x-f.axis;
 const lip=`M${-M} 0Q-22 -8 -12 -8Q-5 -10 0 -6Q5 -10 12 -8Q22 -8 ${M} 0Q28 ${U?17:11} 0 ${U?18:12}Q-28 ${U?17:11} ${-M} 0Z`;
 return `<g transform="translate(${f.axis} ${f.lip.y})">`+whP(lip,whG('wLips'))
 + (U?whP(`M${-M+3} 0Q-24 -3 0 0Q24 -3 ${M-3} 0Q24 10 0 11Q-24 10 ${-M+3} 0Z`,'#51394c',whInk,1.25)+whL('M-19 2q19 1 38 0','#dfb69c',2.1,.76):whL(`M${-M} 0Q-21 3 0 2Q21 3 ${M} 0`,'#583448',2))
 +whL('M-18 8q18 4 36 0m-33 25q15-5 33-3','#e9a892',1.5,.67)+'</g>';
}
// One small transparent patch function for all motion samples. The base shot is not redrawn per sample.
const WITNESS_MOTION_CROP={x:186,y:307,w:292,h:275};
function witnessMotionSvg(f,g,a){
 const {x,y,w,h}=WITNESS_MOTION_CROP,mode=a.shift===1?'unease':'resolve';
 return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${x} ${y} ${w} ${h}"><defs>${wDef}</defs>${witnessBalancedEyes(mode,f,g,a)}${witnessMouth(mode,f,a)}</svg>`;
}
function witnessHead(mode,f,g){
 const {hair}=witnessShape,{face,nose}=g,A=f.axis,T=f.noseTip,B=f.noseBase;
 let s='';
 for(const [k,sign] of [['left',1],['right',-1]]){
  const e=f.ear[k];
  s+=`<g transform="translate(${e.x} ${e.y}) scale(${sign} 1)">`
   +whP('M10 -33Q-10 -43 -22 -26C-34 -11 -26 20 -15 33Q-3 47 13 42L15 4Z',whG('wSkin'),whInk,3)
   +whP('M6 -14Q-7 -30 -16 -19Q-24 -7 -12 20Q-3 33 8 32L7 21Q-5 14 -5 3Q-4 -5 8 8Z','#966178','#6f4b62',1.6)
   +whL('M-19 -9q1-17 12-14m-8 38q7 14 14 15','#ebb394',1.4,.78)+'</g>';
 }
 s+=whP(face,whG('wSkin'),whInk,3.4)
 +`<g clip-path="url(#wf)">`+whP('M146 284Q178 267 217 286Q194 339 193 406Q178 508 256 564Q291 594 342 618L316 670L137 620Z',whG('wSide'),'none',1,.83)
 +whP('M476 278Q512 284 528 324L511 515Q486 585 392 612Q433 576 462 536Q484 500 473 456Q472 408 461 365Z','#804f66','none',1,.55)
 +whO(279,320,125,117,whG('wCheek'),.70)+whO(256,467,104,81,whG('wCheek'),.79)+whO(431,466,88,95,whG('wCheek'),.76)
 +whO(202,451,69,56,whG('wBlush'),.60)+whO(441,436,69,55,whG('wBlush'),.57)+whO(A,566,91,52,whG('wCheek'),.64)
 +whP('M204 476Q235 466 261 484Q281 492 296 513Q280 498 249 501Q221 505 204 476Z','#e8a08e','none',1,.39)
 +whP('M369 500Q409 469 443 480Q463 489 464 508Q438 498 406 507Q387 518 370 520Z','#db958b','none',1,.38)
 +whL('M171 488q20 57 69 83m149 36q59-29 87-80','#e5b28d',1.55,.61)
 +`<rect x="-100" y="-100" width="840" height="1100" fill="url(#wGrain)" opacity=".48"/></g>`;
 s+=whP(nose,'#985c6e','none',1,.66)+`<g transform="translate(${A} ${T.y})">`
 +whP('M-2 -84Q-1 -49 -8 -25Q-13 -12 -14 -4Q-5 -9 6 -2L14 5Q9 11 3 11Q-7 7 -18 9Q-23 6 -16 -7Q-8 -27 -6 -56Z','#f2b994','none',1,.74)
 +whO(-3,1,12,8,whG('wCheek'),.82)+whL('M-26 7q5-6 13-3m26 0q8-3 13 3','#684052',1.85,.92)
 +whL('M-8 12q8 4 16 0','#875160',1.45,.78)+'</g>'
 +`<g transform="translate(${A} ${B.y})">`+whL('M-6 5q-1 10-5 16m17-16q1 10 5 16','#a3696d',1.35,.64)+'</g>'
;
 if(mode!=='clean')s+=witnessBalancedEyes(mode,f,g)+witnessMouth(mode,f);
 for(let i=0;i<30;i++){
  const x=213+(i*67)%244,y=448+(i*47)%30;if(Math.abs(x-A)<43)continue;
  s+=whC(x,y,.55+(i%5)*.24,i%4===0?'#74495c':'#945564','none',1,.26+(i%4)*.085);
 }
 // Wind-lifted locks, short undercut at the near temple, and metal pins.
 s+=whP(hair,whG('wHair'),whInk,4)
 +whP('M154 248Q180 185 233 156Q304 116 381 104Q409 99 441 115Q400 111 363 134Q329 145 287 177Q237 214 214 267Q185 279 162 314Z',whG('wInk'),'none',1,.80)
 +whP('M163 301Q214 269 230 230Q267 177 353 149Q319 170 285 204Q252 247 213 275L185 323L177 364Z','#5b5269','none',1,.43)
 +whP('M315 180Q373 135 434 129Q467 136 485 163Q490 185 478 204Q475 174 449 160Q412 153 380 178L344 219L309 245Q336 217 347 197L309 221L278 230Z','#4d5168','none',1,.58)
 +whP('M481 163Q516 167 532 203Q545 229 536 264L526 257Q522 218 500 217L489 230Q489 206 490 191Z','#48556a','none',1,.72)
 +whP('M162 341Q180 327 199 312Q193 337 188 362L177 403Q175 376 154 373Z','#465265','none',1,.64)
 +whL('M145 264Q168 210 215 178Q269 140 333 122m-171 120q37-46 82-67m-63 109q41-69 104-100m-88 110q48-59 92-87m-34 45q29-25 45-53Q341 148 401 130m-78 89q23-43 62-62m39-11q53 7 49 65m19-37q34 21 40 62m-26 9q16 27 18 61',whTeal,1.9,.63)
 +whL('M154 180q20-17 51-24m-16 12q34-35 72-40m-8 17q37-27 88-36m-49-5q38-17 70-15m13 12q44-10 72 6m-192 96q20-28 49-43m60 4q23-18 53-21m19 19q18 9 27 28m44 68q10 26 6 61',whGold,1.15,.57)
 +whL('M181 224q22-31 56-53m-43 57q23-26 57-52m-34 58q26-31 63-54m-47 54q26-27 61-45m39-29q45-30 91-26m-63 37q28-20 52-19m-56 34q17-15 35-17m62-14q22 13 28 29m-11-19q21 16 25 34m-45 26q18 20 22 41m-3-36q17 23 21 48m-21-6q10 18 13 43', '#a3b6b0',.78,.52)
 +whL('M188 253q19-37 62-64m-9 51q8-17 34-38m22 7q28-36 63-51m47 7q38-8 49 14m29 31q12 14 16 29m9 25q10 26 9 56', '#17243a',1.35,.75)
 +whL('M147 219q-13 27-12 57m-2-15q-7 20 1 45m399-114q16 14 19 45m-4 12q12 23 5 42',whTeal,.9,.60)
 +whL('M159 328l23-17m-25 28 23-18m-20 27 19-17m-16 31 12-13','#92ada7',.92,.62)
 +whP('M150 305l49-62 6 1-49 68z','#bb9384',whInk,1.1)+whP('M156 315l50-62 5 1-50 67z','#d7af8b',whInk,1.1)
 +whL('M152 306l45-57m-39 62 43-54','#f3c49a',1.04,.88)
 +whL('M152 429q-9 9-5 19t15 12q10-1 11-12m-16 11v18','#a1b7aa',2.45,.93)+whC(157,480,3.7,'#d4c4a0',whInk,1);
 s+=`<rect x="-100" y="-100" width="840" height="1100" fill="url(#wGrain)" clip-path="url(#wh)" opacity=".57"/>`;
 return whSvg(s,`<clipPath id="wf"><path d="${face}"/></clipPath><clipPath id="wh"><path d="${hair}"/></clipPath>`);
}
function witnessNear(){return whSvg(whP('M-102 970Q-32 908 44 909Q103 912 142 944Q61 941 28 973L5 1000H-105ZM580 991Q629 910 741 894V1000Z','#111a2b','none',1,.83)+whL('M-95 952q75-45 122-50M639 946q40-29 91-44','#9e637b',2.5,.47));}
