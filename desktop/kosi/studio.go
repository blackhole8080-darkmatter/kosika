package main

// Talking to Kosika Studio: the window only asks; Studio (and through it
// Kosika's own programs) plans and answers.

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

// answer is what Kosi's ask gives back, kept loose: the window shows the
// plan, the steps and what each tool said.
type answer struct {
	Plan     map[string]any   `json:"plan"`
	Tool     string           `json:"tool"`
	Steps    []map[string]any `json:"steps"`
	Error    string           `json:"error"`
	Research map[string]any   `json:"research"`
	Design   map[string]any   `json:"design"`
	Code     map[string]any   `json:"code"`
	Caps     map[string]any   `json:"caps"`
	Studio   map[string]any   `json:"studio"`
}

func (st *studio) ask(text string) (*answer, error) {
	data, _ := json.Marshal(map[string]string{"text": text})
	req, err := http.NewRequest("POST", st.base+"/api/kosi/ask", bytes.NewReader(data))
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
	var a answer
	if err := json.NewDecoder(resp.Body).Decode(&a); err != nil {
		return nil, fmt.Errorf("Studio's answer was not readable (HTTP %d)", resp.StatusCode)
	}
	if resp.StatusCode != 200 && a.Error == "" {
		a.Error = fmt.Sprintf("Studio said HTTP %d", resp.StatusCode)
	}
	return &a, nil
}

// lines turns an answer into short lines of plain text for the window.
func (a *answer) lines() []string {
	if a.Error != "" {
		return []string{"Kosi could not answer: " + a.Error}
	}
	var out []string
	if a.Plan != nil {
		if tools, ok := a.Plan["tools"].([]any); ok && len(tools) > 0 {
			var names []string
			for _, t := range tools {
				names = append(names, fmt.Sprint(t))
			}
			line := "Plan: " + strings.Join(names, ", ")
			if why, ok := a.Plan["why"].(string); ok && why != "" {
				line += " (" + why + ")"
			}
			out = append(out, line)
		}
	}
	for _, part := range []struct {
		name string
		m    map[string]any
	}{{"Research", a.Research}, {"Designs", a.Design}, {"Code", a.Code}, {"Capabilities", a.Caps}, {"Studio", a.Studio}} {
		if part.m == nil {
			continue
		}
		if e, ok := part.m["error"].(string); ok && e != "" {
			out = append(out, part.name+": not done, "+e)
			continue
		}
		for _, key := range []string{"answer", "summary", "name", "why"} {
			if v, ok := part.m[key].(string); ok && v != "" {
				out = append(out, part.name+": "+v)
				break
			}
		}
	}
	for _, s := range a.Steps {
		if label, ok := s["label"].(string); ok {
			ms, _ := s["ms"].(float64)
			out = append(out, fmt.Sprintf("· %s (%d ms)", label, int(ms)))
		}
	}
	if len(out) == 0 {
		out = append(out, "Kosi answered with nothing to show.")
	}
	return out
}
