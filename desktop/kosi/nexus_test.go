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
)

func testEngine() *nexusBody {
	b := &nexusBody{Core: [][]float64{{0, 0, 1, 1}, {0, 1, 0, 1}}, Links: [][]float64{{0, 1}}}
	for i := range partNames {
		b.Rings = append(b.Rings, []float64{float64(i)*0.3 - 2.1, 0.5, 5, 0})
		b.Lines = append(b.Lines, []float64{float64(i), 1, 1, 0, 0.5, 0, 0, 0.5})
	}
	return b
}

func TestNexusEngineCheck(t *testing.T) {
	if p := testEngine().check(); p != "" {
		t.Fatal(p)
	}
	for name, spoil := range map[string]func(b *nexusBody){
		"a ring short":      func(b *nexusBody) { b.Rings = b.Rings[1:] },
		"a line on no ring": func(b *nexusBody) { b.Lines[0][0] = 99 },
		"half a point":      func(b *nexusBody) { b.Lines[0] = b.Lines[0][:7] },
		"a link to nowhere": func(b *nexusBody) { b.Links[0][1] = 7 },
		"what Kosika says":  func(b *nexusBody) { b.Error = "no" },
		"a mark below zero": func(b *nexusBody) { b.Dots = [][]float64{{-1, 1, 0, 0}} },
		"a tick too short":  func(b *nexusBody) { b.Ticks = [][]float64{{0, 1, 0}} },
	} {
		b := testEngine()
		spoil(b)
		if b.check() == "" {
			t.Errorf("%s was taken", name)
		}
	}
}

// However it is turned or pulled apart, the whole engine stays on its stage,
// and a click on a rim finds that ring.
func TestNexusFitsAndIsClickable(t *testing.T) {
	b := testEngine()
	for _, v := range []nexusView{{}, {Spread: 1}, {Yaw: 2, Pitch: 1.1}, {Yaw: -1.13, Spread: 1, Think: 1}} {
		v = v.fit(b, 100, 50, 900, 500)
		rims := make([][]point2, len(b.Rings))
		for i, r := range b.Rings {
			rims[i] = v.rim(r)
			for _, p := range rims[i] {
				if p.X < 99 || p.X > 901 || p.Y < 49 || p.Y > 501 {
					t.Fatalf("%+v: ring %d leaves the stage at %+v", v, i, p)
				}
			}
		}
		for i := range rims {
			if at := ringAt(rims, rims[i][5].X, rims[i][5].Y, 4); at < 0 {
				t.Fatalf("%+v: a click on ring %d finds nothing", v, i)
			}
		}
		if at := ringAt(rims, -500, -500, 8); at != -1 {
			t.Fatalf("a click on nothing finds ring %d", at)
		}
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

func TestNexusComesUpOnceThereIsAnEngine(t *testing.T) {
	n := &nexusFace{}
	n.tick(50, 0.1, 0)
	n.tick(60, 0.1, 0)
	if n.boot(60) != 0 {
		t.Fatal("it came up with no engine to show")
	}
	n.engine = testEngine()
	n.tick(60.1, 0.1, 0)
	if n.boot(60) != 0 || n.boot(60+bootTime) != 1 {
		t.Fatalf("up %v then %v, want 0 then 1", n.boot(60), n.boot(60+bootTime))
	}
	before := n.turned
	n.tick(60.2, 0.1, 1)
	if step := n.turned - before; step < 0.1 || step > 0.5 {
		t.Fatalf("working made the rings jump by %v", step)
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
