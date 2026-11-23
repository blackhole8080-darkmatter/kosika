package main

// A set is a list of its elements, once each, in the one order both engines
// write them: false before true, numbers by value, text by its characters.
// Keeping the value a list is what lets a set print, compare and serialize
// exactly as the reference engine's list does, with no separate value kind.

import (
	"math/big"
	"sort"
)

// setRank orders the kinds a set may hold. The checker keeps a set to Text,
// Number or Bool; this covers what it cannot see.
func setRank(v Value) int {
	switch v.(type) {
	case bool:
		return 0
	case *big.Int, float64:
		return 1
	case string:
		return 2
	}
	return 3
}

func compareSetValues(a, b Value) int {
	left, right := setRank(a), setRank(b)
	if left != right {
		if left < right {
			return -1
		}
		return 1
	}
	switch left {
	case 0:
		if a.(bool) == b.(bool) {
			return 0
		}
		if b.(bool) {
			return -1
		}
		return 1
	case 1:
		return compareNumbers(a, b)
	case 2:
		return compareText(a.(string), b.(string))
	}
	return 0
}

// setHas answers membership whatever order the value arrived in.
//
// A set built here is kept in one order, and one that arrives in a model's
// answer or a workflow input is made one as it enters (conform), so a binary
// search finds what is there in O(log n). A value from anywhere else — a
// tool's answer, a stored lesson — was only checked as an array, and its
// order is whatever the source said: a miss in that order is not proof of
// absence, and only then does this fall back to looking at every element.
func setHas(items []Value, item Value) bool {
	at := sort.Search(len(items), func(i int) bool {
		return compareSetValues(items[i], item) >= 0
	})
	if at < len(items) && compareSetValues(items[at], item) == 0 {
		return true
	}
	return containsValue(items, item)
}

// setValue is a set's value: its elements once each, in their one order.
func setValue(items []Value) Value {
	kept := []Value{}
	for _, item := range items {
		if !containsValue(kept, item) {
			kept = append(kept, item)
		}
	}
	if len(kept) > maxArrayLength {
		runFail("set would exceed " + formatNumber(bigInt(maxArrayLength)) + " elements")
	}
	sort.SliceStable(kept, func(i, j int) bool {
		return compareSetValues(kept[i], kept[j]) < 0
	})
	return kept
}
