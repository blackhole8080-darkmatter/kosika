package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// A run that pauses for an approval leaves the steps it finished on its
// trace, and ends it with the pause: what it did is still checkable.
func TestAPausedRunLeavesItsFinishedStepsOnTheTrace(t *testing.T) {
	folder := t.TempDir()
	program := filepath.Join(folder, "pause.kos")
	source := `record Note { path: Text text: Text }
record Wrote { bytes: Number }

tool save {
  source system "files"
  operation: "write"
  access: execute
  input: Note
  output: Wrote
}

agent writer { can: [save] }

workflow main() -> Wrote {
  require approval
  first = 1 + 1
  written = execute writer.save(path: "out.txt", text: "hello")
}
`
	if err := os.WriteFile(program, []byte(source), 0o644); err != nil {
		t.Fatal(err)
	}
	trace := filepath.Join(folder, "trace.jsonl")
	code := runCommand([]string{program,
		"--journal", filepath.Join(folder, "run.json"),
		"--binding-id", "test",
		"--allow-folder", folder,
		"--trace", trace,
	})
	if code != 3 {
		t.Fatalf("code = %d, want 3 for a pending approval", code)
	}
	events := readTraceRecords(t, trace)
	if first := entry(events[0], "event"); first != "run_start" {
		t.Fatalf("first event = %v, want run_start", first)
	}
	paused := events[len(events)-1]
	if last := entry(paused, "event"); last != "run_paused" {
		t.Fatalf("last event = %v, want run_paused", last)
	}
	problem, _ := entry(paused, "error").(*Record)
	if problem == nil || entry(problem, "code") != "approval_required" {
		t.Fatalf("pause error = %v, want approval_required", entry(paused, "error"))
	}
	if scope, _ := entry(paused, "scope").([]Value); len(scope) != 2 || scope[0] != "main" || scope[1] != "written" {
		t.Fatalf("pause scope = %v, want the step that is waiting", entry(paused, "scope"))
	}
	finished := ""
	for _, record := range events {
		if entry(record, "event") == "step_complete" {
			finished, _ = entry(record, "step").(string)
		}
	}
	if finished != "first" {
		t.Fatalf("last finished step = %q, want the step before the pause", finished)
	}
}

// readTraceRecords reads a trace as the whole events it holds.
func readTraceRecords(t *testing.T, path string) []*Record {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	var records []*Record
	for _, line := range strings.Split(strings.TrimSuffix(string(raw), "\n"), "\n") {
		value, problem := parseStrictJSON(line)
		if problem != "" {
			t.Fatalf("trace line %q is not a whole event: %s", line, problem)
		}
		record, ok := value.(*Record)
		if !ok {
			t.Fatalf("trace line %q is not an event", line)
		}
		records = append(records, record)
	}
	return records
}

// A run writes its trace as its steps finish, so a run paused for an approval
// or killed mid-way leaves the steps it did finish, whole.
func TestATraceIsWrittenAsStepsFinish(t *testing.T) {
	path := filepath.Join(t.TempDir(), "trace.jsonl")
	trace := openTrace(path)
	defer trace.close()
	events := []Value{event("run_start", "workflow", "main")}
	r := &run{trace: trace, events: &events}
	r.flushTrace()
	events = append(events, event("step_start", "step", "one"))
	events = append(events, event("step_complete", "step", "one"))
	r.flushTrace()

	raw, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSuffix(string(raw), "\n"), "\n")
	if len(lines) != 3 {
		t.Fatalf("trace has %d lines, want the three written so far", len(lines))
	}
	for _, line := range lines {
		if _, problem := parseStrictJSON(line); problem != "" {
			t.Fatalf("trace line %q is not a whole event: %s", line, problem)
		}
	}

	// A run begun again writes its trace again, not a second run after the
	// first.
	trace.restart()
	if raw, err = os.ReadFile(path); err != nil || len(raw) != 0 {
		t.Fatalf("trace after restart = %q, %v; want it empty", raw, err)
	}
	r.flushTrace()
	if raw, err = os.ReadFile(path); err != nil || strings.Count(string(raw), "\n") != 3 {
		t.Fatalf("trace written again = %q, %v; want the run's events once", raw, err)
	}
}
