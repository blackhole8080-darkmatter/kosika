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
        const k = smooth(mouthY - 0.004, mouthY - 0.016, y) * clamp(Math.cos(th * R) * 1.6, 0, 1);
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

  // ---------- the view ----------
  function viewer(spec, box) {
    const yaw = (spec.yaw || 0) * R, pitch = (spec.pitch || 0) * R;
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const S = box.h * 0.27;
    const ox = box.x + box.w * 0.5, oy = box.y + box.h * 0.36;
    function rot(p) { // world -> view
      const x = p[0] * cy + p[2] * sy, z = -p[0] * sy + p[2] * cy;
      const y = p[1] * cp - z * sp, z2 = p[1] * sp + z * cp;
      return [x, y, z2];
    }
    function screen(v) { const persp = 1 / (1 - v[2] * 0.045); return [ox + v[0] * S * persp, oy - v[1] * S * persp, v[2]]; }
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
  // hooks.vignette: how dark the frame's edge gets, 0 to 1 (0.55 if not given).
  // hooks.lights: coloured lights from effects, [{x, y, depth, hue, strength, reach}] with x, y and
  //   reach in canvas pixels and depth -1 (behind the figure) to 1 (in front). Each lights the
  //   figure in hard cel bands on top of the sky's key and rim light.
  function draw(ctx, spec, box, hooks = {}) {
    const L = LIGHTS[spec.light] || LIGHTS.dusk;
    const sk0 = SKIN[spec.skin] || SKIN.brown;
    const skin = { ...sk0, s: mix(sk0.s, L.amb, 0.22), d: mix(sk0.d, L.amb, 0.3) };
    const cloth = CLOTH[spec.cloth] || CLOTH.red;
    const e = spec.expression, d = spec.dials;
    const H = headModel(spec), V = viewer(spec, box);
    const key = norm(L.key), rimL = norm(L.rim), half = norm(add(key, [0, 0, 1]));
    const unit = V.S / 100;
    const ink = '#1c0f12';
    const jew = spec.jewellery || [];

    // backdrop
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    const g = ctx.createRadialGradient(box.x + box.w * 0.62, box.y + box.h * 0.3, box.h * 0.05, box.x + box.w * 0.5, box.y + box.h * 0.5, box.h * 0.85);
    g.addColorStop(0, L.bg[0]); g.addColorStop(0.45, L.bg[1]); g.addColorStop(1, L.bg[2]);
    ctx.fillStyle = g; ctx.fillRect(box.x, box.y, box.w, box.h);
    for (let i = 0; i < 26; i++) { // dust and embers in the air
      const x = box.x + hash(i * 3 + 1) * box.w, y = box.y + hash(i * 3 + 2) * box.h, r = 0.6 + hash(i * 7) * 1.8 * unit / 2;
      ctx.fillStyle = rgba(L.rimC, 0.12 + hash(i * 11) * 0.3); ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
    }

    if (hooks.under) { ctx.save(); hooks.under(ctx, box); ctx.restore(); }
    const items = []; // {z, paint()}
    const keyHead = norm(V.unrot(key));
    const FX = (hooks.lights || []).map(l => ({ pos: [(l.x - V.ox) / V.S, -(l.y - V.oy) / V.S, (l.depth || 0) * ((l.depth || 0) < 0 ? 2.4 : 1.1)], hue: l.hue, k: l.strength, reach: Math.max(l.reach / V.S, 0.2) }));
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
        const segs = contourSeg(q);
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
      let base = tri.map(v => { const b = { p: v.p, v: v.sh, r: v.rim, s: v.spec, m: v.m ?? 1, k: v.k ?? -1 }; for (const n of fxNames) b[n] = v[n]; return b; });
      if (opts.mask) base = cut(base, 0, 'm')[1];
      if (base.length < 3) return;
      // a second material where k > 0 (a sash, a shirt)
      const parts = c.other ? (([a, b]) => [[a, c], [b, c.other]])(cut(base, 0, 'k')) : [[base, c]];
      for (const [poly, cc] of parts) {
        if (poly.length < 3) continue;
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
      const [, rimPart] = cut(base, 0.42, 'r');
      if (rimPart.length >= 3) { ctx.save(); ctx.globalCompositeOperation = 'screen'; fillPoly(ctx, rimPart, rgba(L.rimC, 0.6)); ctx.restore(); }
    }
    function contourSeg(q) {
      const pts = [];
      for (let k = 0; k < 4; k++) {
        const a = q[k], b = q[(k + 1) % 4];
        if ((a.facing < 0) !== (b.facing < 0)) { const t = a.facing / (a.facing - b.facing); pts.push([lerp(a.p[0], b.p[0], t), lerp(a.p[1], b.p[1], t), lerp(a.lam, b.lam, t)]); }
      }
      return pts.length === 2 ? pts : null;
    }
    function paintContour(seg, q, opts) {
      const w = unit * (opts.line ?? 1.7) * (1.45 - 0.75 * clamp(seg[0][2] + 0.3, 0, 1));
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
      const v = vert(p, n, { th, y, rn: H.normal(th, y, 3) });
      // light follows the big forms (a wide normal), and the head shades itself
      const broad = dot(V.rot(H.normal(th, y, 2.6)), key);
      v.cast = broad > 0.0 && Math.abs(th) < 110 && H.shadowed(p, keyHead) ? 1 : 0;
      v.sh = broad - bm.dent * 2.2 - (y < -0.94 ? 0.3 : 0);
      return v;
    }));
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
      const bl = blushAt(th, y);
      let l = mix(skin.l, skin.b, bl * 0.55), s = mix(skin.s, skin.b, bl * 0.25);
      if (stubble && beardMask(th, y) > 0) { l = mix(l, '#4a3d46', 0.3); s = mix(s, '#2e242c', 0.3); }
      return { l, s, d: skin.d };
    }, { line: 1.7 - d.female * 0.45 });

    // ---- beard and hair as shells over the head ----
    // a shell over the head where mask(th, y) > 0, cut smoothly along mask = 0
    function shell(mask, liftAt, colors) {
      const g2 = YS.map(y => TH.map(th => {
        const m = mask(th, y);
        if (m < -0.06) return null;
        const lift = liftAt(th, y) * smooth(-0.02, 0.05, m);
        const p = H.surf(th, y, lift), n = H.normal(th, y);
        const v = vert(p, n, { th, y, m }); v.sh = v.lam * 0.9 + 0.05; v.spec *= 0.55 + 0.45 * Math.sin(th * 0.9 + y * 9); return v;
      }));
      addMesh(g2, () => colors, { terminator: 0.1, line: 1.9, mask: true });
    }
    if (spec.beard !== 'none' && !stubble) {
      const thick = spec.beard === 'full_beard' ? 0.055 : spec.beard === 'goatee' ? 0.035 : 0.022;
      shell(beardMask, (th, y) => thick * (0.4 + 0.6 * smooth(beardTop(th), beardTop(th) - 0.1, y)) + (y < -0.9 ? thick * 0.5 : 0), beardC);
    }
    const hairC = { l: HAIR.l, s: HAIR.m, d: HAIR.s, sheen: 'rgba(150,118,100,0.55)' };
    if (spec.hair !== 'bald') {
      const vol = spec.hair === 'topknot' ? 0.03 : spec.hair === 'short_hair' ? 0.05 : spec.hair === 'long_hair' ? 0.085 : 0.065;
      const smoothLine = spec.hair === 'long_hair' || (spec.hair === 'braid' && d.female > 0.5);
      const locks = (th) => { const a = Math.abs(th); if (a > 80 || spec.hair === 'topknot') return 0; if (smoothLine) return 0.05 * smooth(10, 60, a) + 0.15 * Math.exp(-(((th + 22) / 20) ** 2)) - 0.04 * Math.exp(-(((th - 16) / 4) ** 2)); const u = (th + 200) / 10.5, f = u - Math.floor(u), j = hash(Math.floor(u)); return (1 - Math.abs(2 * f - 1)) ** 1.6 * (0.07 + j * 0.07) * smooth(80, 55, a); };
      shell((th, y) => y - hairline(th) + locks(th), (th, y) => vol * (0.55 + 0.45 * smooth(-0.6, 0.9, y)) + 0.012 * Math.sin(th * 0.5) * smooth(0.3, 0.9, y), hairC);
    }

    // ---- neck and shoulders ----
    const mass = d.mass;
    const neckR = 0.35 + mass * 0.08 - d.female * 0.08;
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
    const dressed = !/warrior/.test(spec.words || '') && !/bare/.test(spec.words || '');
    const sw = 1.35 + mass * 0.55 - d.female * 0.35;
    const drop = 0.36 + d.female * 0.1;
    const chestAt = (th, y, W, D, lift = 0) => { const s = Math.sin(th * R), c = Math.cos(th * R); return [W * spow(s, 0.8) * (1 + lift), y - Math.abs(s) ** 1.6 * drop * smooth(-2.2, -1.3, y), -0.2 + D * spow(c, 0.8) * (1 + lift)]; };
    const chestW = (y) => [interp([[-2.6, sw * 0.93], [-1.8, sw], [-1.55, sw * 0.9], [-1.25, neckR + 0.02]], y), interp([[-2.6, 0.6], [-1.9, 0.62], [-1.25, neckR * 1.12]], y)];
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

    // ---- features, on the face ----
    const P = (th, y, lift = 0.006) => { const p = H.surf(th, y, lift); const v = V.rot(p); const s = V.screen(v); return [s[0], s[1], v[2]]; };
    const facingAt = (th, y) => V.rot(H.normal(th, y))[2];
    const lamAt = (th, y) => dot(V.rot(H.normal(th, y)), key);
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
    if (spec.hair !== 'bald') strands((th, y) => y - hairline(th) - 0.03, () => 0.055, 0.98, -0.5, -0.09, rgba(HAIR.s, 0.6), rgba(HAIR.spec, 0.45));

    const curve = (pts) => pts.map(q => P(q[0], q[1], q[2] ?? 0.006));
    const zOf = (pts) => pts.reduce((a, q) => a + q[2], 0) / pts.length + 0.02;
    const scr = (pts) => pts.map(q => [q[0], q[1]]);

    // the neck's long muscles and the collarbones
    {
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

    for (const s of [-1, 1]) {
      // ears
      const ear = [];
      const rootTh = s * 100;
      const outline = [[0, 0.1], [0.045, 0.125], [0.1, 0.1], [0.125, 0.02], [0.115, -0.08], [0.085, -0.17], [0.065, -0.25], [0.04, -0.33], [0.012, -0.34], [0, -0.26]];
      const root = H.surf(rootTh, -0.12);
      const out = norm([Math.sin(rootTh * R), 0, Math.cos(rootTh * R) * 0.4 - 0.7]);
      for (const [u, v] of outline) ear.push(add(add(root, out, u * 0.9), [0, 1, 0], v));
      const earS = ear.map(p => { const v = V.rot(p); const sc = V.screen(v); return [sc[0], sc[1], v[2]]; });
      const earLam = dot(V.rot(norm([Math.sin(rootTh * R), 0.1, Math.cos(rootTh * R)])), key);
      items.push({ z: zOf(earS) - 0.05, paint: () => {
        path(ctx, scr(earS)); ctx.fillStyle = mix(earLam > 0.05 ? skin.l : skin.s, skin.b, 0.35); ctx.fill();
        ctx.strokeStyle = ink; ctx.lineWidth = unit * 1.5; ctx.lineJoin = 'round'; ctx.stroke();
        const inner = earS.slice(1, 7).map((q, i) => [lerp(q[0], earS[0][0], 0.38), lerp(q[1], earS[0][1], 0.3)]);
        inkStroke(ctx, inner, unit * 1.3, rgba('#3a1a1c', 0.8));
        if (jew.includes('earrings')) {
          const lobe = earS[8];
          ctx.strokeStyle = GOLD[1]; ctx.lineWidth = unit * 2.2; ctx.beginPath(); ctx.ellipse(lobe[0], lobe[1] + unit * 7, unit * 5.5, unit * 7, 0, 0, 7); ctx.stroke();
          ctx.strokeStyle = GOLD[0]; ctx.lineWidth = unit * 0.9; ctx.beginPath(); ctx.ellipse(lobe[0], lobe[1] + unit * 7, unit * 5.5, unit * 7, 0, 3.6, 5.2); ctx.stroke();
        }
      } });

      // eyes
      const eyesK = 0.9 + d.eyes * 0.25;
      const A = [s * 8.5, -0.012], B = [s * (33 + d.eyes * 2), 0.012 - d.female * 0.0];
      const lidPeak = [s * 19, -0.004 + 0.046 * e.lids * eyesK - e.squint * 0.006];
      const lowPeak = [s * 23, -0.045 * eyesK + e.squint * 0.032];
      const up = through(A, lidPeak, B, 12), low = through(A, lowPeak, B, 12);
      if (facingAt(s * 21, 0) > -0.25) {
        const upS = curve(up.map(q => [q[0], q[1], 0.004])), lowS = curve(low.map(q => [q[0], q[1], 0.004]));
        const lit = lamAt(s * 21, 0) - 0.15 > 0.06;
        const irisC = [s * (21 + e.gaze * 2) , -0.004];
        const ir = 5.4 * eyesK, iry = 0.047 * eyesK;
        const irisPts = []; for (let k = 0; k < 24; k++) { const a = k / 24 * Math.PI * 2; irisPts.push([irisC[0] + Math.cos(a) * ir, irisC[1] + Math.sin(a) * iry, 0.012]); }
        const irisS = curve(irisPts), pupS = curve(irisPts.map(q => [irisC[0] + (q[0] - irisC[0]) * (e.name === 'rage' ? 0.32 : 0.45), irisC[1] + (q[1] - irisC[1]) * (e.name === 'rage' ? 0.32 : 0.45), 0.013]));
        const crease = curve(through([s * 10, 0.03], [s * 20, 0.05 + 0.04 * e.lids * eyesK], [s * 33, 0.03], 10).map(q => [q[0], q[1], 0.004]));
        items.push({ z: zOf(upS) + 0.03, paint: () => {
          const white = scr(upS).concat(scr(lowS).reverse());
          ctx.save(); path(ctx, white); ctx.fillStyle = lit ? '#efe4da' : '#c7b4b2'; ctx.fill(); ctx.clip();
          // iris: dark above, warm light below, then the pupil and two catchlights
          path(ctx, scr(irisS));
          const c0 = irisS[18], c1 = irisS[6];
          const ig = ctx.createLinearGradient(c0[0], c0[1], c1[0], c1[1]);
          ig.addColorStop(0, '#1d0f0b'); ig.addColorStop(0.55, '#4a2814'); ig.addColorStop(1, '#b9782f');
          ctx.fillStyle = ig; ctx.fill(); ctx.strokeStyle = '#140807'; ctx.lineWidth = unit * 0.9; ctx.stroke();
          path(ctx, scr(pupS)); ctx.fillStyle = '#0b0405'; ctx.fill();
          ctx.fillStyle = 'rgba(70,30,40,0.45)'; path(ctx, scr(upS).concat(scr(upS).reverse().map(q => [q[0], q[1] + unit * 4.5]))); ctx.fill();
          const cx = irisS.reduce((a, q) => a + q[0], 0) / irisS.length, cy = irisS.reduce((a, q) => a + q[1], 0) / irisS.length;
          ctx.fillStyle = '#fffaf0'; ctx.beginPath(); ctx.ellipse(cx - unit * 2.6, cy - unit * 2.4, unit * 1.7, unit * 1.3, -0.4, 0, 7); ctx.fill();
          ctx.fillStyle = rgba(L.rimC, 0.8); ctx.beginPath(); ctx.arc(cx + unit * 2.2, cy + unit * 2.6, unit * 0.8, 0, 7); ctx.fill();
          ctx.restore();
          // lids: a heavy upper line with a flick at the outer corner, a light lower line, the crease
          const upper = scr(upS);
          const end = upper[upper.length - 1], prev = upper[upper.length - 3];
          upper.push([end[0] + (end[0] - prev[0]) * 0.9, end[1] + (end[1] - prev[1]) * 0.9 - unit * 1.2]);
          inkStroke(ctx, upper, unit * (3.3 + d.female * 0.8), ink, { head: 0.25, tail: 0.18, width: (t) => 0.75 + 0.35 * Math.sin(t * Math.PI * 0.9) });
          if (d.female > 0.5) for (const k of [5, 7, 9, 10, 11, 12]) { // lashes, longer toward the outer corner
            const a = upper[k - 1], b = upper[Math.min(k + 1, upper.length - 1)], tx = b[0] - a[0], ty = b[1] - a[1], tl = Math.hypot(tx, ty) || 1;
            let nx = ty / tl, ny = -tx / tl; if (ny > 0) { nx = -nx; ny = -ny; }
            const L0 = unit * (2.5 + k * 0.45), q = upper[k];
            inkStroke(ctx, [[q[0], q[1]], [q[0] + nx * L0 * 0.6 + tx / tl * L0 * 0.25, q[1] + ny * L0 * 0.6 + ty / tl * L0 * 0.2], [q[0] + nx * L0 + tx / tl * L0 * 0.7, q[1] + ny * L0 * 0.9 + ty / tl * L0 * 0.5]], unit * 1.3, ink, { head: 0.1, tail: 0.9 });
          }
          inkStroke(ctx, scr(lowS).slice(4), unit * 1.3, rgba('#3b1a1d', 0.75), { head: 0.5, tail: 0.3 });
          inkStroke(ctx, scr(crease), unit * 1.2, rgba('#3b1a1d', 0.55), { head: 0.4, tail: 0.4 });
          if (d.age > 0.6 || e.name === 'pain') inkStroke(ctx, curve(through([s * 12, -0.075], [s * 22, -0.1], [s * 32, -0.065], 8)).map(q => [q[0], q[1]]), unit * 1.1, rgba(skin.d, 0.6));
        } });
      }

      // brows
      const bIn = [s * (7 - e.frown * 2.5), 0.103 + e.brow_up * 0.05 - e.frown * 0.05];
      const bMid = [s * 20, 0.138 + e.brow_up * 0.012 - e.frown * 0.012 + d.brow * 0.004];
      const bOut = [s * 37, 0.112 - e.brow_up * 0.022 + e.frown * 0.01];
      const brow = curve(through(bIn, bMid, bOut, 12).map(q => [q[0], q[1], 0.02]));
      if (facingAt(s * 20, 0.13) > -0.2) items.push({ z: zOf(brow) + 0.03, paint: () => {
        const thick = unit * (3.4 + d.brow * 3 + (1 - d.female) * 1.6);
        inkStroke(ctx, scr(brow), thick, HAIR.s, { head: 0.08, tail: 0.75, width: (t) => 1 - t * 0.35 });
        for (let k = 0; k < 4; k++) { const q = brow[k]; ctx.strokeStyle = HAIR.m; ctx.lineWidth = unit * 0.8; ctx.beginPath(); ctx.moveTo(q[0], q[1] + thick * 0.4); ctx.lineTo(q[0] + s * unit * 1.5 * (V.rot([1, 0, 0])[0]), q[1] - thick * 0.7); ctx.stroke(); }
      } });

      // nostrils and the wing of the nose
      if (facingAt(s * 9, -0.36) > 0.12) {
        const wing = curve(through([s * 7.5, -0.32], [s * (11 + d.nose * 2), -0.365], [s * 6.5, -0.4], 8).map(q => [q[0], q[1], 0.01]));
        const nostril = curve(through([s * 2.2, -0.402], [s * 4.8, -0.392], [s * 6.8, -0.4], 6).map(q => [q[0], q[1], 0.012]));
        items.push({ z: zOf(wing) + 0.04, paint: () => {
          inkStroke(ctx, scr(wing), unit * 1.6, rgba(ink, 0.85), { head: 0.45, tail: 0.2 });
          inkStroke(ctx, scr(nostril), unit * (2.6 + e.frown * 1.2), '#2a1214', { head: 0.3, tail: 0.3 });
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

    // the nose's underside and a light on its tip
    const under = curve([[-5, -0.4, 0.01], [-2, -0.408, 0.01], [2, -0.408, 0.01], [5, -0.4, 0.01]]);
    const tip = P(-key[0] * 3, -0.29, 0.02);
    if (Math.abs(spec.yaw || 0) < 60) items.push({ z: zOf(under) + 0.08, paint: () => {
      inkStroke(ctx, scr(under), unit * 1.2, rgba(ink, 0.6));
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
        path(ctx, topS.concat(midS.slice(1, -1).reverse())); ctx.fillStyle = rgba(mix(lipC, '#000000', 0.15), 0.8 + d.female * 0.15); ctx.fill();
        path(ctx, midS.slice(2, -2).concat(botS.slice().reverse())); ctx.fillStyle = rgba(lipC, 0.55 + d.female * 0.3); ctx.fill();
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
        ctx.fillStyle = 'rgba(255,236,226,0.45)'; ctx.beginPath(); ctx.ellipse(ml[0] - unit * 3, ml[1] - unit * 4, unit * 5, unit * 1.4, 0, 0, 7); ctx.fill();
        inkStroke(ctx, lb.slice(3, -3), unit * 1.6, rgba(skin.d, 0.6));
      }
    };
    items.push(mouthItem);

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
        const st = H.surf(-104, -0.05, 0.08);
        const N = 13, segs = [];
        for (let k = 0; k <= N; k++) {
          const t = k / N;
          const q = [lerp(st[0], -0.58, smooth(0, 0.5, t)) + 0.04 * Math.sin(t * 3), lerp(-0.05, -2.25, t), lerp(st[2], 0.5, smooth(0, 0.42, t))];
          const v = V.rot(q), sc = V.screen(v); segs.push([sc[0], sc[1], v[2]]);
        }
        for (let k = 0; k < N; k++) {
          const a = segs[k], b = segs[k + 1], w = unit * (15 - k * 0.55);
          const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
          for (const side of [-1, 1]) items.push({ z: Math.max(a[2], b[2]) + 0.02 + (k % 2 ? 0.001 : 0), paint: () => {
            ctx.save(); ctx.translate((a[0] + b[0]) / 2 + Math.cos(ang + Math.PI / 2) * side * w * 0.28, (a[1] + b[1]) / 2 + Math.sin(ang + Math.PI / 2) * side * w * 0.28); ctx.rotate(ang + side * 0.55);
            const len = Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.85;
            ctx.beginPath(); ctx.ellipse(0, 0, len, w * 0.42, 0, 0, 7);
            const gg = ctx.createLinearGradient(0, -w * 0.4, 0, w * 0.4); gg.addColorStop(0, HAIR.l); gg.addColorStop(0.6, HAIR.m); gg.addColorStop(1, HAIR.s);
            ctx.fillStyle = gg; ctx.fill(); ctx.strokeStyle = HAIR.s; ctx.lineWidth = unit * 1.3; ctx.stroke();
            ctx.strokeStyle = rgba(HAIR.spec, 0.45); ctx.lineWidth = unit * 0.9; ctx.beginPath(); ctx.moveTo(-len * 0.6, -w * 0.12); ctx.lineTo(len * 0.5, -w * 0.18); ctx.stroke();
            ctx.restore();
          } });
        }
        const tie = segs[N - 1], tail = segs[N];
        items.push({ z: tie[2] + 0.05, paint: () => {
          ctx.fillStyle = GOLD[1]; ctx.beginPath(); ctx.ellipse(tie[0], tie[1], unit * 7, unit * 4, 0.2, 0, 7); ctx.fill(); ctx.strokeStyle = GOLD[2]; ctx.lineWidth = unit; ctx.stroke();
          for (let f = -3; f <= 3; f++) inkStroke(ctx, [[tie[0] + f * unit * 1.6, tie[1] + unit * 3], [tail[0] + f * unit * 2.8, tail[1] + unit * 14]], unit * 2.4, f % 2 ? HAIR.m : HAIR.l, { head: 0.1, tail: 0.8 });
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
    if (jew.includes('nose_ring')) {
      const q = P(-9, -0.385, 0.02);
      items.push({ z: q[2] + 0.2, paint: () => { ctx.strokeStyle = GOLD[1]; ctx.lineWidth = unit * 1.6; ctx.beginPath(); ctx.arc(q[0], q[1] + unit * 4, unit * 4.5, -1.2, 3.6); ctx.stroke(); } });
    }
    if (jew.includes('necklace')) {
      const beads = [];
      for (let th = -70; th <= 70; th += 7) { const s = Math.sin(th * R), c = Math.cos(th * R); const y = -1.5 - 0.22 * c * c; const W = interp([[-2.6, sw], [-1.9, sw], [-1.55, sw * 0.9], [-1.25, neckR + 0.02]], y); const p = [W * spow(s, 0.7) * 0.92, y, -0.12 + 0.62 * spow(c, 0.7) + 0.03]; const v = V.rot(p); const sc = V.screen(v); beads.push([sc[0], sc[1], v[2]]); }
      items.push({ z: zOf(beads) + 0.05, paint: () => { for (const b of beads) { if (b[2] < -0.1) continue; ctx.fillStyle = GOLD[1]; ctx.beginPath(); ctx.arc(b[0], b[1], unit * 3.2, 0, 7); ctx.fill(); ctx.fillStyle = GOLD[0]; ctx.beginPath(); ctx.arc(b[0] - unit, b[1] - unit, unit * 1.2, 0, 7); ctx.fill(); } } });
    }

    // paint far to near
    items.sort((a, b) => a.z - b.z);
    ctx.lineJoin = 'round';
    for (const it of items) it.paint();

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
