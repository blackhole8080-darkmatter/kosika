'use strict';
// Original illustration: the last gatekeeper of an invented mountain city.
// Each path is hand drawn. Pencil/ink is a separate rendering of those same paths, not a color-to-gray filter.
const EMBER_SOURCE='ember-gate-poster/1';
const emberPaths={
 hair:'M159 280 Q145 208 188 173 Q216 127 290 126 C371 109 435 151 456 212 Q472 241 444 297 L427 340 Q450 383 463 408 Q420 405 396 378 L366 354 Q291 394 233 354 L196 376 Q186 332 159 280Z',
 face:'M210 225 Q231 177 314 177 C385 178 416 212 416 265 Q424 278 424 306 Q415 350 381 380 Q361 406 324 421 Q304 427 265 399 Q231 378 219 340 Q193 343 184 320 Q176 296 193 288 L211 297Z',
 bangs:'M157 273 Q155 212 195 174 Q224 136 287 131 C353 105 420 137 446 197 Q471 237 443 282 L422 304 Q422 265 399 242 L403 261 Q389 237 368 221 Q331 235 294 223 L317 207 Q277 227 234 218 L242 240 Q216 253 214 285 L210 312 Q201 281 183 294Z',
 armor:'M236 442 C177 443 124 454 75 495 L36 583 Q37 622 67 676 L119 749 L101 885 L530 920 L524 737 Q592 689 599 606 L572 524 Q537 477 427 450 L374 433 L275 427Z',
 robe:'M163 528 Q235 529 266 496 L285 526 Q362 597 431 530 L455 491 Q548 551 545 650 L481 745 L521 940 L147 940 L151 817 L123 730 Q100 700 112 649Z',
 neck:'M232 340 Q297 372 370 360 L383 422 L427 452 Q401 503 329 527 Q258 491 220 445 L258 413Z',
 raised:'M-102 739 Q-42 697 20 682 Q91 665 131 637 Q168 610 220 565 L239 554 Q251 551 257 561 L259 580 Q273 573 291 583 L308 601 Q317 614 307 632 L291 651 Q274 658 254 657 Q196 728 118 763 Q45 817 -102 887Z',
 cloak:'M-100 922 Q12 836 111 812 Q197 804 241 761 Q211 823 252 852 Q410 853 475 788 Q541 733 744 703 L744 1000 L-100 1000Z',
};
function emberArt(mode){
 const sketch=mode==='sketch', ink=mode!=='plain'&&!sketch;
 const K='#211727',P='#4b413c', muted='#826d64';
 const flat={sky:'#56292d',sun:'#df8256',fog:'#a75148',storm:'#362336',cloud:'#7d4145',ridge:'#402b3d',slate:'#2b283a',town:'#3c2b38',hair:'#2e2835',skin:'#ba775c',skinL:'#eab080',skinD:'#91515a',beard:'#502e39',bronze:'#a46e48',gold:'#e7ae68',goldD:'#6f4b3e',red:'#903d43',redD:'#59293a',cloth:'#3f3c52',clothL:'#5d6270',paper:'#f0dfc1'};
 const darks={sky:'#eadcc3',sun:'#f8ecd4',fog:'#e5d5bd',storm:'#c6b7a7',cloud:'#d0bead',ridge:'#c7b6a4',slate:'#b3a296',town:'#ac9c91',hair:'#b2a394',skin:'#f3e3ca',skinL:'#f8ebd4',skinD:'#cbb4a5',beard:'#c1aba0',bronze:'#d6bba2',gold:'#f5e2bf',goldD:'#b59c8a',red:'#c8b5a6',redD:'#ae9b91',cloth:'#cabdb1',clothL:'#e1d1bc',paper:'#f2e5cb'};
 const grads={sky:'sky',sun:'sun',skin:'skin',bronze:'bronze',cloth:'cloth',red:'red',hair:'hair',cloud:'cloud'};
 const color=n=>n==='none'?'none':sketch?(darks[n]||n):ink&&grads[n]?`url(#e-${grads[n]})`:(flat[n]||n);
 const path=(d,fill,edge=K,w=2,op=1)=>`<path d="${d}" fill="${color(fill)}" stroke="${sketch&&edge!=='none'?P:edge}" stroke-width="${sketch?Math.max(.55,w*.60):w}" opacity="${op}" stroke-linejoin="round" stroke-linecap="round"/>`;
 const ln=(d,c=K,w=1.3,o=1)=>path(d,'none',c,w,o);
 const patch=(d,c,o=1)=>path(d,c,'none',0,o);
 const circ=(cx,cy,r,fill,edge='none',w=1,op=1)=>`<circle cx="${cx}" cy="${cy}" r="${r}" fill="${color(fill)}" stroke="${sketch&&edge!=='none'?P:edge}" stroke-width="${w}" opacity="${op}"/>`;
 const defs=`<defs>
 <radialGradient id="e-sky" cx="53%" cy="41%" r="64%"><stop stop-color="#e39465"/><stop offset=".36" stop-color="#8f4848"/><stop offset=".74" stop-color="#502b42"/><stop offset="1" stop-color="#181a30"/></radialGradient>
 <linearGradient id="e-cloud" x1="0" x2=".35" y2="1"><stop stop-color="#38243c" stop-opacity=".27"/><stop offset=".55" stop-color="#6c3443" stop-opacity=".73"/><stop offset="1" stop-color="#d77350" stop-opacity=".67"/></linearGradient>
 <linearGradient id="e-sun" x2=".33" y2="1"><stop stop-color="#ffdb8a"/><stop offset="1" stop-color="#db664b"/></linearGradient>
 <linearGradient id="e-skin" x1="0" x2="1" y2=".85"><stop stop-color="#f1bb85"/><stop offset=".47" stop-color="#c98a67"/><stop offset="1" stop-color="#7c3a49"/></linearGradient>
 <linearGradient id="e-bronze" x1="0" x2=".78" y2="1"><stop stop-color="#ffcf80"/><stop offset=".31" stop-color="#ae7549"/><stop offset=".6" stop-color="#d5995f"/><stop offset="1" stop-color="#664245"/></linearGradient>
 <linearGradient id="e-cloth" x2=".43" y2="1"><stop stop-color="#585c70"/><stop offset=".5" stop-color="#3a3a54"/><stop offset="1" stop-color="#231f38"/></linearGradient>
 <linearGradient id="e-red" x2=".83" y2="1"><stop stop-color="#d46e51"/><stop offset=".5" stop-color="#a64948"/><stop offset="1" stop-color="#562937"/></linearGradient>
 <linearGradient id="e-hair" x2=".7" y2="1"><stop stop-color="#514351"/><stop offset=".55" stop-color="#342a40"/><stop offset="1" stop-color="#211b2e"/></linearGradient>
 <pattern id="e-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(35)"><path d="M0 0V5 M2 2v1" stroke="#50413a" stroke-width=".55" opacity=".45"/></pattern>
 <pattern id="e-cross" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(-29)"><path d="M0 0V6 M4 1v4 M0 2h6" stroke="#55413b" stroke-width=".48" opacity=".43"/></pattern>
 <pattern id="e-textile" width="12" height="13" patternUnits="userSpaceOnUse"><path d="M6 1l4 5-4 5-4-5zM6 3v6m-2-3h4" fill="none" stroke="#e9b67c" stroke-width=".55" opacity=".49"/></pattern>
 <pattern id="e-paper" width="115" height="93" patternUnits="userSpaceOnUse"><rect width="115" height="93" filter="url(#e-noise)" opacity=".15"/></pattern>
 <filter id="e-noise" x="0" y="0" width="1" height="1"><feTurbulence type="fractalNoise" baseFrequency=".57" numOctaves="3" seed="42" stitchTiles="stitch"/><feColorMatrix type="saturate" values="0"/></filter>
 </defs>`;
 const wrap=x=>`<svg xmlns="http://www.w3.org/2000/svg" width="840" height="1100" viewBox="-100 -100 840 1100">${defs}${x}</svg>`;
 const pale=sketch?muted:'#ffca8f',rust=sketch?muted:'#b7896d';
 const hatch=(d,kind='hatch',op=1)=>sketch?`<path d="${d}" fill="url(#e-${kind})" opacity="${op}"/>`:'';
 const sky=`<rect width="840" height="1100" x="-100" y="-100" fill="${color(sketch?'paper':'sky')}"/>`+
 circ(380,264,202,'sun',pale,1.2,.91)+circ(380,264,213,'none',pale,.8,.53)+
 patch('M-100 39 Q76 49 252 111 Q359 99 562 27 L739 58 L739 -100 L-100 -100Z','storm',.71)+
 patch('M-100 178 Q58 91 201 131 L301 125 Q231 178 130 184 Q17 207 -100 286Z','storm',.87)+
 patch('M401 83 Q537 7 740 22 L740 53 Q571 70 429 116 L271 134Z','cloud',.74)+
 patch('M-100 359 Q55 208 208 223 Q290 246 359 214 L275 282 Q132 279 29 363 L-100 422Z','cloud',.63)+
 patch('M744 177 Q596 154 462 196 L429 215 Q545 187 746 213Z','fog',.64)+
 patch('M471 303 Q558 270 740 274 L740 322 Q607 314 486 347 L322 378Z','storm',.76)+
 patch('M-100 501 Q-23 393 136 366 L193 384 Q79 402 15 470 L-100 573Z','fog',.62)+
 patch('M441 433 Q563 360 740 384 L740 429 Q571 395 466 482Z','cloud',.72)+
 ln('M-25 131 Q53 94 146 111 M78 109 Q145 111 192 135 M431 106 Q526 69 595 62 M478 108 L632 74 M-13 305 Q111 242 207 242 M537 266 Q601 254 633 259 M452 365 Q545 335 624 336 M500 403 Q565 373 664 393',pale,1.5,.64)+
 ln('M-28 291 Q34 263 72 258 M47 429 Q103 394 151 389 M558 368 L687 364 M529 438 Q588 411 634 421',rust,3,.56)+
 patch('M-72 321 Q29 267 99 272 Q165 276 221 254 Q175 283 127 285 Q27 289 -61 346Z','cloud',.75)+
 patch('M454 69 Q578 19 698 36 Q619 44 560 58 L484 82Z','fog',.57)+
 patch('M462 398 Q544 358 674 369 L737 351 Q688 381 617 372 Q552 376 468 410Z','fog',.72)+
 ln('M-32 153 Q18 130 72 125 Q115 122 153 139 M-24 163 Q16 148 63 141 M541 50 Q588 37 643 37 M484 383 Q562 348 616 353 L664 350 M491 391 Q531 375 551 375 M-61 460 Q39 398 92 397 M33 424 L115 397 M499 322 Q563 300 631 298',pale,.9,.78)+
 hatch('M-100 39 Q76 49 252 111 Q359 99 562 27 L739 58 L739 -100 L-100 -100Z','cross',.59)+
 hatch('M-19 183 Q66 130 158 143 L241 140 L134 176 L15 211Z M468 318 Q580 286 658 288 L723 307 L556 318 L457 348Z M-100 497 Q-23 393 136 366 L193 384 Q79 402 15 470 L-100 573Z','hatch',.66)+
 (mode==='plain'?'':`<rect x="-100" y="-100" width="840" height="1100" fill="url(#e-paper)"/>`);
 function hill(d,style){return path(d,style,rust,1,.87);}
 const arch=(x,y,w,h)=>`M${x} ${y+h}v-${h-w*.5}a${w*.5} ${w*.5} 0 0 1 ${w} 0v${h-w*.5}`;
 const town=hill('M-100 609 L24 495 L58 504 L134 417 L180 443 L227 393 L292 499 L327 518 L422 496 L472 441 L525 439 L582 370 L654 427 L739 391 L739 1000 L-100 1000Z','ridge')+
 hill('M-100 662 L11 580 L70 548 L93 564 L153 500 L217 567 L252 549 L303 607 L413 584 L453 534 L470 544 L519 475 L563 515 L605 453 L653 478 L740 458 L740 1000 L-100 1000Z','slate')+
 path('M-35 627 L14 611 L27 545 L45 520 L65 547 L65 567 L84 567 L91 528 L117 506 L141 532 L143 560 L176 567 L206 626 L238 665 L-35 680Z','town')+
 path('M423 632 L444 568 L467 575 L482 526 L498 501 L515 521 L522 555 L542 554 L545 493 L569 458 L589 488 L590 541 L608 524 L625 543 L637 599 L706 592 L735 662 L425 706Z','town')+
 [[20,580,24,65],[64,586,22,56],[104,560,23,83],[145,602,24,62],[450,618,20,57],[488,570,25,83],[550,548,25,115],[600,567,23,91],[640,616,25,40]].map(([x,y,w,h])=>path(arch(x,y,w,h),sketch?'goldD':'storm',rust,1.4)).join('')+
 ln('M104 543 h28 M29 561 h27 M552 521 h33 M553 534 h31 M485 547 h29 M464 584 h20 M20 654 l140 2 M450 671 l192 -21',pale,1.1,.78)+
 hatch('M-9 642 L94 565 L98 661 L6 674Z M492 567L567 540L618 587L630 661L493 676Z M-30 605L24 548L70 549L10 608Z','cross',.85);
 const farCloth=path('M254 443 C175 402 108 453 31 442 C63 470 132 491 83 509 Q46 525 -20 477 Q14 567 133 549 C217 532 230 501 294 491Z','red',K,4)+
 patch('M-5 505 Q52 556 139 533 Q184 518 240 480 L286 478 Q219 467 181 493 Q153 522 110 517 Q110 489 64 469Z','redD')+
 ln('M-10 499 Q41 539 93 541 Q160 535 223 491 M31 443 Q125 472 203 447',pale,2)+hatch('M-6 505 Q49 546 132 535 Q178 519 228 475 L247 473 L210 515L147 541 L99 552 Q43 544 -6 505Z');
 const P0=emberPaths;
 const figure=path(P0.hair,'hair',K,5)+path(P0.neck,'skin',K,4.6)+patch('M230 343 Q310 420 379 361 L385 415 L409 437 L371 462 Q322 437 290 452 L257 421Z','skinD')+
 path(P0.armor,'bronze',K,6)+path(P0.robe,'cloth',K,4)+
 patch('M123 715 Q170 618 197 587 L236 598 Q209 680 176 720 L155 828Z','clothL')+patch('M455 541 Q534 551 534 630 L466 755 L450 835 L399 811 L388 892 L300 916 L326 774 Q389 709 418 630Z','slate')+
 path('M63 509 Q113 458 211 455 Q242 462 262 493 L227 518 Q196 519 176 553 L133 590 L86 606 L44 585Z','bronze',K,4)+
 path('M53 545 Q99 512 174 496 L214 487 L225 499 Q156 512 111 552 L71 576Z','goldD',K,1.8)+
 ln('M62 522 Q116 479 216 464 M79 549 Q137 508 221 496 M54 580 Q110 576 150 540',pale,3)+
 path('M423 463 Q507 463 558 506 L590 553 L605 601 L567 624 L532 608 L490 549 L442 525Z','bronze',K,5)+
 path('M449 487 Q542 485 583 567 L574 584 Q530 518 467 512Z','goldD',K,2)+
 ln('M440 474 Q531 477 571 533 M465 497 Q535 509 563 543 M536 558 L577 609',pale,3)+
 path('M223 437 L252 429 Q277 471 323 474 Q369 466 399 428 L432 453 Q421 501 387 535 Q318 569 259 536 Q237 504 211 470Z','bronze',K,5)+
 path('M248 465 Q293 506 327 509 Q373 502 410 459 Q398 504 365 525 Q325 548 282 522Z','goldD',K,2)+
 ln('M229 449 Q267 506 325 512 Q371 508 416 456 M256 501 Q284 535 327 539 Q363 539 397 508',pale,2.8)+
 path('M263 540 Q328 556 393 538 L433 589 L410 673 L367 723 L326 748 L255 704 L223 620Z','bronze',K,5)+
 path('M280 565 L327 579 L379 561 L410 593 L394 654 L352 695 L327 708 L272 669 L250 610Z','goldD',K,3)+
 path('M294 581 Q324 603 363 579 L392 601 L375 640 L335 679 L295 649 L270 611Z','redD',pale,2)+
 path('M327 596 L338 617 L360 620 L343 631 L337 650 L324 637 L305 641 L313 624 L306 607Z','gold',K,2)+
 circ(328,623,8,'red',pale,1.4)+ln('M257 621 L270 661 L326 704 L386 657 L406 607 M266 559 Q329 575 383 550 M239 611 L239 629 M407 607 L402 638',pale,2.5)+
 // Chased lines and stamped miniature rosettes repeat the gate motif.
 ln('M276 609 Q288 604 295 614 Q299 624 291 631 M285 638 Q299 636 303 648 M360 619 Q365 602 380 607 Q373 620 365 625 M355 638 Q368 635 371 642 M303 663l15 14m20 0 16-13 M285 571 Q329 590 375 565',pale,1.15,.78)+
 [[274,607],[383,605],[299,656],[362,653],[79,563],[105,546],[183,512],[472,510],[520,534],[564,580]].map(([x,y])=>circ(x,y,4.9,'none',pale,.94,.83)+circ(x,y,1.6,'gold',K,.60)+ln(`M${x-6} ${y}h2m8 0h2m-6-5v-2m0 12v2`,pale,.73,.8)).join('')+
 ln('M227 454 Q251 476 277 488 M340 512 Q365 509 383 496 M236 461 Q243 480 256 492 M412 463 L395 488 M307 527 l17 6 17-5',pale,.92,.81)+
 ln('M142 636 L124 684 L161 756 L158 813 M178 634 L199 612 M462 601 L499 635 L497 658 M409 710 Q451 676 474 649 M389 727 L376 789 L358 819 M360 835 L336 900 M178 860 L223 781',K,2.7,.85)+
 // Rivets and embossed leaf chains follow the two pauldrons.
 [[67,527],[89,508],[113,495],[138,486],[164,480],[191,477],[217,477],[461,482],[486,489],[511,499],[535,513],[555,532],[576,553],[429,524],[407,545],[241,534],[250,552],[250,645],[264,676],[282,695],[370,691],[387,675],[407,644]].map(([x,y])=>circ(x,y,4,'gold',K,1.1)+circ(x-1,y-1,1.2,'skinL')).join('')+
 [[100,550,-37],[125,535,-32],[151,520,-26],[177,509,-20],[489,515,30],[514,527,34],[535,542,39],[554,560,48]].map(([x,y,r])=>`<g transform="translate(${x} ${y}) rotate(${r})">${path('M-13 0Q-4 -10 5 -5L12 0L5 5Q-4 10-13 0Z','gold',K,1)}${ln('M-8 0H8',K,.8)}</g>`).join('')+
 hatch('M115 661L176 541L237 522L215 643L193 710L165 756Z M420 555L475 586L507 654L476 732L425 802L367 839L382 751Z M57 574L83 560L127 551L109 581L74 601Z','cross',.82)+
 (ink?patch('M455 550L507 580L529 645L481 706L448 758L406 781Z','url(#e-textile)',.75):'')+
 path(P0.face,'skin',K,4.5)+
 patch('M212 283 Q223 246 252 228 L239 286 L249 332 Q252 376 294 401 L324 418 Q297 424 265 399 Q227 374 219 337 Q184 341 184 312 Q181 292 199 291Z','skinD')+
 path('M199 303 Q186 300 192 318 Q202 331 214 327 L210 317 Q202 312 199 315','skinD',K,1.4)+
 patch('M265 278 Q289 268 311 281 L316 313 L309 336 L278 341 L267 357 L282 376 Q269 375 250 357 L244 325Z','skinD',.51)+
 patch('M321 266 Q342 245 374 249 L406 262 L411 299 L388 329 L379 351 L354 374 L332 377 L350 344 L330 330 L325 312Z','skinL',.78)+
 patch('M333 283 L327 311 L318 331 L338 342 L363 335 L355 330 L340 332 L337 322 L342 302Z','skinD')+
 patch('M337 282 L339 307 L348 322 L362 330 L347 332 L332 324 L330 308Z','skinL')+ln('M316 333 Q328 339 341 338 M348 341 L360 336','#623540',1.8)+
 path('M247 291 Q266 277 287 279 Q302 280 312 291 Q297 303 275 302 Q256 301 247 291Z','#ffe5bc',K,2.25)+
 path('M346 281 Q371 263 395 269 L403 275 Q389 291 365 294 Q353 292 346 285Z','#ffe5bc',K,2.2)+
 circ(285,289,9,'goldD',K,1.4)+circ(289,286,2.4,'skinL')+circ(380,280,8.8,'goldD',K,1.3)+circ(384,277,2.2,'skinL')+
 ln('M241 290 L249 291 Q279 271 303 283 L312 290 M346 282 Q370 261 397 269 L404 267',K,4.0)+
 path('M238 270 Q262 249 291 256 L312 270 L313 279 Q280 267 245 277Z','hair',K,1.65)+
 path('M344 259 Q365 242 394 244 L406 249 L401 257 Q378 253 349 270Z','hair',K,1.65)+
 path('M242 342 Q252 374 281 396 Q308 417 331 415 Q378 400 405 350 Q384 375 360 370 Q337 366 314 369 Q296 365 278 370 Q264 362 242 342Z','beard','none',1,.83)+
 path('M286 357 Q302 349 326 353 L340 350 Q353 349 366 352 Q356 363 339 363 Q313 360 287 363Z','beard',K,1.14)+
 ln('M292 361 Q315 359 339 360 L360 354 M311 372 Q328 374 346 369 M272 380 Q292 397 309 400 M339 402 Q362 395 380 378',pale,1,.56)+
 ln('M247 313 q23 11 52 .5 M352 301q29-2 42-18 M305 316l-7 16 M381 310l-21 13 M245 340l10 12 M257 346l5 8',rust,1.2,.80)+
 hatch('M220 313 Q234 352 275 379 L279 405 Q230 377 219 341Z M258 341 L276 361 L324 380 L364 370 L379 377 Q348 407 327 415 Q284 406 257 378Z','cross',.88)+
 path(P0.bangs,'hair',K,4.3)+
 patch('M163 259 Q185 165 271 145 Q313 131 357 143 L320 150 Q246 173 219 221Z','clothL',.73)+
 patch('M217 226 Q268 170 345 147 Q320 174 291 191 L258 209Z','slate')+
 patch('M306 203 Q363 158 406 182 Q431 198 441 232 Q410 204 387 204 L367 212Z','goldD',.72)+
 ln('M164 259 Q167 208 215 168 Q247 143 284 139 M178 236 Q218 183 278 160 M208 212 Q246 173 302 153 M267 182 Q314 153 348 151 M356 143 Q407 151 428 188 M365 166 Q414 179 435 220 M376 182 Q410 195 427 226 M431 302 Q426 342 449 389 M198 294 Q207 310 200 330',pale,1.8,.81)+
 ln('M184 246 Q216 197 248 182 M264 177 Q286 163 312 157 M380 168 Q405 175 421 193 M414 223 L429 248 M401 344 Q410 355 423 370',rust,1.15,.78)+
 hatch('M153 256Q183 195 221 188L226 187Q186 217 187 293L174 312Z M347 144 Q424 138 449 214 L447 252Q418 194 389 182Z','cross',.83)+
 path('M205 242 Q253 221 294 232 Q336 240 385 221 L410 239 Q355 251 317 251 Q256 239 205 259Z','goldD',K,2.5)+
 ln('M206 246 Q251 230 289 238 Q335 245 380 229 M222 251 Q253 239 287 244',pale,2.4)+
 path('M302 236 L322 211 L342 236 L327 260 L313 254Z','gold',K,2.4)+path('M315 236 L323 225 L333 237 L325 246Z','red',K,1.3)+circ(323,234,2.1,'skinL')+
 circ(216,327,8,'gold',K,1.6)+circ(217,327,4,'red')+ln('M216 334 Q213 348 221 350 L225 341',pale,2)+
 // Raised gauntlet silhouette, from the viewer's lower left into the center of the frame.
 path(P0.raised,'bronze',K,5.2)+
 path('M-102 746 Q-42 697 23 688 Q98 668 148 632 L166 649 L180 681 Q107 742 61 765 L-102 870Z','red',K,4)+
 path('M115 659 L170 614 L190 627 L197 655 L153 702 L119 694Z','goldD',K,3)+
 ln('M118 665 L168 623 L182 636 M131 686 L187 639 M194 641 Q225 608 244 583 M237 554 L230 573 L252 582 M257 582 L240 607 M279 584 L260 614 M298 596 L281 624 M305 614 L294 637 M224 668 L250 643',pale,1.8,.83)+
 ln('M-56 751 Q37 721 99 674 M-36 767 Q54 739 106 696 M156 667 L169 653 M191 642 L209 623',K,2.1,.85)+
 [[133,666],[145,654],[157,642],[171,632],[136,689],[155,676],[176,654]].map(([x,y])=>circ(x,y,3.15,'gold',K,1)).join('')+
 hatch('M159 672 L205 621 L226 614 Q218 636 243 652 L215 689 L172 722 L111 763 L64 777Q133 729 159 672Z','cross',.82);
 const front=path(P0.cloak,'red',K,6)+patch('M-100 943 Q48 862 171 846 L233 822 L252 853 Q402 868 492 798 Q590 726 746 749 L739 837 Q588 850 474 948 L-100 999Z','redD',.83)+
 ln('M-29 875 Q51 833 127 818 Q192 810 241 761 M243 851 Q398 877 483 789 Q572 721 655 722 M-47 935 Q58 873 165 861 M413 917 Q500 835 635 804',pale,3.3,.84)+
 ln('M-24 893 L103 850 M118 848 L209 819 M466 826 Q549 758 610 749 M526 841 L655 784',rust,1.4,.84)+
 (ink?patch('M-79 920 Q62 850 169 839 L219 824 L222 842 Q111 876 18 931 L-79 973Z M430 899 Q523 805 656 775 L731 769 L730 807 Q555 836 474 926Z','url(#e-textile)',.69):'')+
 hatch('M-79 920 Q62 850 169 839 L219 824 L222 842 Q111 876 18 931 L-79 973Z M430 899 Q523 805 656 775 L731 769 L730 807 Q555 836 474 926Z','cross',.80);
 const guides=sketch?ln('M173 154 Q304 99 430 163 M189 263 Q299 229 420 251 M212 316 Q320 300 423 283 M334 202 Q330 272 337 323 Q342 368 331 437 M123 450 Q308 432 523 482 M142 703 Q327 808 495 694',muted,1.15,.39)+ln('M340 59v75 M303 96h74 M358 75l-29 45 M468 221l26 -13 M509 195l30 -13 M70 538l9 -18 M570 460l13 -17',muted,.9,.48):'';
 return [sky,town,farCloth,figure+guides,front].map(wrap);
}
