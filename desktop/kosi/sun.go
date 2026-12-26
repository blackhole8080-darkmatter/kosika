package kosi

// Kosi as a sun of molten gold: Kosi's body in the gold look. Its surface is
// spread over the cells kosi_orb.kos gives, so every form Kosi can take is
// still there, now in gold. Around it are a halo that takes another shape for
// each thing Kosi is really doing, arches of fire, and one small sphere for
// every helper Kosi can hand a job to; those come from
// kosika/app_assets/kosi_sun.kos. This file moves the points and adds their
// light to a picture (sun_light.go). The white-line look keeps the line orb.

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"image"
	"image/color"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"gioui.org/op"
)

// sunBody is what kosi_sun.kos gives, measured in the sun's own radius, and
// the names of the helpers, which only Studio knows.
type sunBody struct {
	States   []string      `json:"states"`
	Forms    [][][]float64 `json:"forms"` // a shape for each state: points [x, y, z, brightness]
	Halo     float64       `json:"halo"`
	Arches   [][]float64   `json:"arches"`
	Moons    [][][]float64 `json:"moons"`
	Ways     [][]float64   `json:"ways"` // orbit, angle, turns a minute, the 9 numbers of its tilt
	Problems []string      `json:"problems"`
	Helpers  []string      `json:"helpers"`
	Error    string        `json:"error,omitempty"`
}

// What Kosi can be doing. The first five are the halo's shapes, in the order
// kosi_sun.kos gives them.
const (
	sunResting = iota
	sunListening
	sunThinking
	sunWorking
	sunAnswering
	sunForms
	sunWaiting = sunForms // for your yes: it listens, and says so in amber
)

var doingWords = [...]string{"", "listening", "thinking", "working", "answering", "needs your yes"}

const sunAsk = `{"o":{"helpers":0}}` // without Studio nobody knows the helpers

func (b *sunBody) check() string {
	switch {
	case b.Error != "":
		return b.Error
	case len(b.Problems) > 0:
		return b.Problems[0]
	case len(b.Forms) != sunForms || len(b.Forms[0]) == 0:
		return fmt.Sprintf("Kosika gave %d shapes for the sun, not %d", len(b.Forms), sunForms)
	case b.Halo <= 0:
		return "the sun's halo has no size"
	case len(b.Moons) != len(b.Ways) || len(b.Helpers) > len(b.Moons):
		return fmt.Sprintf("Kosika gave %d spheres and %d orbits for %d helpers", len(b.Moons), len(b.Ways), len(b.Helpers))
	}
	for _, f := range b.Forms {
		if len(f) != len(b.Forms[0]) {
			return "the sun's shapes do not have the same number of points"
		}
	}
	for _, rows := range []struct {
		n    int
		rows [][][]float64
	}{{4, b.Forms}, {4, b.Moons}, {9, [][][]float64{b.Arches}}, {12, [][][]float64{b.Ways}}} {
		for _, list := range rows.rows {
			for _, r := range list {
				if len(r) != rows.n {
					return fmt.Sprintf("a row of the sun does not have %d numbers", rows.n)
				}
			}
		}
	}
	return ""
}

func sunFromStudio(st *studio) (*sunBody, error) {
	req, err := http.NewRequest("GET", st.base+"/api/kosi/sun", nil)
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
		return nil, fmt.Errorf("Studio has no sun (%s)", resp.Status)
	}
	var b sunBody
	if err := json.NewDecoder(resp.Body).Decode(&b); err != nil {
		return nil, fmt.Errorf("Studio's sun was not readable: %v", err)
	}
	if problem := b.check(); problem != "" {
		return nil, fmt.Errorf("Studio's sun is not usable: %s", problem)
	}
	return &b, nil
}

