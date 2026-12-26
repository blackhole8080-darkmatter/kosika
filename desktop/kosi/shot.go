package kosi

// Shot draws one frame off screen into a PNG, with the same GPU code the
// window uses: a quick check that Kosi draws on a computer, and pictures.

import (
	"encoding/json"
	"fmt"
	"image"
	"image/png"
	"os"

	"gioui.org/gpu/headless"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/unit"
)

// ShotSpec says what one picture shows.
type ShotSpec struct {
	Path        string
	W, H        int
	Shape       int
	Zoom, Think float64
	Text        string // typed in the box
	Asked       string // an ask whose answer is AnswerFile
	AnswerFile  string // a /api/kosi/ask answer, as JSON
	PartFile    string // a /api/kosi/part answer, as JSON
	CardFile    string // a helper's question (a gate card), as JSON
	Chat        string // where the status bar says Kosi's chat goes: laptop or cloud
	At          float64
	Studio      string // Studio's address, to take Kosi's body and helpers from
	Doing       string // what Kosi is shown doing: listening, thinking, working, answering or waiting
	Nexus       bool   // draw Nexus instead of Kosi
}

// Shot builds the body like the window does and draws one frame.
func Shot(o Options, s ShotSpec) error {
	o.Nexus = s.Nexus
	w := New(o)
	if s.Studio != "" {
		st, err := parseStudio(s.Studio)
		if err != nil {
			return err
		}
		w.studio = st
	}
	w.loadBody()
	if s.Nexus {
		w.loadNexus()
		if w.nx.engine == nil {
			return fmt.Errorf("%s", w.nx.problem)
		}
	}
	if w.body == nil {
		return fmt.Errorf("%s", w.problem)
	}
	w.from, w.to, w.morphBegan = s.Shape, s.Shape, -10
	if s.Shape == 7 {
		// the ship: the sphere, flying
		w.from, w.to, w.shipOn, w.ship = 0, 0, true, 1
	}
	w.zoom, w.dive, w.think = s.Zoom, s.Zoom, s.Think
	w.ed.SingleLine = !s.Nexus
	w.ed.SetText(s.Text)
	if s.AnswerFile != "" {
		var a answer
		if err := readJSON(s.AnswerFile, &a); err != nil {
			return err
		}
		w.ans, w.asked, w.ansAt, w.focus = &a, s.Asked, 0, 1
		if said, ok := a.Chat["text"].(string); ok {
			w.talk = []talkTurn{{"Hello Kosi!", "Hello! I'm here. Shall we talk, or is there something you want done?"}, {s.Asked, said}}
		}
		if len(a.Helpers) > 0 {
			w.panel = helpersPart(a.Helpers)
		}
		if a.Caps != nil && s.PartFile == "" {
			w.panel = capsPart(a.Caps)
		}
	}
	w.health.chat = s.Chat
	if s.CardFile != "" {
		w.question = &gateCard{}
		if err := readJSON(s.CardFile, w.question); err != nil {
			return err
		}
	}
	if s.PartFile != "" {
		var p part
		if err := readJSON(s.PartFile, &p); err != nil {
			return err
		}
		p.paintSVG()
		w.panel, w.panelOpen = &p, 1
	}
	if w.panel != nil {
		w.panelOpen = 1
	}
	at := s.At
	if at == 0 {
		at = 9
	}
	win, err := headless.NewWindow(s.W, s.H)
	if err != nil {
		return err
	}
	defer win.Release()
	var ops op.Ops
	gtx := layout.Context{Ops: &ops, Constraints: layout.Exact(image.Pt(s.W, s.H)), Metric: unit.Metric{PxPerDp: 1, PxPerSp: 1}}
	w.travel = at * 0.12 * w.ship
	w.last = at - 0.05
	w.sun.clock, w.sun.spun = at, at*0.13
	w.nx.came, w.nx.turned, w.nx.spun = true, at, at/4
	if doing, err := w.pose(s.Doing, at); err != nil {
		return err
	} else {
		w.sun.settle(doing, w.used)
	}
	w.layout(gtx, at)
	if at > bootTime { // the words and the answer have finished opening
		w.nx.lineAt, w.nx.cardAt = 0, 0
	}
	ops.Reset()
	w.layout(gtx, at+0.02)
	if err := win.Frame(&ops); err != nil {
		return err
	}
	img := image.NewRGBA(image.Rect(0, 0, s.W, s.H))
	if err := win.Screenshot(img); err != nil {
		return err
	}
	f, err := os.Create(s.Path)
	if err != nil {
		return err
	}
	defer f.Close()
	return png.Encode(f, img)
}

func readJSON(path string, into any) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(data, into)
}

// pose puts the window in the state that makes Kosi do this, so a picture
// shows what the window itself would.
func (w *Window) pose(doing string, at float64) (int, error) {
	switch doing {
	case "":
	case "listening":
		if w.ed.Text() == "" {
			w.ed.SetText("What needs me today?")
		}
	case "thinking", "working":
		w.asking, w.asked, w.askAt = true, "What needs me today?", at-5
		w.think, w.peek = 1, 1
		if doing == "working" {
			w.livePlan, w.planAt = &plan{Tools: []string{"Studio"}, On: []bool{true}, By: "word rules"}, at-4
			w.liveSteps, w.stepAt = []step{{Label: "Read Studio's briefing", Ms: 12}}, []float64{at - 3}
		}
	case "answering":
		if w.ans == nil {
			w.ans, w.asked, w.focus = &answer{Chat: map[string]any{"text": "Nothing needs you right now."}}, "What needs me today?", 1
			w.talk = []talkTurn{{w.asked, "Nothing needs you right now."}}
		}
		w.ansAt = at - 1
	case "waiting":
		if w.question == nil {
			return 0, fmt.Errorf("a picture of Kosi waiting needs a question: -shot-card")
		}
	default:
		return 0, fmt.Errorf("Kosi cannot be shown %s", doing)
	}
	return w.doing(at), nil
}
