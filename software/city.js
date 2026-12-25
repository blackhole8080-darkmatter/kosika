// Kosika's own city: hundreds of towers grown by rule from a seed, as one still mesh.
//
//   KosikaCity.build([x, y, z, clear, seed, tall], size)
//     x, y, z   the middle of the city and the height of its streets (below 0: the shot is up high)
//     clear     how far round the middle stays open, so a camera has room, in metres
//     tall      the usual height of a tower; size: how far the city runs
//   gives {tris, towers}: tris is ten numbers a corner (place, facing, three marks, kind 12), and
//   towers says where each stands ({x, z, w, d, y0, y1, turn}), nearest first, for the plain looks.
//   KosikaCity.spire([x, z, radius, drop], body, trim)   a temple spire to stand on, its top at height 0
//   KosikaCity.dressing([x, z, w, d, seed], colours, t)   what stands on that roof: pots, flags, banners, fire bowls
//   KosikaCity.terrace([x, z, w, d, drop], body, trim)   a carved rooftop with a rail and a small pavilion, its floor at 0
//
// The three marks are not a colour. They are the tower's own number, the kind of tower it is, and
// how high up it the corner sits; the style decides the colour from those and from the distance.
// Near towers get piers, ledges, pillars, ribbed domes and water tanks, and the closest ones balconies
// and roof edges too; far ones only the shape you can see. The style carves the windows and bands.
(function(root){
  const KIND=12, TAU=Math.PI*2;
  const hash=n=>{const s=Math.sin(n*127.1+311.7)*43758.5453;return s-Math.floor(s)};
  function maker(){const out=[];let mark=[0,0],kind=0,y0=0,span=1;
    const corner=(p,n)=>out.push(p[0],p[1],p[2],n[0],n[1],n[2],mark[0],mark[1],Math.max(0,Math.min(1,(p[1]-y0)/span)),KIND);
    const tri=(a,b,c)=>{const u=[b[0]-a[0],b[1]-a[1],b[2]-a[2]],v=[c[0]-a[0],c[1]-a[1],c[2]-a[2]];let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];const l=Math.hypot(...n);if(l<1e-9)return;n=n.map(x=>x/l);corner(a,n);corner(b,n);corner(c,n)};
    const quad=(a,b,c,d)=>{tri(a,b,c);tri(a,c,d)};
    // a ring of corners: n sides, or a box when it is given a width and a depth
    const ring=(cx,cz,y,r,n,turn)=>Array.from({length:n},(_,i)=>{const a=turn+i/n*TAU;return [cx+Math.sin(a)*r,y,cz+Math.cos(a)*r]});
    const rect=(cx,cz,y,w,d,turn)=>{const c=Math.cos(turn),s=Math.sin(turn);return [[-w/2,d/2],[w/2,d/2],[w/2,-d/2],[-w/2,-d/2]].map(([a,b])=>[cx+a*c+b*s,y,cz-a*s+b*c])};
    const wall=(A,B)=>{for(let i=0;i<A.length;i++){const j=(i+1)%A.length;quad(A[i],A[j],B[j],B[i])}};
    const lid=A=>{for(let i=1;i+1<A.length;i++)tri(A[0],A[i],A[i+1])};
    const box=(cx,cz,a,b,w,d,turn,w2,d2)=>{const T=rect(cx,cz,b,w2||w,d2||d,turn);wall(rect(cx,cz,a,w,d,turn),T);lid(T)};
    // a slab stood off a wall: a box that has an underside too, for ledges and balconies seen from below
    const slab=(cx,cz,a,b,w,d,turn)=>{box(cx,cz,a,b,w,d,turn);lid(rect(cx,cz,a,w,d,turn).reverse())};
    // a rib that follows a turned shape's rows at one angle, standing e off it, wide metres across
    const rib=(cx,cz,rows,ang,wide,e)=>{const s=Math.sin(ang),c=Math.cos(ang),at=(y,r,side,out)=>[cx+s*(r+out)+c*side*wide/2,y,cz+c*(r+out)-s*side*wide/2];
      for(let i=1;i<rows.length;i++){const [y,r]=rows[i-1],[v,q]=rows[i];quad(at(y,r,-1,e),at(y,r,1,e),at(v,q,1,e),at(v,q,-1,e));quad(at(y,r,-1,0),at(y,r,-1,e),at(v,q,-1,e),at(v,q,-1,0));quad(at(y,r,1,e),at(y,r,1,0),at(v,q,1,0),at(v,q,1,e))}};
    // a turned shape: rings of [height, radius] joined up
    const turned=(cx,cz,rows,n,turn)=>{let was=null;for(const [y,r] of rows){const now=ring(cx,cz,y,r,n,turn);if(was)wall(was,now);was=now}lid(was)};
    return {out,box,slab,rib,turned,tri,quad,start(id,type,a,b){kind=type;mark=[id,type/8];y0=a;span=Math.max(1,b-a)},
      // what the next pieces are: a wall with windows (0), plain stone such as a pier or a rail (1), or a tiled dome (-1)
      stone(how){mark=[mark[0],Math.max(0,kind+how*.3)/8]}}}
  const dome=(y,r,h,k=5)=>Array.from({length:k+1},(_,i)=>{const a=i/k*Math.PI/2;return [y+Math.sin(a)*h,Math.max(.05,Math.cos(a)*r)]});
  // a small open pavilion with its own dome, for the corners of a roof
  function pavilion(m,x,z,y,r){for(let i=0;i<4;i++){const a=i*TAU/4+TAU/8;m.box(x+Math.sin(a)*r*.7,z+Math.cos(a)*r*.7,y,y+r*1.5,r*.22,r*.22,0)}
    m.turned(x,z,[[y+r*1.5,r*1.15],[y+r*1.7,r*1.15],...dome(y+r*1.7,r*.9,r*1.0,3),[y+r*3.3,.04]],8,0)}
  // The mason's work on one block: piers up its corners, ledges on the floor lines the style draws
  // (every 3.3 metres), and close by, balconies with rails on brackets. tier 2 is close, 1 is near.
  const FLOOR=3.3;
  function dress(m,x,z,a,b,w,d,turn,R,tier){m.stone(1);dressed(m,x,z,a,b,w,d,turn,R,tier);m.stone(0)}
  function dressed(m,x,z,a,b,w,d,turn,R,tier){const c=Math.cos(turn),s=Math.sin(turn),at=(u,v)=>[x+u*c+v*s,z-u*s+v*c],pier=Math.min(1.5,.5+w*.05);
    for(const [i,j] of [[-1,-1],[1,-1],[1,1],[-1,1]]){const [px,pz]=at(i*w/2,j*d/2);m.box(px,pz,a,b-1,pier,pier,turn);if(tier>1)m.slab(px,pz,b-2.1,b-1,pier+.5,pier+.5,turn)}
    const every=2+Math.floor(R(50)*4);let k=Math.ceil((a+2)/FLOOR);for(;k*FLOOR<b-3;k++)if(((k%every)+every)%every===0)m.slab(x,z,k*FLOOR-.22,k*FLOOR+.12,w+.9,d+.9,turn);
    if(tier<2)return;
    // balconies climb the middle of a side; which sides, how wide and how often is the tower's own
    for(let side=0;side<4;side++){if(R(54+side)<.42)continue;const wide=(side%2?d:w)*(.30+.25*R(58+side)),off=(side%2?w:d)/2,step=1+Math.floor(R(62+side)*3),t2=turn+side*TAU/4,sc=Math.cos(t2),ss=Math.sin(t2),on=(u,v)=>[x+u*sc+v*ss,z-u*ss+v*sc];
      const top=b-2.6,from=Math.max(Math.ceil((a+4)/FLOOR),Math.ceil(top/FLOOR)-14);for(let f=from;f*FLOOR<top;f+=step){const y=f*FLOOR,[px,pz]=on(0,off+.65);m.slab(px,pz,y-.25,y+.05,wide,1.4,t2);
        const [rx,rz]=on(0,off+1.28);m.slab(rx,rz,y+.95,y+1.12,wide+.1,.16,t2);const n=Math.max(2,Math.round(wide/1.1));for(let i=0;i<=n;i++){const [qx,qz]=on(-wide/2+wide*i/n,off+1.28);m.box(qx,qz,y+.05,y+.95,.13,.13,t2)}
        for(const u of [-.36,.36]){const [bx,bz]=on(wide*u,off+.4);m.slab(bx,bz,y-.95,y-.25,.3,.8,t2)}}}}
  function tower(m,q,near,close){const {x,z,w,d,y0,y1,turn,id,type}=q,h=y1-y0,R=k=>hash(q.n*7.3+k*13.7);m.start(id,type,y0,y1);
    if(type===1){ // a round tower in bands, under a ribbed dome
      const r=w*.55,rows=[[y0,r*1.05]],bands=near?3+Math.floor(R(1)*3):2;for(let i=1;i<=bands;i++){const y=y0+h*.86*i/bands;rows.push([y-1.2,r],[y-1.2,r*1.09],[y,r*1.09],[y,r*(1-.03*i)])}
      const cap=dome(y0+h*.86,r*.86,h*.10+r*.35,near?5:3);m.turned(x,z,rows,near?18:10,turn);m.stone(-1);m.turned(x,z,[rows[rows.length-1],...cap],near?18:10,turn);m.stone(1);
      if(near){for(let i=0;i<18;i++)m.rib(x,z,i%2?cap.slice(0,5):cap,turn+i/18*TAU,i%2?.22:.42,.2); // the dome's ribs, then pillars up each band with an arcade's ledge half way
        for(let i=1;i<=bands;i++){const a=i===1?Math.max(y0,y0+h*.86/bands-46):y0+h*.86*(i-1)/bands,b=y0+h*.86*i/bands-1.2,rr=r*(1-.03*(i-1));for(let k=0;k<18;k++)m.rib(x,z,[[a,rr],[b,rr]],turn+k/18*TAU,k%3?.34:.8,k%3?.26:.5);
          const f=Math.round((a+b)/2/FLOOR)*FLOOR;if(b-a>9)for(let v=f-(close?2:0)*FLOOR;v<=f+(close?2:0)*FLOOR;v+=2*FLOOR)if(v>a+2&&v<b-2)m.turned(x,z,[[v-.5,rr],[v-.2,rr+.85],[v+.1,rr+.85],[v+.1,rr]],18,turn)}}
      if(near)m.turned(x,z,[[y1-1,r*.16],[y1+r*.3,r*.2],[y1+r*.45,r*.05],[y1+r*1.4,.05]],6,0);
    } else if(type===2){ // a temple spire: courses that lean in along a curve, a ribbed crown, a finial
      const r=w*.66,n=near?17:7,rows=[];const foot=y0+h*.32;m.box(x,z,y0,foot,w*1.25,w*1.25,turn);for(let i=0;i<n;i++){const u=i/n,v=(i+1)/n,s=1-Math.pow(u,2.1)*.80;rows.push([foot+(y1-foot)*u*.9,r*s*1.05],[foot+(y1-foot)*(u*.35+v*.65)*.9,r*s*1.03],[foot+(y1-foot)*(u*.35+v*.65)*.9,r*s*.94])}
      m.turned(x,z,rows,8,turn+TAU/16);m.stone(1);const cy=foot+(y1-foot)*.9,cr=r*.34;m.turned(x,z,[[cy-.2,cr*.6],[cy+cr*.2,cr],[cy+cr*.55,cr],[cy+cr*.8,cr*.5],[cy+cr*1.2,cr*.55],[cy+cr*1.5,cr*.16],[cy+cr*2.8,.05]],near?12:6,0);
      // each face carries a leaning buttress of its own courses, with a little arch-shaped boss on every third
      if(near){dress(m,x,z,y0,foot,w*1.25,w*1.25,turn,R,close?2:1);m.stone(1);for(let k=0;k<4;k++){const a=turn+k*TAU/4;m.rib(x,z,rows.map(([y,v])=>[y,v*.94]),a,r*.36,.75);m.rib(x,z,rows.map(([y,v])=>[y,v*.94]),a,r*.15,1.35);
        for(const e of [-1,1])m.rib(x,z,rows.map(([y,v])=>[y,v*.97]),a+e*TAU/16,.5,.35)}
        for(let k=0;k<8;k++)m.rib(x,z,[[cy+cr*.1,cr*.9],[cy+cr*.35,cr*1.05],[cy+cr*.65,cr*.9]],k/8*TAU,cr*.3,.16)}
      if(near)for(let k=0;k<4;k++){const a=turn+k*TAU/4+TAU/8,px=x+Math.sin(a)*w*.72,pz=z+Math.cos(a)*w*.72,pr=w*.17;m.turned(px,pz,[[foot,pr],[foot+pr*2,pr*.95],[foot+pr*4,pr*.6],[foot+pr*4.4,pr*.7],[foot+pr*4.8,pr*.2],[foot+pr*6.2,.05]],8,0)}
    } else if(type===3){ // a slab with ribs standing off its faces
      m.box(x,z,y0,y1,w,d,turn);const c=Math.cos(turn),s=Math.sin(turn);if(near){m.stone(1);const n=Math.max(3,Math.round(w/3.2));for(let i=0;i<=n;i++)for(const side of [-1,1]){const a=-w/2+w*i/n,b=side*(d/2+.35);m.box(x+a*c+b*s,z-a*s+b*c,y0,y1+(i%2?1.2:2.4),.7,.9,turn)}
        // sunshades, shelf over shelf between the ribs, in runs that skip a few floors
        const run=4+Math.floor(R(44)*5);for(let f=Math.ceil(Math.max(y0+3,y1-90)/FLOOR);f*FLOOR<y1-2;f++)if((((f%run)+run)%run)>1)for(const e of close?[0,FLOOR/2]:[0])m.slab(x,z,f*FLOOR+e-.12,f*FLOOR+e+.12,w-.3,d+1.3,turn);
        for(let k=1;k<=3;k++)m.box(x,z,y0+h*k/3.2,y0+h*k/3.2+1.1,w+2.2,d+2.2,turn);m.stone(0)}
      m.box(x,z,y1,y1+h*.05+1.5,w*.6,d*.6,turn);
    } else if(type===4){ // a hall with a great dome and four pavilions
      const deck=y0+h*.72;m.box(x,z,y0,deck,w*1.3,d*1.3,turn);if(near)dress(m,x,z,y0,deck,w*1.3,d*1.3,turn,R,close?2:1);if(near)m.box(x,z,deck-.4,deck+.9,w*1.42,d*1.42,turn);const r=Math.min(w,d)*.48;
      m.turned(x,z,[[deck,r*1.05],[deck+h*.07,r*1.05]],near?18:10,turn);m.stone(1);m.turned(x,z,[[deck+h*.07,r*1.05],[deck+h*.07,r*1.15],[deck+h*.085,r*1.15],[deck+h*.085,r]],near?18:10,turn);m.stone(-1);m.turned(x,z,[...dome(deck+h*.085,r*1.03,r*1.15,near?7:4),[deck+h*.085+r*1.6,.06]],near?18:10,turn);m.stone(1);
      if(near)for(let i=0;i<18;i++){m.rib(x,z,dome(deck+h*.085,r*1.03,r*1.15,7).slice(0,i%2?6:8),turn+i/18*TAU,i%2?.2:.45,.2);m.rib(x,z,[[deck,r*1.05],[deck+h*.07,r*1.05]],turn+i/18*TAU,.6,.35)}
      if(near){const c=Math.cos(turn),s=Math.sin(turn);for(const [a,b] of [[-1,-1],[1,-1],[1,1],[-1,1]]){const u=a*w*.55,v=b*d*.55;pavilion(m,x+u*c+v*s,z-u*s+v*c,deck+.9,w*.12)}}
    } else { // blocks stacked and stepping in, a cornice on each, and the clutter of a roof
      const n=type===5?2:2+Math.floor(R(2)*3);let y=y0,ww=w,dd=d,cx=x,cz=z;for(let i=0;i<n;i++){const top=i===n-1?y1:y+(y1-y)*(.45+.25*R(3+i));m.box(cx,cz,y,top,ww,dd,turn);if(near){m.stone(1);m.slab(cx,cz,top-.9,top+.35,ww+1.1,dd+1.1,turn);dress(m,cx,cz,y,top,ww,dd,turn,k=>R(k+i*17),close?2:1);
          m.stone(1);if(close){const nt=Math.round(ww/1.5),c=Math.cos(turn),s=Math.sin(turn);for(let k=0;k<nt;k++)for(const v of [-1,1]){const u=-ww/2+ww*(k+.5)/nt,e=v*(dd/2+.45);m.box(cx+u*c+e*s,cz-u*s+e*c,top+.35,top+1.15,.75,.35,turn)}}m.stone(0)}y=top;const pw=ww,pd=dd;ww*=.62+.22*R(8+i);dd*=.62+.22*R(12+i);cx+=(pw-ww)*(R(16+i)-.5)*.8*Math.cos(turn);cz-=(pw-ww)*(R(16+i)-.5)*.8*Math.sin(turn)}
      ww/=.75;dd/=.75;m.stone(1);if(near){for(let k=0;k<3;k++){const a=(R(20+k)-.5)*ww*.7,b=(R(24+k)-.5)*dd*.7,px=cx+a*Math.cos(turn)+b*Math.sin(turn),pz=cz-a*Math.sin(turn)+b*Math.cos(turn);
          if(R(28+k)<.45)m.turned(px,pz,[[y1,.9],[y1+2.2,.9],[y1+2.2,1.05],[y1+2.9,.12]],8,0);else m.box(px,pz,y1,y1+1.6+2*R(32+k),2+2*R(36+k),2,turn)}
        if(R(40)<.6)m.box(cx,cz,y1,y1+5+7*R(41),.22,.22,turn)}
      if(R(42)<.28)m.stone(-1),m.turned(cx,cz,[[y1,ww*.34],...dome(y1+ww*.1,ww*.36,ww*.4,near?5:3),[y1+ww*.75,.05]],near?14:8,0)}
  }
  // at may go on with two more numbers, how fast the city rises; the mesh is the same, so they are not read here
  function build(at,size){const [cx,base,cz,clear,seed,tall]=at,m=maker(),towers=[];let n=0;
    // streets on a grid that opens out with distance; every plot takes one tower
    for(const [from,to,cell] of [[0,150,19],[150,320,27],[320,1e4,42]]){const reach=Math.min(size,to);if(from>=size)break;const k=Math.ceil(reach/cell);
      for(let i=-k;i<=k;i++)for(let j=-k;j<=k;j++){const s=seed*97+i*157.3+j*61.7+cell,x=(i+.5+(hash(s)-.5)*.34)*cell,z=(j+.5+(hash(s+1)-.5)*.34)*cell,r=Math.hypot(x,z);if(r<from||r>=reach)continue;
        const w=cell*(.42+.30*hash(s+2)),d=cell*(.42+.30*hash(s+3));if(r-Math.hypot(w,d)*.75<clear)continue;
        const quarter=.5+.5*Math.sin(x*.021+seed)*Math.cos(z*.018-seed*1.7),y1=base+tall*(.34+.40*hash(s+4)+.62*quarter*hash(s+5)+.55*Math.pow(hash(s+6),6))*(1+.35*Math.min(1,r/320)),v=hash(s+7);
        towers.push({x:cx+x,z:cz+z,w,d,y0:base,y1,turn:(hash(s+8)<.7?0:Math.floor(hash(s+9)*4)*.26)+.12*Math.sin(x*.01+z*.013),id:hash(s+10),type:v<.36?0:v<.50?1:v<.66?2:v<.82?3:v<.90?4:5,r,n:n++})}}
    towers.sort((a,b)=>a.r-b.r);for(const q of towers)tower(m,q,q.r<170,q.r<95);
    // the streets, and ropeways slung from roof to roof with their cars
    m.start(.5,7,base,base+tall);const g=size;for(let i=0;i<24;i++){const a=i/24*TAU,b=(i+1)/24*TAU;m.tri([cx,base,cz],[cx+Math.sin(a)*g,base,cz+Math.cos(a)*g],[cx+Math.sin(b)*g,base,cz+Math.cos(b)*g])}
    const high=towers.filter(q=>q.r<230&&q.y1>base+tall*.75);for(let i=0;i+7<high.length&&i<42;i+=3){const a=high[i],b=high[(i*5+7)%high.length],L=Math.hypot(a.x-b.x,a.z-b.z);if(L<30||L>170)continue;
      // a line that would cross the open middle is left out
      const u=Math.max(0,Math.min(1,((cx-a.x)*(b.x-a.x)+(cz-a.z)*(b.z-a.z))/(L*L)));if(Math.hypot(a.x+(b.x-a.x)*u-cx,a.z+(b.z-a.z)*u-cz)<clear)continue;
      m.start(hash(i+.5),6,base,base+tall);const p=k=>[a.x+(b.x-a.x)*k,a.y1+(b.y1-a.y1)*k-Math.sin(k*Math.PI)*L*.06,a.z+(b.z-a.z)*k],N=12;for(let k=0;k<N;k++){const A=p(k/N),B=p((k+1)/N),t=.11;m.quad([A[0],A[1]-t,A[2]],[B[0],B[1]-t,B[2]],[B[0],B[1]+t,B[2]],[A[0],A[1]+t,A[2]])}
      for(const k of [.3,.62]){const c=p(k);m.box(c[0],c[2],c[1]-3.4,c[1]-1.2,2.6,1.8,Math.atan2(b.x-a.x,b.z-a.z));m.box(c[0],c[2],c[1]-1.2,c[1],.16,.16,0)}}
    return {tris:new Float32Array(m.out),towers}}
  // A spire to stand on: a round platform at height 0 on a lotus, over ribbed stone rings that widen
  // as they go down, and then the temple's own curved tower. at: [x, z, radius of the platform, drop]
  function spire(at,body,trim){const [x,z,r,drop]=at,out=[],n=48;
    const ring=(y,rad,rib)=>Array.from({length:n+1},(_,i)=>{const a=i/n*TAU,q=rad*(1+rib*(Math.abs(Math.cos(a*8))-.6));return [x+Math.sin(a)*q,y,z+Math.cos(a)*q]});
    const band=(rows,col,rib=0)=>{for(let k=1;k<rows.length;k++){const A=ring(rows[k-1][0],rows[k-1][1],rib),B=ring(rows[k][0],rows[k][1],rib),dy=rows[k-1][0]-rows[k][0],dr=rows[k][1]-rows[k-1][1],l=Math.hypot(dy,dr)||1;
      for(let i=0;i<n;i++){const N=j=>{const a=j/n*TAU+(rib?rib*3.2*Math.sin(a16(j))*Math.sign(Math.cos(j/n*TAU*8)||1):0);return [Math.sin(a)*dy/l,dr/l,Math.cos(a)*dy/l]},put=(p,q)=>out.push(...p,...q,...col,11);put(A[i],N(i));put(B[i],N(i));put(B[i+1],N(i+1));put(A[i],N(i));put(B[i+1],N(i+1));put(A[i+1],N(i+1))}}};
    const a16=j=>j/n*TAU*8;
    band([[0,.001],[0,r]],trim);band([[0,r],[-.16,r]],trim);band([[-.16,r],[-.16,r*.93],[-.34,r*.93],[-.34,r*.80]],body);
    band([[-.34,r*.84],[-.9,r*.62],[-1.3,r*.34]],body,.10);
    let y=-1.3,w=r*.34,k=0;const grow=[.78,1.0,1.28,1.6];for(const g of grow){const R=r*g,h=R*.62,rows=[];for(let i=0;i<=8;i++){const a=i/8*Math.PI;rows.push([y-h*(1-Math.cos(a))/2,w*.9+(R-w*.9)*Math.pow(Math.sin(a),.7)])}band(rows,k%2?trim:body,.09);y-=h;w=R*.55;band([[y,w],[y-R*.10,w]],k%2?body:trim);y-=R*.10;k++}
    const top=y,rows=[];for(let i=0;i<=16;i++){const u=i/16,q=r*1.0+(r*3.4-r*1.0)*Math.pow(u,.62),v=top-(drop+top)*u;rows.push([v,q],[v-.02,q*1.05],[v-(drop+top)/16*.35,q*1.05],[v-(drop+top)/16*.36,q])}band(rows,body);
    return new Float32Array(out)}
  // A rooftop to live on: a tiled floor at height 0 behind a low pierced rail, a domed pavilion in the
  // far right corner, and the carved walls of the house going down. at: [x, z, width, depth, drop]
  function terrace(at,body,trim){const [x,z,w,d,drop]=at,m=maker(),H=.52,hw=w/2,hd=d/2;
    m.start(0,0,-drop,3);const plain=()=>m.stone(0),fine=()=>m.stone(1);
    plain();m.box(x,z,-.5,0,w,d,0);
    // the floor's border and its middle, a finger proud of the tiles
    fine();for(const s of [-1,1]){m.box(x,z+s*(hd-.62),0,.006,w-1.1,.10,0);m.box(x+s*(hw-.62),z,0,.006,.10,d-1.1,0)}
    for(let i=0;i<16;i++){const a=i/16*TAU,b=(i+1)/16*TAU,p=(q,r)=>[x+Math.sin(q)*r,.007,z+Math.cos(q)*r];for(const [r,q] of [[.62,.72],[1.02,1.07]])m.quad(p(a,r),p(a,q),p(b,q),p(b,r));if(i%2)m.tri(p(a,.60),p((a+b)/2,.96),p(b,.60))}
    // the rail: posts with bud tops, a coping, and little pillars between
    for(const [len,side,turn] of [[w,hd,0],[w,-hd,0],[d,hw,1],[d,-hw,1]]){const on=(u,v)=>turn?[x+side+v,z+u]:[x+u,z+side+v],n=Math.max(2,Math.round(len/1.6)),put=(u,a,b,p,q)=>{const [cx,cz]=on(u,0);m.slab(cx,cz,a,b,turn?q:p,turn?p:q,0)};
      plain();put(0,0,.10,len,.20);fine();put(0,H-.09,H,len,.24);
      for(let i=0;i<=n;i++){const u=-len/2+len*i/n,[cx,cz]=on(u,0);plain();put(u,0,H+.14,.26,.26);fine();put(u,H+.14,H+.20,.34,.34);m.turned(cx,cz,[[H+.20,.07],[H+.26,.13],[H+.36,.12],[H+.46,.03],[H+.52,.004]],10,0);
        if(i<n)for(let k=1;k<6;k++){const [px,pz]=on(u+len/n*k/6,0);plain();m.turned(px,pz,[[.10,.055],[.16,.035],[.26,.060],[.36,.035],[H-.09,.055]],7,0)}}}
    // the pavilion: four pillars, a deep eave and a ribbed dome
    const px=x+hw-1.35,pz=z-hd+1.35,r=.92;plain();m.box(px,pz,0,.16,r*2.5,r*2.5,0);
    for(const [a,b] of [[-1,-1],[1,-1],[1,1],[-1,1]]){const u=px+a*r,v=pz+b*r;plain();m.turned(u,v,[[.16,.13],[.34,.13],[.40,.08],[1.9,.070],[2.0,.13],[2.12,.15]],10,0);fine();m.turned(u,v,[[.40,.10],[.46,.10]],10,0);m.turned(u,v,[[1.78,.095],[1.84,.095]],10,0)}
    plain();m.slab(px,pz,2.10,2.30,r*2.4,r*2.4,0);fine();m.slab(px,pz,2.30,2.38,r*3.1,r*3.1,0);plain();
    const D=dome(2.52,r*1.02,r*.95,8);m.turned(px,pz,[[2.38,r*1.06],[2.52,r*1.06],...D],24,0);fine();for(let i=0;i<12;i++)m.rib(px,pz,D.slice(0,8),i/12*TAU,.05,.025);
    m.turned(px,pz,[[2.50+r*.95,.12],[2.58+r*.95,.17],[2.66+r*.95,.06],[2.74+r*.95,.10],[3.05+r*.95,.005]],10,0);
    // the house below: a cornice on brackets, then storeys with piers and ledges
    plain();m.slab(x,z,-.62,-.30,w+.9,d+.9,0);fine();m.slab(x,z,-.74,-.62,w+.6,d+.6,0);
    plain();m.box(x,z,-drop,-.5,w-.3,d-.3,0);for(const [len,side,turn] of [[w,hd,0],[w,-hd,0],[d,hw,1],[d,-hw,1]]){const n=Math.round(len/1.1),far=side+Math.sign(side)*.12;
      for(let i=0;i<=n;i++){const u=(-len/2+len*i/n)*.97;fine();m.slab(turn?x+far:x+u,turn?z+u:z+far,-1.15,-.74,.22,.22,0);if(i%2===0){plain();m.box(turn?x+side:x+u,turn?z+u:z+side,-drop,-1.15,.34,.34,0)}}}
    fine();for(let y=-3.6;y>-drop+1&&y>-40;y-=3.3)m.slab(x,z,y-.16,y+.10,w+.35,d+.35,0);
    // marks become the shot's two stone colours; 11 is a set piece
    const o=new Float32Array(m.out);for(let i=0;i<o.length;i+=10){const c=o[i+7]>.01?trim:body;o[i+6]=c[0];o[i+7]=c[1];o[i+8]=c[2];o[i+9]=11}return o}
  // What stands on a lived-in roof: clusters of pots with leaves, low fire bowls, jars, a stack of
  // crates, and poles with cords of little flags between them and two long banners, all along three
  // sides (-x, -z, +z) so the middle stays clear. at: [x, z, width, depth, seed] of the roof.
  // c: {stone, trim, clay, cloth, cloth2, wood}. Cloth moves with t; the rest is made once.
  const stood={};
  function dressing(at,c,t){const [x,z,w,d,seed]=at,hw=w/2-.75,hd=d/2-.75,h=(...k)=>{const s=Math.sin(k.reduce((a,b,i)=>a+b*(12.9898+i*65.31),seed*7.13+.7))*43758.5453;return s-Math.floor(s)};
    const key=JSON.stringify([at,c]),poles=[[-hw,-hd],[-hw,-hd*.33],[-hw,hd*.36],[-hw,hd],[-hw*.18,-hd],[-hw*.18,hd]].map(([a,b])=>[x+a,z+b,2.75+.35*h(a,b)]);
    const V=(o,p,n,col,k)=>o.push(p[0],p[1],p[2],n[0],n[1],n[2],col[0],col[1],col[2],k),face=(o,a,b,e,col,k)=>{const u=b.map((v,i)=>v-a[i]),v=e.map((q,i)=>q-a[i]);let n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];const l=Math.hypot(...n)||1;n=n.map(q=>q/l);V(o,a,n,col,k);V(o,b,n,col,k);V(o,e,n,col,k)},both=(o,a,b,e,col,k)=>{face(o,a,b,e,col,k);face(o,a,e,b,col,k)};
    if(!stood[key]){const o=[],piece=(col,f)=>{const m=maker();m.start(0,0,1,3);f(m);for(let i=0;i<m.out.length;i+=10)V(o,m.out.slice(i,i+3),m.out.slice(i+3,i+6),col,11)};
      for(const [px,pz,H] of poles){piece(c.stone,m=>m.box(px,pz,0,.22,.34,.34,0,.26,.26));piece(c.wood,m=>m.turned(px,pz,[[.2,.045],[H,.032]],7,0));piece(c.trim,m=>m.turned(px,pz,[[H,.03],[H+.05,.075],[H+.12,.06],[H+.24,.004]],8,0))}
      const pot=(px,pz,r,k)=>{const H=r*1.7;piece(k%3===1?c.stone:c.clay,m=>m.turned(px,pz,[[0,r*.62],[H*.35,r*.98],[H*.66,r],[H*.86,r*.74],[H*.90,r*.92],[H,r*.92]],14,0));piece(c.trim,m=>m.turned(px,pz,[[H*.50,r*1.02],[H*.56,r*1.025]],14,0));
          const n=16+Math.round(h(k,3)*10),tall=r*(2.2+h(k,4)*2.2);for(let i=0;i<n;i++){const a=i*2.399+h(k,i),q=.25+.75*h(k,i,2),len=tall*(.55+.45*q),out=r*(.35+1.5*(1-q*.5)*h(k,i,5)),s=[Math.sin(a),Math.cos(a)],b=[px+s[0]*r*.3,H*.95,pz+s[1]*r*.3],m=[px+s[0]*out*.7,H+len*.62,pz+s[1]*out*.7],e=[px+s[0]*out*1.35,H+len*.80,pz+s[1]*out*1.35],wd=r*(.16+.14*h(k,i,7)),l=[m[0]+s[1]*wd,m[1],m[2]-s[0]*wd],g=[m[0]-s[1]*wd,m[1],m[2]+s[0]*wd];both(o,b,l,g,c.clay,8);both(o,l,e,g,c.clay,8)}};
      let k=0;for(const [cx,cz] of [[-hw+.15,-hd+.95],[-hw+.1,hd-1.0],[-hw+.05,hd*.06],[-hw*.55,-hd+.1],[hw*.32,-hd+.05],[-hw*.6,hd-.05],[hw*.30,hd]])for(let i=0;i<3;i++){const r=[.27,.19,.14][i]*(.85+.35*h(k,1)),a=h(k,2)*6.28+i*2.1;pot(x+cx+(i?Math.sin(a)*.42:0),z+cz+(i?Math.cos(a)*.42:0),r,k++)}
      for(const b of bowls(at)){piece(c.stone,m=>m.turned(b[0],b[1],[[0,.42],[.07,.42],[.10,.30],[.14,.34],[.30,.52],[.34,.52],[.34,.44],[.20,.30]],18,0));piece(c.trim,m=>m.turned(b[0],b[1],[[.25,.475],[.29,.515]],18,0))}
      const crate=(cx,cz,y,s,a)=>{piece(c.wood,m=>m.box(cx,cz,y,y+s,s,s,a));piece(c.clay,m=>{for(const e of [.02,s-.09])m.slab(cx,cz,y+e,y+e+.07,s*1.05,s*1.05,a)})};
      crate(x-hw+.2,z-hd*.62,0,.55,.2);crate(x-hw+.25,z-hd*.62+.62,0,.46,-.3);crate(x-hw+.22,z-hd*.62+.1,.55,.40,.6);
      stood[key]=o}
    const o=stood[key].slice();
    // cords of flags: each hangs from a sagging line and swings about it
    for(const [i,j] of [[0,1],[1,2],[2,3],[0,4],[3,5]]){const [ax,az,ah]=poles[i],[bx,bz,bh]=poles[j],L=Math.hypot(bx-ax,bz-az),n=Math.round(L/.30),P=u=>[ax+(bx-ax)*u,(ah-.08)+(bh-ah)*u-.42*4*u*(1-u)+.03*Math.sin(t*2.1+i+u*3),az+(bz-az)*u],s=[-(bz-az)/L,(bx-ax)/L];
      for(let q=0;q<n;q++){const u=(q+.12)/n,v=(q+.88)/n,A=P(u),B=P(v),sw=.10*Math.sin(t*4.3+q*.9+i*2)+.07,m=[(A[0]+B[0])/2+s[0]*sw,(A[1]+B[1])/2-.27,(A[2]+B[2])/2+s[1]*sw];both(o,A,B,m,[c.cloth,c.trim,c.cloth2][(q+i)%3],11);const C=P(q/n),D=P((q+1)/n);both(o,C,D,[D[0],D[1]-.018,D[2]],c.wood,11);both(o,C,[D[0],D[1]-.018,D[2]],[C[0],C[1]-.018,C[2]],c.wood,11)}}
    // two long banners off the inner poles: cloth with a border and a round mark, rolling in the wind
    for(const i of [1,2]){const [px,pz,H]=poles[i],W=.62,T=H-.35,R=30,Q=16,at2=(u,v)=>{const a=v*v;return [px+.06+a*(.16+.10*Math.sin(t*3.1+v*5+i))+.045*Math.sin(v*7-t*4.4+u*2+i),T-v*1.85-.12*(1-Math.abs(u-.5)*2)*(v>.99?1:0),pz+(i===1?1:-1)*(.05+u*W)+.05*a*Math.sin(t*2.2+i)]};
      for(let r=0;r<R;r++)for(let q=0;q<Q;q++){const u=q/Q,v=r/R,A=at2(u,v),B=at2(u+1/Q,v),C=at2(u+1/Q,v+1/R),D=at2(u,v+1/R),edge=q<2||q>Q-3||r<2||r>R-3,mark=Math.hypot((u+.5/Q-.5)*W,(v+.5/R-.42)*1.85),col=edge||mark<.20&&mark>.11||mark<.05?c.trim:i===1?c.cloth:c.cloth2;both(o,A,B,C,col,11);both(o,A,C,D,col,11)}
      both(o,[px,T+.03,pz],[px,T+.03,pz+(i===1?1:-1)*(W+.12)],[px,T,pz+(i===1?1:-1)*(W+.12)],c.wood,11)}
    return o}
  // where the low fire bowls stand, so that fire can be put in them
  function bowls(at){const [x,z,w,d]=at;return [[x-w/2+1.7,z-d*.20],[x-w/2+1.7,z+d*.24]]}
  root.KosikaCity={build,spire,terrace,dressing,bowls,KIND};
})(typeof window!=='undefined'?window:globalThis);
