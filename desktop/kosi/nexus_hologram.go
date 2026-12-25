package kosi

// Nexus on screen: a large sphere of light that takes another form for each
// thing Nexus does, and a small sphere for each of Studio's parts on two
// orbits around it. Kosika works out the shapes
// (kosika/app_assets/nexus_hologram.kos, from std/hologram.kos); this file
// moves them and adds their light to the field.

import (
	"fmt"
	"math"
)

// holoBody is what nexus_hologram.kos gives. A point is [x, y, z, brightness]
// in a ball of radius 1.
type holoBody struct {
	Forms    [][][]float64 `json:"forms"` // at rest, listening, thinking, building, answering
	Orbs     [][][]float64 `json:"orbs"`  // one for each part
	Ways     [][]float64   `json:"ways"`  // orbit radius, angle, size, tilt
	Problems []string      `json:"problems"`
	Error    string        `json:"error,omitempty"`

	nodes  []int    // the points of the large sphere that shine more
	nodeAt []int    // for each point, its place in nodes, or -1
	links  [][2]int // which of the nodes are joined, by their place in nodes
}

// The forms of the large sphere.
const (
	atRest = iota
	listening
	thinking
	building
	answering
	holoForms
)

func holoAsk() string {
	return fmt.Sprintf(`{"o":{"orbs":%d,"points":4200,"small":300,"seed":11}}`, len(partNames))
}

func (b *holoBody) check() string {
	switch {
	case b.Error != "":
		return b.Error
	case len(b.Problems) > 0:
		return b.Problems[0]
	case len(b.Forms) != holoForms || len(b.Forms[0]) == 0:
		return fmt.Sprintf("Kosika gave %d forms, not %d", len(b.Forms), holoForms)
	case len(b.Orbs) != len(partNames) || len(b.Ways) != len(partNames):
		return fmt.Sprintf("Kosika gave %d spheres for %d parts", len(b.Orbs), len(partNames))
	}
	for _, f := range b.Forms {
		if len(f) != len(b.Forms[0]) {
			return "the forms do not have the same number of points"
		}
	}
	for _, shapes := range [][][][]float64{b.Forms, b.Orbs, {b.Ways}} {
		for _, points := range shapes {
			for _, p := range points {
				if len(p) != 4 {
					return "a point does not have 4 numbers"
				}
			}
		}
	}
	return ""
}

// nodeEvery is how many points there are for each node.
const nodeEvery = 17

// join picks the nodes of the large sphere and joins each to its nearest two,
// so that at rest it is a net and not only a cloud. It is done once.
func (b *holoBody) join() {
	if b.nodeAt != nil {
		return
	}
	rest := b.Forms[atRest]
	b.nodeAt = make([]int, len(rest))
	for i := range rest {
		b.nodeAt[i] = -1
		if grain(i+3000)*nodeEvery < 1 { // scattered, not in step with the shape
			b.nodeAt[i] = len(b.nodes)
			b.nodes = append(b.nodes, i)
		}
	}
	seen := map[[2]int]bool{}
	for i, n := range b.nodes {
		one, two, d1, d2 := -1, -1, 0.5, 0.5 // no link is longer than this
		for j, m := range b.nodes {
			if i == j {
				continue
			}
			p, q := rest[n], rest[m]
			switch d := math.Sqrt((p[0]-q[0])*(p[0]-q[0]) + (p[1]-q[1])*(p[1]-q[1]) + (p[2]-q[2])*(p[2]-q[2])); {
			case d < d1:
				one, two, d1, d2 = j, one, d, d1
			case d < d2:
				two, d2 = j, d
			}
		}
		for _, j := range []int{one, two} {
			if l := [2]int{min(i, j), max(i, j)}; j >= 0 && !seen[l] {
				seen[l] = true
				b.links = append(b.links, l)
			}
		}
	}
}

