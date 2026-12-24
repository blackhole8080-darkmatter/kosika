package kosi

import (
	"os"
	"testing"
)

// The tests open the window's parts, which keep bodies and settings on disk.
// They get a folder of their own, never the one of an installed Kosika Studio.
func TestMain(m *testing.M) {
	dir, err := os.MkdirTemp("", "kosi tests ")
	if err != nil {
		panic(err)
	}
	os.Setenv("KOSIKA_STUDIO_DATA", dir)
	code := m.Run()
	os.RemoveAll(dir)
	os.Exit(code)
}
