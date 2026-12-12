package kosi

// A small painter for the drawings Kosika's Designs tool places
// (examples/front_door/front_designs.kos): lines, circles, rects, polylines,
// simple paths and text. Kosika places every point; the window only paints
// them. Gradients, filters and clip paths are left out (the frosted-glass
// pattern loses its blur here).

import (
	"encoding/xml"
	"image"
	"image/color"
	"io"
	"strconv"
	"strings"

	"gioui.org/f32"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
)

type svgShape struct {
	kind                    string // line, circle, rect, poly, text
	pts                     []f32.Point
	closed                  bool
	x, y, w, h, r, rx, size float32
	fill, stroke            color.NRGBA
	width                   float32
	text                    string
	anchor                  string // text-anchor: start, middle or end
}

type svgDrawing struct {
	box    [4]float32 // viewBox
	shapes []svgShape
}

func parseSVG(src string) (*svgDrawing, error) {
	d := &svgDrawing{box: [4]float32{0, 0, 440, 440}}
	dec := xml.NewDecoder(strings.NewReader(src))
	skip := 0 // depth inside defs, clipPath, filter or gradients
	var textAt *svgShape
	for {
		tok, err := dec.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			return d, err
		}
		switch t := tok.(type) {
		case xml.StartElement:
			name := t.Name.Local
			a := map[string]string{}
			for _, at := range t.Attr {
				a[at.Name.Local] = at.Value
			}
			switch name {
			case "defs", "clipPath", "filter", "linearGradient", "radialGradient", "mask", "pattern":
				skip++
				continue
			}
			if skip > 0 {
				continue
			}
			if name == "svg" {
				if vb := nums(a["viewBox"]); len(vb) == 4 && vb[2] > 0 && vb[3] > 0 {
					d.box = [4]float32{vb[0], vb[1], vb[2], vb[3]}
				}
				continue
			}
			s := svgShape{kind: name, width: num(a["stroke-width"], 1)}
			op := num(a["opacity"], 1)
			s.fill = paintOf(a["fill"], op*num(a["fill-opacity"], 1), name != "line" && name != "polyline")
			s.stroke = paintOf(a["stroke"], op*num(a["stroke-opacity"], 1), false)
			switch name {
			case "line":
				s.pts = []f32.Point{{X: num(a["x1"], 0), Y: num(a["y1"], 0)}, {X: num(a["x2"], 0), Y: num(a["y2"], 0)}}
				s.kind = "poly"
			case "polyline", "polygon":
				v := nums(a["points"])
				for i := 0; i+1 < len(v); i += 2 {
					s.pts = append(s.pts, f32.Pt(v[i], v[i+1]))
				}
				s.kind, s.closed = "poly", name == "polygon"
			case "path":
				s.pts, s.closed = pathPoints(a["d"])
				s.kind = "poly"
			case "circle":
				s.x, s.y, s.r = num(a["cx"], 0), num(a["cy"], 0), num(a["r"], 0)
			case "rect":
				s.x, s.y, s.w, s.h, s.rx = num(a["x"], 0), num(a["y"], 0), num(a["width"], 0), num(a["height"], 0), num(a["rx"], 0)
			case "text":
				s.x, s.y, s.size = num(a["x"], 0), num(a["y"], 0), num(a["font-size"], 12)
				s.anchor = a["text-anchor"]
			default:
				continue
			}
			d.shapes = append(d.shapes, s)
			if name == "text" {
				textAt = &d.shapes[len(d.shapes)-1]
			}
		case xml.CharData:
			if textAt != nil {
				textAt.text += string(t)
			}
		case xml.EndElement:
			switch t.Name.Local {
			case "defs", "clipPath", "filter", "linearGradient", "radialGradient", "mask", "pattern":
				if skip > 0 {
					skip--
				}
			case "text":
				textAt = nil
			}
		}
	}
	return d, nil
}

// pathPoints reads M, L, H, V and Z (absolute) from a path's d.
func pathPoints(d string) ([]f32.Point, bool) {
	fields := strings.FieldsFunc(d, func(r rune) bool { return r == ' ' || r == ',' || r == '\n' || r == '\t' })
	var pts []f32.Point
	closed := false
	cmd := "L"
	var cur f32.Point
	for i := 0; i < len(fields); {
		f := fields[i]
		if len(f) > 0 && strings.ContainsAny(f[:1], "MLHVZmlhvz") {
			cmd = strings.ToUpper(f[:1])
			if len(f) > 1 {
				fields[i] = f[1:]
			} else {
				i++
			}
			if cmd == "Z" {
				closed = true
			}
			continue
		}
		v, err := strconv.ParseFloat(f, 32)
		if err != nil {
			i++
			continue
		}
		switch cmd {
		case "M", "L":
			if i+1 >= len(fields) {
				return pts, closed
			}
			y, _ := strconv.ParseFloat(fields[i+1], 32)
			cur = f32.Pt(float32(v), float32(y))
			i += 2
		case "H":
			cur.X = float32(v)
			i++
		case "V":
			cur.Y = float32(v)
			i++
		default:
			i++
			continue
		}
		pts = append(pts, cur)
	}
	return pts, closed
}

