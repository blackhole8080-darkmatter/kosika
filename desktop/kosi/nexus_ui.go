package kosi

// Nexus's side of the window: the hologram in the middle, this computer on
// the left, what happened on the right, and the ask bar below. The plan, the
// parts, the approval card and the run trace are the ones Kosi uses.

import (
	"fmt"
	"image"
	"image/color"
	"math"
	"sort"
	"time"

	"gioui.org/f32"
	"gioui.org/font"
	"gioui.org/io/event"
	"gioui.org/io/key"
	"gioui.org/io/pointer"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
	"gioui.org/unit"
	"gioui.org/widget/material"
)

// nexusEvents turns the hologram by dragging, flies closer by scrolling and
// opens a part when its sphere is clicked.
func (w *Window) nexusEvents(gtx layout.Context) {
	w.triesEvents(gtx)
	for {
		ev, ok := gtx.Event(pointer.Filter{Target: &w.nx.tag,
			Kinds:   pointer.Press | pointer.Drag | pointer.Release | pointer.Move | pointer.Leave | pointer.Cancel | pointer.Scroll,
			ScrollY: pointer.ScrollRange{Min: -1000, Max: 1000}})
		if !ok {
			return
		}
		e, ok := ev.(pointer.Event)
		if !ok {
			continue
		}
		reach := float64(gtx.Dp(8))
		w.nx.mx, w.nx.my = float64(e.Position.X), float64(e.Position.Y)
		w.nx.over = e.Kind != pointer.Leave && e.Kind != pointer.Cancel
		switch e.Kind {
		case pointer.Move:
			w.nx.hover = spotAt(w.nx.spots, float64(e.Position.X), float64(e.Position.Y), reach)
		case pointer.Leave:
			w.nx.hover = -1
		case pointer.Press:
			w.nx.dragging, w.nx.moved = true, false
			w.nx.px, w.nx.py = e.Position.X, e.Position.Y
			w.nx.hover = spotAt(w.nx.spots, float64(e.Position.X), float64(e.Position.Y), reach)
		case pointer.Drag:
			dx, dy := float64(e.Position.X-w.nx.px), float64(e.Position.Y-w.nx.py)
			if !w.nx.moved && math.Hypot(dx, dy) < float64(gtx.Dp(4)) {
				continue // a click with a shaky hand is still a click
			}
			w.nx.moved = true
			k := 0.006 / float64(gtx.Metric.PxPerDp)
			w.nx.yaw += dx * k
			w.nx.pitch = math.Max(-1.2, math.Min(1.2, w.nx.pitch+dy*k))
			w.nx.px, w.nx.py = e.Position.X, e.Position.Y
		case pointer.Release:
			if w.nx.dragging && !w.nx.moved && w.nx.hover >= 0 {
				p := partNames[w.nx.hover]
				w.openPart(p.View, p.Name)
			}
			if w.nx.moved {
				w.nx.hover = -1 // a turn may end away from where it began
			}
			w.nx.dragging = false
			gtx.Execute(key.FocusCmd{Tag: &w.ed})
		case pointer.Cancel:
			w.nx.dragging = false
		case pointer.Scroll:
			w.dive = math.Max(0, math.Min(1, w.dive-float64(e.Scroll.Y)/wheelNotch()/6))
		}
	}
}

// say is label with a weight.
func (w *Window) say(gtx layout.Context, s string, x, y, width int, sp float32, weight font.Weight, c color.NRGBA, align text.Alignment, lines int) {
	defer op.Offset(image.Pt(x, y)).Push(gtx.Ops).Pop()
	gtx.Constraints = layout.Constraints{Min: image.Pt(width, 0), Max: image.Pt(width, gtx.Constraints.Max.Y)}
	l := material.Label(w.th, unit.Sp(sp), s)
	l.Font.Weight = weight
	l.Color, l.Alignment, l.MaxLines = c, align, lines
	l.Layout(gtx)
}