// sunFromEngine runs kosi_sun.kos with the Go engine, or reads the copy kept
// from the last time the same file was run.
func sunFromEngine(engine, file, keepDir string) (*sunBody, error) {
	src, err := os.ReadFile(file)
	if err != nil {
		return nil, fmt.Errorf("kosi_sun.kos was not found at %s", file)
	}
	sum := sha256.Sum256(append(src, sunAsk...))
	kept := filepath.Join(keepDir, "sun-"+hex.EncodeToString(sum[:])[:16]+".json")
	if data, err := os.ReadFile(kept); err == nil {
		var b sunBody
		if json.Unmarshal(data, &b) == nil && b.check() == "" {
			return &b, nil
		}
	}
	line, err := runEngine(engine, file, "kosi_sun", sunAsk)
	if err != nil {
		return nil, err
	}
	var b sunBody
	if err := json.Unmarshal([]byte(line), &b); err != nil {
		return nil, fmt.Errorf("could not read Kosika's sun: %v", err)
	}
	if problem := b.check(); problem != "" {
		return nil, fmt.Errorf("Kosika's sun is not usable: %s", problem)
	}
	if data, err := json.Marshal(&b); err == nil {
		_ = os.MkdirAll(keepDir, 0o755)
		_ = os.WriteFile(kept, data, 0o644)
	}
	return &b, nil
}

// loadSun gets the sun from the engine here, then from Studio, whose sun has
// the helpers too. Until there is one Kosi is drawn as the line orb.
func (w *Window) loadSun(st *studio) {
	w.mu.Lock()
	have := w.sun.body != nil
	w.mu.Unlock()
	take := func(b *sunBody, err error) {
		if err != nil {
			return
		}
		w.mu.Lock()
		w.sun.body = b
		w.mu.Unlock()
		w.invalidate()
	}
	// the engine here first: Studio can take much longer the first time
	if e, sky := findEngine(w.opts.Engine), findCosmos(findOrb(w.opts.Orb)); !have && e != "" && sky != "" {
		// kosi_sun.kos sits beside kosi_cosmos.kos
		take(sunFromEngine(e, filepath.Join(filepath.Dir(sky), "kosi_sun.kos"), dataDir()))
	}
	if st != nil {
		take(sunFromStudio(st))
	}
}

// ------------------------------------------------------------ what Kosi does

// doing is what Kosi is really doing now, read from the ask itself.
func (w *Window) doing(t float64) int {
	switch {
	case w.question != nil || w.pending != nil:
		return sunWaiting
	case w.acting:
		return sunWorking
	case w.asking && len(w.liveSteps) > 0 && t >= w.stepShownAt(0):
		return sunWorking
	case w.asking:
		return sunThinking
	case w.ans != nil && t < w.ansAt:
		return sunThinking // the answer is here, the camera is still on its way
	case w.ans != nil && t < math.Max(w.revealEnd(), w.ansAt+4):
		return sunAnswering
	case strings.TrimSpace(w.ed.Text()) != "":
		return sunListening
	}
	return sunResting
}

// used says which helpers took part in the answer now on screen.
func (w *Window) used(helper string) bool {
	if w.ans == nil {
		return false
	}
	for _, h := range w.ans.Helpers {
		if strings.EqualFold(h.Title, helper) {
			return true
		}
	}
	return false
}

// ---------------------------------------------------------------- moving it

const skinPoints = 15000

// kosiSun is the sun as the window keeps it from one frame to the next.
type kosiSun struct {
	body    *sunBody
	skin    []skinPoint
	skinOf  *body // the body the skin was spread over
	field   sunField
	seen    []seenPoint
	form    [sunForms]float64 // how much of each shape the halo has now
	busy    float64           // 0 resting .. 1 doing something
	lit     []float64         // how strongly each helper shines
	spun    float64           // how far the sun has turned
	clock   float64           // the sun's own time, which stands still when motion is off
	still   bool
	moving  bool
	level   int     // which of skinLevels this computer draws in time
	cost    float64 // seconds one picture takes, evened out
	since   int     // pictures since the level last changed
	wait    int     // how many to wait before trying a finer level
	climbed bool    // the last change was to a finer level
}

// seenPoint is a point of the surface on screen; r is 0 when it is not seen.
type seenPoint struct{ x, y, z, power, r float64 }

