// Kosika Anime World painter: paints the layered world that std/anime_world.kos
// decides (workflow aw_world) onto a 2D canvas, like a background painter:
//
//   sky     a three-colour gradient, streaks of cloud lit from below, the sun
//           (or the moon and stars) with a wide soft glow
//   layers  each closed outline filled with its colour, darker toward its foot,
//           with brushed texture, and a rim of sunlight along the edges that
//           face the sun, strongest close to it
//   mist    soft bands of horizon-coloured air between the layers
//   bleed   the sun's glow spilling over the silhouettes near it
//
//   KosikaWorld.paint(ctx, world, W, H, { only })
//     only(name)   paint just the drawings it says yes to: 'sky', a layer's kind, or
//                  'mist'. For 2.5D, where each hangs at its own distance. Left out,
//                  the whole world is painted.
//
// Kosika decides and checks the world; this file only paints it. Places are
// on a grid 100 tall, so one unit is H / 100 pixels.
(function () {
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const rgba = (h, a) => { const c = hex(h); return `rgba(${c[0]},${c[1]},${c[2]},${a})`; };
  const mix = (a, b, t) => { const x = hex(a), y = hex(b); return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join(''); };

  function paint(ctx, w, W, H, o = {}) {
    const want = o.only || (() => true);
    const u = H / 100, sky = w.sky, hz = w.horizon * u;
    let seed = 13; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const sx = sky.sun_x * u, sy = sky.sun_y * u, sr = sky.sun_r * u * 0.42;
    ctx.save();

    // the sky
    let g;
    if (want('sky')) {
    g = ctx.createLinearGradient(0, 0, 0, hz);
    g.addColorStop(0, sky.top); g.addColorStop(0.55, sky.mid); g.addColorStop(1, sky.horizon);
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // the sun's glow, wide and soft, then a hotter core
    for (const [r, a] of [[W * 0.5, 0.22], [W * 0.2, 0.4], [sr * 3.2, 0.7]]) {
      g = ctx.createRadialGradient(sx, sy, 0, sx, sy, r);
      g.addColorStop(0, rgba(sky.sun_hue, a)); g.addColorStop(1, rgba(sky.sun_hue, 0));
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    if (sky.moon) {
      for (let i = 0; i < 260; i++) { // stars, fewer near the horizon
        const x = rnd() * W, y = Math.pow(rnd(), 1.6) * hz * 0.9, r = 0.4 + rnd() * 1.3;
        ctx.fillStyle = `rgba(230,236,255,${0.25 + rnd() * 0.6})`; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
      }
    }
    // clouds: long thin streaks, lit from below by the horizon
    for (let i = 0; i < 34; i++) {
      const y = hz * (0.12 + rnd() * 0.72), x = rnd() * W, len = W * (0.12 + rnd() * 0.35), th = u * (0.5 + rnd() * 1.8);
      const near = Math.exp(-Math.pow((x - sx) / (W * 0.4), 2));
      const lit = mix(sky.mid, sky.horizon, 0.35 + 0.55 * (y / hz));
      g = ctx.createLinearGradient(x - len / 2, 0, x + len / 2, 0);
      g.addColorStop(0, rgba(lit, 0)); g.addColorStop(0.5, rgba(lit, 0.18 + 0.3 * near)); g.addColorStop(1, rgba(lit, 0));
      ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(x, y, len / 2, th, 0, 0, 7); ctx.fill();
    }
    // the sun or moon itself
    ctx.fillStyle = sky.sun_hue; ctx.beginPath(); ctx.arc(sx, sy, sr, 0, 7); ctx.fill();
    if (sky.moon) { ctx.fillStyle = rgba(sky.mid, 0.35); ctx.beginPath(); ctx.arc(sx + sr * 0.35, sy - sr * 0.2, sr * 0.85, 0, 7); ctx.fill(); }

    }

    // the layers, back to front, with mist between them
    const mist = want('mist') ? [...w.mist].sort((a, b) => a - b) : [];
    let mi = 0;
    for (const s of w.shapes) {
      if (!want(s.kind)) continue;
      const p = s.points, n = p.length / 2;
      // mist that lies behind this layer
      const top = Math.min(...p.filter((_, i) => i % 2 === 1));
      while (mi < mist.length && mist[mi] <= top + 8 && s.kind !== 'banner' && s.kind !== 'fort') { band(mist[mi]); mi++; }
      const path = new Path2D(); path.moveTo(p[0] * u, p[1] * u);
      for (let i = 1; i < n; i++) path.lineTo(p[i * 2] * u, p[i * 2 + 1] * u);
      path.closePath();
      ctx.fillStyle = s.hue; ctx.fill(path);
      ctx.save(); ctx.clip(path);
      // darker toward the foot, a little paler at the top where the air is lit
      g = ctx.createLinearGradient(0, top * u, 0, H);
      g.addColorStop(0, rgba(sky.horizon, 0.1 * s.depth)); g.addColorStop(1, rgba('#000000', 0.25 + 0.2 * (1 - s.depth)));
      ctx.fillStyle = g; ctx.fillRect(0, top * u, W, H);
      // form: on every peak, the slope turned away from the sun falls into shadow
      if (s.kind !== 'banner' && s.kind !== 'fort') {
        const shade = 0.16 + 0.14 * (1 - s.depth);
        for (let i = 1; i < n - 5; i++) {
          const py = p[i * 2 + 1];
          if (!(py < p[i * 2 - 1] && py < p[i * 2 + 3])) continue; // not a peak
          const dir = p[i * 2] * u < sx ? -1 : 1;
          ctx.beginPath(); ctx.moveTo(p[i * 2] * u, py * u);
          let j = i;
          while (j + dir > 0 && j + dir < n - 4) { j += dir; ctx.lineTo(p[j * 2] * u, p[j * 2 + 1] * u); if (p[(j + dir) * 2 + 1] < p[j * 2 + 1]) break; }
          const h = Math.max(p[j * 2 + 1] - py, 1) * u;
          ctx.lineTo(p[j * 2] * u, H); ctx.lineTo(p[i * 2] * u, H); ctx.closePath();
          const sg = ctx.createLinearGradient(0, py * u, 0, py * u + h * 3);
          sg.addColorStop(0, rgba('#000000', shade)); sg.addColorStop(1, rgba('#000000', 0));
          ctx.fillStyle = sg; ctx.fill();
        }
      }
      // brushed texture: short slanted strokes, a shade either side of the colour
      const strokes = s.kind === 'banner' ? 0 : Math.round(260 * (1.1 - s.depth));
      for (let i = 0; i < strokes; i++) {
        const x = rnd() * W, y = top * u + rnd() * (H - top * u), len = u * (0.6 + rnd() * 2.2);
        ctx.strokeStyle = rnd() < 0.5 ? rgba(mix(s.hue, sky.horizon, 0.25), 0.18) : rgba('#000000', 0.2);
        ctx.lineWidth = u * (0.15 + rnd() * 0.35);
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + len, y - len * 0.35); ctx.stroke();
      }
      // rim light: edges facing the sky, strongest near the sun and on near layers
      ctx.lineCap = 'round';
      for (let i = 0; i < n; i++) {
        const ax = p[i * 2], ay = p[i * 2 + 1], bx = p[((i + 1) % n) * 2], by = p[((i + 1) % n) * 2 + 1];
        if (ay >= 99.9 && by >= 99.9) continue; // the frame's bottom
        // only edges with open sky above them: just above is outside, just below is inside
        const cx = (ax + bx) / 2, cy = (ay + by) / 2;
        if (ctx.isPointInPath(path, cx * u, (cy - 0.4) * u) || !ctx.isPointInPath(path, cx * u, (cy + 0.4) * u)) continue;
        const mx = cx * u;
        const near = Math.exp(-Math.pow((mx - sx) / (W * 0.25), 2));
        const a = (0.03 + 0.8 * near) * (1.05 - s.depth * 0.7);
        if (a < 0.04) continue;
        ctx.strokeStyle = rgba(mix(sky.horizon, sky.sun_hue, near), a);
        ctx.lineWidth = u * (0.35 + 0.5 * (1 - s.depth));
        ctx.beginPath(); ctx.moveTo(ax * u, ay * u); ctx.lineTo(bx * u, by * u); ctx.stroke();
      }
      ctx.restore();
    }
    while (mi < mist.length) { band(mist[mi]); mi++; }

    // the sun's light spilling over the silhouettes near it
    if (o.only) { ctx.restore(); return; }
    ctx.globalCompositeOperation = 'screen';
    g = ctx.createRadialGradient(sx, sy, 0, sx, sy, W * 0.3);
    g.addColorStop(0, rgba(sky.sun_hue, 0.35)); g.addColorStop(1, rgba(sky.sun_hue, 0));
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    ctx.restore();

    function band(y) {
      const yy = y * u, h = u * 3.5;
      const gb = ctx.createLinearGradient(0, yy - h, 0, yy + h);
      gb.addColorStop(0, rgba(sky.horizon, 0)); gb.addColorStop(0.5, rgba(sky.horizon, 0.38)); gb.addColorStop(1, rgba(sky.horizon, 0));
      ctx.fillStyle = gb; ctx.fillRect(0, yy - h, W, h * 2);
    }
  }

  const api = { paint };
  if (typeof window !== 'undefined') window.KosikaWorld = api;
  if (typeof module !== 'undefined') module.exports = api;
})();
