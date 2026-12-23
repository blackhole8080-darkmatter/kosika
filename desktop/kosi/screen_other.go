//go:build !windows

package kosi

// screenRoom: elsewhere the desktop itself keeps a window on the screen.
func screenRoom() (w, h int, ok bool) { return 0, 0, false }
