package kosi

import (
	"syscall"
	"unsafe"
)

// screenRoom is the main screen without its taskbar, in dp; ok is false when
// Windows does not say.
func screenRoom() (w, h int, ok bool) {
	const getWorkArea = 0x0030
	user32 := syscall.NewLazyDLL("user32.dll")
	var r struct{ left, top, right, bottom int32 }
	done, _, _ := user32.NewProc("SystemParametersInfoW").Call(getWorkArea, 0, uintptr(unsafe.Pointer(&r)), 0)
	if done == 0 {
		return 0, 0, false
	}
	dpi := uintptr(96)
	if p := user32.NewProc("GetDpiForSystem"); p.Find() == nil {
		if got, _, _ := p.Call(); got > 0 {
			dpi = got
		}
	}
	return int(r.right-r.left) * 96 / int(dpi), int(r.bottom-r.top) * 96 / int(dpi), true
}

// lessMotion says whether Windows is set to show no animations (Settings,
// Accessibility, Visual effects).
func lessMotion() bool {
	const getClientAreaAnimation = 0x1042
	on := int32(1)
	done, _, _ := windowsUser.NewProc("SystemParametersInfoW").Call(getClientAreaAnimation, 0, uintptr(unsafe.Pointer(&on)), 0)
	return done != 0 && on == 0
}

var (
	windowsUser   = syscall.NewLazyDLL("user32.dll")
	foreground    = windowsUser.NewProc("GetForegroundWindow")
	windowProcess = windowsUser.NewProc("GetWindowThreadProcessId")
)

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
	return int(pid) == syscall.Getpid()
}
