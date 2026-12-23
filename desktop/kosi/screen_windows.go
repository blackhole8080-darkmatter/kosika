package kosi

import (
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	user32         = windows.NewLazySystemDLL("user32.dll")
	parametersInfo = user32.NewProc("SystemParametersInfoW")
	dpiForSystem   = user32.NewProc("GetDpiForSystem")
	foreground     = user32.NewProc("GetForegroundWindow")
	windowProcess  = user32.NewProc("GetWindowThreadProcessId")
)

// screenRoom is the free part of the main screen, without the taskbar, in dp.
func screenRoom() (int, int, bool) {
	const workArea = 0x0030 // SPI_GETWORKAREA
	var r windows.Rect
	if ok, _, _ := parametersInfo.Call(workArea, 0, uintptr(unsafe.Pointer(&r)), 0); ok == 0 || r.Right <= r.Left || r.Bottom <= r.Top {
		return 0, 0, false
	}
	dpi := 96
	if dpiForSystem.Find() == nil { // Windows 10 and later
		if d, _, _ := dpiForSystem.Call(); d > 0 {
			dpi = int(d)
		}
	}
	return int(r.Right-r.Left) * 96 / dpi, int(r.Bottom-r.Top) * 96 / dpi, true
}

// inFront says whether the window being used is one of this program's. The
// focus events alone once left Kosi drawing at full speed behind another
// window.
func inFront() bool {
	win, _, _ := foreground.Call()
	if win == 0 {
		return false
	}
	var pid uint32
	windowProcess.Call(win, uintptr(unsafe.Pointer(&pid)))
	return pid == windows.GetCurrentProcessId()
}
