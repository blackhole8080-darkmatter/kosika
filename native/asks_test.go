package main

import "testing"

// A model asked because an agent's own work could not answer is told why, in
// the same words the reference uses (kosika/runtime.py `_ask_model`).
// The escalation takes the stops `otherwise` takes — a failure of the work —
// and refuses a limit of the run, each of which is its own kind of stop.
func TestTakesOtherwiseRefusesTheLimitsOfTheRun(t *testing.T) {
	for _, stopped := range []any{
		&budgetError{Message: "Model execution budget exhausted", Code: "budget"},
		&budgetError{Message: "Execution deadline exceeded", Code: "deadline"},
		&budgetError{Message: "Execution was cancelled", Code: "cancelled"},
		&permissionError{"Workflow tool 'ledger' requires a verified approval record"},
	} {
		if problem := takesOtherwise(stopped); problem != nil {
			t.Fatalf("takesOtherwise(%T %v) = %v, want nil", stopped, stopped, problem)
		}
	}
	if taken := takesOtherwise(&RunError{Message: "ensures failed: claim.text.length() > 0"}); taken == nil || taken.run == nil {
		t.Fatal("takesOtherwise refused a failure of the work")
	}
	// A model server that could not answer is the model's failure, so the step
	// may fall back from it, as the reference does.
	if taken := takesOtherwise(&budgetError{Message: "No server answered", Code: "provider"}); taken == nil || taken.stop == nil {
		t.Fatal("takesOtherwise refused a provider that could not answer")
	}
}

func TestAskTaskSaysWhyTheModelIsAsked(t *testing.T) {
	note := "The program's own work failed: ensures failed: claim.text.length() > 0. Answer the question the work was asked."
	if got, want := askTask(&ModelDecl{}, note), " Task: "+note; got != want {
		t.Fatalf("askTask = %q, want %q", got, want)
	}
	if got := askTask(&ModelDecl{}, ""); got != "" {
		t.Fatalf("askTask without a note = %q, want %q", got, "")
	}
}
