package kosi

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

func readCPU() (cpuTimes, bool) {
	data, err := os.ReadFile("/proc/stat")
	if err != nil {
		return cpuTimes{}, false
	}
	line, _, _ := strings.Cut(string(data), "\n")
	f := strings.Fields(line)
	if len(f) < 6 || f[0] != "cpu" {
		return cpuTimes{}, false
	}
	var t cpuTimes
	for i, s := range f[1:] {
		if i >= 8 { // guest time is already counted in user time
			break
		}
		v, _ := strconv.ParseUint(s, 10, 64)
		t.total += v
		if i == 3 || i == 4 { // idle, and waiting for the disk
			t.idle += v
		}
	}
	return t, true
}

func readComputer() gauges {
	g := gauges{Mem: -1, Battery: -1}
	if data, err := os.ReadFile("/proc/meminfo"); err == nil {
		var all, free float64
		for _, line := range strings.Split(string(data), "\n") {
			_, _ = fmt.Sscanf(line, "MemTotal: %f", &all)
			_, _ = fmt.Sscanf(line, "MemAvailable: %f", &free)
		}
		if all > 0 {
			g.MemAll, g.MemUsed = all/(1<<20), (all-free)/(1<<20)
			g.Mem = (all - free) / all
		}
	}
	found, _ := filepath.Glob("/sys/class/power_supply/BAT*")
	for _, dir := range found {
		data, err := os.ReadFile(filepath.Join(dir, "capacity"))
		if err != nil {
			continue
		}
		if v, err := strconv.ParseFloat(strings.TrimSpace(string(data)), 64); err == nil {
			g.Battery = v / 100
			state, _ := os.ReadFile(filepath.Join(dir, "status"))
			g.Charging = strings.TrimSpace(string(state)) == "Charging"
			break
		}
	}
	return g
}
