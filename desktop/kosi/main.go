// Kosi, native: Kosika's front door drawn by Go on the GPU, with no web view.
//
// This is a first test of a Kosi window without WebView2. Gio (gioui.org)
// draws it straight on the GPU (Direct3D 11 on Windows), and it builds as one
// .exe with no C compiler. Kosika still does the thinking:
//
//   - Kosi's body (162 cells, 7 shapes, nucleus) comes from
//     examples/front_door/kosi_orb.kos, run by Kosika's Go engine;
//   - every ask goes to Studio's /api/kosi/ask, which plans and answers with
//     Kosika's own programs (front_door.kos, the Brain, the tools).
//
// The window only turns, breathes, glows and paints, and takes the typing.
//
//	kosi                       body from the engine, asks need -studio
//	kosi -studio URL           URL is the address Studio prints (with ?token=)
//	kosi -shot kosi.png        draw one frame to a picture and stop
//
// Keys: Enter asks, F11 full screen, scroll or Ctrl+Up/Down to dive in and
// out, a click on Kosi or Ctrl+1..7 to change shape, Esc to come back.
package main

import (
	"flag"
	"fmt"
	"image"
	"image/color"
	"math"
	"os"
	"runtime"
	"strings"
	"time"

	"gioui.org/app"
	"gioui.org/f32"
	"gioui.org/font/gofont"
	"gioui.org/io/event"
	"gioui.org/io/key"
	"gioui.org/io/pointer"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
	"gioui.org/unit"
	"gioui.org/widget"
	"gioui.org/widget/material"
)

var (
	white = color.NRGBA{R: 240, G: 238, B: 232, A: 255}
	amber = color.NRGBA{R: 255, G: 176, B: 59, A: 255}
	ink   = color.NRGBA{R: 7, G: 7, B: 10, A: 255}
)

type ui struct {
	win   *app.Window
	th    *material.Theme
	ed    widget.Editor
	orbAt bool // the tag Kosi's clicks and scrolls go to

	body    *body
	status  string // what the window says while there is no body
	studio  *studio
	answers chan askResult
	lines   []string
	asking  bool

	began      time.Time
	from, to   int
	morphBegan float64
	zoom, dive float64 // shown dive, wanted dive (0..1)
	think      float64 // shown amber, eases toward asking
	last       float64
	fullscreen bool
	focused    bool
}

type askResult struct {
	lines []string
}

type loaded struct {
	b   *body
	err error
}