// holoView is everything that moves the hologram from one frame to the next.
type holoView struct {
	Time, Turned, Spun float64
	Yaw, Pitch         float64 // added by dragging
	Near               float64 // 0 all of it in view, 1 close to the large sphere
	Wide               float64 // how wide the orbits are, 0..1: what the stage has room for
	Boot               float64 // 0 nothing there yet, 1 all of it
	Form               [holoForms]float64
	Think              float64
	CX, CY, R          float64   // the large sphere on screen
	MX, MY, Reach      float64   // the pointer, and how far it pushes; Reach 0 for none
	Shares             []float64 // the readings round the sphere, 0..1, below 0 not known
	Lit                []float64 // how strongly each part is lit
	PX                 float64   // pixels for a dp
}

const holoCam = 7.0 // how far the camera is from the middle

// turn takes a point of the room to where the camera sees it, from a little
// above.
func (v *holoView) turn(p vec3) vec3 {
	cy, sy := math.Cos(v.Yaw), math.Sin(v.Yaw)
	x, z := p[0]*cy+p[2]*sy, -p[0]*sy+p[2]*cy
	a := 0.3 + 0.03*math.Sin(v.Time*0.3) + v.Pitch
	cp, sp := math.Cos(a), math.Sin(a)
	return vec3{x, p[1]*cp - z*sp, p[1]*sp + z*cp}
}

// project gives the place on screen, the depth and how much nearer than the
// middle it looks.
func (v *holoView) project(p vec3) (x, y, z, k float64) {
	q := v.turn(p)
	k = holoCam / math.Max(0.8, holoCam-q[2])
	return v.CX + q[0]*k*v.R, v.CY - q[1]*k*v.R, q[2], k
}

// place is where a part's sphere is in the room, and its radius.
func (v *holoView) place(way []float64, i int) (vec3, float64) {
	dir := 1.0
	if way[0] > 2 {
		dir = -0.6
	}
	a := (way[1] + v.Turned*1.5*dir) * math.Pi / 180
	r := way[0] * lerp(0.79, 1, v.Wide) * (1 + 0.9*ease(v.Near)) * lerp(1.7, 1, stage(v.Boot, 0.2, 0.9))
	tilt := way[3] * math.Pi / 180
	x, z := r*math.Cos(a), r*math.Sin(a)
	return vec3{x, x*math.Sin(tilt) + 0.04*math.Sin(v.Time*0.8+float64(i)*1.9), z}, way[2] * lerp(0.9, 1, v.Wide)
}

// fit gives the largest hologram a stage takes, with its name lines.
func (v *holoView) fit(x0, y0, x1, y1 float64) {
	const far, less = 2.42, 0.79 // the far orbit, and what is left of it at its narrowest
	high, half := math.Max(1, (y1-y0)/2.72), (x1-x0)/2
	v.Wide = share((half/high/1.08 - 0.36 - far*less) / (far * (1 - less)))
	// wide orbits come lower in front, so they need more height
	high = math.Max(1, (y1-y0)/lerp(2.72, 3.25, v.Wide))
	v.R = math.Max(0, math.Min(high, half/1.08/(far*lerp(less, 1, v.Wide)+0.36)))
	v.CX, v.CY = (x0+x1)/2, y0+(y1-y0)*lerp(0.47, 0.42, v.Wide)
	v.R *= 1 + 0.75*ease(v.Near)
}

// spot is a part's sphere on screen.
type spot struct{ X, Y, R, Z float64 }

func (v *holoView) spots(b *holoBody) []spot {
	out := make([]spot, len(b.Ways))
	for i, way := range b.Ways {
		at, r := v.place(way, i)
		x, y, z, k := v.project(at)
		out[i] = spot{x, y, r * k * v.R, z}
	}
	return out
}

