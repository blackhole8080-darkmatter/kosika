package kosi

// The engine on screen: Kosika's rings, turned, pulled apart and lit.

import (
	"image"
	"image/color"
	"math"

	"gioui.org/f32"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

// nexusView is everything that moves the engine from one frame to the next.
type nexusView struct {
	Time       float64
	Yaw, Pitch float64 // added by dragging
	Spread     float64 // 0 closed up, 1 pulled apart
	Think      float64 // 0..1 while Nexus works
	CX, CY     float64 // where the core sits
	Size       float64 // pixels for a length of 1
	Turned     float64 // how far the rings have gone, in seconds of their own speed
	Spun       float64 // and the core
	Coming     float64 // 1 before Nexus is up, 0 once it is
}

const nexusCam = 5.2 // how far the camera is from the core

// turn takes a point of the engine (its axis is z) to where the camera sees
// it: seen from the side, the axis rising to the right.
func (v nexusView) turn(p vec3) vec3 {
	yaw := 1.13 + 0.05*math.Sin(v.Time*0.21) + v.Yaw
	pitch := 0.16 + 0.03*math.Sin(v.Time*0.27) + v.Pitch
	const roll = 0.46
	cy, sy := math.Cos(yaw), math.Sin(yaw)
	x, z := p[0]*cy+p[2]*sy, -p[0]*sy+p[2]*cy
	cp, sp := math.Cos(pitch), math.Sin(pitch)
	y, z := p[1]*cp-z*sp, p[1]*sp+z*cp
	cr, sr := math.Cos(roll), math.Sin(roll)
	return vec3{x*cr - y*sr, x*sr + y*cr, z}
}

func (v nexusView) project(p vec3) (point2, float64) {
	q := v.turn(p)
	k := v.Size * nexusCam / math.Max(0.5, nexusCam-q[2])
	return point2{v.CX + q[0]*k, v.CY - q[1]*k}, q[2]
}

// along is where a ring sits on the axis: the rings close up on the core at
// rest and move apart when you pull, or while Nexus works.
func (v nexusView) along(ring []float64) float64 {
	return ring[0] * (0.86 + 0.5*ease(v.Spread) + 0.12*v.Think)
}

// built is how much of a ring is there while Nexus comes up: the rings near
// the core first.
func (v nexusView) built(ring []float64) float64 {
	from := 0.15 + 0.13*math.Min(3, math.Abs(ring[0]))
	return stage(1-v.Coming, from, from+0.4)
}

// place puts a point of a ring's own plane on the screen.
func (v nexusView) place(ring []float64, x, y float64) (point2, float64) {
	b := v.built(ring)
	a := (ring[2]*v.Turned + 90*(1-b)) * math.Pi / 180
	c, s := b*math.Cos(a), b*math.Sin(a)
	return v.project(vec3{x*c - y*s, x*s + y*c, v.along(ring) * (2 - b)})
}

// rim is a ring's outline on screen, for the pointer and the names.
func (v nexusView) rim(ring []float64) []point2 {
	out := make([]point2, 0, 48)
	for k := 0; k < 48; k++ {
		a := float64(k) / 48 * 2 * math.Pi
		p, _ := v.project(vec3{ring[1] * math.Cos(a), ring[1] * math.Sin(a), v.along(ring)})
		out = append(out, p)
	}
	return out
}

// fit sizes the engine to the stage and centres it there, however it is
// turned or pulled apart. Size 0 means there is no room to draw it.
func (v nexusView) fit(b *nexusBody, x0, y0, x1, y1 float64) nexusView {
	v.CX, v.CY, v.Size, v.Coming = 0, 0, 1, 0
	loX, loY, hiX, hiY := -0.4, -0.4, 0.4, 0.4 // the core
	for _, r := range b.Rings {
		wide := []float64{r[0], r[1] * 1.1, r[2], r[3]} // its marks stand outside the rim
		for _, p := range v.rim(wide) {
			loX, hiX = math.Min(loX, p.X), math.Max(hiX, p.X)
			loY, hiY = math.Min(loY, p.Y), math.Max(hiY, p.Y)
		}
	}
	v.Size = math.Max(0, math.Min((x1-x0)/(hiX-loX), (y1-y0)/(hiY-loY)))
	v.CX = (x0+x1)/2 - v.Size*(loX+hiX)/2
	v.CY = (y0+y1)/2 - v.Size*(loY+hiY)/2
	return v
}

// ringAt is the ring whose rim is nearest to (x, y), within reach pixels,
// or -1.
func ringAt(rims [][]point2, x, y, reach float64) int {
	best, at := reach, -1
	for i, rim := range rims {
		for k := range rim {
			if d := segmentFar(rim[k], rim[(k+1)%len(rim)], x, y); d < best {
				best, at = d, i
			}
		}
	}
	return at
}

func segmentFar(a, b point2, x, y float64) float64 {
	dx, dy := b.X-a.X, b.Y-a.Y
	l := dx*dx + dy*dy
	t := 0.0
	if l > 0 {
		t = math.Max(0, math.Min(1, ((x-a.X)*dx+(y-a.Y)*dy)/l))
	}
	return math.Hypot(x-a.X-t*dx, y-a.Y-t*dy)
}

// pen gathers many short strokes and draws them as one path, so the GPU gets
// one shape for each ring instead of one for each mark.
type pen [][2]point2

func (n *pen) line(a, b point2) { *n = append(*n, [2]point2{a, b}) }

func (n pen) draw(ops *op.Ops, wide float64, c color.NRGBA) {
	if len(n) == 0 || c.A == 0 {
		return
	}
	var p clip.Path
	p.Begin(ops)
	for _, l := range n {
		ribbon(&p, l[:], wide)
	}
	paint.FillShape(ops, c, clip.Outline{Path: p.End()}.Op())
}

// ribbon adds a line to p as a flat band. Gio's own strokes round every end
// and joint, which costs several times as much and cannot be seen on lines
// this thin.
func ribbon(p *clip.Path, line []point2, wide float64) {
	if len(line) < 2 {
		return
	}
	side := make([]point2, len(line)) // from the line to its left edge
	for i := range line {
		a, b := line[max(0, i-1)], line[min(len(line)-1, i+1)]
		if i == len(line)-1 && line[0] == line[i] {
			b = line[1] // a closed line has no ends
		}
		if i == 0 && line[0] == line[len(line)-1] {
			a = line[len(line)-2]
		}
		dx, dy := b.X-a.X, b.Y-a.Y
		if l := math.Hypot(dx, dy); l > 0 {
			side[i] = point2{-dy / l * wide / 2, dx / l * wide / 2}
		}
	}
	// one four-sided piece for each part, all wound the same way, so a line
	// that crosses itself stays filled
	for i := 1; i < len(line); i++ {
		a, b, s, e := line[i-1], line[i], side[i-1], side[i]
		p.MoveTo(f32.Pt(float32(a.X+s.X), float32(a.Y+s.Y)))
		p.LineTo(f32.Pt(float32(b.X+e.X), float32(b.Y+e.Y)))
		p.LineTo(f32.Pt(float32(b.X-e.X), float32(b.Y-e.Y)))
		p.LineTo(f32.Pt(float32(a.X-s.X), float32(a.Y-s.Y)))
		p.Close()
	}
}

// thinLine strokes one line as a ribbon.
func thinLine(ops *op.Ops, line []point2, wide float64, c color.NRGBA) {
	if len(line) < 2 || c.A == 0 {
		return
	}
	var p clip.Path
	p.Begin(ops)
	ribbon(&p, line, wide)
	paint.FillShape(ops, c, clip.Outline{Path: p.End()}.Op())
}

// sheet gathers lines by colour and draws each colour as one shape. The GPU
// pays for a shape's whole box however thin its lines are, so fifteen rings
// drawn one by one cost far more than their lines do together.
type sheet struct {
	order []color.NRGBA
	lines map[color.NRGBA][]wideLine
}

type wideLine struct {
	pts  []point2
	wide float64
}

func (s *sheet) add(line []point2, wide float64, c color.NRGBA) {
	step := 20 // strengths closer than the eye can tell apart share a shape
	if c.A < 60 {
		step = 5
	}
	c.A = uint8(min(255, (int(c.A)+step/2)/step*step))
	if c.A == 0 || len(line) < 2 {
		return
	}
	if s.lines == nil {
		s.lines = map[color.NRGBA][]wideLine{}
	}
	if _, seen := s.lines[c]; !seen {
		s.order = append(s.order, c)
	}
	s.lines[c] = append(s.lines[c], wideLine{line, wide})
}

func (s *sheet) draw(ops *op.Ops) {
	for _, c := range s.order {
		var p clip.Path
		p.Begin(ops)
		for _, l := range s.lines[c] {
			ribbon(&p, l.pts, l.wide)
		}
		paint.FillShape(ops, c, clip.Outline{Path: p.End()}.Op())
	}
}

// squares fills small squares at the points, as one shape.
func squares(ops *op.Ops, pts []point2, r float64, c color.NRGBA) {
	if len(pts) == 0 || c.A == 0 {
		return
	}
	var p clip.Path
	p.Begin(ops)
	for _, q := range pts {
		x, y, s := float32(q.X), float32(q.Y), float32(r)
		p.MoveTo(f32.Pt(x-s, y-s))
		p.LineTo(f32.Pt(x+s, y-s))
		p.LineTo(f32.Pt(x+s, y+s))
		p.LineTo(f32.Pt(x-s, y+s))
		p.Close()
	}
	paint.FillShape(ops, c, clip.Outline{Path: p.End()}.Op())
}

// paintNexus draws the engine and gives back each ring's rim. Rings behind
// the core are drawn first.
func paintNexus(ops *op.Ops, b *nexusBody, v nexusView, lit []float64, px float64) [][]point2 {
	rims := make([][]point2, len(b.Rings))
	depth := make([]float64, len(b.Rings))
	for i, r := range b.Rings {
		rims[i] = v.rim(r)
		_, depth[i] = v.project(vec3{0, 0, v.along(r)})
	}
	for _, front := range []bool{false, true} {
		if front {
			paintCore(ops, b, v, px)
		}
		var glows, lines sheet
		for i := range b.Rings {
			if (depth[i] > 0) == front {
				paintRing(&glows, &lines, b, v, i, math.Min(1, lit[i]+pulse(b.Rings[i][0], v.Turned)), depth[i], px)
			}
		}
		glows.draw(ops)
		lines.draw(ops)
	}
	return rims
}

func paintRing(glows, lines *sheet, b *nexusBody, v nexusView, i int, lit, depth, px float64) {
	ring := b.Rings[i]
	near := math.Max(0, math.Min(1, 0.62+0.26*depth)) // far rings are dimmer
	// the colour goes in steps too small to see, so rings can share a shape
	tone := func(x float64) float64 { return math.Round(x*8) / 8 }
	base := mix(mix(goldDeep, gold, 0.45+0.55*tone(near)), goldPale, 0.25*tone(near)+tone(lit))
	power := math.Min(1, 0.44+0.42*near+0.6*lit)
	if ring[1] > 0.75 {
		power = math.Min(1, power+0.2) // the broad wheels carry the shape
	}
	if power *= v.built(ring); power < 0.01 {
		return
	}
	at := func(x, y float64) point2 { p, _ := v.place(ring, x, y); return p }
	// the half of a ring turned away from the camera is fainter than the
	// half in front, which is what makes a flat line look round
	near2 := func(z float64) bool { return z >= depth }
	for _, l := range b.Lines {
		if int(l[0]) != i {
			continue
		}
		var runs [2][][]point2 // away, facing
		n := (len(l) - 4) / 2
		last := -1
		var before point2
		for k := 0; k < n+int(l[3]); k++ {
			at := 4 + 2*(k%n)
			p, z := v.place(ring, l[at], l[at+1])
			side := 0
			if near2(z) {
				side = 1
			}
			if side != last {
				run := []point2{}
				if last >= 0 {
					run = append(run, before)
				}
				runs[side] = append(runs[side], run)
				last = side
			}
			at = len(runs[side]) - 1
			runs[side][at] = append(runs[side][at], p)
			before = p
		}
		for side, dim := range [2]float64{0.4, 1} {
			for _, run := range runs[side] {
				lines.add(run, l[2]*px, fade(base, l[1]*power*dim))
				if l[1] > 0.65 && (side == 1 || lit > 0.03) {
					glows.add(run, 8*px, fade(gold, (0.05+0.16*lit)*power))
				}
			}
		}
	}
	for _, k := range b.Ticks {
		if int(k[0]) != i {
			continue
		}
		wide, much := px, 0.4
		if k[1] > 0.6 {
			wide, much = 1.2*px, 0.75
		}
		lines.add([]point2{at(k[2], k[3]), at(k[4], k[5])}, wide, fade(base, much*power))
	}
	for _, d := range b.Dots {
		if int(d[0]) != i {
			continue
		}
		p, r, much := at(d[2], d[3]), 0.7*px, 0.45
		if d[1] > 0.6 {
			r, much = 0.9*px, 0.9
		}
		lines.add([]point2{{p.X - r, p.Y}, {p.X + r, p.Y}}, 2*r, fade(base, much*power))
	}
}

var emberImg *image.NRGBA

// paintCore draws the burning core: its light, its links, then its points.
func paintCore(ops *op.Ops, b *nexusBody, v nexusView, px float64) {
	if emberImg == nil {
		emberImg = glowPicture(color.NRGBA{R: 255, G: 128, B: 44}, 150)
	}
	beat := 1 + 0.03*math.Sin(v.Time*1.7) + 0.07*v.Think*math.Sin(v.Time*8)
	up := stage(1-v.Coming, 0.05, 0.4)
	r := 0.36 * beat * (1 + 0.12*v.Think) * up
	paintPicture(ops, emberImg, v.CX, v.CY, r*v.Size*(2.1+0.8*v.Think))
	spin := v.Spun
	c, s := math.Cos(spin), math.Sin(spin)
	pts, deep := make([]point2, len(b.Core)), make([]float64, len(b.Core))
	for i, p := range b.Core {
		x, z := p[0]*c+p[2]*s, -p[0]*s+p[2]*c
		pts[i], deep[i] = v.project(vec3{x * r, p[1] * r, z * r})
	}
	var hot, far pen
	for _, l := range b.Links {
		i, j := int(l[0]), int(l[1])
		if deep[i]+deep[j] > 0 {
			hot.line(pts[i], pts[j])
		} else {
			far.line(pts[i], pts[j])
		}
	}
	far.draw(ops, 0.9*px, fade(amber, 0.34))
	hot.draw(ops, 1.1*px, fade(amber, 0.85))
	var sparks []point2
	for i, p := range b.Core {
		if deep[i] > 0 && p[3] > 0.55 {
			sparks = append(sparks, pts[i])
		}
	}
	squares(ops, sparks, 1.2*px, color.NRGBA{R: 255, G: 226, B: 190, A: 235})
}

// paintPicture draws a glow centred on (cx, cy), reach pixels to its edge.
func paintPicture(ops *op.Ops, img *image.NRGBA, cx, cy, reach float64) {
	defer op.Offset(image.Pt(int(cx-reach), int(cy-reach))).Push(ops).Pop()
	k := float32(2*reach) / float32(img.Bounds().Dx())
	defer op.Affine(f32.Affine2D{}.Scale(f32.Point{}, f32.Pt(k, k))).Push(ops).Pop()
	defer clip.Rect(img.Bounds()).Push(ops).Pop()
	paint.NewImageOp(img).Add(ops)
	paint.PaintOp{}.Add(ops)
}