func main() {
	studioAddr := flag.String("studio", os.Getenv("KOSIKA_STUDIO_URL"), "Studio's address, as it prints it (http://127.0.0.1:PORT/?token=...)")
	engine := flag.String("engine", "", "path to kosika-native (found beside an install or a checkout when left out)")
	orb := flag.String("orb", "", "path to kosi_orb.kos (found in an install or a checkout when left out)")
	shot := flag.String("shot", "", "draw one frame into this PNG and stop (a check that drawing works)")
	shotAsk := flag.String("shot-text", "", "with -shot: text to show typed in the box")
	shotShape := flag.Int("shot-shape", 0, "with -shot: shape number 0..6")
	shotZoom := flag.Float64("shot-zoom", 0, "with -shot: dive 0..1")
	shotThink := flag.Float64("shot-think", 0, "with -shot: amber 0..1")
	size := flag.String("size", "1100x760", "window or picture size, WIDTHxHEIGHT")
	full := flag.Bool("fullscreen", false, "open full screen")
	flag.Parse()

	var w, h int
	if _, err := fmt.Sscanf(*size, "%dx%d", &w, &h); err != nil || w < 200 || h < 200 {
		w, h = 1100, 760
	}
	u := newUI()
	if *studioAddr != "" {
		st, err := parseStudio(*studioAddr)
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(2)
		}
		u.studio = st
	}
	load := func() loaded {
		if u.studio != nil {
			b, err := bodyFromStudio(u.studio)
			if err == nil && b.check() == "" {
				return loaded{b: b}
			}
		}
		e, o := findEngine(*engine), findOrb(*orb)
		if e == "" {
			return loaded{err: fmt.Errorf("Kosika's engine (kosika-native) was not found; give it with -engine")}
		}
		if o == "" {
			return loaded{err: fmt.Errorf("kosi_orb.kos was not found; give it with -orb")}
		}
		b, err := bodyFromEngine(e, o, dataDir())
		return loaded{b: b, err: err}
	}

	if *shot != "" {
		got := load()
		if got.err != nil {
			fmt.Fprintln(os.Stderr, got.err)
			os.Exit(1)
		}
		u.body = got.b
		u.from, u.to, u.morphBegan = *shotShape, *shotShape, -10
		u.zoom, u.dive = *shotZoom, *shotZoom
		u.think = *shotThink
		u.ed.SetText(*shotAsk)
		if *shotThink > 0 {
			u.lines = []string{"Kosi is thinking: Kosika plans the ask with the Brain..."}
		}
		if err := screenshot(u, w, h, *shot); err != nil {
			fmt.Fprintln(os.Stderr, "could not draw:", err)
			os.Exit(1)
		}
		fmt.Println("drew", *shot)
		return
	}

	go func() {
		win := new(app.Window)
		win.Option(app.Title("Kosi"), app.Size(unit.Dp(w), unit.Dp(h)), app.MinSize(unit.Dp(420), unit.Dp(420)))
		if *full {
			win.Option(app.Fullscreen.Option())
		}
		u.win = win
		bodies := make(chan loaded, 1)
		go func() { bodies <- load(); win.Invalidate() }()
		if err := u.run(bodies); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		os.Exit(0)
	}()
	app.Main()
}

func newUI() *ui {
	th := material.NewTheme()
	th.Shaper = text.NewShaper(text.WithCollection(gofont.Collection()))
	th.Palette.Fg = white
	th.Palette.Bg = ink
	th.Palette.ContrastBg = amber
	u := &ui{th: th, began: time.Now(), answers: make(chan askResult, 4), status: "Kosika is building Kosi's body..."}
	u.ed.SingleLine = true
	u.ed.Submit = true
	return u
}

func (u *ui) run(bodies chan loaded) error {
	var ops op.Ops
	for {
		switch e := u.win.Event().(type) {
		case app.DestroyEvent:
			return e.Err
		case app.ConfigEvent:
			u.fullscreen = e.Config.Mode == app.Fullscreen
		case app.FrameEvent:
			select {
			case got := <-bodies:
				if got.err != nil {
					u.status = "Kosi's body could not be built: " + got.err.Error()
				} else {
					u.body = got.b
				}
			default:
			}
			select {
			case r := <-u.answers:
				u.lines, u.asking = r.lines, false
			default:
			}
			gtx := app.NewContext(&ops, e)
			u.events(gtx)
			u.layout(gtx, time.Since(u.began).Seconds())
			gtx.Execute(op.InvalidateCmd{})
			e.Frame(gtx.Ops)
		}
	}
}

