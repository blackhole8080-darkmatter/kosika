package kosi

// A program Nexus is asked for, while it is made: the words as the model
// writes them, then Kosika testing them, then what Kosika found wrong, marked
// on its line, and the next try. Everything here is what Studio told
// (kosika/nexus_worker.py); this file decides nothing about a program.

import (
	"fmt"
	"image"
	"image/color"
	"io"
	"math"
	"regexp"
	"strings"
	"time"

	"gioui.org/f32"
	"gioui.org/font"
	"gioui.org/io/clipboard"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/op/clip"
	"gioui.org/op/paint"
	"gioui.org/text"
	"gioui.org/unit"
	"gioui.org/widget"
	"gioui.org/widget/material"
)

// tryTold is one try at a program: writing, testing, then how it ended.
type tryTold struct {
	N      int        `json:"n"`
	Of     int        `json:"of"`
	State  string     `json:"state"` // writing, testing, passed, untested, failed, changed or unfinished
	Text   string     `json:"text"`  // the program, so far
	Faults []tryFault `json:"faults"`
}

// tryFault is one thing Kosika found wrong. Line is 0 when it has none.
type tryFault struct {
	Line    int    `json:"line"`
	Message string `json:"message"`
}

// said is a try in a few words, and the colour of its state.
func (t tryTold) said() (string, color.NRGBA) {
	switch t.State {
	case "writing":
		return "writing", gold
	case "testing":
		return "testing", amber
	case "passed":
		return "tests passed", green
	case "untested":
		return "no tests", amber
	case "changed":
		return "changed a first line", amber
	case "unfinished":
		return "not whole", red
	}
	if len(t.Faults) == 1 {
		return "1 fault", red
	}
	return fmt.Sprintf("%d faults", len(t.Faults)), red
}

// triesFace is what the workbench keeps between frames.
type triesFace struct {
	told  []tryTold
	at    float64 // when the newest one's state began
	typed float64 // how many letters of it are shown; they catch up smoothly
	pick  int     // the try you chose to look at, or 0 for the newest
	btns  [6]widget.Clickable
	copy  widget.Clickable
	done  float64 // when the program was copied
	list  layout.List
	shown string // which try and state the list was last placed for
}

// hear takes one told try in. Called with w.mu held.
func (w *Window) hear(one tryTold) {
	f := &w.nx.tries
	n := len(f.told)
	switch {
	case n > 0 && f.told[n-1].N == one.N:
		if f.told[n-1].State != one.State {
			f.at = w.last
		}
		f.told[n-1] = one
	default:
		f.told, f.at, f.typed = append(f.told, one), w.last, 0
	}
	if one.State != "writing" && one.State != "testing" {
		words, _ := one.said()
		w.nx.note(time.Now(), kindOf(one.State), fmt.Sprintf("Try %d of %d: %s", one.N, one.Of, words))
	}
}

func kindOf(state string) string {
	switch state {
	case "passed":
		return "done"
	case "failed", "unfinished":
		return "bad"
	}
	return "act"
}

// tries is what the workbench shows now: the live ones, or the ones that came
// with the answer. nil when this ask is not about a program.
func (w *Window) tries() []tryTold {
	if !w.nx.on {
		return nil
	}
	if w.ans != nil {
		if w.ans.Mind == nil {
			return nil
		}
		return w.ans.Mind.Tries
	}
	if w.asking {
		return w.nx.tries.told
	}
	return nil
}

// looked is the try to draw: the one you picked, else the newest, but a new
// one leaves the last one's faults up until it has something to show.
func (f *triesFace) looked(all []tryTold) int {
	if f.pick > 0 && f.pick <= len(all) {
		return f.pick - 1
	}
	i := len(all) - 1
	if i > 0 && all[i].State == "writing" && strings.TrimSpace(all[i].Text) == "" {
		i--
	}
	return i
}

