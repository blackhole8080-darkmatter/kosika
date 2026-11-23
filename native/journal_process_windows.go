package main

import "os"

// processAlive says whether a lock's process id still names a running
// process. Opening it is the question: Windows fails the open for an id
// that no process has.
func processAlive(pid int) bool {
	if pid <= 0 {
		return false
	}
	process, err := os.FindProcess(pid)
	if err != nil {
		return false
	}
	process.Release()
	return true
}
