// The country round a scene, close enough to touch: village houses, cedars, boulders, dry-stone walls
// and meadows, each grown by rule from a few numbers and a seed (std/software.kos sw_house, sw_cedar,
// sw_rock, sw_stone_wall, sw_meadow). Everything is built once and kept; the wind is added as it is
// drawn (software/styles.js). A vertex is ten numbers: place, facing, colour, and what it is:
// 14 stone, 15 wood, 5 a light, and 13 to 13.4 leaves and grass, where the part past 13 is how far it sways.
(function(root){
  const TAU=Math.PI*2,add=(a,b,k=1)=>[a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k],sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],
    cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],
    norm=a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l]},mix=(a,b,k)=>a.map((v,i)=>v+(b[i]-v)*k),tone=(c,k)=>c.map(v=>Math.max(0,Math.min(1,v*k)));
  const dice=seed=>{let n=seed*7.13+.7;return ()=>{n+=1;const s=Math.sin(n*12.9898+seed*4.1)*43758.5453;return s-Math.floor(s)}};
  // everything is put together about (0, 0, 0), then turned and set down at x, z
  function maker(x,z,turn){const out=[],c=Math.cos(turn*Math.PI/180),s=Math.sin(turn*Math.PI/180);
    const put=(p,n,col,k)=>out.push(x+p[0]*c+p[2]*s,p[1],z-p[0]*s+p[2]*c,n[0]*c+n[2]*s,n[1],-n[0]*s+n[2]*c,col[0],col[1],col[2],k);
    const tri=(a,b,d,col,k,n)=>{n=n||norm(cross(sub(b,a),sub(d,a)));put(a,n,col,k);put(b,n,col,k);put(d,n,col,k)};
    const quad=(a,b,d,e,col,k,n)=>{tri(a,b,d,col,k,n);tri(a,d,e,col,k,n)};
    // a brick: its middle and three half-edges, so a tile or a rafter can lean any way
    const brick=(m,u,v,w,col,k)=>{const at=(i,j,l)=>add(add(add(m,u,i),v,j),w,l);if(dot(cross(u,v),w)<0)w=w.map(q=>-q);
      quad(at(-1,-1,1),at(1,-1,1),at(1,1,1),at(-1,1,1),col,k);quad(at(1,-1,-1),at(-1,-1,-1),at(-1,1,-1),at(1,1,-1),col,k);
      quad(at(1,-1,1),at(1,-1,-1),at(1,1,-1),at(1,1,1),col,k);quad(at(-1,-1,-1),at(-1,-1,1),at(-1,1,1),at(-1,1,-1),col,k);
      quad(at(-1,1,1),at(1,1,1),at(1,1,-1),at(-1,1,-1),col,k);quad(at(-1,-1,-1),at(1,-1,-1),at(1,-1,1),at(-1,-1,1),col,k)};
    const box=(cx,cy,cz,w,h,d,col,k=14)=>brick([cx,cy,cz],[w/2,0,0],[0,h/2,0],[0,0,d/2],col,k);
    // a limb: a tapering tube through points, each with its own radius
    const limb=(pts,rs,n,col,k)=>{let was=null;for(let i=0;i<pts.length;i++){const ax=norm(sub(pts[Math.min(i+1,pts.length-1)],pts[Math.max(0,i-1)])),u=norm(cross(ax,Math.abs(ax[1])<.9?[0,1,0]:[1,0,0])),v=cross(ax,u),
        now=Array.from({length:n+1},(_,j)=>{const a=j/n*TAU,d=add(u.map(q=>q*Math.cos(a)),v,Math.sin(a));return [add(pts[i],d,rs[i]),d]});
        if(was)for(let j=0;j<n;j++){const [a,b,e,f]=[was[j],was[j+1],now[j+1],now[j]];for(const q of [a,b,e,a,e,f])put(q[0],q[1],col,k)}was=now}};
    return {out,tri,quad,brick,box,limb}}
  // one worn stone: a brick with its corners knocked about, so no two are alike
  function stone(m,R,p,w,h,d,col){const c=[];for(const y of [-1,1])for(const [i,j] of [[-1,1],[1,1],[1,-1],[-1,-1]])c.push([p[0]+i*w/2*(.80+.20*R()),p[1]+y*h/2*(.82+.18*R()),p[2]+j*d/2*(.84+.18*R())]);
    const q=tone(col,.84+.30*R());m.quad(c[0],c[1],c[5],c[4],q,14);m.quad(c[2],c[3],c[7],c[6],q,14);m.quad(c[1],c[2],c[6],c[5],q,14);m.quad(c[3],c[0],c[4],c[7],q,14);m.quad(c[4],c[5],c[6],c[7],q,14)}
  // a boulder: a ball cut flat by a dozen planes, sunk a little into the ground, with moss where it faces up
  function boulder(m,R,x,z,r,flat,c){const cuts=Array.from({length:15},(_,i)=>{const y=1-2*(i+.5)/15,a=i*2.399+R()*1.1,q=Math.sqrt(1-y*y);return [norm([Math.cos(a)*q+(R()-.5)*.3,y,Math.sin(a)*q+(R()-.5)*.3]),.66+.34*R()]}),
      wide=.85+.35*R(),at=(i,j,n,k)=>{const a=j/n*TAU,b=i/k*Math.PI,d=[Math.sin(b)*Math.cos(a),Math.cos(b),Math.sin(b)*Math.sin(a)];let l=1.08;for(const [n1,h] of cuts){const q=dot(d,n1);if(q>.05)l=Math.min(l,h/q)}return [x+d[0]*l*r*wide,Math.max(-.05,r*flat*.55+d[1]*l*r*flat),z+d[2]*l*r]},n=r<.12?8:r<.35?14:30,k=r<.12?5:r<.35?9:18;
    for(let i=0;i<k;i++)for(let j=0;j<n;j++){const A=at(i,j,n,k),B=at(i+1,j,n,k),C=at(i+1,j+1,n,k),D=at(i,j+1,n,k),col=c.stone;m.tri(A,D,C,col,14);m.tri(A,C,B,col,14)}}
  function rock(at,c){const [x,z,r,seed]=at,m=maker(x,z,0),R=dice(seed+3);boulder(m,R,0,0,r,.62+.30*R(),c);const n=2+Math.floor(R()*3);for(let i=0;i<n;i++){const a=R()*TAU,q=r*(.95+.35*R()),s=r*(.16+.20*R());boulder(m,R,Math.cos(a)*q,Math.sin(a)*q,s,.75,c)}
    for(let i=0;i<26;i++){const a=R()*TAU,q=r*(.80+.45*R());tuft(m,R,Math.cos(a)*q,Math.sin(a)*q,.10+.16*R(),c.grass,5)}return m.out}
  // a tuft of grass: blades that leave one root and bend over, lighter at the tip
  function tuft(m,R,x,z,h,col,n){for(let i=0;i<n;i++){const a=R()*TAU,l=h*(.6+.5*R()),o=l*(.18+.55*R()),w=.007+.010*R()+h*.018,d=[Math.cos(a),0,Math.sin(a)],s=[-d[2]*w,0,d[0]*w],b=[x+d[0]*.02,0,z+d[2]*.02],e=[b[0]+d[0]*o*.45,l*.62,b[2]+d[2]*o*.45],t=[b[0]+d[0]*o,l,b[2]+d[2]*o],q=tone(col,.80+.45*R()),up=norm([d[0]*.5,1,d[2]*.5]);
      m.quad(add(b,s,-1),add(b,s),add(e,s,.8),add(e,s,-.8),tone(q,.84),13.05,up);m.tri(add(e,s,-.8),add(e,s,.8),t,q,13.05+Math.min(.3,l*.5),up)}}
  // A meadow w by d: grass that gathers in drifts and leaves bare ground between, flowers, and pebbles.
  function meadow(at,lush,c){const [x,z,w,d,seed]=at,m=maker(x,z,0),R=dice(seed+11),n=Math.min(5200,Math.round(w*d*34*lush)),p=[R()*9,R()*9],drift=(u,v)=>.5+.27*Math.sin(u*.83+p[0]+1.3*Math.sin(v*.61+p[1]))+.23*Math.sin(v*1.27-u*.44+p[1]);
    for(let i=0;i<n;i++){const u=(R()-.5)*w,v=(R()-.5)*d,g=drift(u,v),e=Math.min(1,Math.min(w/2-Math.abs(u),d/2-Math.abs(v))/1.2),k=R();if(k>(g-.36)*2.6*(.35+.65*e)){if(k>.975)boulder(m,R,u,v,.025+.06*R()*R(),.7,{stone:c.stone,moss:c.stone});continue}
      const h=(.06+.24*g*g*R())*(.7+.5*lush);tuft(m,R,u,v,h,mix(c.grass,c.grass2,R()*.8),6);
      if(R()<.045){const H=h*1.25+.05,q=[u+(R()-.5)*.06,H,v+(R()-.5)*.06],col=R()<.6?c.flower:c.flower2;m.tri([u-.004,0,v],[u+.004,0,v],q,c.grass,13.2,[0,1,0]);for(let j=0;j<5;j++){const a=j/5*TAU+u,b=a+.75;m.tri(q,[q[0]+Math.cos(a)*.030,H+.012,q[2]+Math.sin(a)*.030],[q[0]+Math.cos(b)*.030,H+.012,q[2]+Math.sin(b)*.030],col,13.2,[0,1,0])}}}
    return m.out}
  // A cedar h tall: a leaning trunk on spread roots, and boughs in tiers that droop, each a layered
  // plate of needles. The lowest third is bare, so a figure can stand beneath it.
  function cedar(at,c){const [x,z,h,spread,seed]=at,m=maker(x,z,0),R=dice(seed+29),lean=[(R()-.5)*.06*h,(R()-.5)*.06*h],r0=.035*h+.05,axis=u=>[lean[0]*u*u+.012*h*Math.sin(u*7+seed),h*u,lean[1]*u*u+.012*h*Math.cos(u*6+seed)];
    const pts=[],rs=[];for(let i=0;i<=12;i++){const u=i/12*.97;pts.push(axis(u));rs.push(r0*(1-u)**.85+.012+(i===0?r0*.45:0))}m.limb(pts,rs,9,c.bark,15);
    for(let i=0;i<6;i++){const a=i/6*TAU+R(),d=[Math.cos(a),0,Math.sin(a)];m.limb([add([0,r0*1.7,0],d,r0*.6),add([0,r0*.5,0],d,r0*1.7),add([0,-.05,0],d,r0*3.0)],[r0*.42,r0*.34,r0*.10],5,c.bark,15)}
    const tiers=Math.round(9+h*.7);for(let i=0;i<tiers;i++){const u=.30+.68*i/(tiers-1),o=axis(u),long=spread*(1-((u-.30)/.72)**1.25)*(.80+.30*R())+.12,n=u>.9?4:6;
      for(let j=0;j<n;j++){const a=j/n*TAU+i*1.13+R()*.5,d=[Math.cos(a),0,Math.sin(a)],s=[-d[2],0,d[0]],L=long*(.70+.42*R()),rise=.10+.10*R(),P=v=>add(add(o,d,L*v),[0,1,0],L*(rise*v-.42*v*v)),lit=.80+.34*R();
        m.limb([P(0),P(.5),P(.92)],[r0*.30*(1.1-u),r0*.18*(1.1-u),.005],4,c.bark,15);
        const plates=Math.max(4,Math.round(L*6));for(let q=1;q<=plates;q++){const v=.16+.84*q/plates,b=P(v),half=L*.36*Math.sin(Math.min(1,.18+v*.80)*Math.PI*.92)+.07;
          for(const side of [-1,0,1]){if(!side&&q<plates)continue;for(let k=0;k<3;k++){const out=side*half*(.55+.5*R())*(1-k*.22),fwd=L*(.05+.13*R())+(side?0:.16*L),tip=add(add(add(b,s,out),d,fwd),[0,1,0],-half*(.22+.30*R())-k*.05),w=half*.16+.025,base=add(b,[0,1,0],-.02-k*.05),
              nn=norm([d[0]*.55+s[0]*side*.4,.85-.5*k*.4,d[2]*.55+s[2]*side*.4]),col=tone(mix(c.needle,c.needle2,.25*R()+(k?0:.30)*v),lit*(1-.17*k)),mid=add(mix(base,tip,.55),[0,1,0],.03);
              const e=norm(cross(sub(tip,base),[0,1,0]));m.tri(add(base,e,w*.5),add(mid,e,w),tip,col,13.02+.14*v*u,nn);m.tri(add(base,e,-w*.5),tip,add(mid,e,-w),col,13.02+.14*v*u,nn);m.tri(add(mid,e,w),add(mid,e,-w),add(base,e,w*.5),col,13.02+.14*v*u,nn)}}}}}
    return m.out}
  // A dry-stone wall, long along x before it is turned: courses of stones no two alike, and a row on edge on top.
  function wall(at,c){const [x,z,w,h,d,turn,seed]=at,m=maker(x,z,turn),R=dice(seed+5),rows=Math.max(2,Math.round(h/.17)),H=(h-.12)/rows;
    m.box(0,(h-.14)/2,0,w-.12,h-.14,d*.62,tone(c.stone,.45));for(let i=0;i<rows;i++){let u=-w/2-R()*.12;while(u<w/2-.05){const l=Math.min(.20+.34*R(),w/2+.10-u);for(const s of [-1,1])stone(m,R,[u+l/2,H*(i+.5),s*d*(.30-.05*i/rows)],l*1.05,H*1.10,d*.46,R()<.13?mix(c.stone,c.moss,.6):c.stone);u+=l}}
    let u=-w/2;while(u<w/2-.05){const l=.09+.10*R();stone(m,R,[u+l/2,h-.03,0],l*1.02,.17+.07*R(),d*.95,c.stone);u+=l}
    for(let i=0;i<w*7;i++)tuft(m,R,(R()-.5)*w,(R()<.5?-1:1)*(d/2+.05*R()),.10+.18*R(),mix(c.grass,c.grass2,R()),5);return m.out}
  // A hill village house, w along the front, h to the eaves, d deep, its door toward +z before it is turned.
  // Walls of stone courses tied with timber, crossed at the corners; over 3.6 m high it has an upper floor
  // of boards with a balcony all along the front; and a heavy roof of overlapping slates.
  function house(at,c){const [x,z,w,h,d,turn,seed]=at,m=maker(x,z,turn),R=dice(seed+17),two=h>3.6,g=two?Math.min(2.5,h*.56):h,hw=w/2,hd=d/2,P=.36,W=15;
    // the plinth, then the walls: a course of stones, a beam, and so on up
    m.box(0,P/2,0,w+.30,P-.05,d+.30,tone(c.stone,.6));const course=(y,H,e,len,side,axis,from,to)=>{let u=-len/2;while(u<len/2-.04){const l=Math.min(.24+.30*R(),len/2-u);if(!(y<to&&y>from.y&&u+l>from.a&&u<from.b))stone(m,R,axis?[side,y,u+l/2]:[u+l/2,y,side],axis?e:l*1.03,H,axis?l*1.03:e,c.stone);u+=l}},none={y:9,a:0,b:0};
    for(let i=0;i<2;i++){const y=P*(i+.5)/2;for(const s of [-1,1]){course(y,P/2,.22,w+.42,s*(hd+.14),0,none,0);course(y,P/2,.22,d+.42,s*(hw+.14),1,none,0)}}
    const door=-w*.20,gap={y:P,a:door-.52,b:door+.52},step=.42;m.box(0,(P+g)/2,0,w-.16,g-P,d-.16,tone(c.plaster,.92));
    for(let y=P;y<g-.05;y+=step){const H=Math.min(step,g-y),beam=.115;for(const s of [-1,1]){course(y+(H-beam)/2,H-beam,.13,w-.10,s*(hd-.035),0,s>0?gap:none,2.3);course(y+(H-beam)/2,H-beam,.13,d-.10,s*(hw-.035),1,none,0);
        const yb=y+H-beam/2,q=tone(c.wood,.85+.25*R());if(s>0&&yb<2.25){m.box((-hw-.16+gap.a)/2,yb,hd,gap.a+hw+.16,beam,.15,q,W);m.box((hw+.16+gap.b)/2,yb,hd,hw+.16-gap.b,beam,.15,q,W)}else m.box(0,yb,s*hd,w+.34,beam,.15,q,W);m.box(s*hw,yb-.02,0,.15,beam,d+.34,tone(c.wood,.8+.25*R()),W)}}
    // the door in its frame, with carved posts, a step, and light within
    const f=hd+.05,T=Math.min(2.18,g-.12);m.box(door,(P+T)/2,hd-.03,.92,T-P,.08,c.door,W);for(let i=0;i<4;i++)m.box(door-.345+.23*i,(P+T)/2,hd+.02,.205,T-P-.08,.04,tone(c.door,.86+.28*R()),W);for(const s of [-1,1]){m.box(door+s*.54,(P+T)/2,f,.15,T-P+.05,.20,c.wood,W);m.box(door+s*.54,P+.16,f+.03,.20,.22,.24,c.trim);m.box(door+s*.54,T-.18,f+.03,.20,.10,.24,c.trim)}m.box(door,T+.05,f+.03,1.42,.17,.28,c.wood,W);m.box(door,T+.155,f+.05,1.56,.05,.34,c.trim);for(let i=0;i<7;i++)m.box(door-.48+.16*i,T+.05,f+.18,.07,.07,.03,c.trim);
    m.box(door+.30,P+.95,f+.02,.05,.14,.06,c.trim);m.box(door,P*.33,hd+.62,1.5,P*.66,.72,c.stone);m.box(door,P*.16,hd+1.12,1.9,P*.32,.5,tone(c.stone,1.08));
    // a window: frame, a lattice before warm light, shutters folded back, and a sill
    const pane=(u,y,W2,H2,zf,open)=>{m.box(u,y,zf-.02,W2,H2,.05,c.glow,5);for(let i=1;i<3;i++)m.box(u-W2/2+W2*i/3,y,zf+.02,.035,H2,.03,c.wood,W);for(let i=1;i<3;i++)m.box(u,y-H2/2+H2*i/3,zf+.02,W2,.035,.03,c.wood,W);for(const s of [-1,1]){m.box(u+s*(W2/2+.04),y,zf+.03,.09,H2+.16,.12,c.wood,W);if(open){m.box(u+s*(W2/2+.09+W2*.24),y,zf+.06,W2*.46,H2+.06,.04,c.shutter,W);for(const k of [-1,1])m.box(u+s*(W2/2+.09+W2*.24),y+k*H2*.32,zf+.09,W2*.42,.05,.02,c.trim)}}m.box(u,y+H2/2+.06,zf+.04,W2+.28,.10,.16,c.wood,W);m.box(u,y-H2/2-.06,zf+.07,W2+.30,.08,.22,c.trim)};
    pane(w*.24,P+1.12,.62,.72,hd+.06,true);
    if(two){ // the floor above: beams that carry it out, boards, a balcony with a rail, and windows
      const o=.55,Y=g,uh=h-g,uw=hw+.10;for(let u=-uw+.12;u<=uw;u+=.52){m.box(u,Y+.02,0,.13,.17,d+o*2+.24,c.wood,W);m.box(u,Y+.02,hd+o+.14,.16,.20,.05,c.trim)}m.box(0,Y+.13,0,w+.36,.07,d+o*2,tone(c.wood,1.12),W);
      const n=Math.round(w/.21);for(let i=0;i<n;i++)for(const s of [-1,1])m.box(-hw+w*(i+.5)/n,Y+uh/2+.1,s*(hd-.04),w/n-.014,uh-.1,.07,tone(c.board,.82+.32*R()),W);const k=Math.round(d/.21);for(let i=0;i<k;i++)for(const s of [-1,1])m.box(s*(hw-.02),Y+uh/2+.1,-hd+d*(i+.5)/k,.07,uh-.1,d/k-.014,tone(c.board,.82+.32*R()),W);
      for(const u of [-w*.30,0,w*.30])pane(u,Y+uh*.56,.50,uh*.46,hd+.04,Math.abs(u)>.1);
      const posts=5,zf=hd+o;for(let i=0;i<posts;i++){const u=-uw+.10+(uw*2-.2)*i/(posts-1);m.box(u,Y+uh/2-.10,zf,.115,uh-.42,.115,c.wood,W);m.box(u,Y+uh*.72,zf,.19,.08,.19,c.trim);for(const s of [-1,1])m.brick([u+s*.16,Y+uh*.78,zf],[.17,s*.10,0],[-.03*s,.05,0],[0,0,.04],c.wood,W)}
      m.box(0,Y+.80,zf,uw*2,.09,.13,c.wood,W);m.box(0,Y+.30,zf,uw*2,.06,.09,c.wood,W);const b=Math.round(uw*2/.15);for(let i=0;i<b;i++)m.box(-uw+uw*2*(i+.5)/b,Y+.55,zf,.05,.45,.05,i%4===1?c.trim:c.shutter,W);m.box(0,Y+.21,zf+.07,uw*2,.13,.03,c.shutter,W)}
    // the roof: rafters, then courses of slates each its own size, a ridge, and carved boards on the gables
    const over=two?1.05:.70,run=hd+over,rise=run*.62,e=.55,L=Math.hypot(run,rise),dn=[0,-rise/L,run/L],up=[0,run/L,rise/L],rw=hw+e,lap=.34,rows=Math.ceil(L/lap);
    const ridge=h+hd*rise/run+.14;for(const s of [-1,1]){const D=[0,dn[1],dn[2]*s],U=[0,up[1],up[2]*s],on=(u,v,q)=>add(add([u,ridge,0],D,v),U,q);
      m.brick(on(0,L/2,-.03),[rw-.03,0,0],D.map(q=>q*L/2),U.map(q=>q*.035),tone(c.wood,.7),W);for(let u=-rw+.12;u<=rw;u+=.45)m.brick(on(u,L/2+.03,-.10),[.045,0,0],D.map(q=>q*(L/2)),U.map(q=>q*.055),c.wood,W);
      for(let i=0;i<rows;i++){let u=-rw-R()*.15;const v=Math.min(L-.10,lap*(i+.55))+(R()-.5)*.02;while(u<rw-.02){const l=Math.min(.24+.26*R(),rw+.06-u),k=R(),col=tone(k<.10?mix(c.slate,c.moss,.65):k>.93?mix(c.slate,c.stone,.5):c.slate,.80+.36*R());m.brick(on(u+l/2,v+(R()-.5)*.05,.030+.012*R()),[l/2-.008,0,0],D.map((q,j)=>q*lap*.66+U[j]*.020),U.map(q=>q*.017),col,14);u+=l}}}
    for(let u=-rw;u<rw-.05;u+=.42)m.brick([u+.21,ridge+.075,0],[.225,.012,0],[-.004,.05,0],[0,0,.15],tone(c.slate,.75+.3*R()),14);for(const s of [-1,1]){m.box(s*(rw-.02),ridge+.24,0,.10,.46,.10,c.trim);m.box(s*(rw-.02),ridge+.42,0,.20,.07,.20,c.trim);
      // the gable's triangle in boards, and the board along its edge
      const gz=hd,gy=h-.02;m.tri([s*hw,gy,gz],[s*hw,gy,-gz],[s*hw,ridge-.10,0],c.board,W,[s,0,0]);for(const t of [-1,1])m.brick([s*rw,ridge-rise/2-.03,t*run/2],[.03,0,0],[0,-rise/2,t*run/2],[0,run/L*.10,t*rise/L*.10],c.shutter,W)}
    for(let i=0;i<w*8;i++){const u=(R()-.5)*(w+.5);if(Math.abs(u-door)>.95)tuft(m,R,u,(R()<.7?1:-1)*(hd+.30+.10*R()),.10+.20*R(),mix(c.grass,c.grass2,R()),6)}for(let i=0;i<d*8;i++)tuft(m,R,(R()<.5?-1:1)*(hw+.30+.10*R()),(R()-.5)*d,.10+.20*R(),mix(c.grass,c.grass2,R()),6);
    return m.out}
  const MAKE={house:(p,c)=>house(p.at,c),rock:(p,c)=>rock(p.at,c),cedar:(p,c)=>cedar(p.at,c),drystone:(p,c)=>wall(p.at,c),meadow:(p,c)=>meadow(p.at,p.size,c)},kept=new Map();
  // the colours of a style (software/styles_data.js), as [r, g, b] from 0 to 1
  function colours(S){const hex=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255),q=k=>hex(S[k]),h=S.hills.map(hex),set=q('set'),paper=q('paper'),leaf=q('leaves'),ground=q('ground'),accent=q('accent'),wood=mix(mix(set,h[0],.35),[.42,.25,.15],.60);
    const green=mix(leaf,[.36,.46,.24],.30);return {stone:mix(mix(ground,paper,.34),h[1],.24),plaster:mix(paper,set,.22),wood,board:mix(wood,set,.35),door:mix(wood,h[0],.35),shutter:mix(hex(S.hero.coat),wood,.30),trim:mix(hex(S.hero.metal),set,.25),slate:mix(h[0],mix(h[1],paper,.25),.38),glow:mix(mix(q('sun'),accent,.10),[1,.66,.24],.62),
      bark:mix(wood,h[0],.30),needle:mix(green,h[0],.36),needle2:mix(green,q('sun'),.22),grass:mix(green,ground,.22),grass2:mix(green,q('sun'),.45),moss:mix(green,ground,.15),flower:paper,flower2:accent}}
  // everything of a scene that stands still, as one list of vertices, built once for each scene and style
  function build(props,S){const all=props.filter(p=>MAKE[p.kind]);if(!all.length)return null;const key=S.name+JSON.stringify(all.map(p=>[p.kind,p.at,p.size]));if(kept.has(key))return kept.get(key);
    const c=colours(S),parts=all.map(p=>MAKE[p.kind](p,c)),out=new Float32Array(parts.reduce((n,p)=>n+p.length,0));let i=0;for(const p of parts){out.set(p,i);i+=p.length}if(kept.size>5)kept.clear();kept.set(key,out);return out}
  root.KosikaCountry={build,colours,KINDS:Object.keys(MAKE)};
})(typeof window!=='undefined'?window:globalThis);
