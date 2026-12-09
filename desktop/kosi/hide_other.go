//go:build !windows

package kosi

import "os/exec"

func hideWindow(cmd *exec.Cmd) {}
