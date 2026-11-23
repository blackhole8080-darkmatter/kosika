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