// drawNexus is Nexus's whole window. The easing was done by layout.
func (w *Window) drawNexus(gtx layout.Context, t, areaW, H float64, wide bool, dp func(float64) int) {
	now := time.Now()
	w.keepLog(now)
	size := gtx.Constraints.Max
	W := float64(size.X)
	px := float64(gtx.Metric.PxPerDp)

	// the columns need room beside the hologram
	left, right := 0, 0
	if areaW >= float64(dp(820)) {
		left = dp(232)
	}
	if areaW >= float64(dp(1060)) && w.panelOpen < 0.05 {
		right = dp(248)
	}
	f := ease(w.focus)
	making := w.ans == nil && len(w.tries()) > 0
	talks := w.ans != nil || making
	// on a wide window an answer opens beside the hologram, else below it
	beside := areaW-float64(left) >= float64(dp(900)) && w.panelOpen < 0.05
	midX, midW := left, int(areaW)-left-right
	boxW := min(dp(720), midW-dp(40))
	boxX := midX + (midW-boxW)/2
	boxH := dp(24) + w.askHeight(gtx, boxW-dp(100), dp)
	boxY := int(H) - dp(34) - boxH
	lineY := boxY - dp(74)

	var card op.CallOp
	var cardAt image.Rectangle
	stageX0, stageX1 := float64(midX), float64(midX+midW)
	if talks && w.focus > 0.02 {
		cardW, most := boxW, boxY-dp(300)
		if beside {
			cardW, most = min(dp(620), (int(areaW)-left)*54/100), lineY-dp(110)
		}
		rec := op.Record(gtx.Ops)
		cardH := 0
		if making {
			cardH = w.drawTries(gtx, t, 0, 0, cardW-dp(36), most, dp) + dp(26)
		} else {
			cardH = w.drawPlan(gtx, t, 0, 0, cardW-dp(36), most, dp) + dp(26)
		}
		card = rec.Stop()
		if beside {
			x := int(areaW) - dp(36) - cardW
			y := dp(70) + max(0, (lineY-dp(90)-cardH)/2)
			cardAt = image.Rect(x, y, x+cardW, y+cardH)
			stageX1 = lerp(stageX1, float64(x-dp(6)), f)
		} else {
			y := boxY - dp(12) - cardH
			cardAt = image.Rect(boxX, y, boxX+boxW, y+cardH)
			lineY -= int(float64(cardH+dp(6)) * f)
		}
	}
	stageTop, stageFoot := float64(dp(48)), float64(lineY-dp(8))
	boot := w.nx.boot(t)
	v := holoView{Time: t, Yaw: w.nx.yaw, Pitch: w.nx.pitch, Near: w.zoom, Think: w.think, Turned: w.nx.turned, Spun: w.nx.spun,
		Boot: boot, Form: w.nx.form, Lit: w.litParts(), Shares: w.nx.gauges.shares(), PX: px}
	v.fit(stageX0+float64(dp(10)), stageTop, stageX1-float64(dp(10)), stageFoot)
	if w.nx.over && !w.nx.dragging {
		v.MX, v.MY, v.Reach = w.nx.mx, w.nx.my, 0.42*v.R
	}

	// the stage: blue-black, lit from the core
	paint.FillShape(gtx.Ops, ink, clip.Rect{Max: size}.Op())
	paintPicture(gtx.Ops, bluePool(), v.CX, v.CY, math.Max(areaW, H)*0.72)
	grid, step := fade(gold, 0.016), dp(48) // a fine grid over the whole window
	for x := size.X / 2 % step; x < size.X; x += step {
		paint.FillShape(gtx.Ops, grid, clip.Rect(image.Rect(x, 0, x+1, size.Y)).Op())
	}
	for y := size.Y / 2 % step; y < size.Y; y += step {
		paint.FillShape(gtx.Ops, grid, clip.Rect(image.Rect(0, y, size.X, y+1)).Op())
	}
	sky := buildSky(w.sky, view{Time: t, W: areaW, H: H, FullW: W, CenterY: 0.4, Thinking: w.think})
	var dust []point2 // only the stars: the web and the galaxies are Kosi's
	for _, s := range sky.Stars {
		if s.Bright > 0.3 {
			dust = append(dust, s.P)
		}
	}
	squares(gtx.Ops, dust, 0.6*px, fade(goldPale, 0.32))

	// the hologram takes the pointer over the whole stage
	stageAt := image.Rect(int(stageX0), 0, int(stageX1), int(stageFoot)+dp(26))
	area := clip.Rect(stageAt).Push(gtx.Ops)
	event.Op(gtx.Ops, &w.nx.tag)
	if w.nx.hover >= 0 {
		pointer.CursorPointer.Add(gtx.Ops)
	} else {
		pointer.CursorGrab.Add(gtx.Ops)
	}
	area.Pop()
	switch {
	case w.nx.body != nil && v.R > 12:
		w.nx.field.fit(stageAt.Dx(), stageAt.Dy())
		in := v // the field starts at the stage's corner
		in.CX, in.MX = v.CX-stageX0, v.MX-stageX0
		w.nx.spots = paintHologram(&w.nx.field, w.nx.body, &in)
		for i := range w.nx.spots {
			w.nx.spots[i].X += stageX0
		}
		w.nx.field.show(gtx.Ops, stageAt.Min)
		w.nameSpots(gtx, &v, image.Rect(int(stageX0)+dp(6), dp(20), int(stageX1)-dp(6), int(stageFoot)), dp)
	case w.nx.problem != "":
		w.say(gtx, w.nx.problem, midX+dp(20), int(v.CY), midW-dp(40), 14, font.Normal, red, text.Middle, 3)
	case w.nx.body == nil:
		w.spinner(gtx, v.CX, v.CY, t)
	}

	// what Nexus says, then the ask bar
	line, quiet := w.nexusSays(now, t)
	if line != w.nx.line {
		w.nx.line, w.nx.lineAt = line, t
	}
	func() { // the words open from the middle
		half := int(float64(boxW/2) * math.Min(stage(t-w.nx.lineAt, 0, 0.55), stage(boot, 0.5, 0.9)))
		defer clip.Rect(image.Rect(boxX+boxW/2-half, lineY-dp(4), boxX+boxW/2+half, lineY+dp(36))).Push(gtx.Ops).Pop()
		w.say(gtx, line, boxX, lineY, boxW, 25, font.Light, white, text.Middle, 1)
	}()
	quick := quickParts(w.ed.Text())
	switch {
	case len(quick) > 0 && w.waiting == "":
		w.drawQuick(gtx, quick, boxX, boxW, lineY+dp(37), dp)
	case w.need > 0 && w.pending == nil && w.studio != nil && w.ans == nil && !w.asking && w.errLine == "" && w.health.studio && (w.health.ollama || w.health.router):
		w.nudge(gtx, &w.briefBtn, boxX, lineY+dp(35), boxW, quiet, "Open the briefing", dp)
	case quiet != "":
		c := muted
		if w.errLine != "" {
			c = red
		}
		w.say(gtx, quiet, boxX, lineY+dp(38), boxW, 14, font.Normal, fade(c, float64(c.A)/255*stage(boot, 0.6, 1)), text.Middle, 1)
	}
	if !cardAt.Empty() {
		if making && w.nx.cardAsk != w.askAt {
			w.nx.cardAsk, w.nx.cardAt = w.askAt, t
		}
		if w.nx.cardFor != w.ans {
			if w.nx.cardFor = w.ans; w.nx.cardAsk != w.askAt { // else it is open already
				w.nx.cardAt = t
			}
		}
		opening(gtx.Ops, cardAt, stage(t-w.nx.cardAt, 0.15, 0.85), px, func() {
			w.plate(gtx, cardAt, dp)
			defer op.Offset(cardAt.Min.Add(image.Pt(dp(18), dp(14)))).Push(gtx.Ops).Pop()
			card.Add(gtx.Ops)
		})
	}
	if w.waiting == "" {
		w.nexusBox(gtx, image.Rect(boxX, boxY, boxX+boxW, boxY+boxH), dp)
	}

	// the columns
	if left > 0 {
		w.drawReadings(gtx, now, dp(28), dp(22), left-dp(44), stage(boot, 0.45, 1), dp)
	} else {
		w.say(gtx, now.Format("15:04"), dp(28), dp(16), dp(120), 22, font.Light, white, text.Start, 1)
	}
	logUp := stage(boot, 0.45, 1)
	if talks && beside {
		logUp *= 1 - f // the answer takes its place
	}
	if right > 0 && logUp > 0.01 {
		op := paint.PushOpacity(gtx.Ops, float32(logUp))
		w.drawLog(gtx, int(areaW)-right+dp(12), dp(66), right-dp(40), boxY+boxH, dp)
		op.Pop()
	}
	func() {
		defer op.Offset(image.Pt(int(areaW)-dp(36)-dp(86), dp(20))).Push(gtx.Ops).Pop()
		w.smallButton(gtx, &w.nx.btn, "Call Kosi", gold, 1)
	}()
	// where the talk goes, beside it
	cx := int(areaW) - dp(36) - dp(86) - dp(14) - dp(132)
	w.chatSwitch(gtx, cx, dp(20), max(left, cx-dp(120)), dp(50), dp(380))
}

