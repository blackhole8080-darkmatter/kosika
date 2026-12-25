package kosi

// Nexus: Kosi's ally, in the same window.
//
// Nexus is a second face, not a second app. It sends its asks to the same
// Studio, reads the same parts and stops at the same approval gate as Kosi;
// what differs is how it looks and what it keeps in view. Where Kosi is a
// living cell, Nexus is a hologram: one large sphere of points of light that
// changes form with what it does, and a small sphere for each of Studio's
// parts around it. Ctrl+J, the button in the status bar, or "call Nexus" / "call Kosi"
// switches between them.
//
// Like Kosi's body, the shapes are worked out by Kosika
// (kosika/app_assets/nexus_hologram.kos). The window moves and lights them.

import (
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"image/color"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"gioui.org/font"
	"gioui.org/font/opentype"
	"gioui.org/widget"
)

//go:embed fonts/SairaSemiCondensed-Light.ttf
var sairaLight []byte

//go:embed fonts/SairaSemiCondensed-Regular.ttf
var sairaRegular []byte

//go:embed fonts/SairaSemiCondensed-Medium.ttf
var sairaMedium []byte

const nexusFont = "Saira Semi Condensed"

func nexusFonts() []font.FontFace {
	var out []font.FontFace
	for _, f := range []struct {
		ttf    []byte
		weight font.Weight
	}{{sairaRegular, font.Normal}, {sairaLight, font.Light}, {sairaMedium, font.Medium}} {
		face, err := opentype.Parse(f.ttf)
		if err != nil {
			continue
		}
		out = append(out, font.FontFace{Font: font.Font{Typeface: nexusFont, Weight: f.weight}, Face: face})
	}
	return out
}

// nexusLook is Nexus's palette: cyan light on blue-black. Orange is
// only for what waits for you.
var nexusLook = look{"nexus",
	color.NRGBA{R: 92, G: 214, B: 255, A: 255},  // Nexus's light
	color.NRGBA{R: 178, G: 238, B: 255, A: 255}, // the brightest lines
	color.NRGBA{R: 24, G: 104, B: 148, A: 255},  // far lines
	color.NRGBA{R: 5, G: 17, B: 27, A: 226},     // panels
	color.NRGBA{R: 92, G: 214, B: 255, A: 14},   // a row inside a panel
	color.NRGBA{R: 150, G: 204, B: 226, A: 178}, // secondary text
}

// nexusFace is everything the window keeps for Nexus.
type nexusFace struct {
	on      bool
	btn     widget.Clickable // calls the other one
	body    *holoBody
	problem string
	asked   bool // the body was asked for

	tag        bool // takes the pointer over the hologram
	yaw, pitch float64
	dragging   bool
	moved      bool
	px, py     float32
	hover      int // the part whose sphere is under the pointer, or -1
	spots      []spot
	mx, my     float64 // where the pointer is
	over       bool    // it is over the hologram
	form       [holoForms]float64
	field      field

	upAt         float64 // when Nexus came on screen, in window seconds
	came         bool    // upAt is set
	turned, spun float64 // how far the orbits and the large sphere have gone, faster while it works
	line         string  // what Nexus says now, and since when
	lineAt       float64
	cardAt       float64 // when the answer card began to open
	cardFor      *answer
	cardAsk      float64 // the ask whose program the card opened for
	tries        triesFace

	gauges  gauges
	cpu     []float64 // the last minute of processor load
	watched bool      // the gauges are being read
	log     []logLine
	seenAsk float64
	seenAns *answer
	seenErr string
	seenAct string
}

// logLine is one thing that happened, with its time on this computer's clock.
type logLine struct {
	At   time.Time
	Text string
	Kind string // "you", "done", "bad" or "act"
}

func nexusFromStudio(st *studio) (*holoBody, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/nexus-hologram", nil)
	if err != nil {
		return nil, err
	}
	var b holoBody
	if err := st.do(req, 2*time.Minute, &b); err != nil {
		return nil, err
	}
	if problem := b.check(); problem != "" {
		return nil, fmt.Errorf("%s", problem)
	}
	return &b, nil
}

