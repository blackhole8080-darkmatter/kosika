// Films std/anime_school.kos: the solid room, the drawn students hung in it, and the light laid over both.
//
//   const film = KosikaCelRoom.open({film, set, people: {words: page}, behind: {words: page}}, W, H)
//   film.seconds; film.frame(ctx, t)      paints the moment t
//
// Every place, colour, shot and dial comes from Kosika. The order of the work is the order an anime
// photography department works in: background, cels, light over the cels, shafts, glow, grain.
(function (G) {
  'use strict';
  const R = Math.PI / 180, mix = (a, b, k) => a + (b - a) * k, ease = k => k * k * (3 - 2 * k);
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), rgba = (h, a) => `rgba(${rgb(h).join(',')},${a})`;
  const noise = i => { const s = Math.sin(i * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  function open(plan, W, H) {
    const u = H / 1080, look = plan.film.look, shots = plan.film.shots, solid = plan.film.quads, desks = plan.set.quads;
    const who = {}, rear = {}; for (const k in plan.people) who[k] = KosikaCel.person(plan.people[k]); for (const k in plan.behind) rear[k] = KosikaCel.person(plan.behind[k]);
    const turned = {}; for (const k in plan.turned) { turned[k] = {}; for (const a in plan.turned[k]) turned[k][a] = KosikaCel.person(plan.turned[k][a]); }
    // the head at this moment: a turn shows one drawing for two frames, and holds its first before and its last after
    const facing = (i, name, t) => { const m = (plan.film.moves || []).find(m => m.shot === i && m.who === name); return m ? turned[name][m.angles[Math.max(0, Math.min(m.angles.length - 1, Math.floor((t - m.at) * 12 + 1e-6)))]] : who[name]; };
    // the arm at this moment, one drawing for two frames, and how far head and shoulders have given way
    const arms = (plan.film.hands || []).map(h => ({ ...h, drawn: plan.arms[h.who] && h.poses.map(p => plan.arms[h.who][JSON.stringify(p)]).map(KosikaCel.ready) }));
    const arm = (i, name, t) => { const own = arms.filter(h => h.shot === i && h.who === name); if (!own.length) return null; const h = own.filter(h => h.at <= t + 1e-6).pop() || own[0]; return h.drawn[Math.max(0, Math.min(h.drawn.length - 1, Math.floor((t - h.at) * 12 + 1e-6)))]; };
    const sway = (i, name, t) => { const w = (plan.film.sways || []).find(w => w.shot === i && w.who === name); if (!w) return {}; const n = w.keys.findIndex(k => k.t > t), b = w.keys[n < 0 ? w.keys.length - 1 : n], a = n > 0 ? w.keys[n - 1] : b, k = b === a ? 0 : ease((t - a.t) / (b.t - a.t)); return { tip: mix(a.tip, b.tip, k), lean: mix(a.lean, b.lean, k), rise: mix(a.rise, b.rise, k) }; };
    const sheet = (w = W, h = H) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
    const wipe = c => { const x = c.getContext('2d'); x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1; x.globalCompositeOperation = 'source-over'; x.filter = 'none'; x.clearRect(0, 0, c.width, c.height); return x; };
    const back = sheet(), cel = sheet(), edge = sheet(), PAD = 14, small = sheet(Math.round(W / 4) + PAD * 2, Math.round(H / 4) + PAD * 2), wide = sheet(small.width, small.height), soft = sheet(Math.round(W / 4), Math.round(H / 4)), sky = outside(), grain = speckle();

    // the world past the glass: morning sky, a far town in the haze, trees in the school yard
    function outside() {
      const c = sheet(2400, 700), x = c.getContext('2d'), g = x.createLinearGradient(0, 0, 0, 700);
      g.addColorStop(0, '#8dbbe8'); g.addColorStop(0.55, '#d3e8fa'); g.addColorStop(1, '#f7fbff'); x.fillStyle = g; x.fillRect(0, 0, 2400, 700);
      const over = (soft, paint) => { const l = sheet(2400, 700), y = l.getContext('2d'); paint(y); x.filter = `blur(${soft}px)`; x.drawImage(l, 0, 0); x.filter = 'none'; }; // each layer is softened once, whole
      over(14, x => { x.fillStyle = 'rgba(255,255,255,.85)'; for (let i = 0; i < 46; i++) { const a = noise(i) * 2400, b = 90 + noise(i + 60) * 260; x.beginPath(); x.ellipse(a, b, 60 + 150 * noise(i + 9), 12 + 26 * noise(i + 5), 0, 0, 7); x.fill(); } });
      over(2, x => { for (let i = 0; i < 70; i++) { const a = i * 36, h = 40 + 150 * noise(i + 200) ** 2; x.fillStyle = `rgba(${150 + 30 * noise(i)},${178 + 20 * noise(i)},${212},.8)`; x.fillRect(a, 520 - h, 32, 200 + h); } });
      for (let row = 0; row < 3; row++) over(3 - row, x => { for (let i = 0; i < 260; i++) { const a = noise(i + row * 700) * 2400, b = 545 + row * 45 + 50 * noise(i + 31 + row) - 34 * Math.sin(a * 0.011 + row * 2), l = noise(i + 77); x.fillStyle = [`rgba(142,182,188,.9)`, `rgba(104,156,146,.9)`, `rgba(70,122,112,.95)`][row]; if (l > 0.72) x.fillStyle = ['#b4d3cc', '#93c3a8', '#6ea88a'][row]; x.beginPath(); x.ellipse(a, b, 26 + 20 * l, 18 + 14 * l, 0, 0, 7); x.fill(); } });
      return c;
    }
    function speckle() { const c = sheet(256, 256), x = c.getContext('2d'), d = x.createImageData(256, 256); for (let i = 0; i < 65536; i++) { const v = 255 * noise(i * 1.37); d.data.set([v, v, v, 255], i * 4); } x.putImageData(d, 0, 0); return c; }

    function lens(shot, k) {
      const a = shot.from, b = shot.to, at = a.at.map((v, i) => mix(v, b.at[i], k)), turn = mix(a.turn, b.turn, k) * R, tilt = mix(a.tilt, b.tilt, k) * R, f = H / 2 / Math.tan(mix(a.wide, b.wide, k) * R / 2);
      const s = Math.sin(turn), c = Math.cos(turn), st = Math.sin(tilt), ct = Math.cos(tilt);
      const see = (x, y, z) => { x -= at[0]; y -= at[1]; z -= at[2]; const X = x * c - z * s, Z = x * s + z * c; return [X, y * ct - Z * st, y * st + Z * ct]; };
      return { see, f, spot: p => [W / 2 + p[0] / p[2] * f, H / 2 - p[1] / p[2] * f] };
    }
    const NEAR = 0.12, zenith = '#8dbbe8';
    function cut(ps) { const out = []; for (let i = 0; i < ps.length; i++) { const a = ps[i], b = ps[(i + 1) % ps.length], ia = a[2] > NEAR, ib = b[2] > NEAR; if (ia) out.push(a); if (ia !== ib) { const k = (NEAR - a[2]) / (b[2] - a[2]); out.push(a.map((v, j) => mix(v, b[j], k))); } } return out; }
    const corners = q => [0, 3, 6, 9].map(i => q.p.slice(i, i + 3));
    function shape(x, pts) { x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(p[0], p[1]) : x.moveTo(p[0], p[1])); x.closePath(); }

    function piece(x, q, L, t, wind) {
      if (q.kind === 'sky') return glass(x, q, L); if (q.kind === 'cloth') return curtain(x, q, L, t, wind);
      const cs = corners(q).map(c => L.see(...c)), ps = cut(cs); if (ps.length < 3) return;
      const pts = ps.map(L.spot), close = cs.map(c => L.spot([c[0], c[1], Math.max(c[2], NEAR)]));
      const m = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], a = m(close[0], close[1]), b = m(close[2], close[3]); // colour runs from the first edge to the opposite one
      x.save(); x.globalAlpha = q.alpha; let c = q.colour;
      if (q.to && q.to !== q.colour) { c = x.createLinearGradient(...a, ...b); c.addColorStop(0, q.colour); c.addColorStop(1, q.to); }
      if (q.kind === 'glow') x.filter = `blur(${q.soft * u / 4}px)`;
      shape(x, pts); x.fillStyle = c; x.fill();
      if (q.kind === 'face') { x.lineJoin = 'round'; x.lineWidth = q.line ? 1.1 * u : 0.7; x.strokeStyle = q.line ? 'rgba(52,66,98,.55)' : c; x.stroke(); }
      x.restore();
    }
    // the picture outside, laid behind the window wall in upright strips so it keeps its perspective
    function glass(x, q, L) {
      const z0 = q.p[2], z1 = q.p[5], y0 = q.p[1] - 0.4, y1 = q.p[7] + 0.2, X = q.p[0] - 2.2, n = 240, a0 = z0 - 5, a1 = z1 + 9;
      for (let i = 0; i < n; i++) { const a = mix(a0, a1, i / n), b = mix(a0, a1, (i + 1) / n), p = [L.see(X, y0, a), L.see(X, y1, a), L.see(X, y0, b), L.see(X, y1, b)]; if (p.some(v => v[2] < NEAR)) continue;
        const [d, e, f, g] = p.map(L.spot), top = Math.min(e[1], g[1]), low = Math.max(d[1], f[1]); x.fillStyle = zenith; x.fillRect(Math.min(d[0], f[0]) - 0.6, top - H, Math.abs(f[0] - d[0]) + 1.4, H + 2); x.drawImage(sky, 2400 * i / n, 0, 2400 / n, 700, Math.min(d[0], f[0]) - 0.6, top, Math.abs(f[0] - d[0]) + 1.4, low - top); }
    }
    function curtain(x, q, L, t, wind) {
      const [X, y0, z0, , , z1, , y1] = q.p, n = 22, fold = (k, v) => X + 0.05 * Math.sin(k * 34) + wind * 0.16 * v * v * (0.6 + 0.5 * Math.sin(t * 1.3 + z0 + k * 2.2)) , col = [];
      for (let i = 0; i <= n; i++) { const k = i / n, z = mix(z0, z1, k); col.push([0, 0.25, 0.5, 0.75, 1].map(v => L.see(fold(k, v), mix(y1, y0, v), z + wind * 0.10 * v * v * Math.sin(t * 1.1 + z0)))); }
      if (col.flat().some(p => p[2] < NEAR)) return; const S = col.map(c => c.map(L.spot));
      x.save(); x.globalAlpha = q.alpha;
      for (let i = 0; i < n; i++) { const l = 0.5 + 0.5 * Math.cos((i + 0.5) / n * 34 + 0.9), A = rgb(q.colour), B = rgb(q.to), c = A.map((v, j) => Math.round(mix(B[j], v, 0.25 + 0.75 * l))); shape(x, [...S[i], ...S[i + 1].slice().reverse()]); x.fillStyle = `rgb(${c})`; x.fill(); x.lineWidth = 0.8; x.strokeStyle = x.fillStyle; x.stroke(); if (l < 0.12) { x.beginPath(); S[i].forEach((p, j) => j ? x.lineTo(...p) : x.moveTo(...p)); x.strokeStyle = 'rgba(92,112,152,.45)'; x.lineWidth = 1.1 * u; x.stroke(); } }
      x.restore();
    }

    // which drawing a part shows at t
    const drawing = (shot, name, part, t, start) => { let v = start; for (const b of shot.beats) if (b.who === name && b.part === part && b.t <= t + 1e-6) v = b.drawing; return v; };

    // the light that is laid over a finished cel: a bright edge toward the window, colour falling to shade on the far side
    function lit(x, box) {
      const [bx, by, r] = box; let g;
      const e = wipe(edge); e.drawImage(cel, 0, 0); e.globalCompositeOperation = 'source-in'; e.fillStyle = look.light; e.fillRect(0, 0, W, H); e.globalCompositeOperation = 'destination-out'; const s = Math.max(1.5, r * 0.011); e.drawImage(cel, s, s * 0.55); e.fillRect(0, 0, W, s + 1); e.fillRect(0, 0, s + 1, H); // no edge where the picture itself cuts the figure
     
      x.setTransform(1, 0, 0, 1, 0, 0); x.globalCompositeOperation = 'source-atop'; x.globalAlpha = look.rim; x.drawImage(edge, 0, 0); x.globalAlpha = 1;
      x.globalCompositeOperation = 'source-atop'; g = x.createLinearGradient(bx - r * 0.2, by - r * 0.5, bx + r * 1.0, by + r * 1.5); g.addColorStop(0, rgba(look.shade, 0)); g.addColorStop(1, rgba(look.shade, 0.52)); x.fillStyle = g; x.fillRect(0, 0, W, H);
      g = x.createRadialGradient(bx - r * 0.9, by - r * 0.5, 0, bx - r * 0.9, by - r * 0.5, r * 1.5); g.addColorStop(0, rgba(look.light, 0.42)); g.addColorStop(1, rgba(look.light, 0)); x.fillStyle = g; x.fillRect(0, 0, W, H); x.globalCompositeOperation = 'source-over';
    }
    function blurred(x, from, amount) { // wide blurs are done on a quarter-size sheet
      if (amount * u < 1.2) { x.filter = amount > 0.2 ? `blur(${amount * u}px)` : 'none'; x.drawImage(from, 0, 0); x.filter = 'none'; return; }
      // the picture's outermost pixels are carried on past its edge first, so the edge does not fade out
      const s = wipe(small), w = W / 4, h = H / 4; s.filter = `blur(${amount * u / 4}px)`; const p = wipe(wide); p.drawImage(from, PAD, PAD, w, h);
      p.drawImage(from, 0, H - 2, W, 2, PAD, PAD + h, w, PAD); p.drawImage(from, 0, 0, W, 2, PAD, 0, w, PAD); p.drawImage(from, 0, 0, 2, H, 0, PAD, PAD, h); p.drawImage(from, W - 2, 0, 2, H, PAD + w, PAD, PAD, h);
      s.drawImage(wide, 0, 0); x.imageSmoothingQuality = 'high'; x.drawImage(small, PAD, PAD, w, h, 0, 0, W, H);
    }
    const seconds = shots.reduce((a, s) => a + s.seconds, 0);
    function frame(x, time) {
      let i = 0, t = Math.min(time, seconds - 1e-4); while (t >= shots[i].seconds) t -= shots[i++].seconds;
      const shot = shots[i], k = t / shot.seconds, L = lens(shot, k), held = Math.floor(t * 12 + 1e-6) / 12, start = shots.slice(0, i).reduce((a, s) => a + s.seconds, 0), blow = start + held;
      const b = wipe(back), sit = shot.cast.filter(c => c.sit.length);
      for (const q of solid) if (q.kind !== 'glow') piece(b, q, L, blow, shot.wind);
      // light on the floor is painted small, softened, and added on top
      const pool = wipe(soft); pool.setTransform(soft.width / W, 0, 0, soft.height / H, 0, 0); for (const q of solid) if (q.kind === 'glow') piece(pool, q, L, blow, 0);
      b.globalCompositeOperation = 'screen'; b.drawImage(soft, 0, 0, W, H); b.globalCompositeOperation = 'source-over';
      const deep = q => { const c = corners(q); return c.reduce((a, p) => a + L.see(...p)[2], 0) / 4; };
      const things = [];
      // the farthest first: the teacher's desk, then of every place its desk, its seat and the back of its chair, so a student sits between them
      for (let n = 0; n < desks.length;) { const part = (n - 3) % 17, size = n < 3 ? 3 : part < 7 ? 7 : 5, g = desks.slice(n, n + size); things.push({ d: n >= 3 && part >= 12 ? Math.min(...g.map(deep)) : Math.max(...g.map(deep)), go: () => g.forEach(q => piece(b, q, L, blow, 0)) }); n += size; }
      for (const c of sit) { const p = L.see(...c.sit), s = L.spot(p), scale = c.scale * L.f / p[2]; things.push({ d: p[2], figure: c, go: () => { const y = wipe(cel); KosikaCel.draw(y, rear[c.who], { x: s[0], y: s[1], scale, wind: shot.wind * 0.5, t: blow }); lit(y, [s[0], s[1], 190 * scale]); b.drawImage(cel, 0, 0); } }); }
      things.sort((p, q) => q.d - p.d); for (const o of things) o.go();
      x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1; x.globalCompositeOperation = 'source-over'; x.filter = 'none';
      x.fillStyle = '#c9d6e6'; x.fillRect(0, 0, W, H); blurred(x, back, mix(shot.room[0], shot.room[1], ease(k)));
      // air: far things sink into the light from the windows
      let g = x.createLinearGradient(0, 0, W, 0); g.addColorStop(0, rgba(look.air, look.haze)); g.addColorStop(1, rgba(look.air, look.haze * 0.25)); x.fillStyle = g; x.fillRect(0, 0, W, H);
      const drawn = shot.cast.filter(c => !c.sit.length);
      drawn.forEach((c, n) => {
        const y = wipe(cel), px = c.x * W + (k - 0.5) * c.drift[0] * u, py = c.y * H + (k - 0.5) * c.drift[1] * u + Math.sin(blow * 1.5 + n) * 0.8 * u * c.scale, scale = c.scale * u;
        KosikaCel.draw(y, facing(i, c.who, t), { x: px, y: py, scale, wind: shot.wind, t: blow, eyes: drawing(shot, c.who, 'eyes', t, 'open'), mouth: drawing(shot, c.who, 'mouth', t, 'still'), arm: arm(i, c.who, t), ...sway(i, c.who, held) });
        lit(y, [px, py, 190 * scale]); const f = shot.figures[shot.cast.indexOf(c)], r = Math.max(0, Math.min(1, (k - 0.34) / 0.22)); blurred(x, cel, mix(f[0], f[1], ease(r)));
      });
      // shafts of light from the windows, and dust hanging in them
      const y = wipe(soft); y.setTransform(soft.width / W, 0, 0, soft.height / H, 0, 0); y.filter = `blur(${5.5 * u}px)`;
      for (let n = 0; n < 4; n++) { const a = W * (-0.08 + n * 0.17 + 0.01 * Math.sin(time * 0.3 + n)), w = W * (0.05 + 0.03 * noise(n + 3)); g = y.createLinearGradient(0, 0, 0, H); g.addColorStop(0, rgba(look.light, look.shaft * (0.9 - 0.17 * n))); g.addColorStop(1, rgba(look.light, 0)); y.fillStyle = g; y.beginPath(); y.moveTo(a, -40); y.lineTo(a + w, -40); y.lineTo(a + w + H * 0.62, H); y.lineTo(a + H * 0.5, H); y.fill(); }
      x.globalCompositeOperation = 'screen'; x.drawImage(soft, 0, 0, W, H);
      for (let n = 0; n < 34; n++) { const a = noise(n + i * 50), q = noise(n + 90 + i * 50), px = W * ((a + time * 0.006 * (0.4 + q)) % 1), py = H * ((q + 1 - time * 0.008 * (0.5 + a)) % 1), r = (1 + 2.6 * noise(n + 7) ** 3) * u; g = x.createRadialGradient(px, py, 0, px, py, r * 2.2); g.addColorStop(0, rgba(look.light, 0.55 * (1 - px / W * 0.7))); g.addColorStop(1, rgba(look.light, 0)); x.fillStyle = g; x.fillRect(px - r * 3, py - r * 3, r * 6, r * 6); }
      x.globalCompositeOperation = 'source-over';
      // the glow: the bright parts of the whole picture, blurred and laid back on
      const s = wipe(soft); s.filter = `blur(${7 * u}px) contrast(1.7) brightness(.72)`; s.drawImage(x.canvas, 0, 0, soft.width, soft.height); x.globalCompositeOperation = 'screen'; x.globalAlpha = look.glow; x.drawImage(soft, 0, 0, W, H); x.globalAlpha = 1;
      // the grade: one cool colour through everything, less light when the shot asks for it, darker corners, grain
      x.globalCompositeOperation = 'soft-light'; x.fillStyle = rgba(look.tint, 0.22); x.fillRect(0, 0, W, H);
      x.globalAlpha = look.depth; x.drawImage(x.canvas, 0, 0); x.globalAlpha = 1; // the picture over itself: deeper darks
      x.globalCompositeOperation = 'multiply'; if (shot.exposure < 1) { const v = Math.round(255 * shot.exposure); x.fillStyle = `rgb(${v - 8},${v},${Math.min(255, v + 10)})`; x.fillRect(0, 0, W, H); }
      g = x.createRadialGradient(W * 0.46, H * 0.46, H * 0.45, W * 0.5, H * 0.5, H * 1.08); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(1, `rgba(${rgb('#3a4676').join(',')},1)`); x.globalAlpha = look.edge; x.fillStyle = g; x.fillRect(0, 0, W, H); x.globalAlpha = 1;
      x.globalCompositeOperation = 'overlay'; x.globalAlpha = look.grain; const j = Math.floor(time * 12); for (let a = -(j * 97 % 256); a < W; a += 256) for (let q = -(j * 53 % 256); q < H; q += 256) x.drawImage(grain, a, q);
      x.globalAlpha = 1; x.globalCompositeOperation = 'source-over';
    }
    return { seconds, frame, cuts: shots.reduce((a, s) => [...a, a[a.length - 1] + s.seconds], [0]) };
  }
  G.KosikaCelRoom = { open };
})(typeof window === 'undefined' ? globalThis : window);
