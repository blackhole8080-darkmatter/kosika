# Kosika Software experiments

Kosika Software is the plan for a 3D studio inside Kosika: agents build
models, rig them, animate them and render short scenes.

| file | what it shows |
| --- | --- |
| `rig.kos` | An 11-part figure on a skeleton walks in Kosika chalkboard lines. Forward kinematics, a walk cycle and a perspective camera, all in Kosika. |
| `long_duel.kos` | "The long duel": a 29-second sword fight in grey, written as 21 beats in words that Kosika reads and keys by rules (no model). Every check Save runs passes, the blade check included, and the look is one word at the end so the art thread can style it without touching the motion. |
| `long_duel_dusk.kos` | "The long duel at dusk": the same fight with every key unchanged, dressed as a film: two characters, a city roof after rain with fires, flags and puddles, wind, dust, faces that act, 20 camera shots and the look "sandhya". Run it with `--max-function-calls 1000000` |

Run it with the Go engine (one second of animation, 24 frames):

```
echo {"ask":{"frames":24,"rings":6,"sides":12,"width":960,"height":640}} > rig.json
kosika-native run examples/software/rig.kos --json --input rig.json --max-function-calls 1000000
```

Measured on 2026-12-01: about 1.2 s per frame (about 1,300 projected points
a second). The same maths in browser JavaScript runs about 750 times faster,
and 24 frames is close to the 1,000,000 function-call ceiling of one run.
These numbers are why the renderer will move to the GPU, with Kosika
describing the scene.