// spotAt is the nearest sphere under (x, y), the one in front if two are, or
// -1.
func spotAt(spots []spot, x, y, more float64) int {
	at, z := -1, math.Inf(-1)
	for i, s := range spots {
		if math.Hypot(x-s.X, y-s.Y) <= s.R+more && s.Z > z {
			at, z = i, s.Z
		}
	}
	return at
}

// grain is a number in 0..1 for each point, the same every frame.
func grain(i int) float64 {
	x := math.Sin(float64(i)*12.9898+4.1) * 43758.5453
	return x - math.Floor(x)
}

// paintHologram adds the whole hologram to the field.
func paintHologram(f *field, b *holoBody, v *holoView) []spot {
	spots := v.spots(b)
	f.glow(v.CX, v.CY, v.R*(1.5+0.25*v.Think), (0.05+0.05*v.Think)*v.Boot)
	paintBase(f, v)
	paintTracks(f, b, v)
	paintSphere(f, b, v, spots)
	for i := range b.Orbs {
		paintOrb(f, b, v, i, spots[i])
	}
	return spots
}

// paintSphere is the large one.
func paintSphere(f *field, b *holoBody, v *holoView, spots []spot) {
	var front []spot // the small spheres before it, which it shines through less
	for _, s := range spots {
		if s.Z > 0.3 && math.Hypot(s.X-v.CX, s.Y-v.CY) < v.R+s.R {
			front = append(front, s)
		}
	}
	settled := 0.0
	for _, w := range v.Form {
		settled = math.Max(settled, w)
	}
	loose := 1 - settled // on its way from one form to another
	scan := 1.3 - math.Mod(v.Time*0.36, 2.6)
	spin := v.Spun + 1.2*loose
	cs, sn := math.Cos(spin), math.Sin(spin)
	lean := 0.5 * v.Form[thinking] * math.Sin(v.Spun*0.7)
	cl, sl := math.Cos(lean), math.Sin(lean)
	hear, say := v.Form[listening], v.Form[answering]
	come := stage(v.Boot, 0, 0.75)
	b.join()
	net := make([]struct{ x, y, power, far float64 }, len(b.nodes))
	for i := range b.Forms[0] {
		var x, y, z, br float64
		for k, w := range v.Form {
			if w > 0.001 {
				p := b.Forms[k][i]
				x, y, z, br = x+w*p[0], y+w*p[1], z+w*p[2], br+w*p[3]
			}
		}
		g := grain(i)
		// it breathes; while it listens a ripple runs down it, and while it
		// answers its bands move like a voice
		r := 1 + 0.018*math.Sin(v.Time*1.1+3*y) + 0.012*math.Sin(v.Time*2.3+7*x)
		r += 0.05 * hear * math.Sin(11*y-6*v.Time)
		if say > 0.01 {
			r += 0.2 * say * math.Sin(9*y+7*v.Time) * math.Sin(3.1*v.Time+4*y)
		}
		r += loose * 0.35 * (g - 0.35)
		if come < 1 {
			r += (1 - come) * (0.6 + 2.6*g)
		}
		x, y, z = x*r, y*r, z*r
		x, z = x*cs+z*sn, -x*sn+z*cs
		y, z = y*cl-z*sl, y*sl+z*cl
		sx, sy, depth, k := v.project(vec3{x, y, z})
		power := br * (0.2 + 0.5*share((depth+1)/2)) * (0.75 + 0.25*math.Sin(v.Time*(1+2*g)+40*g))
		if d := (y - scan) / 0.05; d > -3 && d < 3 {
			power *= 1 + 1.6*math.Exp(-d*d)
		}
		size := (1.1 + 0.9*br*g) * k * v.PX * math.Max(0.8, v.R/(190*v.PX))
		for _, s := range front {
			if dx, dy := sx-s.X, sy-s.Y; dx*dx+dy*dy < 1.1*s.R*s.R {
				power *= 0.22
				break
			}
		}
		if v.Reach > 0 { // the points move aside for the pointer
			dx, dy := sx-v.MX, sy-v.MY
			if d := math.Hypot(dx, dy); d < v.Reach && d > 0.5 {
				u := 1 - d/v.Reach
				sx, sy = sx+dx/d*u*u*0.4*v.Reach, sy+dy/d*u*u*0.4*v.Reach
				power *= 1 + 1.4*u
			}
		}
		power *= (1 + 0.35*v.Think) * (0.15 + 0.85*come)
		if at := b.nodeAt[i]; at >= 0 {
			// a node twinkles, and shines in its own small glow
			shine := power * (0.7 + 0.6*g)
			f.dot(sx, sy, 2.6*size, 0.3*shine)
			f.dot(sx, sy, 1.7*size, 1.5*shine)
			n := &net[at]
			n.x, n.y, n.power, n.far = sx, sy, power, math.Sqrt(x*x+y*y+z*z)
			continue
		}
		f.dot(sx, sy, size, power)
	}
	// the net holds while the sphere is at rest, and lets go when
	// it takes another form
	hold := (v.Form[atRest] + 0.5*v.Form[listening]) * come * come
	if hold < 0.02 {
		return
	}
	for _, l := range b.links {
		p, q := net[l[0]], net[l[1]]
		f.line(p.x, p.y, q.x, q.y, 0.8*v.PX, 0.42*hold*math.Sqrt(p.power*q.power))
	}
	// spokes: a pulse of light runs out along each from the core
	for i := 0; i < len(net); i += 11 {
		n := net[i]
		if n.far < 0.7 {
			continue
		}
		f.line(v.CX+(n.x-v.CX)*0.24, v.CY+(n.y-v.CY)*0.24, n.x, n.y, 0.8*v.PX, 0.2*hold*(0.4+n.power))
		u := 0.24 + 0.76*math.Mod(v.Time*(0.18+0.14*grain(i))+grain(i+77), 1)
		f.dot(v.CX+(n.x-v.CX)*u, v.CY+(n.y-v.CY)*u, 2*v.PX, 0.9*hold*n.power)
	}
}

