// Kosika Face renderer: draws a face that std/face_planes.kos built.
//
// Kosika decides the structure (the head's table of rows, the forms on it,
// the expression, hair, beard and jewellery, all checked against the canon).
// This file only draws it: a smooth head surface from the rows and forms,
// seen from any turn and tilt, painted in cel bands (light, shadow, deep
// shadow) with a rim light, hair with a sheen band, and inked lines that are
// thick in shadow and thin in the light, tapered at both ends.
//
//   KosikaFace.draw(ctx, spec, {x, y, w, h})   paints one portrait
//   KosikaFace.measure(spec)                    measures the built head (for checks)
(function (G) {
  'use strict';
  const R = Math.PI / 180;
  const SKIN = {
    fair: { l: '#f3d2b8', s: '#c98f88', d: '#8e5a66', b: '#ec9f8c', lip: '#c86f72' },
    wheat: { l: '#e8ba91', s: '#b27660', d: '#7a4a4e', b: '#de8c6e', lip: '#b35f58' },
    brown: { l: '#cc9066', s: '#8f5546', d: '#5c3239', b: '#c06e52', lip: '#97494a' },
    dark: { l: '#9c6648', s: '#633a31', d: '#3b2026', b: '#94503b', lip: '#6f3332' },
    deep: { l: '#744935', s: '#472921', d: '#2a1618', b: '#6c3a2b', lip: '#562827' }
  };
  const HAIR = { l: '#4a3830', m: '#2a1f1b', s: '#120c0b', spec: '#8f7a6e' };
  const CLOTH = { red: ['#b8352c', '#6c191c'], saffron: ['#e48c2b', '#984a18'], indigo: ['#43489a', '#1f204f'], white: ['#ece5d8', '#a29789'], black: ['#2d2629', '#110e10'], green: ['#3f7d4c', '#1c3f27'], gold: ['#dcab3d', '#86601f'] };
  const GOLD = ['#ffd77a', '#c8922e', '#6e4512'];
  const LIGHTS = {
    dusk: { key: [-0.8, 0.45, 0.42], keyC: '#ffd7a3', rim: [0.85, 0.22, -0.48], rimC: '#8fd0ff', bg: ['#e07a3f', '#3a1d33', '#140b18'], tint: 'rgba(255,170,110,0.10)', amb: '#5a2f5e' },
    night: { key: [0.78, 0.35, 0.5], keyC: '#b5c8ff', rim: [-0.85, 0.15, -0.5], rimC: '#ffae55', bg: ['#2b4a86', '#141a38', '#06070f'], tint: 'rgba(90,120,255,0.10)', amb: '#1d2a5c' },
    day: { key: [-0.65, 0.55, 0.5], keyC: '#fff4e2', rim: [0.75, 0.3, -0.6], rimC: '#ffffff', bg: ['#e9eef2', '#9fb6cc', '#5f7a96'], tint: 'rgba(255,255,255,0.0)', amb: '#6d6a90' }
  };

  // ---------- small maths ----------
  const norm = (v) => { const l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
  const lerp = (a, b, t) => a + (b - a) * t;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const spow = (v, p) => Math.sign(v) * Math.pow(Math.abs(v), p);
  const hex = (c) => [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)];
  const mix = (a, b, t) => { const x = hex(a), y = hex(b); return '#' + [0, 1, 2].map(i => Math.round(lerp(x[i], y[i], clamp(t, 0, 1))).toString(16).padStart(2, '0')).join(''); };
  // colour c with light h screened over it at strength a
  const screenMix = (c, h, a) => { const x = hex(c), y = hex(h); return '#' + [0, 1, 2].map(i => Math.round(lerp(x[i], 255 - (255 - x[i]) * (255 - y[i]) / 255, a)).toString(16).padStart(2, '0')).join(''); };
  const rgba = (c, a) => { const x = hex(c); return `rgba(${x[0]},${x[1]},${x[2]},${a})`; };
  function hash(i) { const n = Math.sin(i * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n); }
  function interp(table, x) { // [[x, y]...] ascending x
    if (x <= table[0][0]) return table[0][1];
    for (let i = 0; i < table.length - 1; i++) if (x <= table[i + 1][0]) { const t = (x - table[i][0]) / (table[i + 1][0] - table[i][0]); return lerp(table[i][1], table[i + 1][1], smooth(0, 1, t) * 0.5 + t * 0.5); }
    return table[table.length - 1][1];
  }

  // ---------- the head surface, from Kosika's rows and forms ----------
  function headModel(spec) {
    const rows = spec.rows;
    const e = spec.expression, d = spec.dials;
    const mouthY = -0.59 + e.corners * 0.0;
    function row(y) {
      let i = 0;
      while (i < rows.length - 2 && rows[i + 1][0] > y) i++;
      const a = rows[i], b = rows[i + 1], p0 = rows[Math.max(0, i - 1)], p3 = rows[Math.min(rows.length - 1, i + 2)];
      const t = clamp((a[0] - y) / (a[0] - b[0]), 0, 1), t2 = t * t, t3 = t2 * t;
      const cr = (k) => Math.max(0, 0.5 * ((2 * a[k]) + (-p0[k] + b[k]) * t + (2 * p0[k] - 5 * a[k] + 4 * b[k] - p3[k]) * t2 + (-p0[k] + 3 * a[k] - 3 * b[k] + p3[k]) * t3));
      return [cr(1), cr(2), cr(3)];
    }
    // the nose: the central nose rows make one continuous ridge (bridge to tip),
    // so its profile is a clean line; the wings are separate forms
    const ridge = spec.bumps.filter(b => b[5] === 1 && b[0] === 0).sort((a, b) => b[1] - a[1]);
    function noseAt(th, y) {
      if (!ridge.length) return 0;
      const top = ridge[0], tip = ridge[ridge.length - 1];
      let amt, wid;
      if (y > top[1]) { amt = top[4] * Math.max(0, 1 - ((y - top[1]) / top[3]) ** 2); wid = top[2]; }
      else if (y < tip[1]) { const k = Math.max(0, 1 - ((tip[1] - y) / (tip[3] * 0.9)) ** 2); amt = tip[4] * Math.sqrt(k); wid = tip[2]; }
      else { let i = 0; while (ridge[i + 1][1] > y) i++; const a = ridge[i], b = ridge[i + 1], t = (a[1] - y) / (a[1] - b[1]); amt = lerp(a[4], b[4], t); wid = lerp(a[2], b[2], t); }
      const u = th / wid, q = 1 - u * u;
      return q > 0 ? amt * Math.pow(q, 1.2) : 0;
    }
    function bumpAt(th, y) {
      let out = [0, 0, 0], nose = noseAt(th, y), dent = 0;
      for (const b of spec.bumps) {
        if (b[5] === 1 && b[0] === 0) continue;
        let dth = th - b[0]; if (dth > 180) dth -= 360; if (dth < -180) dth += 360;
        const u = dth / b[2], v = (y - b[1]) / b[3], q = 1 - u * u - v * v;
        if (q <= 0) continue;
        const w = (b[5] === 1 ? Math.pow(q, 1.25) : q * q) * b[4];
        if (b[5] === 1) nose = Math.max(nose, w);
        else if (b[5] === 2) out[0] += Math.sign(b[0]) * w;
        else { out[2] += w; if (w < 0) dent += -w; }
      }
      return { radial: out[2], lateral: out[0], nose, dent };
    }
    const drop = e.open * 0.15;
    // th in degrees round the head, y the height on the bare head (before the jaw opens)
    function surf(th, y, lift = 0) {
      const [W, F, B] = row(y);
      const s = Math.sin(th * R), c = Math.cos(th * R);
      const sx = spow(s, 0.85), cz = spow(c, 0.85);
      let p = [W * sx, y, (c >= 0 ? F : B) * cz];
      const n0 = norm([sx * (W > 0.01 ? 1 / W : 1), 0, cz * (1 / Math.max(0.05, c >= 0 ? F : B))]);
      const bm = bumpAt(th, y);
      p = add(p, n0, bm.radial + lift);
      p[0] += bm.lateral;
      p[2] += bm.nose;
      // the jaw opens below the mouth line, at the front of the head
      if (drop > 0 && y < mouthY - 0.004) {
        const k = smooth(mouthY - 0.004, mouthY - (e.name==='alarm'?.088:.016), y) * clamp(Math.cos(th * R) * 1.6, 0, 1);
        p[1] -= drop * k; p[2] -= drop * 0.25 * k;
      }
      return p;
    }
    // the normal from neighbouring points on the surface
    function normal(th, y, k = 1) {
      const a = surf(th - 2.4 * k, y), b = surf(th + 2.4 * k, y), c = surf(th, y + 0.024 * k), dd = surf(th, y - 0.024 * k);
      let n = norm(cross(add(b, a, -1), add(c, dd, -1)));
      const p = surf(th, y);
      if (dot(n, [p[0], 0, p[2]]) < 0 && Math.abs(y) < 0.98) n = n.map(v => -v);
      return n;
    }
    // Is p shadowed by the head itself (the nose, the brow, the chin) from a
    // light coming from direction l? March toward the light and see whether
    // the path goes inside the head.
    function shadowed(p, l) {
      for (let t = 0.035; t < 0.6; t += 0.035) {
        const q = add(p, l, t);
        if (q[1] > 0.99 || q[1] < -0.99) continue;
        const th = Math.atan2(q[0], q[2]) / R;
        const sp = surf(th, q[1]);
        if (Math.hypot(q[0], q[2]) < Math.hypot(sp[0], sp[2]) - 0.006) return true;
      }
      return false;
    }
    return { row, bumpAt, surf, normal, mouthY, shadowed };
  }

  function thetas() {
    const t = [];
    for (let a = -180; a < -100; a += 10) t.push(a);
    for (let a = -100; a < -40; a += 4) t.push(a);
    for (let a = -40; a < 40; a += 2) t.push(a);
    for (let a = 40; a < 100; a += 4) t.push(a);
    for (let a = 100; a <= 180; a += 10) t.push(a);
    return t;
  }
  function heights() {
    const y = [];
    for (let v = 1.0; v > 0.5; v -= 0.06) y.push(v);
    for (let v = 0.5; v > -1.0; v -= 0.022) y.push(v);
    y.push(-1.0);
    return y;
  }

  // Rigid coordinate frames for the head on the neck and the bust on its base.
  // Point rotates around the joint; vector has no translation (normals/lights).
  function joint(pivot, yaw=0, pitch=0, roll=0) {
    const [cy,sy,cp,sp,cr,sr]=[Math.cos(yaw*R),Math.sin(yaw*R),Math.cos(pitch*R),Math.sin(pitch*R),Math.cos(roll*R),Math.sin(roll*R)];
    const x=[cr*cy-sr*sp*sy,sr*cy+cr*sp*sy,-cp*sy];
    const y=[-sr*cp,cr*cp,sp], z=[cr*sy+sr*sp*cy,sr*sy-cr*sp*cy,cp*cy];
    const vector=([a,b,c])=>[x[0]*a+y[0]*b+z[0]*c,x[1]*a+y[1]*b+z[1]*c,x[2]*a+y[2]*b+z[2]*c];
    const inverse=v=>[dot(v,x),dot(v,y),dot(v,z)];
    return {vector,inverse,point:p=>add(pivot,vector(add(p,pivot,-1))),unpoint:p=>add(pivot,inverse(add(p,pivot,-1)))};
  }
  function bustPose(pose) {
    if(!pose || !['turn','nod','tilt','shoulders'].some(k=>pose[k]))return null;
    const {rig,turn,nod,tilt,shoulders}=pose, xyz=({x,y,z})=>[x,y,z];
    const head=joint(xyz(rig.head_pivot),turn,nod,tilt), body=joint(xyz(rig.torso_pivot),shoulders);
    return {head,body,neck:p=>{
      const w=smooth(rig.neck_lo,rig.neck_hi,p[1]);
      if(w<=0)return p;if(w>=1)return head.point(p);
      const q=head.point(p);return p.map((v,i)=>lerp(v,q[i],w));
    }};
  }

  // The sleeves share a single sampled tube across each elbow. A short blend
  // around the hinge turns its rings gradually instead of leaving a joint seam.
  const iraShoulderWidth=d=>1.35+d.mass*.62-d.female*.23;
  function iraArmFrame(g,width,side,upper){
    const arm=side<0?'left':'right', root=[side*width*g.shoulder_fraction,g.shoulder_height,g.shoulder_depth];
    const lift=joint(root,0,upper.stride?.[arm]??0,side*(10+upper[arm+'Lift']));
    const elbow=joint(add(root,[0,-g.upper,0]),0,-upper[arm+'Bend']);
    return {arm,root,lift,elbow};
  }
  function addIraSleeves(upper,width,vertex,mesh,cloth,bw,full,cel,mat) {
    const g=upper.rig, len=g.upper+g.fore, angles=Array.from({length:37},(_,i)=>i*Math.PI/18);
    for(const side of [-1,1]){
      const {arm,root,lift,elbow}=iraArmFrame(g,width,side,upper);
      const shape=[[-.34,.038],[-.24,.25],[-.08,.40],[.22,.425],[.68,.33],[g.upper,.27],[g.upper+.35,.24],[len-.13,.225],[len,.205],[len+.055,.02]];
      const point=(a,t)=>{
        const radius=interp(shape,t)*(1+.048*Math.sin(2*a+t*8)+.027*Math.cos(5*a-t*5));
        const p=add(root,[Math.sin(a)*radius,-t,Math.cos(a)*radius*.95]);
        const w=smooth(g.upper-.26,g.upper+.26,t);
        if(w<=0)return lift.point(p);
        const q=elbow.point(p);return lift.point(p.map((v,i)=>lerp(v,q[i],w)));
      };
      const strips=Math.ceil((len+.395)/.057);
      const grid=Array.from({length:strips+1},(_,i)=>{
        const t=lerp(-.34,len+.055,i/strips);
        return angles.map(a=>{
          const p=point(a,t), da=add(point(a+.018,t),point(a-.018,t),-1),dt=add(point(a,t+.009),point(a,t-.009),-1);
          const v=vertex(p,norm(cross(dt,da)),{t});
          const crease=cel?Math.max(0,Math.cos(3*a+9*t))**6*smooth(g.upper-.44,g.upper,t)*smooth(g.upper+.42,g.upper+.13,t):0;
          v.sh=cel?v.lam-cel.fold*crease:v.lam;
          if(mat){
            // Tension accents fan out from the bent elbow, in sleeve coordinates.
            const bend=Math.abs(upper[arm+'Bend'])/100;
            const u=t-g.upper-.09*Math.cos(2*a), wave=Math.cos(18*u+2*a);
            const gain=smooth(.00,mat.bend,bend)*smooth(.48,.12,Math.abs(u));
            v.material=mat.fabric*(.10+gain)-Math.abs(1-wave)*.27;
            v.material=Math.min(v.material,gain-.23,v.lam+.22);
          }
          return v;
        });
      });
      mesh(grid,q=>{
        const t=(q[0].t+q[2].t)/2, cuff=t>len-.235&&t<len-.125;
        if(bw)return {inkCut:cuff?-.7:cel?cel.sleeve:.29,material:Boolean(mat&&!cuff),sceneFabric:!cuff};
        return cuff?{l:'#d8ba7f',s:'#876346',d:'#56402e'}:{l:cloth[0],s:cloth[1],d:'#0e1725'};
      },{line:full?3.5:2.3,celContour:Boolean(cel)});
      if(full)addIraHand(full,arm,side,root,lift,elbow,len,vertex,mesh,bw);
    }
  }

  // Small sampled volumes for the add-on hands and boots. All points use
  // character space, then the same transformed normal and depth as the torso.
  function iraLoft(mesh,vertex,point,lo,hi,rows,sides,color,line=2.2,clip=null) {
    const grid=Array.from({length:rows+1},(_,i)=>{
      const t=lerp(lo,hi,i/rows);
      return Array.from({length:sides+1},(_,j)=>{
        const a=j*2*Math.PI/sides,p=point(a,t),da=add(point(a+.016,t),point(a-.016,t),-1),dt=add(point(a,t+.008),point(a,t-.008),-1);
        const v=vertex(p,norm(cross(dt,da)),clip?{t,m:clip(p)}:{t});v.sh=v.lam;return v;
      });
    });
    mesh(grid,color,clip?{line,mask:true,maskContour:true}:{line});
  }
  function addIraHand(f,arm,side,root,lift,elbow,len,vertex,mesh,bw) {
    const base=add(root,[0,-len,0]), flex=joint(base,0,-f[arm+'Wrist'],0), move=p=>lift.point(elbow.point(flex.point(p)));
    const h=f.rig.hand;
    const skin=bw?{inkCut:-.20}:{l:'#b78161',s:'#81513b',d:'#422b2a'};
    if(arm==='left'&&f.digits){addIraDigits(f.digits,base,move,vertex,mesh,skin);return;}
    const palm=[[-.09,.124,.13],[0,.134,.13],[.14,.157,.106],[h*.66,.142,.091],[h*.89,.113,.073],[h,.014,.018]];
    const w=palm.map(([t,x])=>[t,x]),d=palm.map(([t,,z])=>[t,z]);
    iraLoft(mesh,vertex,(a,t)=>move(add(base,[Math.sin(a)*interp(w,t),-t,Math.cos(a)*interp(d,t)])),-.09,h,16,22,()=>skin);
    // A separate thumb volume meets the side of the palm; no finger joints.
    const thumb=[[-.01,.018],[.06,.082],[.20,.068],[.30,.014]];
    iraLoft(mesh,vertex,(a,t)=>{
      const r=interp(thumb,t);return move(add(base,[-side*(.064+t*.46)+Math.sin(a)*r,-t-.04,.036+Math.cos(a)*r]));
    },-.01,.30,10,16,()=>skin);
  }
  // Rotations are applied from tip to base in rest space. A short blend
  // crosses each hinge so the loft has no separate cylinder ends at knuckles.
  function addIraDigits(hand,base,move,vertex,mesh,skin){
    const h=hand.rig.palm;
    const palm=[[-.10,.122,.126],[0,.119,.106],[.09,.144,.084],[.19,.165,.071],[h-.037,.168,.057],[h+.018,.158,.039],[h+.045,.129,.014]];
    const w=palm.map(([t,x])=>[t,x]),d=palm.map(([t,,z])=>[t,z]);
    iraLoft(mesh,vertex,(a,t)=>move(add(base,[Math.sin(a)*interp(w,t),-t,Math.cos(a)*interp(d,t)])),-.10,h+.045,20,24,()=>skin);
    for(const [i,digit] of hand.rig.digits.entries()){
      const thumb=i===4,L=digit.length,r=digit.radius;
      const origin=add(base,[digit.x,thumb?-.080:-h,thumb?.017:.004]);
      const [a,b,c]=hand.angles[i], bounds=[L*digit.first,L*digit.second];
      const baseJoint=joint(origin,thumb?a*.45:0,thumb?-a*.55:-a,digit.fan-(thumb?a*.32:0));
      const hinges=bounds.map((t,n)=>joint(add(origin,[0,-t,0]),0,-[b,c][n]));
      const profile=[[-.038,.39],[-.010,1],[.06,1.03],[.35,1],[digit.first,.90],[digit.second,.78],[.91,.70],[.97,.52],[1,.06]];
      iraLoft(mesh,vertex,(ang,t)=>{
        const rad=r*interp(profile,t<0?t:t/L);
        let p=add(origin,[Math.sin(ang)*rad,-t,Math.cos(ang)*rad*.87]);
        for(let n=1;n>=0;n--){
          const amt=smooth(bounds[n]-.032,bounds[n]+.028,t);
          if(amt>0){const q=hinges[n].point(p);p=p.map((v,j)=>lerp(v,q[j],amt));}
        }
        return move(baseJoint.point(p));
      },-.034,L,19,16,()=>skin,1.55);
    }
  }

  // Kosika gives the solved knee and a pinned ankle. Convert the two vectors
  // to the same joint frames used by the hand-posed leg.
  function iraContact(g,side,plant){
    if(!plant)return null;
    const {drop,shift,knee}=plant.sample,pin=plant.rig.pin;
    const root=[side*g.stance,g.hip_height-drop,-.19+shift];
    const end=[side*pin.x,pin.y,pin.z],mid=[side*knee.x,knee.y,knee.z];
    const span=add(end,root,-1),upper=add(mid,root,-1),lower=add(end,mid,-1);
    const roll=Math.atan2(span[0],-span[1]);
    const angle=v=>Math.atan2(-v[2],v[0]*Math.sin(roll)-v[1]*Math.cos(roll))/R;
    return {root,end,roll:roll/R,hip:angle(upper),knee:angle(lower)-angle(upper)};
  }
  // Align each mesh segment to the native hip/knee/ankle points. Only the
  // motion edition supplies unequal left and right feet.
  function iraStepContact(g,side,step){
    if(!step)return null;
    const {pin,knee,pitch}=side>0?step.lead:step.support;
    const root=[side*g.stance,g.hip_height-step.drop,-.19+step.shift];
    const mid=[side*knee.x,knee.y,knee.z],end=[side*pin.x,pin.y,pin.z];
    const base=(a,b)=>{
      const y=norm(add(a,b,-1)),z=norm(cross([1,0,0],y)),x=cross(y,z);
      return ([w,h,d])=>add(add(add(a,x,w),y,h),z,d);
    };
    return {root,upper:base(root,mid),lower:base(mid,end),end,shoe:joint(end,0,pitch)};
  }
  function addIraLegs(f,vertex,mesh,cloth,bw) {
    const g=f.rig, length=g.thigh+g.shin, clean=f.clothFit;
    const pant=bw?{inkCut:.28,sceneFabric:true}:{l:cloth[0],s:cloth[1],d:'#101524'};
    const boot=bw?{inkFill:true}:{l:'#2c2529',s:'#1c1821',d:'#0d0b12'};
    const belt=bw?{inkCut:-.74}:{l:'#c8a878',s:'#867056',d:'#473a35'};
    for(const side of [-1,1]){
      const leg=side<0?'left':'right', planted=iraContact(g,side,f.plant), step=iraStepContact(g,side,f.step);
      const root=step?.root??planted?.root??[side*g.stance,g.hip_height,-.19];
      const thigh=joint(root,0,planted?.hip??-f[leg+'Hip'],planted?.roll??side*2.6);
      const knee=joint(add(root,[0,-g.thigh,0]),0,planted?.knee??f[leg+'Knee']);
      const ankle=add(root,[0,-length,0]),angle=f.ankles?.[leg]??0;
      const shoePivot=angle?joint(ankle,0,angle):null;
      const legPoint=p=>thigh.point(knee.point(p));
      const bootPoint=p=>step?step.shoe.point(add(step.end,add(p,ankle,-1))):planted?add(planted.end,add(p,ankle,-1)):legPoint(shoePivot?shoePivot.point(p):p);
      const shape=[[-.42,.11,.15],[-.22,.36,.36],[.23,.41,.39],[.86,.34,.33],[g.thigh,.235,.27],[g.thigh+.39,.255,.27],[length-.56,.185,.21],[length-.22,.174,.199],[length+.06,.156,.19],[length+.13,.035,.035]];
      const width=shape.map(([t,w])=>[t,w]), depth=shape.map(([t,,d])=>[t,d]);
      iraLoft(mesh,vertex,(a,t)=>{
        const fold=1+.045*Math.sin(3*a+8*t);
        const tuck=clean?1-clean.tuck*(1-smooth(.16,.88,t)):1;
        const p=add(root,[Math.sin(a)*interp(width,t)*fold*tuck,-t,Math.cos(a)*interp(depth,t)*fold*tuck]);
        const w=smooth(g.thigh-.32,g.thigh+.30,t);
        if(step){
          const a=step.upper(add(p,root,-1)),b=step.lower(add(p,add(root,[0,-g.thigh,0]),-1));
          if(t>length-.40){const c=bootPoint(p),u=smooth(length-.40,length+.025,t);return b.map((v,i)=>lerp(v,c[i],u));}
          return a.map((v,i)=>lerp(v,b[i],w));
        }
        if((planted||shoePivot)&&t>length-.40){
          const a=legPoint(p),b=bootPoint(p),u=smooth(length-.40,length+.025,t);
          return a.map((v,i)=>lerp(v,b[i],u));
        }
        if(w<=0)return thigh.point(p);if(w>=1)return thigh.point(knee.point(p));
        const q=knee.point(p);return thigh.point(p.map((v,i)=>lerp(v,q[i],w)));
      },-.42,length+.13,56,32,q=>{
        const t=(q[0].t+q[2].t)/2;return t<length-.56?(bw&&!clean?{inkCut:lerp(-1,.28,smooth(.94,1.55,t)),sceneFabric:true}:pant):t<length-.46?belt:boot;
      },3.35,clean?p=>clean.hem+clean.lap-(step?f.step.drop:planted?f.plant.sample.drop:0)-p[1]:null);
      const shoe=[[-.27,.045,.05,.04],[-.17,.183,.19,.06],[-.02,.221,.40,.20],[.13,.232,.435,.21],[.23,.204,.405,.21],[.256,.038,.06,.16]];
      const dims=[1,2,3].map(i=>shoe.map(row=>[row[0],row[i]]));
      iraLoft(mesh,vertex,(a,t)=>{
        const [w,d,z]=dims.map(table=>interp(table,t));
        return bootPoint(add(ankle,[Math.sin(a)*w,-t,z+Math.cos(a)*d]));
      },-.27,.256,16,26,q=>{
        const t=(q[0].t+q[2].t)/2;return t>.155&&t<.200?belt:boot;
      });
    }
  }

  // ---------- the view ----------
  function viewer(spec, box, wider = false, full = false, focus = null, stage = null) {
    const yaw = (spec.yaw || 0) * R, pitch = (spec.pitch || 0) * R;
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const S = stage?.scale??box.h * (focus ? .72 : full ? .079 : wider ? .133 : .27);
    const [fx,fy,fz]=focus?rot(focus):[0,0,0];
    const fp=1/(1-fz*.018);
    const ox = box.x + box.w * 0.5 - fx*S*fp, oy = box.y + box.h * (focus ? .55 : full ? .134 : wider ? .215 : .36) + fy*S*fp;
    function rot(p) { // world -> view
      const x = p[0] * cy + p[2] * sy, z = -p[0] * sy + p[2] * cy;
      const y = p[1] * cp - z * sp, z2 = p[1] * sp + z * cp;
      return [x, y, z2];
    }
    function screen(v) { if(stage)return stage.project(unrot(v),v[2]);const persp = 1 / (1 - v[2] * (full ? .018 : .045)); return [ox + v[0] * S * persp, oy - v[1] * S * persp, v[2]]; }
    function unrot(v) { // view -> world
      const y = v[1] * cp + v[2] * sp, z = -v[1] * sp + v[2] * cp;
      return [v[0] * cy - z * sy, y, v[0] * sy + z * cy];
    }
    return { rot, unrot, screen, S, ox, oy, project: (p) => screen(rot(p)) };
  }

  // ---------- polygons cut into bands by a value at each corner ----------
  // Cuts a polygon where the value under `key` crosses t; every other value
  // at the corners is carried along. Returns [below, above].
  function cut(poly, t, key = 'v') {
    const lo = [], hi = [];
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length];
      (a[key] < t ? lo : hi).push(a);
      if ((a[key] < t) !== (b[key] < t)) {
        const k = (t - a[key]) / (b[key] - a[key]);
        const m = { p: [lerp(a.p[0], b.p[0], k), lerp(a.p[1], b.p[1], k)] };
        for (const f in a) if (f !== 'p' && typeof a[f] === 'number') m[f] = lerp(a[f], b[f], k);
        lo.push(m); hi.push(m);
      }
    }
    return [lo, hi];
  }
  function fillPoly(ctx, pts, color) {
    if (pts.length < 3) return;
    ctx.beginPath(); ctx.moveTo(pts[0].p[0], pts[0].p[1]);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].p[0], pts[i].p[1]);
    ctx.closePath(); ctx.fillStyle = color; ctx.fill(); ctx.strokeStyle = color; ctx.lineWidth = 0.7; ctx.stroke();
  }

  // A tapered ink stroke along screen points: thick in the middle, thin at the ends.
  function inkStroke(ctx, pts, wmax, color, opts = {}) {
    if (pts.length < 2) return;
    const head = opts.head ?? 0.35, tail = opts.tail ?? 0.35, n = pts.length;
    const L = [], Rt = [];
    for (let i = 0; i < n; i++) {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
      let dx = b[0] - a[0], dy = b[1] - a[1]; const l = Math.hypot(dx, dy) || 1; dx /= l; dy /= l;
      const t = i / (n - 1);
      let w = wmax * Math.min(1, head > 0 ? smooth(0, head, t) * 0.85 + 0.15 : 1, tail > 0 ? smooth(1, 1 - tail, t) * 0.85 + 0.15 : 1);
      if (opts.width) w *= opts.width(t, i);
      L.push([pts[i][0] - dy * w / 2, pts[i][1] + dx * w / 2]); Rt.push([pts[i][0] + dy * w / 2, pts[i][1] - dx * w / 2]);
    }
    ctx.beginPath(); ctx.moveTo(L[0][0], L[0][1]);
    for (let i = 1; i < n; i++) ctx.lineTo(L[i][0], L[i][1]);
    for (let i = n - 1; i >= 0; i--) ctx.lineTo(Rt[i][0], Rt[i][1]);
    ctx.closePath(); ctx.fillStyle = color; ctx.fill();
  }
  function path(ctx, pts) { ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]); ctx.closePath(); }
  function quad(a, c, b, n) { const out = []; for (let i = 0; i <= n; i++) { const t = i / n; out.push([lerp(lerp(a[0], c[0], t), lerp(c[0], b[0], t), t), lerp(lerp(a[1], c[1], t), lerp(c[1], b[1], t), t)]); } return out; }
  function through(a, m, b, n) { return quad(a, [2 * m[0] - (a[0] + b[0]) / 2, 2 * m[1] - (a[1] + b[1]) / 2], b, n); }

  // ---------- one portrait ----------
  // hooks.under(ctx, box): paint between the backdrop and the figure (glows, rings behind the head).
  // hooks.bare: only the figure, on nothing, with no wash or vignette, to hang in a scene of several drawings.
  // hooks.vignette: how dark the frame's edge gets, 0 to 1 (0.55 if not given).
  // hooks.lights: coloured lights from effects, [{x, y, depth, hue, strength, reach}] with x, y and
  //   reach in canvas pixels and depth -1 (behind the figure) to 1 (in front). Each lights the
  //   figure in hard cel bands on top of the sky's key and rim light.
  function draw(ctx, spec, box, hooks = {}) {
    const L = LIGHTS[spec.light] || LIGHTS.dusk;
    const sk0 = SKIN[spec.skin] || SKIN.brown;
    const skin = { ...sk0, s: mix(sk0.s, L.amb, 0.22), d: mix(sk0.d, L.amb, 0.3) };
    const tailored = hooks.costume === 'rain-indigo';
    const cloth = tailored ? ['#315b6b', '#172b3d'] : (CLOTH[spec.cloth] || CLOTH.red);
    const e = spec.expression, d = spec.dials;
    const upper = tailored ? hooks.upperBody : null;
    const full = upper ? hooks.fullBody : null;
    const H = headModel(spec);
    const pose = tailored ? bustPose(hooks.pose) : null;
    const contact=full?.step??full?.plant?.sample;
    const liftBody=p=>contact?add(p,[0,-contact.drop,contact.shift]):p;
    let focus=null;
    if(full?.digits&&hooks.handFocus){
      const g=upper.rig,{root,lift,elbow}=iraArmFrame(g,iraShoulderWidth(d),-1,upper);
      const base=add(root,[0,-g.upper-g.fore,0]);
      focus=lift.point(elbow.point(add(base,[0,-.26,0])));
      if(pose)focus=pose.body.point(focus);
      focus=liftBody(focus);
    }
    const V = viewer(spec, box, !!upper, !!full, focus, hooks.stage);
    // This opt-in rig is in character/world coordinates, not attached to the camera.
    const params = hooks.worldRig;
    const from = p => [p.x, p.y, p.z];
    const worldKey = params ? norm(from(params.key)) : null;
    const key = worldKey ? norm(V.rot(worldKey)) : norm(L.key);
    const rimL = params ? norm(V.rot(norm(from(params.rim)))) : norm(L.rim);
    const half = norm(add(key, [0, 0, 1]));
    const unit = V.S / 100;
    const headPoint=pose?p=>liftBody(pose.body.point(pose.head.point(p))):liftBody;
    const headVector=pose?v=>pose.body.vector(pose.head.vector(v)):v=>v;
    const bodyPoint=pose?p=>liftBody(pose.body.point(p)):liftBody;
    const bodyVector=pose?pose.body.vector:v=>v;
    const headInv=pose?v=>pose.head.inverse(pose.body.inverse(v)):v=>v;
    const newView=Boolean(pose||hooks.freeOrbit);
    const headDir=newView?headInv(V.unrot([0,0,1])):null;
    const headYaw=headDir?Math.atan2(-headDir[0],headDir[2])/R:(spec.yaw||0);
    const bw = tailored && hooks.inkStyle || null;
    const direct=bw&&hooks.sceneMatte?.direct;
    const ink = direct?direct.dark:bw?bw.ink:'#1c0f12', paper = direct?direct.light:bw?bw.paper:'#ffffff';
    const fine=bw && hooks.pen || null;
    const panel=fine&&hooks.panelInk?.w===box.w&&hooks.panelInk?.h===box.h?hooks.panelInk:null;
    const compact=panel&&V.S<panel.compact_at;
    const anime=fine&&hooks.animeInk;
    const cel=anime&&hooks.celInk;
    const mat=cel&&hooks.materialInk;
    const acted=fine && (e.name==='smile' || e.name==='alarm');
    const profile=fine && Math.abs(headYaw)>=75 && (!newView||Math.abs(headYaw)<=112);
    const line = (color, alpha) => bw ? ink : rgba(color, alpha);
    const jew = spec.jewellery || [];

    // backdrop
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    if (bw) {
      if(hooks.sceneMatte)ctx.clearRect(box.x,box.y,box.w,box.h);
      else {ctx.fillStyle=paper;ctx.fillRect(box.x,box.y,box.w,box.h);}
    }
    else if (!hooks.bare) {
    const g = ctx.createRadialGradient(box.x + box.w * 0.62, box.y + box.h * 0.3, box.h * 0.05, box.x + box.w * 0.5, box.y + box.h * 0.5, box.h * 0.85);
    g.addColorStop(0, L.bg[0]); g.addColorStop(0.45, L.bg[1]); g.addColorStop(1, L.bg[2]);
    ctx.fillStyle = g; ctx.fillRect(box.x, box.y, box.w, box.h);
    for (let i = 0; i < 26; i++) { // dust and embers in the air
      const x = box.x + hash(i * 3 + 1) * box.w, y = box.y + hash(i * 3 + 2) * box.h, r = 0.6 + hash(i * 7) * 1.8 * unit / 2;
      ctx.fillStyle = rgba(L.rimC, 0.12 + hash(i * 11) * 0.3); ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
    }

    }
    if (hooks.under && !bw) { ctx.save(); hooks.under(ctx, box); ctx.restore(); }
    const items = []; // {z, paint()}
    const keyWorld=worldKey || norm(V.unrot(key));
    const keyHead=headInv(keyWorld);
    const keyBody=pose?pose.body.inverse(keyWorld):keyWorld;
    const FX = (bw ? [] : hooks.lights || []).map(l => ({ pos: [(l.x - V.ox) / V.S, -(l.y - V.oy) / V.S, (l.depth || 0) * ((l.depth || 0) < 0 ? 2.4 : 1.1)], hue: l.hue, k: l.strength, reach: Math.max(l.reach / V.S, 0.2) }));
    const fxNames = FX.map((_, i) => 'f' + i);
    function vert(p, n, extra = {}) {
      const v = V.rot(p), nv = V.rot(n), s = V.screen(v);
      const facing = nv[2];
      const lam = dot(nv, key);
      const rn = extra.rn ? V.rot(extra.rn) : nv;
      const rim = Math.pow(clamp(1 - Math.max(rn[2], 0), 0, 1), 1.8) * clamp(dot(rn, rimL) * 1.5 + 0.1, 0, 1);
      const spec = Math.pow(Math.max(0, dot(nv, half)), 22);
      const out = { p: [s[0], s[1]], z: v[2], facing, lam, rim, spec, nv, ...extra };
      for (let i = 0; i < FX.length; i++) { // light from the effects: its angle, its distance
        const f = FX[i], dv = [f.pos[0] - v[0], f.pos[1] - v[1], f.pos[2] - v[2]], dist = Math.hypot(dv[0], dv[1], dv[2]) || 1;
        let along = dot(rn, [dv[0] / dist, dv[1] / dist, dv[2] / dist]);
        if (f.pos[2] < 0) { // a light behind wraps round the silhouette as a rim
          // brightest on the side the light leans toward, seen from the head's centre
          const lx = f.pos[0], ly = f.pos[1], ll = Math.hypot(lx, ly), nl = Math.hypot(rn[0], rn[1]) || 1;
          const side = ll > 0.05 ? (rn[0] * lx + rn[1] * ly) / (nl * ll) : 0;
          along = Math.max(along, Math.pow(1 - Math.max(rn[2], 0), 2.2) * clamp(0.75 + 0.35 * side, 0, 1));
        }
        out[fxNames[i]] = f.k * clamp(along * 1.3 + 0.05, 0, 1) / (1 + (dist / f.reach) ** 2);
      }
      return out;
    }

    // a grid of surface points, painted as cel-banded quads
    function addMesh(grid, colorAt, opts = {}) {
      const rowsN = grid.length, colsN = grid[0].length;
      for (let i = 0; i < rowsN - 1; i++) for (let j = 0; j < colsN - 1; j++) {
        const q = [grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]];
        if (q.some(v => !v)) continue;
        if (q.every(v => v.facing < -0.12)) continue;
        const z = (q[0].z + q[1].z + q[2].z + q[3].z) / 4;
        const c = colorAt(q, i, j);
        if (!c) continue;
        for (const tri of [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]) items.push({ z, paint: () => paintTri(tri, c, opts) });
        // the outline: where the surface turns away from us
        const segs = opts.maskContour&&q.every(v=>v.m<=0)?null:contourSeg(q);
        if (segs) items.push({ z: z + 0.003, paint: () => paintContour(segs, q, opts) });
      }
    }
    // a cel band, split again where the effects' light falls on it: a coloured
    // wash, then a hot edge, each a flat colour so the light reads as anime
    function bandFill(poly, color, i = 0) {
      if (poly.length < 3) return;
      if (i >= FX.length) { fillPoly(ctx, poly, color); return; }
      const [lo, hi] = cut(poly, 0.3, fxNames[i]);
      bandFill(lo, color, i + 1);
      if (hi.length < 3) return;
      const [wash, hot] = cut(hi, 0.62, fxNames[i]);
      bandFill(wash, screenMix(color, FX[i].hue, 0.34), i + 1);
      bandFill(hot, screenMix(color, mix(FX[i].hue, '#ffffff', 0.3), 0.5), i + 1);
    }
    function paintTri(tri, c, opts) {
      let base = tri.map(v => { const b = { p: v.p, v: v.sh, r: v.rim, s: v.spec, m: v.m ?? 1, k: v.k ?? -1 }; for (const n of fxNames) b[n] = v[n]; if(bw)b.w=v.wrap??-1;if(cel&&v.celCloth!==undefined)b.cl=v.celCloth;if(mat)b.mark=v.material??-1;return b; });
      if (opts.mask) base = cut(base, 0, 'm')[1];
      if (base.length < 3) return;
      // a second material where k > 0 (a sash, a shirt)
      const parts = c.other ? (([a, b]) => [[a, c], [b, c.other]])(cut(base, 0, 'k')) : [[base, c]];
      for (const [poly, cc] of parts) {
        if (poly.length < 3) continue;
        if (bw) {
          if (cc.inkFill) {
            fillPoly(ctx,poly,ink);
            if(cc.material)fillPoly(ctx,cut(poly,0,'mark')[1],paper);
          }
          else {
            const [field,sash] = cc.inkSash ? cut(poly,0,'w') : [poly,[]];
            const [dark,light] = cut(field,cc.inkCut ?? bw.face_cut,cc.celCloth?'cl':'v');
            const litPaint=hooks.sceneMatte&&cc.sceneFabric?(direct?.cloth??'#808080'):paper;
            fillPoly(ctx,dark,ink);fillPoly(ctx,light,litPaint);
            if(cc.material){
              fillPoly(ctx,cut(dark,0,'mark')[1],litPaint);
              fillPoly(ctx,cut(light,.022,'mark')[1],ink);
            }
            if(cc.celCloth){const [drape,glint]=cut(sash,cel.sash,'cl');fillPoly(ctx,drape,ink);fillPoly(ctx,glint,paper);}
            else fillPoly(ctx,sash,ink);
          }
          continue;
        }
        const [deepPart, rest] = cut(poly, -0.42);
        const [shadow, lit] = cut(rest, opts.terminator ?? 0.06);
        bandFill(deepPart, cc.d);
        const avg = (tri[0].sh + tri[1].sh + tri[2].sh) / 3;
        bandFill(shadow, mix(cc.s, cc.d, clamp(-avg * 0.35, 0, 0.3)));
        if (lit.length) {
          const [mid, hi] = cut(lit, 0.9);
          bandFill(mid, mix(cc.l, cc.s, clamp((0.7 - avg) * 0.32, 0, 0.28)));
          bandFill(hi, cc.h || cc.l);
        }
        if (cc.sheen) { const [, sh] = cut(poly, 0.62, 's'); fillPoly(ctx, sh, cc.sheen); }
      }
      if(bw)return;
      const [, rimPart] = cut(base, 0.42, 'r');
      if (rimPart.length >= 3) { ctx.save(); ctx.globalCompositeOperation = 'screen'; fillPoly(ctx, rimPart, rgba(L.rimC, 0.6)); ctx.restore(); }
    }
    const headVert=(p,n,extra={})=>(pose||contact)?vert(headPoint(p),headVector(n),extra.rn?{...extra,rn:headVector(extra.rn)}:extra):vert(p,n,extra);
    const bodyVert=(p,n,extra)=>(pose||contact)?vert(bodyPoint(p),bodyVector(n),extra):vert(p,n,extra);
    const headRot=p=>V.rot(headPoint(p)), headNormal=v=>V.rot(headVector(v));

    function contourSeg(q) {
      const pts = [];
      for (let k = 0; k < 4; k++) {
        const a = q[k], b = q[(k + 1) % 4];
        if ((a.facing < 0) !== (b.facing < 0)) { const t = a.facing / (a.facing - b.facing); pts.push([lerp(a.p[0], b.p[0], t), lerp(a.p[1], b.p[1], t), lerp(a.lam, b.lam, t)]); }
      }
      return pts.length === 2 ? pts : null;
    }
    function paintContour(seg, q, opts) {
      const nominal = unit * (opts.line ?? 1.7) * (1.45 - 0.75 * clamp(seg[0][2] + 0.3, 0, 1)) * (bw?1.4:1);
      const w=opts.celContour?Math.max(nominal,panel?.outline??0,unit*2.0):panel?Math.max(nominal,panel.outline):nominal;
      ctx.strokeStyle = opts.ink || ink; ctx.lineWidth = w; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(seg[0][0], seg[0][1]); ctx.lineTo(seg[1][0], seg[1][1]); ctx.stroke();
    }

    // ---- head ----
    const TH = thetas(), YS = heights();
    const hairline = (th) => interp([[0, 0.66], [30, 0.64], [50, 0.56], [64, 0.44], [78, 0.26], [85, 0.06], [90, 0.1], [104, 0.16], [118, -0.1], [135, -0.42], [180, -0.5]], Math.abs(th));
    const beardTop = (th) => interp([[0, -0.47], [14, -0.5], [28, -0.5], [44, -0.4], [62, -0.28], [80, -0.1], [92, 0.02]], Math.abs(th));
    const T = 27 * e.wide, m0 = H.mouthY + 0;
    const beardMask = (th, y) => {
      const a = Math.abs(th), b = spec.beard;
      if (b === 'goatee') return Math.min((17 - a) * 0.004, m0 - 0.05 - y);
      const hole = (th / (T + 5)) ** 2 + ((y - (m0 - 0.012)) / 0.06) ** 2 - 1;
      const stacheZone = (th / 26) ** 2 + ((y + 0.5) / 0.065) ** 2 - 1;
      return Math.min(beardTop(th) - y, hole * 0.08, stacheZone * 0.08, (93 - a) * 0.004);
    };
    const blushAt = (th, y) => Math.max(0, 1 - ((Math.abs(th) - 42) / 18) ** 2 - ((y + 0.22) / 0.14) ** 2) * 0.6 + Math.max(0, 1 - (th / 9) ** 2 - ((y + 0.3) / 0.08) ** 2) * 0.5;
    const grid = YS.map(y => TH.map(th => {
      const p = H.surf(th, y), n = H.normal(th, y), bm = H.bumpAt(th, y);
      const v = headVert(p, n, { th, y, rn: H.normal(th, y, 3) });
      // light follows the big forms (a wide normal), and the head shades itself
      const broadN = H.normal(th, y, 2.6);
      const broad = worldKey ? dot(broadN, keyHead) : dot(headNormal(broadN), key);
      v.cast = broad > 0.0 && Math.abs(th) < 110 && H.shadowed(p, keyHead) ? 1 : 0;
      v.sh = broad - bm.dent * 2.2 - (y < -0.94 ? 0.3 : 0);
      return v;
    }));
    if (hooks.onSurfaceCheck) hooks.onSurfaceCheck({
      sampleCount: grid.length * grid[0].length,
      castMask: grid.map(row=>row.map(v=>v.cast).join('')).join(''),
      surfaceBands: grid.map(row=>row.map(v=>v.sh>0.14?'L':v.sh>-.20?'S':'D').join('')).join(''),
    });
    // soften the cast shadows' edges: average each point with its neighbours
    for (let i = 0; i < grid.length; i++) for (let j = 0; j < grid[0].length; j++) {
      let c = 0, n = 0;
      for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { const r = grid[i + di]; if (r && r[j + dj]) { c += r[j + dj].cast; n++; } }
      const v = grid[i][j]; v.castS = c / n;
    }
    for (const row of grid) for (const v of row) v.sh = lerp(v.sh, Math.min(v.sh, -0.2), smooth(0.2, 0.8, v.castS));
    const beardC = { l: mix(HAIR.l, '#6b584f', 0.25), s: HAIR.m, d: HAIR.s, sheen: rgba(HAIR.spec, 0.55) };
    const stubble = spec.beard === 'stubble';
    addMesh(grid, (q, i, j) => {
      const th = (q[0].th + q[2].th) / 2, y = (q[0].y + q[2].y) / 2;
      if(bw)return {};
      const bl = blushAt(th, y);
      let l = mix(skin.l, skin.b, bl * 0.55), s = mix(skin.s, skin.b, bl * 0.25);
      if (stubble && beardMask(th, y) > 0) { l = mix(l, '#4a3d46', 0.3); s = mix(s, '#2e242c', 0.3); }
      return { l, s, d: skin.d };
    }, { line: 1.7 - d.female * 0.45 });

    // ---- beard and hair as shells over the head ----
    // a shell over the head where mask(th, y) > 0, cut smoothly along mask = 0
    function shell(mask, liftAt, colors, crown=false) {
      const g2 = YS.map(y => TH.map(th => {
        const m = mask(th, y);
        if (m < -0.06) return null;
        const lift = liftAt(th, y) * smooth(-0.02, 0.05, m);
        const cap=newView&&crown?smooth(.80,1,y):0;
        const p=H.surf(th,y,lift*(1-cap)), out=H.normal(th,y);
        p[1]+=lift*cap; const n=cap?norm(out.map((v,i)=>lerp(v,i===1?1:0,cap))):out;
        const v = headVert(p, n, { th, y, m }); v.sh = v.lam * 0.9 + 0.05; v.spec *= 0.55 + 0.45 * Math.sin(th * 0.9 + y * 9);
        if(mat&&crown){
          // Broken broad sheen follows the crown, fades away from the world key.
          const part=th+16, ridge=.78-.17*Math.abs(Math.sin(part*R*.64))+.036*Math.sin(3*part*R);
          const prong=Math.cos(part*R*11+6*y);
          v.material=Math.min(mat.streak*(.63+.38*prong)-Math.abs(y-ridge),
            v.lam-mat.crown,m-.07,v.facing-.16);
        }
        return v;
      }));
      addMesh(g2, () => colors, { terminator: 0.1, line: 1.9, mask: true });
    }
    if (spec.beard !== 'none' && !stubble) {
      const thick = spec.beard === 'full_beard' ? 0.055 : spec.beard === 'goatee' ? 0.035 : 0.022;
      shell(beardMask, (th, y) => thick * (0.4 + 0.6 * smooth(beardTop(th), beardTop(th) - 0.1, y)) + (y < -0.9 ? thick * 0.5 : 0), beardC);
    }
    const hairC = bw ? {inkFill:true,material:Boolean(mat&&!compact)} : tailored ? {l:'#3b2a24',s:'#251b1d',d:'#120f15',sheen:'rgba(127,96,69,0.23)'} : { l: HAIR.l, s: HAIR.m, d: HAIR.s, sheen: 'rgba(150,118,100,0.55)' };
    if (spec.hair !== 'bald') {
      const vol = spec.hair === 'topknot' ? 0.03 : spec.hair === 'short_hair' ? 0.05 : spec.hair === 'long_hair' ? 0.085 : 0.065;
      const smoothLine = spec.hair === 'long_hair' || (spec.hair === 'braid' && d.female > 0.5);
      const locks = (th) => { const a = Math.abs(th); if (a > 80 || spec.hair === 'topknot') return 0; if (smoothLine) return 0.05 * smooth(10, 60, a) + 0.15 * Math.exp(-(((th + 22) / 20) ** 2)) - 0.04 * Math.exp(-(((th - 16) / 4) ** 2)); const u = (th + 200) / 10.5, f = u - Math.floor(u), j = hash(Math.floor(u)); return (1 - Math.abs(2 * f - 1)) ** 1.6 * (0.07 + j * 0.07) * smooth(80, 55, a); };
      shell((th, y) => y - hairline(th) + locks(th), (th, y) => vol * (0.55 + 0.45 * smooth(-0.6, 0.9, y)) + 0.012 * Math.sin(th * 0.5) * smooth(0.3, 0.9, y), hairC,true);
    }

    // ---- neck and shoulders ----
    const mass = d.mass;
    const neckR = 0.35 + mass * 0.08 - d.female * 0.08;
    const dressed = !/warrior/.test(spec.words || '') && !/bare/.test(spec.words || '');
    const sw = 1.35 + mass * 0.55 - d.female * 0.35;
    const drop = 0.36 + d.female * 0.1;
    // the chest as a broad slab; the collarbones below are drawn on it too
    const chestAt = (th, y, W, D, lift = 0) => { const s = Math.sin(th * R), c = Math.cos(th * R); return [W * spow(s, 0.8) * (1 + lift), y - Math.abs(s) ** 1.6 * drop * smooth(-2.2, -1.3, y), -0.2 + D * spow(c, 0.8) * (1 + lift)]; };
    const chestW = (y) => [interp([[-2.6, sw * 0.93], [-1.8, sw], [-1.55, sw * 0.9], [-1.25, neckR + 0.02]], y), interp([[-2.6, 0.6], [-1.9, 0.62], [-1.25, neckR * 1.12]], y)];
    if (tailored) {
      // One continuous loft avoids a seam where the old neck and shoulder shells met.
      // The garment border and stitch sizes are chosen in world units.
      const W = iraShoulderWidth(d);
      const clean=bw&&full?.clothFit;
      const rings = [[-2.95,W*.86,.60],[-2.55,W,.65],[-2.03,W*1.01,.57],[-1.84,W*.97,.53],[-1.68,W*.79,.48],[-1.50,W*.46,.38],[-1.36,neckR+.06,neckR*1.13],[-1.18,neckR+.01,neckR*1.12],[-.67,neckR*.91,neckR*1.10],[-.47,neckR*.93,neckR*1.08]];
      if(upper){
        if(clean)rings.unshift([clean.hem,W*clean.flare,clean.depth],[clean.hem+.23,W*(clean.flare+.018),clean.depth-.035],[-4.64,W*.75,.55],[-4.32,W*.65,.41],[-3.77,W*.58,.39],[-3.30,W*.67,.46]);
        else rings.unshift([upper.rig.hem-.11,.035,.025],[upper.rig.hem-.08,W*.53,.33],[upper.rig.hem,W*.72,.48],[-4.82,W*.76,.47],[-4.32,W*.65,.41],[-3.77,W*.58,.39],[-3.30,W*.67,.46]);
      }
      const widths=rings.map(([y,w])=>[y,w]), depths=rings.map(([y,,d0])=>[y,d0]);
      const at = (theta, y, lift=0) => {
        const t = theta*R, s=Math.sin(t), c=Math.cos(t);
        const w=interp(widths,y), d0=interp(depths,y);
        const shoulder=smooth(-1.38,-1.86,y), drop=.30*shoulder*Math.abs(s)**1.7*(upper?smooth(-3.55,-2.85,y):1);
        const seam = (1 + .026*shoulder*Math.sin(4.6*y+3.3*s) + .015*shoulder*Math.sin(9.1*y+7.3*s));
        const hemSwing=clean?clean.sweep*(.76*c+.24*Math.sin(2*t))*(1-smooth(clean.hem,clean.hem+.54,y)):0;
        const p=[(w*seam+lift)*s,y-drop+hemSwing,-.20+(d0*seam+lift)*c];
        return pose?pose.neck(p):p;
      };
      const normal = (theta,y) => {
        const dx=add(at(theta+1,y),at(theta-1,y),-1), dy=add(at(theta,y+.008),at(theta,y-.008),-1);
        return norm(cross(dx,dy));
      };
      const collar=theta=>-1.47-.24*Math.max(0,Math.cos(theta*R))**1.15+.055*Math.sin(theta*R);
      const sash=theta=>-1.98-.26*Math.sin(theta*R);
      // Authored shallow fold direction on the wrap, evaluated on the mesh.
      const foldShade=(theta,y)=>cel.fold*Math.max(0,Math.cos(7.3*y+3.5*Math.sin(theta*R)))**5;
      const rows=[];
      const bottom=clean?clean.hem:upper?upper.rig.hem-.11:-2.92;
      for(let y=-.49;y>=bottom;y=clean&&y>bottom?Math.max(bottom,y-.043):y-.043){
        const row=TH.map(theta=>{
          const p=at(theta,y), n=normal(theta,y), v=bodyVert(p,n,{th:theta,y,k:collar(theta)-y});
          const jaw=y> -1.65 && Math.abs(theta)<115 && v.lam>0.04 && H.shadowed(pose?pose.head.unpoint(p):p,keyHead);
          v.cast=jaw?1:0; v.sh=v.lam; if(bw)v.wrap=sash(theta)-y;
          if(cel)v.celCloth=v.lam-foldShade(theta,y);
          if(mat&&!compact){
            const front=Math.cos(theta*R), fold=y+.36*Math.sin(theta*R)+.08*Math.sin(3*theta*R);
            const drift=Math.min(Math.abs(fold+2.30),Math.abs(fold+2.79),Math.abs(fold+3.26));
            const taper=smooth(.20,.78,front)*smooth(-3.9,-2.55,y)*smooth(-1.76,-2.19,y);
            v.material=Math.min(mat.fabric*1.8*taper-drift,front-.23,v.lam+.38,collar(theta)-y-.16);
          }
          return v;
        });
        rows.push(row);
      }
      // Average the jaw occlusion over neighbouring surface samples before banding.
      for(let i=0;i<rows.length;i++)for(let j=0;j<rows[i].length;j++){
        let hit=0,total=0;
        for(let di=-2;di<=2;di++)for(let dj=-2;dj<=2;dj++){
          const q=rows[i+di]?.[j+dj];if(q){hit+=q.cast;total++;}
        }
        const v=rows[i][j];
        v.sh=cel?Math.min(v.lam,(cel.cast-hit/total)*1.25+cel.neck):lerp(v.lam,Math.min(v.lam,bw?-.43:-.22),smooth(.20,.82,hit/total));
      }
      addMesh(rows, q=>{
        const th=(q[0].th+q[2].th)/2, y=(q[0].y+q[2].y)/2;
        const fold=.08+.08*(.5+.5*Math.sin(4.6*y+3.3*Math.sin(th*R)));
        const overlap = y < sash(th);
        if(clean&&y<clean.hem+clean.band)return {inkFill:true};
        if(upper&&bw&&y< -3.56&&y> -3.82)return {inkCut:.02};
        if(cel)return {inkCut:cel.neck,other:{inkCut:cel.cloth,inkSash:true,celCloth:true,material:Boolean(mat&&!compact),sceneFabric:true}};
        if(bw)return {other:{inkCut:bw.cloth_cut,inkSash:true}};
        const lit=overlap?mix(cloth[0],'#183043',.22):mix(cloth[0],'#668183',fold);
        return {l:skin.l,s:skin.s,d:skin.d,other:{l:lit,s:cloth[1],d:'#0e1725'}};
      },{line:full?2.8:1.8,celContour:Boolean(cel)});
      // Project the binding and short woven chevrons onto the same loft.
      const trim = (points, size, alpha) => {
        const [th,y]=points[0], n=normal(th,y); if(V.rot(bodyVector(n))[2]<.16)return;
        const pts=points.map(([t,h])=>V.project(bodyPoint(at(t,h,.023))));
        const shade=cel?dot(n,keyBody)-foldShade(th,y):0;
        const edgeCut=y<sash(th)-.025?cel?.sash:cel?.cloth;
        const col=cel?(shade<edgeCut?paper:ink):bw?(y<sash(th)-.025||dot(n,keyBody)<bw.cloth_cut?paper:ink):dot(n,keyBody)>.22?'#d8ba7f':'#876346';
        items.push({z:pts.reduce((z,p)=>z+p[2],0)/pts.length+.034,paint:()=>inkStroke(ctx,scr(pts),unit*size,bw?col:rgba(col,alpha),{head:.06,tail:.06})});
      };
      for(const edge of (upper?[collar,sash,()=>-3.56,()=>-3.82]:[collar,sash]))for(let th=-168;th<168;th+=4){
        trim([[th,edge(th)],[th+4,edge(th+4)]],2.4,.9);
        if(!cel)trim([[th,edge(th)-.043],[th+4,edge(th+4)-.043]],1.2,.69);
        if(th%(cel?24:12)===0){
          trim([[th,edge(th)-.055],[th+3,edge(th+3)-.09],[th+6,edge(th+6)-.055]],1.3,.78);
        }
      }
      if(upper) addIraSleeves(upper,W,bodyVert,addMesh,cloth,bw,full,cel,compact?null:mat);
      if(full) addIraLegs(full,hooks.keepLegsNeutral||contact?vert:bodyVert,addMesh,cloth,bw);
    } else {
    const neckGrid = [];
    for (let y = -0.5; y >= -1.33; y -= 0.055) {
      const row = [];
      for (const th of TH) {
        const s = Math.sin(th * R), c = Math.cos(th * R);
        const flare = smooth(-1.05, -1.32, y) * 0.06;
        const p = [s * (neckR + flare * 1.2), y, -0.2 + c * (neckR * 1.12 + flare * 0.3)];
        const n = norm([s, -flare * 0.6, c]);
        const v = vert(p, n, { th, y }); v.cast = v.lam > 0.06 && H.shadowed(p, keyHead) ? 1 : 0; row.push(v);
      }
      neckGrid.push(row);
    }
    for (let i = 0; i < neckGrid.length; i++) for (let j = 0; j < neckGrid[0].length; j++) { // soft-edged shadow under the jaw
      let c = 0, n = 0;
      for (let di = -2; di <= 2; di++) for (let dj = -2; dj <= 2; dj++) { const r = neckGrid[i + di]; if (r && r[j + dj]) { c += r[j + dj].cast; n++; } }
      const v = neckGrid[i][j]; v.sh = lerp(v.lam, Math.min(v.lam, -0.15), smooth(0.25, 0.75, c / n));
    }
    addMesh(neckGrid, () => ({ l: skin.l, s: skin.s, d: skin.d }));
    // the shoulders and chest, as a broad slab
    const chest = [];
    for (let y = -1.25; y >= -2.6; y -= 0.06) {
      const row = [];
      const W = interp([[-2.6, sw * 0.93], [-1.8, sw], [-1.55, sw * 0.9], [-1.25, neckR + 0.02]], y);
      const D = interp([[-2.6, 0.6], [-1.9, 0.62], [-1.25, neckR * 1.12]], y);
      for (const th of TH) {
        const s = Math.sin(th * R), c = Math.cos(th * R);
        const p = chestAt(th, y, W, D);
        const n = norm([spow(s, 0.8) / W, 0.45 * smooth(-2.0, -1.45, y) + 0.12, spow(c, 0.8) / D]);
        const k = dressed ? Math.max(-1.52 - y, (Math.abs(th) - 28) * 0.01, (-1.6 - y) * 1) : 0.16 - Math.abs(y - (-1.5 - (th + 60) * 0.0105));
        const v = vert(p, n, { th, y, k: Math.abs(th) > 95 && !dressed ? -1 : k }); v.sh = v.lam; row.push(v);
      }
      chest.push(row);
    }
    addMesh(chest, () => ({ l: skin.l, s: skin.s, d: skin.d, other: { l: cloth[0], s: cloth[1], d: mix(cloth[1], '#000000', 0.4) } }));
    // the upper arms, round at the shoulder, so the torso does not end in a box
    const armR = 0.3 + mass * 0.1 - d.female * 0.07, capY = -1.66 - armR * 0.5 - d.female * 0.06;
    for (const side of [-1, 1]) {
      const cx = side * (sw - armR * 0.8), cz = -0.24;
      const arm = [];
      for (let y = capY + armR * 0.98; y >= -2.85; y -= 0.05) {
        const top = clamp((y - capY) / armR, -1, 1);
        const r = y > capY ? armR * Math.sqrt(Math.max(0, 1 - top * top)) : armR * (1 - 0.06 * smooth(capY, -2.8, y));
        const row = [];
        for (let a = 0; a <= 360; a += 15) {
          const sa = Math.sin(a * R), ca = Math.cos(a * R);
          const p = [cx + sa * r * 0.92, y - side * 0.0, cz + ca * r];
          const ny = y > capY ? top : 0.05;
          const n = norm([sa * Math.sqrt(1 - ny * ny), ny, ca * Math.sqrt(1 - ny * ny)]);
          const v = vert(p, n, { k: dressed ? 1 : -1 }); v.sh = v.lam; row.push(v);
        }
        arm.push(row);
      }
      addMesh(arm, () => ({ l: skin.l, s: skin.s, d: skin.d, other: { l: cloth[0], s: cloth[1], d: mix(cloth[1], '#000000', 0.4) } }));
    }

    }

    // ---- features, on the face ----
    const P = (th, y, lift = 0.006) => { const p = H.surf(th, y, lift); const v = headRot(p); const s = V.screen(v); return [s[0], s[1], v[2]]; };
    const facingAt = (th, y) => headNormal(H.normal(th, y))[2];
    const lamAt = (th, y) => dot(headNormal(H.normal(th, y)), key);
    const penPts = q=>q.map(([a,y,d0=.013])=>P(a,y,d0));
    function penStroke(q,width, color=ink, zBias=.028){
      const pts=penPts(q);if(pts.length<2)return;
      const w=panel&&width>=2?Math.max(unit*width,panel.lip):unit*width;
      items.push({z:zOf(pts)+zBias,paint:()=>inkStroke(ctx,pts,w,color,{head:.5,tail:.64})});
    }
    const penCurve=(a,b,c,n=10)=>through(a,b,c,n);
    function penEye(side){
      const A=[side*8.7,-.008],B=[side*33.5,.002+(acted?e.corners*.011:0)];
      // Upper lid crests toward the nose. Lower lid cups slightly farther out.
      const up=penPts(penCurve(A,[side*18.5,fine.eye_rise+(side<0?.002:-.002)+(acted?(e.lids-.82)*.076:0)],B,20));
      const low=penPts(penCurve(A,[side*22.5,-.033+(acted?(e.squint-.35)*.062:0)],B,20));
      if(compact){
        // Keep the upper lid and pupil as marks instead of tiny clipped etching.
        const dot=P(side*20.2,.007,.024);
        items.push({z:zOf(up)+.062,paint:()=>{
          inkStroke(ctx,up,Math.max(panel.eye,unit*2.25),ink,{head:.18,tail:.18});
          ctx.fillStyle=ink;ctx.beginPath();ctx.ellipse(dot[0],dot[1]+.40,Math.max(.55,unit*3.3),Math.max(.55,unit*3),0,0,7);ctx.fill();
        }});
        return;
      }
      const iris=(rx,ry)=>penPts(Array.from({length:32},(_,k)=>{
        const a=k/32*Math.PI*2;return [side*20.2+Math.cos(a)*rx,.011+Math.sin(a)*ry,.02];
      }));
      const irisOutline=iris(fine.iris_r,fine.iris_h),pupil=iris(fine.iris_r*.53,fine.iris_h*.54);
      const hx=P(side*20.2-1.55,.026,.025);
      const pale=P(side*21,.002,.022);
      const border=scr(up).concat(scr(low).reverse());
      items.push({z:zOf(up)+.062,paint:()=>{
        ctx.save();path(ctx,border);ctx.fillStyle=paper;ctx.fill();ctx.clip();
        ctx.save();path(ctx,scr(irisOutline));ctx.clip();
        const ridge=penPts(penCurve([side*20.2-fine.iris_r,.013],[side*20.2,.005],[side*20.2+fine.iris_r,.018]));
        path(ctx,scr(ridge).concat([[ridge.at(-1)[0],ridge.at(-1)[1]-unit*18],[ridge[0][0],ridge[0][1]-unit*18]]));ctx.fillStyle=ink;ctx.fill();ctx.restore();
        path(ctx,scr(irisOutline));ctx.strokeStyle=ink;ctx.lineWidth=unit*.84;ctx.stroke();
        path(ctx,scr(pupil));ctx.fillStyle=ink;ctx.fill();
        inkStroke(ctx,up,unit*2.1,ink,{head:.25,tail:.22});
        for(let i=0;i<9;i++){
          const a=(.18+i*.11)*Math.PI;
          const q=P(side*20.2+Math.cos(a)*fine.iris_r*.87,.011-Math.sin(a)*fine.iris_h*.86,.021);
          const b=P(side*20.2+Math.cos(a)*fine.iris_r*.59,.011-Math.sin(a)*fine.iris_h*.61,.021);
          inkStroke(ctx,[b,q],unit*.62,ink,{head:.05,tail:.8});
        }
        ctx.fillStyle=paper;ctx.beginPath();ctx.ellipse(hx[0],hx[1],unit*1.23,unit*.99,-.28,0,Math.PI*2);ctx.fill();
        ctx.beginPath();ctx.arc(pale[0]+unit*.95,pale[1]+unit*1.65,unit*.55,0,Math.PI*2);ctx.fill();
        ctx.restore();
        inkStroke(ctx,up,panel?Math.max(panel.eye,unit*2.25):unit*2.25,ink,{head:.23,tail:.20,width:t=>.69+.35*Math.sin(t*Math.PI)});
        inkStroke(ctx,low.slice(10,20),unit*1.04,ink,{head:.58,tail:.36});
        const out=up[19],back=up[16],d0=out[0]-back[0];
        inkStroke(ctx,[up[17],out,[out[0]+d0*.88,out[1]-unit*1.78]],unit*.97,ink,{head:.14,tail:.85});
      }});
      const dy=acted?(e.lids-.82)*.057:0;
      penStroke(penCurve([side*12,.046+dy],[side*21,.092+dy],[side*31,.039+dy]),fine.line);
      penStroke(penCurve([side*13,-.034],[side*21,-.063],[side*30,-.027]).slice(3,8),.80);
    }
    // Anime strokes use the same projected head surface, eye visibility, and depth sorting.
    function animeEye(s){
      const smile=e.name==='smile',alarm=e.name==='alarm';
      const a=[s*8,-.021],b=[s*36,alarm?.024:smile?.023:.030];
      const top=alarm?.128:smile?.046:.073;
      const up=penPts(penCurve(a,[s*22,top],b,22));
      const low=penPts(penCurve(a,[s*23,alarm?-.067:smile?-.031:-.064],b,22));
      const iris=penPts(Array.from({length:32},(_,i)=>{
        const a=i/32*Math.PI*2;return [s*21+Math.cos(a)*anime.iris_r*(alarm?.72:1),.012+Math.sin(a)*anime.iris_h*(alarm?.63:1),.025];
      }));
      const glint=P(s*21-2.4,.045,.028),small=P(s*21+1.9,-.030,.028);
      const w=panel?Math.max(unit*anime.lid,panel.eye):unit*anime.lid;
      items.push({z:zOf(up)+.064,paint:()=>{
        if(!compact){
          ctx.save();path(ctx,scr(up).concat(scr(low).reverse()));ctx.fillStyle=paper;ctx.fill();ctx.clip();
          path(ctx,scr(iris));ctx.fillStyle=ink;ctx.fill();
          if(unit>.3){ctx.fillStyle=paper;ctx.beginPath();ctx.ellipse(glint[0],glint[1],unit*2.95,unit*3.65,-.42,0,Math.PI*2);ctx.fill();if(!profile){ctx.beginPath();ctx.arc(small[0],small[1],unit*1.48,0,Math.PI*2);ctx.fill();}}
          ctx.restore();
          inkStroke(ctx,low.slice(3,19),unit*1.18,ink,{head:.67,tail:.55});
        }else{
          const center=P(s*21,-.020,.024);ctx.beginPath();ctx.fillStyle=ink;ctx.ellipse(center[0],center[1],Math.max(.57,unit*4.8),Math.max(.64,unit*5.4),0,0,7);ctx.fill();
        }
        inkStroke(ctx,up,w,ink,{head:.53,tail:.06,width:t=>.56+.65*t});
        if(!compact){
          const tail=penPts([[s*30,.031],[s*34,.024],[s*40,.033+anime.lash]]);
          inkStroke(ctx,tail,unit*anime.lid*.95,ink,{head:.30,tail:1,width:t=>1-.45*t});
        }
      }});
      if(!compact)penStroke(penCurve([s*16,top+.039],[s*24,top+.050],[s*33,top+.014]),1.07);
    }
    // strands: short strokes that follow the beard down and the hair back
    function strands(mask, lift, y0, y1, dy, colorA, colorB) {
      for (let th = -100; th <= 100; th += 3.2) for (let y = y0; y > y1; y -= 0.045) {
        const j = hash(th * 13.1 + y * 71.7), tt = th + (j - 0.5) * 3, yy = y + (hash(th + y * 3) - 0.5) * 0.03;
        if (mask(tt, yy) < 0.015 || facingAt(tt, yy) < 0.12) continue;
        const a = P(tt, yy, lift(tt, yy) + 0.004), b = P(tt + (j - 0.5) * 2, yy + dy, lift(tt, yy) + 0.004);
        items.push({ z: Math.max(a[2], b[2]) + 0.01, paint: () => inkStroke(ctx, [[a[0], a[1]], [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], [b[0], b[1]]], unit * (1.3 + j), j > 0.6 ? colorB : colorA, { head: 0.3, tail: 0.6 }) });
      }
    }
    if (spec.beard === 'full_beard' || spec.beard === 'short_beard' || spec.beard === 'goatee') {
      const thick = spec.beard === 'full_beard' ? 0.055 : spec.beard === 'goatee' ? 0.035 : 0.022;
      strands((th, y) => Math.min(beardMask(th, y), -0.93 - y + 0.0 > 0 ? -1 : 1), () => thick * 0.9, -0.05, -0.93, -0.07, rgba(HAIR.s, 0.75), rgba(HAIR.spec, 0.5));
    }
    if(anime){
      // Groups of curved paper cuts sweep from the off-center part to the temples.
      const groups=[[-16,.91,-66,.48,1],[-23,.91,-88,.22,.72],[-10,.89,-46,.61,.58],[1,.95,62,.52,1.20],[9,.94,78,.39,.86],[18,.94,98,.34,.53],[45,.95,114,.27,.69],[-43,.95,-117,.18,.62]];
      for(const [a,y0,b,y1,weight] of groups){
        const pts=[];
        for(let j=0;j<=14;j++){
          const t=j/14,th=lerp(a,b,t**.84),y=lerp(y0,y1,t**1.35);
          if(facingAt(th,y)<.19||y-hairline(th)<.10){if(pts.length>0)break;continue;}
          pts.push(P(th,y,.078));
        }
        if(pts.length>3){const z=pts.reduce((n,p)=>n+p[2],0)/pts.length+.026;items.push({z,paint:()=>inkStroke(ctx,pts,Math.max(panel?.stripe??0,unit*anime.hair*weight*(mat&&!compact?.55:1)),paper,{head:.62,tail:.86,width:t=>.65+.65*Math.sin(Math.PI*t)})});}
      }
    } else if (bw) {
      // Paper-cut hair streaks follow the crown on the surface, not the screen.
      for(let th=-117;th<=83;th+=compact?18:9){
        const y0=.9-.1*hash(th), y1=hairline(th)+.052+.071*hash(th+6), pts=[];
        for(let j=0;j<=8;j++){
          const t=j/8,y=lerp(y0,y1,t),a=th+(fine?(th<6?-1:1)*(5+11*hash(th-2)):6)*t*t;
          if(facingAt(a,y)<.13||y-hairline(a)<.04)break;
          pts.push(P(a,y,.078));
        }
        if(pts.length>2)items.push({z:pts.reduce((sum,p)=>sum+p[2],0)/pts.length+.025,paint:()=>inkStroke(ctx,pts,unit*(fine?.8+hash(th+12)*1.33:1+hash(th+12)*1.45),paper,{head:.4,tail:.75})});
      }
    } else if (spec.hair !== 'bald') strands((th, y) => y - hairline(th) - 0.03, () => 0.055, 0.98, -0.5, -0.09, rgba(HAIR.s, 0.6), rgba(HAIR.spec, 0.45));

    const curve = (pts) => pts.map(q => P(q[0], q[1], q[2] ?? 0.006));
    const zOf = (pts) => pts.reduce((a, q) => a + q[2], 0) / pts.length + 0.02;
    const scr = (pts) => pts.map(q => [q[0], q[1]]);

    // the neck's long muscles and the collarbones
    if (!tailored) {
      const toS = (p) => { const v = V.rot(p), sc = V.screen(v); return [sc[0], sc[1], v[2]]; };
      const neckPt = (th, y) => { const s = Math.sin(th * R), c = Math.cos(th * R); return [s * neckR * 1.01, y, -0.2 + c * neckR * 1.13]; };
      for (const s of [-1, 1]) {
        const fa = V.rot([Math.sin(s * 40 * R), 0, Math.cos(s * 40 * R)])[2];
        if (fa < 0.05) continue;
        const scm = [0, 0.25, 0.5, 0.75, 1].map(t => toS(neckPt(s * lerp(70, 12, t), lerp(-0.66, -1.2, t))));
        items.push({ z: zOf(scm) + 0.01, paint: () => inkStroke(ctx, scr(scm), unit * (1.7 - d.female * 0.6), rgba(skin.d, 0.6 - d.female * 0.25), { head: 0.5, tail: 0.25 }) });
        const reach = dressed ? 26 : 58;
        const cl = [0, 0.2, 0.4, 0.6, 0.8, 1].map(t => { const y = -1.37 - 0.05 * Math.sin(t * Math.PI) + 0.03 * t; const [W, D] = chestW(y); return toS(chestAt(s * lerp(8, reach, t), y, W, D, 0.01)); });
        items.push({ z: zOf(cl) + 0.02, paint: () => {
          inkStroke(ctx, scr(cl), unit * (1.9 - d.female * 0.5), rgba(skin.d, 0.75), { head: 0.35, tail: 0.6 });
          inkStroke(ctx, scr(cl).map(q => [q[0], q[1] - unit * 3]), unit * 1.6, 'rgba(255,238,220,0.28)', { head: 0.4, tail: 0.6 });
        } });
      }
      const notch = toS(neckPt(0, -1.24));
      if (V.rot([0, 0, 1])[2] > 0.3) items.push({ z: notch[2] + 0.02, paint: () => { ctx.fillStyle = rgba(skin.d, 0.45); ctx.beginPath(); ctx.ellipse(notch[0], notch[1] + unit * 3, unit * 5, unit * 3, 0, 0, Math.PI); ctx.fill(); } });
    }

    if(profile){
      // Ink the actual silhouette of the forehead where tiny contour segments
      // fall below one pixel. Sample the same surface, not a drawn straight edge.
      const direction=Math.sign(headYaw), edge=[];
      for(let i=0;i<=24;i++){
        const y=.138+i*.525/24;
        let rim=P(0,y,0);for(let a=-24;a<=24;a+=2){const pos=P(a,y,0);if(direction*pos[0]>direction*rim[0])rim=pos;}
        edge.push(rim);
      }
      items.push({z:zOf(edge)+.14,paint:()=>inkStroke(ctx,edge,unit*1.04,ink,{head:.6,tail:.56})});
    }

    for (const s of [-1, 1]) {
      // ears
      const ear = [];
      const rootTh = s * 100;
      const outline = [[0, 0.1], [0.045, 0.125], [0.1, 0.1], [0.125, 0.02], [0.115, -0.08], [0.085, -0.17], [0.065, -0.25], [0.04, -0.33], [0.012, -0.34], [0, -0.26]];
      const root = H.surf(rootTh, -0.12);
      const out = norm([Math.sin(rootTh * R), 0, Math.cos(rootTh * R) * 0.4 - 0.7]);
      for (const [u, v] of outline) ear.push(add(add(root, out, u * 0.9), [0, 1, 0], v));
      const earS = ear.map(p => { const v = headRot(p); const sc = V.screen(v); return [sc[0], sc[1], v[2]]; });
      const earLam = dot(headNormal(norm([Math.sin(rootTh * R), 0.1, Math.cos(rootTh * R)])), key);
      items.push({ z: zOf(earS) - 0.05, paint: () => {
        path(ctx, scr(earS)); ctx.fillStyle = bw?paper:mix(earLam > 0.05 ? skin.l : skin.s, skin.b, 0.35); ctx.fill();
        ctx.strokeStyle = ink; ctx.lineWidth = unit * 1.5; ctx.lineJoin = 'round'; ctx.stroke();
        const inner = earS.slice(1, 7).map((q, i) => [lerp(q[0], earS[0][0], 0.38), lerp(q[1], earS[0][1], 0.3)]);
        inkStroke(ctx, inner, unit * 1.3, line('#3a1a1c',0.8));
        if (jew.includes('earrings')) {
          const lobe = earS[8];
          ctx.strokeStyle = bw?ink:GOLD[1]; ctx.lineWidth = unit * 2.2; ctx.beginPath(); ctx.ellipse(lobe[0], lobe[1] + unit * 7, unit * 5.5, unit * 7, 0, 0, 7); ctx.stroke();
          ctx.strokeStyle = bw?paper:GOLD[0]; ctx.lineWidth = unit * 0.9; ctx.beginPath(); ctx.ellipse(lobe[0], lobe[1] + unit * 7, unit * 5.5, unit * 7, 0, 3.6, 5.2); ctx.stroke();
        }
      } });

      // eyes
      const eyesK = 0.9 + d.eyes * 0.25;
      const A = [s * 8.5, -0.012], B = [s * (33 + d.eyes * 2), 0.012 - d.female * 0.0];
      const lidPeak = [s * 19, -0.004 + 0.046 * e.lids * eyesK - e.squint * 0.006];
      const lowPeak = [s * 23, -0.045 * eyesK + e.squint * 0.032];
      const up = through(A, lidPeak, B, 12), low = through(A, lowPeak, B, 12);
      if(fine && facingAt(s*21,0)>(profile?.12:-.17)){if(anime)animeEye(s);else penEye(s);}
      if (!fine && facingAt(s * 21, 0) > -0.25) {
        const upS = curve(up.map(q => [q[0], q[1], 0.004])), lowS = curve(low.map(q => [q[0], q[1], 0.004]));
        const lit = lamAt(s * 21, 0) - 0.15 > 0.06;
        const irisC = [s * (21 + e.gaze * 2) , -0.004];
        const ir = (bw?4.7:5.4) * eyesK, iry = (bw?0.041:0.047) * eyesK;
        const irisPts = []; for (let k = 0; k < 24; k++) { const a = k / 24 * Math.PI * 2; irisPts.push([irisC[0] + Math.cos(a) * ir, irisC[1] + Math.sin(a) * iry, 0.012]); }
        const irisS = curve(irisPts), pupS = curve(irisPts.map(q => [irisC[0] + (q[0] - irisC[0]) * (e.name === 'rage' ? 0.32 : 0.45), irisC[1] + (q[1] - irisC[1]) * (e.name === 'rage' ? 0.32 : 0.45), 0.013]));
        const crease = curve(through([s * 10, 0.03], [s * 20, 0.05 + 0.04 * e.lids * eyesK], [s * 33, 0.03], 10).map(q => [q[0], q[1], 0.004]));
        items.push({ z: zOf(upS) + 0.03, paint: () => {
          const white = scr(upS).concat(scr(lowS).reverse());
          ctx.save(); path(ctx, white); ctx.fillStyle = bw?paper:lit ? '#efe4da' : '#c7b4b2'; ctx.fill(); ctx.clip();
          // iris: dark above, warm light below, then the pupil and two catchlights
          path(ctx, scr(irisS));
          const c0 = irisS[18], c1 = irisS[6];
          const ig = ctx.createLinearGradient(c0[0], c0[1], c1[0], c1[1]);
          ig.addColorStop(0, '#1d0f0b'); ig.addColorStop(0.55, '#4a2814'); ig.addColorStop(1, '#b9782f');
          ctx.fillStyle = bw?ink:ig; ctx.fill(); ctx.strokeStyle = bw?ink:'#140807'; ctx.lineWidth = unit * 0.9; ctx.stroke();
          path(ctx, scr(pupS)); ctx.fillStyle = bw?ink:'#0b0405'; ctx.fill();
          ctx.fillStyle = bw?ink:'rgba(70,30,40,0.45)'; path(ctx, scr(upS).concat(scr(upS).reverse().map(q => [q[0], q[1] + unit * 4.5]))); ctx.fill();
          const cx = irisS.reduce((a, q) => a + q[0], 0) / irisS.length, cy = irisS.reduce((a, q) => a + q[1], 0) / irisS.length;
          ctx.fillStyle = bw?paper:'#fffaf0'; ctx.beginPath(); ctx.ellipse(cx - unit * 2.6, cy - unit * 2.4, unit * 1.7, unit * 1.3, -0.4, 0, 7); ctx.fill();
          ctx.fillStyle = bw?paper:rgba(L.rimC, 0.8); ctx.beginPath(); ctx.arc(cx + unit * 2.2, cy + unit * 2.6, unit * 0.8, 0, 7); ctx.fill();
          ctx.restore();
          // lids: a heavy upper line with a flick at the outer corner, a light lower line, the crease
          const upper = scr(upS);
          const end = upper[upper.length - 1], prev = upper[upper.length - 3];
          upper.push([end[0] + (end[0] - prev[0]) * 0.9, end[1] + (end[1] - prev[1]) * 0.9 - unit * 1.2]);
          inkStroke(ctx, upper, unit * (3.3 + d.female * 0.8), ink, { head: 0.25, tail: 0.18, width: (t) => 0.75 + 0.35 * Math.sin(t * Math.PI * 0.9) });
          if (d.female > 0.5) for (const k of (bw?[8,10,12]:[5,7,9,10,11,12])) { // lashes, longer toward the outer corner
            const a = upper[k - 1], b = upper[Math.min(k + 1, upper.length - 1)], tx = b[0] - a[0], ty = b[1] - a[1], tl = Math.hypot(tx, ty) || 1;
            let nx = ty / tl, ny = -tx / tl; if (ny > 0) { nx = -nx; ny = -ny; }
            const L0 = unit * (2.5 + k * 0.45), q = upper[k];
            inkStroke(ctx, [[q[0], q[1]], [q[0] + nx * L0 * 0.6 + tx / tl * L0 * 0.25, q[1] + ny * L0 * 0.6 + ty / tl * L0 * 0.2], [q[0] + nx * L0 + tx / tl * L0 * 0.7, q[1] + ny * L0 * 0.9 + ty / tl * L0 * 0.5]], unit * (bw?1.05:1.3), ink, { head: 0.1, tail: 0.9 });
          }
          inkStroke(ctx, scr(lowS).slice(4), unit * 1.3, line('#3b1a1d',0.75), { head: 0.5, tail: 0.3 });
          inkStroke(ctx, scr(crease), unit * 1.2, line('#3b1a1d',0.55), { head: 0.4, tail: 0.4 });
          if (d.age > 0.6 || e.name === 'pain') inkStroke(ctx, curve(through([s * 12, -0.075], [s * 22, -0.1], [s * 32, -0.065], 8)).map(q => [q[0], q[1]]), unit * 1.1, rgba(skin.d, 0.6));
        } });
      }

      // brows
      const bIn = [s * (7 - e.frown * 2.5), 0.103 + e.brow_up * 0.05 - e.frown * 0.05];
      const bMid = [s * 20, 0.138 + e.brow_up * 0.012 - e.frown * 0.012 + d.brow * 0.004];
      const bOut = [s * 37, 0.112 - e.brow_up * 0.022 + e.frown * 0.01];
      if(anime){
        const alarm=e.name==='alarm',smile=e.name==='smile';
        bIn[1]=alarm?.202:smile?.133:.096;bMid[1]=alarm?.259:smile?.174:.174;bOut[1]=alarm?.208:smile?.134:.150;
      }
      const brow = curve(through(bIn, bMid, bOut, 12).map(q => [q[0], q[1], 0.02]));
      if (facingAt(s * 20, 0.13) > (profile?.09:-.2)) items.push({ z: zOf(brow) + 0.03, paint: () => {
        if(anime){inkStroke(ctx,scr(brow),Math.max(panel?.brow??0,unit*anime.brow),ink,{head:.21,tail:.88,width:t=>1-.3*t});return;}
        const thick = panel?Math.max(panel.brow,unit*2.18):unit*(fine?2.18:3.4 + d.brow * 3 + (1 - d.female) * 1.6);
        inkStroke(ctx, scr(brow), thick, bw?ink:HAIR.s, { head: 0.08, tail: 0.75, width: (t) => 1 - t * 0.35 });
        if(fine){
          if(compact)return;
          for(let i=0;i<10;i++){
            const q=brow[i],b=brow[i+1],w=.86+.1*(i%3),dx=b[0]-q[0];
            inkStroke(ctx,[[q[0],q[1]+unit*.74],[q[0]+dx*.69,b[1]-unit*.87],[b[0]+dx*.4,b[1]-unit*1.12]],unit*w,ink,{head:.22,tail:.70});
          }
          return;
        }
        for (let k = 0; k < 4; k++) { const q = brow[k]; ctx.strokeStyle = bw?ink:HAIR.m; ctx.lineWidth = unit * 0.8; ctx.beginPath(); ctx.moveTo(q[0], q[1] + thick * 0.4); ctx.lineTo(q[0] + s * unit * 1.5 * (V.rot([1, 0, 0])[0]), q[1] - thick * 0.7); ctx.stroke(); }
      } });

      // nostrils and the wing of the nose
      if(fine && facingAt(s*9,-.36)>.14){
        const nostril=penCurve([s*3.0,-.395],[s*5.5,-.382],[s*8.4,-.393]);
        penStroke(nostril,2.2,ink,.09);
        if(!anime)penStroke(penCurve([s*12,-.337],[s*13.5,-.371],[s*10.4,-.399]),fine.line,ink,.078);
        if(!anime&&lamAt(s*11,-.27)<.26)penStroke(penCurve([s*7.7,-.055],[s*10.5,-.16],[s*11.6,-.275]),.83,ink,.07);
      }
      if (!fine && facingAt(s * 9, -0.36) > 0.12) {
        const wing = curve(through([s * 7.5, -0.32], [s * (11 + d.nose * 2), -0.365], [s * 6.5, -0.4], 8).map(q => [q[0], q[1], 0.01]));
        const nostril = curve(through([s * 2.2, -0.402], [s * 4.8, -0.392], [s * 6.8, -0.4], 6).map(q => [q[0], q[1], 0.012]));
        items.push({ z: zOf(wing) + 0.04, paint: () => {
          inkStroke(ctx, scr(wing), unit * 1.6, line(ink,0.85), { head: 0.45, tail: 0.2 });
          inkStroke(ctx, scr(nostril), unit * (2.6 + e.frown * 1.2), bw?ink:'#2a1214', { head: 0.3, tail: 0.3 });
        } });
      }
      // lines of the face: smile folds, worry and anger
      if (d.age > 0.55 || e.wide > 1.1 || e.open > 0.5) {
        const fold = curve(through([s * 12, -0.35], [s * 24, -0.48], [s * (29 * e.wide + 2), -0.63], 10).map(q => [q[0], q[1], 0.008]));
        items.push({ z: zOf(fold) + 0.02, paint: () => inkStroke(ctx, scr(fold), unit * 1.5, rgba(skin.d, 0.75), { head: 0.2, tail: 0.6 }) });
      }
      if (e.lines > 0.3 && e.frown > 0.3) {
        const gl = curve([[s * 2.6, 0.07, 0.02], [s * 3.2, 0.11, 0.02], [s * 3.6, 0.15, 0.02]]);
        items.push({ z: zOf(gl) + 0.03, paint: () => inkStroke(ctx, scr(gl), unit * 1.4, rgba(skin.d, 0.85)) });
      }
    }
    if (e.lines > 0.5 && e.brow_up > 0.3 || d.age > 0.75) {
      for (const [y0, amp] of [[0.3, 0.025], [0.38, 0.02], [0.45, 0.015]]) {
        const ln = curve([-22, -12, -4, 4, 12, 22].map(th => [th, y0 + (e.brow_up > 0.3 ? amp * (1 - Math.abs(th) / 22) : -0.004 * Math.cos(th / 4)), 0.02]));
        items.push({ z: zOf(ln) + 0.03, paint: () => inkStroke(ctx, scr(ln), unit * 1.2, rgba(skin.d, 0.6)) });
      }
    }

    if(fine){
      // Hatch across shallow cheek, under-eye and temple planes; the shade
      // direction is fixed on the same head for both camera positions.
      for(const side of [-1,1]){
        const hatches=compact?0:anime?(e.name==='smile'?4:0):panel?panel.hatch:fine.cheek_steps;
        for(let i=0;i<hatches;i++){
          const t=i/(hatches-1), a=side*(25+24*t), y=-.161-.060*Math.sin(t*Math.PI*.74)+.006*Math.sin(i*2.5);
          if(facingAt(a,y)<.14||lamAt(a,y)<-.16)continue;
          const len=.023+.064*Math.sin(t*Math.PI)**1.3;
          penStroke(penCurve([a,y],[a+side*2.7,y-len*.54],[a+side*4.4,y-len]),.62+.32*Math.sin(t*Math.PI));
        }
        for(let i=0;i<(compact||anime?0:4);i++){
          const a=side*(36+i*3.2),y=-.467-i*.015;
          if(facingAt(a,y)<.24||lamAt(a,y)<.04)continue;
          penStroke(penCurve([a,y],[a+side*1.35,y-.025],[a+side*1.6,y-.057]),.7);
        }
        for(let i=0;i<(compact||anime?0:3);i++){
          const a=side*(8+i*2),y=-.419-i*.01;
          if(facingAt(a,y)>.22&&lamAt(a,y)>.05)penStroke([[a,y],[a+side*.42,y-.022],[a+side*.54,y-.039]],.58);
        }
      }
    } else if(bw){
      // Only a few directional cheek ticks, anchored to the face, not gray wash.
      for(const side of [-1,1]) for(let i=0;i<4;i++){
        const th=side*(39+i*2.4), y=-.215-i*.011;
        if(facingAt(th,y)<.23||lamAt(th,y)<.1)continue;
        const hatch=curve([[th,y,.009],[th+side*2,y-.024,.009],[th+side*3,y-.044,.009]]);
        items.push({z:zOf(hatch)+.018,paint:()=>inkStroke(ctx,scr(hatch),unit*.76,ink,{head:.4,tail:.62})});
      }
    }

    // the nose's underside and a light on its tip
    const under = curve([[-5, -0.4, 0.01], [-2, -0.408, 0.01], [2, -0.408, 0.01], [5, -0.4, 0.01]]);
    const tip = P(-key[0] * 3, -0.29, 0.02);
    if (!fine && Math.abs(spec.yaw || 0) < 60) items.push({ z: zOf(under) + 0.08, paint: () => {
      inkStroke(ctx, scr(under), unit * 1.2, line(ink,0.6));
      if(bw)return;
      ctx.fillStyle = 'rgba(255,240,225,0.55)'; ctx.beginPath(); ctx.ellipse(tip[0], tip[1], unit * 2.4, unit * 1.6, 0, 0, 7); ctx.fill();
    } });

    // the mouth: lips, the line between them, and when open the teeth and the dark inside
    const n = 14;
    const corner = (t) => e.corners * 0.03 * t * t;
    const midLine = []; for (let k = 0; k <= n; k++) { const th = -T + 2 * T * k / n, t = Math.abs(th) / T; midLine.push([th, m0 + corner(t) - (1 - t) * 0.004, 0.012]); }
    const upTop = []; for (let k = 0; k <= n; k++) { const th = -T * 0.86 + 1.72 * T * k / n, t = Math.abs(th) / (T * 0.86); upTop.push([th, m0 + 0.03 + d.lips * 0.012 - 0.008 * Math.exp(-((th / 3) ** 2)) + 0.005 * Math.exp(-(((Math.abs(th) - 5) / 3) ** 2)) - t * t * 0.02 + corner(t) * 0.6, 0.01]); }
    const lowBot = []; for (let k = 0; k <= n; k++) { const th = -T * 0.72 + 1.44 * T * k / n, t = Math.abs(th) / (T * 0.72); lowBot.push([th, m0 - 0.05 - d.lips * 0.02 + t * t * 0.03, 0.012]); }
    const openIn = []; for (let k = 0; k <= n; k++) { const th = -T * 0.9 + 1.8 * T * k / n, t = Math.abs(th) / (T * 0.9); openIn.push([th, m0 - 0.006 - (1 - t * t) * 0.004, 0.012]); }
    const mouthItem = {
      z: zOf(curve(midLine)) + 0.05, paint: () => {
        const midS = scr(curve(midLine)), topS = scr(curve(upTop)), botS = scr(curve(lowBot));
        const lipC = d.female > 0.5 ? mix(skin.lip, '#b33a4c', 0.35) : mix(skin.lip, skin.s, 0.25);
        if(!bw){
        path(ctx, topS.concat(midS.slice(1, -1).reverse())); ctx.fillStyle = rgba(mix(lipC, '#000000', 0.15), 0.8 + d.female * 0.15); ctx.fill();
        path(ctx, midS.slice(2, -2).concat(botS.slice().reverse())); ctx.fillStyle = rgba(lipC, 0.55 + d.female * 0.3); ctx.fill();
        }
        if (e.open > 0.05) {
          const inS = scr(curve(openIn));
          const hole = midS.slice(1, -1).concat(inS.slice(1, -1).reverse());
          ctx.save(); path(ctx, hole); ctx.fillStyle = '#2a0c0e'; ctx.fill(); ctx.clip();
          const toothH = unit * 6.5;
          if (e.teeth !== 'none') { path(ctx, midS.concat(midS.slice().reverse().map(q => [q[0], q[1] + toothH]))); ctx.fillStyle = '#ece3d6'; ctx.fill(); }
          if (e.teeth === 'both') { path(ctx, inS.concat(inS.slice().reverse().map(q => [q[0], q[1] - toothH * 0.9]))); ctx.fillStyle = '#d9cfc2'; ctx.fill(); }
          const mid = inS[Math.floor(inS.length / 2)];
          ctx.fillStyle = '#8f3a3c'; ctx.beginPath(); ctx.ellipse(mid[0], mid[1] - unit * 2, unit * 14 * e.wide, unit * 6, 0, 0, 7); ctx.fill();
          ctx.restore();
          inkStroke(ctx, inS, unit * 2.0, ink, { head: 0.2, tail: 0.2 });
        }
        inkStroke(ctx, midS, unit * 2.3, ink, { head: 0.18, tail: 0.18, width: (t) => 0.8 + 0.5 * Math.abs(Math.cos(t * Math.PI)) });
        // a light on the lower lip and its shadow below
        const lb = botS; const ml = lb[Math.floor(lb.length / 2)];
        if(bw){inkStroke(ctx,lb.slice(3,-3),unit*.95,ink,{head:.55,tail:.55});return;}
        ctx.fillStyle = 'rgba(255,236,226,0.45)'; ctx.beginPath(); ctx.ellipse(ml[0] - unit * 3, ml[1] - unit * 4, unit * 5, unit * 1.4, 0, 0, 7); ctx.fill();
        inkStroke(ctx, lb.slice(3, -3), unit * 1.6, rgba(skin.d, 0.6));
      }
    };
    if(anime){
      const smile=e.name==='smile',alarm=e.name==='alarm';
      if(smile||alarm){
        const w=smile?23:13,h=smile?-.548:-.585;
        const a=[-w,h],b=[w,h];
        const top=penPts(penCurve(a,[0,smile?-.622:-.527],b,18));
        const low=penPts(penCurve(a,[0,smile?-.695:-.746],b,18));
        items.push({z:zOf(top)+.11,paint:()=>{
          path(ctx,scr(top).concat(scr(low).reverse()));ctx.fillStyle=ink;ctx.fill();
          if(smile&&!compact){ctx.save();ctx.clip();const teeth=penPts(penCurve([-19,-.562],[0,-.629],[19,-.562],18));inkStroke(ctx,teeth,unit*4.5,paper,{head:.82,tail:.82});ctx.restore();}
        }});
      }else penStroke(penCurve([-16,-.602],[2,-.581],[16,-.604]),anime.mouth,ink,.10);
    }else if(acted){
      // Contact line first; an alarm opens a real surface jaw below this line.
      const smile=e.corners>0, open=e.open, spread=e.wide*22;
      const h=smile?-.593+e.corners*.074:-.595;
      const a=[-spread,h], b=[spread,h];
      const lip=(mid,n=16)=>penCurve(a,[0,mid],b,n);
      const upper=lip(smile?-.600:-.572), lower=lip(-.594-open*.075);
      if(open>.05){
        const pts=penPts(upper).concat(penPts(lower).reverse());
        items.push({z:zOf(pts)+.086,paint:()=>{path(ctx,scr(pts));ctx.fillStyle=ink;ctx.fill();}});
        penStroke(penCurve([-9,-.639],[0,-.650],[9,-.639]),1.00,ink,.085);
      }else{
        penStroke(upper,2.4,ink,.090);
        penStroke(penCurve([-12,-.629],[0,-.643],[12,-.630]),1.12,ink,.075);
        for(const side of [-1,1])if(facingAt(side*spread,-.55)>.13){
          penStroke([[side*(spread-1),-.530],[side*spread,-.516],[side*(spread+1.8),-.514]],1.29,ink,.087);
        }
      }
      if(profile){
        const side=Math.sign(headYaw)*-1;
        const rimL=smile?-.587:-.592;
        const p0=[side*3,rimL,.019], p1=[side*21,smile?-.573:-.617,.021], p2=[side*(smile?38:34),smile?-.525:-.604,.02];
        penStroke(penCurve(p0,p1,p2),2.14,ink,.21);
        if(!smile)penStroke(penCurve([side*6,-.627],[side*18,-.637],[side*29,-.627]),1.22,ink,.20);
      }
    }else if(fine){
      // Broken lip edges keep paper highlights and avoid an outlined sticker.
      const lip=[[-22,-.607],[-14,-.591],[-7,-.593],[0,-.58],[6,-.592],[14,-.592],[22,-.607]];
      penStroke(lip,2.20,ink,.09);
      if(!compact){
      penStroke(penCurve([-13,-.582],[-6,-.552],[0,-.563]).slice(2),.78,ink,.075);
      penStroke(penCurve([1,-.562],[7,-.553],[13,-.576]).slice(1,8),.73,ink,.074);
      penStroke(penCurve([-13,-.622],[0,-.642],[15,-.620]).slice(2,9),1.06,ink,.077);
      penStroke(penCurve([-8,-.682],[-1,-.691],[9,-.675]),.83,ink,.057);
      for(const side of [-1,1])for(let i=0;i<4;i++){
        const a=side*(13+i*1.62);if(facingAt(a,-.604)>.1)penStroke([[a,-.600],[a-side*.62,-.614],[a-side*1.2,-.619]],.63,ink,.078);
      }
      }
    }else items.push(mouthItem);

    // moustache
    if (spec.moustache && spec.moustache !== 'none') {
      const w = spec.moustache === 'thin' ? 0.018 : 0.04;
      const curl = spec.moustache === 'handlebar';
      for (const s of [-1, 1]) {
        const top = [[s * 1.5, -0.455], [s * 12, -0.47], [s * 24, -0.515], [s * (T + 4), m0 - 0.01]];
        if (curl) top.push([s * (T + 12), m0 + 0.02], [s * (T + 15), m0 + 0.08]);
        else top.push([s * (T + 7), m0 - 0.05]);
        const stache = curve(top.map(q => [q[0], q[1], 0.05]));
        items.push({ z: zOf(stache) + 0.1, paint: () => {
          inkStroke(ctx, scr(stache), unit * w * 260, HAIR.s, { head: 0.08, tail: 0.85 });
          inkStroke(ctx, scr(stache).slice(0, 3), unit * w * 80, rgba(HAIR.spec, 0.55), { head: 0.3, tail: 0.6 });
        } });
      }
    }

    // locks of hair over the forehead, and long hair, braid or a topknot
    if (spec.hair !== 'bald' && spec.hair !== 'topknot') {
      const long = spec.hair === 'long_hair';
      for (let th = -66; th <= 66 && false; th += 11) {
        const j = hash(th + 7), s = Math.sign(th) || 1;
        const rootY = hairline(th) + 0.08, tipY = hairline(th) - (spec.hair === 'short_hair' ? 0.1 : 0.16) - j * 0.08;
        const lock = curve([[th, rootY, 0.07], [th + s * 4, (rootY + tipY) / 2, 0.06], [th + s * (6 + j * 5), tipY, 0.035]]);
        const lockL = curve([[th - 6, rootY, 0.07], [th + s * 3 - 4, (rootY + tipY) / 2 + 0.01, 0.06]]);
        const lit = lamAt(th, hairline(th)) > 0.1;
        items.push({ z: zOf(lock) + 0.06, paint: () => {
          const pts = [lockL[0], lockL[1], [lock[2][0], lock[2][1]], lock[1], lock[0]].map(q => [q[0], q[1]]);
          path(ctx, pts); ctx.fillStyle = lit ? HAIR.l : HAIR.m; ctx.fill();
          inkStroke(ctx, scr(lock), unit * 1.5, HAIR.s, { head: 0.1, tail: 0.6 });
        } });
      }
      // long hair: a curtain that falls from the crown, behind the shoulders,
      // cut into pointed locks at the ends, shaded both sides
      if (long) {
        const yA = 0.42, len = 2.15, U = 20;
        const cols = []; for (let a0 = 80; a0 <= 280; a0 += 5) cols.push(a0 > 180 ? a0 - 360 : a0);
        const tipU = (a) => { const t = (a + 400) / 8.5, f = t - Math.floor(t); return 0.8 + 0.2 * (1 - Math.abs(2 * f - 1)) * (0.55 + 0.45 * hash(Math.floor(t))); };
        const at = (a, u, inward) => {
          const base = H.surf(a, yA, 0.075), r = [Math.sin(a * R), 0, Math.cos(a * R)];
          const out = 0.04 * u + 0.12 * smooth(0, 0.45, u) + 0.025 * Math.sin(u * 7 + a * 0.15) * u - inward;
          const front = Math.abs(a) < 100 ? smooth(100, 80, Math.abs(a)) * 0.06 * u : 0; // locks by the face fall a little forward
          return [base[0] + r[0] * out, yA - u * len, base[2] + r[2] * out + front];
        };
        for (const side of [1, -1]) {
          const g = [];
          for (let i = 0; i <= U; i++) {
            const u = i / U, row = [];
            for (const a of cols) {
              const p = at(a, u, side > 0 ? 0 : 0.012), r = [Math.sin(a * R), 0, Math.cos(a * R)];
              const n = norm([r[0] * side, (0.3 * (1 - u) + 0.08) * side, r[2] * side]);
              const v = vert(p, n, { m: tipU(a) - u });
              v.sh = side > 0 ? v.lam : v.lam * 0.4 - 0.25;
              v.rim = side > 0 ? v.rim * 0.45 : 0;
              v.spec = side > 0 && v.lam > 0 ? Math.exp(-(((u - 0.2 - 0.04 * Math.sin(a * 0.2)) / 0.04) ** 2)) * (0.35 + 0.65 * Math.max(0, Math.sin(a * 0.9))) : 0;
              row.push(v);
            }
            g.push(row);
          }
          addMesh(g, () => side > 0 ? { l: HAIR.l, s: HAIR.m, d: HAIR.s, sheen: 'rgba(170,138,118,0.6)' } : { l: HAIR.m, s: HAIR.s, d: '#080505' }, { mask: true, line: 1.6, terminator: 0.12 });
        }
        // strands down the curtain
        for (let c = 1; c < cols.length - 1; c += 2) {
          const a = cols[c], j = hash(a * 3.1), um = tipU(a) - 0.04;
          const pts = []; for (let k = 0; k <= 10; k++) pts.push(at(a + (j - 0.5) * 2, 0.08 + (um - 0.08) * k / 10, -0.004));
          const sp = pts.map(q => { const v = V.rot(q), sc = V.screen(v); return [sc[0], sc[1], v[2]]; });
          const mid = sp[5];
          const nrm = V.rot(norm([Math.sin(a * R), 0.15, Math.cos(a * R)]))[2];
          if (nrm < 0.08) continue;
          items.push({ z: mid[2] + 0.004, paint: () => inkStroke(ctx, scr(sp), unit * (1.1 + j * 0.8), j > 0.6 ? rgba(HAIR.spec, 0.5) : rgba(HAIR.s, 0.7), { head: 0.3, tail: 0.5 }) });
        }
      }
      // a braid: the hair drawn back, then plaited and laid over one shoulder
      if (spec.hair === 'braid') {
        const st = hooks.braidMotion?H.surf(-124,-.15,.08):H.surf(-104, -0.05, 0.08);
        const N = panel?panel.links:13, segs = [], braidWorld=[];
        for (let k = 0; k <= N; k++) {
          const t = k / N;
          const q = [lerp(st[0], -0.58, smooth(0, 0.5, t)) + 0.04 * Math.sin(t * 3), lerp(-0.05, -2.25, t), lerp(st[2], 0.5, smooth(0, 0.42, t))];
          if(hooks.braidMotion){
            q[1]=lerp(-.15,-2.57,t);q[2]=lerp(st[2],-.54,smooth(0,.48,t));
            const m=hooks.braidMotion, flex=smooth(.20,1,t), lag=smooth(.55,1,t);
            q[0]+=flex*(m.x-.18)+lag*(m.tip_x-.20);
            q[2]+=flex*m.z+lag*(m.tip_z-.24);
            q[1]+=lag*(Math.abs(m.tip_x)+Math.abs(m.tip_z))*.24;
          }
          const w=pose?1-smooth(.025,.74,t):0;
          const swung=pose?pose.head.point(q):q;
          const p=pose?bodyPoint(q.map((v,i)=>lerp(v,swung[i],w))):bodyPoint(q);
          const v = V.rot(p), sc = V.screen(v); segs.push([sc[0], sc[1], v[2]]);if(mat)braidWorld.push(p);
        }
        for (let k = 0; k < N; k++) {
          const a = segs[k], b = segs[k + 1], w = panel?unit*(15-k*13/N*.55)*panel.braid:unit*(15-k*.55);
          const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
          for (const side of [-1, 1]) items.push({ z: Math.max(a[2], b[2]) + 0.02 + (k % 2 ? 0.001 : 0), paint: () => {
            ctx.save(); ctx.translate((a[0] + b[0]) / 2 + Math.cos(ang + Math.PI / 2) * side * w * 0.28, (a[1] + b[1]) / 2 + Math.sin(ang + Math.PI / 2) * side * w * 0.28); ctx.rotate(ang + side * 0.55);
            const len = Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.85;
            ctx.beginPath();
            if(fine){
              ctx.moveTo(-len,0);ctx.bezierCurveTo(-len*.8,-w*.39,len*.4,-w*.48,len,-w*.13);
              ctx.bezierCurveTo(len*.79,w*.25,-len*.38,w*.49,-len,0);ctx.closePath();
            } else ctx.ellipse(0, 0, len, w * 0.42, 0, 0, 7);
            const gg = ctx.createLinearGradient(0, -w * 0.4, 0, w * 0.4); gg.addColorStop(0, HAIR.l); gg.addColorStop(0.6, HAIR.m); gg.addColorStop(1, HAIR.s);
            ctx.fillStyle = bw?ink:gg; ctx.fill(); ctx.strokeStyle = bw?ink:HAIR.s; ctx.lineWidth = unit * 1.3; ctx.stroke();
            if(hooks.braidMotion){
              inkStroke(ctx,[[-len*.73,-w*.19],[-len*.21,-w*.28],[len*.45,-w*.24],[len*.78,-w*.12]],unit*(1.6+k*.06),'#a38263',{head:.52,tail:.75});
            }
            if(mat&&!compact){
              const axis=norm(add(braidWorld[k+1],braidWorld[k],-1));
              const across=norm(cross(axis,[0,0,1]));
              const n=norm(add([0,.19,.83],across,.64*side));
              const lit=clamp((dot(n,keyWorld)-mat.braid)*2.9,0,1);
              if(lit>.09)inkStroke(ctx,[[-len*.79,-w*.105],[-len*.24,-w*.23],[len*.25,-w*.22],[len*.71,-w*.128]],
                Math.max(panel?.stripe??0,unit*(1.8+lit*2.7)),paper,{head:.75,tail:.81});
            }else if(fine){
              for(let j=0;j<(compact?1:2);j++){
                const off=w*(j*.13-.21),mark=unit*(j?.76:1.14);
                inkStroke(ctx,[[-len*.78,off+w*.12],[-len*.35,off],[len*.21,off-w*.058],[len*.67,off-w*.018]],panel?Math.max(panel.stripe,mark):mark,paper,{head:.39,tail:.73});
              }
            }else{ctx.strokeStyle = bw?paper:rgba(HAIR.spec, 0.45); ctx.lineWidth = unit * 0.9; ctx.beginPath(); ctx.moveTo(-len * 0.6, -w * 0.12); ctx.lineTo(len * 0.5, -w * 0.18); ctx.stroke();}
            ctx.restore();
          } });
        }
        const tie = segs[N - 1], tail = segs[N];
        items.push({ z: tie[2] + 0.05, paint: () => {
          ctx.fillStyle = bw?paper:GOLD[1]; ctx.beginPath(); ctx.ellipse(tie[0], tie[1], unit * 7, unit * 4, 0.2, 0, 7); ctx.fill(); ctx.strokeStyle = bw?ink:GOLD[2]; ctx.lineWidth = unit; ctx.stroke();
          for (let f = -3; f <= 3; f++) inkStroke(ctx, [[tie[0] + f * unit * 1.6, tie[1] + unit * 3], [tail[0] + f * unit * 2.8, tail[1] + unit * 14]], unit * 2.4, bw?ink:f % 2 ? HAIR.m : HAIR.l, { head: 0.1, tail: 0.8 });
        } });
      }
    }
    if (spec.hair === 'topknot') {
      const c = V.rot([0, 1.08, -0.22]), sc = V.screen(c);
      items.push({ z: c[2] - 0.05, paint: () => {
        const r = V.S * 0.24;
        const gg = ctx.createRadialGradient(sc[0] - r * 0.3, sc[1] - r * 0.4, r * 0.1, sc[0], sc[1], r);
        gg.addColorStop(0, HAIR.l); gg.addColorStop(1, HAIR.s);
        ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(sc[0], sc[1], r, 0, 7); ctx.fill(); ctx.strokeStyle = ink; ctx.lineWidth = unit * 1.8; ctx.stroke();
        ctx.fillStyle = GOLD[1]; ctx.fillRect(sc[0] - r * 0.7, sc[1] + r * 0.55, r * 1.4, r * 0.22);
      } });
    }
    // headband or crown: a band round the head at the hairline
    if (jew.includes('headband') || jew.includes('crown')) {
      const band = []; for (let th = -110; th <= 110; th += 6) band.push([th, hairline(0) + 0.04 + (1 - Math.cos(th * R)) * 0.08, 0.09]);
      const bs = curve(band);
      items.push({ z: zOf(bs.filter(q => q[2] > 0)) + 0.12, paint: () => {
        const vis = bs.filter((q, i) => facingAt(band[i][0], band[i][1]) > -0.05);
        if (vis.length < 2) return;
        inkStroke(ctx, scr(vis), unit * 9, GOLD[1], { head: 0.02, tail: 0.02 });
        inkStroke(ctx, scr(vis).map(q => [q[0], q[1] - unit * 2]), unit * 2.5, GOLD[0], { head: 0.1, tail: 0.1 });
        if (jew.includes('crown')) for (let k = 2; k < vis.length - 2; k += 4) {
          const q = vis[k]; ctx.beginPath(); ctx.moveTo(q[0] - unit * 6, q[1] - unit * 3); ctx.lineTo(q[0], q[1] - unit * 22); ctx.lineTo(q[0] + unit * 6, q[1] - unit * 3); ctx.closePath(); ctx.fillStyle = GOLD[1]; ctx.fill(); ctx.strokeStyle = GOLD[2]; ctx.lineWidth = unit; ctx.stroke();
        }
      } });
    }
    if (jew.includes('nose_ring') && ((!profile&&!newView) || facingAt(-9,-.385)>-.03)) {
      const q = P(-9, -0.385, 0.02);
      items.push({ z: q[2] + 0.2, paint: () => { ctx.strokeStyle = bw?ink:GOLD[1]; ctx.lineWidth = unit * 1.6; ctx.beginPath(); ctx.arc(q[0], q[1] + unit * 4, unit * 4.5, -1.2, 3.6); ctx.stroke(); } });
    }
    if (jew.includes('necklace') && !tailored) {
      const beads = [];
      for (let th = -70; th <= 70; th += 7) { const s = Math.sin(th * R), c = Math.cos(th * R); const y = -1.5 - 0.22 * c * c; const W = interp([[-2.6, sw], [-1.9, sw], [-1.55, sw * 0.9], [-1.25, neckR + 0.02]], y); const p = [W * spow(s, 0.7) * 0.92, y, -0.12 + 0.62 * spow(c, 0.7) + 0.03]; const v = V.rot(p); const sc = V.screen(v); beads.push([sc[0], sc[1], v[2]]); }
      items.push({ z: zOf(beads) + 0.05, paint: () => { for (const b of beads) { if (b[2] < -0.1) continue; ctx.fillStyle = GOLD[1]; ctx.beginPath(); ctx.arc(b[0], b[1], unit * 3.2, 0, 7); ctx.fill(); ctx.fillStyle = GOLD[0]; ctx.beginPath(); ctx.arc(b[0] - unit, b[1] - unit, unit * 1.2, 0, 7); ctx.fill(); } } });
    }

    // paint far to near
    items.sort((a, b) => a.z - b.z);
    ctx.lineJoin = 'round';
    for (const it of items) it.paint();

    if(bw){
      // Flatten only the coverage from Canvas edge AA; all drawn materials above
      // already use ink or paper. The exported portrait has exactly two values.
      ctx.restore();
      if(direct)return; // Keep Canvas coverage on the close-up material edges.
      const data=ctx.getImageData(box.x,box.y,box.w,box.h), pix=data.data;
      if(hooks.sceneMatte){
        const {dark,light,cloth}=hooks.sceneMatte;
        for(let i=0;i<pix.length;i+=4){
          if(pix[i+3]<28){pix[i]=pix[i+1]=pix[i+2]=pix[i+3]=0;continue;}
          const v=pix[i]<66?dark:pix[i]<193?cloth:light;pix[i]=v[0];pix[i+1]=v[1];pix[i+2]=v[2];
        }
      }else for(let i=0;i<pix.length;i+=4){const v=pix[i]<128?0:255;pix[i]=pix[i+1]=pix[i+2]=v;pix[i+3]=255;}
      ctx.putImageData(data,box.x,box.y);return;
    }
    if (hooks.bare) { ctx.restore(); return; }
    // grade: a warm or cool wash, and a vignette
    ctx.fillStyle = L.tint; ctx.fillRect(box.x, box.y, box.w, box.h);
    const vg = ctx.createRadialGradient(box.x + box.w / 2, box.y + box.h * 0.42, box.h * 0.35, box.x + box.w / 2, box.y + box.h / 2, box.h * 0.85);
    vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, `rgba(0,0,0,${hooks.vignette ?? 0.55})`);
    ctx.fillStyle = vg; ctx.fillRect(box.x, box.y, box.w, box.h);
    for (let i = 0; i < 2600; i++) { // paper grain
      const x = box.x + hash(i * 1.37 + 0.5) * box.w, y = box.y + hash(i * 2.11 + 9.1) * box.h;
      ctx.fillStyle = hash(i * 3.3) > 0.5 ? 'rgba(255,240,220,0.05)' : 'rgba(10,0,20,0.07)'; ctx.fillRect(x, y, 1.6, 1.6);
    }
    ctx.restore();
  }

  // Measures the head as built (forms and all), from the front, for checks.
  function measure(spec) {
    const H = headModel({ ...spec, expression: { ...spec.expression, open: 0 } });
    const at = (th, y) => H.surf(th, y);
    let faceW = 0; for (let th = 60; th <= 120; th += 1) faceW = Math.max(faceW, Math.abs(at(th, 0)[0]));
    let crown = -9; for (let th = -30; th <= 30; th += 5) crown = Math.max(crown, at(th, 1)[1]);
    let chin = 9; for (let th = -20; th <= 20; th += 2) chin = Math.min(chin, at(th, -1)[1]);
    const eyesK = spec.dials.eyes;
    const inner = Math.abs(at(8.5, -0.012)[0]) * 2, outer = Math.abs(at(33 + eyesK * 2, 0.012)[0]) * 2;
    const eyeW = (outer - inner) / 2, pupils = Math.abs(at(21, 0)[0]) * 2;
    let noseW = 0; for (let th = 0; th <= 25; th += 0.5) { const p = at(th, -0.37), q = H.row(-0.37); if (p[2] - q[1] * Math.pow(Math.cos(th * R), 0.85) > 0.02) noseW = Math.max(noseW, Math.abs(p[0]) * 2); }
    const mouthW = Math.abs(at(27 * spec.expression.wide, -0.59)[0]) * 2;
    let asym = 0; for (let th = 0; th <= 180; th += 7) for (let y = -0.98; y <= 0.98; y += 0.07) { const a = at(th, y), b = at(-th, y); asym = Math.max(asym, Math.abs(a[0] + b[0]), Math.abs(a[1] - b[1]), Math.abs(a[2] - b[2])); }
    const noseTip = at(0, -0.31)[2], brow = at(0, 0.12)[2], eye = at(21, 0)[2];
    return { eyeLine: (crown - 0) / (crown - chin), eyeShare: eyeW / (faceW * 2), gap: inner / eyeW, nose: noseW / inner, mouth: mouthW / pupils, asym, noseOut: noseTip - brow, socket: brow - eye };
  }

  const api = { draw, measure };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  G.KosikaFace = api;
})(typeof window !== 'undefined' ? window : globalThis);