// triesSay is Nexus's line while a program is made and once it is.
func triesSay(all []tryTold, over bool) (line, quiet string) {
	last := all[len(all)-1]
	try := fmt.Sprintf("Try %d of %d", last.N, last.Of)
	if !over {
		if last.State == "testing" {
			return "Kosika is testing it.", try
		}
		if len(all) > 1 {
			return "Not right yet. Mending it.", try + ", with what Kosika found"
		}
		return "Writing it.", try + ". Kosika tests it next"
	}
	for _, t := range all {
		if t.State == "passed" {
			return "It works. Kosika ran the tests.", ""
		}
	}
	if last.State == "untested" {
		return "Written, but nothing tests it.", ""
	}
	return "I didn't get this one right.", ""
}

// prose is an answer about a program without the program, which the
// workbench shows itself.
func (m *mindTold) prose() string {
	said, _, _ := strings.Cut(m.Answer, "\n\n")
	return strings.ReplaceAll(said, "\n", " ")
}

// codeRow is one drawn line: a program's own (N > 0) or a fault under it. A
// line too long for the panel goes on in rows marked More.
type codeRow struct {
	N     int
	Text  string
	Fault bool
	More  bool
}

// wrapped breaks rows longer than cols, at a space where there is one. What
// goes on sits a little further in than the line it belongs to.
func wrapped(rows []codeRow, cols int) []codeRow {
	var out []codeRow
	for _, r := range rows {
		line := []rune(r.Text)
		in := len(line) - len([]rune(strings.TrimLeft(r.Text, " ")))
		pad := strings.Repeat(" ", min(in+4, cols/2))
		cols := cols
		if r.Fault {
			pad, cols = "", cols*13/10 // its letters are narrower
		}
		for len(line) > cols {
			cut := cols
			for i := cols; i > cols/2; i-- {
				if line[i] == ' ' {
					cut = i
					break
				}
			}
			out = append(out, codeRow{N: r.N, Text: string(line[:cut]), Fault: r.Fault, More: r.More})
			line, r.More = []rune(pad+strings.TrimLeft(string(line[cut:]), " ")), true
		}
		out = append(out, codeRow{N: r.N, Text: string(line), Fault: r.Fault, More: r.More})
	}
	return out
}

// rowsOf lays a program out with each fault under the line it belongs to, and
// the ones with no line on top.
func rowsOf(text string, faults []tryFault) (rows []codeRow) {
	under := map[int][]string{}
	lines := strings.Split(strings.TrimRight(strings.ReplaceAll(text, "\t", "  "), "\n"), "\n")
	for _, f := range faults {
		n := f.Line
		if n < 0 || n > len(lines) {
			n = 0
		}
		under[n] = append(under[n], oneLine(f.Message))
	}
	add := func(n int) {
		for _, m := range under[n] {
			rows = append(rows, codeRow{N: n, Text: m, Fault: true})
		}
	}
	add(0)
	if strings.TrimSpace(text) == "" {
		return rows
	}
	for i, l := range lines {
		rows = append(rows, codeRow{N: i + 1, Text: l})
		add(i + 1)
	}
	return rows
}

var codeBits = regexp.MustCompile(`"(?:\\.|[^"\\])*"?|//.*|[A-Za-z_]\w*|[^"A-Za-z_/]+|/`)

var codeWords = map[string]bool{"fn": true, "return": true, "let": true, "var": true, "if": true, "else": true, "for": true, "in": true, "where": true, "while": true,
	"test": true, "expect": true, "record": true, "workflow": true, "model": true, "import": true, "and": true, "or": true, "not": true, "true": true, "false": true, "null": true}

func codeColour(bit string) color.NRGBA {
	switch {
	case strings.HasPrefix(bit, `"`):
		return amber
	case strings.HasPrefix(bit, "//"):
		return muted
	case codeWords[bit]:
		return gold
	}
	return fade(white, 0.9)
}

