# Kosika Software

A 3D animation studio inside Kosika. Kosika writes and checks the shot; the
GPU draws it.

![Kiran looks up](../docs/images/software/kiran-looks-up.gif)

*"Kiran looks up", milestone 1: a 10-second original short in the Kosika
chalkboard look. Every key, the camera and the props were written by Kosika
([examples/software/first_short.kos](../examples/software/first_short.kos));
the viewport below drew it.*

## How it fits together

| piece | what it does |
| --- | --- |
| [`kosika/std/software.kos`](../kosika/std/software.kos) | The scene format: parts on a skeleton, keyed tracks, camera keys, props, beats. Ready-made moves (`sw_walk`, `sw_stop`, `sw_look_up`, `sw_point`) and checks (`sw_problems`: unknown parts, keys outside the shot, impossible joint turns, a foot through the floor). |
| [`examples/software/first_short.kos`](../examples/software/first_short.kos) | The first short, as one Kosika file. |
| [`software/player.html`](player.html) | The viewport. WebGL2, no libraries, works offline. Draws chalkboard ink: silhouettes found every frame, hidden lines removed with a depth pass, faint guide rings, lines redrawn 12 times a second (on twos). Play, scrub, and record a WebM. |
| [`software/export.mjs`](export.mjs) | Exact frame-by-frame export to MP4 (Node, Playwright, ffmpeg). |

## Make the short

```
kosika-native run examples/software/first_short.kos --json > software/scene.json
```

Then open `software/player.html` from a local server (for example
`python -m http.server` in the repo, then
`http://localhost:8000/software/player.html`), or drop `scene.json` onto the
page. **Record video** saves a WebM. For an MP4 with every frame exact:

```
node software/export.mjs software/scene.json kiran.mp4 1920 1080
```

## Measured (2026-12-01)

- Kosika writes the whole shot (16 tracks, 726 keys, all checks) in about 0.8 s
  on the Go engine, inside the default run limits.
- The viewport exported 240 frames at 1920x1080 in about 32 s on a cloud
  machine with **software** OpenGL and no GPU. A laptop's graphics chip
  plays it live.
- The earlier all-Kosika renderer (`examples/software/rig.kos`) took about
  1.2 s per frame for a simpler figure with no hidden lines. Moving drawing to
  the GPU is what made this possible.

## Next

Toon shading and colour, halftone dots, inverse kinematics, glTF in and out,
a timeline editor in Studio, and the agent film crew (Writer, Storyboard,
Modeller, Rigger, Animator, Critic).
