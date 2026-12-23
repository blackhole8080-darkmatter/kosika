package kosi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func TestPyToJSON(t *testing.T) {
	got := pyToJSON(`{'a': True, 'b': [None, False], 'c': 'it\'s "x"', 'd': -0.5}`)
	want := `{"a": true, "b": [null, false], "c": "it's \"x\"", "d": -0.5}`
	if got != want {
		t.Fatalf("got %s\nwant %s", got, want)
	}
}

func TestParseStudio(t *testing.T) {
	st, err := parseStudio("http://127.0.0.1:5123/?token=abc")
	if err != nil || st.base != "http://127.0.0.1:5123" || st.token != "abc" {
		t.Fatalf("got %+v %v", st, err)
	}
	if _, err := parseStudio("http://example.com/?token=abc"); err == nil {
		t.Fatal("an address off this computer was taken")
	}
}

func TestAnswerReading(t *testing.T) {
	var a answer
	raw := `{"plan": {"tools": ["Studio"], "steps": ["1. Studio: open Models and settings"], "on": [true], "by": "word rules", "why": "the ask names 'models'"},
	 "studio": {"found": true, "view": "models", "name": "Models and settings", "why": "the ask names 'models'"},
	 "steps": [{"label": "kosi_studio.kos: the ask is about Studio's Models", "ms": 12, "graph": "Studio"}]}`
	if err := jsonUnmarshal([]byte(raw), &a); err != nil {
		t.Fatal(err)
	}
	if a.Plan == nil || a.Plan.Tools[0] != "Studio" || !a.Plan.On[0] || a.Studio.View != "models" || a.Steps[0].Ms != 12 {
		t.Fatalf("%+v", a)
	}
	if got := strings.Join(a.said(), "|"); got != "Opened Models and settings (the ask names 'models')" {
		t.Fatal(got)
	}
	r := answer{Research: map[string]any{"error": "not connected"}}
	if got := r.said(); len(got) != 1 || !strings.Contains(got[0], "did not run") {
		t.Fatal(got)
	}
	if l := (&answer{Error: "no"}).said(); len(l) != 1 || !strings.Contains(l[0], "no") {
		t.Fatal(l)
	}
}

func TestCapsPart(t *testing.T) {
	p := capsPart(&caps{Text: "What Kosika can do (1 of 2 connected):\n- [on] Designs: draws SVG pictures\n- [not connected] Research: needs kosika-agents", OnCount: 1, Total: 2})
	if len(p.Items) != 2 || p.Items[0].State != "on" || p.Items[1].State != "off" || p.Items[1].Title != "Research" || p.Told != "1 of 2 connected" {
		t.Fatalf("%+v", p)
	}
}

func TestPartNamesMatchStudio(t *testing.T) {
	src, err := os.ReadFile(filepath.Join("..", "..", "kosika", "kosi_parts.py"))
	if err != nil {
		t.Skip("kosi_parts.py not beside this checkout")
	}
	for _, p := range partNames {
		if !strings.Contains(string(src), `("`+p.View+`", `) {
			t.Errorf("Studio has no part %q", p.View)
		}
	}
}

// tiny is a hand-made body: one shape of two triangles' worth of cells.
func tiny() *body {
	cell := func(x float64) gcell {
		return gcell{C: []float64{x, 0, 0.9}, Ring: [][]float64{{x - 0.1, -0.1, 0.9}, {x + 0.1, -0.1, 0.9}, {x, 0.1, 0.9}}}
	}
	return &body{
		Shapes:   []gshape{{Name: "sphere", Cells: []gcell{cell(0), cell(0.3)}}, {Name: "cube", Cells: []gcell{cell(0.1), cell(-0.3)}}},
		Seeds:    []float64{0.1, 0.2},
		NucVerts: [][]float64{{0, 1, 0}, {1, 0, 0}},
		NucEdges: [][]float64{{0, 1}},
	}
}

func TestBuildFrame(t *testing.T) {
	b := tiny()
	if p := b.check(); p != "" {
		t.Fatal(p)
	}
	f := build(b, view{Time: 1, To: 1, Morph: 0.5, W: 800, H: 600, CenterY: 0.42})
	if len(f.Faces) != 2 || len(f.Nucleus) != 1 {
		t.Fatalf("faces %d nucleus %d", len(f.Faces), len(f.Nucleus))
	}
	if f.Faces[0].Depth > f.Faces[1].Depth {
		t.Fatal("far walls must be drawn first")
	}
	for _, fc := range f.Faces {
		for _, p := range fc.Pts {
			if p.X < 0 || p.X > 800 || p.Y < 0 || p.Y > 600 {
				t.Fatalf("point off screen: %+v", p)
			}
		}
	}
	// a full dive brings the camera close: the orb grows on screen
	near := build(b, view{Time: 1, Zoom: 1, W: 800, H: 600, CenterY: 0.5})
	if near.Radius <= f.Radius {
		t.Fatal("diving did not bring Kosi closer")
	}
}

