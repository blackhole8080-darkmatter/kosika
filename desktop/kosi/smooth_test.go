package kosi

import (
	"image"
	"image/color"
	"math"
	"testing"
	"time"
)

// A long list of steps must not push what the tools said off the card.
func TestStepsLeaveRoomForTheAnswer(t *testing.T) {
	for _, c := range []struct{ n, room, rows, more int }{
		{3, 5, 3, 0}, {5, 5, 5, 0}, {19, 5, 4, 15}, {19, 1, 0, 19}, {19, -2, 0, 19}, {1, 0, 1, 0}, {0, 0, 0, 0},
	} {
		if rows, more := stepRows(c.n, c.room); rows != c.rows || more != c.more {
			t.Errorf("%d steps in %d rows: %d listed and %d counted, want %d and %d", c.n, c.room, rows, more, c.rows, c.more)
		}
	}
}

func TestMotionOffRestsTheWindow(t *testing.T) {
	w := &Window{body: tiny(), ansAt: -9, planAt: -9, askAt: -9, morphBegan: -9}
	if got := w.pace(w.motion()); got != restFrame {
		t.Fatalf("at rest it waits %v", got)
	}
	w.sun.still = true
	if got := w.pace(w.motion()); got != stillFrame {
		t.Fatalf("with motion off it waits %v", got)
	}
	w.asking = true
	if got := w.pace(w.motion()); got != 0 {
		t.Fatalf("with motion off an ask still shows at once, not after %v", got)
	}
}

// A slow computer draws fewer points, and each number of them has its own
// even spread: every part of the ball gets its share.
func TestFewerPointsAreStillSpreadEvenly(t *testing.T) {
	s := kosiSun{body: tinySun(8)}
	b := tiny()
	useLook("gold")
	for level, n := range skinLevels {
		s.level = level
		if !s.ready(b) || len(s.skin) != n {
			t.Fatalf("level %d has %d points, want %d", level, len(s.skin), n)
		}
		// twenty caps of a tenth of the ball each
		for k := 0; k < 20; k++ {
			y := 1 - 2*(float64(k)+0.5)/20
			r, a := math.Sqrt(1-y*y), float64(k)*2.4
			mid, in := vec3{r * math.Cos(a), y, r * math.Sin(a)}, 0
			for i := range s.skin {
				if dot3(s.skin[i].ball, mid) > 0.8 {
					in++
				}
			}
			if share := float64(in) / float64(n); math.Abs(share-0.1) > 0.003 {
				t.Fatalf("level %d: %.4f of the points in a tenth of the ball", level, share)
			}
		}
	}
	s.level = 0
	for i := 0; i < 1000; i++ {
		s.paced(20 * time.Millisecond)
	}
	if s.level != len(skinLevels)-1 {
		t.Fatalf("a slow computer stays at level %d", s.level)
	}
	for i := 0; i < 1000; i++ {
		s.paced(8 * time.Millisecond)
	}
	if s.level != 0 {
		t.Fatalf("a computer that was only busy at first stays at level %d", s.level)
	}
	// a computer with time for the second level alone soon stops trying the first
	changes, was := 0, s.level
	for i := 0; i < 20000; i++ {
		took := 11 * time.Millisecond
		if s.level == 0 {
			took = 16 * time.Millisecond
		}
		s.paced(took)
		if s.level != was {
			changes, was = changes+1, s.level
		}
	}
	if changes > 20 {
		t.Fatalf("the sun changed its points %d times", changes)
	}
}

func TestAStarMovesByLessThanAPixel(t *testing.T) {
	light := func(x float64) (left, right uint8) {
		var f skyField
		f.fit(20, 20)
		f.disc(x, 10.5, 0.8, color.NRGBA{R: 255, G: 255, B: 255, A: 255})
		at := 10*f.sharp.Stride + 9*4
		return f.sharp.Pix[at+3], f.sharp.Pix[at+8+3]
	}
	l0, r0 := light(10.5)
	l1, r1 := light(10.8)
	if l0 != r0 || l1 >= l0 || r1 <= r0 {
		t.Fatalf("beside it: %d and %d, then %d and %d", l0, r0, l1, r1)
	}
}

// A light too faint to see must be clear: a laptop's chip drew it as black.
func TestTheFaintestLightIsClear(t *testing.T) {
	var f sunField
	img := image.NewRGBA(image.Rect(0, 0, 1024, 1))
	light := make([]int32, 1024*sunLights)
	for which := 0; which < sunLights; which++ {
		clear(light)
		for i := 0; i < 1024; i++ {
			light[i*sunLights+which] = int32(i)
		}
		f.tint(img, light, 1)
		for i := 0; i < len(img.Pix); i += 4 {
			p := img.Pix[i : i+4]
			most := max(p[0], p[1], p[2])
			if most > 0 && most < faintest || most == 0 && p[3] > 0 || p[3] > most {
				t.Fatalf("light %d gives %v", i/4, p)
			}
		}
		if last := img.Pix[len(img.Pix)-4:]; max(last[0], last[1], last[2]) < 60 {
			t.Fatalf("a strong light gives only %v", last)
		}
	}
}