// plate is Nexus's panel: dark glass bordered in white light.
func (w *Window) plate(gtx layout.Context, r image.Rectangle, dp func(float64) int) {
	w.glass(gtx, r, dp(14))
	lightBorder(gtx.Ops, r, float64(dp(14)), float64(gtx.Metric.PxPerDp), 0.8, 1, w.nx.turned/13, 1, whiteLight)
}

// glass fills a panel's shape, its cut corners left out.
func (w *Window) glass(gtx layout.Context, r image.Rectangle, cut int) {
	var p clip.Path
	p.Begin(gtx.Ops)
	line := lightPath(r, float64(cut))
	p.MoveTo(f32.Pt(float32(line[0].X), float32(line[0].Y)))
	for _, q := range line[1:] {
		p.LineTo(f32.Pt(float32(q.X), float32(q.Y)))
	}
	paint.FillShape(gtx.Ops, glassFill, clip.Outline{Path: p.End()}.Op())
}

// askHeight is how tall the typed ask is: one line, up to six.
func (w *Window) askHeight(gtx layout.Context, width int, dp func(float64) int) int {
	defer op.Record(gtx.Ops).Stop()
	gtx.Constraints = layout.Constraints{Max: image.Pt(width, 1<<20)}
	l := material.Label(w.th, unit.Sp(18), w.ed.Text())
	l.MaxLines = 6
	return max(dp(26), l.Layout(gtx).Size.Y)
}

