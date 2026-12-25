package kosi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

// A yes to a standing job lasts, so its card must be the large one that shows
// every word, never the small one that cuts the text after three lines.
func TestAStandingJobIsAskedOnTheLargeCard(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/kosi/propose":
			json.NewEncoder(rw).Encode(gateCard{ID: "j1", Action: jobAction, Label: "Allow this job", Params: map[string]any{"job": "daily-news"}, Ask: "Let Viveka do this job?", ExpiresIn: 600})
		case "/api/kosi/answer":
			rw.Write([]byte(`{"ran": true, "state": "done", "result": {"told": "Viveka may do this job"}}`))
		default:
			rw.Write([]byte(`{}`))
		}
	}))
	defer srv.Close()
	w := &Window{studio: &studio{base: srv.URL}}
	wait := func(done func() bool) {
		t.Helper()
		for i := 0; i < 300; i++ {
			w.mu.Lock()
			ok := done()
			w.mu.Unlock()
			if ok {
				return
			}
			time.Sleep(10 * time.Millisecond)
		}
		t.Fatal("it never settled")
	}
	w.mu.Lock()
	w.askFirst(partAction{Label: "Allow", Action: jobAction, Params: map[string]any{"job": "daily-news"}})
	w.mu.Unlock()
	wait(func() bool { return !w.acting })
	if w.question == nil || w.pending != nil {
		t.Fatalf("question %+v pending %+v", w.question, w.pending)
	}
	w.mu.Lock()
	w.answerHelper(true)
	w.mu.Unlock()
	wait(func() bool { return w.question == nil })
	if w.acted != "Viveka may do this job" {
		t.Fatalf("said %q", w.acted)
	}
}
