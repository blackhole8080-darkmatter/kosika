// Package kosi is Kosika Studio's window: Kosi, drawn by Go on the GPU, with
// no web view.
//
// Gio (gioui.org) draws it straight on the GPU (Direct3D 11 on Windows), and
// it builds into the Studio launcher with no C compiler. Kosika still does
// the thinking:
//
//   - Kosi's body (162 cells, 7 shapes, nucleus) comes from
//     examples/front_door/kosi_orb.kos, run by Kosika's Go engine (or from
//     Studio's /api/kosi/body);
//   - every ask goes to Studio's /api/kosi/ask, which plans and answers with
//     Kosika's own programs (front_door.kos, the Brain, the tools);
//   - Studio's parts (Coders, Agents, Models...) are read through
//     /api/kosi/part and shown inside this window: Studio has no other pages.
//
// The window shows how Kosi plans: the tools it picked, whether each is
// connected, the plan's steps, then each step as it was done, with its time.
//
// Keys: Enter asks, F11 full screen, scroll (or Ctrl+Up/Down) dives into Kosi
// and back, a click on Kosi or Ctrl+1..7 changes shape, Esc closes a part,
// comes out of a dive, then leaves full screen.
package kosi

import (
	"encoding/json"
	"fmt"
	"image"
	"image/color"
	"math"
	"os"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"

	"gioui.org/app"
	"gioui.org/f32"
	"gioui.org/font"
	"gioui.org/io/event"
	"gioui.org/io/key"
	"gioui.org/io/pointer"
	"gioui.org/io/system"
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
	kosiWhite = color.NRGBA{R: 240, G: 238, B: 232, A: 255}
	kosiAmber = color.NRGBA{R: 255, G: 138, B: 61, A: 255} // waits for your yes; never decoration
	kosiFlame = color.NRGBA{R: 255, G: 192, B: 72, A: 255} // Kosi at work, the same as Kosi's gold (theme.go)
	kosiInk   = color.NRGBA{R: 7, G: 7, B: 10, A: 255}
	green     = color.NRGBA{R: 120, G: 214, B: 140, A: 255}
	red       = color.NRGBA{R: 240, G: 110, B: 96, A: 255}

	white, amber, flame, ink = kosiWhite, kosiAmber, kosiFlame, kosiInk // as the look in use has them
)

// toolColour is each tool's own accent; Kosi itself stays white and gold.
func toolColour(tool string) color.NRGBA {
	switch tool {
	case "Designs":
		return color.NRGBA{R: 96, G: 214, B: 230, A: 255}
	case "Research":
		return flame
	case "Code helper":
		return green
	case "Studio", "Dive":
		return color.NRGBA{R: 190, G: 170, B: 255, A: 255}
	}
	return white
}

func fade(c color.NRGBA, a float64) color.NRGBA {
	c.A = uint8(math.Max(0, math.Min(255, float64(c.A)*a)))
	return c
}

// Options set up a window.
type Options struct {
	Title      string
	Width      int // in dp; 0 for 1180
	Height     int // in dp; 0 for 800
	Fullscreen bool
	Engine     string // kosika-native; found beside an install or a checkout when ""
	Orb        string // kosi_orb.kos; found likewise when ""
	Nexus      bool   // open on Nexus; otherwise on whoever was up last
}

// Action is a button on a notice.
type Action struct {
	Label string
	Do    func()
	btn   widget.Clickable
}

// Notice is a small card in the corner, such as an offer to update.
type Notice struct {
	Text    string
	Actions []*Action
}

// talkTurn is one thing you said and what Kosi said back.
type talkTurn struct{ You, Kosi string }

// talkShown is how many earlier turns are kept to show above the newest.
const talkShown = 4

// Window is Kosi's window. Its methods may be called from any goroutine.
type Window struct {
	opts Options
	win  *app.Window
	th   *material.Theme

	mu      sync.Mutex
	body    *body
	waiting string // shown while Studio is not ready
	problem string // why the body could not be built
	studio  *studio
	notice  *Notice
	asking  bool
	asked   string
	ans     *answer
	ansAt   float64 // when the answer came, in window seconds
	// what Studio told while it worked on the ask, before the answer
	livePlan  *plan
	planAt    float64
	liveSteps []step
	stepAt    []float64 // when each step lit, in window seconds
	errLine   string
	talk      []talkTurn // what you and Kosi said, newest last
	panel     *part
	loading   string // the part being read

	ed       widget.Editor
	orbTag   bool
	parts    [len(partNames)]widget.Clickable
	quick    [len(partNames)]widget.Clickable // Ctrl+K: open a part by typing its name
	toolBtns [8]widget.Clickable
	closeBtn widget.Clickable
	teachBtn widget.Clickable
	taught   string               // what the Brain said after Remember
	rowBtns  [40]widget.Clickable // a panel row's action (kosi_parts.MOST rows)
	traceRow [40]widget.Clickable // a panel row's "Trace": opens the run's trace

	trace      *runTrace // the wide run trace, open over everything; read only
	traceSel   int
	traceSteps [32]widget.Clickable
	traceClose widget.Clickable
	traceWant  string // the run whose trace was asked for last
	traceList  widget.List
	actBtns    [4]widget.Clickable // a panel's own actions
	yesBtn     widget.Clickable
	noBtn      widget.Clickable
	pending    *gateCard    // Studio's card waiting for your Yes
	queue      []partAction // the actions an ask named, still to ask about, in order
	queueGo    bool         // the next one may be asked: the last card got a yes
	acting     bool
	question   *gateCard        // a helper agent at work waits for your Yes to this one step
	answering  bool             // your answer to it is on its way
	helpYes    widget.Clickable // the question's own buttons: a panel's card is another card
	helpNo     widget.Clickable
	helpList   widget.List // its words scroll, so none of them is hidden
	acted      string      // what came of the last action, in words
	list       widget.List
	health     health // what the status bar shows, as last checked
	nexusRecap string
	need       int         // what Kosi's briefing says needs you, as last read
	thinkArt   *svgDrawing // how Kosi is thinking, drawn by Kosika Designs, shown inside the orb
	artSeq     int         // the newest drawing asked for; an older one never replaces it
	artShown   int
	briefBtn   widget.Clickable
	lookBtn    widget.Clickable // Gold or White-line
	nx         nexusFace        // Nexus, the other face of this window
	chatBtn    widget.Clickable // Kosi's chat: this laptop or the cloud
	chatSaid   string           // what the switch last did, or why it could not
	chatBusy   bool

	began       time.Time
	from, to    int
	morphBegan  float64
	zoom, dive  float64
	think       float64
	focus       float64 // 0 = Kosi alone, 1 = an answer is showing
	peek        float64 // 0..1, inside Kosi while it thinks
	seenZoom    float64 // the zoom drawn last frame, dive and thinking together
	afterInside func()  // opens what an answer opens, once the camera is out
	askAt       float64 // when the last ask went, in window seconds
	panelOpen   float64
	last        float64
	fullscreen  bool
	focused     bool
	away        bool // the window is in the background: draw slowly
	bodyAsked   bool
	sky         *cosmos
	skyLight    skyField // the sky's picture (sky_light.go)
	shipOn      bool     // Kosi's form is the ship
	ship        float64  // eases toward shipOn
	travel      float64  // how far the ship has flown
	sun         kosiSun  // Kosi's body in the gold look (sun.go)
	stillBtn    widget.Clickable
}

// New makes a window; Run shows it.
func New(o Options) *Window {
	th := material.NewTheme()
	th.Shaper = text.NewShaper(text.WithCollection(fonts()))
	th.Face = "Figtree"
	useLook(savedLook())
	th.Palette.Fg = white
	th.Palette.Bg = ink
	th.Palette.ContrastBg = flame
	th.Palette.ContrastFg = ink
	w := &Window{opts: o, th: th, began: time.Now()}
	w.ed.SingleLine = true
	w.ed.Submit = true
	w.list.Axis = layout.Vertical
	w.traceList.Axis = layout.Vertical
	w.nx.hover = -1
	w.sun.still = savedStill()
	if o.Nexus || savedFace() {
		w.setNexus(true)
	}
	w.helpList.Axis = layout.Vertical
	return w
}

func (w *Window) invalidate() {
	if w.win != nil {
		w.win.Invalidate()
	}
}

// Waiting shows a message instead of the ask box, such as "Starting...".
func (w *Window) Waiting(message string) {
	w.mu.Lock()
	w.waiting = message
	w.mu.Unlock()
	w.invalidate()
}

// SetStudio connects the window to Studio at addr (http://127.0.0.1:PORT/?token=...).
func (w *Window) SetStudio(addr string) error {
	st, err := parseStudio(addr)
	if err != nil {
		return err
	}
	w.mu.Lock()
	w.studio = st
	w.waiting = ""
	needBody := w.body == nil
	w.mu.Unlock()
	if needBody {
		go w.loadBody()
	}
	go w.watchHealth(st)
	go w.watchBriefing(st)
	w.invalidate()
	return nil
}

// watchHealth checks Studio, Ollama and the model router every 20 seconds
// for the status bar. It only reads; it changes nothing.
func (w *Window) watchHealth(st *studio) {
	for {
		h, _ := st.checkHealth()
		w.mu.Lock()
		if w.studio != st {
			w.mu.Unlock()
			return
		}
		w.health = h
		w.mu.Unlock()
		w.invalidate()
		time.Sleep(20 * time.Second)
	}
}

// watchBriefing reads Kosi's briefing (a read-only part) every minute, so
// the home screen can say how many things need you. Reading it changes
// nothing; each suggestion in it still asks the gate for a card.
func (w *Window) watchBriefing(st *studio) {
	for {
		p, err := st.part("briefing")
		w.mu.Lock()
		if w.studio != st {
			w.mu.Unlock()
			return
		}
		if err == nil && p.Error == "" {
			w.need = p.Need
			w.nexusRecap = p.NexusRecap
		}
		w.mu.Unlock()
		w.invalidate()
		time.Sleep(time.Minute)
	}
}

// Notify shows a notice card, or takes it away when n is nil.
func (w *Window) Notify(n *Notice) {
	w.mu.Lock()
	w.notice = n
	w.mu.Unlock()
	w.invalidate()
}

// Close closes the window.
func (w *Window) Close() {
	if w.win != nil {
		w.win.Perform(system.ActionClose)
	}
}

func (w *Window) title() string {
	if w.opts.Title != "" {
		return w.opts.Title
	}
	return "Kosi"
}

// Main hands the main thread to the windows; call it last in main.
func Main() { app.Main() }

// Run shows the window and returns when it is closed. Call it from its own
// goroutine, with Main on the main one.
func (w *Window) Run() error {
	width, height := w.opts.Width, w.opts.Height
	if width == 0 {
		width = 1180
	}
	if height == 0 {
		height = 800
	}
	if !w.opts.Fullscreen {
		if sw, sh, ok := screenRoom(); ok {
			width, height = fitWindow(width, height, sw, sh)
		}
	}
	w.win = new(app.Window)
	w.win.Option(app.Title(w.title()), app.Size(unit.Dp(width), unit.Dp(height)), app.MinSize(unit.Dp(480), unit.Dp(480)))
	if w.opts.Fullscreen {
		w.win.Option(app.Fullscreen.Option())
	}
	count := newFrameCount(os.Getenv("KOSI_FRAMES"))
	w.mu.Lock()
	if !w.bodyAsked {
		w.bodyAsked = true
		go w.loadBody()
	}
	w.mu.Unlock()
	var ops op.Ops
	blurred := false
	placed := w.opts.Fullscreen
	for {
		switch e := w.win.Event().(type) {
		case app.DestroyEvent:
			return e.Err
		case app.ConfigEvent:
			w.fullscreen = e.Config.Mode == app.Fullscreen
			blurred = !e.Config.Focused
		case app.FrameEvent:
			gtx := app.NewContext(&ops, e)
			w.mu.Lock()
			w.away = blurred || !inFront()
			w.events(gtx)
			before := w.motion()
			w.layout(gtx, time.Since(w.began).Seconds())
			next := w.pace(before)
			away := w.away
			w.mu.Unlock()
			count.frame(time.Now(), away)
			gtx.Execute(op.InvalidateCmd{At: gtx.Now.Add(next)})
			e.Frame(gtx.Ops)
			if !placed { // Windows may put a new window half behind the taskbar
				placed = true
				w.win.Perform(system.ActionCenter)
			}
		}
	}
}