// nexusFromEngine runs nexus_hologram.kos with the Go engine, or reads the
// copy kept from the last time the same file was run.
func nexusFromEngine(engine, file, keepDir string) (*holoBody, error) {
	src, err := os.ReadFile(file)
	if err != nil {
		return nil, fmt.Errorf("nexus_hologram.kos was not found at %s", file)
	}
	sum := sha256.Sum256(append(src, holoAsk()...))
	kept := filepath.Join(keepDir, "nexus-"+hex.EncodeToString(sum[:])[:16]+".json")
	if data, err := os.ReadFile(kept); err == nil {
		var b holoBody
		if json.Unmarshal(data, &b) == nil && b.check() == "" {
			return &b, nil
		}
	}
	line, err := runEngine(engine, file, "nexus_hologram", holoAsk())
	if err != nil {
		return nil, err
	}
	var b holoBody
	if err := json.Unmarshal([]byte(line), &b); err != nil {
		return nil, fmt.Errorf("could not read what Kosika worked out: %v", err)
	}
	if problem := b.check(); problem != "" {
		return nil, fmt.Errorf("%s", problem)
	}
	if data, err := json.Marshal(&b); err == nil {
		_ = os.MkdirAll(keepDir, 0o755)
		_ = os.WriteFile(kept, data, 0o644)
	}
	return &b, nil
}

// loadNexus gets the body: from Kosika's engine here, which is quickest, else
// from Studio.
func (w *Window) loadNexus() {
	w.mu.Lock()
	st, have := w.studio, w.nx.body != nil
	w.mu.Unlock()
	if have {
		return
	}
	var b *holoBody
	err := fmt.Errorf("Kosika's engine or nexus_hologram.kos was not found")
	// nexus_hologram.kos sits beside kosi_cosmos.kos
	if e, sky := findEngine(w.opts.Engine), findCosmos(findOrb(w.opts.Orb)); e != "" && sky != "" {
		b, err = nexusFromEngine(e, filepath.Join(filepath.Dir(sky), "nexus_hologram.kos"), dataDir())
	}
	if b == nil && st != nil {
		b, err = nexusFromStudio(st)
	}
	w.mu.Lock()
	if b != nil {
		w.nx.body, w.nx.problem = b, ""
	} else if w.nx.body == nil {
		w.nx.problem = "Nexus's hologram could not be built: " + err.Error()
		w.nx.asked = false // try again the next time Nexus is called
	}
	w.mu.Unlock()
	w.invalidate()
}

func faceFile() string { return filepath.Join(dataDir(), "face.txt") }

// savedFace says whether Nexus was the one on screen last time.
func savedFace() bool {
	b, err := os.ReadFile(faceFile())
	return err == nil && strings.TrimSpace(string(b)) == "nexus"
}

// who is the one on screen, for words both of them use.
func (w *Window) who() string {
	if w.nx.on {
		return "Nexus"
	}
	return "Kosi"
}

// heading is a small heading in each one's own style: K O S I  O P E N E D
// for Kosi, plain words for Nexus.
func (w *Window) heading(rest string) string {
	if w.nx.on {
		return "Nexus " + rest
	}
	words := strings.Fields(strings.ToUpper("Kosi " + rest))
	for i, wd := range words {
		words[i] = strings.Join(strings.Split(wd, ""), " ")
	}
	return strings.Join(words, "   ")
}

// setNexus puts Nexus (or Kosi) on screen. What is open, asked or waiting
// for a yes stays exactly as it was. Called with w.mu held.
func (w *Window) setNexus(on bool) {
	w.nx.on = on
	w.dive = 0
	w.nx.hover = -1
	w.nx.came = false // it comes up again each time it is called
	if on {
		useLook("nexus")
		w.th.Face = nexusFont
		if !w.nx.asked {
			w.nx.asked = true
			go w.loadNexus()
		}
		if !w.nx.watched {
			w.nx.watched = true
			go w.watchGauges()
		}
	} else {
		useLook(savedLook())
		w.th.Face = "Figtree"
	}
	w.th.Palette.Fg, w.th.Palette.Bg = white, ink
	w.th.Palette.ContrastBg, w.th.Palette.ContrastFg = amber, ink
}