func num(s string, or float32) float32 {
	v, err := strconv.ParseFloat(strings.TrimSpace(s), 32)
	if err != nil {
		return or
	}
	return float32(v)
}

func nums(s string) []float32 {
	var out []float32
	for _, f := range strings.FieldsFunc(s, func(r rune) bool { return r == ' ' || r == ',' }) {
		if v, err := strconv.ParseFloat(f, 32); err == nil {
			out = append(out, float32(v))
		}
	}
	return out
}

// paintOf reads a colour; "none", a url(...) or nothing give no paint,
// except a shape's fill, which SVG paints black when it is not given.
func paintOf(s string, alpha float32, defaultBlack bool) color.NRGBA {
	s = strings.TrimSpace(s)
	if s == "" && defaultBlack {
		return color.NRGBA{A: uint8(255 * clamp01(alpha))}
	}
	if !strings.HasPrefix(s, "#") {
		return color.NRGBA{}
	}
	h := s[1:]
	if len(h) == 3 {
		h = string([]byte{h[0], h[0], h[1], h[1], h[2], h[2]})
	}
	if len(h) != 6 {
		return color.NRGBA{}
	}
	v, err := strconv.ParseUint(h, 16, 32)
	if err != nil {
		return color.NRGBA{}
	}
	return color.NRGBA{R: uint8(v >> 16), G: uint8(v >> 8), B: uint8(v), A: uint8(255 * clamp01(alpha))}
}

func clamp01(v float32) float32 {
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}

// paint draws the drawing into the square at (x, y) of side size.
func (d *svgDrawing) paint(ops *op.Ops, gtxLabel func(s string, x, y, width int, sp float32, c color.NRGBA, align text.Alignment), x, y, size int) {
	d.paintIn(ops, gtxLabel, x, y, size, size)
}

// paintIn fits the drawing in a width by height box, its shape kept, at the
// box's top left.
func (d *svgDrawing) paintIn(ops *op.Ops, gtxLabel func(s string, x, y, width int, sp float32, c color.NRGBA, align text.Alignment), x, y, width, height int) {
	sx := float32(width) / d.box[2]
	sy := float32(height) / d.box[3]
	k := sx
	if sy < k {
		k = sy
	}
	at := func(p f32.Point) f32.Point {
		return f32.Pt(float32(x)+(p.X-d.box[0])*k, float32(y)+(p.Y-d.box[1])*k)
	}
	for _, s := range d.shapes {
		switch s.kind {
		case "poly":
			if len(s.pts) < 2 {
				continue
			}
			var p clip.Path
			p.Begin(ops)
			p.MoveTo(at(s.pts[0]))
			for _, q := range s.pts[1:] {
				p.LineTo(at(q))
			}
			if s.closed {
				p.Close()
			}
			spec := p.End()
			if s.closed && s.fill.A > 0 {
				paint.FillShape(ops, s.fill, clip.Outline{Path: spec}.Op())
			}
			if s.stroke.A > 0 {
				paint.FillShape(ops, s.stroke, clip.Stroke{Path: spec, Width: s.width * k}.Op())
			}
		case "circle":
			c := at(f32.Pt(s.x, s.y))
			r := s.r * k
			e := clip.Ellipse(image.Rect(int(c.X-r), int(c.Y-r), int(c.X+r), int(c.Y+r)))
			if s.fill.A > 0 {
				paint.FillShape(ops, s.fill, e.Op(ops))
			}
			if s.stroke.A > 0 {
				paint.FillShape(ops, s.stroke, clip.Stroke{Path: e.Path(ops), Width: s.width * k}.Op())
			}
		case "rect":
			a, b := at(f32.Pt(s.x, s.y)), at(f32.Pt(s.x+s.w, s.y+s.h))
			rr := clip.UniformRRect(image.Rect(int(a.X), int(a.Y), int(b.X), int(b.Y)), int(s.rx*k))
			if s.fill.A > 0 {
				paint.FillShape(ops, s.fill, rr.Op(ops))
			}
			if s.stroke.A > 0 {
				paint.FillShape(ops, s.stroke, clip.Stroke{Path: rr.Path(ops), Width: s.width * k}.Op())
			}
		case "text":
			c := at(f32.Pt(s.x, s.y))
			size := s.size * k
			wide := int(d.box[2] * k)
			switch s.anchor {
			case "middle":
				gtxLabel(strings.TrimSpace(s.text), int(c.X)-wide/2, int(c.Y-size), wide, size, s.fill, text.Middle)
			case "end":
				gtxLabel(strings.TrimSpace(s.text), int(c.X)-wide, int(c.Y-size), wide, size, s.fill, text.End)
			default:
				gtxLabel(strings.TrimSpace(s.text), int(c.X), int(c.Y-size), wide, size, s.fill, text.Start)
			}
		}
	}
}
