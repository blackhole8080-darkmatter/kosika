package kosi

// The sky behind Kosi: the universe Kosika is a cell of.
//
// Like the body, not one point of it is made up here. The stars, the
// galaxies, the cosmic web and the ship's ring and trail all come from
// kosika/app_assets/kosi_cosmos.kos, by Studio (GET /api/kosi/cosmos) or by
// running the engine here. The window only turns the sky, lets it twinkle,
// and paints it.

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

type cosmos struct {
	Stars    [][]float64 `json:"stars"`    // x y z layer size bright phase warm
	Galaxies [][]float64 `json:"galaxies"` // x y z galaxy bright
	Web      [][]float64 `json:"web"`      // x y z thread bright
	Nodes    [][]float64 `json:"nodes"`    // x y z weight
	Ring     [][]float64 `json:"ring"`     // x y z bright, Kosi's own space
	Trail    [][]float64 `json:"trail"`    // x y z bright, Kosi's own space
	Error    string      `json:"error,omitempty"`
}

// cosmosAsk is what the window asks kosi_cosmos for.
const cosmosAsk = `{"o":{"stars":2400,"seed":7}}`

func (c *cosmos) check() string {
	if c.Error != "" {
		return c.Error
	}
	if len(c.Stars) == 0 {
		return "Kosika gave no stars"
	}
	for _, rows := range []struct {
		name string
		rows [][]float64
		n    int
	}{{"star", c.Stars, 8}, {"galaxy point", c.Galaxies, 5}, {"web point", c.Web, 5}, {"node", c.Nodes, 4}, {"ring point", c.Ring, 4}, {"trail point", c.Trail, 4}} {
		for _, r := range rows.rows {
			if len(r) != rows.n {
				return fmt.Sprintf("a %s does not have %d numbers", rows.name, rows.n)
			}
		}
	}
	return ""
}

func cosmosFromStudio(st *studio) (*cosmos, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/cosmos", nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Kosika-Token", st.token)
	resp, err := (&http.Client{Timeout: 5 * time.Minute}).Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("Studio has no sky (%s)", resp.Status)
	}
	var c cosmos
	if err := json.NewDecoder(resp.Body).Decode(&c); err != nil {
		return nil, fmt.Errorf("Studio's sky was not readable: %v", err)
	}
	return &c, nil
}

// cosmosFromEngine runs kosi_cosmos.kos with the Go engine, or reads the copy
// kept from the last time the same file was run.
func cosmosFromEngine(engine, file, keepDir string) (*cosmos, error) {
	src, err := os.ReadFile(file)
	if err != nil {
		return nil, fmt.Errorf("kosi_cosmos.kos was not found at %s", file)
	}
	sum := sha256.Sum256(append(src, cosmosAsk...))
	kept := filepath.Join(keepDir, "cosmos-"+hex.EncodeToString(sum[:])[:16]+".json")
	if data, err := os.ReadFile(kept); err == nil {
		var c cosmos
		if json.Unmarshal(data, &c) == nil && c.check() == "" {
			return &c, nil
		}
	}
	line, err := runEngine(engine, file, "kosi_cosmos", cosmosAsk)
	if err != nil {
		return nil, err
	}
	var c cosmos
	if err := json.Unmarshal([]byte(line), &c); err != nil {
		return nil, fmt.Errorf("could not read Kosika's sky: %v", err)
	}
	if problem := c.check(); problem != "" {
		return nil, fmt.Errorf("Kosika's sky is not usable: %s", problem)
	}
	if data, err := json.Marshal(&c); err == nil {
		_ = os.MkdirAll(keepDir, 0o755)
		_ = os.WriteFile(kept, data, 0o644)
	}
	return &c, nil
}

// findCosmos looks for kosi_cosmos.kos in an install (app\) or a checkout.
func findCosmos(orb string) string {
	rel := filepath.Join("kosika", "app_assets", "kosi_cosmos.kos")
	dirs := nearDirs()
	if orb != "" {
		// examples/front_door/kosi_orb.kos -> the copy's root
		dirs = append([]string{filepath.Dir(filepath.Dir(filepath.Dir(orb)))}, dirs...)
	}
	for _, dir := range dirs {
		for _, p := range []string{filepath.Join(dir, rel), filepath.Join(dir, "app", rel)} {
			if _, err := os.Stat(p); err == nil {
				return p
			}
		}
	}
	return ""
}

