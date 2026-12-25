package kosi

// The thin lines, marks and glows Nexus's panels and readings are drawn with.

import (
	"image"
	"image/color"
	"math"

	"gioui.org/f32"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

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

// paintPicture draws a glow centred on (cx, cy), reach pixels to its edge.
func paintPicture(ops *op.Ops, img *image.NRGBA, cx, cy, reach float64) {
	defer op.Offset(image.Pt(int(cx-reach), int(cy-reach))).Push(ops).Pop()
	k := float32(2*reach) / float32(img.Bounds().Dx())
	defer op.Affine(f32.Affine2D{}.Scale(f32.Point{}, f32.Pt(k, k))).Push(ops).Pop()
	defer clip.Rect(img.Bounds()).Push(ops).Pop()
	paint.NewImageOp(img).Add(ops)
	paint.PaintOp{}.Add(ops)
}
