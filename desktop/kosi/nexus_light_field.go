package kosi

// The hologram's light. Every point adds its light to a field, as light does,
// so points that crowd together glow; the field is then given its colour,
// from deep blue through cyan to white, and shown as one picture. That is
// both brighter and cheaper than thousands of small shapes on the GPU.

import (
	"image"
	"math"

	"gioui.org/f32"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
)

const (
	fieldMost = 950_000 // pixels the field has at most; a larger stage is scaled up
	fieldFull = 1024    // the light of one full point
	softBy    = 4       // the glow is this much smaller than the field
)

type field struct {
	w, h  int
	scale float64 // field pixels for a pixel of the window
	light []int32
	sharp *image.RGBA
	soft  *image.RGBA
	blur  [2][]int32
}

// fit makes the field ready for a stage of w by h pixels, dark.
func (f *field) fit(w, h int) {
	k := math.Min(1, math.Sqrt(fieldMost/math.Max(1, float64(w)*float64(h))))
	fw, fh := max(8, int(float64(w)*k)), max(8, int(float64(h)*k))
	f.scale = k
	if fw != f.w || fh != f.h {
		f.w, f.h = fw, fh
		f.light = make([]int32, fw*fh)
		f.sharp = image.NewRGBA(image.Rect(0, 0, fw, fh))
		sw, sh := fw/softBy+1, fh/softBy+1
		f.soft = image.NewRGBA(image.Rect(0, 0, sw, sh))
		f.blur = [2][]int32{make([]int32, sw*sh), make([]int32, sw*sh)}
		return
	}
	clear(f.light)
}

// dot adds a point of light at (x, y) in window pixels; r is its radius
// there and power its light, 1 for a full point.
func (f *field) dot(x, y, r, power float64) {
	if power <= 0.004 {
		return
	}
	x, y, r = x*f.scale, y*f.scale, math.Max(0.75, r*f.scale)
	x0, y0 := int(math.Floor(x-r)), int(math.Floor(y-r))
	x1, y1 := int(math.Ceil(x+r)), int(math.Ceil(y+r))
	if x1 < 0 || y1 < 0 || x0 >= f.w || y0 >= f.h {
		return
	}
	x0, y0, x1, y1 = max(0, x0), max(0, y0), min(f.w-1, x1), min(f.h-1, y1)
	full, in := power*fieldFull, 1/(r*r)
	for j := y0; j <= y1; j++ {
		dy := float64(j) + 0.5 - y
		row := f.light[j*f.w : j*f.w+f.w]
		for i := x0; i <= x1; i++ {
			dx := float64(i) + 0.5 - x
			if d := 1 - (dx*dx+dy*dy)*in; d > 0 {
				row[i] += int32(full * d * d)
			}
		}
	}
}

// line adds a thin line of light.
func (f *field) line(x0, y0, x1, y1, r, power float64) {
	if power <= 0.004 {
		return
	}
	step := math.Max(1, 1.5*r)
	n := int(math.Min(600, math.Hypot(x1-x0, y1-y0)*f.scale/step)) + 1
	for i := 0; i <= n; i++ {
		u := float64(i) / float64(n)
		f.dot(x0+(x1-x0)*u, y0+(y1-y0)*u, r, power)
	}
}

// glow adds a wide soft light, straight to the blurred picture.
func (f *field) glow(x, y, r, power float64) {
	k := f.scale / softBy
	x, y, r = x*k, y*k, math.Max(1, r*k)
	sw, sh := f.soft.Rect.Dx(), f.soft.Rect.Dy()
	for j := max(0, int(y-r)); j <= min(sh-1, int(y+r)); j++ {
		for i := max(0, int(x-r)); i <= min(sw-1, int(x+r)); i++ {
			dx, dy := float64(i)+0.5-x, float64(j)+0.5-y
			if d := 1 - (dx*dx+dy*dy)/(r*r); d > 0 {
				f.blur[1][j*sw+i] += int32(power * fieldFull * d * d)
			}
		}
	}
}

