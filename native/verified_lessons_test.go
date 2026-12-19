package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const verifiedStudySource = `record Ask { expected: Number }
record Said { total: Number }
model writer { input: Ask output: Said }
fn accept(said: Said, a: Ask) -> Text {
  if said.total != a.expected { return "The total does not match." }
  return ""
}
workflow study(a: Ask) -> Said {
  audit = use_model writer(expected: a.expected) verify accept(audit, a) retry 1 learn otherwise {total: -1}
}
`

func writeVerifiedTestFile(t *testing.T, path, content string) {
	t.Helper()
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
}

func runVerifiedLesson(t *testing.T, folder, memory, name, fixture string) string {
	t.Helper()
	source := filepath.Join(folder, "lesson.kos")
	input := filepath.Join(folder, "ask.json")
	trace := filepath.Join(folder, name+".jsonl")
	writeVerifiedTestFile(t, source, verifiedStudySource)
	writeVerifiedTestFile(t, input, `{"a":{"expected":7}}`)
	args := []string{source, "--workflow", "study", "--input", input, "--memory", memory, "--trace", trace}
	if fixture != "" {
		path := filepath.Join(folder, "fixture.json")
		writeVerifiedTestFile(t, path, fixture)
		args = append(args, "--model-fixture", path)
	}
	if status := runCommand(args); status != 0 {
		t.Fatalf("run %s exited %d", name, status)
	}
	data, err := os.ReadFile(trace)
	if err != nil {
		t.Fatal(err)
	}
	return string(data)
}

func TestVerifiedLessonsKeepOnlyAcceptedAndRecallOffline(t *testing.T) {
	folder := t.TempDir()
	memory := filepath.Join(folder, "project-a")
	cold := runVerifiedLesson(t, folder, memory, "cold", `{"writer":[{"total":6},{"total":7}]}`)
	if !strings.Contains(cold, `"rejected"`) || !strings.Contains(cold, `"verified"`) {
		t.Fatal("cold run must refuse the bad answer and verify the next one")
	}
	warm := runVerifiedLesson(t, folder, memory, "warm", "")
	if !strings.Contains(warm, `"learned": {"how": "same"`) || !strings.Contains(warm, `"result": {"total": 7}`) {
		t.Fatal("expected verified answer from the saved lesson with no provider")
	}
	other := runVerifiedLesson(t, folder, filepath.Join(folder, "project-b"), "other", "")
	if strings.Contains(other, `"learned"`) || !strings.Contains(other, `"result": {"total": -1}`) {
		t.Fatal("an empty project must use the fallback, not copy another project's lesson")
	}
	if status := replayCommand(filepath.Join(folder, "warm.jsonl")); status != 0 {
		t.Fatalf("warm trace replay exited %d", status)
	}
}

func TestVerifiedLessonsRecheckTheStoredAnswer(t *testing.T) {
	folder := t.TempDir()
	memory := filepath.Join(folder, "project-a")
	runVerifiedLesson(t, folder, memory, "cold", `{"writer":[{"total":7}]}`)
	paths, err := filepath.Glob(filepath.Join(memory, "lessons", "*.json"))
	if err != nil || len(paths) != 1 {
		t.Fatalf("want one saved answer book, got %v (%v)", paths, err)
	}
	data, err := os.ReadFile(paths[0])
	if err != nil {
		t.Fatal(err)
	}
	var book []map[string]any
	if err := json.Unmarshal(data, &book); err != nil || len(book) != 1 {
		t.Fatalf("want one saved answer, got %s (%v)", data, err)
	}
	// Change only the structured answer, leaving the exact request intact.
	book[0]["answer"] = map[string]int{"total": 6}
	bad, err := json.Marshal(book)
	if err != nil {
		t.Fatal(err)
	}
	writeVerifiedTestFile(t, paths[0], string(bad))
	warm := runVerifiedLesson(t, folder, memory, "refused", "")
	if strings.Contains(warm, `"learned"`) || !strings.Contains(warm, `"result": {"total": -1}`) {
		t.Fatal("a schema-valid but incorrect lesson must fail re-verification")
	}
	book[0]["answer"] = map[string]string{"total": "7"}
	badShape, err := json.Marshal(book)
	if err != nil {
		t.Fatal(err)
	}
	writeVerifiedTestFile(t, paths[0], string(badShape))
	badShapeTrace := runVerifiedLesson(t, folder, memory, "bad-shape", "")
	if strings.Contains(badShapeTrace, `"learned"`) || !strings.Contains(badShapeTrace, `"result": {"total": -1}`) {
		t.Fatal("an answer that fails the output schema must not be served")
	}
	refreshed := runVerifiedLesson(t, folder, memory, "refreshed", `{"writer":[{"total":7}]}`)
	if strings.Contains(refreshed, `"learned"`) || !strings.Contains(refreshed, `"result": {"total": 7}`) {
		t.Fatal("a rejected lesson must ask the provider when one is configured")
	}
	warm = runVerifiedLesson(t, folder, memory, "warm", "")
	if !strings.Contains(warm, `"learned": {"how": "same"`) || !strings.Contains(warm, `"result": {"total": 7}`) {
		t.Fatal("the checked replacement must be available offline")
	}
}

func TestVerifiedLessonsDoNotKeepExhaustedRetries(t *testing.T) {
	folder := t.TempDir()
	memory := filepath.Join(folder, "project-a")
	trace := runVerifiedLesson(t, folder, memory, "bad", `{"writer":[{"total":5},{"total":6}]}`)
	files, err := filepath.Glob(filepath.Join(memory, "lessons", "*.json"))
	if err != nil || len(files) != 0 || !strings.Contains(trace, `"result": {"total": -1}`) {
		t.Fatalf("two rejected answers must run fallback and keep nothing: %v (%v)", files, err)
	}
}