// callFace switches and remembers it for next time.
func (w *Window) callFace(on bool) {
	w.setNexus(on)
	name := "kosi"
	if on {
		name = "nexus"
	}
	_ = os.MkdirAll(dataDir(), 0o755)
	_ = os.WriteFile(faceFile(), []byte(name+"\n"), 0o644)
}

// faceFromWords switches when the ask only calls one of them, such as
// "call Nexus" or "Kosi", so it needs no trip to Studio.
func (w *Window) faceFromWords(q string) bool {
	words := strings.Fields(strings.ToLower(strings.Trim(q, " .!?")))
	if len(words) == 0 || len(words) > 4 {
		return false
	}
	lead := map[string]bool{"call": true, "wake": true, "get": true, "bring": true, "switch": true, "to": true, "up": true, "hey": true, "please": true, "open": true}
	for _, wd := range words[:len(words)-1] {
		if !lead[wd] {
			return false
		}
	}
	switch words[len(words)-1] {
	case "nexus":
		w.callFace(true)
	case "kosi":
		w.callFace(false)
	default:
		return false
	}
	return true
}

// gauges is what this computer says about itself. A share is 0..1; below
// zero means it could not be read, and the window says so.
type gauges struct {
	CPU      float64
	Mem      float64
	MemUsed  float64 // GB
	MemAll   float64 // GB
	Battery  float64
	Charging bool
	Read     bool
	First    bool // the first reading, so the processor's load is not known yet
}

// shares are the readings the hologram shows as arcs. Below 0 is not known.
func (g gauges) shares() []float64 {
	if !g.Read {
		return []float64{-1, -1, -1}
	}
	cpu := g.CPU
	if g.First {
		cpu = -1
	}
	return []float64{cpu, g.Mem, g.Battery}
}

// watchGauges reads this computer every two seconds while Nexus is up. It
// only reads, and nothing it reads leaves the window.
func (w *Window) watchGauges() {
	var before cpuTimes
	for {
		now, ok := readCPU()
		g := readComputer()
		g.CPU, g.Read, g.First = -1, true, ok && before.total == 0
		if ok && now.total > before.total && before.total > 0 {
			g.CPU = math.Max(0, math.Min(1, 1-float64(now.idle-before.idle)/float64(now.total-before.total)))
		}
		before = now
		w.mu.Lock()
		if !w.nx.on {
			w.nx.watched = false
			w.mu.Unlock()
			return
		}
		w.nx.gauges = g
		if g.CPU >= 0 {
			w.nx.cpu = append(w.nx.cpu, g.CPU)
			if len(w.nx.cpu) > 30 {
				w.nx.cpu = w.nx.cpu[len(w.nx.cpu)-30:]
			}
		}
		w.mu.Unlock()
		time.Sleep(2 * time.Second)
	}
}

type cpuTimes struct{ idle, total uint64 }

// keepLog writes down what changed since the last frame: asks, answers and
// what came of an action. It lives in memory only.
func (w *Window) keepLog(now time.Time) {
	add := func(kind, s string) { w.nx.note(now, kind, s) }
	if w.askAt != w.nx.seenAsk {
		w.nx.seenAsk = w.askAt
		add("you", w.asked)
	}
	if w.ans != w.nx.seenAns {
		w.nx.seenAns = w.ans
		if a := w.ans; a != nil {
			switch {
			case a.Error != "" || a.Plan == nil:
				add("bad", "No answer to that one")
			default:
				add("done", strings.Join(a.Plan.Tools, ", ")+", "+tookWords((w.last-w.askAt)*1000))
			}
		}
	}
	if w.errLine != w.nx.seenErr {
		w.nx.seenErr = w.errLine
		add("bad", w.errLine)
	}
	if w.acted != w.nx.seenAct {
		w.nx.seenAct = w.acted
		if !strings.HasSuffix(w.acted, "…") {
			add("act", w.acted)
		}
	}
}

// note adds one line to the log.
func (n *nexusFace) note(now time.Time, kind, s string) {
	if s = oneLine(s); s == "" {
		return
	}
	n.log = append(n.log, logLine{At: now, Text: s, Kind: kind})
	if len(n.log) > 40 {
		n.log = n.log[len(n.log)-40:]
	}
}

