//go:build !windows

package place

import (
	"errors"
	"testing"
)

var errHeld = errors.New("held")

// hold makes FOLDER impossible to move, as an open file in it does on Windows.
func hold(t *testing.T, folder string) func() {
	t.Helper()
	was := move
	move = func(from, to string) error {
		if from == folder {
			return errHeld
		}
		return was(from, to)
	}
	return func() { move = was }
}