func (w *Window) nexusBox(gtx layout.Context, r image.Rectangle, dp func(float64) int) {
	w.glass(gtx, r, dp(12))
	lightBorder(gtx.Ops, r, float64(dp(12)), float64(gtx.Metric.PxPerDp), 1, stage(w.nx.boot(w.last), 0.4, 0.95), w.nx.turned/8, 1, mix(whiteLight, gold, 0.8*w.think))
	w.say(gtx, "Enter", r.Max.X-dp(70), r.Min.Y+dp(16), dp(52), 13, font.Normal, muted, text.End, 1)
	defer op.Offset(image.Pt(r.Min.X+dp(18), r.Min.Y+dp(12))).Push(gtx.Ops).Pop()
	gtx.Constraints = layout.Exact(image.Pt(r.Dx()-dp(100), r.Dy()-dp(24)))
	ed := material.Editor(w.th, &w.ed, "Ask Nexus")
	ed.TextSize = unit.Sp(18)
	ed.Color, ed.HintColor, ed.SelectionColor = white, muted, fade(gold, 0.35)
	ed.Layout(gtx)
}

// nameSpots writes each part's name under its sphere: the ones in use first,
// then from the front to the back, and none over another.
func (w *Window) nameSpots(gtx layout.Context, v *holoView, in image.Rectangle, dp func(float64) int) {
	order := make([]int, len(w.nx.spots))
	for i := range order {
		order[i] = i
	}
	rank := func(i int) float64 { return 10*v.Lit[i] + w.nx.spots[i].Z }
	sort.SliceStable(order, func(a, b int) bool { return rank(order[a]) > rank(order[b]) })
	var taken []image.Rectangle
	h := dp(18)
	for _, i := range order {
		s, lit := w.nx.spots[i], v.Lit[i]
		up := stage(v.Boot, 0.7, 1)
		if up < 0.02 || s.R < 4 || lit < 0.1 && v.R < 125*v.PX { // a small hologram names only what is in use
			continue
		}
		name := partNames[i].Name
		width := dp(16) + int(float64(len(name))*7*float64(dp(1)))
		x, y := int(s.X)-width/2, int(s.Y+s.R)+dp(5)
		r := image.Rect(x, y, x+width, y+h)
		if !r.In(in) {
			continue
		}
		free := true
		for _, o := range taken {
			free = free && !r.Overlaps(o)
		}
		if !free {
			continue
		}
		// a name behind the large sphere is left to the sphere
		if s.Z < 0 && math.Hypot(float64(x+width/2)-v.CX, float64(y+h/2)-v.CY) < 1.02*v.R && lit < 0.1 {
			continue
		}
		taken = append(taken, r)
		a := up * math.Max(lit, 0.38+0.4*share(0.5+s.Z/3))
		if lit > 0.05 {
			paint.FillShape(gtx.Ops, fade(ink, 0.6*lit), clip.Rect(r).Op())
		}
		w.say(gtx, name, x, y, width, 13, font.Medium, fade(mix(gold, white, lit), a), text.Middle, 1)
	}
}

