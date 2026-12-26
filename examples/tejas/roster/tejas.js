const tejasBytes=Uint8Array.from(atob(TEJAS),c=>c.charCodeAt(0));
const TEJAS_BODY=2400,TEJAS_SPARKS=211,TEJAS_POINTS=TEJAS_BODY+TEJAS_SPARKS,TEJAS_FRAMES=8;
function paintTejas(g,w,h,phase,tone,ink,shade,energy){
 const u=phase*TEJAS_FRAMES, k=Math.floor(u),f=u-k, m=(k%TEJAS_FRAMES+TEJAS_FRAMES)%TEJAS_FRAMES;
 const a=m*TEJAS_POINTS*4,b=((m+1)%TEJAS_FRAMES)*TEJAS_POINTS*4,cx=w*.5,cy=h*.5,R=Math.min(w,h)*.354;
 const ga=g.createRadialGradient(cx,cy,R*.11,cx,cy,R*1.67);ga.addColorStop(0,shade+'d2');ga.addColorStop(.34,shade+'75');ga.addColorStop(.58,tone+'20');ga.addColorStop(.88,tone+'00');ga.addColorStop(1,tone+'00');g.fillStyle=ga;g.fillRect(0,0,w,h);
 const ang=.73+phase*Math.PI*2,C=Math.cos(ang),S=Math.sin(ang), colors=[shade,shade,tone,tone,tone,ink,ink], opacity=[.065,.15,.29,.45,.64,.82,.98];
 const bins=colors.map(()=>[]),pos=(i,k)=>{const k0=i*4+k;return ((tejasBytes[a+k0]*(1-f)+tejasBytes[b+k0]*f)-128)/72};
 for(let i=0;i<TEJAS_POINTS;i++){
  const x=pos(i,0),y=pos(i,1),z=pos(i,2),heat=pos(i,3),d=z*C-x*S,Y=y*.956-d*.293,Z=d*.956+y*.293;
  if(i<TEJAS_BODY&&Z<-.18)continue;
  const X=x*C+z*S, p=R/(1-.072*Z), spark=i>=TEJAS_BODY;
  const limb=Math.pow(Math.max(0,1-Math.abs(Z)*1.4),4), crack=Math.pow(Math.max(0,(heat+.25)/.93),1.40), L=spark?3+3*Math.max(0,heat)*energy:Math.min(6,1+crack*8.25+limb*2.5);
  if(spark&&heat<.17)continue;
  const size=w<75?(spark?.43:.55+L*.057):(spark?.54:.59+L*.17);
  bins[Math.floor(Math.min(6,L))].push([cx+X*p,cy-Y*p,size]);
 }
 g.globalCompositeOperation='lighter';
 for(let k=0;k<bins.length;k++){g.globalAlpha=opacity[k];g.fillStyle=colors[k];g.beginPath();for(const [x,y,r] of bins[k]){g.moveTo(x+r,y);g.arc(x,y,r,0,Math.PI*2);}g.fill();}
 if(w>90){
  g.fillStyle='#7acde9';g.globalAlpha=.55;g.beginPath();
  for(let j=0;j<5;j++){
   const a=j*2.399+phase*.9, orbit=R*(1.4+(j%3)*.07), x=cx+orbit*Math.cos(a),y=cy+orbit*.61*Math.sin(a),r=R*(.044+.012*j);
   for(let i=0;i<24;i++){const t=i*.83,k=Math.sqrt((i+1)/24), xx=x+r*Math.cos(t)*k,yy=y+r*Math.sin(t)*k*(j%2?.6:1);g.moveTo(xx+.55,yy);g.arc(xx,yy,.55,0,Math.PI*2);}
  }
  g.fill();
 }
 g.globalCompositeOperation='source-over';g.globalAlpha=1;
}
const otherTejas={nexus:[1800,Uint8Array.from(atob(NEXUS_TEJAS),c=>c.charCodeAt(0))],medic:[1536,Uint8Array.from(atob(MEDIC_TEJAS),c=>c.charCodeAt(0))]};
function paintOtherTejas(g,w,h,phase,tone,ink,shade,active,role){
 const u=phase*8,k=Math.floor(u),f=u-k,m=(k%8+8)%8, [n,bytes]=otherTejas[role], a=m*n*4,b=(m+1)%8*n*4,cx=w*.5,cy=h*.5,R=Math.min(w,h)*.355,med=role==='medic';
 const bg=g.createRadialGradient(cx,cy,0,cx,cy,R*1.55);bg.addColorStop(0,tone+'66');bg.addColorStop(.23,shade+'70');bg.addColorStop(.64,shade+'16');bg.addColorStop(.93,shade+'00');g.fillStyle=bg;g.fillRect(0,0,w,h);
 const az=med?.14+.15*Math.sin(phase*Math.PI*2):.65+phase*Math.PI*2,C=Math.cos(az),S=Math.sin(az),rx=med?.34:.45,CR=Math.cos(rx),SR=Math.sin(rx),pos=(i,j)=>{const v=i*4+j;return ((1-f)*bytes[a+v]+f*bytes[b+v]-128)/72};
 const bins=Array.from({length:6},()=>[]),alpha=[.15,.23,.39,.57,.79,.94],cols=[shade,tone,tone,tone,ink,ink];
 for(let i=0;i<n;i++){
  const x=pos(i,0),y=pos(i,1),z=pos(i,2),h0=pos(i,3),d=z*C-x*S,Y=y*CR-d*SR,Z=d*CR+y*SR;
  const scale=R/(1-.105*Z),l=Math.max(0,Math.min(5,Math.floor(h0*(active?5.6:4.9)+.75*Z+(med&&i>=1024?1.7:.20))));
  const sz=w<75?.43+.057*l:.50+.11*l+Math.sqrt(w)*.041;
  bins[l].push([cx+(x*C+z*S)*scale,cy-Y*scale,sz]);
 }
 g.globalCompositeOperation='lighter';
 for(let k=0;k<bins.length;k++){
  g.fillStyle=cols[k];g.globalAlpha=alpha[k];g.beginPath();
  for(const [x,y,r] of bins[k]){g.moveTo(x+r,y);g.arc(x,y,r,0,Math.PI*2);}g.fill();
 }
 g.globalCompositeOperation='source-over';g.globalAlpha=1;
}
