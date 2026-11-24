package main

import (
	"path/filepath"
	"testing"
)

func boundJournal(t *testing.T) *journal {
	t.Helper()
	run := openJournal(filepath.Join(t.TempDir(), "run.json"), "binding", nil)
	run.bind(newRecord())
	return run
}

// askForApproval starts a step with no approval given and gives the action it
// asked for, as a run that reached a tool leaves it.
func askForApproval(t *testing.T, run *journal, scope []string, tool string, arguments *Record) string {
	t.Helper()
	var pending *Record
	func() {
		defer func() {
			if caught := recover(); caught != nil {
				waiting, ok := caught.(*approvalPending)
				if !ok {
					panic(caught)
				}
				pending = waiting.request
			}
		}()
		run.start(scope, tool, arguments)
	}()
	if pending == nil {
		t.Fatal("the step asked for no approval")
	}
	action, _ := pending.Fields["action_hash"].(string)
	return action
}

// claimed starts an execute step, taking the approval it asked for: the claim
// is in the ledger and the step in the journal, as a run killed mid-call
// leaves them.
func claimed(t *testing.T, run *journal, scope []string, tool string, arguments *Record) string {
	t.Helper()
	action := askForApproval(t, run, scope, tool, arguments)
	run.approvals = []approvalRecord{{run.planHash, action, "tester", ""}}
	run.start(scope, tool, arguments)
	return action
}

// forgetAction rewrites a started step as a journal kept before `start`
// recorded the action and tool a step claimed, leaving only its arguments.
func forgetAction(t *testing.T, run *journal, scope []string) {
	t.Helper()
	entry, ok := run.data().Fields["steps"].(*Record).Fields[scopeKey(scope)].(*Record)
	if !ok {
		t.Fatalf("journal has no step %v", scope)
	}
	payload, _ := entry.Fields["payload"].(*Record)
	old := newRecord()
	old.set("arguments", payload.Fields["arguments"])
	run.save(scope, "started", old)
}

func stepState(t *testing.T, run *journal, scope []string) string {
	t.Helper()
	entry, ok := run.data().Fields["steps"].(*Record).Fields[scopeKey(scope)].(*Record)
	if !ok {
		t.Fatalf("journal has no step %v", scope)
	}
	state, _ := entry.Fields["state"].(string)
	return state
}

func TestReconcileMakesAnInterruptedStepRunnableAgain(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "greet"}
	arguments := newRecord()
	arguments.set("name", "you")
	run.start(scope, "", arguments)
	if code := stopCode(t, func() { run.cached(scope, arguments) }); code != "uncertain_outcome" {
		t.Fatalf("code = %q, want uncertain_outcome", code)
	}

	if voided, problem := run.reconcile(scope); problem != "" || voided != "" {
		t.Fatalf("reconcile = %q, %q; want no claim and no problem", voided, problem)
	}

	if state := stepState(t, run, scope); state != "pending" {
		t.Fatalf("state = %q, want pending", state)
	}
	if _, cached := run.cached(scope, arguments); cached != nil {
		t.Fatal("a reconciled step came back as a cached answer")
	}
}

func TestReconcileVoidsTheApprovalClaimAnInterruptedStepUsed(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)

	voided, problem := run.reconcile(scope)
	if problem != "" || voided != "save" {
		t.Fatalf("reconcile = %q, %q; want the tool's claim voided", voided, problem)
	}

	ledger, _ := readJSONFile(run.ledgerPath())
	entry, ok := ledger.Fields[action].(*Record)
	if !ok || entry.Fields["state"] != "void" {
		t.Fatalf("ledger entry = %v, want a void claim", ledger.Fields[action])
	}
	// The voided approval may be claimed again, so the retried step can run
	// once its person approves it again.
	run.approvals = []approvalRecord{{run.planHash, action, "tester", ""}}
	run.start(scope, "save", arguments)
	ledger, _ = readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[action].(*Record); entry == nil || entry.Fields["state"] != "claimed" {
		t.Fatalf("ledger entry = %v, want a fresh claim", ledger.Fields[action])
	}
}

