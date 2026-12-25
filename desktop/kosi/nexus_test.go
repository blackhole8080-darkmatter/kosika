package kosi

import (
	"fmt"
	"image"
	"math"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"gioui.org/op"
)

func testBody() *holoBody {
	b := &holoBody{Forms: make([][][]float64, holoForms)}
	for i := range b.Forms {
		b.Forms[i] = [][]float64{{0, 0, 1, 1}, {0, 1, 0, 1}, {1, 0, 0, 0.5}}
	}
	for i := range partNames {
		b.Orbs = append(b.Orbs, [][]float64{{0, 0, 1, 1}, {0, 1, 0, 1}})
		way := []float64{1.62, float64(i) * 360 / 7, 0.24, 8}
		if i >= 7 {
			way = []float64{2.42, float64(i-7) * 36, 0.27, -6}
		}
		b.Ways = append(b.Ways, way)
	}
	return b
}

func TestNexusHologramCheck(t *testing.T) {
	if p := testBody().check(); p != "" {
		t.Fatal(p)
	}
	for name, spoil := range map[string]func(b *holoBody){
		"a sphere short":   func(b *holoBody) { b.Orbs = b.Orbs[1:] },
		"a form short":     func(b *holoBody) { b.Forms = b.Forms[1:] },
		"an uneven form":   func(b *holoBody) { b.Forms[2] = b.Forms[2][1:] },
		"half a point":     func(b *holoBody) { b.Orbs[0][0] = b.Orbs[0][0][:3] },
		"half a way":       func(b *holoBody) { b.Ways[3] = b.Ways[3][:2] },
		"what Kosika says": func(b *holoBody) { b.Error = "no" },
		"what it found":    func(b *holoBody) { b.Problems = []string{"no"} },
	} {
		b := testBody()
		spoil(b)
		if b.check() == "" {
			t.Errorf("%s was taken", name)
		}
	}
}

// Every sphere stays on the stage at rest, whatever its shape, and a click on
// one that is in front finds it.
func TestNexusFitsAndIsClickable(t *testing.T) {
	b := testBody()
	for _, stage := range [][2]float64{{860, 600}, {470, 600}, {1500, 700}, {500, 260}} {
		for turned := 0.0; turned < 240; turned += 7 {
			v := holoView{Boot: 1, Turned: turned, Time: turned, Lit: make([]float64, len(b.Orbs))}
			v.fit(100, 50, 100+stage[0], 50+stage[1])
			spots := v.spots(b)
			for i, s := range spots {
				if s.X-s.R < 99 || s.X+s.R > 101+stage[0] || s.Y-s.R < 49 || s.Y+s.R > 51+stage[1] {
					t.Fatalf("stage %v turned %v: sphere %d leaves it: %+v", stage, turned, i, s)
				}
				at := spotAt(spots, s.X, s.Y, 0)
				if at < 0 || spots[at].Z < s.Z {
					t.Fatalf("a click on sphere %d finds %d", i, at)
				}
			}
			if spotAt(spots, -500, -500, 8) != -1 {
				t.Fatal("a click on nothing finds a sphere")
			}
		}
	}
}

func TestTheLargeSphereSettlesIntoOneForm(t *testing.T) {
	n := &nexusFace{}
	n.become(atRest, 0.05)
	for i := 0; i < 100; i++ {
		n.become(thinking, 0.05)
		sum := 0.0
		for _, w := range n.form {
			sum += w
		}
		if math.Abs(sum-1) > 1e-6 {
			t.Fatalf("its weights add up to %v", sum)
		}
	}
	if n.form[thinking] < 0.99 {
		t.Fatalf("it never became what it was asked to: %v", n.form)
	}
}

// Light adds up, stays inside the field, and dark is clear.
func TestTheFieldOfLight(t *testing.T) {
	f := &field{}
	f.fit(300, 200)
	f.dot(150.5, 100.5, 3, 0.5)
	one := f.light[100*f.w+150]
	f.dot(150.5, 100.5, 3, 0.5)
	if one <= 0 || f.light[100*f.w+150] != 2*one {
		t.Fatalf("light did not add up: %d then %d", one, f.light[100*f.w+150])
	}
	for _, p := range [][2]float64{{-1, -1}, {300, 200}, {0, 199.9}, {-900, 5}, {299.9, 0}} {
		f.dot(p[0], p[1], 4, 1)
		f.glow(p[0], p[1], 40, 1)
	}
	if hue[0][3] != 0 || hue[len(hue)-1][3] < 230 {
		t.Fatalf("dark is not clear, or bright is not bright: %v %v", hue[0], hue[len(hue)-1])
	}
	f.fit(4000, 3000)
	if f.w*f.h > fieldMost {
		t.Fatalf("a large stage makes %d by %d", f.w, f.h)
	}
}

func BenchmarkHologram(b *testing.B) {
	body := testBody()
	for i := range body.Forms {
		for len(body.Forms[i]) < 4200 {
			body.Forms[i] = append(body.Forms[i], body.Forms[i][len(body.Forms[i])%3])
		}
	}
	f, v := &field{}, holoView{Boot: 1, PX: 1, Lit: make([]float64, len(partNames))}
	v.Form[atRest] = 1
	v.fit(0, 48, 886, 640)
	var ops op.Ops
	for i := 0; i < b.N; i++ {
		ops.Reset()
		f.fit(886, 660)
		paintHologram(f, body, &v)
		f.show(&ops, image.Point{})
	}
}