// skinPoint is one point of the surface: where it sits in its cell.
type skinPoint struct {
	cell, edge int
	a, b       float64 // how far along the cell's two walls
	ball       vec3    // its place on the sphere
	own        float64 // 0..1, its own number
}

// spread puts n points evenly over the sphere and finds the place of each in
// its cell, which it keeps in every form, so one form can melt into another.
func spread(b *body, n int) []skinPoint {
	cells := b.Shapes[0].Cells
	out := make([]skinPoint, 0, n)
	for i := 0; i < n; i++ {
		k := float64(i) + 0.5
		y := 1 - 2*k/float64(n)
		r, a := math.Sqrt(1-y*y), k*2.399963229728653
		p := vec3{r * math.Cos(a), y, r * math.Sin(a)}
		s := skinPoint{cell: -1, ball: p, own: math.Mod(k*0.7548776662, 1)}
		near := math.Inf(-1)
		for c := range cells {
			if d := dot3(p, toVec(cells[c].C)); d > near {
				near, s.cell = d, c
			}
		}
		// the wall of the cell the point looks out through
		ring, mid, best := cells[s.cell].Ring, toVec(cells[s.cell].C), math.Inf(-1)
		for e := range ring {
			u, v := toVec(ring[e]), toVec(ring[(e+1)%len(ring)])
			all := dot3(mid, cross(u, v))
			if all == 0 {
				continue
			}
			k, a, b := dot3(p, cross(u, v))/all, dot3(mid, cross(p, v))/all, dot3(mid, cross(u, p))/all
			if low := math.Min(k, math.Min(a, b)); low > best {
				k, a, b = math.Max(0, k), math.Max(0, a), math.Max(0, b)
				if sum := k + a + b; sum > 0 {
					best, s.edge, s.a, s.b = low, e, a/sum, b/sum
				}
			}
		}
		out = append(out, s)
	}
	return out
}

func cross(a, b vec3) vec3 {
	return vec3{a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]}
}

// on is where the point is in one form.
func (s *skinPoint) on(shape gshape) vec3 {
	c := &shape.Cells[s.cell]
	p, q := c.Ring[s.edge], c.Ring[(s.edge+1)%len(c.Ring)]
	k := 1 - s.a - s.b
	return vec3{k*c.C[0] + s.a*p[0] + s.b*q[0], k*c.C[1] + s.a*p[1] + s.b*q[1], k*c.C[2] + s.a*p[2] + s.b*q[2]}
}

// tick moves the sun on by dt toward what Kosi is doing.
func (s *kosiSun) tick(dt, think float64, doing int, lit func(string) bool) {
	want := doing
	if want >= sunForms {
		want = sunListening
	}
	quick := math.Min(1, dt*2.6)
	if s.still {
		quick = 1 // the shape still says what Kosi does, without the flight
	} else {
		s.clock += dt
		s.spun += dt * (0.13 + 0.3*think)
	}
	s.moving = false
	toward := func(v *float64, to float64) {
		if math.Abs(to-*v) > 0.002 {
			*v += (to - *v) * quick
			s.moving = true
		} else {
			*v = to
		}
	}
	for k := range s.form {
		to := 0.0
		if k == want {
			to = 1
		}
		toward(&s.form[k], to)
	}
	busy := 1.0
	if want == sunResting {
		busy = 0
	}
	toward(&s.busy, busy)
	if s.body == nil {
		return
	}
	if len(s.lit) != len(s.body.Moons) {
		s.lit = make([]float64, len(s.body.Moons))
	}
	for i, name := range s.body.Helpers {
		to := 0.0
		if lit(name) {
			to = 1
		}
		toward(&s.lit[i], to)
	}
}

// settle puts the sun straight into what Kosi does, for a picture.
func (s *kosiSun) settle(doing int, lit func(string) bool) {
	was := s.still
	s.still = true
	s.tick(0, 0, doing, lit)
	s.still = was
}

// skinLevels is how many points the surface may have, finest first. Each has
// its own even spread: leaving points out of one spread drew stripes.
var skinLevels = [...]int{skinPoints, 11000, 8000, 5500}

