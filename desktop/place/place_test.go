package place

import (
	"os"
	"path/filepath"
	"testing"
)

func write(t *testing.T, path, text string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
}

func read(t *testing.T, path string) string {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return string(data)
}

func TestSwapReplacesOnlyWhatIsNew(t *testing.T) {
	root := t.TempDir()
	dir, fresh := filepath.Join(root, "dir"), filepath.Join(root, "fresh")
	write(t, filepath.Join(dir, "app", "code"), "old")
	write(t, filepath.Join(dir, "app", "gone in the new one"), "old")
	write(t, filepath.Join(dir, "mine"), "kept")
	write(t, filepath.Join(fresh, "app", "code"), "new")
	write(t, filepath.Join(fresh, "engine"), "new")
	if err := Swap(fresh, dir); err != nil {
		t.Fatal(err)
	}
	if got := read(t, filepath.Join(dir, "app", "code")); got != "new" {
		t.Errorf("app/code = %q", got)
	}
	if got := read(t, filepath.Join(dir, "mine")); got != "kept" {
		t.Errorf("mine = %q", got)
	}
	for _, gone := range []string{filepath.Join("app", "gone in the new one"), "app" + before} {
		if _, err := os.Stat(filepath.Join(dir, gone)); err == nil {
			t.Errorf("%s is still there", gone)
		}
	}
}

func TestSwapPutsEverythingBackWhenOnePartCannotMove(t *testing.T) {
	Tries = 1
	root := t.TempDir()
	dir, fresh := filepath.Join(root, "dir"), filepath.Join(root, "fresh")
	write(t, filepath.Join(dir, "app", "code"), "old")
	write(t, filepath.Join(dir, "runtime", "python"), "old")
	write(t, filepath.Join(fresh, "app", "code"), "new")
	write(t, filepath.Join(fresh, "engine"), "new")
	write(t, filepath.Join(fresh, "runtime", "python"), "new")
	// app and engine go in first; then the runtime is held.
	defer hold(t, filepath.Join(dir, "runtime"))()
	if err := Swap(fresh, dir); err == nil {
		t.Fatal("a held folder was replaced")
	}
	for _, path := range []string{filepath.Join("app", "code"), filepath.Join("runtime", "python")} {
		if got := read(t, filepath.Join(dir, path)); got != "old" {
			t.Errorf("%s = %q after a failed install", path, got)
		}
	}
	if _, err := os.Stat(filepath.Join(dir, "engine")); err == nil {
		t.Error("the new engine stayed after a failed install")
	}
}