func TestBodyCheckCatchesMismatch(t *testing.T) {
	b := tiny()
	b.Shapes[1].Cells = b.Shapes[1].Cells[:1]
	if b.check() == "" {
		t.Fatal("a shape with fewer cells was taken")
	}
	b = tiny()
	b.NucEdges = [][]float64{{0, 5}}
	if b.check() == "" {
		t.Fatal("a nucleus edge past the nucleus was taken")
	}
}

// TestRealBody runs kosi_orb.kos with the Go engine, when one is built.
func TestRealBody(t *testing.T) {
	engine := os.Getenv("KOSIKA_NATIVE")
	if engine == "" {
		dir := t.TempDir()
		engine = filepath.Join(dir, "kosika-native")
		if runtime.GOOS == "windows" {
			engine += ".exe" // Windows only starts a file with this ending
		}
		build := exec.Command("go", "build", "-o", engine, ".")
		build.Dir = filepath.Join("..", "..", "native")
		if out, err := build.CombinedOutput(); err != nil {
			t.Skipf("could not build the engine: %v %s", err, out)
		}
	}
	b, err := bodyFromEngine(engine, filepath.Join("..", "..", "examples", "front_door", "kosi_orb.kos"), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	if len(b.Shapes) != 7 || len(b.Shapes[0].Cells) != 162 {
		t.Fatalf("shapes %d cells %d, want 7 and 162", len(b.Shapes), len(b.Shapes[0].Cells))
	}
	f := build(b, view{Time: 2, W: 1100, H: 760, CenterY: 0.42})
	if len(f.Faces) != 162 {
		t.Fatalf("drew %d walls, want 162", len(f.Faces))
	}

	// the sky, from kosi_cosmos.kos with the same engine
	c, err := cosmosFromEngine(engine, filepath.Join("..", "..", "kosika", "app_assets", "kosi_cosmos.kos"), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	if len(c.Stars) != 2400 || len(c.Web) == 0 || len(c.Galaxies) == 0 {
		t.Fatalf("stars %d web %d galaxies %d", len(c.Stars), len(c.Web), len(c.Galaxies))
	}
	v := view{Time: 2, W: 1100, H: 760, CenterY: 0.42}
	sky := buildSky(c, v)
	// about a sixth of the dome faces the camera
	if n := len(sky.Stars); n < 150 || n > 1200 {
		t.Fatalf("%d stars on screen", n)
	}
	for _, st := range sky.Stars {
		if st.Streak != st.P {
			t.Fatal("a star streaks while Kosi is not flying")
		}
	}
	if ship := buildShip(c, v); len(ship.Ring) != 0 {
		t.Fatal("a ring shows while Kosi is not a ship")
	}
	v.Ship, v.Travel = 1, 0.3
	ship := buildShip(c, v)
	if len(ship.Ring) == 0 || len(ship.Trail) == 0 || len(ship.Band) == 0 {
		t.Fatalf("ship ring %d trail %d band %d", len(ship.Ring), len(ship.Trail), len(ship.Band))
	}
	streaks := 0
	for _, st := range buildSky(c, v).Stars {
		if st.Streak != st.P {
			streaks++
		}
	}
	if streaks == 0 {
		t.Fatal("no star streaks while Kosi flies")
	}
}

func TestCosmosCheck(t *testing.T) {
	c := &cosmos{Stars: [][]float64{{0, 0, -1, 0, 1, 1, 0, 0}}, Web: [][]float64{{0, 0, -1, 0}}}
	if c.check() == "" {
		t.Fatal("a web point with 4 numbers passed")
	}
	c.Web = nil
	if p := c.check(); p != "" {
		t.Fatal(p)
	}
}

func TestFormsFromWords(t *testing.T) {
	w := &Window{body: &body{Shapes: []gshape{{Name: "sphere"}, {Name: "torus"}}}}
	for _, q := range []string{"become a ship", "Fly!", "ship"} {
		w.shipOn = false
		if !w.formFromWords(q) || !w.shipOn {
			t.Fatalf("%q did not make the ship", q)
		}
	}
	if !w.formFromWords("turn into a torus") || w.shipOn || w.to != 1 {
		t.Fatal("torus")
	}
	for _, q := range []string{"open my models", "what is a ship", "draw a torus"} {
		if w.formFromWords(q) {
			t.Fatalf("%q was taken as a form", q)
		}
	}
}

func BenchmarkBuild(b *testing.B) {
	data, err := os.ReadFile(os.Getenv("KOSI_BODY"))
	if err != nil {
		b.Skip("set KOSI_BODY to a kept body-*.json")
	}
	var bd body
	if err := jsonUnmarshal(data, &bd); err != nil {
		b.Fatal(err)
	}
	for i := 0; i < b.N; i++ {
		build(&bd, view{Time: float64(i) / 60, To: 3, Morph: 0.5, W: 1920, H: 1080, CenterY: 0.42})
	}
}

func TestSVGReadsDesigns(t *testing.T) {
	d, err := parseSVG(`<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 440 440'><defs><clipPath id='c'><rect width='1' height='1'/></clipPath></defs><rect width='440' height='440' fill='#050507'/><circle cx='220' cy='220' r='60' fill='none' stroke='#f1eee6' stroke-width='1.0' opacity='0.7'/><line x1='0' y1='0' x2='10' y2='10' stroke='#fff'/><polyline points='1,2 3,4 5,6' fill='none' stroke='#f1eee6'/><path d='M 60,100 L 80,100 L 80,120' fill='none' stroke='#f1eee6'/><text x='84' y='245' fill='#f5b13d' font-size='17'>KOSIKA</text></svg>`)
	if err != nil {
		t.Fatal(err)
	}
	if len(d.shapes) != 6 {
		t.Fatalf("read %d shapes, want 6 (the clip path's rect left out)", len(d.shapes))
	}
	if d.shapes[1].fill.A != 0 || d.shapes[1].stroke.A != 178 {
		t.Fatalf("circle paints %+v", d.shapes[1])
	}
	if len(d.shapes[4].pts) != 3 || d.shapes[4].pts[2].Y != 120 {
		t.Fatalf("path %+v", d.shapes[4].pts)
	}
	if d.shapes[5].text != "KOSIKA" || d.shapes[5].fill.R != 0xf5 {
		t.Fatalf("text %+v", d.shapes[5])
	}
}

func TestCameraGoesInside(t *testing.T) {
	if c := (view{Zoom: 1}).camera(); c < 1.3 {
		t.Fatalf("a full dive stays outside, camera %.2f", c)
	}
	if c := (view{Zoom: insideZoom}).camera(); c >= 1 {
		t.Fatalf("thinking zoom does not pass the membrane, camera %.2f", c)
	}
	b := &body{Shapes: []gshape{{Name: "sphere", Cells: []gcell{{C: []float64{0, 0, -1}, Ring: [][]float64{{0.1, 0, -1}, {0, 0.1, -1}, {-0.1, 0, -1}}}}}}, NucVerts: [][]float64{{1, 0, 0}, {-1, 0, 0}}, NucEdges: [][]float64{{0, 1}}}
	f := build(b, view{Zoom: insideZoom, W: 1000, H: 800, CenterY: 0.5})
	if f.Inside < 0.99 || f.Core <= 0 || f.Core > f.Radius*0.2 {
		t.Fatalf("inside %.2f core %.0f radius %.0f", f.Inside, f.Core, f.Radius)
	}
}

func TestReadLive(t *testing.T) {
	src := `{"step": {"label": "front_plan asked the Brain", "ms": 10}}
{"plan": {"tools": ["Designs"], "on": [true], "by": "word rules"}}
{"step": {"label": "front_designs placed every point", "ms": 3}}

{"answer": {"tool": "Designs", "steps": [{"label": "a", "ms": 10}, {"label": "b", "ms": 3}]}}
`
	var plans, steps int
	a, err := readLive(strings.NewReader(src), 200, func(p *plan, s *step) {
		if p != nil {
			plans++
		}
		if s != nil {
			steps++
		}
	}, nil)
	if err != nil || a.Tool != "Designs" || plans != 1 || steps != 2 {
		t.Fatalf("answer %+v err %v plans %d steps %d", a, err, plans, steps)
	}
	if _, err := readLive(strings.NewReader(`{"error": "boom"}`+"\n"), 200, nil, nil); err == nil || err.Error() != "boom" {
		t.Fatalf("error line: %v", err)
	}
	if _, err := readLive(strings.NewReader(`{"step": {"label": "a"}}`+"\n"), 200, nil, nil); err == nil {
		t.Fatal("a stream that stops before the answer passed")
	}
}

func TestStepsLightInOrder(t *testing.T) {
	w := &Window{ans: &answer{Steps: []step{{Label: "a"}, {Label: "b"}, {Label: "c"}}}, ansAt: 10, stepAt: []float64{4, 4.45}}
	if w.stepShownAt(0) != 4 || w.stepShownAt(1) != 4.45 {
		t.Fatal("told steps keep the time they lit")
	}
	if got := w.stepShownAt(2); got < 10 {
		t.Fatalf("a step only in the answer lit at %.2f, before the answer", got)
	}
	if w.revealEnd() < w.stepShownAt(2) {
		t.Fatal("the reveal ends before the last step")
	}
}

func TestActionsOnlyGoThroughStudiosGate(t *testing.T) {
	var got []string
	var answered []map[string]any
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got = append(got, r.Method+" "+r.URL.Path+" "+r.Header.Get("X-Kosika-Token"))
		var body map[string]any
		json.NewDecoder(r.Body).Decode(&body)
		switch r.URL.Path {
		case "/api/kosi/propose":
			if body["action"] == "shell.run" {
				w.WriteHeader(422)
				w.Write([]byte(`{"error":"Kosi cannot do 'shell.run'"}`))
				return
			}
			out, _ := json.Marshal(map[string]any{"id": "c1", "action": body["action"], "label": "Keep", "params": body["params"],
				"ask": "Keep run r1? Nothing is merged.", "touches": []string{"github.com"}, "expires_in": 600})
			w.Write(out)
		case "/api/kosi/answer":
			answered = append(answered, body)
			if body["yes"] == false {
				w.Write([]byte(`{"ran":false,"state":"denied","result":{}}`))
			} else if len(answered) > 2 {
				w.WriteHeader(409)
				w.Write([]byte(`{"error":"That card was already answered (done). A yes is used once."}`))
			} else {
				w.Write([]byte(`{"ran":true,"state":"done","result":{"run":"r1","url":"https://github.com/x/pull/9"}}`))
			}
		default:
			w.WriteHeader(404)
		}
	}))
	defer srv.Close()
	st := &studio{base: srv.URL, token: "tok"}
	card, err := st.propose(partAction{Label: "Keep", Action: "coders.keep", Params: map[string]any{"run": "r1"}})
	if err != nil || card.ID != "c1" || card.Params["run"] != "r1" || !strings.Contains(card.Ask, "Nothing is merged") {
		t.Fatalf("propose: %+v %v", card, err)
	}
	if told, err := st.answer(*card, false); err != nil || told != "Keep: not done." {
		t.Fatalf("no: %q %v", told, err)
	}
	if told, err := st.answer(*card, true); err != nil || told != "Done: pull request https://github.com/x/pull/9" {
		t.Fatalf("yes: %q %v", told, err)
	}
	if _, err := st.answer(*card, true); err == nil || !strings.Contains(err.Error(), "used once") {
		t.Fatalf("a replayed yes was not refused: %v", err)
	}
	if _, err := st.propose(partAction{Label: "Shut down", Action: "shell.run"}); err == nil {
		t.Fatal("an action off the list got a card")
	}
	// The answer sends back exactly the card it was shown.
	if a := answered[1]; a["id"] != "c1" || a["action"] != "coders.keep" || a["params"].(map[string]any)["run"] != "r1" || a["yes"] != true {
		t.Fatalf("answer sent: %v", a)
	}
	for _, call := range got {
		if !strings.HasPrefix(call, "POST /api/kosi/propose tok") && !strings.HasPrefix(call, "POST /api/kosi/answer tok") {
			t.Fatalf("the window called something other than the gate: %v", got)
		}
	}
	if line := paramsLine(map[string]any{"size": 4, "runs": []string{"a", "b"}}); line != `runs = ["a","b"], size = 4` {
		t.Fatalf("params line: %q", line)
	}
}

