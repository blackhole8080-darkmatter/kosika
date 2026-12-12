package kosi

// The wide run trace: one coder run, step by step, read only.
//
// The orb shows a run trace at a glance; this is the same trace laid out
// wide. The steps are on the left; a click shows, on the right, exactly what
// the run kept for that step: the request word for word, what the coder said,
// a file's diff, a check's output, or "Not run" when the run kept nothing.
// Nothing here changes anything, and nothing here can: the inspector has no
// action at all. Keep's status is a step like the others; Keep itself stays
// in the Coders part, where it asks the approval gate for a card.

import (
	"image"
	"image/color"
	"strings"

	"gioui.org/font"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
	"gioui.org/unit"
	"gioui.org/widget/material"
)

const traceMostLines = 4000 // lines of one step shown; the rest is said, not hidden

// openTrace reads a run's trace from Studio. Called with w.mu held. The
// run shown before is cleared at once, and a trace that comes back after
// another run was asked for is dropped: a view never mixes two runs.
func (w *Window) openTrace(run string) {
	w.trace, w.traceSel = nil, 0
	w.traceList.Position = layout.Position{}
	w.traceWant = run
	st := w.studio
	if st == nil {
		w.acted = "Trace: Studio is not connected."
		return
	}
	w.acted = "Reading the trace of " + run + "…"
	go func() {
		t, err := st.trace(run)
		w.mu.Lock()
		if w.traceWant == run {
			if err != nil {
				w.acted = "Trace: " + err.Error()
			} else if t.Run != run {
				w.acted = "Trace: Studio answered for another run (" + t.Run + "), so nothing is shown."
			} else {
				w.trace, w.traceSel, w.acted = t, 0, ""
				w.traceList.Position = layout.Position{}
			}
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// traceEvents: a step shows its text; close shuts the view; Keep asks first.
func (w *Window) traceEvents(gtx layout.Context) {
	if w.trace == nil {
		return
	}
	for i := range w.traceSteps {
		if w.traceSteps[i].Clicked(gtx) && i < len(w.trace.Steps) {
			w.traceSel = i
			w.traceList.Position = layout.Position{}
		}
	}
	if w.traceClose.Clicked(gtx) {
		w.trace, w.traceWant = nil, ""
	}
}

func traceColour(state string) color.NRGBA {
	switch state {
	case "ok":
		return green
	case "bad":
		return red
	}
	return fade(white, 0.4)
}

// diffColour colours a diff line by what it is: added, taken away, a hunk's
// place, or the same as before.
func diffColour(line string) color.NRGBA {
	switch {
	case strings.HasPrefix(line, "+++"), strings.HasPrefix(line, "---"), strings.HasPrefix(line, "diff --git"):
		return fade(white, 0.5)
	case strings.HasPrefix(line, "+"):
		return green
	case strings.HasPrefix(line, "-"):
		return red
	case strings.HasPrefix(line, "@@"):
		return fade(amber, 0.85)
	}
	return fade(white, 0.78)
}

func (w *Window) drawTrace(gtx layout.Context, size image.Point, dp func(float64) int) {
	t := w.trace
	m := dp(26)
	r := image.Rect(m, m, size.X-m, size.Y-m)
	// the view sits on its own dark glass, over everything
	paint.FillShape(gtx.Ops, color.NRGBA{R: 3, G: 3, B: 5, A: 235}, clip.Rect(image.Rect(0, 0, size.X, size.Y)).Op())
	paint.FillShape(gtx.Ops, color.NRGBA{R: 10, G: 10, B: 13, A: 255}, clip.UniformRRect(r, dp(16)).Op(gtx.Ops))
	paint.FillShape(gtx.Ops, fade(white, 0.12), clip.Stroke{Path: clip.UniformRRect(r, dp(16)).Path(gtx.Ops), Width: float32(dp(1))}.Op())

	pad := dp(24)
	x, y := r.Min.X+pad, r.Min.Y+pad
	verdict, vc := "running or stopped early", fade(white, 0.5)
	if t.Passed != nil && *t.Passed {
		verdict, vc = "passed its checks", green
	} else if t.Passed != nil {
		verdict, vc = "did not pass", red
	}
	w.label(gtx, "RUN TRACE  ·  "+t.Run+"  ·  read only", x, y, r.Dx()-2*pad, 11, fade(amber, 0.9), text.Start, 1)
	w.label(gtx, verdict, x, y, r.Dx()-2*pad-dp(40), 11, vc, text.End, 1)
	w.label(gtx, t.Title, x, y+dp(20), r.Dx()-2*pad-dp(60), typeTitle+2, white, text.Start, 1)
	// close
	{
		bs := dp(28)
		off := op.Offset(image.Pt(r.Max.X-pad-bs+dp(6), y-dp(4))).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(image.Pt(bs, bs))
		w.traceClose.Layout(g, func(gtx layout.Context) layout.Dimensions {
			c := fade(white, 0.5)
			if w.traceClose.Hovered() {
				c = white
			}
			mm, s := float64(bs)/2, float64(dp(6))
			segment(gtx.Ops, point2{mm - s, mm - s}, point2{mm + s, mm + s}, float32(dp(1.5)), c)
			segment(gtx.Ops, point2{mm + s, mm - s}, point2{mm - s, mm + s}, float32(dp(1.5)), c)
			return layout.Dimensions{Size: image.Pt(bs, bs)}
		})
		off.Pop()
	}
	y += dp(62)
	paint.FillShape(gtx.Ops, fade(white, 0.08), clip.Rect(image.Rect(x, y, r.Max.X-pad, y+dp(1))).Op())
	y += dp(16)

	// the steps, top to bottom, joined by a line: the trace itself
	colW := dp(250)
	sy := y
	for i, s := range t.Steps {
		if i >= len(w.traceSteps) {
			break
		}
		h := dp(40)
		row := image.Rect(x, sy, x+colW, sy+h)
		off := op.Offset(row.Min).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(row.Size())
		w.traceSteps[i].Layout(g, func(gtx layout.Context) layout.Dimensions { return layout.Dimensions{Size: row.Size()} })
		off.Pop()
		sel := i == w.traceSel
		if sel || w.traceSteps[i].Hovered() {
			fill := fade(white, 0.04)
			if sel {
				fill = fade(amber, 0.015)
			}
			paint.FillShape(gtx.Ops, fill, clip.UniformRRect(row, dp(8)).Op(gtx.Ops))
		}
		if sel {
			paint.FillShape(gtx.Ops, fade(amber, 0.8), clip.Stroke{Path: clip.UniformRRect(row, dp(8)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
		}
		cx, cy := float64(x+dp(16)), float64(sy+h/2)
		if i+1 < len(t.Steps) && i+1 < len(w.traceSteps) {
			paint.FillShape(gtx.Ops, fade(white, 0.14), clip.Rect(image.Rect(int(cx)-dp(0.5), int(cy)+dp(6), int(cx)+dp(1), sy+h+dp(4)+h/2-dp(6))).Op())
		}
		c := traceColour(s.State)
		if s.State == "" {
			ring := image.Rect(int(cx)-dp(4), int(cy)-dp(4), int(cx)+dp(4), int(cy)+dp(4))
			paint.FillShape(gtx.Ops, c, clip.Stroke{Path: clip.Ellipse(ring).Path(gtx.Ops), Width: float32(dp(1.2))}.Op())
		} else {
			dot(gtx.Ops, cx, cy, float64(dp(4)), c)
		}
		lc := fade(white, 0.85)
		if sel {
			lc = white
		}
		w.label(gtx, s.Label, x+dp(32), sy+dp(11), colW-dp(40), 13, lc, text.Start, 1)
		sy += h + dp(4)
	}
	w.label(gtx, "Look freely: nothing here changes the run. Keep is in Coders, and asks first.", x, r.Max.Y-pad-dp(30), colW, 11, fade(white, 0.42), text.Start, 2)

	// what the run kept for the chosen step
	bx := x + colW + dp(24)
	bw := r.Max.X - pad - bx
	paint.FillShape(gtx.Ops, fade(white, 0.08), clip.Rect(image.Rect(bx-dp(12), y, bx-dp(11), r.Max.Y-pad)).Op())
	if w.traceSel >= len(t.Steps) {
		return
	}
	s := t.Steps[w.traceSel]
	kind := map[string]string{"diff": "EXACT DIFF", "output": "CHECK OUTPUT", "text": "AS THE RUN KEPT IT"}[s.Kind]
	w.label(gtx, kind, bx, y, bw, 10.5, fade(white, 0.45), text.Start, 1)
	w.label(gtx, s.Label, bx, y+dp(16), bw, 15, white, text.Start, 1)
	ty := y + dp(46)
	lines := strings.Split(strings.ReplaceAll(s.Text, "\t", "    "), "\n")
	more := 0
	if len(lines) > traceMostLines {
		more = len(lines) - traceMostLines
		lines = lines[:traceMostLines]
	}
	if more > 0 {
		lines = append(lines, "", "… and "+itoa(more)+" more lines, not shown here")
	}
	mono := s.Kind == "diff" || s.Kind == "output"
	off := op.Offset(image.Pt(bx, ty)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Exact(image.Pt(bw, r.Max.Y-pad-ty))
	list := material.List(w.th, &w.traceList)
	list.Layout(g, len(lines), func(gtx layout.Context, i int) layout.Dimensions {
		size := unit.Sp(13)
		c := fade(white, 0.85)
		if mono {
			size = unit.Sp(12)
			c = fade(white, 0.78)
			if s.Kind == "diff" {
				c = diffColour(lines[i])
			}
		}
		l := material.Label(w.th, size, lines[i])
		if lines[i] == "" {
			l.Text = " "
		}
		l.Color = c
		if mono {
			l.Font.Typeface = "Go Mono"
			l.MaxLines = 1
		}
		l.Font.Weight = font.Normal
		return layout.Inset{Bottom: unit.Dp(2)}.Layout(gtx, l.Layout)
	})
	off.Pop()
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	var b []byte
	for n > 0 {
		b = append([]byte{byte('0' + n%10)}, b...)
		n /= 10
	}
	return string(b)
}
