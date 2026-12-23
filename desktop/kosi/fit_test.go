package kosi

import (
	"image"
	"testing"

	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/unit"
)

// A window as large as asked, unless the screen is smaller.
func TestWindowFitsTheScreen(t *testing.T) {
	for _, c := range [][6]int{
		{1180, 800, 1920, 1040, 1180, 800},
		{1180, 800, 1280, 672, 1180, 624}, // 1920x1080 at 150%
		{1180, 800, 1100, 700, 1084, 652}, // narrow too
		{1180, 800, 400, 300, 480, 480},   // never under the smallest size
	} {
		if w, h := fitWindow(c[0], c[1], c[2], c[3]); w != c[4] || h != c[5] {
			t.Errorf("%v gave %d x %d", c, w, h)
		}
	}
}

// Labels get the room their letters take, not a guess from their number.
func TestTextIsMeasured(t *testing.T) {
	w := New(Options{})
	for _, scale := range []float32{1, 1.25, 1.5, 2} {
		gtx := layout.Context{Ops: new(op.Ops), Metric: unit.Metric{PxPerDp: scale, PxPerSp: scale}, Constraints: layout.Exact(image.Pt(2000, 1000))}
		if no, long := w.textWidth(gtx, "No", 12), w.textWidth(gtx, "1 thing needs you", 13); no < int(10*scale) || long < 4*no {
			t.Errorf("at %v: %d and %d", scale, no, long)
		}
	}
}
