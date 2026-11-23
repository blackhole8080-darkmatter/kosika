package main

import (
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

// stopCode runs something expected to stop the run and says with which code.
func stopCode(t *testing.T, run func()) (code string) {
	t.Helper()
	defer func() {
		caught := recover()
		if caught == nil {
			t.Fatal("expected the run to stop")
		}
		problem, ok := caught.(*budgetError)
		if !ok {
			t.Fatalf("stopped with %T (%v), want *budgetError", caught, caught)
		}
		code = problem.Code
	}()
	run()
	return ""
}

// A journal or ledger that is not there is the only empty one: anything the
// process cannot read is a stop, so an interrupted run is never mistaken for
// a fresh one and an approval is never handed out twice.
func TestAMissingJournalIsEmpty(t *testing.T) {
	path := filepath.Join(t.TempDir(), "journal.json")
	record, exists := readJSONFile(path)
	if exists || len(record.Fields) != 0 {
		t.Fatalf("readJSONFile(missing) = %v, %v; want an empty record, false", record, exists)
	}
}

func TestACorruptJournalStopsTheRunAndIsLeftAlone(t *testing.T) {
	path := filepath.Join(t.TempDir(), "journal.json")
	corrupt := []byte("{\"steps\": ")
	if err := os.WriteFile(path, corrupt, 0o644); err != nil {
		t.Fatal(err)
	}
	if code := stopCode(t, func() { readJSONFile(path) }); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
	kept, err := os.ReadFile(path)
	if err != nil || string(kept) != string(corrupt) {
		t.Fatalf("journal = %q, want the unreadable file left as it was", kept)
	}
}

func TestAnUnreadableJournalStopsTheRun(t *testing.T) {
	path := filepath.Join(t.TempDir(), "journal.json")
	// A folder is a read that fails for a reason other than absence.
	if err := os.Mkdir(path, 0o755); err != nil {
		t.Fatal(err)
	}
	if code := stopCode(t, func() { readJSONFile(path) }); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
}

func TestAJournalWithNoStepsIsNotReplaced(t *testing.T) {
	path := filepath.Join(t.TempDir(), "journal.json")
	if err := os.WriteFile(path, []byte("{\"plan\": \"abc\"}\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	run := openJournal(path, "binding", nil)
	if code := stopCode(t, func() { run.data() }); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
}

func TestAnUnreadableLedgerStopsTheClaimAndIsLeftAlone(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	run := openJournal(path, "binding", nil)
	run.planHash = "plan"
	corrupt := []byte("not json\n")
	if err := os.WriteFile(run.ledgerPath(), corrupt, 0o644); err != nil {
		t.Fatal(err)
	}
	if code := stopCode(t, func() {
		run.claim("action", "me", "ledger_append")
	}); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
	kept, err := os.ReadFile(run.ledgerPath())
	if err != nil || string(kept) != string(corrupt) {
		t.Fatalf("ledger = %q, want the unreadable file left as it was", kept)
	}
}

func TestAMissingLedgerTakesItsFirstClaim(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	run := openJournal(path, "binding", nil)
	run.planHash = "plan"
	run.claim("action", "me", "ledger_append")
	ledger, exists := readJSONFile(run.ledgerPath())
	if !exists {
		t.Fatal("claim did not write a ledger")
	}
	entry, ok := ledger.Fields["action"].(*Record)
	if !ok || entry.Fields["state"] != "claimed" {
		t.Fatalf("ledger entry = %v, want a claimed approval", ledger.Fields["action"])
	}
}

func TestAJournalWriteLeavesNoTemporaryFile(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	// What a write that stopped before its rename leaves behind.
	if err := os.WriteFile(path+".writing", []byte("{\"steps\": "), 0o644); err != nil {
		t.Fatal(err)
	}
	record := newRecord()
	record.set("steps", newRecord())
	writeJSONFile(path, record)
	if _, exists := readJSONFile(path); !exists {
		t.Fatal("writeJSONFile left no journal")
	}
	if _, err := os.Stat(path + ".writing"); !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("temporary file = %v, want it gone", err)
	}
}

// A run killed mid-way cannot remove its own lock, so the lock names the
// process that made it: a later run takes it over only when that process is
// gone.
func TestALockFromARunThatIsGoneIsTakenOver(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	run := openJournal(path, "binding", nil)
	// An id no process can have: above Linux's largest, and not a multiple
	// of four as Windows ids are.
	if err := os.WriteFile(run.lockPath, []byte("99999999\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	run.lock()
	defer run.unlock()
	raw, err := os.ReadFile(run.lockPath)
	if err != nil || strings.TrimSpace(string(raw)) != strconv.Itoa(os.Getpid()) {
		t.Fatalf("lock = %q, %v; want this process's id", raw, err)
	}
}

func TestALiveRunIsStillRefused(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	held := openJournal(path, "binding", nil)
	held.lock()
	defer held.unlock()
	other := openJournal(path, "binding", nil)
	if code := stopCode(t, func() { other.lock() }); code != "run_busy" {
		t.Fatalf("code = %q, want run_busy", code)
	}
	if _, err := os.Stat(held.lockPath); err != nil {
		t.Fatalf("a refused run took the live lock: %v", err)
	}
}

// blockWrites makes a record's next write fail, as a machine that stops in
// the middle of writing it does. The record itself is left as it was.
func blockWrites(t *testing.T, path string) func() {
	t.Helper()
	blocked := path + ".writing"
	if err := os.MkdirAll(blocked, 0o755); err != nil {
		t.Fatal(err)
	}
	return func() {
		if err := os.RemoveAll(blocked); err != nil {
			t.Fatal(err)
		}
	}
}

// The step is written down before its claim: a machine that stops between
// the two must leave a step a person can reconcile, not an approval used for
// a step the journal never began.
func TestACrashBeforeTheClaimLeavesTheStepReconcileable(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := askForApproval(t, run, scope, "save", arguments)
	run.approvals = []approvalRecord{{run.planHash, action, "tester", ""}}
	unblock := blockWrites(t, run.ledgerPath())
	if code := stopCode(t, func() { run.start(scope, "save", arguments) }); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
	unblock()

	if state := stepState(t, run, scope); state != "started" {
		t.Fatalf("state = %q, want the step written down as started", state)
	}
	if _, exists := readJSONFile(run.ledgerPath()); exists {
		t.Fatal("a stopped claim left a ledger behind")
	}
	// The next run does not find an approval already used: it sees a step
	// that began, which a person can reconcile.
	if code := stopCode(t, func() { run.cached(scope, arguments) }); code != "uncertain_outcome" {
		t.Fatalf("code = %q, want uncertain_outcome", code)
	}
	if _, problem := run.reconcile(scope); problem != "" {
		t.Fatalf("reconcile failed: %s", problem)
	}
}

// The answer is written down before the ledger is closed: a machine that
// stops between the two must leave a step whose result is known, not one
// whose outcome is uncertain.
func TestACrashBeforeTheLedgerClosesKeepsTheStepsAnswer(t *testing.T) {
	run := boundJournal(t)
	scope := []string{"main", "write"}
	arguments := newRecord()
	arguments.set("text", "approved")
	action := claimed(t, run, scope, "save", arguments)
	events := []Value{
		event("step_start", "step", "write"),
		event("tool_call", "tool", "save"),
		event("tool_return", "tool", "save", "result", "done"),
		event("step_complete", "step", "write", "result", "done"),
	}
	unblock := blockWrites(t, run.ledgerPath())
	if code := stopCode(t, func() { run.complete(scope, events, action, arguments) }); code != "journal_invalid" {
		t.Fatalf("code = %q, want journal_invalid", code)
	}
	unblock()

	if state := stepState(t, run, scope); state != "completed" {
		t.Fatalf("state = %q, want the answer written down", state)
	}
	// The answer is read back, not refused as an uncertain outcome, and the
	// next run closes the claim the stopped one left open.
	if _, cached := run.cached(scope, arguments); cached == nil {
		t.Fatal("the answer written before the ledger was not read back")
	}
	run.bind(newRecord())
	ledger, _ := readJSONFile(run.ledgerPath())
	if entry, _ := ledger.Fields[action].(*Record); entry == nil || entry.Fields["state"] != "succeeded" {
		t.Fatalf("ledger entry = %v, want the claim closed", ledger.Fields[action])
	}
}

// A lock written before ids were kept, or left between making the file and
// writing the id, has no process to ask after; it is taken only once it is
// older than any such write could be.
func TestALockWithNoOwnerIsTakenOnlyWhenItIsOld(t *testing.T) {
	path := filepath.Join(t.TempDir(), "run.json")
	run := openJournal(path, "binding", nil)
	if err := os.WriteFile(run.lockPath, nil, 0o644); err != nil {
		t.Fatal(err)
	}
	if code := stopCode(t, func() { run.lock() }); code != "run_busy" {
		t.Fatalf("fresh lock: code = %q, want run_busy", code)
	}
	old := time.Now().Add(-time.Hour)
	if err := os.Chtimes(run.lockPath, old, old); err != nil {
		t.Fatal(err)
	}
	run.lock()
	run.unlock()
	if _, err := os.Stat(run.lockPath); err == nil {
		t.Fatal("unlock left its lock behind")
	}
}
