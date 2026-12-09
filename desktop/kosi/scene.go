package kosi

// The scene: Kosika's points, turned, breathed and seen from a camera. All
// plain arithmetic, no drawing, so it can be tested anywhere. The window
// paints what this returns.

import (
	"math"
	"sort"
)

type vec3 [3]float64

func toVec(p []float64) vec3 { return vec3{p[0], p[1], p[2]} }

func lerp(a, b, t float64) float64 { return a + (b-a)*t }

func lerpVec(a, b vec3, t float64) vec3 {
	return vec3{lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)}
}

// ease is smooth start and stop for t in 0..1.
func ease(t float64) float64 {
	if t <= 0 {
		return 0
	}
	if t >= 1 {
		return 1
	}
	return t * t * (3 - 2*t)
}

// view is everything that moves Kosi from one frame to the next.
type view struct {
	Time     float64 // seconds since the window opened
	From, To int     // shape indexes; the body melts From -> To
	Morph    float64 // 0..1 progress of that melt
	Zoom     float64 // 0 = whole orb, 1 = dived up to the membrane
	Thinking float64 // 0..1, amber while Kosi works on an ask
	W, H     float64 // window size in pixels
	CenterY  float64 // where the orb's centre sits, as a share of H
	Scale    float64 // the orb's size, 1 = full; 0 counts as 1
	Ship     float64 // 0..1, Kosi flying as a ship
	Travel   float64 // how far the ship has flown, turns the sky
	FullW    float64 // the whole window's width, for the sky; 0 = W
}

func (v view) size() float64 {
	if v.Scale <= 0 {
		return 1
	}
	return v.Scale
}

type point2 struct{ X, Y float64 }

// face is one cell wall as the window draws it.
type face struct {
	Pts   []point2
	Depth float64 // larger is nearer
	Front bool    // facing the camera
	Shade float64 // 0..1, light on the wall
	Fire  float64 // 0..1, how much this cell glows amber now
	Fade  float64 // 0..1, cells right at the camera fade out in a dive
	Node  point2  // the cell's centre
}

type line2 struct {
	A, B  point2
	Depth float64
}

type frame struct {
	Faces   []face
	Nucleus []line2
	Radius  float64 // the orb's size on screen, for the glow behind it
	Center  point2
	Inside  float64 // 0..1, how far the camera is inside the membrane
	Core    float64 // the nucleus' size on screen
}

// light is the direction the light comes from (the same as kosi_forms).
var light = vec3{-0.4969, 0.795, 0.3478}

func (v view) camera() float64 {
	// 3.4 shows the whole orb; a dive brings the camera to just outside it
	// (zoom 1); past 1 the camera goes through the membrane, to 0.98 from
	// the centre at zoom 1.6, looking at the nucleus.
	if v.Zoom > 1 {
		return lerp(1.32, 0.98, ease((v.Zoom-1)/0.6))
	}
	return lerp(3.4, 1.32, ease(v.Zoom))
}

// turn spins the body around y, tilts it a little and lets it breathe.
func (v view) turn(p vec3) vec3 {
	yaw := v.Time * (0.22 + 0.5*v.Thinking)
	pitch := 0.32 + 0.06*math.Sin(v.Time*0.3)
	breathe := 1 + 0.018*math.Sin(v.Time*1.6) + 0.01*v.Thinking*math.Sin(v.Time*7)
	cy, sy := math.Cos(yaw), math.Sin(yaw)
	x := p[0]*cy + p[2]*sy
	z := -p[0]*sy + p[2]*cy
	cp, sp := math.Cos(pitch), math.Sin(pitch)
	y := p[1]*cp - z*sp
	z = p[1]*sp + z*cp
	return vec3{x * breathe, y * breathe, z * breathe}
}

// project puts a turned point on the screen. ok is false behind the camera.
func (v view) project(p vec3) (point2, bool) {
	d := v.camera() - p[2]
	if d < 0.05 {
		return point2{}, false
	}
	scale := math.Min(v.W, v.H) * 0.27 * v.size() * 3.4 / d
	cy := v.H * v.CenterY
	return point2{v.W/2 + p[0]*scale, cy - p[1]*scale}, true
}

