// The hand that paints what Kosika imagines (std/imagine.kos), and the eye that measures it.
//
//   KosikaImagine.sketch(scene, w, h)   the picture as plain light and colour: { w, h, lab, ... }
//   KosikaImagine.paint(sketch, hand)   the same picture in brush strokes: RGBA bytes
//   KosikaImagine.look(sketch)          numbers the judge in std/imagine.kos reads
//   KosikaImagine.portrait(photo, scene, w, h)   a sketch made from a photograph
//
// Nothing here chooses anything. The being, the place, the light, the colours and the brush all
// come from the scene as data. No libraries, no GPU, the same picture every time for one scene.
(function (root) {
  'use strict';
  const clamp = (x, a, b) => x < a ? a : x > b ? b : x, mix = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const TAU = Math.PI * 2, RAD = Math.PI / 180;

  // ------------------------------------------------------------ chance and noise
  function rng(seed) { let s = (seed * 2654435761) >>> 0 || 1; return () => { s = (s + 0x6D2B79F5) >>> 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function hash(x, y, z) { let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1274126177); h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; }
  function noise(x, y, z = 0) {
    const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z); let u = x - X, v = y - Y, w = z - Z;
    u = u * u * u * (u * (u * 6 - 15) + 10); v = v * v * v * (v * (v * 6 - 15) + 10); w = w * w * (3 - 2 * w);
    const q = k => mix(mix(hash(X, Y, Z + k), hash(X + 1, Y, Z + k), u), mix(hash(X, Y + 1, Z + k), hash(X + 1, Y + 1, Z + k), u), v);
    return w === 0 ? q(0) : mix(q(0), q(1), w);
  }
  function fbm(x, y, z = 0, n = 5) { let s = 0, a = .5, t = 0; for (let i = 0; i < n; i++) { s += a * noise(x, y, z + i * 17); t += a; x = x * 2.03 + 11.7; y = y * 2.03 + 5.3; a *= .5; } return s / t; }
  // distance to the nearest edge between random cells, and the cell's own number
  function cells(x, y, z = 0) {
    const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z); let a = 9, b = 9, id = 0;
    for (let k = -1; k <= 1; k++) for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
      const p = X + i, q = Y + j, r = Z + k, dx = p + hash(p, q, r) - x, dy = q + hash(q, r + 31, p) - y, dz = r + hash(r, p + 57, q) - z, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (d < a) { b = a; a = d; id = hash(p, r, q + 91); } else if (d < b) b = d;
    }
    return [b - a, id, a];
  }

  // ------------------------------------------------------------ colour (OKLab)
  const lch = c => { const h = c[2] * RAD; return toRgb(c[0], c[1] * Math.cos(h), c[1] * Math.sin(h)); };
  function toRgb(L, a, b) {
    const l = (L + .3963377774 * a + .2158037573 * b) ** 3, m = (L - .1055613458 * a - .0638541728 * b) ** 3, s = (L - .0894841775 * a - 1.291485548 * b) ** 3;
    return [Math.max(0, 4.0767416621 * l - 3.3077115913 * m + .2309699292 * s), Math.max(0, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s), Math.max(0, -.0041960863 * l - .7034186147 * m + 1.707614701 * s)];
  }
  function toLab(r, g, b) {
    const l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b), s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
    return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s];
  }
  const gam = c => c <= .0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - .055, lin = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
  const mix3 = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const mul3 = (a, k) => [a[0] * k, a[1] * k, a[2] * k], add3 = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], unit = a => { const l = Math.sqrt(dot(a, a)) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

  // ------------------------------------------------------------ the being: a body of tapered limbs melted together
  function body(bones) {
    const n = bones.length, B = new Float64Array(n * 24);
    bones.forEach((b, i) => {
      const [ax, ay, az, ar, bx, by, bz, br, mat, melt, cx, cy, cz] = b, dx = bx - ax, dy = by - ay, dz = bz - az, l2 = dx * dx + dy * dy + dz * dz || 1e-9;
      B.set([ax, ay, az, dx, dy, dz, 1 / l2, ar, br - ar, mat, melt || .03, Math.sqrt(l2)], i * 24);
      if (cx !== undefined) { // a membrane: a thin sheet between three points
        const ex = cx - bx, ey = cy - by, ez = cz - bz, fx = ax - cx, fy = ay - cy, fz = az - cz, nx = dy * fz - dz * fy, ny = dz * fx - dx * fz, nz = dx * fy - dy * fx;
        B.set([1, ex, ey, ez, fx, fy, fz, nx, ny, nz, 1 / (nx * nx + ny * ny + nz * nz || 1e-9)], i * 24 + 12);
      }
    });
    return { n, B, bones };
  }
  function sheet(B, o, px, py, pz) {
    const ax = B[o + 3], ay = B[o + 4], az = B[o + 5], ex = B[o + 13], ey = B[o + 14], ez = B[o + 15], fx = B[o + 16], fy = B[o + 17], fz = B[o + 18], nx = B[o + 19], ny = B[o + 20], nz = B[o + 21];
    const qx = px - ax, qy = py - ay, qz = pz - az, rx = px + fx, ry = py + fy, rz = pz + fz; // from b, from c
    const s1 = (ay * nz - az * ny) * px + (az * nx - ax * nz) * py + (ax * ny - ay * nx) * pz, s2 = (ey * nz - ez * ny) * qx + (ez * nx - ex * nz) * qy + (ex * ny - ey * nx) * qz, s3 = (fy * nz - fz * ny) * rx + (fz * nx - fx * nz) * ry + (fx * ny - fy * nx) * rz;
    if (s1 >= 0 && s2 >= 0 && s3 >= 0 || s1 <= 0 && s2 <= 0 && s3 <= 0) return Math.abs(nx * px + ny * py + nz * pz) * Math.sqrt(B[o + 22]);
    const side = (x, y, z, a, b, c) => { let t = (x * a + y * b + z * c) / (a * a + b * b + c * c || 1e-9); t = t < 0 ? 0 : t > 1 ? 1 : t; x -= a * t; y -= b * t; z -= c * t; return x * x + y * y + z * z; };
    return Math.sqrt(Math.min(side(px, py, pz, ax, ay, az), side(qx, qy, qz, ex, ey, ez), side(rx, ry, rz, fx, fy, fz)));
  }
  function field(body, list, m, x, y, z, hit) {      // distance; hit takes the nearest limb
    const B = body.B; let d = 1e9, best = 1e9;
    for (let q = 0; q < m; q++) {
      const o = list[q] * 24, px = x - B[o], py = y - B[o + 1], pz = z - B[o + 2]; let t, e;
      if (B[o + 12]) e = sheet(B, o, px, py, pz) - B[o + 7];
      else { t = (px * B[o + 3] + py * B[o + 4] + pz * B[o + 5]) * B[o + 6]; t = t < 0 ? 0 : t > 1 ? 1 : t; const ex = px - B[o + 3] * t, ey = py - B[o + 4] * t, ez = pz - B[o + 5] * t; e = Math.sqrt(ex * ex + ey * ey + ez * ez) - B[o + 7] - B[o + 8] * t; }
      if (hit && e < best) { best = e; hit.i = list[q]; hit.t = t === undefined ? Math.min(1, Math.sqrt((px * px + py * py + pz * pz) * B[o + 6])) : t; }
      const k = B[o + 10]; if (d - e > k || e - d > k) d = e < d ? e : d; else { const h = k - Math.abs(d - e); d = (e < d ? e : d) - h * h / (4 * k); }
    }
    return d;
  }

  // ------------------------------------------------------------ a scene, seen: every pixel's light
  function sketch(S, W, H) {
    if (S.kind === 'abstract') return abstract(S, W, H);
    const N = W * H, rgb = new Float32Array(N * 3), depth = new Float32Array(N).fill(1e9), mask = new Uint8Array(N), flow = new Float32Array(N).fill(9), fine = new Float32Array(N), sparks = [];
    const seed = S.seed % 9973, cam = S.camera, F = 1 / Math.tan(cam.fov * RAD / 2), asp = W / H, eye = cam.eye;
    const f = unit([cam.aim[0] - eye[0], cam.aim[1] - eye[1], cam.aim[2] - eye[2]]), r = unit([f[2], 0, -f[0]]), u = [f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]];
    const C = Object.fromEntries(Object.entries(S.colours).map(([k, v]) => [k, lch(v)])), sun = S.sun, place = S.place;
    // v runs 0 at the top to 1 at the bottom; the horizon follows the tilt of the camera
    const horizon = .5 + .5 * F * f[1] / Math.sqrt(1 - f[1] * f[1]);
    const front = place.front, ray = (px, py) => { const a = (px * 2 - 1) * asp / F, b = (1 - py * 2) / F; return unit([f[0] + r[0] * a + u[0] * b, f[1] + r[1] * a + u[1] * b, f[2] + r[2] * a + u[2] * b]); };
    const L = unit(S.light), sunAt = [sun.x, sun.y];

    // ---- sky
    const disc = (X, Y) => { // the light in the sky: sun, moon, ring, eye or eclipse
      const dx = (X - sunAt[0]) * asp, dy = Y - sunAt[1], d = Math.sqrt(dx * dx + dy * dy), R = sun.r, e = 1.2 / H;
      if (sun.kind === 'eclipse') return [smooth(R + e, R - e, d) * -1, Math.exp(-Math.max(0, d - R) / (R * .16)) * 1.1 * (d > R - e ? 1 : 0)];
      if (sun.kind === 'ring') return [smooth(R * .07 + e, R * .07 - e, Math.abs(d - R)), 0];
      if (sun.kind === 'crescent') { const q = Math.hypot(dx - R * .42, dy + R * .2); return [smooth(R + e, R - e, d) * smooth(R * .86 - e, R * .86 + e, q), 0]; }
      return [smooth(R + e, R - e, d), 0];
    };
    const skyAt = (X, Y, clouds = true) => {
      const v = front === 'none' ? clamp(Y * .95, 0, 1) : clamp(Y / Math.max(.05, horizon), 0, 1.4), n = fbm(X * 2.2 * asp + seed, Y * 3.5, 3, 4) - .5;
      let c = v < .55 ? mix3(C.top, C.mid, smooth(0, .55, v + n * .22)) : mix3(C.mid, C.low, smooth(.5, 1, v + n * .2));
      const dx = (X - sunAt[0]) * asp, dy = Y - sunAt[1], d = Math.sqrt(dx * dx + dy * dy);
      c = add3(c, C.sun, .55 * sun.glow * Math.exp(-d / (.1 + sun.r)) + .16 * sun.glow * Math.exp(-d * 2.1));
      const k = disc(X, Y);
      if (k[0] > 0) { const crater = sun.kind === 'moon' ? .8 + .32 * fbm(X * 22 + seed, Y * 22, 1, 4) : 1.06; c = mix3(c, mul3(C.sun, crater * 1.25), k[0]); }
      if (k[0] < 0) c = mix3(c, mul3(C.top, .25), -k[0]);
      if (k[1] > 0) c = add3(c, C.sun, k[1]);
      if (!clouds || place.cloud <= 0) return c;
      const den = (x, y) => { const sx = x * asp * 1.5 + seed, sy = y * 3.1, w1 = fbm(sx * 1.1, sy * 1.1, 7, 3), w2 = fbm(sx * 1.1 + 4, sy * 1.1 + 9, 8, 3); return fbm(sx + w1 * 1.3, sy + w2 * 1.1, 4, 6); };
      const q = den(X, Y), a = smooth(.62 - place.cloud * .3, .74 - place.cloud * .2, q) * smooth(-.1, .3, Y) * .95;
      if (a > .01) {
        const lx = clamp(sunAt[0] - X, -1, 1), ly = clamp(sunAt[1] - Y, -1, 1), ll = Math.hypot(lx, ly) || 1, lit = clamp((q - den(X + lx / ll * .035, Y + ly / ll * .035)) * 7 + .42, 0, 1);
        let k2 = mix3(mix3(C.shade, C.mid, .45), mix3(C.mid, C.sun, .62), lit); k2 = mix3(k2, c, .25 + .3 * (1 - a));
        c = mix3(c, k2, a);
      }
      return c;
    };
    const starAt = (X, Y) => { const g = 46, x = X * asp * g, y = Y * g, i = Math.floor(x), j = Math.floor(y), h = hash(i, j, seed + 5); if (h > place.stars * .5) return 0; const cx = i + .2 + .6 * hash(j, i, 3), cy = j + .2 + .6 * hash(i, j, 9), s = .05 + .11 * hash(i, j, 21) ** 4; return Math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (s * s)) * (.35 + .9 * hash(j, i, 77)); };

    // ---- far land: rows of ridges, each a little nearer and darker
    const rows = place.rows, rowH = rows.map((R, i) => { const out = new Float32Array(W); for (let x = 0; x < W; x++) out[x] = ridge(R, x / W * asp, seed + i * 31); return out; });
    function ridge(R, x, sd) {
      const k = R.scale; let h = 0;
      if (R.kind === 'peaks') { let a = .6; let X = x * k + sd; for (let i = 0; i < 6; i++) { h += a * (1 - Math.abs(2 * noise(X, i * 7 + sd) - 1)); X = X * 2.1 + 3; a *= .5; } h = h / 1.18; h = h * h * 1.25; }
      else if (R.kind === 'dunes') { const X = x * k * .6 + sd; const t = X - Math.floor(X), a = hash(Math.floor(X), sd | 0, 1), b = hash(Math.floor(X) + 1, sd | 0, 1); h = .35 + .4 * mix(a, b, t * t) + .18 * Math.sin(t * Math.PI) ** 1.5; }
      else if (R.kind === 'forest') { const X = x * k * 7 + sd, i = Math.floor(X); for (let j = -1; j <= 1; j++) { const q = i + j, hh = .35 + .65 * hash(q, sd | 0, 3), d = Math.abs(X - q - .5 - (hash(q, 5, sd | 0) - .5) * .7); h = Math.max(h, hh * (1 - d / (.62 + .12 * noise(X * 9, q))) + .02 * noise(X * 30, 2)); } h = .25 + .35 * noise(x * k, sd) + h * .5; }
      else if (R.kind === 'towers') { const X = x * k * 2.4 + sd, i = Math.floor(X); for (let j = -1; j <= 1; j++) { const q = i + j; if (hash(q, 8, sd | 0) < .32) continue; const hh = .3 + .7 * hash(q, sd | 0, 3) ** 1.6, w = .2 + .2 * hash(q, sd | 0, 6), d = Math.abs(X - q - .5) / w; if (d < 1.1) { const step = Math.floor((1.1 - d) * 7) / 7; h = Math.max(h, hh * Math.min(1, .35 + step * .75) + (d < .09 ? .1 * hh : 0)); } } h = Math.max(h, .12 + .05 * noise(X * 3, 1)); }
      else if (R.kind === 'arches') { h = .8; const X = x * k * 1.6 + sd, t = Math.abs(X - Math.floor(X) - .5) * 2; h = .72 + .08 * noise(X * .5, 3) + (t > .85 ? .05 : 0); }
      else h = .4 + .5 * fbm(x * k + sd, 1, 2, 4);
      return h * R.height;
    }

    // ---- ground
    const floorY = 0, groundHit = d => d[1] < -1e-4 ? (floorY - eye[1]) / d[1] : -1;

    // ---- the being
    const bod = body(S.bones || []), all = Array.from({ length: bod.n }, (_, i) => i), T = 12, tw = Math.ceil(W / T), th = Math.ceil(H / T), tiles = Array.from({ length: tw * th }, () => []);
    const project = p => { const x = p[0] - eye[0], y = p[1] - eye[1], z = p[2] - eye[2], cz = x * f[0] + y * f[1] + z * f[2], cx = x * r[0] + y * r[1] + z * r[2], cy = x * u[0] + y * u[1] + z * u[2]; return [(cx * F / cz / asp * .5 + .5) * W, (.5 - cy * F / cz * .5) * H, cz]; };
    const dirOf = new Float32Array(bod.n);
    bod.bones.forEach((b, i) => {
      const a = project([b[0], b[1], b[2]]), c = project([b[4], b[5], b[6]]), g = (Math.max(b[3], b[7]) + (b[9] || .03) * 1.5 + .05) * F / Math.min(a[2], c[2]) * .5 * H; dirOf[i] = Math.atan2(c[1] - a[1], c[0] - a[0]);
      const n = Math.max(1, Math.ceil(Math.hypot(a[0] - c[0], a[1] - c[1]) / Math.max(T, g))), seen = new Set();
      const spots = []; for (let k = 0; k <= n; k++) spots.push([mix(a[0], c[0], k / n), mix(a[1], c[1], k / n)]);
      if (b.length > 10) { const e = project([b[10], b[11], b[12]]), m = Math.max(2, Math.ceil(Math.max(Math.hypot(a[0] - c[0], a[1] - c[1]), Math.hypot(a[0] - e[0], a[1] - e[1]), Math.hypot(c[0] - e[0], c[1] - e[1])) / T)); for (let i = 0; i <= m; i++) for (let j = 0; j <= m - i; j++) spots.push([a[0] + (c[0] - a[0]) * i / m + (e[0] - a[0]) * j / m, a[1] + (c[1] - a[1]) * i / m + (e[1] - a[1]) * j / m]); dirOf[i] = Math.atan2((c[1] + e[1]) / 2 - a[1], (c[0] + e[0]) / 2 - a[0]); }
      for (const [x, y] of spots) { const q = g * 1.15; for (let ty = Math.max(0, Math.floor((y - q) / T)); ty <= Math.min(th - 1, (y + q) / T); ty++) for (let tx = Math.max(0, Math.floor((x - q) / T)); tx <= Math.min(tw - 1, (x + q) / T); tx++) { const id = ty * tw + tx; if (!seen.has(id)) { seen.add(id); tiles[id].push(i); } } }
    });
    let lo = 1e9, hi = -1e9; for (const b of bod.bones) { const m = Math.max(b[3], b[7]); lo = Math.min(lo, b[2] - m, b[6] - m); hi = Math.max(hi, b[2] + m, b[6] + m); }
    const shadow = (p, len) => { let t = .05, s = 1; for (let i = 0; i < 26 && t < len; i++) { const d = field(bod, all, bod.n, p[0] + L[0] * t, p[1] + L[1] * t, p[2] + L[2] * t); if (d < .002) return 0; s = Math.min(s, 9 * d / t); t += Math.max(.03, d); } return clamp(s, 0, 1); };
    const mats = S.skins.map(m => ({ ...m, base: lch(m.base), deep: lch(m.deep), glow: lch(m.glow) }));

    const skin = (m, p, n, hit, dl, sh, ao, d, X, Y) => { // one touch of the being
      const B = bod.bones[hit.i], along = hit.t * bod.B[hit.i * 24 + 11], wrap = clamp(dl * .72 + .28, 0, 1) * mix(.25, 1, sh), rim = Math.pow(1 - clamp(-dot(n, d), 0, 1), 2.6), up = n[1] * .5 + .5;
      let base = m.base, glow = 0, gloss = 0; const q = p, s = m.scale;
      if (m.kind === 'bark') { const g = fbm(hit.i * 3 + along * 5, Math.atan2(n[2], n[0]) * 2.6 + along * 1.5, 2, 4); base = mix3(m.deep, m.base, smooth(.3, .68, g)); }
      else if (m.kind === 'night') { const g = fbm(X * 5 + seed, Y * 5, 2, 5); base = mix3(m.deep, m.base, smooth(.35, .72, g)); glow = .55 * smooth(.52, .8, g); }
      else if (m.kind === 'porcelain') { const k = cells(q[0] * 3.4 * s, q[1] * 3.4 * s, q[2] * 3.4 * s + seed)[0]; const c = smooth(.05, .02, k); base = mix3(m.base, m.glow, c); glow = c * .35; gloss = .5; }
      else if (m.kind === 'ember') { const k = cells(q[0] * 5 * s, q[1] * 5 * s, q[2] * 5 * s + seed), c = smooth(.16, .02, k[0]) * smooth(.3, .62, fbm(q[0] * 2, q[1] * 2, q[2] * 2 + 5, 3)); base = mix3(m.base, m.deep, k[1] * .7); glow = c * 1.5; }
      else if (m.kind === 'stone') { const g = fbm(q[0] * 7 * s, q[1] * 7 * s, q[2] * 7, 5), moss = smooth(.55, .85, up + (g - .5) * .5); base = mix3(mix3(m.deep, m.base, smooth(.25, .7, g)), m.glow, moss * .85); }
      else if (m.kind === 'gold') { gloss = 1.3; const g = fbm(q[0] * 14, q[1] * 14, q[2] * 14, 3); base = mix3(m.deep, m.base, .55 + g * .6); }
      else if (m.kind === 'coral') { const k = cells(q[0] * 9 * s, q[1] * 9 * s, q[2] * 9 * s); base = mix3(m.glow, m.base, smooth(.12, .3, k[2])); }
      else if (m.kind === 'leaf') { const k = cells(q[0] * 11 * s, q[1] * 11 * s, q[2] * 11 * s); base = mix3(m.deep, m.base, .25 + .75 * k[1]); if (k[1] > .93) base = m.glow; }
      else if (m.kind === 'folk') { const a = Math.atan2(n[1], n[0] + n[2] * .3), row = along * 13 * s, k = Math.abs(row - Math.floor(row) - .5), dots = Math.cos(a * 9 + Math.floor(row) * 1.6); base = Math.floor(row) % 3 === 0 ? (dots > .1 ? m.glow : m.base) : k < .13 ? m.glow : Math.floor(row) % 3 === 1 ? m.base : m.deep; }
      else if (m.kind === 'glow') { glow = 1.6; }
      else if (m.kind === 'glass') { gloss = .8; const w = skyAt(clamp(X + n[0] * .16, 0, 1), clamp(Y - n[1] * .16, 0, 1)); base = mix3(w, m.base, .35); const c = add3(mul3(base, .55 + .5 * wrap), C.sun, rim * .7 + .5 * Math.pow(clamp(dot(unit(add3(L, d, -1)), n), 0, 1), 60)); return add3(c, m.glow, .18 * up); }
      const amb = mix3(C.shade, C.mid, up);
      if (B.length > 10) { // thin things: veins from the root, a paler edge, and light coming through from behind
        const v = [p[0] - B[0], p[1] - B[1], p[2] - B[2]], a = Math.atan2(v[1], Math.hypot(v[0], v[2]) * Math.sign(v[0] || 1)) * 22, k = Math.abs(a - Math.floor(a) - .5) * 2, r = Math.sqrt(dot(v, v)) / bod.B[hit.i * 24 + 11];
        base = mix3(base, m.deep, smooth(.72, .98, k) * .75); base = mix3(base, m.glow, smooth(.86, .97, r) * .55); base = add3(base, base, .5 * smooth(.35, .1, Math.abs(r - .62)) * (k < .6 ? 1 : .3));
        glow += .1 * clamp(-dl, 0, 1);
      }
      let c = [0, 1, 2].map(i => base[i] * (amb[i] * .75 * ao + C.sun[i] * wrap * 1.15 + .035) + m.deep[i] * .06);
      if (gloss) { const h = unit(add3(L, d, -1)), k = Math.pow(clamp(dot(n, h), 0, 1), 26); c = add3(c, m.kind === 'gold' ? mix3(C.sun, m.base, .4) : C.sun, k * gloss * (.3 + .7 * sh)); if (m.kind === 'gold') c = add3(c, base, .35 * smooth(.2, .9, up) * ao); }
      const back = clamp(-dot(d, L) * -.5 + .5, 0, 1);
      c = add3(c, C.sun, rim * (.14 + .62 * back) * mix(.4, 1, up) * (m.kind === 'leaf' ? .5 : 1));
      if (glow) c = add3(c, m.glow, glow);
      return c;
    };

    const water = front === 'water', haze = (c, z) => mix3(c, mix3(C.low, C.sun, .12), clamp(1 - Math.exp(-z * place.haze), 0, .93));
    const hit = { i: 0, t: 0 }, tmp = new Float32Array(N * 3);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const id = y * W + x, X = (x + .5) / W, Y = (y + .5) / H, d = ray(X, Y); let c, z = 1e9;
      const g = front === 'none' ? -1 : groundHit(d);
      if (g > 0 && g < 400) {
        z = g; const p = [eye[0] + d[0] * g, 0, eye[2] + d[2] * g];
        if (water) c = null; // filled from the mirrored picture afterwards
        else {
          const px = p[0] * .8 + seed, pz = p[2] * .8, far = Math.exp(-g * .05);
          let h, e = .06 * (1 + g * .1);
          const hh = (a, b) => front === 'dunes' ? .55 * fbm(a * .5, b * .5, 2, 3) + .1 * Math.sin((b + 1.4 * fbm(a * .7, b * .7, 1, 2)) * 11 + a * 2) * far : front === 'cloud' ? .9 * fbm(a * .55, b * .55, 6, 4) : fbm(a * .9, b * .9, 2, 5);
          h = hh(px, pz); const nn = unit([(h - hh(px + e, pz)) / e * .8, 1, (h - hh(px, pz + e)) / e * .8]), dl = clamp(dot(nn, L) * .75 + .25, 0, 1);
          const sh = bod.n && g < 40 && Math.abs(p[0]) < 9 ? shadow([p[0], .01, p[2]], 7) : 1;
          const gr = front === 'cloud' ? mix3(C.mid, C.low, .4) : C.ground, sd = mix3(C.shade, C.ground, .25);
          c = mix3(sd, add3(mul3(gr, .62), [gr[0] * C.sun[0], gr[1] * C.sun[1], gr[2] * C.sun[2]], .75), dl * mix(.22, 1, sh) * (.7 + .5 * h));
          c = haze(c, g);
        }
      }
      if (!c) c = skyAt(X, front === 'none' ? Y : clamp(Y, 0, horizon + .25));
      if (!(g > 0) || g > 60) for (let i = 0; i < rows.length; i++) { // far rows stand on the horizon
        const h = horizon - rowH[i][x] + .004; if (Y < h || Y > horizon + .03 && g > 0) continue;
        const k = clamp((Y - h) / Math.max(.02, rowH[i][x]), 0, 1), t = rows[i].near, tex = fbm(X * asp * 26 + i * 9, Y * 42, 5, 3) - .5;
        let q = mix3(mix3(C.low, C.sun, .08), C.shade, t); const lx = rowH[i][Math.min(W - 1, x + 2)] - rowH[i][Math.max(0, x - 2)], face = clamp(.5 + lx * (L[0] > 0 ? -1 : 1) * W * .12 + tex * .9, 0, 1);
        q = mix3(q, mix3(q, C.sun, .4), face * (1 - k) * .5); q = mix3(q, mix3(C.low, C.sun, .12), k * k * .6 * (1 - t * .5));
        if (rows[i].kind === 'towers' && t > .3 && hash(Math.floor(X * asp * 170), Math.floor(Y * 170), 4) > .95 && k > .1) { q = add3(q, C.sun, .7); }
        if (rows[i].kind === 'arches') { const XX = X * asp * rows[i].scale * 1.6 + seed + i * 31, tt = Math.abs(XX - Math.floor(XX) - .5) * 2, top = h + rowH[i][x] * (.2 + .38 * (1 - Math.sqrt(Math.max(0, 1 - (tt / .78) ** 2)))); if (tt < .78 && Y > top) continue; }
        c = q;
      }
      const s = z > 1e8 && place.stars > 0 ? starAt(X, Y) * smooth(horizon, horizon * .35, Y) : 0;
      if (s > .01) { c = add3(c, [1, .97, .9], s * .9); }
      const list = tiles[Math.floor(y / T) * tw + Math.floor(x / T)], m = list.length;
      if (m) {
        let t = .5, dd = 1; const lim = Math.min(z, 60);
        for (let i = 0; i < 110 && t < lim; i++) { dd = field(bod, list, m, eye[0] + d[0] * t, eye[1] + d[1] * t, eye[2] + d[2] * t); if (dd < .0006 * t) break; t += dd * .92; }
        if (dd < .001 + .0009 * t && t < lim) {
          const p = [eye[0] + d[0] * t, eye[1] + d[1] * t, eye[2] + d[2] * t], e = .004; field(bod, list, m, p[0], p[1], p[2], hit); const h = { i: hit.i, t: hit.t }, M = mats[bod.B[h.i * 24 + 9]] || mats[0];
          const D = (a, b, q) => { let v = field(bod, list, m, a, b, q); if (M.kind === 'leaf') v += .05 * (fbm(a * 9, b * 9, q * 9, 3) - .5) * 1.6; else if (M.kind === 'bark') v += .012 * fbm(a * 24, b * 7, q * 24, 2); else if (M.kind === 'stone') v += .03 * fbm(a * 9, b * 9, q * 9, 3); return v; };
          const n = unit([D(p[0] + e, p[1], p[2]) - D(p[0] - e, p[1], p[2]), D(p[0], p[1] + e, p[2]) - D(p[0], p[1] - e, p[2]), D(p[0], p[1], p[2] + e) - D(p[0], p[1], p[2] - e)]);
          let ao = 1; for (const a of [.06, .16, .34]) ao -= .55 * clamp(a - field(bod, all, bod.n, p[0] + n[0] * a, p[1] + n[1] * a, p[2] + n[2] * a), 0, 1) / a * .5;
          const dl = dot(n, L), sh = dl > -.3 ? shadow([p[0] + n[0] * .03, p[1] + n[1] * .03, p[2] + n[2] * .03], 5) : 0;
          c = haze(skin(M, p, n, h, dl, sh, clamp(ao, .15, 1), d, X, Y), Math.max(0, t - cam.near) * 1.0);
          if (front === 'cloud' || front === 'none') { const k = smooth(.55, 0, p[1] + .5 * fbm(X * 5 * asp + seed, Y * 8, 3, 4) - .15) * place.veil; c = mix3(c, mix3(C.low, C.mid, .4), k * .92); }
          else { const k = smooth(.3, 0, p[1]) * place.veil * .55; c = mix3(c, mix3(C.low, C.sun, .1), k); }
          if (M.kind === 'night') { const gx = Math.floor(X * asp * 90), gy = Math.floor(Y * 90); if (hash(gx, gy, 12) > .9) { const a = (X * asp * 90 - gx - .2 - .6 * hash(gy, gx, 2)) ** 2 + (Y * 90 - gy - .2 - .6 * hash(gx, gy, 7)) ** 2; c = add3(c, [1, .95, .85], Math.exp(-a * (18 + 90 * hash(gx, gy, 31))) * 1.6); } }
          z = t; if (bod.bones[h.i].length > 10) { const w = project(bod.bones[h.i]); flow[id] = Math.atan2(y - w[1], x - w[0]); } else flow[id] = dirOf[h.i]; mask[id] = 1 + (bod.B[h.i * 24 + 9] | 0); fine[id] = 1;
        }
      }
      depth[id] = z; const o = id * 3; if (c) { rgb[o] = c[0]; rgb[o + 1] = c[1]; rgb[o + 2] = c[2]; }
    }
    if (water) { // still water: the picture upside down, broken by ripples
      const hz = Math.round(horizon * H);
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
        const id = y * W + x; if (mask[id]) continue; const Y = (y + .5) / H, X = (x + .5) / W, d = ray(X, Y), g = groundHit(d); if (g <= 0 || g >= 400 || (depth[id] !== g && depth[id] < 1e8 && depth[id] !== Math.fround(g))) continue;
        const pz = eye[2] + d[2] * g, px = eye[0] + d[0] * g, a = place.ripple, rp = (fbm(px * 1.3 + seed, pz * 5, 3, 3) - .5) * a, k = (Y - horizon);
        // mirrored ray, looked up where it leaves the picture
        const md = [d[0] + rp * .25, -d[1], d[2]], cz = md[0] * f[0] + md[1] * f[1] + md[2] * f[2]; let c;
        let t = .02, seen = false; if (bod.n && Math.abs(px) < 6 && g < 30) { for (let i = 0; i < 46 && t < 9; i++) { const q = [px + md[0] * t, md[1] * t, pz + md[2] * t], dd = field(bod, all, bod.n, q[0], q[1], q[2]); if (dd < .012) { const w = project(q), wx = clamp(Math.round(w[0]), 0, W - 1), wy = clamp(Math.round(w[1]), 0, H - 1), o = (wy * W + wx) * 3; c = mask[wy * W + wx] ? [rgb[o], rgb[o + 1], rgb[o + 2]] : mul3(C.shade, .8); seen = true; break; } t += Math.max(.02, dd); } }
        if (!c) { const Ym = clamp(horizon - k * 1.02 + rp * .12, 0, horizon), yy = clamp(Math.round(Ym * H), 0, hz - 1), xx = clamp(Math.round((X + rp * .03) * W), 0, W - 1), o = (yy * W + xx) * 3; if (Ym > .002 && !mask[yy * W + xx]) c = [rgb[o], rgb[o + 1], rgb[o + 2]]; else c = skyAt(X, horizon - k * 1.02 + rp * .12); }
        const fres = clamp(.94 - k * 1.05, .3, .94); c = mix3(mix3(C.ground, C.shade, .5), c, fres); const band = fbm(px * .5 + 3, pz * 2.4, 5, 4); c = mul3(c, .8 + .38 * band);
        const gl = Math.exp(-(((X - sunAt[0]) * asp) ** 2) / (.004 + k * .05)) * smooth(.56, .74, fbm(px * 2.2, pz * 9, 9, 3)); c = add3(c, C.sun, gl * sun.glow * .9);
        const o = id * 3; tmp[o] = c[0]; tmp[o + 1] = c[1]; tmp[o + 2] = c[2]; mask[id] = 255; if (seen) fine[id] = .35;
      }
      for (let i = 0; i < N; i++) if (mask[i] === 255) { rgb[i * 3] = tmp[i * 3]; rgb[i * 3 + 1] = tmp[i * 3 + 1]; rgb[i * 3 + 2] = tmp[i * 3 + 2]; mask[i] = 0; flow[i] = 0; }
    }
    weather(S, rgb, W, H, C, horizon, asp, seed, mask);
    return finish({ W, H, rgb, mask, flow, fine, S, horizon, sun: sunAt });
  }

  // what falls, rises or drifts through the air
  function weather(S, rgb, W, H, C, horizon, asp, seed, mask) {
    const w = S.weather; if (!w || w.kind === 'none') return; const R = rng(seed + 77), n = Math.round(w.amount * 260), col = C.glow || C.sun;
    const dab = (x, y, rx, ry, an, c, k) => { const m = Math.max(rx, ry) * 2.2, ca = Math.cos(an), sa = Math.sin(an); for (let j = Math.max(0, Math.floor(y - m)); j <= Math.min(H - 1, y + m); j++) for (let i = Math.max(0, Math.floor(x - m)); i <= Math.min(W - 1, x + m); i++) { const u = ((i - x) * ca + (j - y) * sa) / rx, v = (-(i - x) * sa + (j - y) * ca) / ry, a = Math.exp(-(u * u + v * v)) * k, o = (j * W + i) * 3; for (let q = 0; q < 3; q++) rgb[o + q] = w.kind === 'petals' || w.kind === 'birds' ? mix(rgb[o + q], c[q], Math.min(1, a * 1.3)) : rgb[o + q] + c[q] * a; } };
    for (let i = 0; i < n; i++) {
      const near = R() ** 3, x = R() * W, y = R() * H, s = H * (.0012 + .0045 * near);
      if (w.kind === 'rain') dab(x, y, H * (.012 + .03 * near), Math.max(.5, H * .0007), Math.PI / 2 + w.lean, C.low, .4);
      else if (w.kind === 'petals') dab(x, y, s * 1.7, s, R() * TAU, col, 1);
      else if (w.kind === 'birds') { if (i > 14) break; const a = R() * .5, q = H * .006 * (.6 + R()), bx = W * (.12 + .3 * R()), by = H * (.12 + .2 * R()); dab(bx - q, by, q * 1.3, q * .22, .5 + a, C.shade, 1); dab(bx + q, by, q * 1.3, q * .22, -.5 - a, C.shade, 1); }
      else { dab(x, y, s * .8, s * .8, 0, col, 1.5); dab(x, y, s * 3, s * 3, 0, col, .18); }
    }
  }

  // ------------------------------------------------------------ a feeling, with no thing in it
  function abstract(S, W, H) {
    const N = W * H, rgb = new Float32Array(N * 3), flow = new Float32Array(N), fine = new Float32Array(N), mask = new Uint8Array(N), asp = W / H, seed = S.seed % 9973;
    const C = Object.fromEntries(Object.entries(S.colours).map(([k, v]) => [k, lch(v)])), F = S.field, forms = S.forms.map(q => ({ ...q, col: lch(q.colour), alt: lch(q.other), ca: Math.cos(q.turn * RAD), sa: Math.sin(q.turn * RAD) }));
    // the field everything is pulled through: wells that turn or gather, waves, and drift
    const push = (x, y) => { let vx = F.drift[0], vy = F.drift[1]; for (const w of F.wells) { const dx = x - w[0], dy = y - w[1], r2 = dx * dx + dy * dy + .012, k = w[2] / r2 * .05, g = w[3] / r2 * .05; vx += -dy * k - dx * g; vy += dx * k - dy * g; } const a = (fbm(x * F.scale + seed, y * F.scale, 2, 3) - .5) * TAU * 1.6; vx += Math.cos(a) * F.unrest; vy += Math.sin(a) * F.unrest; return [vx, vy]; };
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      let X = (x + .5) / H, Y = (y + .5) / H; const v = push(X, Y), l = Math.hypot(v[0], v[1]) || 1; flow[y * W + x] = Math.atan2(v[1], v[0]);
      const k = F.warp / (1 + l * .4); const wx = X - v[0] / l * k * (.4 + fbm(X * 2 + seed, Y * 2, 5, 3)), wy = Y - v[1] / l * k * (.4 + fbm(X * 2, Y * 2 + seed, 6, 3));
      const g = fbm(X * 1.6 + seed, Y * 1.6, 1, 4); let c = mix3(C.top, C.low, smooth(.2, .8, Y * F.fall + g * (1 - F.fall))), det = .12;
      c = mix3(c, C.mid, smooth(.5, .75, fbm(wx * 2.2 + 7, wy * 2.2 + seed, 9, 5)) * .7);
      for (let i = 0; i < forms.length; i++) {
        const q = forms[i], px = (q.free ? X : wx) - q.x * asp, py = (q.free ? Y : wy) - q.y, u = (px * q.ca + py * q.sa) / q.w, w = (-px * q.sa + py * q.ca) / q.h, e = q.soft; let a = 0, t = 0;
        if (q.kind === 'disc') { const d = Math.hypot(u, w); a = smooth(1 + e, 1 - e, d); const st = d * q.n * 1.4 + .9 * fbm(u * 1.7 + seed, w * 1.7, i, 4) * q.n * .6, k = st - Math.floor(st); t = clamp(.5 + .42 * (u * -.6 + w * -.8) + .3 * (hash(Math.floor(st), i, 6) - .5) - .22 * smooth(.8, 1, k), 0, 1); }
        else if (q.kind === 'ring') { const d = Math.hypot(u, w), th = Math.atan2(w, u); a = smooth(.1 + e * .4, .02, Math.abs(d - .9) - .07 * noise(th * 1.5 + 9, seed + i)); t = .5 + .5 * Math.sin(th + i); }
        else if (q.kind === 'shard') { const m = Math.abs(w) + Math.abs(u) * (.75 + .5 * w); a = smooth(1 + e * .3, 1 - e * .3, m); t = u + w * .4 > 0 ? .85 : .2; t += .15 * noise(u * 3, w * 3); }
        else if (q.kind === 'silk') { const b = w - .35 * Math.sin(u * 2.2 + i * 2) - .22 * Math.sin(u * 4.7 + seed), s = 1 - .45 * Math.sin(u * 3 + i); a = smooth(s + e * .3, s - e * .3, Math.abs(b)) * smooth(1.15, .8, Math.abs(u)); const f = b * q.n + 1.7 * Math.sin(u * 2 + i) + .6 * Math.sin(u * 5.1); t = Math.pow(.5 + .5 * Math.sin(f * Math.PI), 1.5); }
        else if (q.kind === 'cells') { const k2 = cells(wx * q.n + seed, wy * q.n, i); a = smooth(1.1, .7, Math.hypot(u, w)) * smooth(.03, .09, k2[0]) * (k2[1] > .25 ? 1 : 0); t = k2[1]; }
        else if (q.kind === 'threads') { const f = (w * q.n + 1.5 * fbm(u * 1.5 + seed, w * 2, i, 3)); a = smooth(.4, .5, Math.abs(f - Math.floor(f) - .5)) * smooth(1.1, .7, Math.hypot(u, w)); t = hash(Math.floor(f), i, 3); }
        else if (q.kind === 'growth') { const k2 = 1 - Math.abs(2 * fbm(wx * q.n * .5 + seed, wy * q.n * .5, i, 5) - 1); a = smooth(.86, .97, k2) * smooth(1.1, .5, Math.hypot(u, w)); t = smooth(.9, 1, k2); }
        a = clamp(a, 0, 1) * q.strength; if (a < .004) continue;
        const tone = mix3(q.alt, q.col, clamp(t, 0, 1)); c = q.light ? add3(c, tone, a) : mix3(c, tone, a); det = Math.max(det, a * (1 - a) * 4 * .8, a * q.detail);
        if (a > .5) mask[y * W + x] = i + 1;
      }
      const o = (y * W + x) * 3; rgb[o] = c[0]; rgb[o + 1] = c[1]; rgb[o + 2] = c[2]; fine[y * W + x] = clamp(det, 0, 1);
    }
    weather(S, rgb, W, H, C, 1, asp, seed, mask);
    return finish({ W, H, rgb, mask, flow, fine, S, horizon: 1, sun: [.5, .5] });
  }

  // ------------------------------------------------------------ a real face, from a photograph
  // photo: { W, H, data: RGBA bytes }. scene.crop is [x, y, w, h] of the photo in 0..1, scene.faces the eyes and
  // mouth as [x, y, radius] in the crop, where the smallest brushes go. The likeness is the photo's: only its
  // light is graded towards the scene's colours, and what is behind the person may be painted anew.
  function portrait(P, S, W, H) {
    const N = W * H, rgb = new Float32Array(N * 3), flow = new Float32Array(N).fill(9), fine = new Float32Array(N), mask = new Uint8Array(N), [cx, cy, cw, ch] = S.crop, C = Object.fromEntries(Object.entries(S.colours).map(([k, v]) => [k, lch(v)]));
    const G = ['shade', 'mid', 'sun'].map(k => toLab(...C[k])), at = (x, y, q) => { x = clamp(x, 0, P.W - 1.001); y = clamp(y, 0, P.H - 1.001); const i = x | 0, j = y | 0, a = x - i, b = y - j, o = (j * P.W + i) * 4 + q, k = P.W * 4; return mix(mix(P.data[o], P.data[o + 4], a), mix(P.data[o + k], P.data[o + k + 4], a), b) / 255; };
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const X = (x + .5) / W, Y = (y + .5) / H, px = (cx + X * cw) * P.W - .5, py = (cy + Y * ch) * P.H - .5, l = toLab(lin(at(px, py, 0)), lin(at(px, py, 1)), lin(at(px, py, 2)));
      // light kept, contrast a little deeper, hue leaning to the scene: cool in shadow, warm in light
      let L = clamp(l[0] + S.grade.contrast * (l[0] - .55) * (1 - Math.abs(l[0] - .55)), 0.03, 1); const t = L, w = t < .5 ? mix3(G[0], G[1], t * 2) : mix3(G[1], G[2], t * 2 - 1), k = S.grade.tint;
      let a = l[1] * S.grade.colour * (1 - k * .5) + w[1] * k, b = l[2] * S.grade.colour * (1 - k * .5) + w[2] * k, f = 0;
      for (const q of S.faces) { const d = Math.hypot((X - q[0]) * W / H, Y - q[1]) / q[2]; f = Math.max(f, smooth(1.3, .5, d)); }
      const near = smooth(1.35, .75, Math.hypot((X - S.centre[0]) / S.centre[2], (Y - S.centre[1]) / S.centre[3])), v = S.grade.edge * (1 - near); L *= 1 - v * .55; a = mix(a, w[1], v * .7); b = mix(b, w[2], v * .7);
      const c = toRgb(L, a, b), o = (y * W + x) * 3; rgb[o] = c[0]; rgb[o + 1] = c[1]; rgb[o + 2] = c[2]; fine[y * W + x] = Math.max(f, near * .55); mask[y * W + x] = near > .5 ? 1 : 0;
    }
    return finish({ W, H, rgb, mask, flow, fine, S, horizon: 1, sun: [.5, .3], photo: true });
  }

  // bloom, tone, and OKLab; and extra care all round the edge of the subject
  function finish(K) {
    const { W, H, rgb, fine, mask } = K, N = W * H, lab = new Float32Array(N * 3), S = K.S;
    if (!K.photo) {
      const q = 4, w = Math.ceil(W / q), h = Math.ceil(H / q), b = new Float32Array(w * h * 3), n = new Float32Array(w * h);
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const o = (y * W + x) * 3, p = ((y / q | 0) * w + (x / q | 0)), m = Math.max(rgb[o], rgb[o + 1], rgb[o + 2]), k = clamp((m - .75) / Math.max(m, .01), 0, 1); n[p]++; for (let i = 0; i < 3; i++) b[p * 3 + i] += Math.min(3, rgb[o + i]) * k; }
      for (let i = 0; i < w * h; i++) for (let j = 0; j < 3; j++) b[i * 3 + j] /= n[i]; blur3(b, w, h, Math.max(1, Math.round(H / q * .022))); const wide = b.slice(); blur3(wide, w, h, Math.max(1, Math.round(H / q * .06)));
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const o = (y * W + x) * 3, fx = clamp(x / q - .5, 0, w - 1.01), fy = clamp(y / q - .5, 0, h - 1.01), i = fx | 0, j = fy | 0, a = fx - i, c = fy - j, p = (j * w + i) * 3, d = w * 3; for (let z = 0; z < 3; z++) { const B = v => mix(mix(v[p + z], v[p + 3 + z], a), mix(v[p + d + z], v[p + d + 3 + z], a), c); rgb[o + z] += B(b) * .5 + B(wide) * .45; } }
    }
    for (let i = 0; i < N; i++) { const o = i * 3; let c = [rgb[o], rgb[o + 1], rgb[o + 2]]; if (!K.photo) c = c.map(v => v < .6 ? v : .6 + .4 * (1 - Math.exp(-(v - .6) / .4))); const l = toLab(c[0], c[1], c[2]); lab[o] = l[0]; lab[o + 1] = l[1]; lab[o + 2] = l[2]; }
    if (K.S.kind === 'being') { const near = new Float32Array(N); for (let i = 0; i < N; i++) near[i] = mask[i] ? 1 : 0; blur3(near, W, H, Math.max(1, Math.round(H * .006)), 1); for (let i = 0; i < N; i++) if (near[i] > .01) fine[i] = Math.max(fine[i], .9); }
    K.lab = lab; delete K.rgb; return K;
  }
  function blur3(a, w, h, r, ch = 3) { // three box blurs, close to a soft lens
    const t = new Float32Array(a.length), pass = (s, d, n, m, st, ln) => { for (let l = 0; l < m; l++) for (let c = 0; c < ch; c++) { let o = l * ln * ch + c, sum = 0; const S2 = st * ch; for (let i = -r; i <= r; i++) sum += s[o + clamp(i, 0, n - 1) * S2]; for (let i = 0; i < n; i++) { d[o + i * S2] = sum / (2 * r + 1); sum += s[o + Math.min(n - 1, i + r + 1) * S2] - s[o + Math.max(0, i - r) * S2]; } } };
    for (let k = 0; k < 3; k++) { pass(a, t, w, h, 1, w); pass(t, a, h, w, w, 1); } return a;
  }

  // ------------------------------------------------------------ the hand
  // hand: { big, small, length, bristle, relief, loose, colour, cover, along, ground }
  function paint(K, hand, W, H, seed = 1) {
    const w = K.W, h = K.H, sx = w / W, R = rng(seed + 5), N = W * H, can = new Float32Array(N * 3), high = new Float32Array(N), g = toLab(...lch(hand.ground));
    for (let i = 0; i < N; i++) { const o = i * 3, t = (hash(i % W, i / W | 0, 3) - .5) * .02; can[o] = g[0] + t; can[o + 1] = g[1]; can[o + 2] = g[2]; }
    // which way the form runs, where the scene does not say
    const lum = new Float32Array(w * h); for (let i = 0; i < w * h; i++) lum[i] = K.lab[i * 3]; const E = new Float32Array(w * h * 3), edge = new Float32Array(w * h);
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x; let gx = 0, gy = 0; for (let c = 0; c < 3; c++) { const l = K.lab, k = c ? 1.6 : 1, a = (l[(i + 1) * 3 + c] - l[(i - 1) * 3 + c]) * k, b = (l[(i + w) * 3 + c] - l[(i - w) * 3 + c]) * k; if (Math.abs(a) + Math.abs(b) > Math.abs(gx) + Math.abs(gy)) { gx = a; gy = b; } } E[i * 3] = gx * gx; E[i * 3 + 1] = gx * gy; E[i * 3 + 2] = gy * gy; edge[i] = Math.hypot(gx, gy); }
    blur3(E, w, h, Math.max(1, Math.round(h * .004)));
    const abst = K.S.kind === 'abstract', dirAt = (x, y) => {
      const i = clamp(y | 0, 0, h - 1) * w + clamp(x | 0, 0, w - 1), a = E[i * 3], b = E[i * 3 + 1], c = E[i * 3 + 2], co = Math.sqrt((a - c) ** 2 + 4 * b * b), t = .5 * Math.atan2(2 * b, a - c) + Math.PI / 2;
      let q; if (K.flow[i] < 8) q = K.flow[i]; else { const X = x / w, Y = y / h; q = hand.along === 'round' ? Math.atan2(Y - K.sun[1], (X - K.sun[0]) * w / h) + Math.PI / 2 : hand.along === 'fall' ? Math.PI / 2 + (fbm(X * 3, Y * 3, 1, 2) - .5) : (fbm(X * 2.2 * w / h + seed % 97, Y * 2.2, 3, 3) - .5) * 3.2; }
      const k = smooth(.0002, .0025, co) * (abst ? .97 : K.flow[i] < 8 ? .6 : 1); if (k <= 0) return q; let vx = Math.cos(2 * q) * (1 - k) + Math.cos(2 * t) * k, vy = Math.sin(2 * q) * (1 - k) + Math.sin(2 * t) * k; return Math.atan2(vy, vx) / 2;
    };
    const unitR = H / 1000, sizes = []; for (let s = hand.big; s > hand.small * 1.05; s *= .5) sizes.push(s); sizes.push(hand.small); if (sizes.length > 6) sizes.length = 6;
    let strokes = 0; const cover = new Int32Array(N).fill(-1), px = [], py = [];
    sizes.forEach((size, li) => {
      const rad = size * unitR, ref = K.lab.slice(), br = Math.round(rad * sx * .38); if (br >= 1) blur3(ref, w, h, br); const step = Math.max(1.6, rad * (li === 0 ? .7 : .9)), spots = []; for (let y = step / 2; y < H; y += step) for (let x = step / 2; x < W; x += step) spots.push([x + (R() - .5) * step, y + (R() - .5) * step]);
      for (let i = spots.length - 1; i > 0; i--) { const j = R() * (i + 1) | 0, t = spots[i]; spots[i] = spots[j]; spots[j] = t; }
      const last = li === sizes.length - 1, fineR = rad / unitR;
      for (const [x0, y0] of spots) {
        if (x0 < 0 || y0 < 0 || x0 >= W || y0 >= H) continue; const i0 = (clamp(y0 * sx, 0, h - 1) | 0) * w + (clamp(x0 * sx, 0, w - 1) | 0), c0 = ref[i0 * 3], c1 = ref[i0 * 3 + 1], c2 = ref[i0 * 3 + 2], det = K.fine[i0];
        if (li > 0) { const o = ((y0 | 0) * W + (x0 | 0)) * 3, er = Math.abs(can[o] - c0) + 1.5 * Math.hypot(can[o + 1] - c1, can[o + 2] - c2), need = hand.loose * mix(1.7, .42, det) * (1 + li * .12) * (fineR < 6 && det < .3 && edge[i0] < .03 ? 2.2 : 1); if (er < need) continue; }
        // walk along the form, stop where the colour under the brush is no longer this one
        px.length = py.length = 0; let x = x0, y = y0, dx = 0, dy = 0; const most = Math.max(3, Math.round(hand.length * (.6 + .8 * R()) * (det > .6 && li > 1 ? .7 : 1))), st = Math.max(1, rad * .9); px.push(x); py.push(y);
        for (let k = 0; k < most; k++) { let a = dirAt(x * sx, y * sx), vx = Math.cos(a), vy = Math.sin(a); if (k === 0 ? R() < .5 : vx * dx + vy * dy < 0) { vx = -vx; vy = -vy; } if (k) { vx = vx * .6 + dx * .4; vy = vy * .6 + dy * .4; const l = Math.hypot(vx, vy) || 1; vx /= l; vy /= l; } x += vx * st; y += vy * st; if (x < -rad || y < -rad || x > W + rad || y > H + rad) break; const i = ((clamp(y * sx, 0, h - 1) | 0) * w + (clamp(x * sx, 0, w - 1) | 0)) * 3; if (k > 1 && Math.abs(ref[i] - c0) + 1.5 * Math.hypot(ref[i + 1] - c1, ref[i + 2] - c2) > .07 + hand.loose * .5) break; px.push(x); py.push(y); dx = vx; dy = vy; }
        if (px.length < 2) { px.push(x0 + Math.cos(dirAt(x0 * sx, y0 * sx)) * rad); py.push(y0 + Math.sin(dirAt(x0 * sx, y0 * sx)) * rad); }
        const j = hand.colour * (det > .8 ? .45 : 1), cl = c0 + (R() - .5) * .06 * j, ca = c1 + (R() - .5) * .035 * j, cb = c2 + (R() - .5) * .035 * j; stroke(px, py, rad * (.75 + .5 * R()), cl, ca, cb, strokes++, li);
      }
    });
    function stroke(X, Y, r, L, A, B, id, li) {
      const n = X.length - 1, sd = id * 13 % 7919, ends = []; let len = 0; for (let i = 0; i < n; i++) { ends.push(len); len += Math.hypot(X[i + 1] - X[i], Y[i + 1] - Y[i]); } const fine = r < 2.2, bn = Math.max(3, Math.min(26, r * 1.5)), tot = len + r;
      for (let i = 0; i < n; i++) {
        const ax = X[i], ay = Y[i], bx = X[i + 1] - ax, by = Y[i + 1] - ay, l = Math.hypot(bx, by) || 1, ux = bx / l, uy = by / l, y1 = Math.min(H - 1, Math.ceil(Math.max(ay, ay + by) + r)), x1 = Math.min(W - 1, Math.ceil(Math.max(ax, ax + bx) + r));
        for (let y = Math.max(0, Math.floor(Math.min(ay, ay + by) - r)); y <= y1; y++) for (let x = Math.max(0, Math.floor(Math.min(ax, ax + bx) - r)); x <= x1; x++) {
          const q = y * W + x; if (cover[q] === id) continue; const dx = x + .5 - ax, dy = y + .5 - ay; let t = dx * ux + dy * uy; if (t < -r || t > l + r) continue; const v = -dx * uy + dy * ux, over = t < 0 ? -t : t > l ? t - l : 0; if (over && (i > 0 && t < 0 || i < n - 1 && t > l) && over * over + v * v > r * r) continue;
          const s = (ends[i] + clamp(t, 0, l) - over * (t < 0 ? 1 : -1) + r * .5) / tot, taper = r * (s < .12 ? .72 + 2.3 * s : s > .7 ? 1 - (s - .7) * 1.1 : 1), e = Math.sqrt(v * v + over * over * .8); if (e > taper + .5) continue;
          let a = clamp(taper - e + .5, 0, 1), k = .5;
          if (!fine) { const b = (v / r * .5 + .5) * bn; k = noise(b, sd + s * 2.2, 4); a *= clamp((k - (s * s * .75 - .2) * hand.bristle) * 5 + (1 - hand.bristle) * 2, 0, 1); a *= clamp((.8 + .3 * noise(b * 1.3, sd + 7) - s) * 9, 0, 1) * clamp((s + .02 - .07 * noise(b * 1.3, sd + 3)) * 40, 0, 1); }
          a *= hand.cover; if (a < .02) continue; cover[q] = id; const o = q * 3, tint = (k - .5) * .085 * hand.bristle; can[o] = mix(can[o], L + tint, a); can[o + 1] = mix(can[o + 1], A, a); can[o + 2] = mix(can[o + 2], B, a);
          high[q] = mix(high[q], (fine ? .5 : .25 + k * .9 + .5 * smooth(.75, 1, e / taper)) * Math.min(1.4, .5 + r / 16), a);
        }
      }
    }
    // paint has thickness: light rakes over it from the upper left
    const out = new Uint8ClampedArray(N * 4);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const q = y * W + x, o = q * 3, rl = high[q] - high[Math.max(0, y - 1) * W + Math.max(0, x - 1)], wv = ((x % 4 < 2) === (y % 4 < 2) ? .004 : -.004) * hand.relief, L = can[o] + clamp(rl * .085, -.05, .06) * hand.relief + wv, c = toRgb(L, can[o + 1], can[o + 2]); for (let i = 0; i < 3; i++) out[q * 4 + i] = gam(Math.min(1, c[i])) * 255 + .5; out[q * 4 + 3] = 255; }
    return { W, H, data: out, strokes };
  }
  function plain(K) { const n = K.W * K.H, d = new Uint8ClampedArray(n * 4); for (let i = 0; i < n; i++) { const c = toRgb(K.lab[i * 3], K.lab[i * 3 + 1], K.lab[i * 3 + 2]); for (let j = 0; j < 3; j++) d[i * 4 + j] = gam(Math.min(1, c[j])) * 255 + .5; d[i * 4 + 3] = 255; } return { W: K.W, H: K.H, data: d }; }

  // ------------------------------------------------------------ the eye
  function look(K) {
    const { W, H, lab, mask } = K, N = W * H, gx = 6, gy = 8, grid = new Array(gx * gy).fill(0), cnt = new Array(gx * gy).fill(0), hue = new Array(8).fill(0); let sum = 0, sq = 0, chroma = 0, area = 0, touch = 0, edgeC = 0, edgeN = 0, mx = 0, my = 0, mw = 0; const Ls = new Float32Array(N), busy = new Float32Array(gx * gy);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x, o = i * 3, L = lab[o], c = Math.hypot(lab[o + 1], lab[o + 2]), g = Math.min(gy - 1, y * gy / H | 0) * gx + Math.min(gx - 1, x * gx / W | 0); Ls[i] = L; grid[g] += L; cnt[g]++; sum += L; sq += L * L; chroma += c; if (c > .02) hue[Math.floor(((Math.atan2(lab[o + 2], lab[o + 1]) / TAU + 1) % 1) * 8)] += c;
      if (x && y) { const e = Math.abs(L - lab[(i - 1) * 3]) + Math.abs(L - lab[(i - W) * 3]); busy[g] += e; }
      if (mask[i]) { area++; if (x < 2 || y < 2 || x > W - 3) touch++; }
      if (x > 1 && !!mask[i] !== !!mask[i - 1]) { const a = i > 2 ? i - 3 : 0, b = Math.min(N - 1, i + 2); edgeC += Math.abs(lab[a * 3] - lab[b * 3]) + .9 * Math.hypot(lab[a * 3 + 1] - lab[b * 3 + 1], lab[a * 3 + 2] - lab[b * 3 + 2]); edgeN++; }
    }
    const mean = sum / N, sorted = Ls.slice().sort(), hs = hue.reduce((a, b) => a + b, 0) || 1, cells2 = grid.map((g, i) => g / cnt[i]), b2 = Array.from(busy, (b, i) => b / cnt[i]), bt = b2.reduce((a, b) => a + b, 0) || 1; b2.forEach((b, i) => { mx += (i % gx + .5) / gx * b; my += ((i / gx | 0) + .5) / gy * b; mw += b; });
    const top = b2.slice().sort((a, b) => b - a).slice(0, 12).reduce((a, b) => a + b, 0) / bt, r3 = v => Math.round(v * 1000) / 1000;
    return { grid: cells2.map(r3), hues: hue.map(h => r3(h / hs)), light: r3(mean), spread: r3(sorted[N * .95 | 0] - sorted[N * .05 | 0]), chroma: r3(chroma / N), area: r3(area / N), cut: r3(touch / (W + 2 * H)), clear: r3(edgeN ? edgeC / edgeN : 0), focus: r3(top), at_x: r3(mx / mw), at_y: r3(my / mw), busy: r3(bt / b2.length) };
  }
  const api = { sketch, portrait, paint, plain, look, rng, noise, fbm };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.KosikaImagine = api;
})(typeof self !== 'undefined' ? self : globalThis);