// drawReadings is the left column: the time, this computer, and what is
// connected. A thing that could not be read says so instead of showing 0.
func (w *Window) drawReadings(gtx layout.Context, now time.Time, x, y, width int, up float64, dp func(float64) int) {
	if up < 1 {
		defer paint.PushOpacity(gtx.Ops, float32(up)).Pop()
	}
	w.say(gtx, now.Format("15:04"), x, y, width, 46, font.Light, white, text.Start, 1)
	w.say(gtx, now.Format("Monday, 2 January"), x, y+dp(58), width, 14, font.Normal, muted, text.Start, 1)
	y += dp(104)
	w.say(gtx, "This computer", x, y, width, 14, font.Medium, gold, text.Start, 1)
	y += dp(26)
	g := w.nx.gauges
	row := func(name, value string, share float64) {
		c := gold
		if share > 0.9 && name != "Battery" || name == "Battery" && share >= 0 && share < 0.15 {
			c = amber
		}
		w.say(gtx, name, x, y, width, 13, font.Normal, muted, text.Start, 1)
		w.say(gtx, value, x, y, width, 13, font.Medium, white, text.End, 1)
		y += dp(20)
		paint.FillShape(gtx.Ops, fade(gold, 0.16), clip.Rect(image.Rect(x, y, x+width, y+dp(2))).Op())
		if share > 0 {
			paint.FillShape(gtx.Ops, c, clip.Rect(image.Rect(x, y, x+int(float64(width)*math.Min(1, share)), y+dp(2))).Op())
		}
		y += dp(12)
	}
	known := func(share float64, s string) string {
		switch {
		case !g.Read:
			return "Reading"
		case share < 0:
			return "Not known"
		}
		return s
	}
	cpuName := known(g.CPU, fmt.Sprintf("%d%%", int(g.CPU*100+0.5)))
	if g.First { // a load is worked out between two readings
		cpuName = "Reading"
	}
	row("Processor", cpuName, g.CPU)
	if n := len(w.nx.cpu); n > 1 { // the last minute
		hgt := float64(dp(30))
		pts := make([]point2, n)
		for i, c := range w.nx.cpu {
			pts[i] = point2{float64(x) + float64(width)*float64(30-n+i)/29, float64(y) + hgt*(1-c)}
		}
		strokeOpen(gtx.Ops, pts, float32(dp(1.4)), fade(gold, 0.85))
		y += int(hgt) + dp(12)
	}
	row("Memory", known(g.Mem, fmt.Sprintf("%.1f of %.0f GB", g.MemUsed, g.MemAll)), g.Mem)
	if !g.Read || g.Battery >= 0 { // a computer with no battery has no row for it
		s := fmt.Sprintf("%d%%", int(g.Battery*100+0.5))
		if g.Charging {
			s += ", charging"
		}
		row("Battery", known(g.Battery, s), g.Battery)
	}
	y += dp(14)
	w.say(gtx, "Connected", x, y, width, 14, font.Medium, gold, text.Start, 1)
	y += dp(26)
	h := w.health
	for _, s := range []struct {
		name string
		on   bool
	}{{"Studio", h.studio}, {"Ollama", h.ollama}, {"Model router", h.router}} {
		word, c := "Off", amber
		switch {
		case w.studio == nil && s.name == "Studio":
			word = "Not started"
		case !h.checked || (!h.studio && s.name != "Studio"):
			word, c = "Not known", muted
		case s.on:
			word, c = "On", gold
		}
		w.say(gtx, s.name, x, y, width, 13, font.Normal, muted, text.Start, 1)
		w.say(gtx, word, x, y, width, 13, font.Medium, c, text.End, 1)
		y += dp(23)
	}
	if h.studio && h.mind != nil { // outside agent software, beside Kosika
		word, c := "Off", amber
		if h.mind.Ready {
			word, c = "On", gold
		}
		w.say(gtx, "Own mind", x, y, width, 13, font.Normal, muted, text.Start, 1)
		w.say(gtx, word, x, y, width, 13, font.Medium, c, text.End, 1)
		y += dp(23)
	}
	if h.studio && h.ollama {
		w.say(gtx, "Models here", x, y, width, 13, font.Normal, muted, text.Start, 1)
		w.say(gtx, fmt.Sprint(h.models), x, y, width, 13, font.Medium, white, text.End, 1)
	}
}