// fire is how much a cell glows at time t: rare sparks when idle, a fast
// wave while thinking. seed is the cell's own number from Kosika.
func fire(seed, t, thinking float64) float64 {
	speed := 0.9 + 3.5*thinking
	s := math.Sin(t*speed + seed*41.3)
	if s < 0 {
		return 0
	}
	sharp := 40 - 34*thinking
	return math.Pow(s, sharp)
}

// build works out one frame.
func build(b *body, v view) frame {
	var f frame
	if b == nil || len(b.Shapes) == 0 {
		return f
	}
	from := b.Shapes[clampIndex(v.From, len(b.Shapes))]
	to := b.Shapes[clampIndex(v.To, len(b.Shapes))]
	m := ease(v.Morph)
	f.Center = point2{v.W / 2, v.H * v.CenterY}
	f.Radius = math.Min(v.W, v.H) * 0.27 * v.size() * 3.4 / v.camera()
	cam := v.camera()
	f.Inside = math.Max(0, math.Min(1, (1.25-cam)/0.25))
	for i := range from.Cells {
		a, c := from.Cells[i], to.Cells[i]
		centre := v.turn(lerpVec(toVec(a.C), toVec(c.C), m))
		var pts []point2
		ok := true
		for k := range a.Ring {
			// pull each wall point a little toward the centre so the
			// membrane shows between cells
			w := lerpVec(toVec(a.Ring[k]), toVec(c.Ring[k]), m)
			w = v.turn(w)
			w = lerpVec(centre, w, 0.9)
			p, in := v.project(w)
			if !in {
				ok = false
				break
			}
			pts = append(pts, p)
		}
		if !ok {
			continue
		}
		node, _ := v.project(centre)
		n := norm(centre)
		// facing the camera: the wall's outward direction points at it
		toCam := norm(vec3{-centre[0], -centre[1], cam - centre[2]})
		front := dot3(n, toCam) > 0
		seed := 0.0
		if i < len(b.Seeds) {
			seed = b.Seeds[i]
		} else {
			seed = float64(i) * 0.618
		}
		shade := 0.35 + 0.65*math.Max(0, dot3(n, norm(light)))
		fade := 1.0
		if dist := cam - centre[2]; dist < 0.75 {
			fade = math.Max(0, (dist-0.3)/0.45)
		}
		f.Faces = append(f.Faces, face{Pts: pts, Depth: centre[2], Front: front, Shade: shade, Fire: fire(seed, v.Time, v.Thinking), Fade: fade, Node: node})
	}
	sort.SliceStable(f.Faces, func(i, j int) bool { return f.Faces[i].Depth < f.Faces[j].Depth })
	// the nucleus: a small geodesic ball inside, turning the other way
	inner := v
	inner.Time = -v.Time * 0.7
	// from inside, the nucleus draws back so the thoughts fit around it
	nuc := lerp(0.34, 0.12, f.Inside)
	f.Core = f.Radius * nuc
	for _, e := range b.NucEdges {
		p := v.turn(inner.turn(scaleVec(toVec(b.NucVerts[int(e[0])]), nuc)))
		q := v.turn(inner.turn(scaleVec(toVec(b.NucVerts[int(e[1])]), nuc)))
		pa, ok1 := v.project(p)
		pb, ok2 := v.project(q)
		if ok1 && ok2 {
			f.Nucleus = append(f.Nucleus, line2{pa, pb, (p[2] + q[2]) / 2})
		}
	}
	return f
}

func clampIndex(i, n int) int {
	if i < 0 {
		return 0
	}
	if i >= n {
		return n - 1
	}
	return i
}

func dot3(a, b vec3) float64 { return a[0]*b[0] + a[1]*b[1] + a[2]*b[2] }

func scaleVec(a vec3, s float64) vec3 { return vec3{a[0] * s, a[1] * s, a[2] * s} }

func norm(a vec3) vec3 {
	l := math.Sqrt(dot3(a, a))
	if l == 0 {
		return a
	}
	return scaleVec(a, 1/l)
}
