package kosi

// Nexus's light: the white line around the window and its panels, with a
// light running along it, and the hologram the engine stands in. All of it is
// drawn from the clock, so a frame looks the same however it was reached.

import (
	"image"
	"image/color"
	"math"

	"gioui.org/f32"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

// whiteLight is the colour of every border Nexus draws.
var whiteLight = color.NRGBA{R: 240, G: 249, B: 255, A: 255}

// dialDeep is the third arc of the dial, dark enough to tell from the others.
var dialDeep = color.NRGBA{R: 64, G: 140, B: 214, A: 255}

// bootTime is how many seconds Nexus takes to come up.
const bootTime = 2.2

// share keeps a number within 0..1.
func share(x float64) float64 { return math.Max(0, math.Min(1, x)) }

// stage gives the part of 0..1 between two moments of coming up.
func stage(boot, from, to float64) float64 { return ease(share((boot - from) / (to - from))) }

// lightPath is a rectangle with its top right and bottom left corners cut, as a
// closed line starting at the bottom left cut, clockwise.
func lightPath(r image.Rectangle, cut float64) []point2 {
	x0, y0, x1, y1 := float64(r.Min.X), float64(r.Min.Y), float64(r.Max.X), float64(r.Max.Y)
	cut = math.Min(cut, math.Min(x1-x0, y1-y0)/2)
	return []point2{{x0, y1 - cut}, {x0, y0}, {x1 - cut, y0}, {x1, y0 + cut}, {x1, y1}, {x0 + cut, y1}, {x0, y1 - cut}}
}

// piece is the part of a line between two shares of its length. The line is
// closed, so a piece may run over its end.
func piece(line []point2, from, to float64) []point2 {
	total := 0.0
	for i := 1; i < len(line); i++ {
		total += math.Hypot(line[i].X-line[i-1].X, line[i].Y-line[i-1].Y)
	}
	if total == 0 || to <= from {
		return nil
	}
	turn := math.Floor(from)
	a, b := (from-turn)*total, (math.Min(to, from+1)-turn)*total
	var out []point2
	for lap := 0.0; lap < 2; lap++ {
		at := lap * total
		for i := 1; i < len(line); i++ {
			p, q := line[i-1], line[i]
			l := math.Hypot(q.X-p.X, q.Y-p.Y)
			s, e := math.Max(a, at), math.Min(b, at+l)
			if l > 0 && s < e {
				put := func(d float64) {
					k := (d - at) / l
					out = append(out, point2{p.X + (q.X-p.X)*k, p.Y + (q.Y-p.Y)*k})
				}
				if len(out) == 0 {
					put(s)
				}
				put(e)
			}
			at += l
		}
	}
	return out
}

// strokeLight strokes a line whose long parts are level or upright. The GPU
// works through a stroke's whole box, which for the window's border is the
// whole window, so those parts are drawn as plain bars and only the rest as
// strokes, each in its own small box.
func strokeLight(ops *op.Ops, line []point2, wide float64, c color.NRGBA) {
	if c.A == 0 {
		return
	}
	level := func(i int) bool { return i > 0 && i < len(line) && math.Abs(line[i].Y-line[i-1].Y) < 0.01 }
	upright := func(i int) bool { return i > 0 && i < len(line) && math.Abs(line[i].X-line[i-1].X) < 0.01 }
	straight := 0
	for i := 1; i < len(line); i++ {
		if level(i) || upright(i) {
			straight++
		}
	}
	if straight == 0 { // a ring: one stroke, so its joints don't show
		strokeOpen(ops, line, float32(wide), c)
		return
	}
	thick := max(1, int(math.Round(wide)))
	for i := 1; i < len(line); i++ {
		p, q := line[i-1], line[i]
		switch {
		case level(i):
			x0, x1 := math.Min(p.X, q.X), math.Max(p.X, q.X)
			if before := upright(i - 1); before { // fill the square corner
				if p.X < q.X {
					x0 -= wide / 2
				} else {
					x1 += wide / 2
				}
			}
			if after := upright(i + 1); after {
				if p.X < q.X {
					x1 += wide / 2
				} else {
					x0 -= wide / 2
				}
			}
			y := int(math.Round(p.Y - float64(thick)/2))
			paint.FillShape(ops, c, clip.Rect(image.Rect(int(math.Round(x0)), y, int(math.Round(x1)), y+thick)).Op())
		case upright(i):
			x := int(math.Round(p.X - float64(thick)/2))
			paint.FillShape(ops, c, clip.Rect(image.Rect(x, int(math.Round(math.Min(p.Y, q.Y))), x+thick, int(math.Round(math.Max(p.Y, q.Y))))).Op())
		default:
			strokeOpen(ops, []point2{p, q}, float32(wide), c)
		}
	}
}

// lightLine draws a line as light: a bright thread in its own glow.
func lightLine(ops *op.Ops, line []point2, px, power float64, c color.NRGBA) {
	if power <= 0.01 {
		return
	}
	strokeLight(ops, line, 13*px, fade(c, 0.008*power))
	strokeLight(ops, line, 7*px, fade(c, 0.018*power))
	strokeLight(ops, line, 3.4*px, fade(c, 0.05*power))
	strokeLight(ops, line, 1.2*px, fade(c, 0.92*power))
}

// lightBorder is a panel's border: white light all the way round, drawn from
// the bottom left as drawn goes 0..1, with lights running along it. laps is
// how many times one has gone round.
func lightBorder(ops *op.Ops, r image.Rectangle, cut, px, power, drawn, laps float64, lights int, c color.NRGBA) {
	line := lightPath(r, cut)
	if drawn < 1 {
		lightLine(ops, piece(line, 0, drawn/2), px, power, c)
		lightLine(ops, piece(line, 1-drawn/2, 1), px, power, c)
		return
	}
	lightLine(ops, line, px, 0.7*power, c)
	for i := 0; i < lights; i++ {
		head := laps + float64(i)/float64(lights)
		head += 2 - math.Floor(head) // keep it above its tail
		for k, long := range []float64{0.10, 0.055, 0.02} {
			tail := piece(line, head-long, head)
			strokeLight(ops, tail, (9-2.6*float64(k))*px, fade(c, (0.02+0.03*float64(k))*power))
			strokeLight(ops, tail, 1.7*px, fade(c, 0.5*power))
		}
	}
}

// windowLight is the border of the whole window, drawn last.
func (w *Window) windowLight(gtx layout.Context, size image.Point, t float64, dp func(float64) int) {
	m := dp(8)
	r := image.Rect(m, m, size.X-m, size.Y-m)
	c := mix(whiteLight, amber, 0.35*w.think)
	lightBorder(gtx.Ops, r, float64(dp(24)), float64(gtx.Metric.PxPerDp), 1, stage(w.nx.boot(t), 0, 0.6), w.nx.turned/19, 2, c)
}

// tick moves everything that turns. The speeds are added up frame by frame,
// so working faster never makes a ring jump.
func (n *nexusFace) tick(t, dt, think float64) {
	if !n.came {
		n.came, n.upAt = true, t
	}
	if n.engine == nil {
		n.upAt = t // it comes up once there is an engine to show
	}
	n.turned += dt * (1 + 2.2*think)
	n.spun += dt * (0.25 + 1.6*think)
}

// boot is how far Nexus has come up, 0..1.
func (n *nexusFace) boot(t float64) float64 { return share((t - n.upAt) / bootTime) }

// paintProjector draws what the engine stands in: a ring of light on the
// floor and the beam rising from it. (cx, y) is the middle of the ring.
func paintProjector(ops *op.Ops, cx, y, wide, top, turned, up, think, px float64) {
	if up <= 0.01 || wide < 20*px {
		return
	}
	flat := 0.115
	wide *= up
	// the beam, brightest at the floor; eight of them, one inside the other,
	// so its sides have no edge
	for k := 0; k < 8; k++ {
		foot, head := wide*(0.62-0.07*float64(k)), wide*(1.3-0.15*float64(k))
		func() {
			var p clip.Path
			p.Begin(ops)
			p.MoveTo(f32.Pt(float32(cx-foot), float32(y)))
			p.LineTo(f32.Pt(float32(cx-head), float32(top)))
			p.LineTo(f32.Pt(float32(cx+head), float32(top)))
			p.LineTo(f32.Pt(float32(cx+foot), float32(y)))
			p.Close()
			defer clip.Outline{Path: p.End()}.Op().Push(ops).Pop()
			paint.LinearGradientOp{Stop1: f32.Pt(0, float32(y)), Color1: fade(gold, (0.01+0.006*think)*up),
				Stop2: f32.Pt(0, float32(y-(y-top)*0.8)), Color2: fade(gold, 0)}.Add(ops)
			paint.PaintOp{}.Add(ops)
		}()
	}
	ring := func(r, from, to float64) []point2 {
		n := int(math.Max(6, 64*(to-from)))
		out := make([]point2, n+1)
		for i := range out {
			a := (from + (to-from)*float64(i)/float64(n)) * 2 * math.Pi
			out[i] = point2{cx + r*wide*math.Cos(a), y + r*wide*flat*math.Sin(a)}
		}
		return out
	}
	lightLine(ops, ring(0.62, 0, 1), px, 0.75*up, whiteLight)
	strokeOpen(ops, ring(0.8, 0, 1), float32(px), fade(gold, 0.35*up))
	strokeOpen(ops, ring(1, 0, 1), float32(px), fade(gold, 0.2*up))
	for i := 0; i < 3; i++ { // three arcs turning on the floor
		a := turned*0.05 + float64(i)/3
		strokeOpen(ops, ring(0.9, a, a+0.13), float32(2.6*px), fade(goldPale, 0.6*up))
	}
	// a ripple leaving the ring
	k := math.Mod(turned*0.22, 1)
	strokeOpen(ops, ring(0.62+0.5*k, 0, 1), float32(1.4*px), fade(whiteLight, 0.4*(1-k)*up))
}

// paintScan lays a hologram's lines over the stage, and the bright line that
// passes down it.
func paintScan(ops *op.Ops, r image.Rectangle, turned, power, px float64) {
	if r.Empty() || power <= 0.01 {
		return
	}
	var p clip.Path
	p.Begin(ops)
	x0, x1, step := float32(r.Min.X), float32(r.Max.X), math.Max(3, 3*px)
	for y := float64(r.Min.Y); y < float64(r.Max.Y); y += step {
		a, b := float32(y), float32(y+px)
		p.MoveTo(f32.Pt(x0, a))
		p.LineTo(f32.Pt(x1, a))
		p.LineTo(f32.Pt(x1, b))
		p.LineTo(f32.Pt(x0, b))
		p.Close()
	}
	paint.FillShape(ops, fade(ink, 0.3*power), clip.Outline{Path: p.End()}.Op())

	// a thread of light, brightest in the middle and gone before the sides
	y := float64(r.Min.Y) + math.Mod(turned*0.11, 1)*float64(r.Dy())
	mid := (x0 + x1) / 2
	for _, half := range [][2]float32{{x0, mid}, {mid, x1}} {
		for _, l := range [][2]float64{{12, 0.012}, {4, 0.03}, {1, 0.3}} {
			func() {
				box := image.Rect(int(half[0]), int(y-l[0]*px/2), int(half[1]), int(y+math.Max(1, l[0]*px/2)))
				defer clip.Rect(box).Push(ops).Pop()
				far := x0
				if half[0] == mid {
					far = x1
				}
				paint.LinearGradientOp{Stop1: f32.Pt(mid, 0), Color1: fade(goldPale, l[1]*power),
					Stop2: f32.Pt(far, 0), Color2: fade(goldPale, 0)}.Add(ops)
				paint.PaintOp{}.Add(ops)
			}()
		}
	}
}

// pulse is the light passing along the engine's axis: how much of it falls
// on a ring that sits at along.
func pulse(along, turned float64) float64 {
	at := -3.4 + math.Mod(turned*0.85, 6.8)
	d := (along - at) / 0.36
	return 0.5 * math.Exp(-d*d)
}

// opening shows what draw paints through a slot that opens downwards, with
// the light at its edge. k is how far it is open.
func opening(ops *op.Ops, r image.Rectangle, k, px float64, draw func()) {
	if k >= 1 {
		draw()
		return
	}
	foot := r.Min.Y + int(float64(r.Dy())*k)
	slot := clip.Rect(image.Rect(r.Min.X-int(14*px), r.Min.Y-int(14*px), r.Max.X+int(14*px), foot)).Push(ops)
	draw()
	slot.Pop()
	lightLine(ops, []point2{{float64(r.Min.X), float64(foot)}, {float64(r.Max.X), float64(foot)}}, px, 1-k*k, whiteLight)
}

// dial is three readings as arcs around the busiest one's number. A share
// below zero is not known and leaves its arc empty.
func paintDial(ops *op.Ops, cx, cy, r float64, shares []float64, turned, up, px float64) {
	arc := func(rad, from, to float64) []point2 {
		n := int(math.Max(4, 72*(to-from)))
		out := make([]point2, n+1)
		for i := range out {
			a := (from+(to-from)*float64(i)/float64(n))*2*math.Pi - math.Pi/2
			out[i] = point2{cx + rad*math.Cos(a), cy + rad*math.Sin(a)}
		}
		return out
	}
	var marks pen
	for i := 0; i < 60; i++ {
		a := (float64(i)/60 + turned*0.004) * 2 * math.Pi
		in := 0.95
		if i%5 == 0 {
			in = 0.91
		}
		marks.line(point2{cx + r*in*math.Cos(a), cy + r*in*math.Sin(a)}, point2{cx + r*math.Cos(a), cy + r*math.Sin(a)})
	}
	marks.draw(ops, px, fade(gold, 0.5*up))
	for i, much := range shares {
		rad := r * (0.82 - 0.13*float64(i))
		strokeOpen(ops, arc(rad, 0, 1), float32(3*px), fade(gold, 0.12*up))
		if much <= 0 {
			continue
		}
		c := []color.NRGBA{whiteLight, gold, dialDeep}[i%3]
		fill := arc(rad, 0, math.Min(1, much)*up)
		strokeOpen(ops, fill, float32(8*px), fade(c, 0.12*up))
		strokeOpen(ops, fill, float32(3*px), fade(c, up))
	}
}