func TestReconcileVoidsAClaimRecordedAsFailed(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)
	// The call raised: the ledger records the claim as failed and the step
	// is left started. A failed claim can never be claimed again, so leaving
	// it would make the step permanently unclaimable.
	ledger, _ := readJSONFile(run.ledgerPath())
	ledger.Fields[action].(*Record).set("state", "failed")
	writeJSONFile(run.ledgerPath(), ledger)

	voided, problem := run.reconcile(scope)
	if problem != "" || voided != "save" {
		t.Fatalf("reconcile = %q, %q; want the failed claim voided", voided, problem)
	}
	if state := stepState(t, run, scope); state != "pending" {
		t.Fatalf("state = %q, want pending", state)
	}
	ledger, _ = readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[action].(*Record); entry == nil || entry.Fields["state"] != "void" {
		t.Fatalf("ledger entry = %v, want a void claim", ledger.Fields[action])
	}
	// The step can claim its approval again, so it is not left unclaimable.
	run.approvals = []approvalRecord{{run.planHash, action, "tester", ""}}
	run.start(scope, "save", arguments)
	ledger, _ = readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[action].(*Record); entry == nil || entry.Fields["state"] != "claimed" {
		t.Fatalf("ledger entry = %v, want a fresh claim", ledger.Fields[action])
	}
}

func TestReconcileRefusesAnActionThatAlreadySucceeded(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)
	run.finish(action, "done")

	if _, problem := run.reconcile(scope); problem == "" {
		t.Fatal("reconciled a step whose approval had already succeeded")
	}
	if state := stepState(t, run, scope); state != "started" {
		t.Fatalf("state = %q, want the step left started", state)
	}
}

func TestReconcileFindsTheClaimOfAJournalKeptBeforeActionsWereRecorded(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)
	forgetAction(t, run, scope)

	voided, problem := run.reconcile(scope)
	if problem != "" || voided != "save" {
		t.Fatalf("reconcile = %q, %q; want the claim it used voided", voided, problem)
	}
	ledger, _ := readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[action].(*Record); entry == nil || entry.Fields["state"] != "void" {
		t.Fatalf("ledger entry = %v, want a void claim", ledger.Fields[action])
	}
}

func TestReconcileRefusesAnOldStepWhoseClaimSucceeded(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)
	run.finish(action, "done")
	forgetAction(t, run, scope)

	if _, problem := run.reconcile(scope); problem == "" {
		t.Fatal("reconciled an old step whose approval had already succeeded")
	}
	if state := stepState(t, run, scope); state != "started" {
		t.Fatalf("state = %q, want the step left started", state)
	}
}

func TestReconcileOfAnOldStepLeavesOtherClaimsAlone(t *testing.T) {
	run := boundJournal(t)
	first, second := []string{"main", "one"}, []string{"main", "two"}
	one := newRecord()
	one.set("text", "one")
	two := newRecord()
	two.set("text", "two")
	used := claimed(t, run, first, "save", one)
	other := claimed(t, run, second, "save", two)
	forgetAction(t, run, first)

	if voided, problem := run.reconcile(first); problem != "" || voided != "save" {
		t.Fatalf("reconcile = %q, %q; want the first step's claim voided", voided, problem)
	}
	ledger, _ := readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[used].(*Record); entry == nil || entry.Fields["state"] != "void" {
		t.Fatalf("first claim = %v, want void", ledger.Fields[used])
	}
	if entry, _ := ledger.Fields[other].(*Record); entry == nil || entry.Fields["state"] != "claimed" {
		t.Fatalf("second claim = %v, want still claimed", ledger.Fields[other])
	}
}

func TestReconcileRefusesAnOldStepWhenThePlanHasOtherClaims(t *testing.T) {
	run := boundJournal(t)
	other, scope := []string{"main", "other"}, []string{"main", "greet"}
	arguments := newRecord()
	arguments.set("text", "approved")
	claimed(t, run, other, "save", arguments)
	run.start(scope, "", newRecord())

	if _, problem := run.reconcile(scope); problem == "" {
		t.Fatal("reconciled an old step while a claim for its plan matched nothing")
	}
	if state := stepState(t, run, scope); state != "started" {
		t.Fatalf("state = %q, want the step left started", state)
	}
}

func TestReconcileRefusesAStepThatIsNotStarted(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "greet"}
	if _, problem := run.reconcile(scope); problem == "" {
		t.Fatal("reconciled a step the journal does not hold as started")
	}
	run.start(scope, "", newRecord())
	if _, problem := run.reconcile(scope); problem != "" {
		t.Fatalf("reconciling a started step failed: %s", problem)
	}
	if _, problem := run.reconcile(scope); problem == "" {
		t.Fatal("reconciled an already reconciled step")
	}
}

func TestTheReconcileCommandMakesAStepRunnableAgain(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "greet"}
	run.start(scope, "", newRecord())

	if code := reconcileCommand([]string{run.path, "--step", "main/greet"}); code != 0 {
		t.Fatalf("code = %d, want 0", code)
	}

	if state := stepState(t, run, scope); state != "pending" {
		t.Fatalf("state = %q, want pending", state)
	}
}
