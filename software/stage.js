// Kosika Anime Stage painter: paints one staged frame that std/anime_stage.kos
// decides (a still from workflow as_stage, or one drawing of a film from
// as_film) onto a 2D canvas:
//
//   the world      software/world.js, or a picture of it painted once
//   each figure    a backlit silhouette: dark against the glowing sky, a rim of
//                  sunlight on the edges facing the sun, a contact shadow, feet,
//                  a topknot and a sash streaming in the wind
//   smears        a fast blade's sweep since the last drawing (Kosika's trails)
//   story lights   the clash lights the side of each figure facing it, then
//                  flashes: bloom, a star and sparks that fly out as it ages
//   the grade      shadows lean to one colour, lights to another
//
//   KosikaStage.paint(ctx, st, W, H, { world, t, grade, measure })
//     world    a canvas already holding the painted world (else it is painted)
//     t        seconds into a film: the cloth waves with it
//     grade    true grades every frame (a film), not only lit ones
//   returns { worldOnly, masks }: the world's pixels and each figure's, to measure
//
// Kosika decides and checks the staging; this file only paints it.
(function () {
  function paint(ctx, st, W, H, o = {}) {
    const u = H / 100, sky = st.world.sky, sx = sky.sun_x * u, sy = sky.sun_y * u;
    const layer = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
    if (o.world) ctx.drawImage(o.world, 0, 0); else KosikaWorld.paint(ctx, st.world, W, H);
    // the floor of the stage catches the low sun: a sheen on the dust between us
    // and the sun, so a figure lying on it still reads dark against it
    const floor = st.world.shapes.find(s => s.kind === 'ground');
    if (floor) {
      const p = floor.points, path = new Path2D(); path.moveTo(p[0] * u, p[1] * u);
      for (let i = 2; i < p.length; i += 2) path.lineTo(p[i] * u, p[i + 1] * u);
      path.closePath();
      // brightest along the line the figures stand on, under the sun
      const line = (st.feet.length ? st.feet.reduce((a, b) => a + b, 0) / st.feet.length : Math.min(...p.filter((_, i) => i % 2 === 1))) * u;
      ctx.save(); ctx.clip(path); ctx.globalCompositeOperation = 'screen';
      ctx.translate(sx, line); ctx.scale(1, 0.2);
      const sh = ctx.createRadialGradient(0, 0, 0, 0, 0, W * 0.6);
      const [hr, hg, hb] = [1, 3, 5].map(i => parseInt(sky.horizon.slice(i, i + 2), 16));
      sh.addColorStop(0, `rgba(${hr},${hg},${hb},0.8)`); sh.addColorStop(0.5, `rgba(${hr},${hg},${hb},0.45)`); sh.addColorStop(1, `rgba(${hr},${hg},${hb},0)`);
      ctx.fillStyle = sh; ctx.fillRect(-W, -H * 7, W * 2, H * 14); ctx.restore();
    }
    const worldOnly = o.measure === false ? null : ctx.getImageData(0, 0, W, H).data.slice();
    const t = o.t || 0;
    function shape(x, s) {
      x.save(); x.translate(s.x * u, s.y * u); x.rotate(-s.deg * Math.PI / 180);
      const w = s.w * u, h = s.h * u;
      x.beginPath();
      if (s.shape === 'circle') x.ellipse(0, 0, w / 2, h / 2, 0, 0, 7);
      else if (s.shape === 'blade') { x.moveTo(-w / 2, -h / 2); x.lineTo(w / 2, -h / 2); x.lineTo(w / 2, h / 2 - w * 2); x.lineTo(0, h / 2); x.lineTo(-w / 2, h / 2 - w * 2); x.closePath(); }
      else if (s.shape === 'tri') { x.moveTo(0, -h / 2); x.lineTo(w / 2, h / 2); x.lineTo(-w / 2, h / 2); x.closePath(); }
      else if (s.part === 'torso') {
        // a drawn chest: narrow at the waist (local +y), widening through the ribs
        // to broad, rounded shoulders, with the neck rising from the top
        const P = [[0.3, 0.5], [0.33, 0.25], [0.44, 0.02], [0.56, -0.2], [0.62, -0.36], [0.5, -0.48], [0.2, -0.5]];
        const pts = P.map(([k, y]) => [k * w, y * h]).concat(P.slice().reverse().map(([k, y]) => [-k * w, y * h]));
        const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], n = pts.length, m0 = mid(pts[n - 1], pts[0]);
        x.moveTo(m0[0], m0[1]);
        for (let i = 0; i < n; i++) { const m = mid(pts[i], pts[(i + 1) % n]); x.quadraticCurveTo(pts[i][0], pts[i][1], m[0], m[1]); }
        x.closePath();
      }
      else if (s.shape === 'capsule' && TAPER[base(s.part)]) {
        // a drawn limb: wide at the joint it hangs from, narrower at the far end
        const [t0, t1] = TAPER[base(s.part)], up = base(s.part) === 'torso' ? 1 : -1;
        const a = w * t0 / 2, b = w * t1 / 2, y0 = up * (h / 2 - a), y1 = -up * (h / 2 - b);
        // three solid pieces, each filled on its own so no winding can cut a hole
        x.moveTo(-a, y0); x.quadraticCurveTo(-(a + b) / 2 * 1.06, (y0 + y1) / 2, -b, y1); x.lineTo(b, y1); x.quadraticCurveTo((a + b) / 2 * 1.06, (y0 + y1) / 2, a, y0); x.closePath(); x.fill();
        x.beginPath(); x.arc(0, y0, a, 0, 7); x.fill();
        x.beginPath(); x.arc(0, y1, b, 0, 7);
      }
      else x.roundRect(-w / 2, -h / 2, w, h, s.shape === 'capsule' ? Math.min(w, h) / 2 : 0.6 * u);
      x.fill(); x.restore();
    }
    // a part's long axis on screen, from the joint it hangs from (a) to its far end (b)
    function ends(s) {
      const t = -s.deg * Math.PI / 180, ax = -Math.sin(t), ay = Math.cos(t), half = s.h * u / 2, up = ['torso', 'neck', 'head'].includes(s.part) ? 1 : -1;
      return { a: [s.x * u + ax * half * up, s.y * u + ay * half * up], b: [s.x * u - ax * half * up, s.y * u - ay * half * up], ax: -ax * up, ay: -ay * up };
    }
    // drawing on top of the puppet: feet, clothes, a face, a topknot and a sash streaming in the wind
    function dress(x, parts, a, t) {
      const by = (n) => parts.find(s => s.part === n), wind = a.facing; // hair and cloth stream behind, the way the figure moves
      for (const n of ['shin_l', 'shin_r']) {
        const s = by(n); if (!s) continue; const e = ends(s), L = s.w * u * 2.1;
        // the foot points the way the figure faces, square to the shin
        const fx = -e.ay * a.facing, fy = e.ax * a.facing, sgn = Math.sign(fx * a.facing) || 1;
        x.beginPath(); x.ellipse(e.b[0] + fx * L * 0.35 * sgn, e.b[1] + fy * L * 0.35 * sgn, L * 0.62, s.w * u * 0.42, Math.atan2(fy, fx), 0, 7); x.fill();
      }
      // clothes over the rig, so the cut-out reads as a person: a tunic skirt
      // flaring over the thighs, a broad chest, shoulder guards, wrist wraps,
      // and a face in profile
      const at = (e, k) => [e.a[0] + (e.b[0] - e.a[0]) * k, e.a[1] + (e.b[1] - e.a[1]) * k];
      const oval = (c, e, along, across) => { x.beginPath(); x.ellipse(c[0], c[1], along, across, Math.atan2(e.ay, e.ax), 0, 7); x.fill(); };
      const tor = by('torso');
      if (tor) {
        const e = ends(tor), w = tor.w * u, px = -e.ay, py = e.ax, pts = [];
        const waist = at(e, 0.1);
        pts.push([waist[0] + px * w * 0.31, waist[1] + py * w * 0.31], [waist[0] - px * w * 0.31, waist[1] - py * w * 0.31]);
        const hem = [];
        for (const n of ['thigh_l', 'thigh_r']) {
          const th = by(n); if (!th) continue; const f = ends(th), c = at(f, 0.55), tw = th.w * u * 0.6;
          pts.push([c[0] - f.ay * tw, c[1] + f.ax * tw], [c[0] + f.ay * tw, c[1] - f.ax * tw]); hem.push(c);
        }
        if (hem.length === 2) { // the hem trails behind in the wind
          const m = [(hem[0][0] + hem[1][0]) / 2, (hem[0][1] + hem[1][1]) / 2];
          pts.push([m[0] - a.facing * u * (1.6 + 0.5 * Math.sin(t * 1.3)), m[1] + u * 0.6]);
        }
        hull(x, pts);
        // the trapezius: the slope from the neck down to the shoulders
        const nk = by('neck');
        if (nk) { const f = ends(nk), m = at(f, 0.55), top = at(e, 0.93), nw = nk.w * u * 0.5;
          hull(x, [[m[0] - f.ay * nw, m[1] + f.ax * nw], [m[0] + f.ay * nw, m[1] - f.ax * nw], [top[0] + px * w * 0.66, top[1] + py * w * 0.66], [top[0] - px * w * 0.66, top[1] - py * w * 0.66]]); }
      }
      // muscle on the limbs: biceps, forearm, thigh and calf bulges break the straight edges
      const bulge = (n, k, along, across, back) => { const s = by(n); if (!s) return; const e = ends(s), c = at(e, k), o = -a.facing * s.w * u * back; oval([c[0] + o, c[1]], e, s.h * u * along, s.w * u * across); };
      for (const sd of ['l', 'r']) {
        bulge('upper_arm_' + sd, 0.45, 0.3, 0.64, 0); bulge('fore_arm_' + sd, 0.3, 0.27, 0.62, 0);
        bulge('thigh_' + sd, 0.4, 0.3, 0.6, -0.08); bulge('shin_' + sd, 0.3, 0.24, 0.62, 0.2);
      }
      for (const n of ['upper_arm_l', 'upper_arm_r']) { const s = by(n); if (s) oval(at(ends(s), 0.14), ends(s), s.w * u * 1.25, s.w * u * 0.95); }
      for (const n of ['fore_arm_l', 'fore_arm_r']) { const s = by(n); if (s) oval(at(ends(s), 0.74), ends(s), s.w * u * 0.95, s.w * u * 0.68); }
      const h = by('head'), hip = by('hips');
      if (h) { // a nose and brow to the front, a mass of hair behind
        const e = ends(h), r = h.w * u / 2, fx = -e.ay * a.facing, fy = e.ax * a.facing, cx = h.x * u, cy = h.y * u;
        x.beginPath(); x.moveTo(cx + fx * r * 0.7 + e.ax * r * 0.35, cy + fy * r * 0.7 + e.ay * r * 0.35);
        x.lineTo(cx + fx * r * 1.28 - e.ax * r * 0.05, cy + fy * r * 1.28 - e.ay * r * 0.05);
        x.lineTo(cx + fx * r * 0.8 - e.ax * r * 0.3, cy + fy * r * 0.8 - e.ay * r * 0.3); x.closePath(); x.fill();
        x.beginPath(); x.ellipse(cx - fx * r * 0.3 + e.ax * r * 0.2, cy - fy * r * 0.3 + e.ay * r * 0.2, r * 0.95, r * 0.8, Math.atan2(e.ay, e.ax), 0, 7); x.fill();
      }
      if (h) { // a topknot and a tail of hair
        const r = h.w * u / 2, cx = h.x * u, cy = h.y * u;
        x.beginPath(); x.arc(cx - a.facing * r * 0.25, cy - r * 1.05, r * 0.42, 0, 7); x.fill();
        ribbon(x, cx - a.facing * r * 0.3, cy - r * 1.05, -wind, r * 3.4, r * 0.55, t, 1.0);
      }
      if (hip) ribbon(x, hip.x * u, hip.y * u, -wind, hip.w * u * 3.2, hip.h * u * 0.6, t + 1.7, 1.6);
    }
    // fill the outline round a set of points, rounded: cloth stretched over them
    function hull(x, pts) {
      const P = pts.slice().sort((p, q) => p[0] - q[0] || p[1] - q[1]), cr = (o, p, q) => (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0]);
      const lo = [], hi = [];
      for (const p of P) { while (lo.length > 1 && cr(lo[lo.length - 2], lo[lo.length - 1], p) <= 0) lo.pop(); lo.push(p); }
      for (const p of P.slice().reverse()) { while (hi.length > 1 && cr(hi[hi.length - 2], hi[hi.length - 1], p) <= 0) hi.pop(); hi.push(p); }
      const H = lo.slice(0, -1).concat(hi.slice(0, -1));
      // through the middle of each side, curving at the corners: cloth, not a box
      const mid = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], n = H.length, m0 = mid(H[n - 1], H[0]);
      x.beginPath(); x.moveTo(m0[0], m0[1]);
      for (let i = 0; i < n; i++) { const m = mid(H[i], H[(i + 1) % n]); x.quadraticCurveTo(H[i][0], H[i][1], m[0], m[1]); }
      x.closePath(); x.fill();
    }
    // a cloth tail from (x0, y0) streaming dir (+1 right, -1 left), waving with phase t
    function ribbon(x, x0, y0, dir, len, wide, t, droop) {
      const n = 14, top = [], bot = [];
      for (let i = 0; i <= n; i++) {
        const k = i / n, px = x0 + dir * len * k, wave = Math.sin(k * 5 + t) * wide * 0.7 * k, py = y0 + wave + droop * wide * k * k * 2;
        const wk = wide * (1 - k * 0.85);
        top.push([px, py - wk / 2]); bot.push([px, py + wk / 2]);
      }
      x.beginPath(); x.moveTo(...top[0]); top.forEach(p => x.lineTo(...p)); bot.reverse().forEach(p => x.lineTo(...p)); x.closePath(); x.fill();
    }
    const base = (n) => n.replace(/_[lr]$/, '');
    const TAPER = { torso: [0.72, 1.4], upper_arm: [1.35, 0.95], fore_arm: [1.15, 0.8], thigh: [1.4, 0.9], shin: [1.1, 0.65] };
    const masks = [];
    st.actors.forEach((a, k) => {
      const parts = st.shapes.filter(s => s.actor === k).sort((p, q) => p.layer - q.layer);
      // contact shadow on the ground
      const fy = st.feet[k] * u, g = ctx.createRadialGradient(a.x * u, fy, 0, a.x * u, fy, a.height * u * 0.35);
      g.addColorStop(0, 'rgba(8,3,10,0.55)'); g.addColorStop(1, 'rgba(8,3,10,0)');
      ctx.save(); ctx.translate(0, fy); ctx.scale(1, 0.18); ctx.translate(0, -fy); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); ctx.restore();
      // rim: the silhouette in sunlight, then the dark body shifted away from the sun on top
      const fig = layer(), fx = fig.getContext('2d');
      const dx = sx - a.x * u, dy = sy - (fy - a.height * u * 0.6), dl = Math.hypot(dx, dy) || 1, off = u * 0.45;
      fx.fillStyle = sky.sun_hue; parts.forEach(s => shape(fx, s)); dress(fx, parts, a, k * 2.3 + t * 7);
      fx.globalCompositeOperation = 'source-atop';
      fx.save(); fx.translate(-dx / dl * off, -dy / dl * off);
      // the body: near-black with a hint of the sky's colour, lighter toward the sun side
      const body = fx.createLinearGradient(a.x * u - dx / dl * a.height * u * 0.3, 0, a.x * u + dx / dl * a.height * u * 0.3, 0);
      body.addColorStop(0, '#0d0710'); body.addColorStop(1, '#2a1420');
      fx.fillStyle = body; parts.forEach(s => shape(fx, s)); dress(fx, parts, a, k * 2.3 + t * 7);
      fx.restore();
      // no ink between the parts: a drawn figure is one flowing silhouette
      // the sun's glow wrapping round the edges facing it
      const glow = layer(), gx = glow.getContext('2d'); gx.filter = `blur(${u * 0.8}px)`; gx.drawImage(fig, 0, 0);
      ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.35; ctx.drawImage(glow, 0, 0); ctx.restore();
      ctx.drawImage(fig, 0, 0);
      if (o.measure !== false) masks.push(fig.getContext('2d').getImageData(0, 0, W, H).data);
      // each story light lights the side of the figure that faces it, fading with distance
      for (const L of st.lights) {
        const lx = L.x * u, ly = L.y * u, lit = layer(), lc = lit.getContext('2d');
        lc.fillStyle = L.hue; parts.forEach(s => shape(lc, s)); dress(lc, parts, a, k * 2.3 + t * 7);
        const ddx = lx - a.x * u, ddy = ly - (fy - a.height * u * 0.6), dd = Math.hypot(ddx, ddy) || 1;
        lc.globalCompositeOperation = 'destination-out'; lc.save(); lc.translate(-ddx / dd * u * 2.2, -ddy / dd * u * 2.2);
        parts.forEach(s => shape(lc, s)); dress(lc, parts, a, k * 2.3 + t * 7); lc.restore();
        lc.globalCompositeOperation = 'destination-in';
        const fall = lc.createRadialGradient(lx, ly, 0, lx, ly, L.reach * u);
        fall.addColorStop(0, `rgba(0,0,0,${L.strength})`); fall.addColorStop(1, 'rgba(0,0,0,0)');
        lc.fillStyle = fall; lc.fillRect(0, 0, W, H);
        ctx.drawImage(lit, 0, 0);
        ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.filter = `blur(${u * 0.6}px)`; ctx.globalAlpha = 0.35; ctx.drawImage(lit, 0, 0); ctx.restore();
      }
      // the sword's edge catches the sun: a hot line down the blade and a glint at its point
      for (const b of parts.filter(s => s.part === 'blade')) {
        const t = -b.deg * Math.PI / 180, ax = -Math.sin(t), ay = Math.cos(t); // the blade's long axis on screen
        const bx = b.x * u, by = b.y * u, half = b.h * u / 2;
        ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.lineCap = 'round';
        ctx.strokeStyle = sky.sun_hue; ctx.lineWidth = u * 0.22; ctx.shadowColor = sky.sun_hue; ctx.shadowBlur = u * 1.2;
        ctx.beginPath(); ctx.moveTo(bx - ax * half * 0.9, by - ay * half * 0.9); ctx.lineTo(bx + ax * half * 0.85, by + ay * half * 0.85); ctx.stroke();
        const px = bx + ax * half, py = by + ay * half, gl = ctx.createRadialGradient(px, py, 0, px, py, u * 1.3);
        gl.addColorStop(0, 'rgba(255,250,230,0.9)'); gl.addColorStop(1, 'rgba(255,250,230,0)');
        ctx.fillStyle = gl; ctx.fillRect(px - u * 3, py - u * 3, u * 6, u * 6);
        ctx.restore();
      }
    });
    // the smear of a fast cut (Kosika's trails): the sweep the blade made since
    // the last drawing, fading out toward where it was, bright along the edge
    for (const tr of (st.trails || [])) {
      const b = st.shapes.find(s => s.actor === tr.actor && s.part === 'blade'); if (!b) continue;
      const r = b.deg * Math.PI / 180, bx = (b.x - Math.sin(r) * b.h / 2) * u, by = (b.y - Math.cos(r) * b.h / 2) * u, tx = (b.x + Math.sin(r) * b.h / 2) * u, ty = (b.y + Math.cos(r) * b.h / 2) * u;
      const ox = tr.tip[0] * u, oy = tr.tip[1] * u, obx = tr.base[0] * u, oby = tr.base[1] * u;
      // backlit, the sweep is a dark veil of the blade's silhouette, edged with light
      const k = Math.min(1, (tr.speed - 6) / 8), g = ctx.createLinearGradient(ox, oy, tx, ty), veil = ctx.createLinearGradient(ox, oy, tx, ty);
      g.addColorStop(0, 'rgba(255,236,210,0.06)'); g.addColorStop(0.7, `rgba(255,236,210,${0.3 + 0.3 * k})`); g.addColorStop(1, `rgba(255,248,236,${0.6 + 0.3 * k})`);
      veil.addColorStop(0, 'rgba(20,8,18,0)'); veil.addColorStop(1, `rgba(20,8,18,${0.45 + 0.3 * k})`);
      ctx.save(); ctx.fillStyle = veil;
      // the far edge bows outward, the way a swung point travels on an arc
      const cx = (ox + tx) / 2 + ((ox + tx) / 2 - (obx + bx) / 2) * 0.25, cy = (oy + ty) / 2 + ((oy + ty) / 2 - (oby + by) / 2) * 0.25;
      ctx.beginPath(); ctx.moveTo(obx, oby); ctx.lineTo(ox, oy); ctx.quadraticCurveTo(cx, cy, tx, ty); ctx.lineTo(bx, by); ctx.closePath(); ctx.fill();
      ctx.globalCompositeOperation = 'screen';
      // ghosts of the blade on its way, fainter the further back
      ctx.lineCap = 'round';
      for (const q of [0.25, 0.5, 0.75]) {
        ctx.strokeStyle = `rgba(255,236,210,${(0.1 + 0.25 * q) * (0.6 + 0.4 * k)})`; ctx.lineWidth = u * 0.5;
        ctx.beginPath(); ctx.moveTo(obx + (bx - obx) * q, oby + (by - oby) * q); ctx.lineTo(ox + (tx - ox) * q, oy + (ty - oy) * q); ctx.stroke();
      }
      ctx.strokeStyle = g; ctx.lineWidth = u * 0.45;
      ctx.beginPath(); ctx.moveTo(ox, oy); ctx.quadraticCurveTo(cx, cy, tx, ty); ctx.stroke();
      ctx.restore();
    }
    // the flash where the blades meet: a soft bloom, a hot core, a star of light and flying sparks
    let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const hx = (h) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
    for (const L of st.lights) {
      const lx = L.x * u, ly = L.y * u, [r, g, b] = hx(L.hue), s = L.strength, age = 1 - s;
      ctx.save(); ctx.globalCompositeOperation = 'screen';
      for (const [rad, al] of [[L.reach * u * 0.9, 0.35], [L.reach * u * 0.28, 0.6], [u * 1.6, 1]]) {
        const gr = ctx.createRadialGradient(lx, ly, 0, lx, ly, rad); gr.addColorStop(0, `rgba(${r},${g},${b},${al * s})`); gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
        ctx.fillStyle = gr; ctx.fillRect(0, 0, W, H);
      }
      ctx.lineCap = 'round';
      for (let i = 0; i < 6; i++) { // the star
        const an = i * Math.PI / 3 + 0.3, len = u * (i % 3 === 0 ? 9 : 4.5) * (0.4 + 0.6 * s);
        const gr = ctx.createLinearGradient(lx, ly, lx + Math.cos(an) * len, ly + Math.sin(an) * len); gr.addColorStop(0, `rgba(255,255,255,${0.95 * s})`); gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
        ctx.strokeStyle = gr; ctx.lineWidth = u * 0.3; ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(lx + Math.cos(an) * len, ly + Math.sin(an) * len); ctx.stroke();
      }
      for (let i = 0; i < 40; i++) { // sparks thrown out and falling
        // as the flash ages the sparks fly further out and fall
        const an = rnd() * Math.PI * 2, d = u * (2 + rnd() * 12) * (1 + age * 1.6), x0 = lx + Math.cos(an) * d, y0 = ly + Math.sin(an) * d + d * d / (u * 40) + age * age * u * 10, tl = u * (0.5 + rnd() * 1.5);
        ctx.strokeStyle = `rgba(255,${200 + rnd() * 55 | 0},${160 + rnd() * 95 | 0},${(0.5 + rnd() * 0.5) * (0.25 + 0.75 * s)})`; ctx.lineWidth = u * (0.1 + rnd() * 0.15);
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 - Math.cos(an) * tl, y0 - Math.sin(an) * tl); ctx.stroke();
      }
      ctx.restore();
    }
    // the grade: shadows lean to one colour, lights to another, and the frame's edge darkens
    if (o.grade || st.lights.length) tint(ctx, st, W, H);
    return { worldOnly, masks };
  }

  // The grade on its own, for a picture put together from several drawings (software/planes.js).
  function tint(ctx, st, W, H) {
    const u = H / 100, sx = st.world.sky.sun_x * u, sy = st.world.sky.sun_y * u;
    const G = st.grade;
    ctx.save(); ctx.globalCompositeOperation = 'soft-light'; ctx.globalAlpha = G.amount * 1.6; ctx.fillStyle = G.shadow; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'soft-light'; ctx.globalAlpha = G.amount * 1.6; // soft light: the lights warm, the blacks stay black
    const hl = ctx.createRadialGradient(sx, sy, 0, sx, sy, W * 0.45); hl.addColorStop(0, G.highlight); hl.addColorStop(1, 'rgba(0,0,0,0)'); ctx.fillStyle = hl; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha = 1;
    const vg = ctx.createRadialGradient(W / 2, H * 0.5, H * 0.45, W / 2, H * 0.5, W * 0.62); vg.addColorStop(0, '#ffffff'); vg.addColorStop(1, '#6a5070'); ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // Each figure against the world behind it: how much darker its body is, how much rim
  // light shows, and how much the cold clash light falls on it.
  function measure(ctx, worldOnly, masks, W, H) {
    const lum = (d, i) => 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
    const fin = ctx.getImageData(0, 0, W, H).data;
    return masks.map(m => {
      // the body is judged without its rim: the rim is light put there on purpose,
      // and a figure lying down shows more of it; the rim has its own measure
      let n = 0, nb = 0, fig = 0, back = 0, rim = 0, cold = 0;
      for (let i = 0; i < m.length; i += 8) if (m[i + 3] > 200) {
        n++; if (fin[i + 2] > fin[i] + 25 && lum(fin, i) > 60) cold++;
        if (lum(m, i) > 150) rim++; else { nb++; fig += lum(fin, i); back += lum(worldOnly, i); }
      }
      return { back: nb ? back / nb : 0, fig: nb ? fig / nb : 0, contrast: nb ? (back - fig) / nb : 0, rim: n ? rim / n : 0, size: n, clashLit: n ? cold / n : 0 };
    });
  }

  const api = { paint, measure, tint };
  if (typeof window !== 'undefined') window.KosikaStage = api;
  if (typeof module !== 'undefined') module.exports = api;
})();
