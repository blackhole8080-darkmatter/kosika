package main

import "testing"

// A set from a model-filled record field or a workflow input is only checked
// as an array, so its elements may not be in the canonical order a set built
// here keeps. Membership must still be right.
func TestSetMembershipIgnoresTheOrderAValueArrivedIn(t *testing.T) {
	arrived := []Value{"gamma", "alpha", "beta", "alpha"}
	for _, present := range []string{"gamma", "alpha", "beta"} {
		if !setHas(arrived, present) {
			t.Fatalf("setHas(%v, %q) = false, want true", arrived, present)
		}
	}
	if setHas(arrived, "omega") {
		t.Fatalf("setHas(%v, %q) = true, want false", arrived, "omega")
	}
}

func TestSetMembershipStillFindsNumbersOutOfOrder(t *testing.T) {
	arrived := []Value{bigInt(10), bigInt(2), bigInt(1)}
	for _, present := range []Value{bigInt(1), bigInt(2), bigInt(10)} {
		if !setHas(arrived, present) {
			t.Fatalf("setHas(%v, %v) = false, want true", arrived, present)
		}
	}
	if setHas(arrived, bigInt(3)) {
		t.Fatalf("setHas(%v, 3) = true, want false", arrived)
	}
}
