//go:build wasm

package main

// processAlive has no second process to ask about in a wasm build, so a
// lock left in its storage belongs to no run that is still running.
func processAlive(pid int) bool { return false }
