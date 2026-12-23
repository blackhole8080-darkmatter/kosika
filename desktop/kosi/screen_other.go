//go:build !windows

package kosi

// screenRoom is not known here; the desktop fits the window itself.
func screenRoom() (int, int, bool) { return 0, 0, false }

// inFront is left to the window's own focus events here.
func inFront() bool { return true }
