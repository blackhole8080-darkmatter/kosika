// Package place puts a freshly unpacked app in place of the installed one:
// all of it, or none of it. An install that fails half way leaves the app
// that was there before still working.
package place

import (
	"fmt"
	"os"
	"path/filepath"
	"time"
)

// before is added to the name of what was installed, while it is replaced.
const before = ".before"

// Tries is how often a rename is tried, half a second apart: a virus scanner
// looking at new files lets go of them a moment later.
var Tries = 20

// move renames one thing; tests stand in for a folder Windows will not move.
var move = os.Rename

// Swap moves everything in FRESH into DIR, replacing what has the same name
// there. When something cannot be moved, everything is put back as it was
// and the error says what was in the way. Other things in DIR are left alone.
func Swap(fresh, dir string) error {
	entries, err := os.ReadDir(fresh)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	type moved struct {
		now, old string
		had      bool
	}
	var done []moved
	undo := func() {
		for i := len(done) - 1; i >= 0; i-- {
			m := done[i]
			_ = os.RemoveAll(m.now)
			if m.had {
				_ = rename(m.old, m.now)
			}
		}
	}
	for _, entry := range entries {
		m := moved{now: filepath.Join(dir, entry.Name())}
		m.old = m.now + before
		if _, err := os.Lstat(m.now); err == nil {
			m.had = true
			// Left from an earlier install that could not clean up.
			if err := os.RemoveAll(m.old); err != nil {
				undo()
				return fmt.Errorf("something is still using %s: %w", m.old, err)
			}
			if err := rename(m.now, m.old); err != nil {
				undo()
				return fmt.Errorf("something is still using %s: %w", m.now, err)
			}
		}
		done = append(done, m)
		if err := rename(filepath.Join(fresh, entry.Name()), m.now); err != nil {
			undo()
			return err
		}
	}
	for _, m := range done {
		if m.had {
			_ = os.RemoveAll(m.old) // what is held open goes next time
		}
	}
	return nil
}

func rename(from, to string) error {
	var err error
	for try := 0; try < Tries; try++ {
		if try > 0 {
			time.Sleep(500 * time.Millisecond)
		}
		if err = move(from, to); err == nil {
			return nil
		}
	}
	return err
}
