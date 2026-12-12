package main

import (
	"math/big"
	"testing"
)

func growN(i int64) Value { return big.NewInt(i) }

func last(t *testing.T, xs []Value) int64 {
	t.Helper()
	return xs[len(xs)-1].(*big.Int).Int64()
}

// Appending in a loop must not copy the whole list each time, and a list
// must never see items that another list made from it added.
func TestGrowSharesRoomButNeverItems(t *testing.T) {
	xs := []Value{}
	for i := int64(0); i < 5; i++ {
		xs = grow(xs, []Value{growN(i)})
	}
	ys := grow(xs, []Value{growN(100)})
	zs := grow(xs, []Value{growN(200)})
	if last(t, ys) != 100 || last(t, zs) != 200 || len(xs) != 5 || last(t, xs) != 4 {
		t.Fatalf("lists changed each other: xs %v ys %v zs %v", xs, ys, zs)
	}
	ws := grow(xs, []Value{growN(7), growN(8)})
	if last(t, ws) != 8 || last(t, ys) != 100 || last(t, zs) != 200 {
		t.Fatalf("concat clobbered: ws %v ys %v zs %v", ws, ys, zs)
	}
	// A list taken from the front shares the room too; it must copy.
	front := xs[:3]
	fs := grow(front, []Value{growN(9)})
	if last(t, fs) != 9 || xs[3].(*big.Int).Int64() != 3 {
		t.Fatalf("take then append changed the first list: xs %v fs %v", xs, fs)
	}
	for _, list := range [][]Value{xs, ys, zs, ws, fs} {
		for _, item := range list {
			if item == unclaimed {
				t.Fatalf("an unclaimed slot showed in a list: %v", list)
			}
		}
	}
}

func TestGrowIsAmortised(t *testing.T) {
	xs := []Value{}
	copies := 0
	for i := int64(0); i < 100000; i++ {
		before := cap(xs)
		xs = grow(xs, []Value{growN(i)})
		if cap(xs) != before {
			copies++
		}
	}
	if len(xs) != 100000 || copies > 40 {
		t.Fatalf("len %d, copied %d times", len(xs), copies)
	}
}

func TestListMethodsAppendAndConcat(t *testing.T) {
	xs := listMethods["append"].apply([]Value{growN(1)}, []Value{growN(2)}).([]Value)
	both := listMethods["concat"].apply(xs, []Value{[]Value{growN(3), growN(4)}}).([]Value)
	if len(both) != 4 || last(t, both) != 4 || len(xs) != 2 {
		t.Fatalf("append/concat: %v %v", xs, both)
	}
}
