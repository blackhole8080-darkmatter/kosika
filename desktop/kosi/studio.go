package kosi

// Talking to Kosika Studio: the window only asks; Studio (and through it
// Kosika's own programs) plans and answers, and reads Studio's parts.

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

type studio struct {
	base  string // http://127.0.0.1:PORT
	token string
}

// parseStudio reads the address Studio prints when it starts:
// http://127.0.0.1:PORT/?token=TOKEN
func parseStudio(addr string) (*studio, error) {
	u, err := url.Parse(strings.TrimSpace(addr))
	if err != nil || u.Host == "" {
		return nil, fmt.Errorf("that is not Studio's address: %q", addr)
	}
	if h := u.Hostname(); h != "127.0.0.1" && h != "localhost" {
		return nil, fmt.Errorf("Studio only listens on this computer (127.0.0.1), not %s", h)
	}
	return &studio{base: u.Scheme + "://" + u.Host, token: u.Query().Get("token")}, nil
}

// plan is how Kosi means to answer: which tools, whether each is connected,
// the steps, and how the plan was made (the Brain or word rules).
type plan struct {
	Tools []string `json:"tools"`
	Steps []string `json:"steps"`
	On    []bool   `json:"on"`
	By    string   `json:"by"`
	Why   string   `json:"why"`
}

type step struct {
	Label string  `json:"label"`
	Short string  `json:"short,omitempty"` // the step in a few words, for the run trace
	Ms    float64 `json:"ms"`
	Graph string  `json:"graph"`
}

type studioLink struct {
	Found bool   `json:"found"`
	View  string `json:"view"`
	Name  string `json:"name"`
	Why   string `json:"why"`
}

type capLink struct {
	Name string `json:"name"`
	What string `json:"what"`
	On   bool   `json:"on"`
	View string `json:"view"`
}

type caps struct {
	Text    string    `json:"caps_text"`
	OnCount int       `json:"on_count"`
	Total   int       `json:"total"`
	Links   []capLink `json:"links"`
	Error   string    `json:"error"`
}

// answer is what Kosi's ask gives back. The tools' own results are kept
// loose; the plan, the steps and the Studio link are read exactly.
type answer struct {
	Plan     *plan          `json:"plan"`
	Tool     string         `json:"tool"`
	Steps    []step         `json:"steps"`
	Error    string         `json:"error"`
	Research map[string]any `json:"research"`
	Design   map[string]any `json:"design"`
	Code     map[string]any `json:"code"`
	Caps     *caps          `json:"caps"`
	Studio   *studioLink    `json:"studio"`
	Dive     map[string]any `json:"dive"`
	Chat     map[string]any `json:"chat"`    // Kosi's own words, when you are just talking
	Helpers  []helperTold   `json:"helpers"` // agents Kosi handed the ask to, and what each said
	Nexus    map[string]any `json:"nexus"`
	Actions  []partAction   `json:"actions"` // asked to act: one card each, in order
	Art      map[string]any `json:"art"`     // how Kosi thought, drawn by Kosika Designs (kosi_think_art.kos)

	Mind *mindTold `json:"mind"` // Nexus's own words, when no Kosika tool fits

	artDrawing *svgDrawing // Art's SVG, read once
	artRead    bool
}

// helperTold is one helper agent's part of an answer: what it was asked,
// how that ended (done, failed, refused or not started) and what it said.
type helperTold struct {
	Title string `json:"title"`
	Say   string `json:"say"`
	State string `json:"state"`
	Text  string `json:"text"`
}

// drawing is how Kosi thought as Kosika Designs drew it, or nil when there
// is no drawing (or it could not be read: then the plain steps show).
func (a *answer) drawing() *svgDrawing {
	if !a.artRead {
		a.artRead = true
		if src, _ := a.Art["svg"].(string); src != "" {
			a.artDrawing, _ = parseSVG(src)
		}
	}
	return a.artDrawing
}

// partRow and part are one part of Studio as /api/kosi/part gives it.
type partRow struct {
	Title  string      `json:"title"`
	Detail string      `json:"detail"`
	State  string      `json:"state"`
	Action *partAction `json:"action"`
	Trace  string      `json:"trace"` // a coder run's name: its trace opens, read only

	whole bool // show all of Detail, not its first lines: it is the answer
}

