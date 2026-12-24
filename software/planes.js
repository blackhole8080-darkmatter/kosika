// Kosika Anime Planes painter: 2.5D. Paints flat drawings hung at different
// distances for the camera places std/anime_planes.kos worked out.
//
//   the drawings   each layer of the painted world (software/world.js), the
//                  figure on his ground (software/stage.js), and reeds close to
//                  the lens. Each is painted once and only slid and grown, except
//                  the figure, who is drawn again for every pose
//   the lens       a drawing away from the figure's distance is softened by the
//                  blur Kosika gave it
//   the air        bands of mist hang between the drawings, and dust drifts at
//                  its own distances, so it parts with the drawings as it should
//
//   const s = KosikaPlanes.open(world, plan, W, H, { grow })
//     world   the painted world, wider than the picture by the plan's margins
//     plan    what workflow ap_film returned; its plane names are 'sky', world
//             layers' kinds ('fort' brings the banners), 'figure' and 'reeds'
//     grow    the most any drawing is enlarged, so it is painted sharp enough
//   s.frame(ctx, i, stage, t)   frame i; stage: { world, grade, actors, shapes, feet, lights, trails },
//                               or { grade, draw(ctx, W, H) } for a figure drawn some other way,
//                               or { grade, over(ctx, W, H) } for one already filmed with the same
//                               camera (software/hang.mjs): the ground is hung, and he is laid on it
(function () {
  function open(world, plan, W, H, o = {}) {
    const S = o.grow || 1.2, u = H / 100, wide = world.width, Hs = Math.round(H * S), Ws = Math.round(wide * u * S), hz = world.horizon * u, mid = W / 2;
    const sheet = () => { const c = document.createElement('canvas'); c.width = Ws; c.height = Hs; return c; };
    const soften = (c, b) => { if (!b) return c; const d = sheet(), x = d.getContext('2d'); x.filter = `blur(${b * u * S}px)`; x.drawImage(c, 0, 0); return d; };
    const mists = [...world.mist].sort((a, b) => a - b);
    const sheets = plan.planes.map((p, k) => {
      if (p.name === 'figure') return null;
      const c = sheet(), x = c.getContext('2d');
      if (p.name === 'reeds') { reeds(x, plan.reeds, u * S, Hs); return soften(c, p.blur); }
      KosikaWorld.paint(x, world, Ws, Hs, { only: (n) => n === p.name || (p.name === 'fort' && n === 'banner') });
      // the air in front of this drawing
      if (p.name !== 'sky' && mists.length) { const y = mists.shift() * u * S, h = u * S * 9; const g = x.createLinearGradient(0, y - h, 0, y + h); g.addColorStop(0, tone(world.sky.horizon, 0)); g.addColorStop(0.5, tone(world.sky.horizon, 0.5)); g.addColorStop(1, tone(world.sky.horizon, 0)); x.fillStyle = g; x.fillRect(0, y - h, Ws, h * 2); }
      return soften(c, p.blur);
    });
    const ground = sheet(); KosikaWorld.paint(ground.getContext('2d'), world, Ws, Hs, { only: (n) => n === 'ground' });
    const live = sheet(), focal = plan.planes.find(p => p.name === 'figure').z;
    let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const dust = Array.from({ length: 70 }, () => ({ x: rnd() * wide, y: 20 + rnd() * 75, z: focal * (0.55 + rnd() * rnd() * 5), r: 0.12 + rnd() * 0.2, v: 1 + rnd() * 3, p: rnd() * 7 }));

    function frame(ctx, i, stage, t) {
      const f = plan.frames[i];
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.imageSmoothingQuality = 'high';
      ctx.fillStyle = world.sky.top; ctx.fillRect(0, 0, W, H); // the sky's own edge can fall on the picture's first row
      plan.planes.forEach((p, k) => {
        const at = f.spots[k];
        let c = sheets[k];
        if (p.name === 'figure') {
          const x = live.getContext('2d'); x.clearRect(0, 0, Ws, Hs);
          if (stage.draw) stage.draw(x, Ws, Hs); else if (stage.over) { if (stage.ground !== false) x.drawImage(ground, 0, 0); } else KosikaStage.paint(x, stage, Ws, Hs, { world: ground, t, measure: false });
          c = live;
        }
        const g = at.grow / S;
        ctx.drawImage(c, mid - Ws / 2 * g + at.slide * u, hz - hz * at.grow, Ws * g, Hs * g);
        if (p.name === 'figure' && stage.over) stage.over(ctx, W, H);
        // the sun spills over whatever stands in front of it
        if (p.name === 'fort') {
          const sx = mid + (world.sky.sun_x - wide / 2) * u + f.spots[0].slide * u, sy = world.sky.sun_y * u, gl = ctx.createRadialGradient(sx, sy, 0, sx, sy, W * 0.34);
          gl.addColorStop(0, tone(world.sky.sun_hue, 0.55)); gl.addColorStop(1, tone(world.sky.sun_hue, 0));
          ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.fillStyle = gl; ctx.fillRect(0, 0, W, H); ctx.restore();
        }
      });
      // dust: each mote at its own distance, worked out from the figure's drawing
      const me = f.spots[plan.planes.findIndex(p => p.name === 'figure')], left = focal / me.grow, z = focal - left, cam = -me.slide * left / focal;
      ctx.save(); ctx.globalCompositeOperation = 'screen';
      for (const m of dust) {
        const l = m.z - z; if (l < 1.5) continue;
        const X = mid + ((m.x - wide / 2 + m.v * t) * m.z / l - cam * focal / l) * u, Y = hz + (m.y - world.horizon - m.v * 0.4 * t + Math.sin(t * 1.3 + m.p) * 0.6) * m.z / l * u;
        const far = Math.abs(1 / m.z - 1 / focal) * focal, r = m.r * u * focal / l * (1 + far * 1.8);
        ctx.fillStyle = tone(world.sky.sun_hue, 0.7 / (1 + far * 2.2)); ctx.beginPath(); ctx.arc(X, Y, r, 0, 7); ctx.fill();
      }
      ctx.restore();
      KosikaStage.tint(ctx, { world: { sky: { sun_x: (mid / u) + world.sky.sun_x - wide / 2 + f.spots[0].slide, sun_y: world.sky.sun_y } }, grade: stage.grade }, W, H);
    }
    return { frame };
  }

  // Grass close to the lens: dark blades, each a tapering curve.
  function reeds(x, list, u, H) {
    x.fillStyle = '#12070f';
    for (const r of list) {
      const b = r.x * u, w = r.thick * u, top = H - r.tall * u, lean = r.lean * u;
      x.beginPath(); x.moveTo(b - w, H + 2); x.quadraticCurveTo(b, H - r.tall * u * 0.6, b + lean, top); x.quadraticCurveTo(b + w, H - r.tall * u * 0.5, b + w, H + 2); x.closePath(); x.fill();
    }
  }
  const tone = (h, a) => `rgba(${parseInt(h.slice(1, 3), 16)},${parseInt(h.slice(3, 5), 16)},${parseInt(h.slice(5, 7), 16)},${a})`;

  const api = { open };
  if (typeof window !== 'undefined') window.KosikaPlanes = api;
  if (typeof module !== 'undefined') module.exports = api;
})();