// triesEvents: a try shows itself, Copy takes the program you look at.
func (w *Window) triesEvents(gtx layout.Context) {
	all, f := w.tries(), &w.nx.tries
	if len(all) == 0 {
		return
	}
	for i := range f.btns {
		if f.btns[i].Clicked(gtx) && i < len(all) {
			f.pick = i + 1
			if i == len(all)-1 {
				f.pick = 0 // the newest: follow it again
			}
		}
	}
	if f.copy.Clicked(gtx) {
		gtx.Execute(clipboard.WriteCmd{Type: "application/text", Data: io.NopCloser(strings.NewReader(all[f.looked(all)].Text))})
		f.done = w.last
	}
}

// drawTries is the workbench. It returns where it ended.
func (w *Window) drawTries(gtx layout.Context, t float64, x, y, width, bottom int, dp func(float64) int) int {
	all, f := w.tries(), &w.nx.tries
	at := f.looked(all)
	one := all[at]
	newest := at == len(all)-1

	cx := x
	for i := range all {
		if i >= len(f.btns) {
			break
		}
		words, c := all[i].said()
		if i != at {
			c = fade(c, 0.55)
		} else if one.State == "writing" || one.State == "testing" {
			c = fade(c, 0.75+0.25*math.Sin(t*5))
		}
		cx += w.chip(gtx, &f.btns[i], cx, y, fmt.Sprintf("Try %d  %s", all[i].N, words), c, true, dp) + dp(8)
	}
	if one.State != "writing" && strings.TrimSpace(one.Text) != "" {
		name := "Copy"
		if f.done > 0 && t-f.done < 2 {
			name = "Copied"
		}
		off := op.Offset(image.Pt(x+width-dp(74), y)).Push(gtx.Ops)
		w.smallButton(gtx, &f.copy, name, gold, 1)
		off.Pop()
	}
	y += dp(38)
	if w.ans != nil {
		off := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
		g := gtx
		g.Constraints = layout.Constraints{Min: image.Pt(width, 0), Max: image.Pt(width, gtx.Constraints.Max.Y)}
		l := material.Label(w.th, 14, w.ans.Mind.prose())
		l.Color, l.MaxLines = white, 4
		y += l.Layout(g).Size.Y + dp(10)
		off.Pop()
	}

	// the program. Its letters catch up with what was told, so it types.
	shown := one.Text
	typing := false
	if newest && w.ans == nil {
		if one.State == "writing" {
			letters := []rune(shown)
			f.typed = math.Min(float64(len(letters)), f.typed+math.Max(0.6, (float64(len(letters))-f.typed)*0.09))
			shown, typing = string(letters[:int(f.typed)]), true
		} else {
			f.typed = float64(len([]rune(shown)))
		}
	}
	rec := op.Record(gtx.Ops)
	adv := float64(codeText(gtx, w.th, "0000000000", white).Size.X) / 10
	rec.Stop()
	gutter := dp(34)
	rows := rowsOf(shown, one.Faults)
	rows = wrapped(rows, max(20, int(float64(width-gutter-dp(8))/math.Max(1, adv))))
	first := -1 // the first fault
	for i, r := range rows {
		if r.Fault {
			first = i
			break
		}
	}
	if typing && len(rows) == 0 {
		rows = []codeRow{{N: 1}} // the pen waits for the first word
	}
	lineH := dp(19)
	most := max(3, (bottom-y-dp(26))/lineH)
	seen := min(most, 13)
	if w.ans != nil {
		seen = min(seen, max(3, len(rows))) // it is done: no more room than it needs
	}
	box := image.Rect(x, y, x+width, y+seen*lineH)

	key := fmt.Sprint(at, one.State)
	f.list.Axis = layout.Vertical
	switch {
	case typing: // follow the pen
		f.list.Position = layout.Position{First: max(0, len(rows)-seen)}
		f.shown = key
	case f.shown != key:
		f.shown = key
		f.list.Position = layout.Position{}
		if first >= seen { // bring the first fault into view
			f.list.Position.First = first - seen/2
		}
	}
	func() {
		defer clip.Rect(box).Push(gtx.Ops).Pop()
		defer op.Offset(box.Min).Push(gtx.Ops).Pop()
		g := gtx
		g.Constraints = layout.Exact(box.Size())
		f.list.Layout(g, len(rows), func(gtx layout.Context, i int) layout.Dimensions {
			r := rows[i]
			edge := fade(gold, 0.25)
			if one.State == "passed" {
				edge = fade(green, 0.8)
			}
			wrong := r.Fault
			for j := i + 1; j < len(rows) && rows[j].N == r.N && !wrong; j++ {
				wrong = rows[j].Fault
			}
			if wrong {
				edge = red
				paint.FillShape(gtx.Ops, fade(red, 0.035), clip.Rect(image.Rect(0, 0, width, lineH)).Op())
			}
			paint.FillShape(gtx.Ops, edge, clip.Rect(image.Rect(0, 0, dp(2), lineH)).Op())
			if r.Fault {
				w.say(gtx, r.Text, gutter, dp(1), width-gutter, 13, font.Medium, mix(red, white, 0.45), text.Start, 1)
				return layout.Dimensions{Size: image.Pt(width, lineH)}
			}
			put := func(at int, s string, c color.NRGBA) {
				defer op.Offset(image.Pt(at, dp(1))).Push(gtx.Ops).Pop()
				codeText(gtx, w.th, s, c)
			}
			if num := itoa(r.N); !r.More {
				put(gutter-dp(10)-int(adv*float64(len(num))), num, fade(muted, 0.8))
			}
			col := 0
			for _, bit := range codeBits.FindAllString(r.Text, -1) {
				if strings.TrimSpace(bit) != "" {
					put(gutter+int(adv*float64(col)), bit, codeColour(bit))
				}
				col += len([]rune(bit))
			}
			if typing && i == len(rows)-1 {
				px := gutter + int(adv*float64(col))
				paint.FillShape(gtx.Ops, fade(whiteLight, 0.6+0.4*math.Sin(t*9)), clip.Rect(image.Rect(px+dp(1), dp(2), px+dp(8), lineH-dp(2))).Op())
			}
			return layout.Dimensions{Size: image.Pt(width, lineH)}
		})
	}()
	if one.State == "testing" {
		testLight(gtx.Ops, box, t-f.at, dp)
	}
	y = box.Max.Y + dp(10)
	if w.ans != nil {
		w.label(gtx, w.ans.Mind.from(nil), x, y, width, 12, fade(amber, 0.9), text.Start, 1)
	} else {
		w.label(gtx, "The model only writes. Kosika runs the tests.", x, y, width, 12, muted, text.Start, 1)
	}
	return y + dp(18)
}