// frameCount writes how many frames a second the window draws to a file,
// every five seconds, when KOSI_FRAMES names one. It is for measuring.
type frameCount struct {
	file  string
	since time.Time
	front int
	away  int
}

func newFrameCount(file string) *frameCount { return &frameCount{file: file} }

func (c *frameCount) frame(now time.Time, away bool) {
	if c.file == "" {
		return
	}
	if c.since.IsZero() {
		c.since = now
	}
	if away {
		c.away++
	} else {
		c.front++
	}
	gone := now.Sub(c.since).Seconds()
	if gone < 5 {
		return
	}
	line := fmt.Sprintf("%s  %.1f frames a second (%d in front, %d in the background)\n", now.Format("15:04:05"), float64(c.front+c.away)/gone, c.front, c.away)
	if f, err := os.OpenFile(c.file, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644); err == nil {
		f.WriteString(line)
		f.Close()
	}
	c.since, c.front, c.away = now, 0, 0
}

// fitWindow keeps a window inside a screen (all in dp), with room for the
// title bar and edges.
func fitWindow(width, height, screenW, screenH int) (int, int) {
	return max(480, min(width, screenW-16)), max(480, min(height, screenH-48))
}

// Frame pacing. Kosi always drifts a little, but redrawing the whole sky at
// the screen's full rate while nothing changes kept the GPU busy on a laptop
// and made other apps stutter. While something moves (an ask, a camera
// flight, a change of form, a panel opening) Kosi draws every frame; at rest
// it draws 30 frames a second, and 10 when its window is in the background.
// Typing, clicks and Studio's answers still draw at once: Gio wakes the
// window for each of them.
const (
	restFrame  = time.Second / 30
	awayFrame  = time.Second / 10
	stillFrame = time.Second // with motion off nothing moves by itself
)

// motion is every value that eases toward a target, so a frame can tell
// whether anything is still on its way.
func (w *Window) motion() [9]float64 {
	return [9]float64{w.zoom, w.dive, w.think, w.focus, w.peek, w.panelOpen, w.ship, w.seenZoom, float64(len(w.liveSteps))}
}

// pace is how long to wait before the next frame. Call with w.mu held, after
// layout, with what motion said before it.
func (w *Window) pace(before [9]float64) time.Duration {
	moving := w.asking || w.acting || w.afterInside != nil || w.last-w.morphBegan < 1.2 ||
		w.last-w.ansAt < 2 || w.last-w.planAt < 2 || w.last-w.askAt < 2 || w.sun.moving ||
		(w.nx.on && (w.last-w.nx.upAt < bootTime || w.last-w.nx.lineAt < 1 || w.last-w.nx.cardAt < 1))
	if !moving {
		after := w.motion()
		for i := range after {
			if math.Abs(after[i]-before[i]) > 1e-4 {
				moving = true
				break
			}
		}
	}
	switch {
	case moving:
		return 0
	case w.sun.still && !w.nx.on && w.body != nil && w.waiting == "" && w.loading == "":
		return stillFrame
	case w.away:
		return awayFrame
	default:
		return restFrame
	}
}

// loadBody gets Kosi's body from Studio when it is connected, or by running
// Kosika's engine here.
func (w *Window) loadBody() {
	w.mu.Lock()
	st := w.studio
	have := w.body != nil
	w.mu.Unlock()
	if have {
		return
	}
	var b *body
	var err error
	if st != nil {
		b, err = bodyFromStudio(st)
		if err == nil {
			if p := b.check(); p != "" {
				err = fmt.Errorf("%s", p)
			}
		}
	}
	if b == nil || err != nil {
		e, o := findEngine(w.opts.Engine), findOrb(w.opts.Orb)
		switch {
		case e == "":
			err = fmt.Errorf("Kosika's engine (kosika-native) was not found")
		case o == "":
			err = fmt.Errorf("kosi_orb.kos was not found")
		default:
			b, err = bodyFromEngine(e, o, dataDir())
		}
	}
	w.mu.Lock()
	if w.body == nil {
		if err != nil {
			w.problem = "Kosi's body could not be built: " + err.Error()
			w.bodyAsked = false // try again when Studio connects
		} else {
			w.body, w.problem = b, ""
		}
	}
	w.mu.Unlock()
	w.invalidate()
	w.loadSky(st)
	w.loadSun(st)
}

// loadSky gets the universe behind Kosi, as kosi_cosmos.kos works it out.
// Without it Kosi simply floats on black.
func (w *Window) loadSky(st *studio) {
	w.mu.Lock()
	have := w.sky != nil
	w.mu.Unlock()
	if have {
		return
	}
	var c *cosmos
	var err error
	if st != nil {
		if c, err = cosmosFromStudio(st); err == nil && c.check() != "" {
			err = fmt.Errorf("%s", c.check())
		}
	}
	if c == nil || err != nil {
		e, f := findEngine(w.opts.Engine), findCosmos(findOrb(w.opts.Orb))
		if e == "" || f == "" {
			return
		}
		if c, err = cosmosFromEngine(e, f, dataDir()); err != nil {
			return
		}
	}
	w.mu.Lock()
	if w.sky == nil {
		w.sky = c
	}
	w.mu.Unlock()
	w.invalidate()
}

// ------------------------------------------------------------------ input

func (w *Window) events(gtx layout.Context) {
	if !w.focused {
		gtx.Execute(key.FocusCmd{Tag: &w.ed})
		w.focused = true
	}
	// a program or a brief keeps its lines in Nexus's box; Shift+Enter starts one
	w.ed.SingleLine = !w.nx.on
	for {
		ev, ok := w.ed.Update(gtx)
		if !ok {
			break
		}
		if s, ok := ev.(widget.SubmitEvent); ok {
			w.ask(strings.TrimSpace(s.Text))
		}
	}
	if w.briefBtn.Clicked(gtx) {
		w.openPart("briefing", "Briefing")
		gtx.Execute(key.FocusCmd{Tag: &w.ed})
	}
	for i := range w.parts {
		if w.parts[i].Clicked(gtx) {
			w.openPart(partNames[i].View, partNames[i].Name)
			gtx.Execute(key.FocusCmd{Tag: &w.ed})
		}
		if w.quick[i].Clicked(gtx) {
			w.openPart(partNames[i].View, partNames[i].Name)
			w.ed.SetText("")
			gtx.Execute(key.FocusCmd{Tag: &w.ed})
		}
	}
	if w.ans != nil && w.ans.Plan != nil {
		for i := range w.toolBtns {
			if i < len(w.ans.Plan.Tools) && w.toolBtns[i].Clicked(gtx) {
				w.openTool(w.ans.Plan.Tools[i])
			}
		}
	}
	if w.teachBtn.Clicked(gtx) && w.ans != nil && w.ans.Plan != nil && len(w.ans.Plan.Tools) == 1 && w.ans.Nexus == nil && w.studio != nil {
		st, asked, tool := w.studio, w.asked, w.ans.Plan.Tools[0]
		w.taught = "Keeping it in the Brain…"
		go func() {
			err := st.teach(asked, tool)
			w.mu.Lock()
			if err != nil {
				w.taught = "Not kept: " + err.Error()
			} else {
				w.taught = "Kept in the Brain: asks like this go to " + tool
			}
			w.mu.Unlock()
			w.invalidate()
		}()
	}
	if w.nx.btn.Clicked(gtx) {
		w.callFace(!w.nx.on)
		gtx.Execute(key.FocusCmd{Tag: &w.ed})
	}
	if w.nx.on {
		w.nexusEvents(gtx)
	}
	w.panelActions(gtx)
	if w.helpYes.Clicked(gtx) {
		w.answerHelper(true)
	}
	if w.helpNo.Clicked(gtx) {
		w.answerHelper(false)
	}
	if w.closeBtn.Clicked(gtx) {
		w.panel, w.loading, w.pending, w.acted, w.queue = nil, "", nil, "", nil
		gtx.Execute(key.FocusCmd{Tag: &w.ed})
	}
	if w.notice != nil {
		for _, a := range w.notice.Actions {
			if a.btn.Clicked(gtx) && a.Do != nil {
				go a.Do()
			}
		}
	}
	filters := []event.Filter{
		key.Filter{Name: key.NameF11},
		key.Filter{Name: key.NameEscape},
		key.Filter{Name: "K", Required: key.ModShortcut},
		key.Filter{Name: "J", Required: key.ModShortcut},
		key.Filter{Name: key.NameUpArrow, Required: key.ModShortcut},
		key.Filter{Name: key.NameDownArrow, Required: key.ModShortcut},
		pointer.Filter{Target: &w.orbTag, Kinds: pointer.Press | pointer.Scroll, ScrollY: pointer.ScrollRange{Min: -1000, Max: 1000}},
	}
	for i := 1; i <= 8; i++ {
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
				w.toggleFullscreen()
			case "K":
				// the ask bar, emptied: type a part's name to open it
				w.ed.SetText("")
				gtx.Execute(key.FocusCmd{Tag: &w.ed})
			case "J":
				w.callFace(!w.nx.on)
			case key.NameEscape:
				switch {
				case w.trace != nil:
					w.trace, w.traceWant = nil, ""
				case w.panel != nil || w.loading != "":
					w.panel, w.loading = nil, ""
				case w.nx.on && !w.asking && (w.ans != nil || w.errLine != ""):
					w.ans, w.asked, w.errLine = nil, "", "" // back to the engine
				case w.dive > 0:
					w.dive = 0
				case w.fullscreen:
					w.toggleFullscreen()
				}
			case key.NameUpArrow:
				w.dive = math.Min(1, w.dive+0.25)
			case key.NameDownArrow:
				w.dive = math.Max(0, w.dive-0.25)
			default:
				if n := int(e.Name[0] - '1'); len(e.Name) == 1 && n >= 0 && n < formCount {
					w.form(n)
				}
			}
		case pointer.Event:
			switch e.Kind {
			case pointer.Press:
				w.form((w.formNow() + 1) % formCount)
				gtx.Execute(key.FocusCmd{Tag: &w.ed})
			case pointer.Scroll:
				// each notch dives a sixth of the way
				w.dive = math.Max(0, math.Min(1, w.dive-float64(e.Scroll.Y)/wheelNotch()/6))
			}
		}
	}
}

// wheelNotch is one notch of the mouse wheel: 120 on Windows, 10 on X11.
func wheelNotch() float64 {
	if runtime.GOOS == "windows" {
		return 120
	}
	return 10
}

func (w *Window) toggleFullscreen() {
	if w.win == nil {
		return
	}
	if w.fullscreen {
		w.win.Option(app.Windowed.Option())
	} else {
		w.win.Option(app.Fullscreen.Option())
	}
}

// Kosi's forms: the seven shapes of its body, then the ship.
const formCount = 8

func (w *Window) formNow() int {
	if w.shipOn {
		return 7
	}
	return w.to
}

// form turns Kosi into form n: a shape of its body, or the ship.
func (w *Window) form(n int) {
	if n == 7 {
		w.shipOn = true
		return
	}
	w.shipOn = false
	w.shape(n)
}

// formFromWords turns Kosi when an ask only asks for a form, such as
// "become a ship" or "torus", so it needs no trip to Studio.
func (w *Window) formFromWords(q string) bool {
	words := strings.Fields(strings.ToLower(strings.Trim(q, " .!?")))
	if len(words) == 0 || len(words) > 4 {
		return false
	}
	lead := map[string]bool{"become": true, "be": true, "turn": true, "into": true, "a": true, "an": true, "the": true, "kosi": true, "now": true, "please": true, "shape": true, "form": true, "go": true, "fly": true}
	last := words[len(words)-1]
	for _, wd := range words[:len(words)-1] {
		if !lead[wd] {
			return false
		}
	}
	if last == "ship" || last == "spaceship" || last == "fly" {
		w.form(7)
		return true
	}
	if w.body == nil {
		return false
	}
	for i, sh := range w.body.Shapes {
		if sh.Name == last {
			w.form(i)
			return true
		}
	}
	return false
}