func TestEveryPartChipStaysReachable(t *testing.T) {
	widths := []int{50, 60, 60, 45, 50, 60, 70, 70, 50, 80, 50, 50}
	for _, room := range []int{2000, 700, 500, 300, 120} {
		lines := partLines(widths, 6, room)
		seen := 0
		for _, line := range lines {
			used := 0
			for _, i := range line {
				if i != seen {
					t.Fatalf("room %d: order broken: %v", room, lines)
				}
				seen++
				used += widths[i] + 6
			}
			if used-6 > room && len(line) > 1 {
				t.Fatalf("room %d: a row is too wide: %v", room, lines)
			}
		}
		if seen != len(widths) {
			t.Fatalf("room %d: %d of %d chips shown", room, seen, len(widths))
		}
	}
	if got := partLines(widths, 6, 2000); len(got) != 1 {
		t.Fatalf("a wide window should keep one row: %v", got)
	}
}

func TestQuickPartsOpensAPartByTypingItsName(t *testing.T) {
	names := func(typed string) []string {
		var out []string
		for _, i := range quickParts(typed) {
			out = append(out, partNames[i].Name)
		}
		return out
	}
	if got := names("cod"); len(got) != 1 || got[0] != "Coders" {
		t.Fatalf("cod: %v", got)
	}
	if got := names("Mem"); len(got) != 1 || got[0] != "Memory" {
		t.Fatalf("Mem: %v", got)
	}
	if got := names("s"); got != nil {
		t.Fatalf("one letter opens nothing: %v", got)
	}
	if got := names("o"); got != nil {
		t.Fatalf("one letter opens nothing: %v", got)
	}
	if got := names("draw a spiral"); got != nil {
		t.Fatalf("an ask is not a part: %v", got)
	}
}