func codeText(gtx layout.Context, th *material.Theme, s string, c color.NRGBA) layout.Dimensions {
	gtx.Constraints = layout.Constraints{Max: image.Pt(1<<20, 1<<20)}
	l := material.Label(th, unit.Sp(12.5), s)
	l.Font.Typeface, l.Color, l.MaxLines = "Go Mono", c, 1
	return l.Layout(gtx)
}

// testLight is the light that passes down a program while Kosika tests it.
func testLight(ops *op.Ops, box image.Rectangle, since float64, dp func(float64) int) {
	y := box.Min.Y + int(math.Mod(math.Max(0, since)/1.4, 1)*float64(box.Dy()))
	tail := image.Rect(box.Min.X, max(box.Min.Y, y-dp(46)), box.Max.X, y)
	func() {
		defer clip.Rect(tail).Push(ops).Pop()
		paint.LinearGradientOp{Stop1: f32.Pt(0, float32(y)), Color1: fade(gold, 0.26), Stop2: f32.Pt(0, float32(y-dp(46))), Color2: fade(gold, 0)}.Add(ops)
		paint.PaintOp{}.Add(ops)
	}()
	paint.FillShape(ops, whiteLight, clip.Rect(image.Rect(box.Min.X, y, box.Max.X, y+max(1, dp(1)))).Op())
}