// paintOrb is one part's sphere, and the light it sends to the middle while
// it is in use.
func paintOrb(f *field, b *holoBody, v *holoView, i int, s spot) {
	up := stage(v.Boot, 0.25+0.4*float64(i)/float64(len(b.Orbs)), 0.6+0.4*float64(i)/float64(len(b.Orbs)))
	if up <= 0 || s.R < 3 {
		return
	}
	lit := math.Min(1, v.Lit[i])
	way := 1.0
	if i%2 == 1 {
		way = -1
	}
	spin := way*(v.Turned*0.3+float64(i)) + way*lit*v.Time*0.8
	cs, sn := math.Cos(spin), math.Sin(spin)
	tip := 0.35 * math.Sin(float64(i)*2.4)
	ct, st := math.Cos(tip), math.Sin(tip)
	if s.Z < 0 { // behind the large sphere it is only a shade
		if d := math.Hypot(s.X-v.CX, s.Y-v.CY); d < v.R {
			up *= 0.3
		}
	}
	r := s.R * (1 + 0.16*lit)
	near := share(0.55 + 0.2*s.Z)
	size := math.Max(0.8, s.R/46) * v.PX * (1 + 0.2*lit)
	if s.R/v.PX > 46 {
		size = v.PX * (1 + 0.2*lit)
	}
	for j, p := range b.Orbs[i] {
		x, z := p[0]*cs+p[2]*sn, -p[0]*sn+p[2]*cs
		y, z2 := p[1]*ct-z*st, p[1]*st+z*ct
		power := p[3] * (0.22 + 0.4*share((z2+1)/2)) * (0.45 + 0.55*near) * (1 + 1.1*lit)
		f.dot(s.X+x*r, s.Y-y*r, size*(0.85+0.4*grain(j)), power*up)
	}
	if lit > 0.02 {
		f.glow(s.X, s.Y, s.R*1.7, 0.1*lit*up)
	}
	if lit > 0.5 {
		// dots of light on a bent path to the middle
		mx, my := (s.X+v.CX)/2, (s.Y+v.CY)/2-0.35*v.R
		for j := 0; j < 34; j++ {
			u := math.Mod(float64(j)/34+v.Time*0.28, 1)
			q := 1 - u
			f.dot(q*q*s.X+2*q*u*mx+u*u*v.CX, q*q*s.Y+2*q*u*my+u*u*v.CY, 1.5*v.PX, 0.8*lit*math.Sin(math.Pi*u))
		}
	}
}