// drawLog is the right column: what happened since Nexus came up, newest
// first, with its time.
func (w *Window) drawLog(gtx layout.Context, x, y, width, bottom int, dp func(float64) int) {
	w.say(gtx, "Since you opened this", x, y, width, 14, font.Medium, gold, text.Start, 1)
	y += dp(26)
	if len(w.nx.log) == 0 {
		w.say(gtx, "Nothing yet. Asks, answers and anything you approve are listed here.", x, y, width, 13, font.Normal, muted, text.Start, 4)
		y += dp(56)
		w.say(gtx, "Click a sphere to open that part of Studio. Drag to turn the hologram, scroll to fly closer.", x, y, width, 13, font.Normal, muted, text.Start, 4)
		return
	}
	for i := len(w.nx.log) - 1; i >= 0 && y < bottom-dp(40); i-- {
		l := w.nx.log[i]
		c := white
		switch l.Kind {
		case "bad":
			c = red
		case "done":
			c = goldPale
		case "act":
			c = amber
		}
		w.say(gtx, l.At.Format("15:04"), x, y, dp(40), 13, font.Normal, muted, text.Start, 1)
		rec := op.Record(gtx.Ops)
		g := gtx
		g.Constraints = layout.Constraints{Max: image.Pt(width-dp(46), dp(60))}
		lb := material.Label(w.th, 13, l.Text)
		lb.Color, lb.MaxLines = c, 2
		d := lb.Layout(g)
		call := rec.Stop()
		off := op.Offset(image.Pt(x+dp(46), y)).Push(gtx.Ops)
		call.Add(gtx.Ops)
		off.Pop()
		y += d.Size.Y + dp(9)
	}
}

var blueImg *image.NRGBA

func bluePool() *image.NRGBA {
	if blueImg == nil {
		blueImg = glowPicture(color.NRGBA{R: 20, G: 112, B: 160}, 72)
	}
	return blueImg
}