// skyDot is one point of the sky as the window paints it.
type skyDot struct {
	P      point2
	R      float64 // radius in pixels
	Bright float64 // 0..1
	Warm   float64 // 0 white .. 1 amber
	Streak point2  // where a warp streak ends; equal to P when still
}

type skyThread struct {
	Pts    []point2
	Bright float64
}

type skyFrame struct {
	Stars    []skyDot
	Galaxies []skyDot
	Web      []skyThread
	Nodes    []skyDot
}

// layerDrift is how much each depth turns with Kosi: far stars barely move.
var layerDrift = [3]float64{0.05, 0.11, 0.2}

// skyTurn turns a sky direction: with Kosi a little, by layer, plus the
// distance flown as a ship.
func (v view) skyTurn(d vec3, drift float64) vec3 {
	yaw := v.Time*(0.22+0.5*v.Thinking)*drift + v.Travel*drift*6
	pitch := 0.32*drift + 0.18
	cy, sy := math.Cos(yaw), math.Sin(yaw)
	x := d[0]*cy + d[2]*sy
	z := -d[0]*sy + d[2]*cy
	cp, sp := math.Cos(pitch), math.Sin(pitch)
	y := d[1]*cp - z*sp
	z = d[1]*sp + z*cp
	return vec3{x, y, z}
}

// skyProject puts a sky direction on the screen; the camera looks toward -z.
// A dive narrows the view a little, so the sky comes closer too.
func (v view) skyProject(d vec3) (point2, bool) {
	if d[2] > -0.08 {
		return point2{}, false
	}
	f := math.Max(v.FullW, v.H) * 0.45 * (1 + 0.35*ease(v.Zoom))
	w := v.FullW
	if w == 0 {
		w = v.W
	}
	x := w/2 + d[0]/(-d[2])*f
	y := v.H/2 - d[1]/(-d[2])*f
	if x < -40 || x > w+40 || y < -40 || y > v.H+40 {
		return point2{}, false
	}
	return point2{x, y}, true
}

// buildSky works out the sky for one frame.
func buildSky(c *cosmos, v view) skyFrame {
	var s skyFrame
	if c == nil {
		return s
	}
	warp := ease(v.Ship)
	for _, st := range c.Stars {
		layer := int(st[3])
		if layer < 0 || layer > 2 {
			layer = 0
		}
		drift := layerDrift[layer]
		d := v.skyTurn(vec3{st[0], st[1], st[2]}, drift)
		p, ok := v.skyProject(d)
		if !ok {
			continue
		}
		tw := 0.72 + 0.28*math.Sin(v.Time*(1.1+st[6]*0.35)+st[6])
		dot := skyDot{P: p, R: st[4] * 0.8, Bright: math.Min(1, st[5]*tw*1.25), Warm: st[7], Streak: p}
		if warp > 0.01 {
			// as a ship, near stars streak past
			back := v.skyTurn(vec3{st[0], st[1], st[2]}, drift)
			back = v.skyTurnBy(back, -warp*drift*drift*7)
			if q, ok := v.skyProject(back); ok {
				dot.Streak = q
			}
		}
		s.Stars = append(s.Stars, dot)
	}
	for _, g := range c.Galaxies {
		d := v.skyTurn(vec3{g[0], g[1], g[2]}, layerDrift[0])
		if p, ok := v.skyProject(d); ok {
			s.Galaxies = append(s.Galaxies, skyDot{P: p, R: 1.3, Bright: g[4], Warm: g[3]})
		}
	}
	thread := -1.0
	var cur skyThread
	flush := func() {
		if len(cur.Pts) > 1 {
			s.Web = append(s.Web, cur)
		}
		cur = skyThread{}
	}
	for _, w := range c.Web {
		if w[3] != thread {
			flush()
			thread = w[3]
		}
		d := v.skyTurn(vec3{w[0], w[1], w[2]}, layerDrift[0])
		p, ok := v.skyProject(d)
		if !ok {
			flush()
			thread = w[3]
			continue
		}
		cur.Pts = append(cur.Pts, p)
		cur.Bright = math.Max(cur.Bright, w[4])
	}
	flush()
	for _, n := range c.Nodes {
		d := v.skyTurn(vec3{n[0], n[1], n[2]}, layerDrift[0])
		if p, ok := v.skyProject(d); ok {
			s.Nodes = append(s.Nodes, skyDot{P: p, R: 18 + 26*n[3], Bright: n[3]})
		}
	}
	return s
}

