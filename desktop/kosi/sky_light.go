package kosi

// The sky as one picture. Drawing every star, galaxy and thread as its own
// shape gave the GPU thousands of small jobs a frame, which a laptop's own
// graphics could not keep up with; here the processor puts them all in one
// picture, and the GPU shows it once. A star may also sit between two pixels
// now, so the slow drift is smooth.

import (
	"image"
	"image/color"
	"math"

	"gioui.org/f32"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

const (
	skyMost   = 2_400_000 // pixels the picture has at most; a larger one is scaled up
	skyHazeBy = 4         // the haze round the threads is this much smaller
)

type skyField struct {
	w, h   int
	scale  float64 // the picture's pixels for a pixel of the window
	sharp  *image.RGBA
	haze   *image.RGBA
	dim    []float32 // the haze's light, 0..255
	hw, hh int
}

func (f *skyField) fit(w, h int) {
	f.scale = math.Min(1, math.Sqrt(skyMost/math.Max(1, float64(w)*float64(h))))
	fw, fh := max(8, int(math.Ceil(float64(w)*f.scale))), max(8, int(math.Ceil(float64(h)*f.scale)))
	if fw != f.w || fh != f.h {
		f.w, f.h = fw, fh
		f.hw, f.hh = fw/skyHazeBy+1, fh/skyHazeBy+1
		f.sharp = image.NewRGBA(image.Rect(0, 0, fw, fh))
		f.haze = image.NewRGBA(image.Rect(0, 0, f.hw, f.hh))
		f.dim = make([]float32, f.hw*f.hh)
		return
	}
	clear(f.sharp.Pix)
	clear(f.haze.Pix)
	clear(f.dim)
}

// asLight is a colour's amount turned into light, and shown the other way
// round: the GPU adds colours up as light, so a faint star is shown as faint
// as a shape of the same colour would be.
var asLight, asShown = func() (in [256]float64, out [4096]uint8) {
	for i := range in {
		in[i] = math.Pow(float64(i)/255, 2.2)
	}
	for i := range out {
		out[i] = uint8(255*math.Pow(float64(i)/float64(len(out)-1), 1/2.2) + 0.5)
	}
	return
}()

// lay lights one pixel of a picture with colour c at strength a (0..1); of
// two lights on one pixel the brighter stays.
func lay(p []uint8, c color.NRGBA, a float64) {
	const top = float64(len(asShown) - 1)
	p[0] = max(p[0], asShown[int(asLight[c.R]*a*top)])
	p[1] = max(p[1], asShown[int(asLight[c.G]*a*top)])
	p[2] = max(p[2], asShown[int(asLight[c.B]*a*top)])
	p[3] = max(p[3], uint8(255*a+0.5))
}

// put lights pixel (i, j); part is how much of it is covered.
func (f *skyField) put(i, j int, c color.NRGBA, part float64) {
	if i < 0 || j < 0 || i >= f.w || j >= f.h || part <= 0 {
		return
	}
	at := j*f.sharp.Stride + i*4
	lay(f.sharp.Pix[at:at+4:at+4], c, float64(c.A)/255*math.Min(1, part))
}

// disc is a filled circle at (x, y) in the window's pixels.
func (f *skyField) disc(x, y, r float64, c color.NRGBA) {
	x, y, r = x*f.scale, y*f.scale, r*f.scale
	full := 1.0
	if r < 0.5 { // smaller than a pixel: the pixel, dimmer
		full, r = 4*r*r, 0.5
	}
	for j := int(math.Floor(y - r - 0.5)); j <= int(y+r+0.5); j++ {
		for i := int(math.Floor(x - r - 0.5)); i <= int(x+r+0.5); i++ {
			d := math.Hypot(float64(i)+0.5-x, float64(j)+0.5-y)
			f.put(i, j, c, full*math.Min(1, r+0.5-d))
		}
	}
}

// line is a straight line; where two lines of one path meet, no pixel is
// drawn twice, so a faint path shows no beads.
func (f *skyField) line(a, b point2, width float64, c color.NRGBA) {
	along(a, b, f.scale, width*f.scale/2, f.w, f.h, func(i, j int, part float64) { f.put(i, j, c, part) })
}

// along calls put for every pixel a line of half width hw covers.
func along(a, b point2, scale, hw float64, w, h int, put func(i, j int, part float64)) {
	x0, y0, x1, y1 := a.X*scale, a.Y*scale, b.X*scale, b.Y*scale
	flat := math.Abs(x1-x0) >= math.Abs(y1-y0)
	n, m := w, h
	if !flat {
		x0, y0, x1, y1, n, m = y0, x0, y1, x1, h, w
	}
	if x1 < x0 {
		x0, y0, x1, y1 = x1, y1, x0, y0
	}
	if x1-x0 < 1e-6 {
		return
	}
	slope := (y1 - y0) / (x1 - x0)
	lean := 1 / math.Sqrt(1+slope*slope)
	reach := (hw + 0.5) / lean
	for i := max(0, int(math.Ceil(x0-0.5))); i < min(n, int(math.Ceil(x1-0.5))); i++ {
		mid := y0 + (float64(i)+0.5-x0)*slope
		for j := max(0, int(math.Floor(mid-reach))); j <= min(m-1, int(mid+reach)); j++ {
			part := math.Min(math.Min(1, 2*hw), hw+0.5-math.Abs(float64(j)+0.5-mid)*lean)
			if part <= 0 {
				continue
			}
			if flat {
				put(i, j, part)
			} else {
				put(j, i, part)
			}
		}
	}
}

// cloud is a wide faint light round (x, y), of strength at its middle.
func (f *skyField) cloud(x, y, r, strength float64) {
	k := f.scale / skyHazeBy
	x, y, r = x*k, y*k, r*k
	for j := max(0, int(y-r)); j <= min(f.hh-1, int(y+r)); j++ {
		for i := max(0, int(x-r)); i <= min(f.hw-1, int(x+r)); i++ {
			if d := 1 - math.Hypot(float64(i)+0.5-x, float64(j)+0.5-y)/r; d > 0 {
				f.dim[j*f.hw+i] += float32(strength * d)
			}
		}
	}
}

// draw puts the universe behind Kosi into the picture: the web's threads,
// the galaxies, then the stars, which streak when Kosi flies.
func (f *skyField) draw(s skyFrame) {
	web := byLook(color.NRGBA{R: 150, G: 156, B: 176, A: 255}, color.NRGBA{R: 190, G: 150, B: 90, A: 255}) // the cosmic web, faint behind Kosi
	for _, n := range s.Nodes {
		f.cloud(n.P.X, n.P.Y, n.R, 3*(1+n.Bright))
	}
	for _, t := range s.Web {
		c := web
		c.A = uint8(3 + 9*t.Bright)
		wide := float32(1 + 2*t.Bright)
		for i := 1; i < len(t.Pts); i++ {
			f.line(t.Pts[i-1], t.Pts[i], 0.8, c)
			along(t.Pts[i-1], t.Pts[i], f.scale/skyHazeBy, 3*f.scale/skyHazeBy, f.hw, f.hh, func(i, j int, part float64) {
				p := &f.dim[j*f.hw+i]
				*p = max(*p, wide*float32(part))
			})
		}
	}
	for i, l := range f.dim {
		if l > 0 {
			lay(f.haze.Pix[i*4:i*4+4:i*4+4], web, float64(min(l, 40))/255)
		}
	}
	gal := byLook(color.NRGBA{R: 226, G: 230, B: 242, A: 255}, color.NRGBA{R: 255, G: 232, B: 196, A: 255})
	for _, g := range s.Galaxies {
		c := gal
		c.A = uint8(math.Min(255, 60+190*g.Bright))
		if g.Bright > 0.85 { // the core
			glow := gal
			glow.A = 18
			f.disc(g.P.X, g.P.Y, 9, glow)
			f.disc(g.P.X, g.P.Y, 4, fade(gal, 0.35))
		}
		f.disc(g.P.X, g.P.Y, math.Max(1, g.R), c)
	}
	warm := byLook(color.NRGBA{R: 196, G: 208, B: 240, A: 255}, mix(flame, color.NRGBA{R: 255, G: 214, B: 150, A: 255}, 0.4)) // a tint for some stars
	for _, st := range s.Stars {
		c := mix(white, warm, st.Warm)
		c.A = uint8(math.Min(255, 255*st.Bright))
		if st.Streak != st.P {
			f.line(st.Streak, st.P, math.Max(1, st.R), fade(c, 0.55))
		}
		if st.R > 1.4 {
			halo := c
			halo.A = uint8(float64(c.A) * 0.18)
			f.disc(st.P.X, st.P.Y, st.R*2.4, halo)
		}
		f.disc(st.P.X, st.P.Y, math.Max(0.8, st.R), c)
	}
}

// paint draws the sky over a W by H window.
func (f *skyField) paint(ops *op.Ops, s skyFrame, W, H float64) {
	if len(s.Stars)+len(s.Galaxies)+len(s.Web)+len(s.Nodes) == 0 {
		return
	}
	f.fit(int(W), int(H))
	f.draw(s)
	showPicture(ops, f.haze, skyHazeBy/f.scale)
	showPicture(ops, f.sharp, 1/f.scale)
}

// showPicture paints img, k times as large, from the corner on.
func showPicture(ops *op.Ops, img *image.RGBA, k float64) {
	defer op.Affine(f32.Affine2D{}.Scale(f32.Point{}, f32.Pt(float32(k), float32(k)))).Push(ops).Pop()
	defer clip.Rect(img.Bounds()).Push(ops).Pop()
	paint.NewImageOp(img).Add(ops)
	paint.PaintOp{}.Add(ops)
}
