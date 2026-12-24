//go:build !linux && !windows

package kosi

func readCPU() (cpuTimes, bool) { return cpuTimes{}, false }

func readComputer() gauges { return gauges{Mem: -1, Battery: -1} }