// events handles keys, clicks, scrolls and the box's Enter.
func (u *ui) events(gtx layout.Context) {
	if !u.focused {
		gtx.Execute(key.FocusCmd{Tag: &u.ed})
		u.focused = true
	}
	for {
		ev, ok := u.ed.Update(gtx)
		if !ok {
			break
		}
		if s, ok := ev.(widget.SubmitEvent); ok {
			u.ask(strings.TrimSpace(s.Text))
		}
	}
	filters := []event.Filter{
		key.Filter{Name: key.NameF11},
		key.Filter{Name: key.NameEscape},
		key.Filter{Name: key.NameUpArrow, Required: key.ModShortcut},
		key.Filter{Name: key.NameDownArrow, Required: key.ModShortcut},
		pointer.Filter{Target: &u.orbAt, Kinds: pointer.Press | pointer.Scroll, ScrollY: pointer.ScrollRange{Min: -1000, Max: 1000}},
	}
	for i := 1; i <= 7; i++ {
		filters = append(filters, key.Filter{Name: key.Name(fmt.Sprint(i)), Required: key.ModShortcut})
	}
	for {
		ev, ok := gtx.Event(filters...)
		if !ok {
			break
		}
		switch e := ev.(type) {
		case key.Event:
			if e.State != key.Press {
				continue
			}
			switch e.Name {
			case key.NameF11:
				u.toggleFullscreen()
			case key.NameEscape:
				if u.dive > 0 {
					u.dive = 0
				} else if u.fullscreen {
					u.toggleFullscreen()
				}
			case key.NameUpArrow:
				u.dive = math.Min(1, u.dive+0.25)
			case key.NameDownArrow:
				u.dive = math.Max(0, u.dive-0.25)
			default:
				if n := int(e.Name[0] - '1'); len(e.Name) == 1 && n >= 0 && n < 7 {
					u.shape(n)
				}
			}
		case pointer.Event:
			switch e.Kind {
			case pointer.Press:
				u.shape((u.to + 1) % 7)
				gtx.Execute(key.FocusCmd{Tag: &u.ed})
			case pointer.Scroll:
				// one wheel notch is 120 on Windows and 10 on X11; each notch
				// dives a sixth of the way
				notch := 10.0
				if runtime.GOOS == "windows" {
					notch = 120
				}
				u.dive = math.Max(0, math.Min(1, u.dive-float64(e.Scroll.Y)/notch/6))
			}
		}
	}
}

func (u *ui) toggleFullscreen() {
	if u.win == nil {
		return
	}
	if u.fullscreen {
		u.win.Option(app.Windowed.Option())
	} else {
		u.win.Option(app.Fullscreen.Option())
	}
}

func (u *ui) shape(n int) {
	if u.body == nil || n >= len(u.body.Shapes) || n == u.to {
		return
	}
	u.from, u.to = u.to, n
	u.morphBegan = u.last
}

func (u *ui) ask(q string) {
	if q == "" || u.asking {
		return
	}
	u.ed.SetText("")
	u.asking = true
	if u.studio == nil {
		u.asking = false
		u.lines = []string{"Asked: " + q, "Kosi needs Studio to answer: open this window with -studio and the address Studio prints."}
		return
	}
	u.lines = []string{"Asked: " + q, "Kosi is thinking: Kosika plans the ask with the Brain..."}
	st, win := u.studio, u.win
	go func() {
		a, err := st.ask(q)
		var lines []string
		if err != nil {
			lines = []string{"Asked: " + q, err.Error()}
		} else {
			lines = append([]string{"Asked: " + q}, a.lines()...)
		}
		u.answers <- askResult{lines: lines}
		if win != nil {
			win.Invalidate()
		}
	}()
}

