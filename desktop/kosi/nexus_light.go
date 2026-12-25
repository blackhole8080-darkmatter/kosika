package kosi

// Nexus's light: the white line around the window and its panels, with a
// light running along it. All of it is
// drawn from the clock, so a frame looks the same however it was reached.

import (
	"image"
	"image/color"
	"math"

	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

// whiteLight is the colour of every border Nexus draws.
var whiteLight = color.NRGBA{R: 240, G: 249, B: 255, A: 255}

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
		thinLine(ops, line, wide, c)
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
			thinLine(ops, []point2{p, q}, wide, c)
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
	c := mix(whiteLight, gold, 0.7*w.think)
	lightBorder(gtx.Ops, r, float64(dp(24)), float64(gtx.Metric.PxPerDp), 1, stage(w.nx.boot(t), 0, 0.6), w.nx.turned/19, 2, c)
}

// tick moves everything that turns. The speeds are added up frame by frame,
// so working faster never makes a ring jump.
func (n *nexusFace) tick(t, dt, think float64) {
	if !n.came {
		n.came, n.upAt = true, t
	}
	if n.body == nil {
		n.upAt = t // it comes up once there is a body to show
	}
	n.turned += dt * (1 + 2.2*think)
	n.spun += dt * (0.25 + 1.6*think)
}

// become moves the large sphere towards one of its forms.
func (n *nexusFace) become(form int, dt float64) {
	k := 1 - math.Exp(-3.2*dt)
	sum := 0.0
	for i := range n.form {
		to := 0.0
		if i == form {
			to = 1
		}
		n.form[i] += (to - n.form[i]) * k
		sum += n.form[i]
	}
	if sum < 0.01 { // the first frame
		n.form = [holoForms]float64{}
		n.form[form] = 1
		return
	}
	for i := range n.form {
		n.form[i] /= sum
	}
}

// boot is how far Nexus has come up, 0..1.
func (n *nexusFace) boot(t float64) float64 { return share((t - n.upAt) / bootTime) }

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