// paintTracks is what the small spheres run on, and the readings round the
// large one.
func paintTracks(f *field, b *holoBody, v *holoView) {
	up := stage(v.Boot, 0.3, 0.9)
	done := map[float64]bool{}
	for i, way := range b.Ways {
		if done[way[0]] {
			continue
		}
		done[way[0]] = true
		n := int(way[0] * 110)
		for j := 0; j < n; j++ {
			at, _ := v.place([]float64{way[0], float64(j) * 360 / float64(n), 0, way[3]}, i)
			at[1] = at[0] * math.Sin(way[3]*math.Pi/180)
			x, y, z, _ := v.project(at)
			power := 0.1 + 0.12*share(0.5+z/4)
			if j%10 == 0 {
				power *= 2.2
			}
			f.dot(x, y, 0.9*v.PX, power*up)
		}
	}
	// a ring of marks facing you, and on it one arc for each reading
	ring := func(r, deg, size, power float64) {
		a := deg * math.Pi / 180
		f.dot(v.CX+r*v.R*math.Sin(a), v.CY-r*v.R*math.Cos(a), size*v.PX, power*up)
	}
	for j := 0; j < 180; j++ {
		power := 0.14
		if j%15 == 0 {
			power = 0.55
		}
		ring(1.17, float64(j)*2+v.Turned*0.8, 0.9, power)
	}
	long := 360/math.Max(1, float64(len(v.Shares))) - 14
	for i, much := range v.Shares {
		from := float64(i)*(long+14) + 7 - (long+14)/2
		for d := 0.0; d < long; d += 1.6 {
			if much >= 0 && d < long*much {
				ring(1.24, from+d, 1.5, 0.75)
			} else {
				ring(1.24, from+d, 0.8, 0.13)
			}
		}
	}
}

// paintBase is where the hologram comes from: rings of light on the floor and
// dust rising from them.
func paintBase(f *field, v *holoView) {
	up := stage(v.Boot, 0, 0.4)
	floor := v.CY + 1.36*v.R
	for _, l := range [][3]float64{{0.34, 90, 0.75}, {0.5, 130, 0.32}, {0.72, 170, 0.2}, {0.4 + 0.7*math.Mod(v.Turned*0.16, 1), 150, 0.3 * (1 - math.Mod(v.Turned*0.16, 1))}} {
		for j := 0; j < int(l[1]); j++ {
			a := float64(j)/l[1]*2*math.Pi + v.Turned*0.1
			f.dot(v.CX+l[0]*v.R*math.Cos(a), floor+0.13*l[0]*v.R*math.Sin(a), 1.1*v.PX, l[2]*up)
		}
	}
	f.glow(v.CX, floor, 0.6*v.R, 0.05*up)
	for j := 0; j < 150; j++ {
		g, h := grain(j), grain(j+500)
		u := math.Mod(h+v.Turned*(0.05+0.07*g), 1)
		a := 2*math.Pi*grain(j+900) + 0.4*v.Turned*(g-0.5)
		r := (0.34 + 0.8*u) * math.Sqrt(g) * v.R
		f.dot(v.CX+r*math.Cos(a), floor-u*1.5*v.R+0.1*r*math.Sin(a), 0.95*v.PX, 0.5*math.Sin(math.Pi*u)*up)
	}
}
