package kosi

// Kosi's look: Kosika's white-line style. A white-line orb on near-black,
// quiet dark panels with a hairline edge, one typeface (Figtree) in a fixed
// scale, and a thin status bar that shows only what was really checked.
// Colour only where it means something: amber where Kosi waits for your yes,
// green for passed, red for failed or off, always with a word beside it. Gold
// is Kosi itself and says nothing.

import (
	_ "embed"
	"image"
	"image/color"
	"math"
	"os"
	"path/filepath"
	"strings"
	"time"

	"gioui.org/f32"
	"gioui.org/font"
	"gioui.org/font/gofont"
	"gioui.org/font/opentype"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
)

//go:embed fonts/Figtree.ttf
var figtreeTTF []byte

// Kosi has two looks, switched by the "Look" button in the status bar and
// kept in look.txt beside the window's data. Gold (the default): a warm
// sun of molten gold (sun.go), frosted panels with a golden edge, a warm sky. White-line:
// Kosika's white-line orb, with gold only while Kosi thinks. Green and red mean passed and failed in both.
type look struct {
	name                                                 string
	gold, goldPale, goldDeep, glassFill, cardFill, muted color.NRGBA
}

var (
	goldLook = look{"gold",
		color.NRGBA{R: 255, G: 192, B: 72, A: 255},  // Kosi
		color.NRGBA{R: 255, G: 226, B: 160, A: 255}, // the orb's lines at rest
		color.NRGBA{R: 196, G: 128, B: 32, A: 255},  // shadows, pressed
		color.NRGBA{R: 20, G: 18, B: 15, A: 214},    // frosted panels
		color.NRGBA{R: 255, G: 240, B: 210, A: 9},   // a row inside a panel
		color.NRGBA{R: 240, G: 236, B: 226, A: 140}, // secondary text
	}
	whiteLook = look{"white",
		color.NRGBA{R: 236, G: 237, B: 242, A: 255}, // Kosi's lines and marks
		color.NRGBA{R: 248, G: 248, B: 252, A: 255}, // the orb's lines at rest
		color.NRGBA{R: 120, G: 122, B: 132, A: 255}, // shadows, pressed
		color.NRGBA{R: 11, G: 11, B: 13, A: 228},    // quiet panels
		color.NRGBA{R: 255, G: 255, B: 255, A: 7},   // a row inside a panel
		color.NRGBA{R: 232, G: 233, B: 238, A: 130}, // secondary text
	}
)

// The palette now in use; useLook sets it.
var (
	golden                                               = true
	gold, goldPale, goldDeep, glassFill, cardFill, muted color.NRGBA
	panelFill                                            color.NRGBA // the side panel
)

func init() { useLook("gold") }

// useLook switches the palette: "white" for white-line, "nexus" for Nexus,
// anything else gold.
func useLook(name string) {
	l := goldLook
	white, amber, flame, ink = kosiWhite, kosiAmber, kosiFlame, kosiInk
	panelFill = color.NRGBA{R: 13, G: 12, B: 11, A: 250}
	switch name {
	case "white":
		l = whiteLook
	case "nexus":
		l = nexusLook
		white = color.NRGBA{R: 226, G: 246, B: 255, A: 255}
		amber = color.NRGBA{R: 255, G: 156, B: 84, A: 255}
		flame = amber
		ink = color.NRGBA{R: 2, G: 8, B: 14, A: 255}
		panelFill = color.NRGBA{R: 4, G: 14, B: 22, A: 255}
	}
	golden = l.name == "gold"
	gold, goldPale, goldDeep, glassFill, cardFill, muted = l.gold, l.goldPale, l.goldDeep, l.glassFill, l.cardFill, l.muted
}

// byLook is gold's colour in the gold look, white's in the white-line one.
func byLook(white, gold color.NRGBA) color.NRGBA {
	if golden {
		return gold
	}
	return white
}

// corner is how round a corner is: as asked for Kosi, nearly square for Nexus.
func (w *Window) corner(r int) int {
	if w.nx.on {
		return min(r, 2)
	}
	return r
}