func TestAHelpersQuestionReachesTheWindow(t *testing.T) {
	src := `{"plan": {"tools": ["Doctor"], "on": [true]}}
{"beat": true}
{"card": {"id": "c1", "action": "helper.step", "params": {"run": "r", "step": "s"}, "ask": "Doctor wants to run python"}}
{"card_over": "c1"}
{"answer": {"tool": "Doctor", "helpers": [{"title": "Doctor", "say": "disk", "state": "refused", "text": "It stopped there."}]}}
`
	var heard []string
	a, err := readLive(strings.NewReader(src), 200, nil, func(c *gateCard) {
		if c == nil {
			heard = append(heard, "over")
		} else {
			heard = append(heard, c.ID+" "+c.Ask)
		}
	})
	if err != nil || strings.Join(heard, "|") != "c1 Doctor wants to run python|over" {
		t.Fatalf("heard %v, err %v", heard, err)
	}
	p := helpersPart(a.Helpers)
	if p.Name != "Doctor" || p.Items[0].State != "off" || !p.Items[0].whole || a.said()[0] != "Doctor: It stopped there." {
		t.Fatalf("part %+v said %v", p, a.said())
	}
}

func TestAnAnswerToAHelperGoesBackAsTheCardShowedIt(t *testing.T) {
	var got map[string]any
	fail := true
	srv := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		json.NewDecoder(r.Body).Decode(&got)
		if fail {
			rw.Write([]byte(`{"error": "busy"}`))
			return
		}
		rw.Write([]byte(`{"ran": false, "state": "denied", "result": {}}`))
	}))
	defer srv.Close()
	w := &Window{studio: &studio{base: srv.URL}, question: &gateCard{ID: "c1", Action: "helper.step", Params: map[string]any{"run": "r", "step": "s"}}}
	settle := func() {
		for i := 0; i < 200; i++ {
			w.mu.Lock()
			still := w.answering
			w.mu.Unlock()
			if !still {
				return
			}
			time.Sleep(10 * time.Millisecond)
		}
		t.Fatal("the answer never settled")
	}
	w.mu.Lock()
	w.answerHelper(false)
	w.mu.Unlock()
	settle()
	if w.question == nil || w.question.Error != "busy" {
		t.Fatalf("an answer that did not arrive must leave the question: %+v", w.question)
	}
	fail = false
	w.mu.Lock()
	w.answerHelper(false)
	w.mu.Unlock()
	settle()
	if w.question != nil || got["yes"] != false || got["id"] != "c1" || got["action"] != "helper.step" {
		t.Fatalf("question %+v sent %v", w.question, got)
	}
}

// An engine that cannot start prints nothing, so the message must say why.
func TestEngineThatCannotStartSaysWhy(t *testing.T) {
	_, err := runEngine(filepath.Join(t.TempDir(), "missing"), "x.kos", "x", "{}")
	if err == nil || strings.HasSuffix(strings.TrimSpace(err.Error()), "stopped:") {
		t.Fatalf("got %v, want a reason", err)
	}
}
