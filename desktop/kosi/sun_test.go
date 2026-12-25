package kosi

import (
	"image"
	"math"
	"os"
	"path/filepath"
	"testing"

	"gioui.org/op"
)

// tinySun is a sun with n points in each shape and one helper.
func tinySun(n int) *sunBody {
	shape := func(r float64) (out [][]float64) {
		for i := 0; i < n; i++ {
			y := 1 - 2*(float64(i)+0.5)/float64(n)
			k, a := math.Sqrt(1-y*y)*r, float64(i)*2.4
			out = append(out, []float64{k * math.Cos(a), y * r, k * math.Sin(a), 0.8})
		}
		return
	}
	return &sunBody{
		Forms: [][][]float64{shape(1), shape(0.9), shape(0.8), shape(0.7), shape(0.6)}, Halo: 1.4,
		Arches:  [][]float64{{1, 0, 0, 0.2, 0, 0, 0, 0.2, 0}},
		Moons:   [][][]float64{shape(0.2)},
		Ways:    [][]float64{{1.9, 20, 1, 1, 0, 0, 0, 1, 0, 0, 0, 1}},
		Helpers: []string{"Doctor"},
	}
}

// What the sun shows is what the window is really doing.
func TestTheSunShowsWhatKosiReallyDoes(t *testing.T) {
	w := &Window{ansAt: -100}
	is := func(want int, when string) {
		t.Helper()
		if got := w.doing(10); got != want {
			t.Fatalf("%s: %q, want %q", when, doingWords[got], doingWords[want])
		}
	}
	is(sunResting, "nothing asked")
	w.ed.SetText("disk?")
	is(sunListening, "while you type")
	w.asking = true
	is(sunThinking, "while it plans")
	w.liveSteps, w.stepAt = []step{{Label: "Look"}}, []float64{11}
	is(sunThinking, "before the first step has lit")
	w.stepAt[0] = 9
	is(sunWorking, "while its steps run")
	w.question = &gateCard{}
	is(sunWaiting, "while a helper waits for your yes")
	w.question, w.asking, w.liveSteps, w.stepAt = nil, false, nil, nil
	w.ans, w.ansAt = &answer{Helpers: []helperTold{{Title: "Doctor"}}}, 9
	is(sunAnswering, "just after the answer")
	if !w.used("Doctor") || w.used("Coach") {
		t.Fatal("the wrong helper shines")
	}
	w.ansAt = 1
	is(sunListening, "once the answer has been up a while")
	w.ans = nil
	w.acting = true
	is(sunWorking, "while an action you allowed runs")
}

func TestAmberIsNotGold(t *testing.T) {
	defer useLook("gold")
	for _, name := range []string{"gold", "white"} {
		useLook(name)
		if amber == gold || amber == flame {
			t.Fatalf("%s look: waiting for your yes has Kosi's own colour", name)
		}
		if word, c := doingWord(sunWaiting); word == "" || c != amber {
			t.Fatalf("%s look: waiting is %q in %v", name, word, c)
		}
		for doing := sunListening; doing < sunForms; doing++ {
			if word, c := doingWord(doing); word == "" || c == amber {
				t.Fatalf("%s look: %q uses the colour kept for your yes", name, word)
			}
		}
	}
}

func TestTheSunEasesIntoAShapeAndStandsStillWhenAsked(t *testing.T) {
	no := func(string) bool { return false }
	s := kosiSun{body: tinySun(8)}
	s.settle(sunResting, no)
	s.tick(0.03, 0, sunThinking, no)
	if !s.moving || s.form[sunThinking] <= 0 || s.form[sunThinking] >= 1 || s.clock == 0 {
		t.Fatalf("did not ease: %v moving %v", s.form, s.moving)
	}
	for i := 0; i < 200; i++ {
		s.tick(0.03, 0, sunThinking, no)
	}
	if s.moving || s.form[sunThinking] != 1 || s.form[sunResting] != 0 {
		t.Fatalf("did not arrive: %v", s.form)
	}
	s.still = true
	clock, spun := s.clock, s.spun
	s.tick(0.03, 1, sunAnswering, no)
	if s.clock != clock || s.spun != spun || s.form[sunAnswering] != 1 {
		t.Fatal("with motion off the sun must stand still and still show the state")
	}
}