// sunTime is how long one picture of the sun may take: with it a frame at
// rest still fits in restFrame on the laptop it was tried on.
const sunTime = 0.014

// paced draws fewer points where a picture takes too long, and tries more
// again once there is time for them. A computer is often busy just as the
// window opens, so the first pictures must not decide it for good; a try that
// fails makes the next one wait twice as long, so the sun does not flicker.
func (s *kosiSun) paced(took time.Duration) {
	s.cost += (took.Seconds() - s.cost) * 0.1
	s.since++
	switch {
	case s.cost > sunTime && s.level < len(skinLevels)-1:
		if s.climbed && s.since < s.wait {
			s.wait = min(2*s.wait, 20000)
		}
		s.level++
		s.climbed, s.since, s.cost = false, 0, sunTime/2
	case s.level > 0 && s.since > max(s.wait, 90) &&
		s.cost*float64(skinLevels[s.level-1])/float64(skinLevels[s.level]) < 0.85*sunTime:
		s.wait = max(s.wait, 90)
		s.level--
		s.climbed, s.since, s.cost = true, 0, sunTime/2
	}
}

// ready says whether there is a sun to draw.
func (s *kosiSun) ready(b *body) bool {
	if !golden || s.body == nil || b == nil {
		return false
	}
	if n := skinLevels[s.level]; s.skinOf != b || len(s.skin) != n {
		s.skin, s.skinOf = spread(b, n), b
	}
	return len(s.skin) > 0
}

// ---------------------------------------------------------------- drawing it

const sunCam = 5.2 // how far the camera is, in the orb's radius

// sunView is where the sun is on screen.
type sunView struct {
	CX, CY, R float64 // R is the orb's radius in pixels
	Skin      float64 // the sun's radius, a share of R
	Halo      float64 // the halo's
	Orbits    float64 // how wide the orbits are, a share of the sun's radius
	Moons     float64 // 0..1, how much of the helpers shows
	PX        float64 // pixels for a dp
	turn      [9]float64
}

func (v *sunView) project(p vec3) (x, y, z, k float64) {
	m := &v.turn
	a := m[0]*p[0] + m[1]*p[1] + m[2]*p[2]
	b := m[3]*p[0] + m[4]*p[1] + m[5]*p[2]
	z = m[6]*p[0] + m[7]*p[1] + m[8]*p[2]
	k = sunCam / math.Max(0.6, sunCam-z)
	return v.CX + a*k*v.R, v.CY - b*k*v.R, z, k
}

// lean is the camera's turn: yaw round the upright, then pitch, then roll.
func lean(yaw, pitch, roll float64) [9]float64 {
	cy, sy, cp, sp, cr, sr := math.Cos(yaw), math.Sin(yaw), math.Cos(pitch), math.Sin(pitch), math.Cos(roll), math.Sin(roll)
	a := vec3{cy, 0, sy}
	b := vec3{sp * sy, cp, -sp * cy}
	c := vec3{-cp * sy, sp, cp * cy}
	var m [9]float64
	for i := 0; i < 3; i++ {
		m[i], m[3+i], m[6+i] = cr*a[i]-sr*b[i], sr*a[i]+cr*b[i], c[i]
	}
	return m
}

// place works out where the sun goes: where the orb was, and inside Kosi a
// small bright heart with the halo wide around the thoughts.
func (s *kosiSun) place(fr frame, inside, W, H, px float64) sunView {
	in := ease(inside)
	r := lerp(fr.Radius, math.Min(fr.Radius, 0.44*math.Min(W, H)), in)
	v := sunView{CX: fr.Center.X, CY: fr.Center.Y, R: r, PX: px, Moons: 1 - ease(inside*2)}
	v.Skin = lerp(lerp(0.8, 0.7, ease(s.busy)), 0.2, in)
	v.Halo = lerp(lerp(0.8*s.body.Halo, 1.08, ease(s.busy)), 1, in)
	wide := 1.0
	for _, way := range s.body.Ways {
		wide = math.Max(wide, way[0]*1.12)
	}
	v.Orbits = math.Min(1, math.Max(0.5, (W/2-16*px)/(wide*0.8*r)))
	return v
}

