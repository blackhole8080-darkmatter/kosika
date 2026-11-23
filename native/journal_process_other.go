//go:build !windows && !wasm

package main

import (
	"errors"
	"syscall"
)

// processAlive says whether a lock's process id still names a running
// process, so a lock is only taken from one that is gone. A process of
// another user is alive even though the signal is refused.
func processAlive(pid int) bool {
	if pid <= 0 {
		return false
	}
	err := syscall.Kill(pid, 0)
	return err == nil || errors.Is(err, syscall.EPERM)
}