// runTrace is one coder run's trace (GET /api/kosi/trace): each step it
// took and exactly what the run kept for it, or "Not run".
type runTrace struct {
	Run    string      `json:"run"`
	Title  string      `json:"title"`
	Passed *bool       `json:"passed"`
	Steps  []traceStep `json:"steps"`
	Error  string      `json:"error"`
}

type traceStep struct {
	ID    string `json:"id"`
	Label string `json:"label"`
	State string `json:"state"` // ok, bad, or "" (nothing known)
	Kind  string `json:"kind"`  // text, diff or output
	Text  string `json:"text"`
}

// partAction is something Kosi can do in a part, such as Keep a change that
// passed: an action's name on Studio's allowlist and its parameters. The
// window never calls a route for it. It proposes it to Studio's approval
// gate (kosika/kosi_gate.py), which freezes it and writes the question;
// only your Yes to that card, checked by Studio, runs it, once.
type partAction struct {
	Label  string         `json:"label"`
	Action string         `json:"action"`
	Params map[string]any `json:"params"`
}

// gateCard is Studio's card for one proposed action: exactly what will run,
// with which parameters, and what it reaches. Answer it with the same
// action and parameters, or Studio refuses.
type gateCard struct {
	ID        string         `json:"id"`
	Action    string         `json:"action"`
	Label     string         `json:"label"`
	Params    map[string]any `json:"params"`
	Ask       string         `json:"ask"`
	Touches   []string       `json:"touches"`
	ExpiresIn int            `json:"expires_in"`
	Error     string         `json:"error"`
}

type part struct {
	View       string       `json:"view"`
	Name       string       `json:"name"`
	Told       string       `json:"told"`
	Items      []partRow    `json:"items"`
	Empty      string       `json:"empty"`
	Actions    []partAction `json:"actions"`
	Error      string       `json:"error"`
	NexusRecap string       `json:"nexus_recap"`
	Need       int          `json:"need"` // the briefing only: things that need you
	SVG        string       `json:"svg"`  // a drawing Kosika made (the network map)

	drawing *svgDrawing // a Designs answer's drawing, painted in the panel
}

// partNames are the parts Kosi can open (kosika/kosi_parts.py PARTS).
var partNames = [...]struct{ View, Name string }{
	{"home", "Home"}, {"coders", "Coders"}, {"agents", "Agents"}, {"runs", "Runs"},
	{"brain", "Brain"}, {"models", "Models"}, {"services", "Services"}, {"software", "Software"},
	{"study", "Study"}, {"ai", "Kosika AI"}, {"tools", "Tools"}, {"skills", "Skills"},
	{"proposals", "Proposals"}, {"network", "Network"}, {"memory", "Memory"}, {"scores", "Scores"}, {"briefing", "Briefing"}, {"jobs", "Jobs"},
	{"room", "Agents' room"},
}

func (st *studio) do(req *http.Request, wait time.Duration, into any) error {
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{Timeout: wait}).Do(req)
	if err != nil {
		return fmt.Errorf("Studio did not answer: %v", err)
	}
	defer resp.Body.Close()
	if err := json.NewDecoder(resp.Body).Decode(into); err != nil {
		return fmt.Errorf("Studio's answer was not readable (HTTP %d)", resp.StatusCode)
	}
	return nil
}

func (st *studio) ask(text string) (*answer, error) {
	data, _ := json.Marshal(map[string]string{"text": text})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/ask", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	var a answer
	if err := st.do(req, 3*time.Minute, &a); err != nil {
		return nil, err
	}
	return &a, nil
}