// paint draws the sun. from, to and morph are Kosi's forms, as for the orb.
func (s *kosiSun) paint(ops *op.Ops, b *body, v view, at sunView, stage image.Rectangle) {
	began := time.Now()
	defer func() { s.paced(time.Since(began)) }()
	reach := at.R * 1.5
	box := image.Rect(int(at.CX-reach), int(at.CY-reach), int(at.CX+reach), int(at.CY+reach))
	if at.Moons > 0.01 && len(s.body.Ways) > 0 {
		wide := 0.0
		for _, way := range s.body.Ways {
			wide = math.Max(wide, way[0])
		}
		x := (wide*0.8*at.Orbits*1.2 + 0.25) * at.R
		box = box.Union(image.Rect(int(at.CX-x), box.Min.Y, int(at.CX+x), box.Max.Y))
	}
	if box = box.Intersect(stage); box.Dx() < 8 || box.Dy() < 8 {
		return
	}
	f := &s.field
	f.fit(box)
	// the ball is solid: no star shines through its darker folds
	solid := 0.0
	if b.Shapes[clampIndex(v.From, len(b.Shapes))].Name == "sphere" {
		solid += 1 - ease(v.Morph)
	}
	if b.Shapes[clampIndex(v.To, len(b.Shapes))].Name == "sphere" {
		solid += ease(v.Morph)
	}
	dot(ops, at.CX, at.CY, at.R*at.Skin*0.95, color.NRGBA{R: 16, G: 7, B: 3, A: uint8(245 * solid)})
	at.turn = lean(0.28*math.Sin(s.clock*0.12), 0.1, -0.15)
	s.paintSkin(f, b, v, &at)
	s.paintHalo(f, &at)
	s.paintArches(f, &at)
	if at.Moons > 0.01 {
		s.paintHelpers(f, &at)
	}
	f.show(ops)
}

// paintSkin is the molten surface.
func (s *kosiSun) paintSkin(f *sunField, b *body, v view, at *sunView) {
	from, to := &b.Shapes[clampIndex(v.From, len(b.Shapes))], &b.Shapes[clampIndex(v.To, len(b.Shapes))]
	m := ease(v.Morph)
	round := func(shape *gshape) bool { return shape.Name == "sphere" }
	cs, sn := math.Cos(s.spun), math.Sin(s.spun)
	t := s.clock
	n := len(s.skin)
	// what one point covers grows as there are fewer of them
	size := 0.025 * at.R * at.Skin / 0.8 * math.Sqrt(float64(skinPoints)/float64(max(1, n)))
	size = math.Max(size, 1.1*at.PX)
	heave := 0.05 * (1 + 0.6*v.Thinking)
	if cap(s.seen) < n {
		s.seen = make([]seenPoint, n)
	}
	pts := s.seen[:n]
	ball := round(from) && round(to)
	work := func(i int) {
		q := &s.skin[i]
		pts[i].r = 0
		if ball { // the far side of a ball is never seen, so it costs nothing
			p := vec3{q.ball[0]*cs + q.ball[2]*sn, q.ball[1], -q.ball[0]*sn + q.ball[2]*cs}
			if at.turn[6]*p[0]+at.turn[7]*p[1]+at.turn[8]*p[2] < -0.05 {
				return
			}
		}
		var p vec3
		if m < 1 {
			if p = q.ball; !round(from) {
				p = q.on(*from)
			}
		}
		if m > 0 {
			to_ := q.ball
			if !round(to) {
				to_ = q.on(*to)
			}
			p = lerpVec(p, to_, m)
		}
		hot := molten(q.ball, t)
		p = scaleVec(p, at.Skin*(1+heave*hot))
		p[0], p[2] = p[0]*cs+p[2]*sn, -p[0]*sn+p[2]*cs
		x, y, z, k := at.project(p)
		pts[i] = seenPoint{x, y, z, 0.05 + 0.6*rise(-0.5, 0.95, hot) + 0.3*math.Pow(rise(0.25, 1.1, hot), 2), size * k * (0.8 + 0.5*q.own)}
	}
	split(n, func(from, to int) {
		for i := from; i < to; i++ {
			work(i)
		}
	})
	for i := range pts {
		if p := &pts[i]; p.r > 0 {
			f.cover(p.x, p.y, p.z)
		}
	}
	slack := 0.3 * at.Skin
	split(f.h, func(top, foot int) {
		for i := range pts {
			p := &pts[i]
			if p.r == 0 || f.behind(p.x, p.y, p.z, slack) {
				continue
			}
			// the edge is seen through more of them, so each gives less there
			face := 0.45 + 0.55*math.Max(0, math.Min(1, p.z/at.Skin))
			f.dotIn(top, foot, goldLight, p.x, p.y, p.r, p.power*face)
		}
	})
}

