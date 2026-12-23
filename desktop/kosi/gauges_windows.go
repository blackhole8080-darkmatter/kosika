package kosi

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	kernel32       = windows.NewLazySystemDLL("kernel32.dll")
	getSystemTimes = kernel32.NewProc("GetSystemTimes")
	memoryStatus   = kernel32.NewProc("GlobalMemoryStatusEx")
	powerStatus    = kernel32.NewProc("GetSystemPowerStatus")
)

func ticks(f windows.Filetime) uint64 { return uint64(f.HighDateTime)<<32 | uint64(f.LowDateTime) }

func readCPU() (cpuTimes, bool) {
	var idle, kernel, user windows.Filetime
	ok, _, _ := getSystemTimes.Call(uintptr(unsafe.Pointer(&idle)), uintptr(unsafe.Pointer(&kernel)), uintptr(unsafe.Pointer(&user)))
	if ok == 0 {
		return cpuTimes{}, false
	}
	return cpuTimes{idle: ticks(idle), total: ticks(kernel) + ticks(user)}, true // kernel time includes idle time
}

// memoryStatusEx is MEMORYSTATUSEX.
type memoryStatusEx struct {
	Length                                   uint32
	Load                                     uint32
	TotalPhys, AvailPhys                     uint64
	TotalPage, AvailPage, TotalVirt, AvailVi uint64
	AvailExtended                            uint64
}

// systemPower is SYSTEM_POWER_STATUS.
type systemPower struct {
	ACLine, Flag, Percent, Saver byte
	Life, FullLife               uint32
}

func readComputer() gauges {
	g := gauges{Mem: -1, Battery: -1}
	var m memoryStatusEx
	m.Length = uint32(unsafe.Sizeof(m))
	if ok, _, _ := memoryStatus.Call(uintptr(unsafe.Pointer(&m))); ok != 0 && m.TotalPhys > 0 {
		used := m.TotalPhys - m.AvailPhys
		g.MemAll, g.MemUsed = float64(m.TotalPhys)/(1<<30), float64(used)/(1<<30)
		g.Mem = float64(used) / float64(m.TotalPhys)
	}
	var p systemPower
	// flag 128: no battery; percent 255: unknown
	if ok, _, _ := powerStatus.Call(uintptr(unsafe.Pointer(&p))); ok != 0 && p.Flag&128 == 0 && p.Percent <= 100 {
		g.Battery, g.Charging = float64(p.Percent)/100, p.ACLine == 1
	}
	return g
}