func TestSunCheckCatchesMistakes(t *testing.T) {
	if p := tinySun(8).check(); p != "" {
		t.Fatal(p)
	}
	for name, spoil := range map[string]func(*sunBody){
		"a shape missing":        func(b *sunBody) { b.Forms = b.Forms[:4] },
		"a shorter shape":        func(b *sunBody) { b.Forms[2] = b.Forms[2][:3] },
		"a short row":            func(b *sunBody) { b.Ways[0] = b.Ways[0][:5] },
		"helpers with no sphere": func(b *sunBody) { b.Helpers = []string{"a", "b"} },
	} {
		b := tinySun(8)
		spoil(b)
		if b.check() == "" {
			t.Errorf("%s was taken", name)
		}
	}
}

// realSun is Kosi's body and sun as Kosika works them out, or a skip.
func realSun(t testing.TB) (*body, *sunBody) {
	engine := os.Getenv("KOSIKA_NATIVE")
	if engine == "" {
		t.Skip("KOSIKA_NATIVE names no engine")
	}
	root := filepath.Join("..", "..")
	b, err := bodyFromEngine(engine, filepath.Join(root, "examples", "front_door", "kosi_orb.kos"), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	s, err := sunFromEngine(engine, filepath.Join(root, "kosika", "app_assets", "kosi_sun.kos"), t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	return b, s
}

func TestTheSunIsSpreadOverKosisCells(t *testing.T) {
	b, sun := realSun(t)
	if len(sun.Moons) != 0 || len(sun.Arches) < 10 {
		t.Fatalf("%d helpers, %d arches", len(sun.Moons), len(sun.Arches))
	}
	skin := spread(b, 4000)
	if len(skin) != 4000 {
		t.Fatalf("%d points", len(skin))
	}
	used := map[int]int{}
	for i := range skin[:2000] { // a first half covers every cell as well
		used[skin[i].cell]++
	}
	if len(used) != len(b.Shapes[0].Cells) {
		t.Fatalf("points on %d of %d cells", len(used), len(b.Shapes[0].Cells))
	}
	for i := range skin {
		// its place in the flat cell is where the ball's point looks out
		p := norm(skin[i].on(b.Shapes[0]))
		if d := dot3(p, skin[i].ball); d < 0.999 {
			t.Fatalf("point %d is %.4f off its cell", i, d)
		}
	}
}

func sunFrame(b *body, sun *sunBody, W, H int) func() {
	s := &kosiSun{body: sun}
	useLook("gold")
	s.ready(b)
	s.settle(sunThinking, func(string) bool { return true })
	v := view{Time: 3, W: float64(W), H: float64(H), CenterY: 0.36, Scale: 0.8, Morph: 1}
	return func() {
		s.fine, s.cost = 1, 0.008
		s.tick(0.016, 1, sunThinking, func(string) bool { return true })
		var ops op.Ops
		s.paint(&ops, b, v, s.place(build(b, v), 0, float64(W), float64(H), 1), image.Rect(0, 0, W, H))
	}
}

func TestTheSunLightsTheMiddleAndLeavesTheCornersClear(t *testing.T) {
	s := &kosiSun{body: tinySun(300)}
	s.settle(sunResting, func(string) bool { return false })
	b := tiny()
	b.Shapes[0].Cells = b.Shapes[0].Cells[:1]
	b.Shapes = b.Shapes[:1]
	if !s.ready(b) {
		t.Fatal("no sun to draw")
	}
	v := view{W: 800, H: 600, CenterY: 0.4, Morph: 1}
	var ops op.Ops
	s.paint(&ops, b, v, s.place(build(b, v), 0, 800, 600, 1), image.Rect(0, 0, 800, 600))
	img := s.field.sharp
	lit := 0
	for i := 3; i < len(img.Pix); i += 4 {
		if img.Pix[i] > 0 {
			lit++
		}
		if img.Pix[i-3] > img.Pix[i] || img.Pix[i-2] > img.Pix[i] || img.Pix[i-1] > img.Pix[i] {
			t.Fatal("a colour is brighter than its cover")
		}
	}
	if lit < 500 || img.Pix[3] != 0 {
		t.Fatalf("%d lit pixels, corner %d", lit, img.Pix[3])
	}
}

func BenchmarkSunFrame(b *testing.B) {
	bd, sun := realSun(b)
	draw := sunFrame(bd, sun, 1600, 1000)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		draw()
	}
}
