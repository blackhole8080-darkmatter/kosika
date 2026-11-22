package main

import "testing"

// A model asked because an agent's own work could not answer is told why, in
// the same words the reference uses (kosika/runtime.py `_ask_model`).
func TestAskTaskSaysWhyTheModelIsAsked(t *testing.T) {
	note := "The program's own work failed: ensures failed: claim.text.length() > 0. Answer the question the work was asked."
	if got, want := askTask(&ModelDecl{}, note), " Task: "+note; got != want {
		t.Fatalf("askTask = %q, want %q", got, want)
	}
	if got := askTask(&ModelDecl{}, ""); got != "" {
		t.Fatalf("askTask without a note = %q, want %q", got, "")
	}
}