func lookFile() string { return filepath.Join(dataDir(), "look.txt") }

// savedLook reads the look chosen last; gold when none was.
func savedLook() string {
	b, err := os.ReadFile(lookFile())
	if err != nil {
		return "gold"
	}
	return strings.TrimSpace(string(b))
}

func saveLook(name string) {
	_ = os.MkdirAll(dataDir(), 0o755)
	_ = os.WriteFile(lookFile(), []byte(name+"\n"), 0o644)
}

// Type scale, in sp: one face, five sizes.
const (
	typeLabel   = 10.5 // small caps labels: KOSI OPENED, PLAN
	typeSmall   = 12
	typeBody    = 14
	typeTitle   = 22
	typeDisplay = 34
)

// fonts is Figtree first, then the Go fonts as a fallback for any letter
// Figtree lacks.
func fonts() []font.FontFace {
	faces := []font.FontFace{}
	if f, err := opentype.ParseCollection(figtreeTTF); err == nil {
		for i := range f {
			f[i].Font.Typeface = "Figtree"
		}
		faces = append(faces, f...)
	}
	faces = append(faces, nexusFonts()...)
	return append(faces, gofont.Collection()...)
}

// paintBackdrop lights the dark stage from behind Kosi: one faint cool
// pool of light at rest (a dithered picture, so it has no rings), and an
// golden one that rises only while Kosi thinks.
func paintBackdrop(gtx layout.Context, W, H, cx, cy, think float64) {
	// the whole window, not only W by H: a rounded size left a white strip
	paint.Fill(gtx.Ops, ink)
	reach := math.Min(W, H) * (0.75 + 0.1*think)
	if golden {
		// gold: one warm pool, always lit
		pool(gtx, warmPool(), cx, cy, reach)
		return
	}
	pool(gtx, coolPool(), cx, cy, reach)
	if think > 0.02 {
		// the thinking light: the same pool in gold, faded in with think
		defer paint.PushOpacity(gtx.Ops, float32(math.Min(1, think))).Pop()
		pool(gtx, warmPool(), cx, cy, reach)
	}
}

func pool(gtx layout.Context, img *image.NRGBA, cx, cy, reach float64) {
	defer op.Offset(image.Pt(int(cx-reach), int(cy-reach))).Push(gtx.Ops).Pop()
	s := float32(2*reach) / float32(img.Bounds().Dx())
	defer op.Affine(f32.Affine2D{}.Scale(f32.Point{}, f32.Pt(s, s))).Push(gtx.Ops).Pop()
	defer clip.Rect(img.Bounds()).Push(gtx.Ops).Pop()
	paint.NewImageOp(img).Add(gtx.Ops)
	paint.PaintOp{}.Add(gtx.Ops)
}

var coolImg *image.NRGBA

// coolPool is warmPool's quiet twin: a faint white-blue glow for Kosi at rest.
func coolPool() *image.NRGBA {
	if coolImg == nil {
		coolImg = glowPicture(color.NRGBA{R: 200, G: 210, B: 235}, 12)
	}
	return coolImg
}

var poolImg *image.NRGBA

// warmPool is a 256x256 golden glow fading to nothing at its edge, with a
// little noise so 8-bit colour shows no bands.
func warmPool() *image.NRGBA {
	if poolImg == nil {
		poolImg = glowPicture(color.NRGBA{R: 255, G: 178, B: 60}, 46)
	}
	return poolImg
}

// glowPicture is a 256x256 glow of one colour, strongest (alpha peak) in
// the middle and gone at the edge.
func glowPicture(c color.NRGBA, peak float64) *image.NRGBA {
	const n = 256
	img := image.NewNRGBA(image.Rect(0, 0, n, n))
	seed := uint32(7)
	for y := 0; y < n; y++ {
		for x := 0; x < n; x++ {
			dx, dy := (float64(x)+0.5)/n*2-1, (float64(y)+0.5)/n*2-1
			d := math.Sqrt(dx*dx + dy*dy)
			v := math.Max(0, 1-d)
			v = v * v * (3 - 2*v) // smooth fall-off
			seed = seed*1664525 + 1013904223
			noise := float64(seed>>24)/255 - 0.5
			a := math.Max(0, math.Min(255, v*peak+noise))
			img.SetNRGBA(x, y, color.NRGBA{R: c.R, G: c.G, B: c.B, A: uint8(a)})
		}
	}
	return img
}