// Calling Nexus changes the look and keeps everything else; the choice is
// there next time, and Kosi's own look comes back untouched.
func TestCallingNexusAndKosi(t *testing.T) {
	home := t.TempDir()
	for _, k := range []string{"XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HOME", "LOCALAPPDATA", "APPDATA"} {
		t.Setenv(k, home)
	}
	defer useLook("gold")
	w := New(Options{})
	w.nx.asked, w.nx.watched = true, true // no engine run, no gauges here
	if w.nx.on || w.who() != "Kosi" || w.heading("opened") != "K O S I   O P E N E D" {
		t.Fatalf("not Kosi first: %v %q", w.nx.on, w.heading("opened"))
	}
	w.pending = &gateCard{ID: "1", Label: "Keep"}
	w.ask("call Nexus")
	if !w.nx.on || w.who() != "Nexus" || w.asking || w.pending == nil || gold != nexusLook.gold {
		t.Fatal("Nexus did not come, or something open was lost")
	}
	if !savedFace() {
		t.Fatal("the choice was not kept in " + filepath.Join(dataDir(), "face.txt"))
	}
	if w.faceFromWords("what is the nexus of this story") {
		t.Fatal("an ask about something else switched the face")
	}
	w.ask("kosi")
	if w.nx.on || gold != goldLook.gold || amber != kosiAmber || ink != kosiInk || savedFace() {
		t.Fatal("Kosi did not come back as it was")
	}
}

func TestNexusOnlySaysWhatWasChecked(t *testing.T) {
	w := &Window{}
	at := time.Date(2026, 12, 23, 9, 0, 0, 0, time.UTC)
	quiet := func() string { _, q := w.nexusSays(at, 0); return q }
	if q := quiet(); q != "Studio isn't running yet, so I can look but not answer" {
		t.Fatal(q)
	}
	w.studio = &studio{}
	if q := quiet(); q != "Checking what's running" {
		t.Fatal(q)
	}
	w.health = health{checked: true, studio: true, router: true}
	if q := quiet(); q != "Ollama is off. The model router is carrying the thinking" {
		t.Fatal(q)
	}
	w.health.ollama = true
	if q := quiet(); q != "Everything I can check is running" {
		t.Fatal(q)
	}
	w.need = 2
	if q := quiet(); q != "2 things need you" {
		t.Fatal(q)
	}
}

func TestNexusLogKeepsWhatHappened(t *testing.T) {
	w := &Window{}
	now := time.Now()
	w.asked, w.askAt = "plan my\nmorning", 3
	w.keepLog(now)
	w.keepLog(now)                                                                                 // nothing new, nothing added
	w.ans = &answer{Plan: &plan{Tools: []string{"Designs"}}, Steps: []step{{Ms: 900}, {Ms: 1600}}} // each step counts from the ask
	w.last = 4.6
	w.keepLog(now)
	w.acted = "Keep: working on it…" // not over yet
	w.keepLog(now)
	w.acted = "Keep: not done."
	w.keepLog(now)
	if len(w.nx.log) != 3 || w.nx.log[1].Text != "Designs, 1.6 s" || w.nx.log[2].Kind != "act" {
		t.Fatalf("%+v", w.nx.log)
	}
}

func TestComputerReadings(t *testing.T) {
	g := readComputer()
	if _, err := os.Stat("/proc/meminfo"); err == nil && (g.Mem <= 0 || g.Mem > 1 || g.MemAll <= 0) {
		t.Fatalf("memory was not read: %+v", g)
	}
	if g.Mem > 1 || g.Battery > 1 {
		t.Fatalf("a share is over the whole: %+v", g)
	}
}

func TestNexusAsksItsOwnMindAndAnOlderStudioTheOldWay(t *testing.T) {
	for _, old := range []bool{false, true} {
		var asked []string
		srv := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
			asked = append(asked, r.URL.Path)
			if old && r.URL.Path == "/api/kosi/nexus-ask/live" {
				http.NotFound(rw, r)
				return
			}
			fmt.Fprintln(rw, `{"plan":{"tools":["Pydantic AI"],"on":[true]}}`)
			fmt.Fprintln(rw, `{"answer":{"plan":{"tools":["Pydantic AI"]},"mind":{"answer":"Hello.","model":"m"},"steps":[]}}`)
		}))
		plans := 0
		a, err := (&studio{base: srv.URL}).askNexus("hello", func(p *plan, s *step) { plans++ }, nil)
		srv.Close()
		if err != nil || a.Mind == nil || a.Mind.Answer != "Hello." || plans != 1 {
			t.Fatalf("old=%v: %+v %v, %d plan(s)", old, a, err, plans)
		}
		want := []string{"/api/kosi/nexus-ask/live"}
		if old {
			want = append(want, "/api/kosi/ask/live")
		}
		if strings.Join(asked, " ") != strings.Join(want, " ") {
			t.Fatalf("old=%v asked %v", old, asked)
		}
	}
	if (&mindTold{Answer: "Short."}).tooLong() || !(&mindTold{Answer: strings.Repeat("a\n", 9)}).tooLong() {
		t.Fatal("the side panel opens for the wrong answers")
	}
	if got := (&mindTold{Model: "m"}).from([]string{"kosika_check"}); got != "Pydantic AI on m, using kosika_check. Nobody checked this answer." {
		t.Fatal(got)
	}
	if got := (&mindTold{By: "Worked out exactly, with no model"}).from(nil); got != "Worked out exactly, with no model." {
		t.Fatal(got)
	}
}

