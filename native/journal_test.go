package main

import (
	"os"
	"path/filepath"
	"testing"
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
