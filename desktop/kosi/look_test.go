package kosi

import "testing"

// Gold is the default look; the switch is kept for next time.
func TestLookSwitchIsKept(t *testing.T) {
	t.Setenv("KOSIKA_STUDIO_DATA", t.TempDir())
	defer useLook("gold")
	if savedLook() != "gold" {
		t.Fatalf("default look: %q", savedLook())
	}
	saveLook("white")
	useLook(savedLook())
	if golden || gold != whiteLook.gold || byLook(white, amber) != white {
		t.Fatalf("white-line look not in use")
	}
	saveLook("gold")
	useLook(savedLook())
	if !golden || gold != goldLook.gold || byLook(white, amber) != amber {
		t.Fatalf("gold look not in use")
	}
}
