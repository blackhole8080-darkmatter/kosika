package kosi

// Kosi's body, as Kosika computes it.
//
// This window does not work out a single point of Kosi itself. The 162 cells,
// their wall rings, the seven shapes, the links and the nucleus all come from
// examples/front_door/kosi_orb.kos, run by Kosika's own Go engine. There are
// two ways to get them:
//
//   - from Studio, which already keeps the body (GET /api/kosi/body), or
//   - by running the engine here: kosika-native run kosi_orb.kos
//     --workflow kosi_model, kept on disk after the first time.

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

type gcell struct {
	C    []float64   `json:"c"`
	Ring [][]float64 `json:"ring"`
}

type gshape struct {
	Name  string  `json:"name"`
	Cells []gcell `json:"cells"`
}

type body struct {
	Shapes   []gshape    `json:"shapes"`
	Seeds    []float64   `json:"seeds"`
	Links    [][]float64 `json:"links"`
	NucVerts [][]float64 `json:"nuc_verts"`
	NucEdges [][]float64 `json:"nuc_edges"`
	Error    string      `json:"error,omitempty"`
}

// check says what is wrong with a body, or "" when every shape has the same
// cells with the same rings, so one shape can melt into another point by
// point.
func (b *body) check() string {
	if b.Error != "" {
		return b.Error
	}
	if len(b.Shapes) == 0 {
		return "Kosika gave no shapes"
	}
	n := len(b.Shapes[0].Cells)
	if n == 0 {
		return "Kosika gave a shape with no cells"
	}
	for _, s := range b.Shapes {
		if len(s.Cells) != n {
			return fmt.Sprintf("shape %s has %d cells, %s has %d", s.Name, len(s.Cells), b.Shapes[0].Name, n)
		}
		for i, c := range s.Cells {
			if len(c.C) != 3 || len(c.Ring) != len(b.Shapes[0].Cells[i].Ring) {
				return fmt.Sprintf("cell %d of shape %s does not match the sphere's", i, s.Name)
			}
			for _, p := range c.Ring {
				if len(p) != 3 {
					return fmt.Sprintf("cell %d of shape %s has a point without 3 numbers", i, s.Name)
				}
			}
		}
	}
	for _, v := range b.NucVerts {
		if len(v) != 3 {
			return "a nucleus point does not have 3 numbers"
		}
	}
	for _, e := range b.NucEdges {
		if len(e) != 2 || int(e[0]) >= len(b.NucVerts) || int(e[1]) >= len(b.NucVerts) {
			return "a nucleus edge points past the nucleus"
		}
	}
	return ""
}

// pyToJSON turns the engine's printed record (Python-style: 'text', True,
// False, None) into JSON. Strings are rewritten with their escapes kept.
func pyToJSON(src string) string {
	var out strings.Builder
	for i := 0; i < len(src); i++ {
		ch := src[i]
		switch {
		case ch == '\'' || ch == '"':
			quote := ch
			var s strings.Builder
			i++
			for ; i < len(src) && src[i] != quote; i++ {
				if src[i] == '\\' && i+1 < len(src) {
					i++
					switch src[i] {
					case 'n':
						s.WriteByte('\n')
					case 't':
						s.WriteByte('\t')
					default:
						s.WriteByte(src[i])
					}
					continue
				}
				s.WriteByte(src[i])
			}
			enc, _ := json.Marshal(s.String())
			out.Write(enc)
		case isWordStart(ch):
			j := i
			for j < len(src) && (isWordStart(src[j]) || (src[j] >= '0' && src[j] <= '9')) {
				j++
			}
			switch word := src[i:j]; word {
			case "True":
				out.WriteString("true")
			case "False":
				out.WriteString("false")
			case "None":
				out.WriteString("null")
			default:
				out.WriteString(word)
			}
			i = j - 1
		default:
			out.WriteByte(ch)
		}
	}
	return out.String()
}

func isWordStart(c byte) bool {
	return c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
}

// parseEngineOutput finds the record line the engine printed and reads it.
func parseEngineOutput(out []byte) (*body, error) {
	for _, line := range strings.Split(string(out), "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "{") {
			continue
		}
		var b body
		if err := json.Unmarshal([]byte(pyToJSON(line)), &b); err != nil {
			return nil, fmt.Errorf("could not read Kosika's answer: %v", err)
		}
		return &b, nil
	}
	return nil, fmt.Errorf("Kosika printed no body: %s", lastBit(string(out)))
}

func lastBit(s string) string {
	s = strings.TrimSpace(s)
	if len(s) > 300 {
		s = "..." + s[len(s)-300:]
	}
	return s
}

// bodyFromStudio asks a running Studio for the body it keeps.
func bodyFromStudio(st *studio) (*body, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/body", nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{Timeout: 10 * time.Minute}).Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	var b body
	if err := json.NewDecoder(resp.Body).Decode(&b); err != nil {
		return nil, fmt.Errorf("Studio's body was not readable: %v", err)
	}
	return &b, nil
}

// bodyFromEngine runs kosi_orb.kos with the Go engine, or reads the copy
// kept from the last time the same kosi_orb.kos was run.
func bodyFromEngine(engine, orb, keepDir string) (*body, error) {
	src, err := os.ReadFile(orb)
	if err != nil {
		return nil, fmt.Errorf("kosi_orb.kos was not found at %s", orb)
	}
	sum := sha256.Sum256(src)
	kept := filepath.Join(keepDir, "body-"+hex.EncodeToString(sum[:])[:16]+".json")
	if data, err := os.ReadFile(kept); err == nil {
		var b body
		if json.Unmarshal(data, &b) == nil && b.check() == "" {
			return &b, nil
		}
	}
	b, err := parseEngineLine(engine, orb, "kosi_model")
	if err != nil {
		return nil, err
	}
	if problem := b.check(); problem != "" {
		return nil, fmt.Errorf("Kosika's body is not usable: %s", problem)
	}
	if data, err := json.Marshal(b); err == nil {
		_ = os.MkdirAll(keepDir, 0o755)
		_ = os.WriteFile(kept, data, 0o644)
	}
	return b, nil
}