func (w *Window) shape(n int) {
	if w.body == nil || n >= len(w.body.Shapes) || n == w.to {
		return
	}
	w.from, w.to = w.to, n
	w.morphBegan = w.last
}

// ask sends the ask to Studio. Called with w.mu held.
func (w *Window) ask(q string) {
	if q == "" || w.asking {
		return
	}
	w.ed.SetText("")
	if w.faceFromWords(q) || (!w.nx.on && w.formFromWords(q)) {
		return
	}
	w.asked, w.ans, w.errLine = q, nil, ""
	w.livePlan, w.liveSteps, w.stepAt, w.taught = nil, nil, nil, ""
	w.thinkArt = nil
	w.artSeq++
	w.artShown = w.artSeq
	if w.studio == nil {
		w.errLine = w.who() + " needs Studio to answer, and Studio is not running yet."
		return
	}
	w.asking, w.askAt = true, w.last
	st := w.studio
	ask := st.askLive
	if w.nx.on {
		w.nx.tries = triesFace{}
		ask = func(q string, told func(p *plan, s *step), _ func(c *gateCard)) (*answer, error) {
			return st.askNexus(q, told, func(one tryTold) {
				w.mu.Lock()
				w.hear(one)
				w.mu.Unlock()
				w.invalidate()
			})
		}
	}
	go func() {
		a, err := ask(q, func(p *plan, s *step) {
			w.mu.Lock()
			// nothing lights before the camera is inside; then one by one
			at := math.Max(w.last, w.askAt+flyIn*0.7)
			if p != nil {
				w.livePlan, w.planAt = p, at
			}
			if s != nil {
				if n := len(w.stepAt); n > 0 {
					at = math.Max(at, w.stepAt[n-1]+0.45)
				}
				w.liveSteps = append(w.liveSteps, *s)
				w.stepAt = append(w.stepAt, at)
			}
			w.redrawThinking(st, q)
			w.mu.Unlock()
			w.invalidate()
		}, func(c *gateCard) {
			w.mu.Lock()
			w.question, w.answering = c, false
			w.helpList.Position = layout.Position{}
			w.mu.Unlock()
			w.invalidate()
		})
		w.mu.Lock()
		w.asking, w.question, w.answering = false, nil, false
		if err != nil {
			w.errLine = err.Error()
		} else {
			// the steps start showing once Kosi steps back from thinking
			w.ans, w.ansAt = a, math.Max(w.last, w.askAt+flyIn)
			if said, ok := a.Chat["text"].(string); ok && said != "" {
				w.ansAt = w.last // talk is not kept waiting for the camera
				w.talk = append(w.talk, talkTurn{q, said})
				if len(w.talk) > talkShown {
					w.talk = w.talk[len(w.talk)-talkShown:]
				}
			}
			w.queue, w.queueGo = a.Actions, len(a.Actions) > 0
			if d := a.drawing(); d != nil { // the whole thinking, as Designs drew it
				w.artSeq++
				w.thinkArt, w.artShown = d, w.artSeq
			}
			if w.livePlan == nil {
				w.planAt = w.ansAt
			}
			// what the answer opens waits until the camera is back out
			switch {
			case a.Studio != nil && a.Studio.Found && a.Studio.View != "":
				view, name := a.Studio.View, a.Studio.Name
				w.afterInside = func() { w.openPartLocked(view, name) }
			case len(a.Helpers) > 0:
				w.afterInside = func() { w.panel, w.loading = helpersPart(a.Helpers), "" }
			case a.Caps != nil:
				w.afterInside = func() { w.panel, w.loading = capsPart(a.Caps), "" }
			case a.Design != nil:
				w.afterInside = func() { w.panel, w.loading = designPart(a.Design), "" }
			case a.Mind != nil && a.Mind.tooLong():
				w.afterInside = func() { w.panel, w.loading = mindPart(a.Mind), "" }
			}
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// answerHelper sends your Yes or No to the helper's question. The card goes
// when Studio says the question is settled; if the answer did not arrive, it
// stays, so you can answer again. Called with w.mu held.
func (w *Window) answerHelper(yes bool) {
	if w.question == nil || w.studio == nil || w.answering {
		return
	}
	c, st := *w.question, w.studio
	w.answering = true
	go func() {
		told, err := st.answer(c, yes)
		w.mu.Lock()
		if c.Action == chatAction && err == nil {
			w.chatSaid = told
			if yes {
				w.health.chat = "cloud"
			}
		}
		if c.Action == jobAction && err == nil {
			w.acted = told
			if w.panel != nil && w.panel.View == "jobs" {
				w.refreshPartLocked("jobs", "Jobs")
			}
		}
		if w.question != nil && w.question.ID == c.ID {
			w.answering = false
			if err == nil {
				w.question = nil
			} else {
				said := c
				said.Error = err.Error()
				w.question = &said
			}
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// chatAction lets Kosi's chat use the cloud; Studio's gate asks first.
const chatAction = "chat.place"

// jobAction is your one yes to a standing job (kosika/kosi_jobs.py). It is
// the only yes that lasts, so its card is the large one with every word.
const jobAction = "job.allow"

// switchChat turns the cloud on for Kosi's chat, after the gate's card, or
// puts the chat back on this laptop at once. Called with w.mu held.
func (w *Window) switchChat() {
	if w.studio == nil || w.chatBusy || w.question != nil {
		return
	}
	st, toCloud := w.studio, w.health.chat != "cloud"
	w.chatBusy, w.chatSaid = true, ""
	go func() {
		var card *gateCard
		var told string
		var err error
		if toCloud {
			card, err = st.propose(partAction{Label: "Use the cloud", Action: chatAction, Params: map[string]any{"place": "cloud"}})
		} else {
			told, err = st.chatOnLaptop()
		}
		w.mu.Lock()
		w.chatBusy = false
		switch {
		case err != nil:
			w.chatSaid = err.Error()
		case toCloud && w.question == nil:
			w.question, w.answering = card, false
		case !toCloud:
			w.health.chat, w.chatSaid = "laptop", told
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// redrawThinking asks Kosika Designs for the figure of the thinking so far
// (the live plan and steps). Called with w.mu held; the drawing comes later.
func (w *Window) redrawThinking(st *studio, q string) {
	w.artSeq++
	seq := w.artSeq
	p := w.livePlan
	steps := append([]step(nil), w.liveSteps...)
	go func() {
		d, err := st.thinkArt(q, p, steps, true)
		if err != nil {
			return // the plain thoughts round the nucleus still show
		}
		w.mu.Lock()
		if seq > w.artShown {
			w.thinkArt, w.artShown = d, seq
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// openTool opens what a plan's tool chip stands for.
func (w *Window) openTool(tool string) {
	switch {
	case w.ans != nil && len(w.ans.Helpers) > 0:
		w.panel, w.loading = helpersPart(w.ans.Helpers), ""
	case tool == "Capabilities" && w.ans != nil && w.ans.Caps != nil:
		w.panel, w.loading = capsPart(w.ans.Caps), ""
	case tool == "Designs" && w.ans != nil && w.ans.Design != nil:
		w.panel, w.loading = designPart(w.ans.Design), ""
	case (tool == "Studio" || tool == "Dive") && w.ans != nil && w.ans.Studio != nil && w.ans.Studio.Found:
		w.openPartLocked(w.ans.Studio.View, w.ans.Studio.Name)
	}
}

func (w *Window) openPart(view, name string) { w.openPartLocked(view, name) }

// panelActions turns clicks in the side panel into Kosi's question first:
// a click on Keep asks Studio's gate for a card (nothing runs); Yes sends
// the card back and Studio runs it once; Cancel tells Studio no.
func (w *Window) panelActions(gtx layout.Context) {
	w.traceEvents(gtx)
	if w.panel != nil {
		for i := range w.traceRow {
			if w.traceRow[i].Clicked(gtx) && i < len(w.panel.Items) && w.panel.Items[i].Trace != "" {
				w.openTrace(w.panel.Items[i].Trace)
			}
		}
		for i := range w.rowBtns {
			if w.rowBtns[i].Clicked(gtx) && i < len(w.panel.Items) && w.panel.Items[i].Action != nil && !w.acting {
				w.askFirst(*w.panel.Items[i].Action)
			}
		}
		for i := range w.actBtns {
			if w.actBtns[i].Clicked(gtx) && i < len(w.panel.Actions) && !w.acting {
				w.askFirst(w.panel.Actions[i])
			}
		}
	}
	// an ask that named actions: one card at a time, the next only after a yes
	// (not before the answer's part has opened: opening a part drops its card)
	if w.queueGo && len(w.queue) > 0 && w.afterInside == nil && w.panel != nil && w.loading == "" && w.pending == nil && !w.acting {
		next := w.queue[0]
		w.queue, w.queueGo = w.queue[1:], false
		w.askFirst(next)
	}
	if w.noBtn.Clicked(gtx) && w.pending != nil {
		c, st := *w.pending, w.studio
		w.pending, w.acted = nil, c.Label+": not done."
		if len(w.queue) > 0 {
			w.acted += fmt.Sprintf(" The %d action(s) after it were not asked.", len(w.queue))
			w.queue = nil
		}
		if st != nil {
			go st.answer(c, false) // Studio marks the card denied; nothing runs
		}
	}
	if w.yesBtn.Clicked(gtx) && w.pending != nil && w.studio != nil && !w.acting {
		a, st := *w.pending, w.studio
		view, name := "", ""
		if w.panel != nil {
			view, name = w.panel.View, w.panel.Name
		}
		w.pending, w.acting, w.acted = nil, true, a.Label+": working on it…"
		go func() {
			told, err := st.answer(a, true)
			w.mu.Lock()
			w.acting = false
			if err != nil {
				w.acted = a.Label + " did not happen: " + err.Error()
				w.queue = nil // what came after it is not asked
			} else {
				w.acted = told
				w.queueGo = true
			}
			if view != "" && w.panel != nil && w.panel.View == view {
				w.refreshPartLocked(view, name)
			}
			w.mu.Unlock()
			w.invalidate()
		}()
	}
}

// askFirst asks Studio's gate for the card of one action. Called with w.mu
// held, from the frame loop; the card arrives later.
func (w *Window) askFirst(a partAction) {
	st := w.studio
	if st == nil {
		w.acted = a.Label + ": Studio is not connected."
		return
	}
	w.pending, w.acting, w.acted = nil, true, w.who()+" asks Studio first…"
	go func() {
		card, err := st.propose(a)
		w.mu.Lock()
		w.acting = false
		if err != nil {
			w.acted = a.Label + " cannot be asked for: " + err.Error()
			w.queue = nil
		} else {
			w.pending, w.acted = card, ""
			if card.Action == jobAction { // your yes lasts, so all its words must show
				w.pending, w.queue, w.question, w.answering = nil, nil, card, false
			}
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// paramsLine writes a card's parameters as one plain line, keys sorted.
func paramsLine(params map[string]any) string {
	keys := make([]string, 0, len(params))
	for k := range params {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		v, _ := json.Marshal(params[k])
		parts = append(parts, k+" = "+string(v))
	}
	return strings.Join(parts, ", ")
}

// refreshPartLocked reads a part again in place, keeping it on screen
// meanwhile. Called with w.mu held.
func (w *Window) refreshPartLocked(view, name string) {
	st := w.studio
	go func() {
		p, err := st.part(view)
		if err != nil {
			return
		}
		w.mu.Lock()
		if w.panel != nil && w.panel.View == view {
			w.panel = p
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// openPartLocked reads one of Studio's parts into the side panel. Called
// with w.mu held.
func (w *Window) openPartLocked(view, name string) {
	if w.studio == nil {
		w.panel = &part{View: view, Name: name, Told: "Studio is not running yet, so " + name + " cannot be read."}
		return
	}
	w.loading, w.panel, w.pending, w.acted = name, nil, nil, ""
	st := w.studio
	go func() {
		p, err := st.part(view)
		if err != nil {
			p = &part{View: view, Name: name, Told: err.Error(), Error: err.Error()}
		}
		w.mu.Lock()
		if w.loading == name {
			w.panel, w.loading = p, ""
			w.list.Position = layout.Position{}
		}
		w.mu.Unlock()
		w.invalidate()
	}()
}

// ------------------------------------------------------------------ drawing

func (w *Window) layout(gtx layout.Context, t float64) {
	dt := math.Min(0.1, math.Max(0, t-w.last))
	w.last = t
	revealed := w.ans == nil || t > w.revealEnd()
	want := 0.0
	if w.asking || !revealed {
		want = 1
	}
	w.think += (want - w.think) * math.Min(1, dt*3)
	w.zoom += (w.dive - w.zoom) * math.Min(1, dt*4)
	wantFocus := 0.0
	// while Kosi works on an ask the camera goes inside it, the plan and
	// its steps light up around the nucleus, then the camera comes back out
	hold := w.asking || (w.asked != "" && t-w.askAt < flyIn)
	if w.ans != nil && t < w.revealEnd()+stayInside {
		hold = true
	}
	if w.ans != nil && w.ans.Chat != nil {
		hold, revealed = false, true // what Kosi says shows at once
	}
	if !hold && (w.ans != nil || w.errLine != "") {
		wantFocus = 1
	}
	if len(w.tries()) > 0 {
		wantFocus = 1 // a program is shown while it is made
	}
	if !hold && w.afterInside != nil {
		w.afterInside()
		w.afterInside = nil
	}
	w.focus += (wantFocus - w.focus) * math.Min(1, dt*4)
	wantPeek := 0.0
	if hold {
		wantPeek = 1
	}
	w.peek += (wantPeek - w.peek) * math.Min(1, dt*2.2)
	wantPanel := 0.0
	if w.panel != nil || w.loading != "" {
		wantPanel = 1
	}
	w.panelOpen += (wantPanel - w.panelOpen) * math.Min(1, dt*6)
	wantShip := 0.0
	if w.shipOn {
		wantShip = 1
	}
	w.ship += (wantShip - w.ship) * math.Min(1, dt*1.6)
	w.travel += dt * ease(w.ship) * 0.12

	dp := func(v float64) int { return gtx.Dp(unit.Dp(float32(v))) }
	size := gtx.Constraints.Max
	W, H := float64(size.X), float64(size.Y)

	// the side panel takes the right of a wide window, the lower half of a narrow one
	wide := W >= float64(dp(860))
	panelW := 0.0
	if wide {
		panelW = math.Min(float64(dp(470)), W*0.42) * ease(w.panelOpen)
	}
	areaW := W - panelW

	// Kosi: big and centred alone, smaller and higher while an answer shows
	f := ease(w.focus)
	scale := lerp(0.8, 0.62, f)
	cy := lerp(0.36, 0.25, f)
	zoom := lerp(w.zoom, insideZoom, ease(w.peek))
	w.seenZoom = zoom
	if zoom > 0 {
		cy = lerp(cy, 0.5, ease(zoom))
		scale = lerp(scale, 1, ease(zoom))
	}
	if w.nx.on {
		w.nx.tick(t, dt, w.think)
		w.drawNexus(gtx, t, areaW, H, wide, dp)
		w.drawOver(gtx, areaW, H, wide, dp)
		if w.question != nil {
			w.drawQuestion(gtx, int(areaW), int(H), dp)
		}
		w.windowLight(gtx, size, t, dp)
		return
	}
	doing := w.doing(t)
	w.sun.tick(dt, w.think, doing, w.used)
	v := view{Time: w.sun.clock, From: w.from, To: w.to, Morph: (t - w.morphBegan) / 0.9, Zoom: zoom, Thinking: w.think, W: areaW, H: H, CenterY: cy, Scale: scale, Ship: w.ship, Travel: w.travel, FullW: W}
	paintBackdrop(gtx, W, H, areaW/2, H*cy, w.think)
	w.skyLight.paint(gtx.Ops, buildSky(w.sky, v), W, H)

	switch {
	case w.body != nil:
		fr := build(w.body, v)
		// Kosi takes clicks and scrolls over its own round body
		r := int(fr.Radius)
		cx, cyp := int(fr.Center.X), int(fr.Center.Y)
		area := clip.Ellipse(image.Rect(cx-r, cyp-r, cx+r, cyp+r)).Push(gtx.Ops)
		event.Op(gtx.Ops, &w.orbTag)
		area.Pop()
		sh := buildShip(w.sky, v)
		paintShip(gtx.Ops, sh, false, w.think)
		if w.sun.ready(w.body) {
			stage := image.Rect(0, 0, int(areaW), size.Y)
			w.sun.paint(gtx.Ops, w.body, v, w.sun.place(fr, w.peek, areaW, H, float64(dp(1))), stage)
		} else {
			paintFrame(gtx.Ops, fr, w.think)
		}
		paintShip(gtx.Ops, sh, true, w.think)
		if fr.Inside > 0.05 {
			w.drawThoughts(gtx, fr, t, dp)
		}
	case w.problem != "":
		w.label(gtx, w.problem, 0, int(H*0.4), int(areaW), 14, fade(red, 0.9), text.Middle, 3)
	default:
		w.spinner(gtx, areaW/2, H*0.4, t)
	}

	if w.waiting != "" {
		w.label(gtx, w.waiting, 0, int(H*0.72), int(areaW), 16, white, text.Middle, 3)
		w.spinner(gtx, areaW/2, H*0.72-float64(dp(36)), t)
	} else {
		w.drawAsk(gtx, t, areaW, H, dp)
	}

	w.drawOver(gtx, areaW, H, wide, dp)
	w.drawStatus(gtx, int(areaW), doing, dp)
}

// drawOver draws what lies over either face: the open part, a run's trace
// and a notice.
func (w *Window) drawOver(gtx layout.Context, areaW, H float64, wide bool, dp func(float64) int) {
	size := gtx.Constraints.Max
	if w.panelOpen > 0.01 {
		if wide {
			w.drawPanel(gtx, int(areaW), 0, size.X-int(areaW), size.Y, dp)
		} else {
			top := int(lerp(H, H*0.45, ease(w.panelOpen)))
			w.drawPanel(gtx, 0, top, size.X, size.Y-top, dp)
		}
	}
	if w.trace != nil {
		w.drawTrace(gtx, size, dp)
	}
	if w.question != nil {
		w.drawQuestion(gtx, int(areaW), size.Y, dp)
	}
	if w.notice != nil {
		w.drawNotice(gtx, int(areaW), dp)
	}
}

// An ask flies the camera inside Kosi (flyIn seconds at least), shows the
// plan and steps there, stays stayInside seconds more, then comes out.
const (
	flyIn      = 1.2
	stayInside = 2.6
	insideZoom = 1.6 // past 1 the camera is through the membrane
)

// drawAsk draws the box, the plan, the steps and what the tools said.
func (w *Window) drawAsk(gtx layout.Context, t, areaW, H float64, dp func(float64) int) {
	boxW := int(math.Min(float64(dp(660)), areaW-float64(dp(48))))
	boxH := dp(58)
	boxX := (int(areaW) - boxW) / 2
	boxY := int(lerp(H*0.73, H*0.47, ease(w.focus)))
	if w.seenZoom > 0.6 {
		boxY = int(H) - boxH - dp(40)
	}
	r := image.Rect(boxX, boxY, boxX+boxW, boxY+boxH)
	// idle: a greeting above the bar, said by the clock
	if w.ans == nil && !w.asking && w.errLine == "" && w.seenZoom < 0.3 && w.waiting == "" {
		gy := boxY - dp(92)
		w.label(gtx, greeting(time.Now()), boxX, gy, boxW, typeDisplay, fade(white, 0.95), text.Middle, 1)
		if quick := quickParts(w.ed.Text()); len(quick) > 0 {
			w.drawQuick(gtx, quick, boxX, boxW, boxY-dp(44), dp)
		} else if w.need > 0 {
			line := fmt.Sprintf("%d things need you", w.need)
			if w.need == 1 {
				line = "1 thing needs you"
			}
			w.nudge(gtx, &w.briefBtn, boxX, gy+dp(44), boxW, line, "Briefing  \u2192", dp)
			if w.nexusRecap != "" {
				w.label(gtx, w.nexusRecap, boxX, gy+dp(71), boxW, typeSmall, muted, text.Middle, 1)
			}
		} else if w.nexusRecap != "" {
			w.nudge(gtx, &w.briefBtn, boxX, gy+dp(44), boxW, w.nexusRecap, "Briefing  \u2192", dp)
		} else {
			w.label(gtx, "Ask me anything, or open a part below.  Ctrl+K", boxX, gy+dp(46), boxW, typeBody, muted, text.Middle, 1)
		}
	}
	glow(gtx, r, boxH/2, 0.12+1.6*w.think)
	glass(gtx, r, boxH/2, 0.2+0.6*w.think)
	dot(gtx.Ops, float64(boxX+dp(26)), float64(boxY+boxH/2), float64(dp(7)), fade(gold, 0.16+0.2*w.think))
	dot(gtx.Ops, float64(boxX+dp(26)), float64(boxY+boxH/2), float64(dp(3.6)), gold)
	w.label(gtx, "Enter", boxX+boxW-dp(90), boxY+(boxH-dp(16))/2, dp(70), typeSmall, fade(white, 0.32), text.End, 1)
	{
		pad := dp(22)
		off := op.Offset(image.Pt(boxX+dp(46), boxY+(boxH-dp(22))/2)).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(image.Pt(boxW-dp(46)-pad-dp(80), dp(22)))
		ed := material.Editor(w.th, &w.ed, "Ask Kosi…")
		ed.TextSize = unit.Sp(17)
		ed.Color = white
		ed.HintColor = fade(white, 0.42)
		ed.SelectionColor = fade(flame, 0.35)
		ed.Layout(g)
		off.Pop()
	}

	y := boxY + boxH + dp(16)
	x := boxX
	switch {
	case w.peek > 0.3:
		// the thinking is shown inside Kosi
	case w.asking || (w.ans != nil && t < w.ansAt):
		w.label(gtx, "“"+w.asked+"”", x, y, boxW, 13, fade(white, 0.5), text.Start, 1)
		w.label(gtx, "Kosi is planning: asking the Brain which tools fit, and whether each is connected…", x, y+dp(22), boxW, 13, flame, text.Start, 2)
	case w.errLine != "":
		if w.asked != "" {
			w.label(gtx, "“"+w.asked+"”", x, y, boxW, 13, fade(white, 0.5), text.Start, 1)
			y += dp(22)
		}
		w.label(gtx, w.errLine, x, y, boxW, 13, red, text.Start, 3)
	case w.ans != nil:
		// the answer sits on its own glass card, so the stars never run
		// through its words
		pad := dp(16)
		rec := op.Record(gtx.Ops)
		end := w.drawPlan(gtx, t, x+pad, y+pad, boxW-2*pad, int(H)-dp(78)-pad, dp)
		call := rec.Stop()
		card := image.Rect(x, y, x+boxW, end+pad-dp(4))
		paint.FillShape(gtx.Ops, color.NRGBA{R: 12, G: 11, B: 10, A: 226}, clip.UniformRRect(card, dp(16)).Op(gtx.Ops))
		paint.FillShape(gtx.Ops, fade(gold, 0.18), clip.Stroke{Path: clip.UniformRRect(card, dp(16)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
		call.Add(gtx.Ops)
	}

	// the parts Kosi can open, along the bottom
	if w.seenZoom < 0.6 {
		w.drawParts(gtx, areaW, H, dp)
	}
}

// quickParts lists the parts whose name holds what is typed (two letters
// at least), at most three, so a part opens without leaving the ask bar.
func quickParts(typed string) []int {
	t := strings.ToLower(strings.TrimSpace(typed))
	if len(t) < 2 {
		return nil
	}
	var found []int
	for i, p := range partNames {
		if strings.Contains(strings.ToLower(p.Name), t) || strings.HasPrefix(p.View, t) {
			found = append(found, i)
			if len(found) == 3 {
				break
			}
		}
	}
	return found
}

// drawQuick shows the parts that match what is typed, as chips to open.
func (w *Window) drawQuick(gtx layout.Context, found []int, x, width, y int, dp func(float64) int) {
	total := 0
	for _, i := range found { // the same width chip() gives each one
		total += dp(30) + w.textWidth(gtx, "Open "+partNames[i].Name, 12) + dp(4) + dp(8)
	}
	cx := x + (width-total+dp(8))/2
	for _, i := range found {
		cx += w.chip(gtx, &w.quick[i], cx, y, "Open "+partNames[i].Name, gold, true, dp) + dp(8)
	}
}

// drawPlan shows how Kosi planned and then did the ask.
func (w *Window) drawPlan(gtx layout.Context, t float64, x, y, width, bottom int, dp func(float64) int) int {
	a := w.ans
	if a.Mind != nil && len(w.tries()) > 0 {
		return w.drawTries(gtx, t, x, y, width, bottom, dp)
	}
	if a.Mind != nil {
		return w.drawMind(gtx, x, y, width, dp)
	}
	if a.Chat != nil && a.Chat["text"] != nil {
		return w.drawTalk(gtx, x, y, width, bottom, dp)
	}
	w.label(gtx, "“"+w.asked+"”", x, y, width, 13, fade(white, 0.5), text.Start, 1)
	y += dp(24)
	if a.Error != "" || a.Plan == nil {
		for _, l := range a.said() {
			w.label(gtx, l, x, y, width, 13, red, text.Start, 2)
			y += dp(20)
		}
		return y
	}
	p := a.Plan
	// 1. the plan: which tools, and is each connected
	by := "word rules"
	if p.By != "" {
		by = p.By
	}
	w.label(gtx, "PLAN  ·  by "+by+"  ·  "+p.Why, x, y, width, 11, fade(flame, 0.9), text.Start, 1)
	y += dp(20)
	cx := x
	for i, tool := range p.Tools {
		if i >= len(w.toolBtns) {
			break
		}
		on := i >= len(p.On) || p.On[i]
		cw := w.chip(gtx, &w.toolBtns[i], cx, y, tool, toolColour(tool), on, dp)
		cx += cw + dp(8)
	}
	// teach the Brain: next time an ask like this goes straight to this tool
	if len(p.Tools) == 1 && a.Nexus == nil && !strings.Contains(p.By, "Brain") {
		switch {
		case w.taught != "":
			w.label(gtx, w.taught, cx+dp(6), y+dp(5), width-(cx-x), 12, fade(white, 0.6), text.Start, 1)
		case t > w.revealEnd():
			w.chip(gtx, &w.teachBtn, cx+dp(6), y, "Remember: "+p.Tools[0]+" for asks like this", white, true, dp)
		}
	}
	y += dp(34)
	for _, s := range p.Steps {
		w.label(gtx, s, x+dp(4), y, width, 13, fade(white, 0.85), text.Start, 1)
		y += dp(20)
	}
	y += dp(8)
	// 2. what was done, one step at a time, each with its time
	if len(a.Steps) > 0 && y < bottom-dp(30) {
		w.label(gtx, "DONE", x, y, width, 11, fade(white, 0.5), text.Start, 1)
		y += dp(20)
		most := 1.0
		for _, s := range a.Steps {
			most = math.Max(most, s.Ms)
		}
		// what the tools said matters more than every step: once all steps
		// have lit, they leave it its room
		rows, more := len(a.Steps), 0
		if t > w.revealEnd() {
			room := bottom - y
			for _, l := range a.said() {
				room -= w.textHeight(gtx, l, width, 13, saidLines) + dp(6)
			}
			rows, more = stepRows(len(a.Steps), room/dp(22))
		}
		for i, s := range a.Steps[:rows] {
			if y > bottom-dp(20) {
				break
			}
			shown := (t - w.stepShownAt(i)) / 0.4
			if shown <= 0 {
				break
			}
			al := math.Min(1, shown)
			c := toolColour(s.Graph)
			barW := float64(dp(70)) * math.Max(0.04, s.Ms/most) * ease(al)
			bar := image.Rect(x, y+dp(6), x+int(barW), y+dp(11))
			paint.FillShape(gtx.Ops, fade(c, 0.85*al), clip.UniformRRect(bar, dp(2)).Op(gtx.Ops))
			label := fmt.Sprintf("%s  ·  %d ms", s.Label, int(s.Ms))
			w.label(gtx, label, x+dp(80), y, width-dp(80), 12, fade(white, 0.8*al), text.Start, 1)
			y += dp(22)
		}
		if more > 0 {
			word := fmt.Sprintf("and %d more steps", more)
			if rows == 0 {
				word = fmt.Sprintf("%d steps", more)
			}
			w.label(gtx, word, x+dp(80), y, width-dp(80), 12, fade(white, 0.5), text.Start, 1)
			y += dp(22)
		}
	}
	// 3. what the tools said
	if t > w.revealEnd() {
		for _, l := range a.said() {
			if y > bottom-dp(20) {
				break
			}
			w.label(gtx, l, x, y, width, 13, white, text.Start, saidLines)
			y += w.textHeight(gtx, l, width, 13, saidLines) + dp(6)
		}
	}
	return y
}

// saidLines is how many lines each tool's words may take under an ask; the
// panel beside it has them in full.
const saidLines = 3

// stepRows says how many of n steps to list where there is room for that many
// rows, and how many are then only counted, in one more row.
func stepRows(n, room int) (rows, more int) {
	if n <= max(1, room) {
		return n, 0
	}
	rows = max(0, room-1)
	return rows, n - rows
}

// drawTalk shows the talk: Kosi's newest words in full, and as many of the
// turns before it as fit above them.
func (w *Window) drawTalk(gtx layout.Context, x, y, width, bottom int, dp func(float64) int) int {
	type line struct {
		call op.CallOp
		h    int
	}
	room := bottom - y
	var turns []line
	for i := len(w.talk) - 1; i >= 0; i-- {
		rec := op.Record(gtx.Ops)
		h := 0
		for j, s := range []string{w.talk[i].You, w.talk[i].Kosi} {
			l := material.Label(w.th, unit.Sp(16), s)
			l.Color = white
			if j == 0 {
				l.TextSize, l.Color = unit.Sp(13), fade(gold, 0.85)
			}
			if i < len(w.talk)-1 {
				l.Color = fade(l.Color, 0.55)
			}
			g := gtx
			g.Constraints = layout.Constraints{Max: image.Pt(width, max(1, room))}
			off := op.Offset(image.Pt(0, h)).Push(gtx.Ops)
			h += l.Layout(g).Size.Y + dp(4)
			off.Pop()
		}
		call := rec.Stop()
		h += dp(8)
		if len(turns) > 0 && h > room {
			break
		}
		room -= h
		turns = append(turns, line{call, h})
	}
	for i := len(turns) - 1; i >= 0; i-- {
		off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
		turns[i].call.Add(gtx.Ops)
		off.Pop()
		y += turns[i].h
	}
	return y
}

// chip draws a tool: its colour, a filled dot when connected, a hollow one
// when not. It returns the chip's width.
func (w *Window) chip(gtx layout.Context, btn *widget.Clickable, x, y int, name string, c color.NRGBA, on bool, dp func(float64) int) int {
	label := name
	if !on {
		label += "  not connected"
	}
	width := dp(38) + w.textWidth(gtx, label, 12)
	h := dp(26)
	r := image.Rect(x, y, x+width, y+h)
	off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Exact(image.Pt(width, h))
	btn.Layout(g, func(gtx layout.Context) layout.Dimensions { return layout.Dimensions{Size: image.Pt(width, h)} })
	off.Pop()
	bg := fade(c, 0.12)
	if btn.Hovered() {
		bg = fade(c, 0.24)
	}
	paint.FillShape(gtx.Ops, bg, clip.UniformRRect(r, w.corner(h/2)).Op(gtx.Ops))
	paint.FillShape(gtx.Ops, fade(c, 0.6), clip.Stroke{Path: clip.UniformRRect(r, w.corner(h/2)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
	dx, dy := float64(x+dp(14)), float64(y+h/2)
	if on {
		dot(gtx.Ops, dx, dy, float64(dp(4)), c)
	} else {
		ring := image.Rect(int(dx)-dp(4), int(dy)-dp(4), int(dx)+dp(4), int(dy)+dp(4))
		paint.FillShape(gtx.Ops, c, clip.Stroke{Path: clip.Ellipse(ring).Path(gtx.Ops), Width: float32(dp(1.2))}.Op())
	}
	w.label(gtx, label, x+dp(24), y+dp(5), width-dp(24), 12, fade(white, 0.92), text.Start, 1)
	return width
}

// nudge is one quiet line under the greeting: an amber dot (something needs
// you), the words in white and where it leads, muted. No box; a hairline
// shows only under the pointer.
func (w *Window) nudge(gtx layout.Context, btn *widget.Clickable, x, y, width int, said, to string, dp func(float64) int) {
	tw := w.textWidth(gtx, to, 12)
	// a long line gives way to the box's width, never the other way round
	sw := min(w.textWidth(gtx, said, 13), width-dp(50)-tw)
	total := dp(16) + sw + dp(14) + tw
	x0 := x + (width-total)/2
	h := dp(26)
	off := op.Offset(image.Pt(x0-dp(10), y)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Exact(image.Pt(total+dp(20), h))
	btn.Layout(g, func(gtx layout.Context) layout.Dimensions { return layout.Dimensions{Size: image.Pt(total+dp(20), h)} })
	off.Pop()
	if btn.Hovered() {
		r := image.Rect(x0-dp(10), y, x0+total+dp(10), y+h)
		paint.FillShape(gtx.Ops, fade(white, 0.18), clip.Stroke{Path: clip.UniformRRect(r, w.corner(h/2)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
	}
	dot(gtx.Ops, float64(x0+dp(4)), float64(y+h/2), float64(dp(7)), fade(amber, 0.18))
	dot(gtx.Ops, float64(x0+dp(4)), float64(y+h/2), float64(dp(3.2)), amber)
	w.label(gtx, said, x0+dp(16), y+dp(4), sw+dp(4), 13, fade(white, 0.9), text.Start, 1)
	w.label(gtx, to, x0+dp(16)+sw+dp(14), y+dp(5), tw+dp(4), 12, muted, text.Start, 1)
}

// drawParts is the row of Studio's parts Kosi can open.
func (w *Window) drawParts(gtx layout.Context, areaW, H float64, dp func(float64) int) {
	h := dp(24)
	widths := make([]int, len(partNames))
	for i, p := range partNames {
		widths[i] = dp(24) + int(float64(len(p.Name))*7.0*float64(dp(1)))
	}
	lines := partLines(widths, dp(6), int(areaW)-dp(48))
	// the dock: one frosted bar behind the parts
	{
		most := 0
		for _, line := range lines {
			total := 0
			for _, i := range line {
				total += widths[i] + dp(6)
			}
			most = max(most, total)
		}
		// no box: one hairline above the parts, fading out at both ends
		top := int(H) - dp(44) - (len(lines)-1)*(h+dp(8)) - dp(10)
		half := most / 2
		for k := 0; k < 24; k++ {
			a := 0.10 * math.Sin(math.Pi*(float64(k)+0.5)/24)
			x0 := int(areaW)/2 - half + k*most/24
			paint.FillShape(gtx.Ops, fade(white, a), clip.Rect{Min: image.Pt(x0, top), Max: image.Pt(x0+most/24+1, top+1)}.Op())
		}
	}
	for li, line := range lines {
		y := int(H) - dp(44) - (len(lines)-1-li)*(h+dp(8))
		total := 0
		for _, i := range line {
			total += widths[i] + dp(6)
		}
		x := (int(areaW) - total + dp(6)) / 2
		for _, i := range line {
			p := partNames[i]
			r := image.Rect(x, y, x+widths[i], y+h)
			off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
			g := gtx
			g.Constraints = layout.Exact(image.Pt(widths[i], h))
			w.parts[i].Layout(g, func(gtx layout.Context) layout.Dimensions { return layout.Dimensions{Size: image.Pt(widths[i], h)} })
			off.Pop()
			open := w.panel != nil && w.panel.View == p.View
			tc := fade(white, 0.62)
			switch {
			case open:
				paint.FillShape(gtx.Ops, fade(gold, 0.16), clip.UniformRRect(r, w.corner(h/2)).Op(gtx.Ops))
				paint.FillShape(gtx.Ops, fade(gold, 0.55), clip.Stroke{Path: clip.UniformRRect(r, w.corner(h/2)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
				tc = goldPale
			case w.parts[i].Hovered():
				paint.FillShape(gtx.Ops, fade(white, 0.07), clip.UniformRRect(r, w.corner(h/2)).Op(gtx.Ops))
				tc = white
			}
			w.label(gtx, p.Name, x, y+dp(4), widths[i], 11, tc, text.Middle, 1)
			x += widths[i] + dp(6)
		}
	}
}

// partLines splits the parts' chips into rows that fit room, as evenly as
// it can, so every part stays reachable however narrow Kosi's side is.
func partLines(widths []int, gap, room int) [][]int {
	total := 0
	for _, w := range widths {
		total += w + gap
	}
	rows := 1
	if room > 0 {
		for rows < len(widths) && total/rows > room {
			rows++
		}
	}
	for {
		var lines [][]int
		var line []int
		used, aim := 0, total/rows
		for i, w := range widths {
			if len(line) > 0 && (used+w > room || (used+w+gap > aim+gap && len(lines) < rows-1)) {
				lines = append(lines, line)
				line, used = nil, 0
			}
			line = append(line, i)
			used += w + gap
		}
		lines = append(lines, line)
		if len(lines) <= rows || rows >= len(widths) {
			return lines
		}
		rows++
	}
}

// drawPanel shows one of Studio's parts, read by Kosi.
func (w *Window) drawPanel(gtx layout.Context, x, y, width, height int, dp func(float64) int) {
	a := ease(w.panelOpen)
	r := image.Rect(x, y, x+width, y+height)
	paint.FillShape(gtx.Ops, fade(panelFill, a), clip.Rect(r).Op())
	if w.nx.on {
		edge := []point2{{float64(x), float64(y + dp(8))}, {float64(x), float64(y + height - dp(8))}}
		if width == gtx.Constraints.Max.X { // the panel lies below, not beside
			edge = []point2{{float64(x + dp(8)), float64(y)}, {float64(x + width - dp(8)), float64(y)}}
		}
		lightLine(gtx.Ops, edge, float64(gtx.Metric.PxPerDp), a, whiteLight)
	}
	for i := 0; i < 6 && !w.nx.on; i++ { // a golden hairline that fades down the edge
		seg := image.Rect(x, y+height*i/6, x+dp(1), y+height*(i+1)/6)
		paint.FillShape(gtx.Ops, fade(gold, a*(0.45-0.06*float64(i))), clip.Rect(seg).Op())
	}
	pad := dp(24)
	cy := y + dp(20)
	name, told := w.loading, w.who()+" is reading it…"
	var items []partRow
	if w.panel != nil {
		name, told, items = w.panel.Name, w.panel.Told, w.panel.Items
	}
	w.label(gtx, w.heading("opened"), x+pad, cy, width-2*pad, typeLabel, fade(gold, a), text.Start, 1)
	// the close button
	{
		bs := dp(28)
		off := op.Offset(image.Pt(x+width-pad-bs, cy-dp(6))).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(image.Pt(bs, bs))
		w.closeBtn.Layout(g, func(gtx layout.Context) layout.Dimensions {
			c := fade(white, 0.5)
			if w.closeBtn.Hovered() {
				c = white
			}
			m := float64(bs) / 2
			s := float64(dp(6))
			segment(gtx.Ops, point2{m - s, m - s}, point2{m + s, m + s}, float32(dp(1.5)), c)
			segment(gtx.Ops, point2{m + s, m - s}, point2{m - s, m + s}, float32(dp(1.5)), c)
			return layout.Dimensions{Size: image.Pt(bs, bs)}
		})
		off.Pop()
	}
	cy += dp(18)
	w.label(gtx, name, x+pad, cy, width-2*pad, typeTitle+4, fade(white, a), text.Start, 1)
	cy += dp(40)
	tc := fade(white, 0.62*a)
	if w.panel != nil && w.panel.Error != "" {
		tc = fade(red, a)
	}
	w.label(gtx, told, x+pad, cy, width-2*pad, 13, tc, text.Start, 3)
	cy += dp(46)
	paint.FillShape(gtx.Ops, fade(gold, 0.16*a), clip.Rect(image.Rect(x+pad, cy, x+width-pad, cy+dp(1))).Op())
	cy += dp(14)
	if w.panel != nil && len(w.panel.Actions) > 0 {
		ax := x + pad
		for i, act := range w.panel.Actions {
			if i >= len(w.actBtns) {
				break
			}
			ax += w.chip(gtx, &w.actBtns[i], ax, cy, act.Label, amber, true, dp) + dp(8)
		}
		cy += dp(36)
	}
	if w.acted != "" {
		c := fade(white, 0.8*a)
		if strings.Contains(w.acted, "did not happen") {
			c = fade(red, a)
		}
		w.label(gtx, w.acted, x+pad, cy, width-2*pad, 12, c, text.Start, 2)
		cy += dp(36)
	}
	bottom := y + height
	if w.pending != nil {
		bottom = w.drawConfirm(gtx, x+pad, y+height-dp(12), width-2*pad, dp) - dp(10)
	}
	if w.panel != nil && w.panel.drawing != nil {
		side := width - 2*pad
		if room := y + height - cy - dp(16); room < side {
			side = room
		}
		if w.panel.View == "network" { // a wide map: its own shape, the notes under it
			d := w.panel.drawing
			tall := int(float32(width-2*pad) * d.box[3] / d.box[2])
			bg := image.Rect(x+pad, cy, x+width-pad, cy+tall)
			paint.FillShape(gtx.Ops, color.NRGBA{R: 5, G: 5, B: 7, A: 255}, clip.UniformRRect(bg, dp(10)).Op(gtx.Ops))
			d.paintIn(gtx.Ops, func(s string, lx, ly, lw int, px float32, c color.NRGBA, al text.Alignment) {
				w.label(gtx, s, lx, ly, lw, px/gtx.Metric.PxPerSp, c, al, 1)
			}, x+pad, cy, width-2*pad, tall)
			cy += tall + dp(12)
			side = 0
		}
		if side > dp(40) && w.panel.View != "network" {
			bg := image.Rect(x+pad, cy, x+pad+side, cy+side)
			paint.FillShape(gtx.Ops, color.NRGBA{R: 5, G: 5, B: 7, A: 255}, clip.UniformRRect(bg, dp(10)).Op(gtx.Ops))
			w.panel.drawing.paint(gtx.Ops, func(s string, lx, ly, lw int, px float32, c color.NRGBA, al text.Alignment) {
				w.label(gtx, s, lx, ly, lw, px/gtx.Metric.PxPerSp, c, al, 1)
			}, x+pad, cy, side)
		}
		if w.panel.View != "network" { // a Designs answer is the drawing alone
			return
		}
	}
	if len(items) == 0 {
		// an empty part says what it will hold and how to fill it
		if w.panel != nil && w.panel.Empty != "" {
			card := image.Rect(x+pad, cy, x+width-pad, cy+dp(96))
			paint.FillShape(gtx.Ops, fade(gold, 0.04*a), clip.UniformRRect(card, dp(12)).Op(gtx.Ops))
			paint.FillShape(gtx.Ops, fade(gold, 0.22*a), clip.Stroke{Path: clip.UniformRRect(card, dp(12)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
			w.label(gtx, "NOTHING HERE YET", x+pad+dp(16), cy+dp(14), width-2*pad-dp(32), typeLabel, fade(gold, a), text.Start, 1)
			w.label(gtx, w.panel.Empty, x+pad+dp(16), cy+dp(34), width-2*pad-dp(32), 13, fade(white, 0.78*a), text.Start, 3)
		}
		return
	}
	// the rows, scrolling
	off := op.Offset(image.Pt(x+pad, cy)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Exact(image.Pt(width-2*pad, max(0, bottom-cy-dp(12))))
	list := material.List(w.th, &w.list)
	list.AnchorStrategy = material.Overlay
	list.Layout(g, len(items), func(gtx layout.Context, i int) layout.Dimensions {
		it := items[i]
		return layout.Inset{Bottom: unit.Dp(8)}.Layout(gtx, func(gtx layout.Context) layout.Dimensions {
			return w.card(gtx, a, func(gtx layout.Context) layout.Dimensions {
				return w.rowBody(gtx, it, i, a)
			})
		})
	})
	off.Pop()
}

// card is a row of a panel: a faint warm tile with a fine edge.
func (w *Window) card(gtx layout.Context, a float64, body layout.Widget) layout.Dimensions {
	m := layout.Inset{Top: unit.Dp(11), Bottom: unit.Dp(11), Left: unit.Dp(12), Right: unit.Dp(12)}
	return layout.Background{}.Layout(gtx, func(gtx layout.Context) layout.Dimensions {
		r := image.Rectangle{Max: gtx.Constraints.Min}
		paint.FillShape(gtx.Ops, fade(cardFill, a), clip.UniformRRect(r, w.corner(gtx.Dp(12))).Op(gtx.Ops))
		paint.FillShape(gtx.Ops, fade(white, 0.06*a), clip.Stroke{Path: clip.UniformRRect(r, w.corner(gtx.Dp(12))).Path(gtx.Ops), Width: float32(gtx.Dp(1))}.Op())
		return layout.Dimensions{Size: gtx.Constraints.Min}
	}, func(gtx layout.Context) layout.Dimensions { return m.Layout(gtx, body) })
}

// rowBody is what a panel row says: its state, title, detail and action.
func (w *Window) rowBody(gtx layout.Context, it partRow, i int, a float64) layout.Dimensions {
	return layout.Flex{Axis: layout.Horizontal}.Layout(gtx,
		layout.Rigid(func(gtx layout.Context) layout.Dimensions {
			sz := gtx.Dp(14)
			c := stateColour(it.State)
			if c.A > 0 {
				dot(gtx.Ops, float64(sz)/2-2, float64(gtx.Dp(8)), float64(gtx.Dp(3.5)), c)
			}
			return layout.Dimensions{Size: image.Pt(sz, sz)}
		}),
		layout.Flexed(1, func(gtx layout.Context) layout.Dimensions {
			return layout.Flex{Axis: layout.Vertical}.Layout(gtx,
				layout.Rigid(func(gtx layout.Context) layout.Dimensions {
					l := material.Label(w.th, unit.Sp(14), it.Title)
					l.Color = fade(white, a)
					l.Font.Weight = font.Medium
					l.MaxLines = 2
					return l.Layout(gtx)
				}),
				layout.Rigid(func(gtx layout.Context) layout.Dimensions {
					if it.Detail == "" {
						return layout.Dimensions{}
					}
					l := material.Label(w.th, unit.Sp(12), it.Detail)
					l.Color = fade(white, 0.55*a)
					l.MaxLines = 3
					if it.whole {
						l.Color, l.TextSize, l.MaxLines = fade(white, 0.88*a), unit.Sp(13), 0
					}
					return l.Layout(gtx)
				}),
				layout.Rigid(func(gtx layout.Context) layout.Dimensions {
					if (it.Action == nil && it.Trace == "") || i >= len(w.rowBtns) {
						return layout.Dimensions{}
					}
					return layout.Inset{Top: unit.Dp(6)}.Layout(gtx, func(gtx layout.Context) layout.Dimensions {
						return layout.Flex{Axis: layout.Horizontal}.Layout(gtx,
							layout.Rigid(func(gtx layout.Context) layout.Dimensions {
								if it.Action == nil {
									return layout.Dimensions{}
								}
								return layout.Inset{Right: unit.Dp(8)}.Layout(gtx, func(gtx layout.Context) layout.Dimensions {
									return w.smallButton(gtx, &w.rowBtns[i], it.Action.Label, gold, a)
								})
							}),
							layout.Rigid(func(gtx layout.Context) layout.Dimensions {
								if it.Trace == "" {
									return layout.Dimensions{}
								}
								return w.smallButton(gtx, &w.traceRow[i], "Trace", muted, a)
							}),
						)
					})
				}),
			)
		}),
		layout.Rigid(func(gtx layout.Context) layout.Dimensions {
			return w.statePill(gtx, it.State, a)
		}),
	)
}

// statePill names a row's state in a small coloured pill on the right.
func (w *Window) statePill(gtx layout.Context, state string, a float64) layout.Dimensions {
	c := stateColour(state)
	if c.A == 0 || state == "" {
		return layout.Dimensions{}
	}
	gtx.Constraints.Min = image.Point{}
	l := material.Label(w.th, unit.Sp(10.5), state)
	l.Color = fade(c, a)
	l.MaxLines = 1
	m := op.Record(gtx.Ops)
	dims := layout.Inset{Top: unit.Dp(2), Bottom: unit.Dp(3), Left: unit.Dp(9), Right: unit.Dp(9)}.Layout(gtx, l.Layout)
	call := m.Stop()
	r := image.Rectangle{Max: dims.Size}
	paint.FillShape(gtx.Ops, fade(c, 0.12*a), clip.UniformRRect(r, dims.Size.Y/2).Op(gtx.Ops))
	call.Add(gtx.Ops)
	return dims
}

// smallButton is a small outlined button laid out in a list row.
func (w *Window) smallButton(gtx layout.Context, btn *widget.Clickable, name string, c color.NRGBA, a float64) layout.Dimensions {
	gtx.Constraints.Min = image.Point{}
	return btn.Layout(gtx, func(gtx layout.Context) layout.Dimensions {
		gtx.Constraints.Min = image.Point{}
		l := material.Label(w.th, unit.Sp(12), name)
		l.Color = fade(white, 0.95*a)
		l.MaxLines = 1
		m := op.Record(gtx.Ops)
		dims := layout.Inset{Top: unit.Dp(4), Bottom: unit.Dp(4), Left: unit.Dp(14), Right: unit.Dp(14)}.Layout(gtx, l.Layout)
		call := m.Stop()
		r := image.Rectangle{Max: dims.Size}
		bg := fade(c, 0.14*a)
		if btn.Hovered() {
			bg = fade(c, 0.3*a)
		}
		rr := w.corner(dims.Size.Y / 2)
		paint.FillShape(gtx.Ops, bg, clip.UniformRRect(r, rr).Op(gtx.Ops))
		paint.FillShape(gtx.Ops, fade(c, 0.7*a), clip.Stroke{Path: clip.UniformRRect(r, rr).Path(gtx.Ops), Width: float32(gtx.Dp(1))}.Op())
		call.Add(gtx.Ops)
		return dims
	})
}

// drawConfirm is Kosi's question before an action: what it will do, and Yes
// or Cancel. It sits at the panel's foot; it returns the top it used.
func (w *Window) drawConfirm(gtx layout.Context, x, foot, width int, dp func(float64) int) int {
	p := w.pending
	h := dp(164)
	top := foot - h
	r := image.Rect(x, top, x+width, foot)
	glow(gtx, r, w.corner(dp(14)), 0.6)
	glass(gtx, r, w.corner(dp(14)), 0.2)
	// amber means "waiting for your yes": the one card with colour
	paint.FillShape(gtx.Ops, fade(amber, 0.7), clip.Stroke{Path: clip.UniformRRect(r, w.corner(dp(14))).Path(gtx.Ops), Width: float32(dp(1))}.Op())
	w.label(gtx, w.heading("asks first")+"  ·  "+p.Label, x+dp(14), top+dp(10), width-dp(28), typeLabel, amber, text.Start, 1)
	w.label(gtx, p.Ask, x+dp(14), top+dp(28), width-dp(28), 12, fade(white, 0.85), text.Start, 3)
	where := "stays on this computer"
	if len(p.Touches) > 0 {
		where = "reaches " + strings.Join(p.Touches, ", ")
	}
	w.label(gtx, p.Action+"  ·  "+paramsLine(p.Params), x+dp(14), top+dp(84), width-dp(28), 11, amber, text.Start, 2)
	w.label(gtx, where+"  ·  runs once  ·  waits "+fmt.Sprint((p.ExpiresIn+59)/60)+" min", x+dp(14), top+dp(106), width-dp(28), 10, fade(white, 0.5), text.Start, 1)
	by := foot - dp(36)
	bx := x + dp(14)
	bx += w.chip(gtx, &w.yesBtn, bx, by, "Yes, "+strings.ToLower(p.Label), green, true, dp) + dp(8)
	w.chip(gtx, &w.noBtn, bx, by, "Cancel", white, true, dp)
	return top
}

// drawQuestion is a helper agent's question while it works: over everything,
// since the helper stands still until you answer. All its words are there;
// long ones scroll.
func (w *Window) drawQuestion(gtx layout.Context, areaW, H int, dp func(float64) int) {
	c := w.question
	width := min(dp(620), areaW-dp(48))
	// as tall as its words need (about 7 dp a letter, 18 a line), up to a point
	lines := 0
	for _, l := range strings.Split(c.Ask, "\n") {
		lines += 1 + len(l)*dp(7)/max(1, width-dp(36))
	}
	h := min(dp(120)+lines*dp(18), dp(300), H-dp(150))
	x, top := (areaW-width)/2, H-dp(118)-h
	r := image.Rect(x, top, x+width, top+h)
	paint.FillShape(gtx.Ops, color.NRGBA{R: 14, G: 12, B: 10, A: 250}, clip.UniformRRect(r, dp(14)).Op(gtx.Ops))
	paint.FillShape(gtx.Ops, fade(amber, 0.8), clip.Stroke{Path: clip.UniformRRect(r, dp(14)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
	in := width - 2*dp(18)
	w.label(gtx, w.heading("asks first"), x+dp(18), top+dp(14), in, typeLabel, amber, text.Start, 1)
	off := op.Offset(image.Pt(x+dp(18), top+dp(36))).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Exact(image.Pt(in, h-dp(36)-dp(74)))
	material.List(w.th, &w.helpList).Layout(g, 1, func(gtx layout.Context, _ int) layout.Dimensions {
		l := material.Label(w.th, unit.Sp(14), c.Ask)
		l.Color = white
		return l.Layout(gtx)
	})
	off.Pop()
	yes, once := "Yes, do this step", "Only this one step, once"
	if c.Action == chatAction {
		yes, once = "Yes, use the cloud", "Until you turn it off"
	}
	if c.Action == jobAction {
		yes, once = "Yes, from now on", "Until you stop it in Jobs"
	}
	foot, col := fmt.Sprintf(once+"  ·  no answer in %d minutes means no", (c.ExpiresIn+59)/60), fade(white, 0.5)
	switch {
	case w.answering:
		foot = "Telling Studio…"
	case c.Error != "":
		foot, col = "That did not arrive: "+c.Error, red
	}
	w.label(gtx, foot, x+dp(18), top+h-dp(66), in, 11, col, text.Start, 1)
	bx := x + dp(18)
	bx += w.chip(gtx, &w.helpYes, bx, top+h-dp(42), yes, green, true, dp) + dp(8)
	w.chip(gtx, &w.helpNo, bx, top+h-dp(42), "No", white, true, dp)
}

func stateColour(s string) color.NRGBA {
	switch s {
	case "on", "passed":
		return green
	case "failed":
		return red
	case "working":
		return flame
	case "off":
		return fade(white, 0.35)
	}
	return color.NRGBA{}
}

// drawNotice draws a notice card at the top right of Kosi's side.
func (w *Window) drawNotice(gtx layout.Context, areaW int, dp func(float64) int) {
	n := w.notice
	width := dp(340)
	x, y := areaW-width-dp(18), dp(18)
	h := dp(110)
	r := image.Rect(x, y, x+width, y+h)
	paint.FillShape(gtx.Ops, color.NRGBA{R: 22, G: 22, B: 30, A: 245}, clip.UniformRRect(r, dp(12)).Op(gtx.Ops))
	paint.FillShape(gtx.Ops, fade(amber, 0.6), clip.Stroke{Path: clip.UniformRRect(r, dp(12)).Path(gtx.Ops), Width: float32(dp(1))}.Op())
	w.label(gtx, n.Text, x+dp(16), y+dp(14), width-dp(32), 13, white, text.Start, 3)
	bx := x + width - dp(16)
	for i := len(n.Actions) - 1; i >= 0; i-- {
		act := n.Actions[i]
		bw := dp(24) + int(float64(len(act.Label))*7.4*float64(dp(1)))
		bx -= bw
		off := op.Offset(image.Pt(bx, y+h-dp(40))).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Exact(image.Pt(bw, dp(28)))
		b := material.Button(w.th, &act.btn, act.Label)
		b.TextSize = unit.Sp(12)
		b.Inset = layout.UniformInset(unit.Dp(5))
		b.CornerRadius = unit.Dp(14)
		if i < len(n.Actions)-1 {
			b.Background = fade(white, 0.12)
			b.Color = white
		}
		b.Layout(g)
		off.Pop()
		bx -= dp(8)
	}
}

func (w *Window) label(gtx layout.Context, s string, x, y, width int, sp float32, c color.NRGBA, align text.Alignment, lines int) {
	off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Constraints{Min: image.Pt(width, 0), Max: image.Pt(width, gtx.Constraints.Max.Y)}
	l := material.Label(w.th, unit.Sp(sp), s)
	l.Color = c
	l.Alignment = align
	l.MaxLines = lines
	l.Layout(g)
	off.Pop()
}

// textHeight is how tall text is in width, as label draws it.
func (w *Window) textHeight(gtx layout.Context, s string, width int, sp float32, lines int) int {
	hidden := op.Record(gtx.Ops)
	g := gtx
	g.Constraints = layout.Constraints{Max: image.Pt(width, gtx.Constraints.Max.Y)}
	l := material.Label(w.th, unit.Sp(sp), s)
	l.MaxLines = lines
	d := l.Layout(g)
	hidden.Stop()
	return d.Size.Y
}

// textWidth is how wide one line of text is, as label draws it.
func (w *Window) textWidth(gtx layout.Context, s string, sp float32) int {
	hidden := op.Record(gtx.Ops)
	g := gtx
	g.Constraints = layout.Constraints{Max: image.Pt(1<<20, 1<<20)}
	l := material.Label(w.th, unit.Sp(sp), s)
	l.MaxLines = 1
	d := l.Layout(g)
	hidden.Stop()
	return d.Size.X
}

func (w *Window) spinner(gtx layout.Context, x, y, t float64) {
	for i := 0; i < 12; i++ {
		a := t*2 + float64(i)*math.Pi/6
		alpha := uint8(40 + 200*math.Pow(0.5+0.5*math.Cos(float64(i)*math.Pi/6), 4))
		dot(gtx.Ops, x+math.Cos(a)*18, y+math.Sin(a)*18, 2.5, color.NRGBA{R: 240, G: 238, B: 232, A: alpha})
	}
}

// paintFrame draws Kosi: glow, far walls, nucleus, near walls, sparks.
func paintFrame(ops *op.Ops, f frame, think float64) {
	glow := mix(goldPale, flame, think)
	if f.Inside < 1 {
		for i := 8; i >= 1; i-- {
			r := f.Radius * (1 + float64(i)*0.035)
			c := glow
			c.A = uint8((1.2 + 5.8*think) * (1 - f.Inside))
			dot(ops, f.Center.X, f.Center.Y, r, c)
		}
	}
	in := f.Inside
	for _, fc := range f.Faces {
		if fc.Front {
			continue
		}
		// from inside, the far walls are the cell's inner wall: lit, firing
		if in > 0 {
			wall := color.NRGBA{R: uint8(12 + 14*fc.Shade), G: uint8(11 + 12*fc.Shade), B: uint8(18 + 20*fc.Shade), A: uint8(200 * in * fc.Fade)}
			fill(ops, fc.Pts, wall)
			if fc.Fire > 0.02 {
				a := flame
				a.A = uint8(math.Min(255, 80*fc.Fire*fc.Fade*in))
				fill(ops, fc.Pts, a)
			}
		}
		c := mix(goldPale, flame, fc.Fire*in)
		c.A = uint8((24 + 50*in) * fc.Fade)
		stroke(ops, fc.Pts, 1, c)
	}
	if in > 0 {
		// the nucleus' own light
		for i := 6; i >= 1; i-- {
			c := mix(white, flame, think)
			c.A = uint8((3 + 5*think) * in)
			dot(ops, f.Center.X, f.Center.Y, f.Core*(1+float64(i)*0.18), c)
		}
	}
	for _, l := range f.Nucleus {
		c := mix(byLook(color.NRGBA{R: 236, G: 238, B: 245, A: 80}, color.NRGBA{R: 255, G: 214, B: 140, A: 90}), color.NRGBA{R: 255, G: 192, B: 72, A: 190}, think)
		segment(ops, l.A, l.B, 1.2, c)
	}
	for _, fc := range f.Faces {
		if !fc.Front {
			continue
		}
		body := color.NRGBA{R: uint8(9 + 22*fc.Shade), G: uint8(9 + 22*fc.Shade), B: uint8(11 + 26*fc.Shade), A: uint8(232 * fc.Fade)}
		if golden {
			body = color.NRGBA{R: uint8(14 + 34*fc.Shade), G: uint8(11 + 25*fc.Shade), B: uint8(8 + 12*fc.Shade), A: uint8(228 * fc.Fade)}
		}
		fill(ops, fc.Pts, body)
		if fc.Fire > 0.02 {
			a := mix(byLook(color.NRGBA{R: 236, G: 238, B: 245, A: 255}, flame), flame, think) // white (or gold) at rest, gold in thought
			a.A = uint8(math.Min(255, (60+140*think)*fc.Fire*fc.Fade))
			fill(ops, fc.Pts, a)
		}
		fire := fc.Fire * think
		if golden {
			fire = fc.Fire // gold: the orb's cells glow at rest too
		}
		line := mix(goldPale, flame, fire)
		line.A = uint8((80 + 160*fc.Shade) * fc.Fade)
		stroke(ops, fc.Pts, 1.3, line)
		node := goldPale
		node.A = uint8(140 * fc.Shade * fc.Fade)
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

// paintShip draws the ship's trail and the half of its ring behind Kosi
// (front false), or the half in front (front true).
func paintShip(ops *op.Ops, s shipFrame, front bool, think float64) {
	glow := mix(flame, white, 0.25)
	if !front {
		for _, t := range s.Trail {
			c := glow
			c.A = uint8(math.Min(255, 190*t.Bright))
			dot(ops, t.P.X, t.P.Y, t.R, c)
			c.A = uint8(math.Min(255, 22*t.Bright))
			dot(ops, t.P.X, t.P.Y, t.R*2, c)
		}
	}
	ring := mix(white, flame, 0.35+0.5*think)
	// the band itself, then its sparks
	var band []point2
	for _, r := range s.Band {
		if (r.Warm > 0.5) == front {
			band = append(band, r.P)
		} else if len(band) > 1 {
			strokeOpen(ops, band, 3, fade(ring, 0.18*s.Amount))
			strokeOpen(ops, band, 1, fade(ring, 0.45*s.Amount))
			band = band[:0]
		}
	}
	if len(band) > 1 {
		strokeOpen(ops, band, 3, fade(ring, 0.18*s.Amount))
		strokeOpen(ops, band, 1, fade(ring, 0.45*s.Amount))
	}
	for _, r := range s.Ring {
		if (r.Warm > 0.5) != front {
			continue
		}
		c := ring
		c.A = uint8(math.Min(255, 230*r.Bright))
		dot(ops, r.P.X, r.P.Y, r.R, c)
	}
}

// strokeOpen draws a line through the points without closing it.
func strokeOpen(ops *op.Ops, pts []point2, width float32, c color.NRGBA) {
	if len(pts) < 2 || c.A == 0 {
		return
	}
	var p clip.Path
	p.Begin(ops)
	p.MoveTo(f32.Pt(float32(pts[0].X), float32(pts[0].Y)))
	for _, q := range pts[1:] {
		p.LineTo(f32.Pt(float32(q.X), float32(q.Y)))
	}
	paint.FillShape(ops, c, clip.Stroke{Path: p.End(), Width: width}.Op())
}

// drawThoughts shows, inside Kosi, what it is thinking about the ask: the
// tools it picked around the top of the nucleus (each connected or not), the
// steps it took around the bottom as they are done, with their times.
func (w *Window) drawThoughts(gtx layout.Context, fr frame, t float64, dp func(float64) int) {
	in := ease(fr.Inside)
	cx, cy := fr.Center.X, fr.Center.Y
	// the thoughts sit on a ring around the nucleus that fits the window
	room := math.Min(math.Min(cx, cy), float64(gtx.Constraints.Max.Y)-cy-float64(dp(90))) // above the ask box
	core := math.Min(math.Max(fr.Core, float64(dp(50))), room*0.45)
	ring := math.Min(core+float64(dp(60)), float64(room)-float64(dp(30)))
	labelW := int(math.Max(float64(dp(120)), math.Min(float64(dp(240)), cx-ring*0.55-float64(dp(30)))))
	// a dark veil behind the thoughts, so the words read over the wall
	for i := 5; i >= 1; i-- {
		dot(gtx.Ops, cx, cy, ring+float64(dp(40))*float64(i)/5+float64(dp(40)), color.NRGBA{R: 5, G: 5, B: 9, A: uint8(55 * in)})
	}
	top := math.Max(float64(dp(36)), cy-ring-float64(dp(130)))
	if w.asked != "" {
		plate(gtx, image.Rect(int(cx)-dp(300), int(top)-dp(6), int(cx)+dp(300), int(top)+dp(48)), in)
		w.label(gtx, "“"+w.asked+"”", int(cx)-dp(300), int(top), dp(600), 16, fade(white, 0.9*in), text.Middle, 1)
	}
	p, steps := w.planNow(), w.stepsNow()
	if d := w.thinkArt; d != nil {
		// Kosika Designs drew the thinking round an empty middle: the
		// nucleus shows through it
		boxW := math.Min(float64(gtx.Constraints.Max.X)-float64(dp(40)), float64(dp(860)))
		boxH := float64(gtx.Constraints.Max.Y) - (top + float64(dp(62))) - float64(dp(150))
		k := math.Min(boxW/float64(d.box[2]), boxH/float64(d.box[3]))
		dw, dh := float64(d.box[2])*k, float64(d.box[3])*k
		y0 := math.Max(top+float64(dp(60)), cy-dh/2)
		op := paint.PushOpacity(gtx.Ops, float32(in))
		d.paintIn(gtx.Ops, func(s string, lx, ly, lw int, px float32, c color.NRGBA, al text.Alignment) {
			w.label(gtx, s, lx, ly, lw, px/gtx.Metric.PxPerSp, c, al, 1)
		}, int(cx-dw/2), int(y0), int(dw), int(dh))
		op.Pop()
		w.label(gtx, "drawn by Kosika Designs", int(cx)-dp(200), int(y0+dh)+dp(6), dp(400), 10, fade(white, 0.4*in), text.Middle, 1)
		return
	}
	if p == nil && len(steps) == 0 {
		if w.errLine != "" {
			w.label(gtx, w.errLine, int(cx)-dp(260), int(cy+core+float64(dp(16))), dp(520), 13, fade(red, in), text.Middle, 3)
			return
		}
		pulse := 0.55 + 0.45*math.Sin(t*4)
		w.label(gtx, "asking the Brain which tools fit, and whether each is connected", int(cx)-dp(260), int(cy+core+float64(dp(16))), dp(520), 13, fade(flame, in*pulse), text.Middle, 2)
		return
	}
	if p != nil {
		since := t - w.planAt
		head := "PLAN"
		if p.By != "" {
			head += " · by " + p.By
		}
		below := int(top) + dp(26)
		w.label(gtx, head, int(cx)-dp(200), below, dp(400), 12, fade(flame, in*ease(since/0.4)), text.Middle, 1)
		if p.Why != "" {
			w.label(gtx, p.Why, int(cx)-dp(200), below+dp(17), dp(400), 11, fade(white, 0.7*in*ease(since/0.4)), text.Middle, 2)
		}
		// the tools, spread over the upper arc
		n := len(p.Tools)
		for i, tool := range p.Tools {
			show := ease((since - 0.15*float64(i)) / 0.35)
			if show <= 0 {
				continue
			}
			ang := -math.Pi / 2
			if n > 1 {
				ang = -math.Pi*0.85 + math.Pi*0.7*float64(i)/float64(n-1)
			}
			on := i < len(p.On) && p.On[i]
			c := toolColour(tool)
			w.thought(gtx, cx, cy, core, ring, ang, tool, onWord(on), c, on, in*show, labelW, dp)
		}
	} else if w.asking {
		pulse := 0.55 + 0.45*math.Sin(t*4)
		w.label(gtx, "planning…", int(cx)-dp(200), int(top)+dp(26), dp(400), 12, fade(flame, in*pulse), text.Middle, 1)
	}
	// the steps, lit over the lower arc as each one is done
	n := len(steps)
	for i, st := range steps {
		show := ease((t - w.stepShownAt(i)) / 0.4)
		if show <= 0 {
			continue
		}
		ang := math.Pi / 2
		if n > 1 {
			ang = math.Pi*0.15 + math.Pi*0.7*float64(n-1-i)/float64(n-1)
		}
		w.thought(gtx, cx, cy, core, ring, ang, oneLine(st.Label), fmt.Sprintf("%.0f ms", st.Ms), flame, true, in*show, labelW, dp)
	}
}

// planNow is the answer's plan, or the plan Studio told while it works.
func (w *Window) planNow() *plan {
	if w.ans != nil && w.ans.Plan != nil {
		return w.ans.Plan
	}
	return w.livePlan
}

// stepsNow is the answer's steps, or the steps done so far.
func (w *Window) stepsNow() []step {
	if w.ans != nil {
		return w.ans.Steps
	}
	return w.liveSteps
}

// stepShownAt is when step i lights: when Studio told it, or, for a step
// that only came with the answer, one after another from the answer.
func (w *Window) stepShownAt(i int) float64 {
	if i < len(w.stepAt) {
		return w.stepAt[i]
	}
	last := w.ansAt + 0.4 - 0.45
	if len(w.stepAt) > 0 {
		last = math.Max(last, w.stepAt[len(w.stepAt)-1])
	}
	return last + 0.45*float64(i-len(w.stepAt)+1)
}

// revealEnd is when the last step of the answer has lit.
func (w *Window) revealEnd() float64 {
	if w.ans == nil {
		return 0
	}
	end := w.ansAt + 0.5
	if n := len(w.ans.Steps); n > 0 {
		end = math.Max(end, w.stepShownAt(n-1)+0.4)
	}
	return end
}

func onWord(on bool) string {
	if on {
		return "connected"
	}
	return "not connected"
}

// thought is one lit point on the inner wall: a thread from the nucleus,
// a node, and its words beside it.
func (w *Window) thought(gtx layout.Context, cx, cy, core, ring, ang float64, title, detail string, c color.NRGBA, filled bool, a float64, labelW int, dp func(float64) int) {
	ca, sa := math.Cos(ang), math.Sin(ang)
	from := point2{cx + ca*core*0.9, cy + sa*core*0.9}
	to := point2{cx + ca*ring, cy + sa*ring}
	segment(gtx.Ops, from, to, float32(dp(1)), fade(c, 0.55*a))
	r := float64(dp(5))
	dot(gtx.Ops, to.X, to.Y, r*2.2, fade(c, 0.15*a))
	if filled {
		dot(gtx.Ops, to.X, to.Y, r, fade(c, a))
	} else {
		paint.FillShape(gtx.Ops, fade(c, a), clip.Stroke{Path: clip.Ellipse(image.Rect(int(to.X-r), int(to.Y-r), int(to.X+r), int(to.Y+r))).Path(gtx.Ops), Width: float32(dp(1.2))}.Op())
	}
	gap := dp(12)
	x, align := int(to.X)+gap, text.Start
	if ca < -0.2 {
		x, align = int(to.X)-gap-labelW, text.End
	} else if ca <= 0.2 {
		x, align = int(to.X)-labelW/2, text.Middle
	}
	y := int(to.Y) - dp(9)
	if ca > -0.2 && ca < 0.2 {
		if sa < 0 {
			y = int(to.Y) - dp(42)
		} else {
			y = int(to.Y) + dp(10)
		}
	}
	plate(gtx, image.Rect(x-dp(8), y-dp(19), x+labelW+dp(8), y+dp(38)), a)
	w.label(gtx, detail, x, y-dp(15), labelW, 11, fade(c, 0.95*a), align, 1)
	w.label(gtx, title, x, y, labelW, 13, fade(white, a), align, 2)
}

// plate is a dark rounded backing, so words stay readable on Kosi's lit
// inner wall.
func plate(gtx layout.Context, r image.Rectangle, a float64) {
	paint.FillShape(gtx.Ops, color.NRGBA{R: 10, G: 9, B: 8, A: uint8(190 * a)}, clip.UniformRRect(r, gtx.Dp(10)).Op(gtx.Ops))
}
