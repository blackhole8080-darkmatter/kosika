# Kosika Science

These examples are offline Kosika programs. They return scientific or geometric data. They do not install the editor UI, make a physical projection, or configure a model connection.

## Closed Basin

`closed_basin.kos` advances 2D shallow water on a 32 × 24 grid with a finite-volume Rusanov flux and reflective walls. Its frames include water elevation and horizontal velocity, volume, peak speed, CFL estimate and minimum water depth. Animation and optical shading belong to the viewer. This coarse model excludes surface tension, spray, turbulent and vertical flow.

```powershell
kosika test examples/science/closed_basin.kos
kosika run examples/science/closed_basin.kos --max-function-calls 1000000 --json
```

## Equation Bench and Lumen geometry

`algebra.kos` solves a real quadratic, checks the returned roots by substitution and provides 101 points for its curve. The bounded agent workflow is responsible for validating external coefficients (nonzero leading coefficient, integers from -12 to 12); the math example itself assumes nonzero `a`. `projector.kos` produces the spherical mesh and guide rings. `orbs.kos` returns a woven knot and a petal orb in 13 sampled deformation phases. The viewer interpolates coordinates and draws the light.

```powershell
kosika test examples/science/algebra.kos
kosika test examples/science/projector.kos
kosika test examples/science/orbs.kos
kosika run examples/science/orbs.kos --max-function-calls 500000 --json
```
