package kosi

// Talking to Kosika Studio: the window only asks; Studio (and through it
// Kosika's own programs) plans and answers, and reads Studio's parts.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"time"
)

type studio struct {
	base  string // http://127.0.0.1:PORT
	token string
}

// parseStudio reads the address Studio prints when it starts:
// http://127.0.0.1:PORT/?token=TOKEN
func parseStudio(addr string) (*studio, error) {
	u, err := url.Parse(strings.TrimSpace(addr))
	if err != nil || u.Host == "" {
		return nil, fmt.Errorf("that is not Studio's address: %q", addr)
	}
	if h := u.Hostname(); h != "127.0.0.1" && h != "localhost" {
		return nil, fmt.Errorf("Studio only listens on this computer (127.0.0.1), not %s", h)
	}
	return &studio{base: u.Scheme + "://" + u.Host, token: u.Query().Get("token")}, nil
}

// plan is how Kosi means to answer: which tools, whether each is connected,
// the steps, and how the plan was made (the Brain or word rules).
type plan struct {
	Tools []string `json:"tools"`
	Steps []string `json:"steps"`
	On    []bool   `json:"on"`
	By    string   `json:"by"`
	Why   string   `json:"why"`
}

type step struct {
	Label string  `json:"label"`
	Ms    float64 `json:"ms"`
	Graph string  `json:"graph"`
}

type studioLink struct {
	Found bool   `json:"found"`
	View  string `json:"view"`
	Name  string `json:"name"`
	Why   string `json:"why"`
}

type capLink struct {
	Name string `json:"name"`
	What string `json:"what"`
	On   bool   `json:"on"`
	View string `json:"view"`
}

type caps struct {
	Text    string    `json:"caps_text"`
	OnCount int       `json:"on_count"`
	Total   int       `json:"total"`
	Links   []capLink `json:"links"`
	Error   string    `json:"error"`
}

// answer is what Kosi's ask gives back. The tools' own results are kept
// loose; the plan, the steps and the Studio link are read exactly.
type answer struct {
	Plan     *plan          `json:"plan"`
	Tool     string         `json:"tool"`
	Steps    []step         `json:"steps"`
	Error    string         `json:"error"`
	Research map[string]any `json:"research"`
	Design   map[string]any `json:"design"`
	Code     map[string]any `json:"code"`
	Caps     *caps          `json:"caps"`
	Studio   *studioLink    `json:"studio"`
	Dive     map[string]any `json:"dive"`
}

// partRow and part are one part of Studio as /api/kosi/part gives it.
type partRow struct {
	Title  string `json:"title"`
	Detail string `json:"detail"`
	State  string `json:"state"`
}

type part struct {
	View  string    `json:"view"`
	Name  string    `json:"name"`
	Told  string    `json:"told"`
	Items []partRow `json:"items"`
	Error string    `json:"error"`

	drawing *svgDrawing // a Designs answer's drawing, painted in the panel
}

// partNames are the parts Kosi can open (kosika/kosi_parts.py PARTS).
var partNames = []struct{ View, Name string }{
	{"home", "Home"}, {"coders", "Coders"}, {"agents", "Agents"}, {"runs", "Runs"},
	{"brain", "Brain"}, {"models", "Models"}, {"services", "Services"}, {"software", "Software"},
	{"study", "Study"}, {"ai", "Kosika AI"}, {"tools", "Tools"}, {"skills", "Skills"},
}

func (st *studio) do(req *http.Request, wait time.Duration, into any) error {
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{Timeout: wait}).Do(req)
	if err != nil {
		return fmt.Errorf("Studio did not answer: %v", err)
	}
	defer resp.Body.Close()
	if err := json.NewDecoder(resp.Body).Decode(into); err != nil {
		return fmt.Errorf("Studio's answer was not readable (HTTP %d)", resp.StatusCode)
	}
	return nil
}

func (st *studio) ask(text string) (*answer, error) {
	data, _ := json.Marshal(map[string]string{"text": text})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/ask", bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	var a answer
	if err := st.do(req, 3*time.Minute, &a); err != nil {
		return nil, err
	}
	return &a, nil
}

func (st *studio) part(view string) (*part, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/part?view="+url.QueryEscape(view), nil)
	if err != nil {
		return nil, err
	}
	var p part
	if err := st.do(req, time.Minute, &p); err != nil {
		return nil, err
	}
	return &p, nil
}

// capsPart turns a capabilities answer into a part, so it shows like one.
func capsPart(c *caps) *part {
	p := &part{View: "caps", Name: "What Kosi can do here"}
	if c.Error != "" {
		p.Error, p.Told = c.Error, c.Error
		return p
	}
	p.Told = fmt.Sprintf("%d of %d connected", c.OnCount, c.Total)
	for _, line := range strings.Split(c.Text, "\n") {
		line = strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(line), "-"))
		state := ""
		switch {
		case strings.HasPrefix(line, "[on]"):
			state, line = "on", strings.TrimSpace(strings.TrimPrefix(line, "[on]"))
		case strings.HasPrefix(line, "[not connected]"):
			state, line = "off", strings.TrimSpace(strings.TrimPrefix(line, "[not connected]"))
		default:
			continue
		}
		title, detail, _ := strings.Cut(line, ":")
		p.Items = append(p.Items, partRow{Title: strings.TrimSpace(title), Detail: strings.TrimSpace(detail), State: state})
	}
	return p
}

// designPart shows a Designs answer: Kosika placed every point of the drawing.
func designPart(d map[string]any) *part {
	name, _ := d["name"].(string)
	why, _ := d["why"].(string)
	src, _ := d["svg"].(string)
	p := &part{View: "designs", Name: "Designs: " + name, Told: why}
	if e, ok := d["error"].(string); ok && e != "" {
		p.Told, p.Error = e, e
		return p
	}
	if src != "" {
		if drawing, err := parseSVG(src); err == nil {
			p.drawing = drawing
		} else {
			p.Told += " (the drawing could not be read: " + err.Error() + ")"
		}
	}
	return p
}

// said is what the tools themselves answered, as short lines.
func (a *answer) said() []string {
	if a.Error != "" {
		return []string{"Kosi could not answer: " + a.Error}
	}
	var out []string
	for _, x := range []struct {
		name string
		m    map[string]any
	}{{"Research", a.Research}, {"Designs", a.Design}, {"Code", a.Code}, {"Dive", a.Dive}} {
		if x.m == nil {
			continue
		}
		if e, ok := x.m["error"].(string); ok && e != "" {
			out = append(out, x.name+" did not run: "+e)
			continue
		}
		for _, key := range []string{"answer", "summary", "told", "name", "why"} {
			if v, ok := x.m[key].(string); ok && v != "" {
				out = append(out, x.name+": "+oneLine(v))
				break
			}
		}
	}
	if a.Studio != nil && a.Studio.Found {
		out = append(out, "Opened "+a.Studio.Name+" ("+a.Studio.Why+")")
	}
	return out
}

func oneLine(s string) string {
	s = strings.Join(strings.Fields(s), " ")
	if len(s) > 220 {
		s = s[:219] + "…"
	}
	return s
}