func tookWords(ms float64) string {
	if ms < 1000 {
		return fmt.Sprintf("%d ms", int(ms+0.5))
	}
	return fmt.Sprintf("%.1f s", ms/1000)
}

// toolPart is the part whose sphere lights when a plan uses a tool, the one
// the tool belongs to. "" when it belongs to none.
func toolPart(tool string) string {
	switch tool {
	case "Research":
		return "study"
	case "Code helper":
		return "coders"
	case "Capabilities":
		return "tools"
	case "Designs", "Dive":
		return "software"
	}
	return ""
}

func partIndex(view string) int {
	for i, p := range partNames {
		if p.View == view {
			return i
		}
	}
	return -1
}

// litParts says how strongly each part's sphere is lit, 0..1: the part that is open,
// the one under the pointer, the tools a plan is using, and the Brain while
// it plans.
func (w *Window) litParts() []float64 {
	lit := make([]float64, len(partNames))
	set := func(i int, v float64) {
		if i >= 0 && i < len(lit) {
			lit[i] = math.Max(lit[i], v)
		}
	}
	set(w.nx.hover, 0.8)
	if w.panel != nil {
		set(partIndex(w.panel.View), 1)
	}
	if w.loading != "" {
		for i, p := range partNames {
			if p.Name == w.loading {
				set(i, 1)
			}
		}
	}
	if w.asking {
		set(partIndex("brain"), 1)
	}
	if p := w.planNow(); p != nil && (w.asking || w.ans != nil) {
		for _, tool := range p.Tools {
			set(partIndex(toolPart(tool)), 0.9)
		}
	}
	if w.ans != nil && w.ans.Studio != nil && w.ans.Studio.Found {
		set(partIndex(w.ans.Studio.View), 0.9)
	}
	return lit
}

// holoForm is the form the large sphere takes for what Nexus does.
func (w *Window) holoForm(t float64) int {
	switch {
	case w.asking && len(w.tries()) > 0:
		return building
	case w.asking:
		return thinking
	case w.ans != nil && t < math.Max(w.revealEnd(), w.ansAt+4):
		return answering
	case strings.TrimSpace(w.ed.Text()) != "":
		return listening
	}
	return atRest
}

// nexusSays is the one line Nexus says above the ask bar. It only says what
// the window knows: what was checked, what is running, what came back.
func (w *Window) nexusSays(now time.Time, t float64) (line string, quiet string) {
	h := w.health
	switch {
	case w.waiting != "":
		return w.waiting, ""
	case w.pending != nil:
		return "This one needs your yes.", "Nothing runs until you give it"
	case w.asking || (w.ans != nil && t < w.revealEnd()):
		if all := w.tries(); len(all) > 0 {
			return triesSay(all, w.ans != nil)
		}
		if len(w.liveSteps) > 0 {
			return "Working on it.", w.liveSteps[len(w.liveSteps)-1].Label
		}
		return "On it.", "Choosing the tools, and checking each is connected"
	case w.errLine != "":
		return "That didn't work.", w.errLine
	case w.ans != nil:
		if w.ans.Error != "" {
			return "I have no answer for that.", ""
		}
		if all := w.tries(); len(all) > 0 {
			return triesSay(all, true)
		}
		if w.ans.Mind != nil {
			return "Here's what I think.", ""
		}
		return "Here's what came back.", ""
	case w.studio == nil:
		return greeting(now), "Studio isn't running yet, so I can look but not answer"
	case !h.checked:
		return greeting(now), "Checking what's running"
	case !h.studio:
		return greeting(now), "Studio stopped answering. The readings are still live"
	case !h.ollama && !h.router:
		return greeting(now), "No model is running, so I'll work by rules until one is"
	case !h.ollama:
		return greeting(now), "Ollama is off. The model router is carrying the thinking"
	case w.need > 0:
		s := "One thing needs you"
		if w.need > 1 {
			s = fmt.Sprintf("%d things need you", w.need)
		}
		return greeting(now), s
	}
	return greeting(now), "Everything I can check is running"
}