// askLive asks like ask, but hears the plan and each step as Studio works
// (POST /api/kosi/ask/live, one JSON object per line). told is called from
// this goroutine; so is card, with a helper agent's question when one needs
// your yes, and with nil when that question is settled. A helper may work for
// minutes, so there is no limit on the whole ask, only on silence (Studio
// says it is still there every few seconds). A Studio without the live route
// is asked the old way.
func (st *studio) askLive(text string, told func(p *plan, s *step), card func(c *gateCard)) (*answer, error) {
	data, _ := json.Marshal(map[string]any{"text": text, "cards": card != nil, "talk": card != nil})
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	quiet := time.AfterFunc(liveSilence, stop)
	defer quiet.Stop()
	req, err := http.NewRequestWithContext(ctx, "POST", st.base+"/api/kosi/ask/live", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{}).Do(req)
	if err != nil {
		return nil, fmt.Errorf("Studio did not answer: %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return st.ask(text)
	}
	return readLive(heard{resp.Body, quiet}, resp.StatusCode, told, card)
}

// liveSilence is how long Studio may say nothing during a live ask.
var liveSilence = 3 * time.Minute

// heard puts the silence limit off each time something arrives.
type heard struct {
	io.Reader
	quiet *time.Timer
}

func (h heard) Read(p []byte) (int, error) {
	n, err := h.Reader.Read(p)
	if n > 0 {
		h.quiet.Reset(liveSilence)
	}
	return n, err
}

// readLive reads Studio's told lines until the answer. tried hears each try
// at a program, which only Nexus tells.
func readLive(r io.Reader, status int, told func(p *plan, s *step), card func(c *gateCard), tried ...func(tryTold)) (*answer, error) {
	lines := bufio.NewScanner(r)
	lines.Buffer(make([]byte, 64*1024), 32*1024*1024)
	for lines.Scan() {
		var ev struct {
			Plan   *plan     `json:"plan"`
			Step   *step     `json:"step"`
			Answer *answer   `json:"answer"`
			Error  string    `json:"error"`
			Card   *gateCard `json:"card"`
			Over   string    `json:"card_over"`
			Try    *tryTold  `json:"try"`
		}
		if len(bytes.TrimSpace(lines.Bytes())) == 0 {
			continue
		}
		if err := json.Unmarshal(lines.Bytes(), &ev); err != nil {
			return nil, fmt.Errorf("Studio's answer was not readable (HTTP %d)", status)
		}
		switch {
		case ev.Answer != nil:
			return ev.Answer, nil
		case ev.Error != "":
			return nil, fmt.Errorf("%s", ev.Error)
		case ev.Card != nil || ev.Over != "":
			if card != nil {
				card(ev.Card)
			}
		case ev.Try != nil:
			for _, hear := range tried {
				if hear != nil {
					hear(*ev.Try)
				}
			}
		case ev.Plan != nil || ev.Step != nil:
			if told != nil {
				told(ev.Plan, ev.Step)
			}
		}
	}
	if err := lines.Err(); err != nil {
		return nil, fmt.Errorf("Studio stopped telling: %v", err)
	}
	return nil, fmt.Errorf("Studio stopped before the answer (HTTP %d)", status)
}

// teach keeps a lesson in Kosi's Brain: asks like text go to tool.
func (st *studio) teach(text, tool string) error {
	data, _ := json.Marshal(map[string]string{"text": text, "tool": tool})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/teach", bytes.NewReader(data))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	var kept struct {
		Error string `json:"error"`
	}
	if err := st.do(req, time.Minute, &kept); err != nil {
		return err
	}
	if kept.Error != "" {
		return fmt.Errorf("%s", kept.Error)
	}
	return nil
}

// trace reads one coder run's trace. It changes nothing.
func (st *studio) trace(run string) (*runTrace, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/trace?run="+url.QueryEscape(run), nil)
	if err != nil {
		return nil, err
	}
	var t runTrace
	if err := st.do(req, 30*time.Second, &t); err != nil {
		return nil, err
	}
	if t.Error != "" {
		return nil, fmt.Errorf("%s", t.Error)
	}
	return &t, nil
}

// thinkArt asks Studio's Kosika Designs to draw how Kosi is thinking: the
// plan and the steps told so far, round an empty middle (kosi_think_art.kos).
func (st *studio) thinkArt(text string, p *plan, steps []step, thinking bool) (*svgDrawing, error) {
	data, _ := json.Marshal(map[string]any{"text": text, "plan": p, "steps": steps, "thinking": thinking, "form": "ring"})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/think-art", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	var got struct {
		Svg   string `json:"svg"`
		Error string `json:"error"`
	}
	if err := st.do(req, 20*time.Second, &got); err != nil {
		return nil, err
	}
	if got.Error != "" || got.Svg == "" {
		return nil, fmt.Errorf("no drawing: %s", got.Error)
	}
	return parseSVG(got.Svg)
}

