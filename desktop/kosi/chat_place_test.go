package kosi

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

// Turning the cloud on asks first and changes nothing until your yes; the
// laptop is one click back, with no card.
func TestChatSwitchAsksBeforeTheCloud(t *testing.T) {
	calls := []string{}
	srv := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		calls = append(calls, r.URL.Path)
		switch r.URL.Path {
		case "/api/kosi/propose":
			json.NewEncoder(rw).Encode(gateCard{ID: "c1", Action: chatAction, Label: "Use the cloud", Params: map[string]any{"place": "cloud"}, Ask: "Groq?", ExpiresIn: 600})
		case "/api/kosi/answer":
			rw.Write([]byte(`{"ran": true, "state": "done", "result": {"told": "now the cloud"}}`))
		default:
			rw.Write([]byte(`{"told": "now this laptop"}`))
		}
	}))
	defer srv.Close()
	w := &Window{studio: &studio{base: srv.URL}, health: health{chat: "laptop"}}
	do := func(f func(), done func() bool) {
		t.Helper()
		w.mu.Lock()
		f()
		w.mu.Unlock()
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
	do(w.switchChat, func() bool { return !w.chatBusy })
	if w.question == nil || w.health.chat != "laptop" {
		t.Fatalf("the cloud must wait for a yes: %+v %q", w.question, w.health.chat)
	}
	do(func() { w.answerHelper(true) }, func() bool { return w.question == nil })
	if w.health.chat != "cloud" || w.chatSaid != "now the cloud" {
		t.Fatalf("after a yes: %q %q", w.health.chat, w.chatSaid)
	}
	do(w.switchChat, func() bool { return !w.chatBusy })
	if w.question != nil || w.health.chat != "laptop" || calls[len(calls)-1] != "/api/kosi/chat-laptop" {
		t.Fatalf("back on the laptop: %+v %q %v", w.question, w.health.chat, calls)
	}
}
