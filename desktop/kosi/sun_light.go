package kosi

// The sun's light. Every point adds its light to a picture, as light does, so
// points that crowd together glow; the sum is then given its colour, from
// ember through gold to white (cyan for the helpers), and shown at once. That
// is both brighter and cheaper than thousands of small shapes on the GPU.

import (
	"image"
	"math"
	"runtime"
	"sync"

	"gioui.org/op"
)

const (
	sunMost   = 640_000 // pixels the picture has at most; a larger one is scaled up
	sunFull   = 1024    // the light of one full point
	sunSoftBy = 4       // the glow is this much smaller than the picture
	depthBy   = 6       // one mark of depth for this many pixels each way
)

// The two colours a point can add to.
const (
	goldLight = iota
	cyanLight
	sunLights
)

type sunField struct {
	w, h   int
	scale  float64     // the picture's pixels for a pixel of the window
	at     image.Point // its top left corner in the window
	light  []int32     // sunLights numbers for each pixel
	sharp  *image.RGBA
	soft   *image.RGBA
	near   []int32 // the glow close to the points
	far    []int32 // the wide one
	depth  []float32
	dw, dh int
}

// fit makes the picture ready for r of the window, dark.
func (f *sunField) fit(r image.Rectangle) {
	w, h := r.Dx(), r.Dy()
	f.at = r.Min
	f.scale = math.Min(1, math.Sqrt(sunMost/math.Max(1, float64(w)*float64(h))))
	fw, fh := max(8, int(math.Ceil(float64(w)*f.scale))), max(8, int(math.Ceil(float64(h)*f.scale)))
	if fw != f.w || fh != f.h {
		f.w, f.h = fw, fh
		f.light = make([]int32, fw*fh*sunLights)
		f.sharp = image.NewRGBA(image.Rect(0, 0, fw, fh))
		sw, sh := fw/sunSoftBy+1, fh/sunSoftBy+1
		f.soft = image.NewRGBA(image.Rect(0, 0, sw, sh))
		f.near, f.far = make([]int32, sw*sh*sunLights), make([]int32, sw*sh*sunLights)
		f.dw, f.dh = fw/depthBy+1, fh/depthBy+1
		f.depth = make([]float32, f.dw*f.dh)
	} else {
		clear(f.light)
	}
	for i := range f.depth {
		f.depth[i] = float32(math.Inf(-1))
	}
}

// dot adds a point of light at (x, y) in the window's pixels; r is its radius
// there and power its light, 1 for a full point.
func (f *sunField) dot(which int, x, y, r, power float64) {
	f.dotIn(0, f.h, which, x, y, r, power)
}

// dotIn is dot for the picture's rows top to foot alone, so that several
// hands can each light their own part of it.
func (f *sunField) dotIn(top, foot, which int, x, y, r, power float64) {
	if power <= 0.004 {
		return
	}
	x, y, r = (x-float64(f.at.X))*f.scale, (y-float64(f.at.Y))*f.scale, math.Max(0.75, r*f.scale)
	if x+r < 0 || y+r < float64(top) || x-r >= float64(f.w) || y-r >= float64(foot) {
		return
	}
	x0, y0 := max(0, int(x-r)), max(top, int(y-r))
	x1, y1 := min(f.w-1, int(x+r)), min(foot-1, int(y+r))
	full, in := power*sunFull, 1/(r*r)
	for j := y0; j <= y1; j++ {
		dy := float64(j) + 0.5 - y
		row := f.light[j*f.w*sunLights : (j+1)*f.w*sunLights]
		for i := x0; i <= x1; i++ {
			dx := float64(i) + 0.5 - x
			if d := 1 - (dx*dx+dy*dy)*in; d > 0 {
				row[i*sunLights+which] += int32(full * d * d)
			}
		}
	}
}

// cell is the mark of depth for a place in the window, or -1 outside.
func (f *sunField) cell(x, y float64) int {
	i, j := int((x-float64(f.at.X))*f.scale)/depthBy, int((y-float64(f.at.Y))*f.scale)/depthBy
	if x < float64(f.at.X) || y < float64(f.at.Y) || i >= f.dw || j >= f.dh {
		return -1
	}
	return j*f.dw + i
}

// cover marks that something solid is at this depth (larger is nearer).
func (f *sunField) cover(x, y, z float64) {
	if c := f.cell(x, y); c >= 0 && float32(z) > f.depth[c] {
		f.depth[c] = float32(z)
	}
}

// behind says whether something solid is well in front of a point.
func (f *sunField) behind(x, y, z, slack float64) bool {
	c := f.cell(x, y)
	return c >= 0 && float64(f.depth[c]) > z+slack
}

// ramp is the colour of every amount of light, as light: red, green and blue
// to add up. The first number of a stop is how much light it stands for.
func ramp(stops [][4]float64) (out [1024][3]int32) {
	for i := range out {
		v := 1 - math.Exp(-3.4*float64(i)/float64(len(out)))
		k := 1
		for k < len(stops)-1 && v > stops[k][0] {
			k++
		}
		a, b := stops[k-1], stops[k]
		u := math.Max(0, math.Min(1, (v-a[0])/(b[0]-a[0])))
		up := math.Pow(v, 0.85)
		for c := range out[i] {
			out[i][c] = int32(255 * up * lerp(a[c+1], b[c+1], u))
		}
	}
	return
}

