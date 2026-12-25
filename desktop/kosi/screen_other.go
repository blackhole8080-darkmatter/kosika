//go:build !windows

package kosi

// screenRoom: elsewhere the desktop itself keeps a window on the screen.
func screenRoom() (w, h int, ok bool) { return 0, 0, false }

// lessMotion: only Windows is asked for its setting.
func lessMotion() bool { return false }

// inFront is left to the window's own focus events here.
func inFront() bool { return true }
