// Paints the drawings std/anime_cel.kos makes, in layers, the way an anime frame is put together:
// line and flat colour first, then the light that is laid over the whole cel afterwards.
//
//   KosikaCel.person(page)                       a student ready to draw
//   KosikaCel.draw(ctx, person, {x, y, scale, flip, eyes, mouth, wind, t, tip, lean, rise, arm})
//
// Kosika decides every shape and colour. This file only paints them.
(function (G) {
  'use strict';
  // a path as lists of points: [{move, curves: [[x1,y1,x2,y2,x,y]...], shut}]
  function read(d) {
    const out = []; let cur = null, x = 0, y = 0;
    for (const m of d.matchAll(/([MLCZ])([^MLCZ]*)/g)) {
      const n = (m[2].match(/-?[\d.]+/g) || []).map(Number);
      if (m[1] === 'M') { cur = { move: [n[0], n[1]], curves: [], shut: false }; out.push(cur); [x, y] = n; }
      else if (m[1] === 'L') { for (let i = 0; i < n.length; i += 2) { const a = n[i], b = n[i + 1]; cur.curves.push([x + (a - x) / 3, y + (b - y) / 3, x + (a - x) * 2 / 3, y + (b - y) * 2 / 3, a, b]); x = a; y = b; } }
      else if (m[1] === 'C') { for (let i = 0; i < n.length; i += 6) { cur.curves.push(n.slice(i, i + 6)); x = n[i + 4]; y = n[i + 5]; } }
      else cur.shut = true;
    }
    return out;
  }
  // how far a point of a loose part is blown: nothing at the root, most at the tips
  const LOOSE = {
    hair: (x, y, w, t) => { const k = Math.max(0, (y + 95) / 170); return [w * 9 * k * k * (0.55 + 0.45 * Math.sin(t * 2.1 + x * 0.018)), w * 1.5 * k * Math.sin(t * 2.6 + x * 0.03)]; },
    side: (x, y, w, t) => { const k = Math.max(0, (y + 40) / 190); return [w * 11 * k * k * (0.55 + 0.45 * Math.sin(t * 1.9 - 0.6 + x * 0.012)), w * 1.2 * k * Math.sin(t * 2.2 + x * 0.02)]; },
    tie: (x, y, w, t) => { const k = Math.max(0, (y - 270) / 200); return [w * 5 * k * k * Math.sin(t * 1.7), 0]; }
  };
  function trace(path, move) {
    const p = new Path2D();
    for (const s of path) {
      const a = move(s.move[0], s.move[1]); p.moveTo(a[0], a[1]);
      for (const c of s.curves) { const u = move(c[0], c[1]), v = move(c[2], c[3]), e = move(c[4], c[5]); p.bezierCurveTo(u[0], u[1], v[0], v[1], e[0], e[1]); }
      if (s.shut) p.closePath();
    }
    return p;
  }
  // a pen line: a thin shape round the path, widest a little past its middle and closing to a point at both ends
  function pen(path, move, width) {
    const out = new Path2D();
    for (const s of path) {
      const pts = []; let [x, y] = s.move;
      for (const c of s.curves) { for (let i = 0; i < 12; i++) { const t = i / 12, r = 1 - t; pts.push(move(r * r * r * x + 3 * r * r * t * c[0] + 3 * r * t * t * c[2] + t * t * t * c[4], r * r * r * y + 3 * r * r * t * c[1] + 3 * r * t * t * c[3] + t * t * t * c[5])); } x = c[4]; y = c[5]; }
      pts.push(move(x, y));
      const n = pts.length, left = [], right = [];
      for (let i = 0; i < n; i++) {
        const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, k = i / (n - 1);
        const w = width * 0.5 * (0.16 + 0.84 * Math.pow(Math.sin(Math.PI * Math.pow(k, 0.85)), 0.7));
        left.push([pts[i][0] - dy / l * w, pts[i][1] + dx / l * w]); right.push([pts[i][0] + dy / l * w, pts[i][1] - dx / l * w]);
      }
      out.moveTo(...left[0]); for (const q of left.slice(1)) out.lineTo(...q); for (const q of right.reverse()) out.lineTo(...q); out.closePath();
    }
    return out;
  }
  const ready = s => ({ ...s, shapes: s.shapes.map(q => ({ ...q, path: read(q.d) })) });
  function person(page) { return { ...page.person, sheets: page.sheets.map(ready) }; }

  function sheet(ctx, s, wind, t, scale) {
    ctx.save(); ctx.translate(s.move[0], s.move[1]);
    const ids = {};
    for (const q of s.shapes) {
      const loose = LOOSE[q.sway], drop = q.kind === 'drop' ? [5, 15] : [0, 0];
      const move = loose ? (x, y) => { const d = loose(x, y, wind, t); return [x + d[0] + drop[0], y + d[1] + drop[1]]; } : (x, y) => [x + drop[0], y + drop[1]];
      const p = q.kind === 'ink' ? pen(q.path, move, q.width) : trace(q.path, move);
      if (q.id) ids[q.id] = [p, q.on];
      ctx.save(); for (let on = q.on; on && ids[on]; on = ids[on][1]) ctx.clip(ids[on][0]); // inside its shape, and inside whatever that one is inside
      ctx.globalAlpha *= q.alpha;
      let c = q.colour; if (q.fade) { c = ctx.createLinearGradient(0, q.from, 0, q.to); c.addColorStop(0, q.colour); c.addColorStop(1, q.fade); }
      if (q.kind === 'edge') { ctx.lineWidth = q.width; ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.strokeStyle = c; ctx.stroke(p); }
      else { if (q.kind === 'soft') ctx.filter = `blur(${(6 * scale).toFixed(1)}px)`; ctx.fillStyle = c; ctx.fill(p); }
      ctx.restore();
    }
    ctx.restore();
  }
  const BODY = new Set(['neck', 'uniform', 'arm']);
  function draw(ctx, who, o) {
    ctx.save(); ctx.translate(o.x, o.y); ctx.scale(o.scale * (o.flip ? -1 : 1), o.scale); if (o.tilt) ctx.rotate(o.tilt * Math.PI / 180);
    // acting: the body leans from the hips, the shoulders lift, and the head tips on the neck
    if (o.lean) { ctx.translate(50, 700); ctx.rotate(o.lean * Math.PI / 180); ctx.translate(-50, -700); } if (o.rise) ctx.translate(0, -o.rise);
    const show = s => { const tips = o.tip && !BODY.has(s.part); if (tips) { ctx.save(); ctx.translate(54, 176); ctx.rotate(o.tip * Math.PI / 180); ctx.translate(-54, -176); } sheet(ctx, s, o.wind || 0, o.t || 0, o.scale); if (tips) ctx.restore(); };
    for (const s of who.sheets) if (!s.version || (s.part === 'eyes' && s.version === (o.eyes || 'open')) || (s.part === 'mouth' && s.version === (o.mouth || 'still'))) show(s);
    if (o.arm) show(o.arm);
    ctx.restore();
  }
  G.KosikaCel = { person, ready, draw, read };
})(typeof window === 'undefined' ? globalThis : window);