// skyTurnBy turns an already turned direction a little more around y.
func (v view) skyTurnBy(d vec3, yaw float64) vec3 {
	cy, sy := math.Cos(yaw), math.Sin(yaw)
	return vec3{d[0]*cy + d[2]*sy, d[1], -d[0]*sy + d[2]*cy}
}

// shipFrame is the ring and trail when Kosi flies, already on screen.
type shipFrame struct {
	Ring   []skyDot // with Depth folded into Warm: >0.5 in front of Kosi
	Trail  []skyDot
	Band   []skyDot // the ring's smooth middle line, Warm as for Ring
	Amount float64  // 0..1, how much of the ship has formed
}

// heading turns the ship's own space (it flies along +x) toward the
// front-right, tilted so the ring shows as an ellipse.
func (v view) heading(p vec3) vec3 {
	yaw := -0.55
	pitch := 0.38
	cy, sy := math.Cos(yaw), math.Sin(yaw)
	x := p[0]*cy + p[2]*sy
	z := -p[0]*sy + p[2]*cy
	cp, sp := math.Cos(pitch), math.Sin(pitch)
	y := p[1]*cp - z*sp
	z = p[1]*sp + z*cp
	return vec3{x, y, z}
}

func buildShip(c *cosmos, v view) shipFrame {
	var s shipFrame
	amt := ease(v.Ship)
	if c == nil || amt < 0.01 {
		return s
	}
	s.Amount = amt
	for _, r := range c.Ring {
		// the ring turns slowly, and grows out of Kosi as the ship forms
		a := v.Time * 0.35
		ca, sa := math.Cos(a), math.Sin(a)
		p := vec3{(r[0]*ca - r[2]*sa) * (0.6 + 0.4*amt), r[1], (r[0]*sa + r[2]*ca) * (0.6 + 0.4*amt)}
		p = v.heading(p)
		q, ok := v.project(p)
		if !ok {
			continue
		}
		front := 0.0
		if p[2] > 0 {
			front = 1
		}
		s.Ring = append(s.Ring, skyDot{P: q, R: 1.3, Bright: r[3] * amt, Warm: front})
		// the band runs at the ring's middle radius, without the sparks' scatter
		mid := 1.42 * (0.6 + 0.4*amt) / math.Max(0.001, math.Hypot(r[0], r[2]))
		bp := v.heading(vec3{(r[0]*ca - r[2]*sa) * mid, 0, (r[0]*sa + r[2]*ca) * mid})
		if bq, ok := v.project(bp); ok {
			bf := 0.0
			if bp[2] > 0 {
				bf = 1
			}
			s.Band = append(s.Band, skyDot{P: bq, Warm: bf})
		}
	}
	for _, t := range c.Trail {
		// the trail streams back and flickers
		flow := math.Mod(v.Time*0.9+t[3]*3, 1)
		x := t[0] - flow*0.8
		p := v.heading(vec3{x * (0.4 + 0.6*amt), t[1] * (1 + flow*0.6), t[2] * (1 + flow*0.6)})
		q, ok := v.project(p)
		if !ok {
			continue
		}
		s.Trail = append(s.Trail, skyDot{P: q, R: 0.8 + 1.4*t[3], Bright: t[3] * amt * (1 - flow*0.7)})
	}
	return s
}
