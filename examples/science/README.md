# Kosika Science

These examples are offline Kosika programs. They return scientific or geometric data. They do not install the editor UI, make a physical projection, or configure a model connection.

## Closed Basin

`closed_basin.kos` advances 2D shallow water on a 32 × 24 grid with a finite-volume Rusanov flux and reflective walls. Its frames include water elevation and horizontal velocity, volume, peak speed, CFL estimate and minimum water depth. Animation and optical shading belong to the viewer. This coarse model excludes surface tension, spray, turbulent and vertical flow.

```powershell
kosika test examples/science/closed_basin.kos
kosika run examples/science/closed_basin.kos --max-function-calls 1000000 --json
```
