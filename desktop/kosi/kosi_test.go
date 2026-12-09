package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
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

func TestAnswerLines(t *testing.T) {
	a := &answer{Plan: map[string]any{"tools": []any{"Designs"}, "why": "draw"}, Design: map[string]any{"name": "water cycle"}, Steps: []map[string]any{{"label": "front_plan", "ms": 12.0}}}
	got := strings.Join(a.lines(), "|")
	if got != "Plan: Designs (draw)|Designs: water cycle|· front_plan (12 ms)" {
		t.Fatal(got)
	}
	if l := (&answer{Error: "no"}).lines(); len(l) != 1 || !strings.Contains(l[0], "no") {
		t.Fatal(l)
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