// runEngine runs one workflow of a Kosika file with the Go engine and gives
// back the record it printed, as JSON.
func runEngine(engine, file, workflow, input string) (string, error) {
	// each run gets its own folder: the engine writes its trace where it
	// runs, and two runs at once (Kosi's body and Nexus's engine) would
	// otherwise take each other's trace away
	dir, err := runFolder()
	if err != nil {
		return "", err
	}
	defer os.RemoveAll(dir)
	in := filepath.Join(dir, "in.json")
	if err := os.WriteFile(in, []byte(input), 0o600); err != nil {
		return "", err
	}
	if engine, err = filepath.Abs(engine); err != nil {
		return "", err
	}
	if file, err = filepath.Abs(file); err != nil {
		return "", err
	}
	cmd := exec.Command(engine, "run", file, "--workflow", workflow, "--input", in, "--max-function-calls", "1000000")
	cmd.Dir = dir
	hideWindow(cmd)
	var out bytes.Buffer
	cmd.Stdout = &out
	cmd.Stderr = &out
	if err := cmd.Run(); err != nil {
		why := lastBit(out.String())
		if strings.TrimSpace(why) == "" {
			why = err.Error() // it never started, so it printed nothing
		}
		return "", fmt.Errorf("Kosika's engine stopped: %s", why)
	}
	for _, line := range strings.Split(out.String(), "\n") {
		if line = strings.TrimSpace(line); strings.HasPrefix(line, "{") {
			return pyToJSON(line), nil
		}
	}
	return "", fmt.Errorf("Kosika printed nothing to read: %s", lastBit(out.String()))
}

// runFolder makes a new folder for one engine run: in Kosi's own data folder,
// since a Windows laptop refused one in its Temp folder, or there if need be.
func runFolder() (string, error) {
	own := filepath.Join(dataDir(), "runs")
	if err := os.MkdirAll(own, 0o755); err == nil {
		if dir, err := os.MkdirTemp(own, "run-*"); err == nil {
			return dir, nil
		}
	}
	return os.MkdirTemp("", "kosi-run-*")
}

func parseEngineLine(engine, file, workflow string) (*body, error) {
	line, err := runEngine(engine, file, workflow, `{"o":{"n":4}}`)
	if err != nil {
		return nil, err
	}
	var b body
	if err := json.Unmarshal([]byte(line), &b); err != nil {
		return nil, fmt.Errorf("could not read Kosika's answer: %v", err)
	}
	return &b, nil
}

// findEngine looks for kosika-native where an install or a checkout keeps it.
func findEngine(told string) string {
	if told != "" {
		return told
	}
	if env := os.Getenv("KOSIKA_NATIVE"); env != "" {
		return env
	}
	name := "kosika-native"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	dirs := nearDirs()
	if local := os.Getenv("LOCALAPPDATA"); local != "" {
		dirs = append(dirs, filepath.Join(local, "Programs", "Kosika Studio")) // the installed Studio
	}
	for _, dir := range dirs {
		for _, p := range []string{
			filepath.Join(dir, "engine", name), filepath.Join(dir, name), filepath.Join(dir, "native", name),
			// a checkout where desktop\build.py staged the engine
			filepath.Join(dir, "desktop", "build", "stage", "engine", name), filepath.Join(dir, "build", "stage", "engine", name),
		} {
			if st, err := os.Stat(p); err == nil && !st.IsDir() {
				return p
			}
		}
	}
	if p, err := exec.LookPath(name); err == nil {
		return p
	}
	return ""
}

// findOrb looks for kosi_orb.kos in an install (app\) or a checkout.
func findOrb(told string) string {
	if told != "" {
		return told
	}
	rel := filepath.Join("examples", "front_door", "kosi_orb.kos")
	for _, dir := range nearDirs() {
		for _, p := range []string{filepath.Join(dir, "app", rel), filepath.Join(dir, rel)} {
			if _, err := os.Stat(p); err == nil {
				return p
			}
		}
	}
	return ""
}

// nearDirs is this program's folder, the working folder, and their parents.
func nearDirs() []string {
	var dirs []string
	seen := map[string]bool{}
	add := func(start string) {
		for d := start; d != "" && !seen[d]; d = filepath.Dir(d) {
			seen[d] = true
			dirs = append(dirs, d)
			if filepath.Dir(d) == d {
				break
			}
		}
	}
	if exe, err := os.Executable(); err == nil {
		add(filepath.Dir(exe))
	}
	if wd, err := os.Getwd(); err == nil {
		add(wd)
	}
	return dirs
}

// dataDir is where the window keeps the body it computed.
func dataDir() string {
	if told := os.Getenv("KOSIKA_STUDIO_DATA"); told != "" {
		return filepath.Join(told, "kosi")
	}
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		base, _ = os.UserCacheDir()
	}
	if base == "" {
		base = os.TempDir()
	}
	return filepath.Join(base, "Kosika Studio", "kosi")
}

func jsonUnmarshal(data []byte, v any) error { return json.Unmarshal(data, v) }