var sunHue = [sunLights][1024][3]int32{
	ramp([][4]float64{{0, 0.62, 0.17, 0.03}, {0.3, 0.86, 0.32, 0.05}, {0.58, 1, 0.6, 0.14}, {0.84, 1, 0.82, 0.4}, {1, 1, 0.97, 0.84}}),
	ramp([][4]float64{{0, 0, 0.4, 0.6}, {0.5, 0.2, 0.78, 0.95}, {1, 0.9, 1, 1}}),
}

// cover is how much of what lies behind a light hides: as much as the light
// gives and no more. Taking the colour's own number instead, which stands for
// far more than its light, left a dark rim where the glow is faint. The faintest
// lights hide nothing.
var cover = func() (out [256]uint8) {
	for i := range out {
		out[i] = uint8(255 * math.Pow(float64(i)/255, 2.2))
	}
	return
}()

// faintest is the darkest colour a light may have. Nobody sees less, and a
// laptop's graphics chip showed some of it as pure black.
const faintest = 3

// tint gives a picture of light its colours, premultiplied, so what is dark
// is also clear; gain is in quarters.
func (f *sunField) tint(img *image.RGBA, light []int32, gain int32) {
	const top = int32(len(sunHue[0]) - 1)
	pix := img.Pix
	split(len(light)/sunLights, func(from, to int) {
		for i := from; i < to; i++ {
			g, c := light[i*sunLights+goldLight], light[i*sunLights+cyanLight]
			p := pix[i*4 : i*4+4 : i*4+4]
			if g|c == 0 {
				p[0], p[1], p[2], p[3] = 0, 0, 0, 0
				continue
			}
			a := &sunHue[goldLight][min(g*gain/4, top)]
			red, green, blue := a[0], a[1], a[2]
			if c > 0 {
				b := &sunHue[cyanLight][min(c*gain/4, top)]
				red, green, blue = min(255, red+b[0]), min(255, green+b[1]), min(255, blue+b[2])
			}
			most := max(red, green, blue)
			if most < faintest {
				p[0], p[1], p[2], p[3] = 0, 0, 0, 0
				continue
			}
			p[0], p[1], p[2], p[3] = uint8(red), uint8(green), uint8(blue), cover[most]
		}
	})
}

// show paints the picture where fit put it: the wide glow, then the points.
func (f *sunField) show(ops *op.Ops) {
	sw, sh := f.soft.Rect.Dx(), f.soft.Rect.Dy()
	clear(f.near)
	split(sh, func(from, to int) { // whole rows of the glow, so no two hands share one
		for j := from * sunSoftBy; j < min(f.h, to*sunSoftBy); j++ {
			row := f.light[j*f.w*sunLights : (j+1)*f.w*sunLights]
			out := f.near[(j/sunSoftBy)*sw*sunLights:]
			for i, l := range row {
				if l > 0 {
					out[i/sunLights/sunSoftBy*sunLights+i%sunLights] += min(l, 3*sunFull)
				}
			}
		}
	})
	for i := range f.near {
		f.near[i] /= sunSoftBy * sunSoftBy
	}
	f.smooth(f.near, sw, sh, 1)
	copy(f.far, f.near)
	f.smooth(f.far, sw, sh, max(2, sw/60))
	f.smooth(f.far, sw, sh, max(3, sw/30))
	for i := range f.near {
		l := f.near[i]/3 + f.far[i]/2
		f.near[i] = l * 420 / (420 + l) // a crowd glows, it does not go flat
	}
	f.tint(f.soft, f.near, 3)
	f.tint(f.sharp, f.light, 3)
	defer op.Offset(f.at).Push(ops).Pop()
	showPicture(ops, f.soft, sunSoftBy/f.scale)
	showPicture(ops, f.sharp, 1/f.scale)
}

// smooth blurs a picture of light by r pixels each way, along and then down.
func (f *sunField) smooth(px []int32, w, h, r int) {
	pass := func(line []int32, start, step, n int) {
		sum, wide := int32(0), int32(2*r+1)
		for i := 0; i < n; i++ {
			line[i] = px[start+i*step]
		}
		for i := 0; i <= min(r, n-1); i++ {
			sum += line[i]
		}
		for i := 0; i < n; i++ {
			px[start+i*step] = sum / wide
			if i+r+1 < n {
				sum += line[i+r+1]
			}
			if i-r >= 0 {
				sum -= line[i-r]
			}
		}
	}
	split(h, func(from, to int) {
		line := make([]int32, w)
		for j := from; j < to; j++ {
			for c := 0; c < sunLights; c++ {
				pass(line, j*w*sunLights+c, sunLights, w)
			}
		}
	})
	split(w, func(from, to int) {
		line := make([]int32, h)
		for i := from; i < to; i++ {
			for c := 0; c < sunLights; c++ {
				pass(line, i*sunLights+c, w*sunLights, h)
			}
		}
	})
}

// split gives the numbers 0 to n to a few of the processor's cores at once.
func split(n int, part func(from, to int)) {
	hands := min(4, runtime.GOMAXPROCS(0))
	if n < 2*hands || hands < 2 {
		part(0, n)
		return
	}
	var all sync.WaitGroup
	for k := 0; k < hands; k++ {
		all.Add(1)
		go func() {
			defer all.Done()
			part(n*k/hands, n*(k+1)/hands)
		}()
	}
	all.Wait()
}
