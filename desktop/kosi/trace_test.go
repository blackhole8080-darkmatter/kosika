package kosi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestRunTraceReadsStudiosShape(t *testing.T) {
	src := `{"run":"2026-12-10-1","title":"add clamp","passed":true,
	  "steps":[{"id":"file0","label":"a.kos","state":"ok","kind":"diff","text":"+x"}]}`
	var got runTrace
	if err := json.Unmarshal([]byte(src), &got); err != nil {
		t.Fatal(err)
	}
	if got.Passed == nil || !*got.Passed || got.Steps[0].Kind != "diff" {
		t.Fatalf("read %+v", got)
	}
}

func TestDiffLinesAreColouredByWhatTheyAre(t *testing.T) {
	if diffColour("+added") != green || diffColour("-gone") != red {
		t.Fatal("added lines must be green and taken-away lines red")
	}
	if diffColour("+++ b/file") == green || diffColour("--- a/file") == red {
		t.Fatal("file headers are not changes")
	}
}

// Switching runs never mixes them: the run shown before is cleared at once,
// and a slow answer for the old run is dropped when it finally comes.
func TestSwitchingRunsClearsTheLastRun(t *testing.T) {
	var calls []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		run := r.URL.Query().Get("run")
		calls = append(calls, r.Method+" "+r.URL.Path)
		if run == "2026-12-10-1" {
			time.Sleep(300 * time.Millisecond) // the old run answers late
		}
		out, _ := json.Marshal(map[string]any{"run": run, "title": "request of " + run,
			"steps": []map[string]any{{"id": "file0", "label": "file of " + run, "kind": "diff", "text": "+" + run}}})
		w.Write(out)
	}))
	defer srv.Close()
	w := &Window{studio: &studio{base: srv.URL, token: "tok"}}
	w.trace = &runTrace{Run: "old", Steps: []traceStep{{Label: "old step"}}}
	w.traceSel = 3

	w.mu.Lock()
	w.openTrace("2026-12-10-1")
	if w.trace != nil || w.traceSel != 0 {
		w.mu.Unlock()
		t.Fatal("the run shown before must be cleared the moment another is asked for")
	}
	w.openTrace("2026-12-10-2")
	w.mu.Unlock()

	time.Sleep(600 * time.Millisecond)
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.trace == nil || w.trace.Run != "2026-12-10-2" || w.trace.Title != "request of 2026-12-10-2" {
		t.Fatalf("shown: %+v", w.trace)
	}
	for _, s := range w.trace.Steps {
		if strings.Contains(s.Label+s.Text, "2026-12-10-1") {
			t.Fatalf("a step of the old run is shown: %+v", s)
		}
	}
	for _, c := range calls {
		if c != "GET /api/kosi/trace" {
			t.Fatalf("the inspector called something other than the read: %v", calls)
		}
	}
}
