package kosi

import "testing"

// At rest Kosi draws 30 frames a second (10 in the background); while
// anything moves it draws every frame.
func TestFramesSlowDownOnlyAtRest(t *testing.T) {
	w := &Window{last: 100, morphBegan: -10, ansAt: -10, planAt: -10, askAt: -10}
	if got := w.pace(w.motion()); got != restFrame {
		t.Fatalf("at rest: %v", got)
	}
	w.away = true
	if got := w.pace(w.motion()); got != awayFrame {
		t.Fatalf("in the background: %v", got)
	}
	before := w.motion()
	w.zoom = 0.5 // the camera is flying
	if got := w.pace(before); got != 0 {
		t.Fatalf("while the camera moves: %v", got)
	}
	w.zoom = 0
	w.asking = true
	if got := w.pace(w.motion()); got != 0 {
		t.Fatalf("while Kosi works on an ask: %v", got)
	}
	w.asking = false
	w.ansAt = 99.5 // an answer just came
	if got := w.pace(w.motion()); got != 0 {
		t.Fatalf("just after an answer: %v", got)
	}
}
