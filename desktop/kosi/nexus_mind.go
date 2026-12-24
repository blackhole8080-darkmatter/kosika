package kosi

// Nexus's own mind: asks that no Kosika tool fits go to outside agent
// software (kosika/nexus_mind.py). Studio decides which; this file only asks
// the other address and shows the words.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"image"
	"net/http"
	"strings"
	"time"

	"gioui.org/font"
	"gioui.org/layout"
	"gioui.org/op"
	"gioui.org/text"
	"gioui.org/unit"
	"gioui.org/widget/material"
)

// mindTold is what Nexus's own mind said, and the model it used. By is set
// instead when code answered with no model: how it knows.
type mindTold struct {
	Answer string `json:"answer"`
	Model  string `json:"model"`
	By     string `json:"by"`

	Tries []tryTold `json:"tries"` // at a program, when one was asked for
}

// from is the line under an answer: who gave it, and whether it was checked.
func (m *mindTold) from(used []string) string {
	if m.By != "" {
		return m.By + "."
	}
	took := "Pydantic AI on " + m.Model
	if len(used) > 0 {
		took += ", using " + strings.Join(used, ", ")
	}
	return took + ". Nobody checked this answer."
}

// mindState is whether that mind can answer (GET /api/kosi/nexus-mind).
type mindState struct {
	Ready bool   `json:"ready"`
	Why   string `json:"why"`
	Model string `json:"model"`
}

// askNexus is askLive at Nexus's address. A Studio from before Nexus had a
// mind is asked the way Kosi asks.
func (st *studio) askNexus(text string, told func(p *plan, s *step), tried func(tryTold)) (*answer, error) {
	data, _ := json.Marshal(map[string]string{"text": text})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/nexus-ask/live", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{Timeout: 3 * time.Minute}).Do(req)
	if err != nil {
		return nil, fmt.Errorf("Studio did not answer: %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return st.askLive(text, told, nil)
	}
	return readLive(resp.Body, resp.StatusCode, told, nil, tried)
}

// checkMind is nil when Studio cannot say.
func (st *studio) checkMind() *mindState {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/nexus-mind", nil)
	if err != nil {
		return nil
	}
	var got mindState
	if st.do(req, 5*time.Second, &got) != nil {
		return nil
	}
	return &got
}

// mindPart shows an answer too long for the card, in full.
func mindPart(m *mindTold) *part {
	return &part{View: "mind", Name: "Nexus's answer", Told: m.from(nil),
		Items: []partRow{{Title: "In full", Detail: m.Answer, whole: true}}}
}

// mindLines is how much of an answer the card shows.
const mindLines = 7

// tooLong guesses whether an answer needs the side panel as well.
func (m *mindTold) tooLong() bool {
	if len(m.Tries) > 0 {
		return false // the workbench shows it
	}
	return len(m.Answer) > 420 || strings.Count(m.Answer, "\n") >= mindLines
}

// drawMind shows the answer first, then what it took. It returns where it ended.
func (w *Window) drawMind(gtx layout.Context, x, y, width int, dp func(float64) int) int {
	a := w.ans
	w.label(gtx, "“"+w.asked+"”", x, y, width, 13, fade(white, 0.5), text.Start, 1)
	y += dp(26)
	at := op.Offset(image.Pt(x, y)).Push(gtx.Ops)
	g := gtx
	g.Constraints = layout.Constraints{Min: image.Pt(width, 0), Max: image.Pt(width, gtx.Constraints.Max.Y)}
	l := material.Label(w.th, unit.Sp(17), a.Mind.Answer)
	l.Color, l.MaxLines, l.Font.Weight = white, mindLines, font.Normal
	y += l.Layout(g).Size.Y + dp(12)
	at.Pop()
	var used []string
	for _, s := range a.Steps {
		if strings.HasPrefix(s.Label, "Nexus used ") {
			used = append(used, strings.TrimSuffix(strings.TrimPrefix(s.Label, "Nexus used "), ", through Kosika's MCP server"))
		}
	}
	w.label(gtx, a.Mind.from(used), x, y, width, 12, fade(amber, 0.9), text.Start, 1)
	return y + dp(20)
}
