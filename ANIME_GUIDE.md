# Kosika Anime

Kosika Anime is a part of the platform, like Kosika Maths and Kosika Designs.
You write **what happens**: who is in the scene, the mood, and the shots, each
in plain words. Kosika decides **how**: where people stand, how they move,
where the camera goes, the light and the look. It checks the request,
draws a storyboard with Kosika Designs, and films every shot.

It lives in `std/anime.kos` (both engines) and builds on Kosika Software
(`std/software.kos`, `software_ik.kos`, `software_moves.kos`) and the painted
renderer in `software/painted.js`.

## One command

```
node software/anime.mjs examples/anime/first_light.json first_light.mp4 960x540
```

This writes:

- `first_light.board.html`, the storyboard page (Kosika Designs, chalk palette)
- `first_light.shots/01.json` … one built shot per file, playable in
  `software/player.html`
- `first_light.mp4`, the whole episode

Options: `--shots 1,4-6` films only those shots; `--board-only` stops after
the storyboard. The script needs the Go engine (`kosika-native` on PATH, or
`KOSIKA_NATIVE=path`), Node with Playwright, and ffmpeg.

## A request

```json
{"episode": {
  "title": "Veer and the First Light",
  "logline": "On the last night before the riders come, ...",
  "mood": "dusk",
  "look": "painted",
  "cast": [{"name": "Veer", "look": "warrior"}, {"name": "Kiran", "look": "traveller"}],
  "shots": [
    {"name": "The orb wakes", "who": "Veer", "action": "raise_orb", "frame": "low_hero",
     "seconds": 8, "feel": "determined", "say": "Veer lifts the orb and it wakes."}
  ]
}}
```

The same request can be written in Kosika (see `examples/anime/first_light.kos`).

## Words Kosika knows today

| Field | Words |
|---|---|
| mood | `dusk`, `night` |
| look (episode) | `painted`, `comic`, `chalkboard` |
| look (character) | `warrior` or `traveller`, then optional character-kit words after a comma (below) |
| action | `stand`, `look_up`, `walk`, `run`, `point`, `hold_lantern`, `raise_orb`, `hold_orb`, `leap` |
| frame | `wide`, `medium`, `close`, `low_hero`, `over_shoulder`, `push_in`, `orbit`, `tracking` |
| feel | `calm`, `happy`, `joy`, `surprised`, `curious`, `determined`, `angry`, `sad`, `asleep` |

## The character kit

After the dress, a character's look can name the person, in words:
`"look": "warrior, broad, topknot, handlebar moustache, earrings, square jaw"`.
Kosika then sculpts that exact person as a mesh (`software/sculpt.js`) and
films them with the sculpted look's light and shadows.

| Slot | Words |
|---|---|
| build | broad, mighty, strong, lean, young, old |
| face | square jaw, narrow jaw, round face, high cheekbones, small/big/hooked nose, heavy brow |
| hair | long hair, short hair, topknot, braid, bald |
| beard | full beard, short beard, goatee, stubble, clean-shaven |
| moustache | thick (moustache), thin moustache, handlebar, no moustache |
| jewellery | earrings, necklace, armbands, headband, crown, nose ring, no jewellery |
| colours | fair/wheat/brown/dark/deep skin; red/saffron/indigo/white/black/green/gold sash |

## Checks (in plain words, before anything is drawn)

- the episode has a title, a known mood and look, and at least one character
- 1 to 14 shots; each shot lasts 2 to 20 seconds and has a name of 1 to 28 characters
- every shot is of someone in the cast, with a known action, frame and feel
- raising the orb takes at least 4 s, a leap at least 3 s
- a shot's sentence is at most 220 characters

A request with problems is refused with the list; nothing is filmed.

## Workflows

| Workflow | Input | Gives |
|---|---|---|
| `make` | `{"episode": request}` | the plan: shots, start times, problems |
| `storyboard` | `{"episode": request}` | a Kosika Designs page (timeline of shots) |
| `shoot` | `{"take": {"request": request, "shot": n}}` | one built shot (`scene`, `problems`), n from 1 |

```
kosika-native run kosika/std/anime.kos --workflow make --input request.json --json
```

Each shot is built in its own run, so every shot keeps the normal limit of
10,000 calls.

## Honest limits today

- One character on screen per shot. Two people in one frame comes next.
- The body is the 16-part rig. The 32-joint body, hands with fingers and glTF
  come later.
- Worlds are a fort floor, skyline, sky, stars and moon. No crowds, terrain,
  horses or riders yet.
- No sound, voices or lip sync.
- Rendering uses software OpenGL on the cloud: about 4 to 6 s a frame at
  960x540. A laptop's graphics chip is much faster.

## How new words get added

1. Add the word to its list (`an_actions`, `an_frames`, `an_moods`, `an_looks`).
2. Teach Kosika how to do it: moves in `an_moves`, props in `an_action_props`,
   camera rules in `an_camera`, world in `an_world`.
3. Add a test in `std/anime.kos`, copy the file to both `kosika/std` and
   `native/std`, and run the tests in both engines.
4. Film one shot with `--shots` and look at it before the word is used in an
   episode.

Planned words, in order: Designs drawings inside 3D (holograms); the 32-joint
body and glTF; crowds, terrain and riders; battle moves with cloth and hair;
cinematic camera and Blender export; and the agent film crew.

Every scene and character is original. Reference films guide the look only.