// layout draws one frame at time t (seconds).
func (u *ui) layout(gtx layout.Context, t float64) {
	dt := math.Min(0.1, math.Max(0, t-u.last))
	u.last = t
	want := 0.0
	if u.asking {
		want = 1
	}
	u.think += (want - u.think) * math.Min(1, dt*3)
	u.zoom += (u.dive - u.zoom) * math.Min(1, dt*4)

	size := gtx.Constraints.Max
	paint.FillShape(gtx.Ops, ink, clip.Rect{Max: size}.Op())

	W, H := float64(size.X), float64(size.Y)
	// Kosi sits a little above the middle; in a dive it fills the window
	cy := lerp(0.42, 0.5, ease(u.zoom))

	// the orb takes clicks and scrolls
	area := clip.Rect{Max: size}.Push(gtx.Ops)
	event.Op(gtx.Ops, &u.orbAt)
	area.Pop()

	if u.body == nil {
		u.label(gtx, u.status, 0, int(H*0.42), size.X, 16, white, text.Middle)
		u.spinner(gtx, W/2, H*0.42-60, t)
	} else {
		v := view{Time: t, From: u.from, To: u.to, Morph: (t - u.morphBegan) / 0.9, Zoom: u.zoom, Thinking: u.think, W: W, H: H, CenterY: cy}
		paintFrame(gtx.Ops, build(u.body, v), u.think)
	}

	// the one box, centred under Kosi
	unitPx := gtx.Dp(unit.Dp(1))
	boxW := int(math.Min(620*float64(unitPx), W-48))
	boxH := 52 * unitPx
	boxX := (size.X - boxW) / 2
	boxY := int(H * 0.76)
	if u.zoom > 0.6 {
		boxY = size.Y - boxH - 70*unitPx
	}
	r := image.Rect(boxX, boxY, boxX+boxW, boxY+boxH)
	rr := boxH / 2
	paint.FillShape(gtx.Ops, color.NRGBA{R: 16, G: 16, B: 22, A: 235}, clip.UniformRRect(r, rr).Op(gtx.Ops))
	edge := mix(color.NRGBA{R: 240, G: 238, B: 232, A: 90}, color.NRGBA{R: 255, G: 176, B: 59, A: 200}, u.think)
	paint.FillShape(gtx.Ops, edge, clip.Stroke{Path: clip.UniformRRect(r, rr).Path(gtx.Ops), Width: float32(1.5 * float64(unitPx))}.Op())
	{
		pad := 22 * unitPx
		off := op.Offset(image.Pt(boxX+pad, boxY+(boxH-22*unitPx)/2)).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(image.Pt(boxW-2*pad, 22*unitPx))
		ed := material.Editor(u.th, &u.ed, "Ask Kosi anything")
		ed.TextSize = unit.Sp(17)
		ed.Color = white
		ed.HintColor = color.NRGBA{R: 240, G: 238, B: 232, A: 110}
		ed.SelectionColor = color.NRGBA{R: 255, G: 176, B: 59, A: 90}
		ed.Layout(g)
		off.Pop()
	}

	// the answer, under the box
	y := boxY + boxH + 18*unitPx
	for i, line := range u.lines {
		if i >= 7 || y > size.Y-40*unitPx {
			break
		}
		c := color.NRGBA{R: 240, G: 238, B: 232, A: 200}
		if i == 0 {
			c.A = 120
		}
		u.label(gtx, line, boxX, y, boxW, 13, c, text.Start)
		y += 20 * unitPx
	}

	hint := "Enter asks · F11 full screen · scroll to dive · click Kosi to change shape · Esc back"
	u.label(gtx, hint, 0, size.Y-28*unitPx, size.X, 11, color.NRGBA{R: 240, G: 238, B: 232, A: 80}, text.Middle)
	name := "Kosi"
	if u.body != nil {
		name += " · " + u.body.Shapes[clampIndex(u.to, len(u.body.Shapes))].Name + " · drawn natively, body by Kosika"
	}
	u.label(gtx, name, 20*unitPx, 16*unitPx, size.X, 12, color.NRGBA{R: 240, G: 238, B: 232, A: 110}, text.Start)
}

func (u *ui) label(gtx layout.Context, s string, x, y, w int, sp float32, c color.NRGBA, align text.Alignment) {
	off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Constraints{Min: image.Pt(w, 0), Max: image.Pt(w, gtx.Constraints.Max.Y)}
	l := material.Label(u.th, unit.Sp(sp), s)
	l.Color = c
	l.Alignment = align
	l.MaxLines = 1
	l.Layout(g)
	off.Pop()
}

func (u *ui) spinner(gtx layout.Context, x, y, t float64) {
	for i := 0; i < 12; i++ {
		a := t*2 + float64(i)*math.Pi/6
		alpha := uint8(40 + 200*math.Pow(0.5+0.5*math.Cos(float64(i)*math.Pi/6), 4))
		dot(gtx.Ops, x+math.Cos(a)*18, y+math.Sin(a)*18, 2.5, color.NRGBA{R: 240, G: 238, B: 232, A: alpha})
	}
}