// hue is the colour of an amount of light: premultiplied, so what is dark is
// also clear.
var hue = func() (out [1024][4]uint8) {
	stops := []struct{ at, r, g, b float64 }{
		{0, 0, 0.16, 0.34}, {0.3, 0, 0.5, 0.86}, {0.6, 0, 0.8, 1}, {0.86, 0.3, 0.92, 1}, {0.96, 0.8, 1, 1}, {1, 1, 1, 1}}
	for i := range out {
		v := 1 - math.Exp(-3.6*float64(i)/float64(len(out)))
		k := 1
		for k < len(stops)-1 && v > stops[k].at {
			k++
		}
		a, b := stops[k-1], stops[k]
		u := share((v - a.at) / (b.at - a.at))
		up := math.Pow(v, 0.8)
		out[i] = [4]uint8{uint8(255 * up * lerp(a.r, b.r, u)), uint8(255 * up * lerp(a.g, b.g, u)), uint8(255 * up * lerp(a.b, b.b, u)), uint8(255 * up)}
	}
	return
}()

// tint colours a picture of light; gain is in quarters.
func tint(img *image.RGBA, light []int32, gain int32) {
	for i, l := range light {
		c := hue[min(l*gain/4, int32(len(hue)-1))]
		p := img.Pix[i*4 : i*4+4 : i*4+4]
		p[0], p[1], p[2], p[3] = c[0], c[1], c[2], c[3]
	}
}

// show paints the field with its top left corner at at.
func (f *field) show(ops *op.Ops, at image.Point) {
	sw, sh := f.soft.Rect.Dx(), f.soft.Rect.Dy()
	small, extra := f.blur[0], f.blur[1]
	clear(small)
	for j := 0; j < f.h; j++ {
		row := f.light[j*f.w : j*f.w+f.w]
		out := small[(j/softBy)*sw:]
		for i, l := range row {
			if l > 0 {
				out[i/softBy] += min(l, 4*fieldFull)
			}
		}
	}
	for i := range small {
		small[i] = small[i] * 3 / 40
	}
	smooth(small, sw, sh, 1)
	smooth(small, sw, sh, 3)
	for i := range small {
		l := small[i] + extra[i]
		small[i] = l * 150 / (150 + l) // a crowd glows, it does not go flat
	}
	clear(extra)
	tint(f.soft, small, 9)
	tint(f.sharp, f.light, 9)
	defer op.Offset(at).Push(ops).Pop()
	for _, l := range []struct {
		img *image.RGBA
		k   float64
	}{{f.soft, softBy / f.scale}, {f.sharp, 1 / f.scale}} {
		func() {
			defer op.Affine(f32.Affine2D{}.Scale(f32.Point{}, f32.Pt(float32(l.k), float32(l.k)))).Push(ops).Pop()
			defer clip.Rect(l.img.Rect).Push(ops).Pop()
			paint.NewImageOp(l.img).Add(ops)
			paint.PaintOp{}.Add(ops)
		}()
	}
}

// smooth blurs a picture by r pixels each way, first along, then down.
func smooth(px []int32, w, h, r int) {
	line := make([]int32, max(w, h))
	pass := func(start, step, n int) {
		sum, n2 := int32(0), int32(2*r+1)
		for i := 0; i < n; i++ {
			line[i] = px[start+i*step]
		}
		for i := 0; i <= min(r, n-1); i++ {
			sum += line[i]
		}
		for i := 0; i < n; i++ {
			px[start+i*step] = sum / n2
			if i+r+1 < n {
				sum += line[i+r+1]
			}
			if i-r >= 0 {
				sum -= line[i-r]
			}
		}
	}
	for j := 0; j < h; j++ {
		pass(j*w, 1, w)
	}
	for i := 0; i < w; i++ {
		pass(i, w, h)
	}
}
