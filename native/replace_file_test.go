package main

import (
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

// Many writers of one file: none fails, the file is one of theirs, whole, and
// nothing unfinished is left behind.
func TestReplaceFileByManyAtOnce(t *testing.T) {
	folder := t.TempDir()
	path := filepath.Join(folder, "run_trace.jsonl")
	var writers sync.WaitGroup
	for i := range 40 {
		writers.Add(1)
		go func() {
			defer writers.Done()
			if err := replaceFileWith(path, []byte(strings.Repeat(string(rune('A'+i)), 100_000)), 0o644); err != nil {
				t.Error(err)
			}
		}()
	}
	writers.Wait()
	kept, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(kept) != 100_000 || strings.Trim(string(kept), string(kept[:1])) != "" {
		t.Fatal("the file kept is a mix of several writers")
	}
	if left, _ := os.ReadDir(folder); len(left) != 1 {
		t.Fatalf("unfinished files were left behind: %v", left)
	}
}