// molten is how hot the metal is at one place of the sphere now, about -1 to
// 1: the same slow folds as the web hologram's (std/hologram_lab.kos).
func molten(p vec3, t float64) float64 {
	x, y, z := p[0]*3.1, p[1]*3.1, p[2]*3.1
	x, y, z = x+0.9*math.Sin(y*1.3+t*0.5), y+0.9*math.Sin(z*1.3+t*0.5), z+0.9*math.Sin(x*1.3+t*0.5)
	x, y, z = x+0.6*math.Sin(z*2.3-t*0.8), y+0.6*math.Sin(x*2.3-t*0.8), z+0.6*math.Sin(y*2.3-t*0.8)
	return 0.5 * (math.Sin(x+y)*0.6 + math.Sin(z*1.9+x-t*0.3)*0.7 + math.Sin(y*3.7-z*2.1)*0.5)
}

// rise goes smoothly from 0 at a to 1 at b.
func rise(a, b, v float64) float64 { return ease((v - a) / (b - a)) }

// paintHalo is the shape that says what Kosi does.
func (s *kosiSun) paintHalo(f *sunField, at *sunView) {
	b := s.body
	t := s.clock
	hear, say := s.form[sunListening], s.form[sunAnswering]
	settled := 0.0
	for _, w := range s.form {
		settled = math.Max(settled, w)
	}
	loose := 1 - settled
	size := math.Max(0.95*at.PX, 0.0085*at.R)
	full := lerp(0.34, 0.8, ease(s.busy))
	for echo := 0; echo < 3; echo++ {
		turn := s.spun*0.8 + 1.1*loose + 0.03*float64(echo)*float64(1-2*(echo%2))
		cs, sn := math.Cos(turn), math.Sin(turn)
		wide := at.Halo * (1 - 0.035*float64(echo))
		for i := range b.Forms[0] {
			var x, y, z, br float64
			for k, w := range s.form {
				if w > 0.001 {
					p := b.Forms[k][i]
					x, y, z, br = x+w*p[0], y+w*p[1], z+w*p[2], br+w*p[3]
				}
			}
			// a ripple runs down it while it listens, its bands move like a
			// voice while it answers
			r := wide * (1 + 0.015*math.Sin(t*1.1+3*y) + 0.05*hear*math.Sin(11*y-6*t))
			if say > 0.01 {
				r *= 1 + 0.12*say*math.Sin(9*y+7*t)*math.Sin(3.1*t+4*y)
			}
			x, y, z = x*r, y*r, z*r
			x, z = x*cs+z*sn, -x*sn+z*cs
			sx, sy, depth, k := at.project(vec3{x, y, z})
			power := br * full * (0.35 + 0.65*math.Max(0, math.Min(1, (depth+1)/2)))
			if f.behind(sx, sy, depth, 0.05) {
				power *= 0.05
			}
			f.dot(goldLight, sx, sy, size*k, power)
		}
	}
}

