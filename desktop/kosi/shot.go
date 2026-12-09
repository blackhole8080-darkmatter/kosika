package main

// -shot: draw one frame off screen into a PNG, with the same GPU code the
// window uses. A quick check that Kosi draws on a computer.

import (
	"image"
	"image/png"
	"os"

	"gioui.org/gpu/headless"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/unit"
)

func screenshot(u *ui, w, h int, path string) error {
	win, err := headless.NewWindow(w, h)
	if err != nil {
		return err
	}
	defer win.Release()
	var ops op.Ops
	gtx := layout.Context{Ops: &ops, Constraints: layout.Exact(image.Pt(w, h)), Metric: unit.Metric{PxPerDp: 1, PxPerSp: 1}}
	// lay out twice: the first pass settles the box's text
	u.layout(gtx, 4.2)
	ops.Reset()
	u.layout(gtx, 4.25)
	if err := win.Frame(&ops); err != nil {
		return err
	}
	img := image.NewRGBA(image.Rect(0, 0, w, h))
	if err := win.Screenshot(img); err != nil {
		return err
	}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer f.Close()
	return png.Encode(f, img)
}