// paintFrame draws Kosi: glow, far walls, nucleus, near walls, sparks.
func paintFrame(ops *op.Ops, f frame, think float64) {
	// a soft glow behind the orb, amber while thinking
	glow := mix(color.NRGBA{R: 240, G: 238, B: 232, A: 255}, amber, think)
	for i := 8; i >= 1; i-- {
		r := f.Radius * (1 + float64(i)*0.035)
		c := glow
		c.A = uint8(1 + 3*think)
		dot(ops, f.Center.X, f.Center.Y, r, c)
	}
	for _, fc := range f.Faces {
		if fc.Front {
			continue
		}
		c := white
		c.A = uint8(28 * fc.Fade)
		stroke(ops, fc.Pts, 1, c)
	}
	for _, l := range f.Nucleus {
		c := mix(color.NRGBA{R: 240, G: 238, B: 232, A: 70}, color.NRGBA{R: 255, G: 176, B: 59, A: 170}, think)
		segment(ops, l.A, l.B, 1.2, c)
	}
	for _, fc := range f.Faces {
		if !fc.Front {
			continue
		}
		body := color.NRGBA{R: uint8(10 + 26*fc.Shade), G: uint8(10 + 26*fc.Shade), B: uint8(13 + 28*fc.Shade), A: uint8(225 * fc.Fade)}
		fill(ops, fc.Pts, body)
		if fc.Fire > 0.02 {
			a := amber
			a.A = uint8(math.Min(255, 200*fc.Fire*fc.Fade))
			fill(ops, fc.Pts, a)
		}
		line := mix(color.NRGBA{R: 240, G: 238, B: 232, A: uint8((90 + 150*fc.Shade) * fc.Fade)}, amber, fc.Fire)
		line.A = uint8((90 + 150*fc.Shade) * fc.Fade)
		stroke(ops, fc.Pts, 1.3, line)
		node := white
		node.A = uint8(120 * fc.Shade * fc.Fade)
		dot(ops, fc.Node.X, fc.Node.Y, 1.4, node)
	}
}

func mix(a, b color.NRGBA, t float64) color.NRGBA {
	t = math.Max(0, math.Min(1, t))
	return color.NRGBA{
		R: uint8(lerp(float64(a.R), float64(b.R), t)),
		G: uint8(lerp(float64(a.G), float64(b.G), t)),
		B: uint8(lerp(float64(a.B), float64(b.B), t)),
		A: uint8(lerp(float64(a.A), float64(b.A), t)),
	}
}

func polyPath(ops *op.Ops, pts []point2) clip.PathSpec {
	var p clip.Path
	p.Begin(ops)
	p.MoveTo(f32.Pt(float32(pts[0].X), float32(pts[0].Y)))
	for _, q := range pts[1:] {
		p.LineTo(f32.Pt(float32(q.X), float32(q.Y)))
	}
	p.Close()
	return p.End()
}

func fill(ops *op.Ops, pts []point2, c color.NRGBA) {
	if len(pts) < 3 {
		return
	}
	paint.FillShape(ops, c, clip.Outline{Path: polyPath(ops, pts)}.Op())
}

func stroke(ops *op.Ops, pts []point2, width float32, c color.NRGBA) {
	if len(pts) < 2 || c.A == 0 {
		return
	}
	paint.FillShape(ops, c, clip.Stroke{Path: polyPath(ops, pts), Width: width}.Op())
}

func segment(ops *op.Ops, a, b point2, width float32, c color.NRGBA) {
	var p clip.Path
	p.Begin(ops)
	p.MoveTo(f32.Pt(float32(a.X), float32(a.Y)))
	p.LineTo(f32.Pt(float32(b.X), float32(b.Y)))
	paint.FillShape(ops, c, clip.Stroke{Path: p.End(), Width: width}.Op())
}

func dot(ops *op.Ops, x, y, r float64, c color.NRGBA) {
	rect := image.Rect(int(x-r), int(y-r), int(x+r), int(y+r))
	paint.FillShape(ops, c, clip.Ellipse(rect).Op(ops))
}