// propose asks Studio's gate for a card for one action. Nothing runs.
func (st *studio) propose(a partAction) (*gateCard, error) {
	params := a.Params
	if params == nil {
		params = map[string]any{}
	}
	data, _ := json.Marshal(map[string]any{"action": a.Action, "params": params})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/propose", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	var card gateCard
	if err := st.do(req, 30*time.Second, &card); err != nil {
		return nil, err
	}
	if card.Error != "" {
		return nil, fmt.Errorf("%s", card.Error)
	}
	if card.ID == "" {
		return nil, fmt.Errorf("Studio gave no card for %s", a.Label)
	}
	return &card, nil
}

// chatOnLaptop keeps Kosi's chat on this computer. It sends less than
// before, so it needs no card.
func (st *studio) chatOnLaptop() (string, error) {
	req, err := http.NewRequest("POST", st.base+"/api/kosi/chat-laptop", strings.NewReader("{}"))
	if err != nil {
		return "", err
	}
	req.Header.Set("Content-Type", "application/json")
	var got struct {
		Told  string `json:"told"`
		Error string `json:"error"`
	}
	if err := st.do(req, 30*time.Second, &got); err != nil {
		return "", err
	}
	if got.Error != "" {
		return "", fmt.Errorf("%s", got.Error)
	}
	return got.Told, nil
}

// answer gives your Yes or No to a card, sending back exactly what the card
// showed. Studio runs the action only on a Yes that matches, and only once.
func (st *studio) answer(c gateCard, yes bool) (string, error) {
	data, _ := json.Marshal(map[string]any{"id": c.ID, "yes": yes, "action": c.Action, "params": c.Params})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/answer", bytes.NewReader(data))
	if err != nil {
		return "", err
	}
	req.Header.Set("Content-Type", "application/json")
	var got struct {
		Ran    bool           `json:"ran"`
		State  string         `json:"state"`
		Result map[string]any `json:"result"`
		Error  string         `json:"error"`
	}
	if err := st.do(req, 5*time.Minute, &got); err != nil {
		return "", err
	}
	if got.Error != "" {
		return "", fmt.Errorf("%s", got.Error)
	}
	if !yes {
		return c.Label + ": not done.", nil
	}
	if got.State == "failed" {
		e, _ := got.Result["error"].(string)
		return "", fmt.Errorf("%s", e)
	}
	return actTold(partAction{Label: c.Label}, got.Result)
}

// actTold says in words what Studio answered to an action.
func actTold(a partAction, got map[string]any) (string, error) {
	if e, _ := got["error"].(string); e != "" {
		return "", fmt.Errorf("%s", e)
	}
	if u, _ := got["url"].(string); u != "" {
		line := "Done: pull request " + u
		if kept, ok := got["kept"].([]any); ok {
			line = fmt.Sprintf("Kept %d: pull request %s", len(kept), u)
		}
		if skipped, ok := got["skipped"].([]any); ok && len(skipped) > 0 {
			line += fmt.Sprintf(" (%d no longer applied and still wait)", len(skipped))
		}
		return line, nil
	}
	if n, ok := got["started"].(float64); ok {
		return fmt.Sprintf("Started %d coders on the open requests.", int(n)), nil
	}
	if told, _ := got["told"].(string); told != "" {
		return told, nil
	}
	if started, ok := got["started"].(bool); ok { // every agent's tests
		of, _ := got["of"].(float64)
		if !started {
			return "The tests are already running; the Proposals part shows how far.", nil
		}
		return fmt.Sprintf("Started the tests of %d agents in the background (about 5 minutes).", int(of)), nil
	}
	if said, _ := got["said"].(string); said != "" {
		return a.Label + ": " + said, nil
	}
	return a.Label + ": done.", nil
}

func (st *studio) part(view string) (*part, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/part?view="+url.QueryEscape(view), nil)
	if err != nil {
		return nil, err
	}
	var p part
	if err := st.do(req, time.Minute, &p); err != nil {
		return nil, err
	}
	p.paintSVG()
	return &p, nil
}

// paintSVG reads a part's own drawing (the network map) so the panel paints
// it; a drawing that cannot be read is said, and the rows still show.
func (p *part) paintSVG() {
	if p.SVG == "" {
		return
	}
	if d, err := parseSVG(p.SVG); err == nil {
		p.drawing = d
	} else {
		p.Told += " (the drawing could not be read: " + err.Error() + ")"
	}
	p.SVG = ""
}