// glass draws a quiet panel: a dark translucent fill and a hairline edge.
func glass(gtx layout.Context, r image.Rectangle, radius int, edge float64) {
	paint.FillShape(gtx.Ops, glassFill, clip.UniformRRect(r, radius).Op(gtx.Ops))
	paint.FillShape(gtx.Ops, fade(gold, edge), clip.Stroke{Path: clip.UniformRRect(r, radius).Path(gtx.Ops), Width: float32(gtx.Dp(1))}.Op())
}

// glow draws a soft halo around a rounded rectangle.
func glow(gtx layout.Context, r image.Rectangle, radius int, strength float64) {
	for i := 1; i <= 4; i++ {
		g := r.Inset(-gtx.Dp(2) * i)
		c := gold
		c.A = uint8(18 * strength / float64(i))
		paint.FillShape(gtx.Ops, c, clip.Stroke{Path: clip.UniformRRect(g, radius+gtx.Dp(2)*i).Path(gtx.Ops), Width: float32(gtx.Dp(2))}.Op())
	}
}

// greeting is said by the hour on this computer's clock.
func greeting(now time.Time) string {
	switch h := now.Hour(); {
	case h < 5:
		return "Working late."
	case h < 12:
		return "Good morning."
	case h < 18:
		return "Good afternoon."
	default:
		return "Good evening."
	}
}

// health is what the status bar shows, each one checked, never assumed:
// Studio answered our last call; Ollama and Kosika's model router answered
// Studio's GET /api/health. Unknown until the first check.
type health struct {
	checked bool
	studio  bool
	ollama  bool
	router  bool
	models  int
	mind    *mindState // Nexus's own mind; nil when Studio cannot say
	chat    string     // where Kosi's chat goes: "laptop" or "cloud"; empty when an older Studio does not say
	at      time.Time
}

// statusPill draws one status: a dot (gold when on, hollow when off, faint
// when not checked yet) and its name. It returns its width.
func (w *Window) statusPill(gtx layout.Context, x, y int, name string, on, checked bool, dp func(float64) int) int {
	width := dp(26) + int(float64(len(name))*6.4*float64(dp(1)))
	h := dp(22)
	r := image.Rect(x, y, x+width, y+h)
	_ = r // no pill: a dot and a name, nothing around them
	dx, dy := float64(x+dp(12)), float64(y+h/2)
	switch {
	case !checked:
		dot(gtx.Ops, dx, dy, float64(dp(3)), fade(white, 0.25))
	case on:
		dot(gtx.Ops, dx, dy, float64(dp(6)), fade(green, 0.16))
		dot(gtx.Ops, dx, dy, float64(dp(3.2)), green)
	default:
		ring := image.Rect(int(dx)-dp(3), int(dy)-dp(3), int(dx)+dp(3), int(dy)+dp(3))
		paint.FillShape(gtx.Ops, fade(red, 0.9), clip.Stroke{Path: clip.Ellipse(ring).Path(gtx.Ops), Width: float32(dp(1.2))}.Op())
	}
	w.label(gtx, name, x+dp(20), y+dp(4), width-dp(22), typeSmall-1, fade(white, 0.75), text.Start, 1)
	return width
}

