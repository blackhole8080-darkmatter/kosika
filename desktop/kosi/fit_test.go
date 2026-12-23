package kosi

import (
	"image"
	"testing"

	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/unit"
)

// A chip and the line under the greeting are as wide as their words, on a
// screen that scales by a fraction too.
func TestWordsFitTheirPlaces(t *testing.T) {
	w := New(Options{})
	for _, scale := range []float32{1, 1.25, 1.5, 2} {
		gtx := layout.Context{Ops: new(op.Ops), Metric: unit.Metric{PxPerDp: scale, PxPerSp: scale},
			Constraints: layout.Exact(image.Pt(1600, 960))}
		dp := func(v float64) int { return gtx.Dp(unit.Dp(v)) }
		for _, name := range []string{"Nexus", "WWWW", "Code helper"} {
			room := w.chip(gtx, &w.briefBtn, 0, 0, name, amber, true, dp) - dp(26)
			if need := w.textWidth(gtx, name, 12); room < need {
				t.Errorf("at %v, %q needs %d and has %d", scale, name, need, room)
			}
		}
	}
}

// The window opens inside the screen: a 1920x1080 laptop at 125% has about
// 1536 by 824 dp free.
func TestTheWindowFitsTheScreen(t *testing.T) {
	room := func(w, h int, ok bool) func() (int, int, bool) { return func() (int, int, bool) { return w, h, ok } }
	for _, c := range []struct {
		room         func() (int, int, bool)
		wide, tall   int
		wantW, wantH int
	}{
		{room(1536, 824, true), 1180, 800, 1180, 768},
		{room(1920, 1040, true), 1180, 800, 1180, 800},
		{room(1000, 600, true), 1180, 800, 976, 544},
		{room(0, 0, false), 1180, 800, 1180, 800},
	} {
		if w, h := fitScreen(c.wide, c.tall, c.room); w != c.wantW || h != c.wantH {
			t.Errorf("got %dx%d, want %dx%d", w, h, c.wantW, c.wantH)
		}
	}
}