// capsPart turns a capabilities answer into a part, so it shows like one.
func capsPart(c *caps) *part {
	p := &part{View: "caps", Name: "What Kosi can do here"}
	if c.Error != "" {
		p.Error, p.Told = c.Error, c.Error
		return p
	}
	p.Told = fmt.Sprintf("%d of %d connected", c.OnCount, c.Total)
	for _, line := range strings.Split(c.Text, "\n") {
		line = strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(line), "-"))
		state := ""
		switch {
		case strings.HasPrefix(line, "[on]"):
			state, line = "on", strings.TrimSpace(strings.TrimPrefix(line, "[on]"))
		case strings.HasPrefix(line, "[not connected]"):
			state, line = "off", strings.TrimSpace(strings.TrimPrefix(line, "[not connected]"))
		default:
			continue
		}
		title, detail, _ := strings.Cut(line, ":")
		p.Items = append(p.Items, partRow{Title: strings.TrimSpace(title), Detail: strings.TrimSpace(detail), State: state})
	}
	return p
}

// helpersPart shows what the helper agents said, each in full.
func helpersPart(told []helperTold) *part {
	p := &part{View: "helpers", Told: "What each helper was asked, and what it said. Kosi did not check their answers."}
	var names []string
	for _, h := range told {
		names = append(names, h.Title)
		row := partRow{Title: h.Title + ": " + h.Say, Detail: h.Text, whole: true}
		switch h.State {
		case "failed":
			row.State = "failed"
		case "refused", "not started":
			row.State = "off"
		}
		p.Items = append(p.Items, row)
	}
	p.Name = strings.Join(names, " + ")
	return p
}

// designPart shows a Designs answer: Kosika placed every point of the drawing.
func designPart(d map[string]any) *part {
	name, _ := d["name"].(string)
	why, _ := d["why"].(string)
	src, _ := d["svg"].(string)
	p := &part{View: "designs", Name: "Designs: " + name, Told: why}
	if e, ok := d["error"].(string); ok && e != "" {
		p.Told, p.Error = e, e
		return p
	}
	if src != "" {
		if drawing, err := parseSVG(src); err == nil {
			p.drawing = drawing
		} else {
			p.Told += " (the drawing could not be read: " + err.Error() + ")"
		}
	}
	return p
}

// said is what the tools themselves answered, as short lines.
func (a *answer) said() []string {
	if a.Error != "" {
		return []string{"Kosi could not answer: " + a.Error}
	}
	var out []string
	for _, x := range []struct {
		name string
		m    map[string]any
	}{{"Research", a.Research}, {"Designs", a.Design}, {"Code", a.Code}, {"Dive", a.Dive}, {"Chat", a.Chat}, {"Nexus", a.Nexus}} {
		if x.m == nil {
			continue
		}
		if e, ok := x.m["error"].(string); ok && e != "" {
			out = append(out, x.name+" did not run: "+e)
			continue
		}
		for _, key := range []string{"answer", "summary", "told", "name", "why"} {
			if v, ok := x.m[key].(string); ok && v != "" {
				out = append(out, x.name+": "+oneLine(v))
				break
			}
		}
	}
	for _, h := range a.Helpers {
		out = append(out, h.Title+": "+oneLine(h.Text))
	}
	if a.Studio != nil && a.Studio.Found {
		out = append(out, "Opened "+a.Studio.Name+" ("+a.Studio.Why+")")
	}
	return out
}

func oneLine(s string) string {
	s = strings.Join(strings.Fields(s), " ")
	if len(s) > 220 {
		s = s[:219] + "…"
	}
	return s
}

// checkHealth asks Studio whether Ollama and the model router answer
// (GET /api/health). ok is false when Studio itself did not answer.
func (st *studio) checkHealth() (h health, ok bool) {
	req, err := http.NewRequest("GET", st.base+"/api/health", nil)
	if err != nil {
		return h, false
	}
	var got struct {
		Router      bool     `json:"router"`
		Ollama      bool     `json:"ollama"`
		LocalModels []string `json:"local_models"`
		Chat        string   `json:"chat"`
	}
	if err := st.do(req, 5*time.Second, &got); err != nil {
		return health{checked: true, at: time.Now()}, false
	}
	return health{checked: true, studio: true, ollama: got.Ollama, router: got.Router, models: len(got.LocalModels), chat: got.Chat, mind: st.checkMind(), at: time.Now()}, true
}