// paintArches is the fire that leaps from the sun's edge, light running along
// each arch.
func (s *kosiSun) paintArches(f *sunField, at *sunView) {
	const dots = 64
	cs, sn := math.Cos(s.spun), math.Sin(s.spun)
	for l, a := range s.body.Arches {
		for i := 0; i < dots; i++ {
			u := float64(i) / dots
			c, d := math.Cos(2*math.Pi*u), math.Sin(2*math.Pi*u)
			p := scaleVec(vec3{a[0] + c*a[3] + d*a[6], a[1] + c*a[4] + d*a[7], a[2] + c*a[5] + d*a[8]}, at.Skin)
			p[0], p[2] = p[0]*cs+p[2]*sn, -p[0]*sn+p[2]*cs
			x, y, z, k := at.project(p)
			if f.behind(x, y, z, 0.02) {
				continue
			}
			run := math.Mod(u+float64(l)*0.071-s.clock*0.22, 1)
			if run < 0 {
				run++
			}
			f.dot(goldLight, x, y, 1.05*k*at.PX, 0.22+0.75*math.Pow(run, 6))
		}
	}
}

// paintHelpers is a small sphere for every helper on its orbit; one that took
// part in the answer on screen shines.
func (s *kosiSun) paintHelpers(f *sunField, at *sunView) {
	b, t := s.body, s.clock
	sun := 0.8 // the orbits keep their size while the sun draws itself in
	tip := func(way []float64, x, y, z float64) vec3 {
		return vec3{way[3]*x + way[4]*y + way[5]*z, way[6]*x + way[7]*y + way[8]*z, way[9]*x + way[10]*y + way[11]*z}
	}
	drawn := map[float64]bool{}
	for i, way := range b.Ways {
		orbit := way[0] * sun * at.Orbits
		if !drawn[way[0]] {
			drawn[way[0]] = true
			n := int(orbit * at.R * 1.6)
			for j := 0; j < n; j++ {
				a := 2 * math.Pi * float64(j) / float64(n)
				x, y, z, _ := at.project(tip(way, 0, orbit*math.Cos(a), orbit*math.Sin(a)))
				if f.behind(x, y, z, 0.02) {
					continue
				}
				run := math.Mod(float64(j)/float64(n)-t*0.05+100, 1)
				f.dot(goldLight, x, y, 0.8*at.PX, (0.2+0.6*math.Pow(run, 9))*at.Moons)
			}
		}
		lit := 0.0
		if i < len(s.lit) {
			lit = s.lit[i]
		}
		// the hologram's clock: one turn a minute is 6 degrees a second
		a := (way[1] + way[2]*t*6) * math.Pi / 180
		mid := tip(way, 0, orbit*math.Cos(a), orbit*math.Sin(a))
		spin := t * 0.9 * (1 + lit)
		cs, sn := math.Cos(spin+float64(i)), math.Sin(spin+float64(i))
		grow := sun * (1 + 0.35*lit)
		for _, p := range b.Moons[i] {
			q := vec3{(p[0]*cs + p[2]*sn) * grow, p[1] * grow, (-p[0]*sn + p[2]*cs) * grow}
			x, y, z, k := at.project(vec3{mid[0] + q[0], mid[1] + q[1], mid[2] + q[2]})
			if f.behind(x, y, z, 0.02) {
				continue
			}
			f.dot(cyanLight, x, y, 1.15*k*at.PX, (0.75+0.75*lit)*p[3]*at.Moons*(0.55+0.45*math.Min(1.2, k)))
		}
	}
}

// ------------------------------------------------------------ motion on, off

func motionFile() string { return filepath.Join(dataDir(), "motion.txt") }

// savedStill says whether the sun should stand still: as chosen last, and
// otherwise as this computer's own setting asks.
func savedStill() bool {
	if b, err := os.ReadFile(motionFile()); err == nil {
		return strings.TrimSpace(string(b)) == "off"
	}
	return lessMotion()
}

func saveStill(still bool) {
	word := "on"
	if still {
		word = "off"
	}
	_ = os.MkdirAll(dataDir(), 0o755)
	_ = os.WriteFile(motionFile(), []byte(word+"\n"), 0o644)
}

// doingWord is what the status bar says Kosi is doing, and its colour: amber
// only where Kosi waits for you.
func doingWord(doing int) (string, color.NRGBA) {
	if doing == sunWaiting {
		return doingWords[doing], amber
	}
	return doingWords[doing], fade(white, 0.7)
}