// drawStatus is the bar along the top: Kosi's mark and form on the left,
// what was really checked on the right.
func (w *Window) drawStatus(gtx layout.Context, areaW, doing int, dp func(float64) int) {
	y := dp(14)
	w.label(gtx, "K O S I", dp(22), y+dp(3), dp(80), typeLabel+1, gold, text.Start, 1)
	form := ""
	if w.body != nil {
		if w.shipOn {
			form = "ship"
		} else {
			form = w.body.Shapes[clampIndex(w.to, len(w.body.Shapes))].Name
		}
	}
	if word, c := doingWord(doing); word != "" {
		w.label(gtx, "·  "+word, dp(78), y+dp(3), dp(160), typeLabel+1, c, text.Start, 1)
	} else if form != "" {
		w.label(gtx, "·  "+form, dp(78), y+dp(3), dp(160), typeLabel+1, fade(white, 0.4), text.Start, 1)
	}
	// the look switch: Gold or White-line, kept for next time
	if w.lookBtn.Clicked(gtx) {
		next := "white"
		if !golden {
			next = "gold"
		}
		useLook(next)
		saveLook(next)
	}
	if w.stillBtn.Clicked(gtx) {
		w.sun.still = !w.sun.still
		saveStill(w.sun.still)
	}
	name := "Look: Gold"
	if !golden {
		name = "Look: White-line"
	}
	next := 0 // where the button after these goes
	func() {
		defer op.Offset(image.Pt(dp(200), y-dp(2))).Push(gtx.Ops).Pop()
		d := w.smallButton(gtx, &w.lookBtn, name, gold, 1)
		defer op.Offset(image.Pt(d.Size.X+dp(8), 0)).Push(gtx.Ops).Pop()
		n := w.smallButton(gtx, &w.nx.btn, "Call Nexus", gold, 1)
		next = dp(200) + d.Size.X + dp(8) + n.Size.X + dp(8)
		defer op.Offset(image.Pt(n.Size.X+dp(8), 0)).Push(gtx.Ops).Pop()
		still := "Motion: on"
		if w.sun.still {
			still = "Motion: off"
		}
		next += w.smallButton(gtx, &w.stillBtn, still, gold, 1).Size.X + dp(8)
	}()
	h := w.health
	// what does not fit beside the rest goes a line lower
	line := y
	if h.chat != "" {
		if next+dp(130) > areaW {
			next, line = dp(200), line+dp(30)
		}
		w.chatSwitch(gtx, next, line-dp(2), dp(214), line+dp(26), areaW-dp(236))
		next += dp(130)
	}
	names := []struct {
		name string
		on   bool
	}{{"Studio", h.studio}, {"Ollama", h.ollama}, {"Model router", h.router}}
	x := areaW - dp(22)
	// the dot's word, where there is room for it beside the buttons
	if h.checked {
		need := next + dp(8)
		for _, n := range names {
			need += dp(34) + int(float64(len(n.name)+5)*6.4*float64(dp(1)))
		}
		for i := range names {
			if need > x {
				break
			}
			if names[i].on {
				names[i].name += ": on"
			} else {
				names[i].name += ": off"
			}
		}
	}
	left := x
	for _, n := range names {
		left -= dp(34) + int(float64(len(n.name))*6.4*float64(dp(1)))
	}
	if left < next {
		line += dp(30)
	}
	for i := len(names) - 1; i >= 0; i-- {
		width := dp(26) + int(float64(len(names[i].name))*6.4*float64(dp(1)))
		x -= width
		w.statusPill(gtx, x, line, names[i].name, names[i].on, h.checked, dp)
		x -= dp(8)
	}
}

// chatSwitch is the button that says where the chat goes and changes it, at
// (x, y), and what it last did, at (sx, sy).
func (w *Window) chatSwitch(gtx layout.Context, x, y, sx, sy, width int) {
	if w.health.chat == "" { // an older Studio does not say
		return
	}
	if w.chatBtn.Clicked(gtx) {
		w.switchChat()
	}
	name, col := "Chat: this laptop", gold
	if w.health.chat == "cloud" {
		name, col = "Chat: cloud", amber
	}
	off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
	w.smallButton(gtx, &w.chatBtn, name, col, 1)
	off.Pop()
	if w.chatSaid != "" {
		w.label(gtx, w.chatSaid, sx, sy, width, typeSmall-1, fade(white, 0.75), text.Start, 2)
	}
}