func TestTheLightStaysOnItsLine(t *testing.T) {
	line := lightPath(image.Rect(0, 0, 100, 50), 10)
	length := func(l []point2) (n float64) {
		for i := 1; i < len(l); i++ {
			n += math.Hypot(l[i].X-l[i-1].X, l[i].Y-l[i-1].Y)
		}
		return
	}
	all := length(line)
	for _, c := range [][2]float64{{0, 1}, {0.2, 0.3}, {0.95, 1.05}, {7.95, 8.05}} {
		got, want := length(piece(line, c[0], c[1])), (c[1]-c[0])*all
		if math.Abs(got-want) > 0.01 {
			t.Fatalf("piece %v is %.2f long, want %.2f", c, got, want)
		}
	}
	if piece(line, 0.4, 0.4) != nil {
		t.Fatal("an empty piece drew something")
	}
}

func TestNexusComesUpOnceThereIsABody(t *testing.T) {
	n := &nexusFace{}
	n.tick(50, 0.1, 0)
	n.tick(60, 0.1, 0)
	if n.boot(60) != 0 {
		t.Fatal("it came up with nothing to show")
	}
	n.body = testBody()
	n.tick(60.1, 0.1, 0)
	if n.boot(60) != 0 || n.boot(60+bootTime) != 1 {
		t.Fatalf("up %v then %v, want 0 then 1", n.boot(60), n.boot(60+bootTime))
	}
	before := n.turned
	n.tick(60.2, 0.1, 1)
	if step := n.turned - before; step < 0.1 || step > 0.5 {
		t.Fatalf("working made the orbits jump by %v", step)
	}
}

func TestEachTryIsHeardAndTheLastFaultsStayUntilTheNextWords(t *testing.T) {
	src := `{"try":{"n":1,"of":3,"state":"writing","text":"fn a"}}
{"try":{"n":1,"of":3,"state":"failed","text":"fn a() {","faults":[{"line":1,"message":"no end"}]}}
{"try":{"n":2,"of":3,"state":"writing","text":""}}
{"answer":{"mind":{"answer":"Kosika ran its test.\n\nfn a","tries":[{"n":1,"state":"passed","text":"fn a"}]}}}
`
	w := &Window{asking: true}
	w.nx.on = true
	a, err := readLive(strings.NewReader(src), 200, nil, nil, w.hear)
	if err != nil || a.Mind.prose() != "Kosika ran its test." || a.Mind.tooLong() {
		t.Fatalf("%+v %v", a, err)
	}
	all := w.tries()
	if len(all) != 2 || all[0].State != "failed" || len(w.nx.log) != 1 || w.nx.log[0].Text != "Try 1 of 3: 1 fault" {
		t.Fatalf("%+v, log %+v", all, w.nx.log)
	}
	if f := &w.nx.tries; f.looked(all) != 0 {
		t.Fatal("the faults went before the next try had a word")
	}
	all[1].Text = "fn"
	if f := &w.nx.tries; f.looked(all) != 1 {
		t.Fatal("the next try is not shown")
	}
	w.asking, w.ans = false, a
	if line, _ := triesSay(w.tries(), true); !strings.HasPrefix(line, "It works") {
		t.Fatal(line)
	}
	w.nx.on = false
	if w.tries() != nil {
		t.Fatal("Kosi's window shows Nexus's workbench")
	}
}

func TestAFaultSitsUnderItsLine(t *testing.T) {
	rows := rowsOf("one\ntwo\n", []tryFault{{Line: 1, Message: "bad"}, {Line: 9, Message: "nowhere"}})
	var got []string
	for _, r := range rows {
		got = append(got, r.Text)
	}
	if strings.Join(got, " ") != "nowhere one bad two" || !rows[2].Fault || rows[2].N != 1 {
		t.Fatalf("%v", rows)
	}
	if rows := rowsOf("", nil); len(rows) != 0 {
		t.Fatal("an empty program has lines")
	}
	long := wrapped([]codeRow{{N: 1, Text: "  return seen.append(id) and more"}, {N: 2, Text: "short"}}, 20)
	if len(long) != 3 || long[0].Text != "  return seen.append" || long[1].Text != "      (id) and more" || !long[1].More || long[2].More {
		t.Fatalf("%+v", long)
	}
	line := `let a = "x // y" + b(1) // why`
	if strings.Join(codeBits.FindAllString(line, -1), "") != line {
		t.Fatal("colouring lost letters")
	}
}
