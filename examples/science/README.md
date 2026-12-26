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

## Kosi and Nexus science workflow

`science-agents.kos` gives Kosi a bounded route and Nexus a bounded review. Each agent has an empty tool list and a one-step limit. A Kosika function computes the result and checks the root count and residuals before Nexus reviews. The workflow refuses an unsupported input or route, a failed measured check, or a review label that conflicts. The supplied models are fixtures for testing the handoff, not live inference.

```powershell
kosika test examples/science/science-agents.kos --with-imports
kosika run examples/science/science-agents.kos --workflow science --input examples/science/science-agent-sample.json --model-fixture examples/science/science-agent-fixture.json --json
```

Repeat the run with `science-agent-conflict.json` instead. It must fail with a review disagreement and no successful result.
