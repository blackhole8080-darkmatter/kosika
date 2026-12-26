# Claude changelog

One entry per task: date, what changed, tests run with counts, what is untested.

## 2026-12-26 · Arms that rest, and weight that stays on one leg

Changed: `std/software_stance.kos`, `std/software_steps.kos`, `software/life.js`, `examples/software/lamplight.kos`.

- In the standing poses, relaxed arms hang by the body with the elbow back, where they were held out.
- Two poses are new: `hands_behind` and `hands_in_front`.
- `sw_life` no longer pushes the hips over the other leg when a pose already has its weight on one. The
  two used to cancel, so the figure stood up straight.
- In a walk the arms swing forward and back, not out to the sides.

Tests: the 5 in `software_stance.kos` and 6 in `software_steps.kos`, and one each in the four scenes
that use them. The life test also measures that a poised figure keeps its leg and its feet.
Not tested: live playback on a laptop.

## 2026-12-26 · Houses, cedars, boulders, walls and meadows close to the characters

New: `software/country.js`, `examples/software/lamplight.kos`. Changed: `std/software.kos`,
`software/styles.js`, `software/player.html`, and the tools that load the player's files.

- `sw_house`, `sw_cedar`, `sw_rock`, `sw_stone_wall` and `sw_meadow` each grow a piece by rule from its
  size and a seed. A shot carries only those numbers.
- `sw_problems` checks their numbers and that none blocks the camera; `sw_path_problems` says when a
  figure walks through one.
- The film styles weather the stone, grain the wood, and move leaves and grass with the scene's wind.
  The pieces are sent to the graphics card once. The other looks show plain stand-ins.
- "Lamplight", 13 seconds, is an original scene that shows them.

Untested: live playback and its speed on a laptop. A piece cannot be moved by a track, and the editor
has no buttons to add one yet.

## 2026-12-25 · Drawn cloth folds, and country that runs on to the mountains

Changed: `software/styles.js`. New: `examples/software/first_snow.kos`. Film styles only.

- Cloth has folds drawn on it: a fan from the armpit, gathers at the elbow, waist, knee and shoe, and long
  folds down a skirt. They are shapes of their own, so they show in the shade, where cloth used to be flat.
- Embroidery and seams keep their own colour. The pen used to ink over some of them.
- Behind an open scene stand four ranges with lit and shaded faces, snow on the far one, mist between
  them and trees on the near one, and a plain with fields in front. Cities are as they were.
- "First Snow", 12 seconds, is an original scene that shows both.

Tests run: `tests/test_software_page.py`, `test_software_film.py`, `test_hash_stability.py`,
`test_std_name_clashes.py`; `first_snow.kos` on both engines. All six styles were checked by eye on stills.

Untested: live playback and its speed on a laptop. Folds do not change yet as an arm or a leg bends.

## 2026-12-25 · Skirts that cover a bent knee, and clearer light on faces

Changed: `software/styles.js`, `figure.js`, `player.html`, `wardrobe.js`, `tests/test_software_page.py`.
Film figures only; the grey, chalkboard and comic figures are as they were.

- A skirt, kurta or long coat now lies over a bent leg. Before, a raised knee came through the cloth.
  Trousers under a long garment lie flat, so they no longer show through its back.
- Shade on a face falls in clean steps with a crisp edge, and hair casts its shadow on the forehead.
- Eyes are darker above and brighter below, with highlights on the side the light comes from.
- Cheekbones run into the jaw. In three-quarter view the far one used to stick out.

Tests run: `tests/test_software_page.py`, 41, one of them new. No `.kos` file changed.
Skirts, faces and ten feelings were checked by eye on stills, in the styles sandhya and nagari.

Untested: live playback on a laptop, and very fast kicks in a skirt.

## 2026-12-25 · Slimmer shoulders, and a cloak that gives way to a sword

Changed: `software/figure.js`, `sculpt.js`, `wardrobe.js`, `styles.js`, `cloth.js`, `player.html`,
`tests/test_software_page.py`. Film figures only; the grey, chalkboard and comic figures are as they were.

- Shoulders were 30% of a figure's height. They are now about 27%, as on a person, and less for women.
  Broad warriors stay broader. Only the shoulder joint moves as the figure is drawn, so elbows,
  hands and swords stay exactly where the scene put them, and no saved key changes.
- Long hair lies on the shoulders, front or back, instead of going through them, also when the head turns.
- A cloak now gives way just before a quick sword and flies out again after it. Before, a cut faster than
  about 5 m/s went straight through. When a shot opens with a sword behind the back, the cloth now
  settles on the right side of it. With the slimmer shoulders it also bunches less.

Measured: a sword stood in the cloak in 72 of 16,464 moments of "The long duel", now in none. In 16
made-up cuts at 6 to 28 m/s it was 9.7% of the moments, now none.

Tests run: `tests/test_software_page.py` and `test_software_film.py`, 44, two of them new. No `.kos` file changed.

Untested: live playback on a laptop. Hair does not feel raised arms, only the shoulders and chest.

## 2026-12-25 · Kosi's window shows a sun of molten gold

Changed: in the gold look Kosi's body is now the hologram sun of `std/hologram_agents.kos`, worked
out by `kosika/app_assets/kosi_sun.kos` and painted by `desktop/kosi/sun.go`. Its halo takes the shape
of what Kosi is really doing, with a small sphere for every helper. The status bar says the state in a
word and Studio, Ollama and the router say on or off. Amber (now orange) is kept for "asks first" and
is no longer Kosi's gold. "Motion: off" stands the sun still. The white-line look keeps its orb.

Tests run: `go test ./kosi`, `tests/test_kosi_parts.py`, `kosi_sun.kos` on both engines.

Untested: a real screen, Windows by hand, and the laptop's speed (9 ms a picture on a cloud CPU).

## 2026-12-25 · A room where the agents talk

Changed: `kosika/app_assets/agent_room.kos` holds the rules, the reading and the page of the agents'
room, and `kosika/agent_room.py` lets any agent use it: `agent_room.say("Nexus", "...", to="Kosi")`.
Every message is one plain sentence or two, kept as files on this computer. Work without proof is
shown as not checked, keys and code are refused, and nobody but the person can sign as the person.
Kosi and Nexus's hand-offs and the helpers' reports now appear there by themselves. Two agents can
also talk a subject over on the local model. Studio shows it at `/room`, Kosi opens it on "agents'
room", and `kosika room read|say|inbox|talk` does the same in a terminal. Tests now give Kosi a home
of their own, because the older ones wrote into `~/.kosika/kosi`.

Tests run: agent_room.kos 14 and kosi_studio.kos 11 on both engines, `tests/test_agent_room.py` 14,
the Kosi, Nexus and room tests together 223, `tests/test_app.py` 40. Twelve programs writing at once
lost nothing. Talks were tried with Qwen3 1.7B: the sentences are clear, the ideas are often weak.

Untested: Windows by hand, and the Kosi window (it does not build where this was written).

## 2026-12-25 · Kosi's first real standing job: the news

Changed: `kosika/kosi_daily.py`. While Studio is open it offers Viveka's news job (kosika-agents PR 35)
on Kosi's board, naming the exact sites. After your one yes it runs once a day, on those sites only,
and the result goes into the day's summary. Another site needs a new yes. Without the agent on the
computer nothing is offered. A report may say when the work was done (`when`), so it counts on that
day. Your own list goes in `~/.kosika/kosi/jobs/daily-news.json`.

Tests run: `tests/test_kosi_daily.py` 12. Tried with the real Viveka on a live feed (pypi.org): refused
before the yes, one report after it, nothing the second time.

Untested: the example's own feeds (this network blocks them), Windows, and a whole day in Studio.

## 2026-12-25 · Kosi manages the agents: one yes per job, one summary

Changed: `kosika/kosi_jobs.py` is Kosi's job board. An agent offers a job with its exact terms; you
say yes once, on a card that shows every word, and the yes holds until you stop the job or its terms
change. The steps a job may be given are a closed list (read the web, write code in its own copy, run
tests, push its own branch, open a pull request, send a summary). Merging, deleting, paying, posting,
signing in and keys are not on it. An agent has to ask `allowed(job, step)` before a step: the board
answers, it does not stop a program that never asks. A job that runs on GitHub goes by the
`nexus/permission.json` you merged into studio, never by the copy in the working folder. Agents report
once per piece of work, and `kosi_jobs.kos` writes the summary: what needs you, done and checked, done
but not checked, found, stuck. Kosi's window has a Jobs part, the briefing says when a job waits for
your yes, and "What has Nexus done today?" is answered from the board with no model.

Tests run: kosi_jobs.kos 8 and kosi_studio.kos 11 on both engines, `tests/test_kosi_jobs.py` 28,
all `tests/test_kosi_*.py`, the Nexus and std tests, and the window's Go tests. Pictures of the card
and the part were drawn and looked at.

Untested: the window on Windows, and any real agent on the board. No agent offers a job yet.

## 2026-12-24 · Kosi's helper picker reads its instructions first

Changed: when Kosi is unsure whose job an ask is and a larger model may settle it, the task and the
list of helpers now stand in the model's instructions, and the ask alone is the question
(`helper_picker` in `kosika/app_assets/kosi_helpers.kos`). Who may be asked, and what a helper may
do, did not change.

Tests run: kosi_helpers.kos 25 on both engines, `tests/test_kosi_helpers.py` 15. Measured with Qwen3
4B on a cloud processor, asked every time, on 80 new asks: 67 right, against 58 before (the earlier
figure is from the same day, with the old wording, and was not run again).

Untested: the cloud model on a laptop with the new wording.

## 2026-12-24 · Students who act with their hands

Changed: `std/anime_cel_hand.kos` draws an arm and a hand for the flat students. The fingers are bent
in the solid, turned to the angle they are seen from, and drawn as flat outlines, so one hand serves
every gesture. Its eight dials are in the order `std/software_hands.kos` uses. It times a move and a
wave, and refuses a hand that jumps or an arm that is too short. `std/anime_school_hands.kos` is a
third scene, "A Small Wave": `node software/cel.mjs OUT.mp4 --scene hands`. The painter can now tip a
head, lean a body and lift the shoulders. The first two scenes paint as before.

Tests run: anime_cel_hand.kos 3 and anime_school_hands.kos 2 on both engines, `tests/test_cel.py` 4.
Looked at by eye: nine gestures from the palm, the edge and the back, and every third frame of the
film's moves.

Untested: the left arm in a film, two hands at once, and a hand that holds something.

## 2026-12-25 · Different people, and real ears

Changed: `software/figure.js`, `sculpt.js`, `styles.js`, `player.html`, `software/README.md`. New:
`examples/software/six_faces.kos`. Eighteen kit phrases ("long face", "heart face", "wide nose", "full
lips", "close set eyes" and so on) change the bone under a film figure's face. The head is built, drawn
and painted once and then drawn out into that person, so the eyes, paint and beard follow, and hair
follows the skull. Words add up. Ears are now modelled (rolled rim, inner fold, bowl, flap and lobe) and
hair grows round them; they can be big, small or pointed. Eyes can be named in six colours.

Every film figure gets the new ears. A face with none of the new words is otherwise as it was.

Tests run: `tests/test_software_page.py` and `test_software_film.py` 42, one of them new: each phrase
moves its own feature, the painter can undo every shape to a hundredth of a millimetre, the neck still
meets the head, and both ears match. `six_faces.kos` 1 on both engines; program hashes.

Untested: live playback on a laptop. Hats and headphones over the new ears were not looked at.

## 2026-12-25 · Stronger fight poses

Changed: `software/life.js`, `cloth.js`, `player.html`, `std/software.kos`, `long_duel_dusk.kos`. A new
prop, `sw_power(who, amount, t0, t1)`, gives a fighter a low, wide stance with the back foot turned out
and the hips side-on, draws the weight back before a fast cut and drives it in behind, and throws the
free arm the other way. It is worked out as the shot is drawn, so it adds no key and `long_duel.kos` is
unchanged. The feet are planted again after it, and it lets go in a leap or a fall. Cloth now rides over
a sword held against it.

Tests run: `tests/test_software_page.py` and `test_software_film.py` 41, two of them new;
`std/software.kos` 26 on both engines; program hashes. Over the whole duel, 12 drawings a second, no
blade enters a body and a planted foot moves 2 cm at most, in one landing.

Untested: live playback on a laptop. A very fast cut can still pass through cloth, and the cloak
bunches up behind the shoulders in quick moves.

## 2026-12-25 · The long duel, polished

Changed: `software/cloth.js`, `styles.js`, `player.html`. A cloak's clasps and cord now lie on the
sculpted chest of whoever wears them, instead of standing off it like pins. The cloak has pleats that
are gathered at the shoulders and open towards the hem, shaped and painted light and dark. In the two
styles with a "beam" trail (sandhya, vira) a sword cut is a thin line of light with fine strokes behind
it, not a white slab, and a cut that passes close to the lens fades, so it no longer whites out a shot.

Tests run: `tests/test_software_page.py` 35, with a new one: pleats only stand out from the back, the
border keeps its colour, and the clasps lie on the chest on two builds.

Untested: live playback on a laptop. Swords still pass through the cloak.

## 2026-12-25 · Hair in fine blades

Changed: `software/figure.js`, `sculpt.js`, `styles.js`. In the six film styles each lock of hair was one
round tube, so hair read as rope. Now every cut grows from the scalp as layered clumps of thin, tapered
blades with a few stray hairs. Each blade has its own tone and a darker root, and swings from root to
tip. The braid is a real three-strand plait. A figure builds about a third faster, because the hair is
no longer worked out from distances (measured on a cloud machine: 7.8 s to 4.4 s for the spiky hero).

Tests run: `tests/test_software_page.py` 34, with a new one: every cut is whole, the same each time,
held at the root, never over the eyes, and no blade is wider than 35 mm. The comic, painted and grey
looks draw the same pixels as before in the two frames compared.

Untested: live playback on a laptop. Hair can still pass through shoulders and cloth.

## 2026-12-25 · Steps between ways of standing

New: `std/software_steps.kos`. A figure goes from stance to stance on its feet: it walks, turns round
by stepping, or moves one foot, with the heel landing first and the arms swinging against the legs.
`examples/software/change_of_watch.kos`, "Change of Watch", is a 16 second short acted this way.

Tests: 6 in `software_steps.kos` and 1 in `change_of_watch.kos`, on both engines. They measure that no
foot on the floor slides 12 mm or more between film frames, or sinks 4 mm, and that one is always down.
Untested: live playback on a laptop. It walks forward only, on level ground, and does not look out for
other figures or for set pieces in the way.

## 2026-12-25 · Bodies with a waist, and ways of standing

Changed: `software/figure.js` reshapes the film figures: a narrower waist, sloping shoulders, fuller
thighs that taper to the knee, a calf, a woman's build of its own, a higher belt, trousers that hang
and boots that follow the leg. Wrists, ankles, bone names and material codes are as they were.
New: `std/software_stance.kos` has six standing poses with the weight on one leg, a mirror and a way
to place and turn them. `examples/software/lookout.kos`, "The Lookout", is a short made of them.

Tests: 5 in `software_stance.kos` on both engines, 1 in `lookout.kos`, and the Software page tests.
Untested: live playback on a laptop. The stances hold still: there is no step from one to the next.

## 2026-12-25 · Faces closer to modern anime

Changed: `software/figure.js` gives men, women and heavy builds their own jaw, cheeks, neck and eyes.
Eyes at rest are cut by their lids instead of showing white all round, and kit words "wide eyes",
"narrow eyes", "sharp eyes" and "tired eyes" change them. Lips are thinner, the fringe is swept locks,
and fear and smiles are softer on women. `software/sculpt.js` lets locks pass in front of the drawn
brows and ends long hair in points. `software/styles.js` paints lighter lips and folds.

Tests: `tests/test_software_page.py`, one new test on eye shape by build and by eye word. Chalkboard,
comic, clay and painted were compared with the last version on a figure with no film kit.
Untested: live playback on a laptop. Faces are still simpler than hand-drawn film close-ups.

## 2026-12-24 · Heads that turn, in the school style

Changed: `std/anime_cel_turn.kos` draws a student's head at any angle from one side to the other. The
face is worked out between three known angles, the locks of hair hang round a solid head, and the
light stays on the window's side. It also times a turn, drawing by drawing, and refuses one that
jumps. `std/anime_school_turn.kos` is a second scene of three shots with three turns:
`node software/cel.mjs OUT.mp4 --scene turn`.

Tests run: anime_cel_turn.kos 2 and anime_school_turn.kos 2 on both engines, `tests/test_cel.py` 3.
Looked at by eye: both students at thirteen angles, and every drawing of the turns in the film.

Untested: only these two hair cuts. The shoulders do not turn with the head, the back of the head
is still its own drawing, and nobody looks up or down yet.

## 2026-12-24 · A quiet school scene, drawn flat

Changed: a new look for school dramas. `std/anime_cel.kos` draws a student as flat television-anime
drawings (face, eyes, locks of hair, blazer and tie) from a few words. `std/anime_school.kos` builds
a solid classroom, stages five shots and refuses a plan with eyelines that miss, a cut that jumps, a
head cut off, a glimpse or a rushed camera. `software/cel.mjs` films it: `software/cel.js` paints the
drawings, `software/cel_room.js` the room, the light and the focus. Nothing that existed is touched.

Tests run: anime_cel.kos 3 and anime_school.kos 3 on both engines, `tests/test_cel.py` 2, the hash,
std parity and std name tests. Looked at by eye: the 19 second film at two pictures a second, and
stills of all five shots at 1920x1080.

Untested: only these two students were looked at; other words are checked for colour, not seen.
Heads face one way only (three-quarter, and from behind). There is no sound.

## 2026-12-24 · Films joined from several shots, cut to any music

Changed: new `std/software_film.kos` (names start `sf_`) turns a cut list into a film plan: cuts
on the beat, titles, captions, joins, and an editor's checks. New `software/film.mjs` draws the
shots, finds a track's beats (`software/beat.js`), mixes the sound and joins the frames
(`software/film.js`), and writes the film, its subtitles and a one-page sheet of the edit.
`software/sound.js` can now leave a plan at its own level for mixing; what it did before is
unchanged. Spoken lines are captions only: the made voices were not pleasant to hear, so films and
`software/sound.mjs` leave them out unless asked (`voices: true`, `--voices`).
`examples/software/meghpur.kos` cuts `courier.kos` and `letter.kos` into one film.

Tests run: std/software_film.kos 7 and meghpur.kos 1 on both engines; test_software_film.py 4;
the Software page, hash, name-clash and conformance tests with them, 71 in all; `go test ./...`.
Seen as made: the 19.6 s film, frame by frame against its shots at a cut, and all five joins. With
a test track played unevenly (tempo wandering 3%), as an MP3, eight of nine cuts were within 25 ms
of the track's true beats; the ninth waits for a line to finish, and the plan says so.

Untested: how it sounds, which was measured and never heard; a real recorded song; a run on a
laptop. A video used as a shot is not searched for camera angles or words.

## 2026-12-24 · "The long duel" at dusk

Changed: `examples/software/long_duel_dusk.kos` takes the grey fight of `long_duel.kos` with every
key unchanged and dresses it: characters, city roof, wind, dust, faces, 20 camera shots, the look
"sandhya". New in `std/software.kos`: `sw_dressing`, what stands on a rooftop (plants, crates, fire
bowls, flags, banners) and the rain left on its floor, and `sw_bowls`, where to put its fires. In
the six film styles: roofs have worn paving, puddles that mirror what stands over them, and
firelight; flames and dust are painted (they were flat spikes and hard white balls); cloth rests on
the trousers instead of the leg inside them. Sandhya has a deeper shade and a slightly lower sun.

Tests run: long_duel_dusk.kos 3 and std/software.kos 25 on both engines; `tests/test_software_page.py`,
hash baseline and std name clashes 35 passed; Go tests pass. Chalkboard, comic, clay, painted, nagari and
agni compared with the first dusk version on two frames each: no pixel differs.

Untested: playback on a laptop. Known: a sword can still pass through cloth, and a puddle can only
mirror what the camera already sees.

## 2026-12-24 · Modern clothes and hands that gesture

Changed: figures in the six film styles can wear modern clothes, said in the kit words with a
colour before each piece (new `software/wardrobe.js`): bomber jacket, hoodie, overcoat, kurta,
dress, t shirt, three kinds of trousers and trainers, with scarf, headphones, watch and chain.
For a school uniform: blazer, collared shirt, tie, pleated skirt, knee socks and loafers.
Hands have a wrist (`bow`, `tilt`) and a track for each finger, with dials in the editor.
`std/software_hands.kos` has 12 gestures and a wave. `examples/software/wardrobe.kos`,
"Five Friends", shows them on five people. "Grey" now means grey hair only when it is said of
the hair or beard. Building a figure's mesh (`software/sculpt.js`) takes less time: work far
from the surface is skipped.

Tests run: std/software.kos 21, std/software_hands.kos 4 and wardrobe.kos 1 on both engines; the
Software page, face, name clash and hash tests: 30 passed, 1 skipped; the Go tests. One frame each
in chalkboard, comic, clay and painted, and four film-style frames of older figures, are pixel for
pixel what they were. The faster build gives the same mesh for three figures of four; on the
dress, 11 numbers of 542,100 moved by at most 0.7 mm.

Untested: playback on a laptop; the new dials were not clicked in the editor; clothes on a
fighting or running figure.

## 2026-12-24 · Faces that act

Changed: seven new feelings (afraid, shouting, weeping, laughing, tender, smirking, doubtful) in
`sw_expressions`, and three new face axes, `skew` (one side does more), `look_x` and `look_y`
(where the eyes go), with dials in the editor. `std/software_acting.kos` plays a change of
feeling in order: eyes, brows, mouth, head. In the six film styles the painted skin follows the
face (`feelOf` in `software/figure.js`): cheeks lift, the brow knots, the forehead creases, tears
run. The shade on skin has a softer step. The figure's build and rig are not touched.
`examples/software/close_up.kos`, "The Horn", tells 12.5 seconds with two faces.

Tests run: std/software_acting.kos 5, std/software_ik.kos 7 and close_up.kos 1 on both engines;
the Software page and face tests (two of them new). Looked at by eye: the whole of "The Horn", and
ten feelings on a warrior and a young woman. One frame each in chalkboard, comic, clay and
painted is pixel for pixel what it was.

Untested: no automatic test draws the film styles; the new dials were not clicked in the editor;
playback on a laptop.

## 2026-12-24 · Painted form in the face, skin and hair

Changed: in the six film styles, bare skin now carries painted form (`software/styles.js`):
eye sockets, the sides of the nose, cheekbones, lips, collarbones, chest, belly, ribs, back
and arms, softer for a woman and by how muscular the kit words say a figure is. It is laid
down where it sits on the figure at rest, so it moves with the body. Light on skin has a
softer edge, a sheen, more tones in the shade, and shade gathers where something stands
close. Hair and beards have strands, and a beard thins out at its edge. Paint within skin
or hair is no longer outlined. The cloak's clasps are rounder and smaller.

Tests run: the Software page and face tests, 23 (1 skipped). Looked at by eye: a warrior in
all six film styles, and a young man, a woman and an elder in some. One frame each in
chalkboard, comic, clay and painted is pixel for pixel what it was.

Untested: no automatic test draws the film styles, because the test machines have no
browser; playback on a laptop.

## 2026-12-24 · Cloth in the wind, and stronger poses

Changed: figures in the film styles can wear a cloak and a long sash that hang free
(new `software/cloth.js`; kit words "red cloak" and "long sash"). They follow the body,
slide over it and blow in the wind, which is a new prop, `sw_blow`, in `std/software.kos`.
Hair sways in it too. Any frame's cloth is the same drawn alone or in sequence. New
`std/software_heroic.kos` has five sword poses with one strong line each, and
`examples/software/dusk_cloak.kos` is the shot of `dusk_hung.kos` with both.
`planes.js` no longer leaves a faint edge along the top of a picture.

Tests run: `software.kos` 21, `software_heroic.kos` 2, `dusk_cloak.kos` 1 and
`dusk_hung.kos` 1, on both engines; the Software page and face tests, 23 (1 skipped);
`go test ./...`; the hash baseline. One frame in each of chalkboard, comic, clay, agni,
nagari and sandhya was pixel for pixel what it was; that was checked before the clasp and
the way the cloak is held were added, which only a figure with a cloak draws.

Untested: playback on a laptop; two cloaked figures touching; a sword cutting through cloth
(it passes through). The full Python suite was not run here.

## 2026-12-24 · A solid 3D figure in a painted 2.5D world

Changed: new `std/anime_hang.kos` works out the 3D camera that matches the planes'
camera, so a solid figure's feet and the horizon fall where the painting has them,
and the style that lights him from the painted sun. `software/hang.mjs` films it:
the player draws the figure on nothing (new `KS.cutout`), and `planes.js` lays him
on the painted ground with his shadow falling towards us. `examples/software/dusk_hung.kos`
is the warrior of `dusk_ways.kos` filmed this way.

Tests run: `anime_hang.kos` 3 and `dusk_hung.kos` 1, on both engines, and both engines
write the same scene. One frame in each of chalkboard, comic, clay, agni, nagari and
sandhya, and two drawings each in 2D and 2.5D, are pixel for pixel what they were.

Untested: playback on a laptop. About 3 seconds a drawing on a cloud CPU.

## 2026-12-24 · One scene in 2D, 2.5D and 3D, and a multiplane camera

Changed: new `std/anime_planes.kos` plans 2.5D: flat drawings hung at different
distances, and where each lands as a camera slides and pushes past them. It says
what would break the illusion (drawings out of order, the camera going through
one, an edge coming into the picture, a move too small to see). `software/planes.js`
paints it. `software/ways.mjs` draws one shot and close-up in 2D and in 2.5D, and
`examples/software/dusk_ways.kos` is the same shot in 3D. `world.js` can paint
one layer at a time, `stage.js` offers its grade on its own, and `face.js` can
draw a figure on nothing.

Verified: 3 tests in the new module pass in both engines, and the 3D scene has no
problems. A world, four duel drawings and a portrait painted the old way are
byte-identical before and after. All three films were looked at.

Untested: playback on a laptop. In 2D and 2.5D the portrait's neck does not join
its shoulders at the back, and the figure in the wide shot has no face.

## 2026-12-23 · Film figures with real anatomy, and faces with a profile

Changed: `software/figure.js` builds the trunk, arms, legs and face from measured
sections (width, depth in front, depth behind, up the part's own axis) instead of
round tubes, and `software/sculpt.js` can mesh such a form. The figure stands
seven and a half heads high with shoulders about twice the waist, ribs, a small of
the back, a seat, calves and longer feet. Women have their own build. A bare
warrior shows chest, belly, back and arm muscles. The face has a brow, cheekbones,
a nose bridge, two lips and a chin in profile, and a beard follows the jaw. The
kit's words for jaw, cheekbones, nose and brow now change the film face, which
they did not before. Straps, lapels and shawls are laid on the body's surface.

Verified: a new test holds four builds to the proportions (the shoulder rule is
the one `std/puppet2d.kos` uses). Three characters drawn from eight sides before
and after in Sandhya and Nagari, and the fight and the letter scene in four
styles, all looked at. Chalkboard, comic and grey frames are byte-identical.

Untested: playback on a laptop with a graphics card. Knees and elbows still
pinch when bent hard, and cloth can cut into itself.

## 2026-12-24 · Saving a crowd shot no longer needs 5 GB

Saving an edited crowd shot could end in "Kosika could not build the shot: no
answer". The check for figures walking through each other looked up every
figure's hips again for every pair, and the run record keeps what each call was
given: 1 GB of record for a seven-second shot of 18 figures.

Changed: `sw_path_problems` in `software.kos` works out each figure's hips once,
from the hips' own tracks. It finds the same problems.

Checked: the saved standoff gives the same bytes as before with 0.36 GB instead
of 5.4 GB in the Go engine and 0.38 GB instead of 7.9 GB in the Python engine;
20 variants of five other shots, 24 path problems among them, give the same
problems. The full Python suite and the Go tests pass, and the crowd test now also
fails when the record passes 100 MB. GitHub's Windows tests pass too.
Not verified: that memory was what stopped the run is inferred, not
seen: the shot built here, on 16 GB.

## 2026-12-23 · Figures speak, with moving lips and a voice of Kosika's own

Changed: new `std/software_speech.kos`. `sw_say` makes a figure say a line and
`sw_talk` moves its lips; both come from one plan of sounds, lengths and pitch.
It knows 187 words, and any other word is spelled out in its place. New
`software/voice.js` speaks the plan from numbers, after Klatt's published
formant synthesizer: no recording and no model. A sound plan now has `lines`,
`software/sound.js` turns the rest of the sound down under them, and
`software/sound.mjs` also writes subtitles (`.srt`). Heads take three new tracks,
`talk`, `say` and `wide`. A long beard comes with a moustache that joins it.
"A Letter for Bhanu" has four spoken lines.

Verified: std tests for speech 7, sound 5 and software 21 on both engines, software
page tests with two new ones, name clash and hash tests (26 passed together), Go
tests. Both engines give the same letter scene. All 336 frames drawn and a sheet
of them looked at, and the mouth looked at close up through two lines. The full
Python suite: 2,952 passed and 2 failed, both in `tests/test_rust_adapter.py`,
which fail the same way on this machine without this change.

Not verified: nobody has listened to the voices. They were checked with speech
recognition (pocketsphinx, any words allowed). On 15 sentences that were not used
for tuning it got 110 of 148 words right over the two voices, and 13 of 74 for
eSpeak NG on the same sentences. On the 17 used for tuning it got about half. It
heard "thank" as "sent" every time. The live player and its Record video button
are still silent.

## 2026-12-23 · Figures with life between their key poses

Changed: `sw_life(who, side, amount, from, to)` in `std/software.kos` asks for
life in a figure, and new `software/life.js` adds it as each frame is drawn:
weight on one leg with the hips and chest tilted against each other, a slow
drift, a head that leads and arms that trail, a small wind-up and a settle. Feet
stay planted, and so do hands on a sword, on the floor or passing a letter. In
`software/player.html`, `pose` now wraps `trackPose`, which is the tracks alone;
a shot paused in the editor shows only its tracks. "A Letter for Bhanu" uses it.

Verified: std tests for software 21 on both engines, software page tests with a
new one for life, name clash and hash tests (24 passed together), Go tests.
Both engines give the same letter scene. All 336 frames drawn and sheets of them
looked at beside the film from before. In that scene planted feet move at most
0.2 cm a frame, and the hands meet at the letter.

Not verified: playback on a real GPU, and life on a figure in a fight or a run,
and the full Python suite, which was last run on the branch below this one.

## 2026-12-23 · A second character, a rooftop, and sound

Changed: the film styles' figure takes the kit words `elder`, `turban`, `shawl`,
`robe` and `long beard`, and colours named in the words. `sw_terrace`, `sw_kite`,
`sw_letter` and `sw_frame_problems_of` in `std/software.kos`, `sw_reach_of` in
`std/software_ik.kos`. New `std/software_sound.kos` plans a scene's sound and
music from the scene itself; `software/sound.js` plays it, `software/sound.mjs`
writes a WAV, and `software/export.mjs --sound` puts it under the film. New
scene `examples/software/letter.kos`, "A Letter for Bhanu", 14 seconds.

Fixed: a line down the sky in four styles when the camera looked towards -z.

Verified: std tests for software 20, inverse kinematics 7 and sound 4, on both
engines; software page tests 18; 387 program hashes match. Both engines give the
same letter scene, with no problems found in it. All 336 frames drawn and a
sheet of them looked at, and one moment in the other five styles. Older scenes
compared with the version before: clay and comic are identical in the frame
checked, and film style frames differ in about 0.01% of pixels. A one second
export with `--sound` has both picture and sound.

The full Python suite, run after merging studio: 2,946 passed and 3 failed. One
was real and is fixed: `sw_score` was already a name in `std/software_edit.kos`,
so the one here is now `sw_music`. The other two are in `tests/test_rust_adapter.py`,
which this does not touch, and fail the same way without it.

Not verified: playback on a real GPU. The sound was checked
by measurement (levels, timing and spectrum), not by ear. The live player and
its Record video button are still silent.

## 2026-12-23 · Carved buildings in the city

Changed: `software/city.js` gives near towers corner piers, ledges, pillars,
sunshades, ribbed domes, stepped buttresses and roof edges, and the closest ones
balconies with rails. Each corner of the mesh now says if it is a wall, plain
stone or a dome. `software/styles.js` carves the walls: windows sunk into them
that shift with the camera, frames, sills, lattices, shade under ledges, and
three kinds of carved band; domes are tiled. All six film styles use it.

Verified: software page tests 16 (the city test now also checks the stonework
and that it stays out of the open middle). "The Wind Courier" filmed again, and
two of its moments looked at in the other five styles.

Not verified: the full suites, and playback on a real GPU. Drawing the short
took about a quarter longer than before on a cloud CPU.

## 2026-12-23 · Fingers and richer clothes in the film styles

Changed: `KosikaFigure` has hands with five jointed fingers, meshed finer than
the body and posed by new `hand` and `index` tracks on a forearm, or by the arm
itself. Kosika checks both tracks, and the editor has a slider for each. Cloth
has woven borders, folds and a crest, painted in `software/styles.js` from
where each point lies on its garment. New kit word `satchel`. The Vira sky no
longer has a straight edge in its clouds.

Verified: std/software 19 on the Go engine, software page tests 16, one new
each. "The clash" in four styles and "The Wind Courier" looked at frame by frame.

Not verified: the full suites, and playback on a real GPU. Hands do not close
round what they touch, except a sword.

## 2026-12-23 · A city, a sixth film style, a short and a poster

Changed: `sw_city`, `sw_city_rising` and `sw_spire` in `std/software.kos`, grown
by `software/city.js` (about 800 towers from a seed). `nagari` in
`std/anime_styles.kos`, ink and watercolour, painted by `software/styles.js`,
which now paints walls, windows and washes on a city in all six styles. The film
scarf is long and hangs on springs. The kit word `woman` gives a slighter build.
`software/poster.mjs` and `software/lettering.js` make posters. New short:
`examples/software/courier.kos`, "The Wind Courier", 9 s in four shots.

Verified: anime_styles 6 and software 18 on the Go engine, software page tests
15, one of them new (a city is the same from its seed and leaves its middle
open). Both engines give the same courier scene, with no problems found.

Not verified: the full suites, and playback on a real GPU. A city frame takes
about 5 s on a cloud CPU.

## 2026-12-23 · Livelier faces in the film styles

Changed: `KosikaFigure.face` reads smile, brow, open and blink together, so
anger, grief, shock and joy each have their own lids, brows, folds and mouth.
The jaw drops with the mouth, the eyes follow the nearest other fighter, and
the nose casts a shadow. In `styles.js`, skin out of the light shows a lighter
and a darker plane, and is warm where light turns to shade. No tracks change.

Verified: software page tests 14, one of them new (every expression in the
editor's menu draws its own face; only an open mouth drops the jaw). Comic,
grey and chalkboard frames of "The clash" are pixel-identical to before. Five
expressions drawn in all five styles, and a 7 s acting clip.

Not verified: the full suites (left to CI), and playback on a real GPU.

## 2026-12-23 · Hair and cloth that move in the film styles

Changed: `KosikaFigure.sway` in `software/figure.js` hangs hair, sash and coat
skirt on damped springs, worked out from the pose itself so any frame can be
drawn alone. `sculpt.js` meshes the sash and skirt apart from the body, so they
swing clear of it, and marks how freely each point swings. `styles.js` applies
the swing on the GPU.

Verified: software page tests 13, one of them new (lags, overshoots, settles,
same frame twice). Comic, grey and chalkboard frames of "The clash" are
pixel-identical to before. A 192-frame video in five styles, and "The standoff".

Not verified: the full suites (left to CI), and playback on a real GPU. The
springs cost 8 ms a frame here for the seventeen figures of "The standoff".
Cloth does not collide with arms or swords.

## 2026-12-23 · Better bodies and faces in the film styles

Changed: new `software/figure.js` (body, clothes, head, hair and drawn face for
the five film styles). `sculpt.js` uses it when a kit says `film`, cuts clean
borders between two materials, and binds the neck, ears and hair so they do not
tear when the head turns. `styles.js` gives hair a ring of light and lifts
shaded faces. The player and both exporters load the new file.

Verified: software page 12, software moves 2, name clashes 2, hash stability 1.
Comic, grey and chalkboard frames of "The clash" are pixel-identical to
before. Close-ups and full frames drawn in all five styles; a new video.

Not verified: the full suites (left to CI), and playback on a real GPU. A film
hero takes about 13 s to sculpt here against 7 s for the older figure.

## 2026-12-24 · Nexus never says "the tests pass" on its own word

Ten practice jobs with a free 4B model: 3 right, 3 partly, 3 wrong, 1 without
an answer. Twice Nexus said its program "passes all tests" when none had run,
and four answers did not show the program. Reading the whole language guide
took minutes. Now code does those parts (`kosika/nexus_worker.py`): the model
only writes, Kosika's MCP server runs the tests you gave, the faults go back
for up to three tries, and the answer is the program with what Kosika found.
A language card of under 2,200 letters replaces the guide. Asks to write or
fix a Kosika program now reach Nexus's mind, up to 4,000 letters long. Other
talk no longer loads any tools.

The same ten jobs again with the same 4B model: 10 right, in 5 to 49 seconds.
Six new ones: 4 right, one that said it had failed, and one that "fixed" a
function by changing what it returns. A changed first line is now sent back
once and, if it stays, pointed out.

Verified on Linux, also with real Pydantic AI 2.84.0 and Kosika's MCP server.
On the laptop, qwen3:1.7b got 1 of 3 programs right in 35 seconds and said
plainly that it had failed the other two.

## 2026-12-24 · Two more hints for Nexus's writing model

The last practice round had 8 of 10 right, but two programs that were right
before failed. The card now keeps "how many whole times" apart from "to the
nearest", and a program stuck on .first() or .last() is told that items[0] is
never null. Tests: tests/test_nexus_mind.py 67.

## 2026-12-24 · Nexus makes room for the model that writes

Nexus talks with one local model and writes programs with another, and both
together nearly filled a 16 GB laptop. When memory is short, it now puts the
model it is not using to sleep before the other starts, and a step says so. It
only touches models it woke itself, and does nothing when it cannot tell how
much memory is free. On the laptop, memory peaked at 13.9 of 15.3 GB instead
of 15.0; each switch loads a model again, so a chat answer after a program took
19 seconds instead of 6.

A new test that Kosika cannot even read is now told as that, not as "what I
expected is wrong, or your program is", and an earlier version that did run is
shown instead. The model is given the shape of a test when it loses it. Nexus
is also told that the person it talks with is not Kosi: it had said "Hello,
Kosi" to them. 
From the next practice round (9 of 10 unseen programs right with a 4B model):
a new test is tried on copies of the program with one edge moved, such as
hour < 12 made hour <= 12. When the test still passes on one, the model gets
one try to add that edge, and what stays unnoticed is said, with a call that
would show it. Both copies are asked the same things first, so an edge that
changes nothing is never pointed out. A test that calls
none of the program's functions counts as no test, "x or -1" becomes
x.or(-1), and a program that cuts off where you asked for rounded is asked
about once and then told. A first line you ask for, such as
stars(score: Number) -> Number, is kept as you wrote it, and the card now says
that a % b is what is left over. Tests: tests/test_nexus_mind.py 66, benchmarks/nexus
28.

## 2026-12-24 · Watch Nexus write a program

Nexus's window shows a program while it is made: the code as the model writes
it, Kosika testing it, each fault marked on its line, and the next try. Every
try can be looked at again, and Copy takes the program. Its ask box now keeps
lines (Shift+Enter starts one), so a pasted program keeps its shape, and code
typed on one line is put on lines of its own. A model that sends
the same wrong program twice starts afresh.

Habits from other languages are put right by code, because small models keep
them even when told: a let in a test, semicolons, single quotes, 0..n, a let
that changes, and rounding only the divisor. When that alone mends a pasted
program, no model is asked. On 83 programs from the practice jobs it made 3 of
the wrong ones right and touched no right one.

"Add a test to this program" is its own job: the program stays word for word,
Kosika runs the new test, and a test that fails is told as "either what I
expected is wrong, or your program is", never bent quietly to fit.
A study site brief reaches Kosika whole.

Tests run: tests/test_nexus_mind.py 60, benchmarks/nexus 18 (real Pydantic AI),
go test ./kosi. A whole run was watched on Linux with a stand-in model that
sends scripted words, and one on the laptop with qwen3:1.7b (25 to 36 frames a
second). That model got none of 5 programs right there, and Nexus said so each
time. With a first let rule and the fresh start, on three programs asked twice:
qwen3:1.7b 2 of 6, qwen2.5-coder:3b 5 of 6, both near 27 seconds each, and
qwen2.5-coder:7b 2 of 3 in 69 seconds with almost all the memory. So a program
now goes to the 3B coder when it is installed, and talk stays with qwen3.

## 2026-12-23 · Five film styles for Kosika Software

Changed: new `std/anime_styles.kos` (agni, chhaya, vira, rangoli, sandhya as
checked data), `software/styles.js` (the WebGL painter), `styles_data.js`
(baked by `bake_styles.mjs` from `examples/software/film_styles.kos`). The
player's Look menu, `sw_looks`, the exporters and Studio's inlined player know
the five names. Figures get a tunic, sash, bracers and boots in these styles.
The hash baseline moved because `std/software.kos` gained five look names.

Verified: `anime_styles.kos` 6/6 on both engines; conformance 21, parity,
paths, software page and moves 43, name clashes and hash stability passed.
Comic, grey and chalkboard frames of "The clash" are pixel-identical to
before. All five styles drawn on "The clash" and Chhaya, Sandhya on "The
standoff"; a 192-frame video.

Not verified: the full Python and Go suites (left to CI), live playback speed
on a real GPU, and a Windows machine. Drawn here only with a software GPU.

## 2026-12-23 · Kosi says no instead of handing over the wrong program

The Code helper knows five small programs. Any other ask ("adds up a list",
"add two numbers", "is it prime") got the hello program, announced as "a
program that does it". And "hello" typed on Studio's front page became a web
search, because only Kosi's window could talk.

Changed: `front_code.kos` hands over a program only when it knows every word
of the ask; otherwise it says it can't write that yet and lists what it can.
It learns nothing new. The front page now uses Kosi's chat (`kosi_chat`) for
hello, thanks and talk, wherever "Chat: this laptop" sends it.

Checked: the full Python suite (3,001 passed), front_code.kos's tests in both
engines, and the page itself in a browser with "hello", "thanks!", a program it
knows and one it does not. The hash baseline moved for the two edited programs
only.
Not verified: on Windows, with a real model, or in Kosi's window.

## 2026-12-24 · Nexus's mind stays awake between asks

On the laptop the last change made sums and "what is running" right and
instant, and the window ran at 29 to 30 frames a second. Nexus's own answers
still took 20 to 47 seconds, about 9 of them for loading Pydantic AI again
each time, and one answer invented that Kosi is about "combat". Its process
now stays for the next ask and stops after ten quiet minutes, or with Studio.
How Nexus differs from Kosi is now written text, not a model's guess.

Verified on Linux with real Pydantic AI 2.84.0 and a stand-in model: 4.3
seconds for the first ask, 0.02 for the next. Not verified: the laptop.

## 2026-12-23 · Nexus's first real answers, and what they showed

Five questions on the laptop, answered by qwen3:1.7b through Pydantic AI
2.84.0: three were answered by Nexus's own mind in 32 to 46 seconds, "what is
17 times 23" went to Research and came back as physics papers, and "what can
you do that Kosi can't" got the list of tools. Now a plain sum and "which
parts are running" are answered by code, at once and with no model, and the
card says so. Talk about Nexus and Kosi goes to Nexus's mind, which is told
what each of them can really do. A qwen3 model no longer thinks aloud first.

Verified: new tests in tests/test_nexus_mind.py and desktop/kosi. Not
verified: the new answers and their speed on the laptop's model.

## 2026-12-23 · Nexus keeps its talk on the laptop too

Nexus's own mind follows "Chat: this laptop" like Kosi: a model in Ollama
here, or Groq's free model after your yes, and never the model router. The
switch and any question card now also show in Nexus's window, and the card
names both. Also fixed: a closing brace lost when PRs 129 and 133 met, which
stopped Kosi's window from compiling on studio.

Verified: one new test in tests/test_nexus_mind.py, desktop/kosi Go tests.
Not verified: a real model, and the button on Windows.

## 2026-12-23 · Nexus in white light

Nexus's window, ask bar and answers are bordered in white light, the engine
stands in a hologram's beam, and Nexus comes up piece by piece when called
(`desktop/kosi/nexus_light.go`). Readings are a dial in a tall window. Rings
no longer jump when Nexus starts or stops working. From the laptop test:
engine runs now use Kosi's own data folder, because Windows refused one in
Temp, and the engine test builds an `.exe` on Windows.

A second laptop run opened the window and found two more faults. It opened
taller than the screen; it now fits the free part of the screen and opens in
the middle (Kosi's too). It used 56% of the graphics chip at rest; thin lines
are now drawn as flat bands, straight borders as bars and all rings of one
colour as one shape, so a frame takes about 80 ms instead of 279 in the
software renderer (Kosi: 124). On Windows the window asks which window is in
front, so it slows down behind another one. Chips and the line
under the greeting are measured, not guessed, so words are no longer cut off,
and the box after "Enter" is gone. `KOSI_FRAMES=file` records the frame rate.

Verified: desktop/kosi Go tests on Linux. On the laptop, before the rings
shared shapes: the window fits, and 41% of the graphics chip at 7 to 12
frames a second with the processor at 100% from other work (Kosi: 20% at 2
to 5). Not verified: the shared shapes and the front window check on Windows,
the speed on a quiet laptop, and a real model.

## 2026-12-23 · Nexus's window gets its outside mind

Asks that Kosika's rules have no sign for now go from Nexus's window to
Pydantic AI, in its own process and Python (`kosika/nexus_mind.py`,
`kosika/nexus_worker.py`, `desktop/kosi/nexus_mind.go`). It can talk and check
Kosika programs, nothing else; when it is missing or fails, Studio answers and
a step says why. Kosi's own asks are unchanged.

Verified on Linux: 11 new tests in tests/test_nexus_mind.py with a stand-in
worker, 2 in benchmarks/nexus with real Pydantic AI 2.84.0 and Kosika's MCP
server, one new Go test, and the live window against a stand-in model server.
Not verified: a real model, Windows, how long a turn takes on a laptop.

## 2026-12-23 · Nexus in Kosi's window

Nexus is now a second face of the native window (`desktop/kosi/nexus*.go`):
an engine of 15 rings, one for each of Studio's parts, worked out by
`kosika/app_assets/nexus_engine.kos`, with this computer's readings and a list
of what happened. Same Studio, parts and approval gate as Kosi. Ctrl+J, a
button, or "call Nexus" switches. Also fixed: two engine runs at once took
each other's trace file; each now runs in its own folder.

Verified on Linux: desktop/kosi Go tests, 241 Kosi-related Python tests, the
Kosika file's 3 tests, and the live window against a real Studio (ask, ring
click, drag, scroll, switch). It builds and vets for Windows.
Not verified: running on Windows, a real model, speed on a laptop's GPU.

## 2026-12-23 · Nexus: a first mind and a first duel

Added `benchmarks/nexus`: `core.py` (Pydantic AI with Kosika's MCP server as
its tools; saving a file waits for a yes) and `run.py` (the same two jobs done
by Kosika and by Pydantic AI on the same scripted answers). Round 1: Kosika
refuses 8 of 8 broken answers, Pydantic AI 5 as it comes and 8 when strict.

Verified: benchmarks/nexus 8 passed with pydantic-ai-slim 2.84.0 on Linux.
Not verified: a real model, Ollama, Windows. Not in CI, since it needs
packages Kosika does not depend on.
## 2026-12-24 · The installed app opens quickly, and its model router starts

- Opening Kosika Studio took about 70 seconds on a Windows laptop when Ollama
  and the model router were off, close to the 90 seconds after which the app
  gives up. Studio waited for the router by counting 40 tries, and Windows takes
  a second to refuse each. It now wakes both at once and waits about 5 seconds,
  or up to 20 for Ollama when there is no router to ask instead.
- The router never started from the installed app: that app's Python does not
  look for modules beside a script, so the router stopped at its first import.
  It is now started with its own folder on the path.
- When the router stops as it starts, Studio says so instead of waiting.

Checked: two new tests, one on the clock Windows showed and one with a Python
that leaves the script's folder out, plus the real router started that way.
On the laptop the window opened in 12 seconds, with the router off and Ollama on.
Not verified: on the laptop with both off.

## 2026-12-23 · What the installer's first laptop test found

- Kosika no longer hangs at full processor when Windows refuses to let it write
  a memory. It tried again without end; now it says so at once
  (`kosika/memory.py`).
- Uninstalling removes the app folder even when the program cannot use the
  Temp folder. Before, `uninstall.exe` itself stayed behind.
- `desktop/try_install.py` keeps every file of its test in the scratch folder,
  and also tries an uninstall without a Temp folder.
- The tests of Kosi's window no longer write in the data folder of an installed
  Kosika Studio.
- New `desktop/try_upgrade.py`: on GitHub's throwaway Windows computer it
  installs an older version with data in it, installs the new one over it, and
  uninstalls. Every file of the data must stay the same, byte for byte.

Checked: memory tests (two new), go vet for Windows. The upgrade and uninstall
are tried by the "Windows installer" check.

## 2026-12-23 · One Windows installer, tried on every pull request

- GitHub now builds "Kosika Studio Setup.exe" for every pull request, installs
  it in a scratch folder and uses it (`desktop/try_install.py`): the window,
  `nexus demo`, the recap after a restart, a Witness export, installing over
  itself, and uninstalling. It needs no model, so chat and helpers are still
  tried by hand.
- Kosika Software (the drawing editor) can be opened from the installed app: a
  Start menu entry, or `Kosika Studio.exe --software`. It could not start there
  before: `fonttools` was missing and its own folder was not searched.
- An install that fails leaves the app you had working. An older update still
  waiting its turn no longer replaces a newer install.
- The editor waits 60 seconds for a shot, not 15, so a busy laptop gets its
  first picture.
- Coverage counts what tests reach by running Kosika as its own program.

## 2026-12-23 · Kosi's chat is a real conversation, and Kosi asks when unsure

With the small talking model on a laptop (qwen3:1.7b) Kosi answered in time,
but said the same sentence nine times in one talk. The model was given one
question with the whole talk, the rules and your words packed inside. The same
model also chose the helper wrongly for all 17 asks Kosi was unsure of.

Changed: a model now gets a real conversation, one message for each turn, with
six short sentences on who Kosi is. `kosi_chat.kos` writes those messages and
checks the reply: closing offers ("Let me know if...") and emoji, which the
window cannot show, are left out, and a reply that stays a repeat is not kept
in the talk. When Kosi is unsure which helper you meant, it asks you; "the
coder" sends your ask there, "you" keeps it with Kosi, anything else is a new
ask. Only the cloud model, when you turned it on, may settle that instead. Steps
name the model that answered, not "a free model". What helpers may do is
unchanged.

Checked: `kosi_chat.kos` and `kosi_helpers.kos` tests, the full Python tests,
and nine lines of talk, twice, with the same small model in the cloud
container: no repeats. On the laptop: six lines of talk, no repeats and no
timeouts, 3 to 19 seconds a reply. That talk also showed a new question that
starts with "why" being taken for chat; fixed, and it now asks there too.

A fault found by giving Kosi real jobs: "what do my notes say about a message
that is replayed" opened the last run, because "replay" matched inside
"replayed". Kosi now wants the whole word, and a question about your own notes
or documents always goes past the run view (`kosi_studio.kos`, 11 tests in both
engines; door, helper and chat tests 68).

## 2026-12-23 · Kosi's window fits the screen and its words

On a Windows laptop the No button read "…", "1 thing needs you" was cut off,
and the bottom of the window sat behind the taskbar.

Changed: buttons and the line under the greeting are as wide as their measured
text, not a guess from the number of letters. On Windows a new window is never
larger than the screen without its taskbar, and opens in the middle of it.

Checked: Go window tests (two new), go vet for Windows, the card drawn here.
Not verified: on Windows.

## 2026-12-23 · Kosi's chat stays on the laptop unless you say so

A third talk, through a free cloud model as a test, answered in 1 to 12
seconds. It also showed two faults: "why?" got the last answer again, and so
did "thanks". And the model router passes a request on to a cloud service when
the laptop's model is slow, so the chat was not really kept on the laptop.

Changed: `kosi_voice.py` decides where Kosi's own three model calls go. The
default is Ollama on this computer, asked directly, never the router. The
button "Chat: this laptop" in Kosi's window turns on Groq's free model after an
approval card (`chat.place`), and turns it off at once. Thanks needs no model.
A reply that repeats an earlier one is asked for once more. Kosi no longer
offers help after every line. Helper agents still use Studio's own models.

Checked: tests/test_kosi_voice.py (9), test_kosi_chat.py (9), kosi_chat.kos
10 of 10 in both engines, Go window tests; the card and button drawn.
Not verified: real models with the new instructions; the button on Windows.

## 2026-12-23 · Kosi never hangs on a slow model

A second talk on the laptop, with its processor full: 4 of 8 lines had no
answer after 4 minutes. Studio's 120 seconds a try, twice, caused it.

Changed: all model calls of one ask share 60 seconds (`kosi_door.Hurried`),
then Kosi says the model did not answer in time. The lessons are also kept on
disk, so a restart does not read them again. Window: "Enter" without a symbol
its font lacks, and the background fills the whole window.

Not verified: on the laptop. Chat still needs a model that answers in time.

## 2026-12-23 · Kosi listens better, and answers sooner

A first talk on the laptop went badly: 3 of 5 lines of talk were sent to a list
of abilities, Research and the Animator, and most answers took a minute.

Changed: small words no longer hide talk ("how are you today", "I'm a bit
tired"); plain talk never goes to a helper; something about yourself goes to
one only when the lessons are sure. Kosi's three small model calls ask for more
than 400 tokens, so the router tries its free cloud models before the coding
model on the laptop: the words you say in a chat go to that free service. The
lessons are read once, not on every ask (0.65 s to 0.02 s here). Research that
read nothing no longer says it "judged every claim".

Not verified: the same talk again on the laptop.

## 2026-12-23 · Kosi's helper picking, marked again

Changed: 220 more lessons and one rule (a question about the world stays with
Kosi). `benchmarks/helpers/run.py --model unsure|all` scores a real model. The
window's engine error now says why, and its test runs on Windows.

Result: 34/35 on the old sheet, which was taught from, but **16/40 on the new
unseen sheet (pass 32)**. More lessons do not carry over to new wording.

Tests: full pytest 2,870 passed, 3 failed (rust adapter x2, services replay:
the same three fail on studio here). Go window tests pass.
Not verified: the score with a real model.

## 2026-12-23 · You can talk with Kosi

Changed: "hello, how are you?" used to be sent to web research. Kosi now
talks (`app_assets/kosi_chat.kos`, `kosi_chat.py`): code decides what is talk;
hello, thanks and bye need no model; the rest goes to Studio's free model with
the last six turns, kept in memory only. Told to claim no action and to say
when unsure; with no model Kosi says so. The Kosi window shows the talk as a
conversation. Only that window gets it.

Not verified: how well a real model talks.

## 2026-12-22 · Kosi hands jobs to its helper agents

Changed: Kosi's window now passes an ask to the agent made for it (planner,
coach, doctor, assistant, ...) and shows what it said. Which helper, and what
it is told, is decided in Kosika with no model (`app_assets/kosi_helpers.kos`):
taught example asks, "unsure" instead of a guess, up to three jobs in order.
An unsure ask goes to a free model when one runs; it may only name a helper
that is here. `kosi_helpers.py` runs the helper as Studio always did.

A helper's question is a card from the approval gate (new action
`helper.step`), bound to that one question of that one run and used once. A
no now reaches the helper (`Action.deny`). No window, no answer, or a closed
window all mean no. The old web page's ask route does not hand over.

Fixed on the way: a run that broke in an unforeseen way stayed "running" for
ever; two answers to one question could overwrite each other; the live ask
gave up after 3 minutes even while Studio was working.

Measured (`benchmarks/helpers`): 17 of 35 on asks it had never seen (pass is
28, so NOT passed), against 7 of 35 for Studio's older word matcher; 13 of the
18 misses were "unsure", 5 were wrong.

Not verified: a real model choosing on unsure asks; the window on Windows;
the doctor and steward on a real laptop.
## 2026-12-23 · `fn main` runs in the Go engine, and many runs share a folder

- The Go engine runs a program that has `fn main` and no workflow, with the
  same trace as the Python engine. Before, only `check` accepted it. A `main`
  that is not made of records is still not run, and both engines now say why.
- Runs started together in one folder no longer fail. They all wrote their
  unfinished trace to one file name, so one run moved away another's. Of 40 at
  once about half failed; now none does.
- The same mistake is gone from everything else that is saved this way in either
  engine: lessons, remembered steps, services, asks waiting for a yes, and the
  phone's settings.

Not changed: two runs that learn in the same step at the same moment still
each write their own list, so the last one's lessons are the ones kept.

## 2026-12-23 · A model's instructions can stand before the question

- `instructions: [task, menu]` in a model names the input's Text fields that
  are sent in the system message, as plain text, in both engines. What is left
  is the question. The answer is checked as before.
- Fixed in the Go engine: `use_model ... with evidence` did not tell the model
  to give quotes, though it refused an answer without them. The Python engine
  always did.

Measured with Qwen3 4B on a 4-core CPU, picking one of Kosi's helpers for 80
requests, the words the same in each pair (right answers, seconds each):

| | In one JSON object | As instructions |
|---|---|---|
| Kosi's present words | 58, 12.8 s | 61, 7.2 s |
| The models thread's words | 60, 13.1 s | 67, 7.7 s |

The time is saved because the instructions are the same for each request and
are read once. The gain in right answers is small and from one model and one
task. Instructions after the answer's schema did worse than before it on the 40
requests tried (30 against 32), so they stand before it.

## 2026-12-23 · The experts write nearly all of the language

Changed: `kosika translate` now writes `sort_by` and its family, choices, maps,
`try`, `ensures`, loops with a limit, `while`, and long joined texts, in Python
and Go. 12 more phrases per language. `examples/translate/parcels.kos` uses all
of it.

Verified: 500 random std functions (seed 777146): Python 472 the same and 0
different, Go 471 the same and 1 different, which was refused. Details and
limits: `benchmarks/experts/README.md`.

Not done: functions held in a name, matrices, workflows and agents, and reading
Python or Go back into Kosika.

## 2026-12-25 · The first Kosika programs that need no engine

Changed: `compiler/` is a small compiler written in Kosika. It turns a program of whole numbers into a
Linux file that runs with no Python, no Go and no engine: `python compiler/make.py FILE.kos OUT`. It
still needs an engine to run the compiler, and it cannot build texts, lists, decimals, agents or models
yet. `docs/STANDING_ALONE.md` maps what still depends on each engine and the way on from here.

Fixed, found by its random programs: a whole number too large for a decimal, divided or mixed with one,
gave a raw Python error in one engine and crashed the other. Both now say "The number is too large to be
a decimal".

Checked: 1,000 random programs against both engines: 368 same answer, 233 same failure, 388 stopped at
a number past 64 bits, 0 wrong. In the other 11 the engines differed (3) or the program was not fair or
too slow (8). Full suite: 3,086 passed and 4 failed. One was a test that cut a token line at an unusual
character; mended, it passes. The other 3 fail in this container before the change too. Go tests pass.

Not fixed: the Python engine cannot write a number of more than 4,300 digits, and the Go engine can.
Untested: any processor other than 64-bit Intel or AMD, and any system other than Linux.

## 2026-12-25 · The compiler builds itself

Changed: the compiler in `compiler/` now builds texts, lists, records, optional values, f-texts,
`match`, and programs whose `main` takes an input. That is enough for it to build itself:
`python compiler/itself.py OUT` makes a compiler that runs with no engine, and the one it makes of
itself is the same to the last byte. With `KOSIKA_COMPILER=OUT`, `compiler/make.py` uses it.

Checked: 1,000 random programs beside both engines, none wrong. An engine is still needed once, to make
the first one (about 13 GB of memory, and the Go engine), and `kosika check` is still part of the
engines. It cannot build decimals, `try`, imports, agents or models yet, and it writes for Linux only.

## 2026-12-25 · Python and Go read into Kosika

Changed: `kosika translate FILE.py` or `FILE.go` now writes a file's functions in Kosika. No model is used.
Each function is run beside the original on about 60 made-up inputs, and only those that answer alike are
written, with tests made of the original's answers. The rest are named, with the reason.

Checked: on functions not looked at while building it, Go 152 of 673. Python was 134 of 423. Many small
gaps are left, so most functions are still refused. The original is run on your computer, so read a file
only if you would run it. Numbers and limits: `benchmarks/reading/README.md`.

## 2026-12-25 · One style for a website, a poster, a live app and an anime scene

- `std/style.kos`: a `Style` is colours by what they are for, letters, shape and
  paint. `style_css`, `style_site`, `style_poster` and `style_film` use it. A film
  look turned into a style goes back to film unchanged; for any other style the
  sky, hills and clothes are worked out from its colours, and pass `flm_problems`.
- `warning` and `wrong` are never used for decoration, and `second` and `third`
  only appear in pictures. Agreed with the hologram interface work, whose
  colours the `hologram` style uses (its draft 3).
- `dressed(view, css)` in `std/live.kos`, and `software/styled.mjs`.
- `std/anime_styles.kos` now exports `flm_light`, `flm_gap` and `flm_is_hex`.
- Limits: the letters are the reader's own fonts unless the named ones are
  installed. Contrast is measured on plain colours, not over a picture.

## 2026-12-25 · Borrowing: one record using another's functions

Changed: `borrow gallop, tired from Horse` inside a record, in both engines (kosika/borrowing.py,
native/borrowing.go). The body is checked as if it were written in the borrowing record, and an error in
it says who borrowed it from whom. No classes and no inheritance.

Tests run: conformance case `borrowing` and four refused programs, examples/borrowing.kos 2. Fifteen
programs, right and wrong, gave the same words and the same error code in both engines.

Untested: `kosika translate` still leaves out records with functions, borrowed or not.

## 2026-12-25 · Live apps and games

Changed: `std/live.kos` and `kosika play FILE.kos` (native/play.go, play_app.go, play_page.html). An app
is `start`, `on` and `look`, plain functions that Kosika calls for each click, key, letter or tick. The
page decides nothing. `--save PAGE.html` packs the app and the engine, as WebAssembly, in one page
(8.2 MB) that needs no server and no network. An event may take 5 seconds, and when it fails the app
stays as it was. The page answers this computer only. Examples: `examples/live/todo.kos` and
`examples/live/lanterns.kos`. AGENT_GUIDE.md now shows `{..task, done: true}`, which it had left out.

Tests run: native/play_test.go 3, tests/test_live_apps.py 3, live.kos 5, todo.kos 3 and lanterns.kos 4 in
both engines. Tried by hand in Chromium, opened and saved: the game drew 60 times a second in both, and
at iPhone 13 size a held button steered the boat. The saved page made no network request.

Untested: Safari, Firefox, a real phone, Windows, and an app much bigger than these two.

## 2026-12-23 · Experts that write Python and Go from Kosika

Added: `kosika translate FILE --to python|go`, `std/expert.kos` (writes the
code), `kosika/experts.py` (typed tree, inputs, side by side runs, lessons),
`app_assets/expert_book.json` (64 phrases per language; 102 of 128 taught by
Qwen3 4B, 26 by hand), `examples/translate/`, `benchmarks/experts/`.

Verified: on 300 random std functions (seed 4242) Python gives the same for
267 and Go for 263; 1 and 5 differed and were refused. Counts, the first lesson
test that was too easy, and limits: `benchmarks/experts/README.md`.

Found, not fixed: Kosika's own Python and Go engines differ in the last digit
of `power` and `exp`, for example `(93.71135486758044).exp()`.

Not done: other languages, reading Python or Go back into Kosika, and nothing
in Studio or kosika-agents uses it yet.

## 2026-12-23 · Agents that find their own plan, and are taught once

Added: `std/planner.kos` (what is true + what is wanted + what each skill
needs and gives -> a plan, with no model; another way when a skill fails;
what is missing when there is none), `std/taught.kos` (a formula a model
taught, kept only when it gets every worked example, half of them unseen by
the model), `examples/officer/` (an agent made of the two) and
`benchmarks/officer/` (its exam). No new syntax; both engines run it as is.

Verified: planner against an exhaustive search on 300 random problems (found
a plan exactly when there is one, 99 of 100 plans the cheapest, none with a
useless step; this test found a crash in the first version). Officer: 100 of
100 goals from a fixed seed, no model. Full counts:
`benchmarks/officer/README.md`. Full pytest: 3 failed, the same rust adapter
x2 + services replay that fail in this container on studio. Both engines agree
on 352 of 352 programs. Teachers: Qwen3 4B 8 of 8 lessons, Qwen2.5 3B 4 of 8.

Not done: goals in plain sentences, taught skills longer than one formula,
and nothing in Studio or kosika-agents uses it yet.

## 2026-12-09 · Engine step 2: Kosika mends small models' shape mistakes

Changed: new `kosika/shape_fix.py` (`mend`). It moves misplaced code into the
shape Kosika needs, without a model: a workflow's last `return X` becomes the
step `answer = X` (or is dropped when X is the step above), and a workflow
doing plain computing with let/var/for/if/while has its body moved into a new
`fn NAME_work`, with inner fns hoisted. `kosika spec-eval --mend` judges a
failed program again after mending and keeps the mended one only when it gets
further (past the checker, or to a pass); each attempt records its fixes and
the report counts `passed_mended`. `scorecard.py run --mend` passes it on.

Measured offline, replaying the Dec 3 qwen2.5-coder:3b answers (same answers,
no new model calls): 6/40 passed as written, 14/40 after mending; first try
6 -> 12. Rescued: 02, 05, 06, 07, 09, 15, 22, 32 (6 by return-step, 2 by lift).

Verified: tests/test_shape_fix.py 6 passed (incl. the replay, and every
reference answer still passes if mend touches it); full pytest 2738 passed,
3 failed (the same rust adapter x2 + services replay that fail on studio here).

Not verified: a live run with --mend, where the model's second attempt sees
the mended program's feedback. Python only: the Go engine and kosika-agents'
coder do not call it yet (a `kosika mend FILE` command would let them).

## 2026-12-09 · Engine step 1: short prompts for small models

Changed: new `kosika/guide_focus.py`. `kosika spec-eval --focus` shows the
model the guide's six core parts (the same for every task, first, so Ollama
can keep them between tasks), only the other parts the spec's own words ask
for (models, tools and agents, tests, memory ...), and the two closest of 22
short programs in examples/. `benchmarks/scorecard.py run --focus` passes it
on. Without --focus nothing changes.

Measured offline (all 40 spec prompts): median prompt 19,010 -> 11,284
characters (-41%); the shared start is 9,100 characters. Checked against the
reference answers afterwards: no spec lost a part its answer uses (3 hits
were function names like `decide`, not thinking steps). The references are
never read when choosing.

Verified: tests/test_guide_focus.py 5 passed (one prompt start for all 40
specs, median under 70% of the whole guide, parts only when asked, all 22
examples pass `kosika check`, no reference file opened); test_scorecard 2
passed; full pytest 2729 passed, 3 failed (rust adapter x2, services replay:
the same 3 fail on studio without this change).

Not verified: whether a real small model scores better or worse with it.
Run on the laptop and compare:
`py -3.12 benchmarks/scorecard.py run qwen2.5-coder:3b --suites builder --label full`
then the same with `--focus --label focus`, then `compare full focus`.

## 2026-12-09 · Engine step 0: one scorecard for a free model

Changed: new `benchmarks/scorecard.py` (run / show / compare) runs the three
existing suites on one Ollama model the same way each time: builder
(`kosika spec-eval`, 40 specs), fresh (scoreboard.py tasks 21-30 with
`--library`), kosi (benchmarks/kosi/run.py). It keeps passes, seconds and,
for builder, tokens read and written per attempt, in
benchmarks/scorecard/results/LABEL.json. A suite that cannot run is saved
as "not run" with the reason, never as 0. New tests/test_scorecard.py.

Found: every spec-eval prompt resends the whole language guide, about 4,770
tokens (measured offline on all 40 prompts). The Dec 3 qwen2.5-coder:3b run
read 382,030 tokens and wrote 9,219 (6/40 passed, ~33 s per attempt).

Verified: tests/test_scorecard.py 2 passed (fake Ollama server); a quick
scorecard against a fake server ran builder 5 specs end to end; ruff clean.

Not verified: no real model run (this cloud machine cannot reach Ollama).
fresh needs trial-agents.md next to scoreboard.py, which is only on the
laptop; kosi needs the kosika-agents folder (`--agents`).

## 2026-12-08 · Task 1: stacked branches checked against studio

Changed: nothing in the code. This entry only records the check.

Found: the five branches `windows-fixes`, `token-budget`, `project-kit`,
`tool-packs`, `fix-hints` are on GitHub but none has a pull request yet and
none is in `studio` (studio head bc678de, PR #93). `windows-fixes` and
`token-budget` each start from f796f4f; `tool-packs` contains `project-kit`,
and `fix-hints` contains both. `windows-fixes` changes the same two
conformance std expected files as PR #93 in the same way, so git merges it
with no conflict.

Verified (Linux, Python 3.13, Go 1.24, fresh clone of studio bc678de, each
branch merged in order with `git merge --no-ff`, no conflicts at any step):

| after merging   | pytest (-n 4)              |
|-----------------|----------------------------|
| windows-fixes   | 2601 passed, 0 failed      |
| token-budget    | 2613 passed, 0 failed      |
| project-kit     | 2619 passed, 0 failed      |
| tool-packs      | 2625 passed, 0 failed      |
| fix-hints (all) | 2629 passed, 71 skipped, 0 failed |

With all five: `go test ./...` in native ok; `python -m kosika.conformance
check` 154/154; `engine ./kosika-native` 154/154; `agree ./kosika-native`
218/218 (20 known gaps, unchanged); kosika/std and native/std identical.

Not verified: Windows (CI will run it on the pull requests); the
general-hints, more-hints and test-budget patches (they are not on GitHub).
Note: the `tokens` budget is Python only; kosika-native refuses it with a
plain parse error ("Expected 'seconds' ... got 'tokens'"), as KOSIKA.md says.

## 2026-12-08 · Task 2: Brain suite green in both engines

Changed (patch 0002, goes after the five branches, i.e. after fix-hints):
- `kosika test` gives each test, and any workflow a test runs, 200,000
  function calls instead of a run's 10,000. Python: `TEST_FUNCTION_CALLS` in
  kosika/testing.py. Go: `testFunctionCalls` in native/eval.go, set in
  native/tests.go. A run keeps its default of 10,000.
- One stale expectation in std/designs.kos (both copies): the canvas line
  look is `ln_default()` (white, the chalkboard default since #57), not
  `auto`.
- New tests/test_test_budget.py (4 tests: the number, Python, Go, a run
  still stops at 10,000).
- tests/hash_baseline.json: new hashes for the three programs whose test
  blocks changed (std brain, std designs, examples/apps/chat/chat_service).

Before (studio plus the five branches): `kosika test std/designs.kos
--with-imports` 249 passed, 3 failed in Python; brain.kos 260 passed,
3 failed in both engines (the same three designs tests).

Verified after (Linux, `kosika test FILE --with-imports`, Python and Go):

| std file   | Python             | Go                 |
|------------|--------------------|--------------------|
| brain      | 263 passed, 0 failed | 263 passed, 0 failed |
| brain_core | 23 passed, 0 failed  | 23 passed, 0 failed  |
| brain_net  | 88 passed, 0 failed  | 88 passed, 0 failed  |
| brain_view | 84 passed, 0 failed  | 84 passed, 0 failed  |
| designs    | 252 passed, 0 failed | 252 passed, 0 failed |

Full pytest: 2636 passed, 68 skipped, 0 failed. go test ok. Conformance
154/154 in both engines, agree 218/218 (20 known gaps). std folders identical.

Not verified: Windows. Outcome: Aryan's own kosika-test-budget change (in
kosika-lf, same 200,000 number) is the one kept; patch 0002 is not used.
It also needs tests/hash_baseline.json updated for std brain, std designs
and examples/apps/chat/chat_service.kos, or test_hash_stability fails.
Live model through brain-think, recall by meaning, ratings and the Studio
Brain page in a browser are still untested (no model here).

## 2026-12-08 · Task 3a: example library mode in the scoreboard (not measured yet)

Changed (patch 0004, goes on the scoreboard.py Aryan sent on Dec 8):
- `library build` saves the reference programs of training tasks 1 to 10 into
  scoreboard-library/, each with its task text, only if it checks and passes
  its own test. Held-out tasks 11 to 20 and fresh tasks 21 to 30 are never
  put in.
- Before writing, the model is shown the 3 library programs whose task text
  is closest (word overlap plus six plain idea groups such as pick largest or
  smallest, sum, count, multiply). A task never sees its own program.
- `--library` adds two modes to a run: +library (notes plus examples, 1 try,
  compare with +notes) and +libfix (skeleton plus examples with up to 4
  repairs; its first try is +libskel). Without the flag nothing changes.

Verified (Linux, Python 3.13, studio 5c49503 plus Aryan's kosika-lf diff):
- `library build`: 10 of 10 saved. `library check`: 10 of 10 ok. The same
  10 programs pass `kosika-native test` too.
- `selftest`: 10 of 10 (main), 10 of 10 (heldout).
- `fake-reference --library --runs 1 --tasks 1-3`: every mode 3/3 (this only
  proves the wiring; the fake model always answers correctly).
- Full pytest with Aryan's diff applied: 2644 passed, 1 failed
  (test_hash_stability: the designs test change needs the baseline update
  noted above). The scoreboard itself has no pytest.

Not verified: any real model run. The idea groups were written after reading
the wording of tasks 1 to 20, so only tasks 21 to 30 are a fair test. Task
retrieval quality is judged by eye from `library show`.

## 2026-12-08 · Task 3b: fresh tasks 21 to 30 (patch 0006, after 0004)

Changed: `--set fresh` runs ten new tasks written by Claude after held2 and
after the library, without looking at any model failure (average, distance,
odd or even, spread, count a target, double each with a list result, in
range, capital letters, sum of positives, last value).

Verified: `selftest --set fresh` 10 of 10 (each reference passes its hidden
tests, each stub fails them). 0004 then 0006 apply cleanly to the
scoreboard.py Aryan sent and give the tested file.

Not verified: no real model run yet. Task wording was checked against the
hidden tests by hand only.

## 2026-12-08 · Task 6: test noise (patches 0007 and 0008)

0007 (after Aryan's kosika-lf hint and test-budget change): tests/hash_baseline.json
gets new hashes for std brain, std designs and examples/apps/chat/chat_service.kos,
whose payload moved with the designs test edit. test_hash_stability,
test_fix_hints and test_code_checks: 38 passed.

0008 (on studio; also applies on the kosika-lf state): the flaky component test.
Cause: a component that answers without reading its whole request made the
writer thread hit a broken pipe, and the call failed as component/protocol.
It only happened when the writer lost the race, so under heavy parallel load.
Now a closed pipe on write is not an error; the exit status and the answer
decide. New test with a 500 kB request to a component that never reads:
1 failed before the fix, 13 of 13 pass after; 3 parallel runs of the three
component test files 39 of 39 each; full pytest 2634 passed, 0 failed.

The stale conformance std file was already fixed by PR #93 / #94.

Not verified: Windows (the EINVAL branch is there for Windows pipes but was
not run on Windows here).

## 2026-12-08 · Task 4: self-growing library (patch 0009, after 0006)

Changed: `--grow` saves every program that passes its hidden tests into
scoreboard-library/grown/SET-TASK-HASH.kos with its task text, and appends an
episode line (set, task, model, mode, label) to grown/episodes.jsonl. Free and
local, no model. A grown program is never offered while its own set is being
measured. Off by default.

Verified (fake model, Linux): `fake-reference --set fresh --grow --tasks 1-2`
saved 2 programs and 2 episodes; `library show 1 --set fresh` does not list
them; `library show 1` (main set) lists fresh-average for the add task;
`library check` 12 of 12; 0004, 0006, 0009 apply in order to Aryan's
scoreboard.py and give the tested file.

Not verified: growth with a real model, and whether grown programs raise any
score. Not yet wired into the Kosika Brain (std brain); the episodes file is
plain JSON lines for now.

## 2026-12-08 · Task 5: error classes into the Brain (patch 0010)

Changed: `scoreboard.py lessons` reads the saved failures of the TRAINING
tasks 1 to 10 only (held-out and fresh never feed a lesson), skips kinds that
already have fix text, and keeps every kind that hit 2 or more different
tasks. It writes them to scoreboard-library/lessons.json and keeps each one in
the Kosika Brain as a `fact` note through std/brain.kos `brain_keep`
(memory folder scoreboard-library/brain, or `--brain FOLDER`). `--lessons`
puts at most 5 of them in the prompt as short warnings, in every mode but
bare, and the row records how many were shown. `normalise` now also drops
Linux and macOS paths, so the same kind groups together on every machine.

Verified (Linux, fake failures): 3 training rows + 2 fresh rows gave exactly
1 lesson (the workflow `return` kind in 2 training tasks); the fresh-only kind
and the "Kosika has no" kind (has fix text) were left out; the note was kept
in the Brain memory (brain.json, key fact:kosik-mista-...). Fake model: with
--lessons the warnings reach notes, skeleton, library and libfix prompts and
not bare; without it no prompt changes. selftest 10/10 main and fresh,
library check 10/10, ruff CI selection clean.

Not verified: real lessons from Aryan's results, and whether --lessons raises
any score. That needs a run with a new label (fresh2) compared with fresh1.

## 2026-12-08 · Engine gaps 1: `budget N tokens` in the Go engine (patch 0011, after 0010)

Changed: kosika-native now reads `budget N tokens` instead of refusing it with
a parse error. Same range as the reference (1 to 100,000,000), same counting
(the provider's reported usage, over the whole run; the answer that crosses
the limit is the last one), same stop words and codes (`budget`,
`usage_unknown`), `max_tokens` in the trace limits only when set. Usage is
read from OpenAI-style `usage` (total, else prompt + completion) and from
Ollama's prompt_eval_count + eval_count, as the reference does. KOSIKA.md no
longer says Go refuses it. New conformance test in failing/models.kos (a
scripted answer has no usage, so a token budget stops the run), hash baseline
updated for that one file.

Verified (Linux): Go unit tests (7 run cases on a fake server + exact words);
same fake server, both engines: inside budget both finish, 60+60 both stop
"token budget of 100 exceeded: 120 used" code budget, missing usage both stop
usage_unknown, 70+40 split both "110 used"; conformance 154/154 Python and Go
(the previous Go fails the new case: 153/154); agree 218/218; go test ./... ok;
Go builds for WebAssembly and Windows; tests/test_token_budget.py and hash
stability pass.

Not verified: a real Ollama or Groq run with a token budget, and Windows CI.

## 2026-12-08 · Engine gaps 2: `learn near` in the Go engine (patch 0012, after 0011)

Changed: kosika-native now runs `learn near` instead of refusing it. A near
step first tries the exact question, then the lessons kept for the same
inputs (the reference's context: the inputs apart from the question text)
whose question carries the same figures and the same capitals: the same
words, else the nearest in meaning when an embedding model is granted
(0.8, as SEMANTIC_ENOUGH), else words close enough (0.88, 3+ words). Go now
also writes `context` into each lesson as the reference does, so lessons
kept by one engine are found by the other. benchmarks/learning/near.kos is
off the known-gaps list (20 -> 19). KOSIKA.md's engine/not-yet example now
names `swarm`.

Verified (Linux): 5 scenarios (reworded, other input, other sign, capitals,
too different) x keep-in-Python/Go x ask-in-Python/Go = 20 runs, all the same
answer as the reference's NearLearnTests; the lesson file each engine writes
is identical apart from the time. Go unit tests; go test ./... ok; conformance
154/154 both; agree 218/218 with 19 known gaps; tests/test_lessons.py,
diagnostics and hash stability pass; Go builds for WebAssembly and Windows.

Not verified: recall by meaning with a real embedding model in Go (same
code path as `meaning` tools, but not run here). Known difference left as it
was: with `verify`, Python re-checks a kept answer, while Go skips lessons
for a verified step and asks the model.

## 2026-12-08 · Designs redesign, phase 0: measure before any change

Changed: no Kosika code. Added `designs/sheets/` (6 seen asks, 6 unseen asks
written before any phase 1 code, README, scores-before.json, empty
ratings-before.json), `tools/design-sheet.py` (render the 12 recipes,
picture each with headless Chrome or Edge, contact sheet, blind sheet) and
`tools/design_scores.py` (contrast, hues, empty space, focal point,
balance, repetition, a total out of 100, all from the SVG, standard library
only), and `tests/test_designsheet.py` (21 tests).

Verified (Linux, Python 3.13, Go 1.24, fresh clone of studio 4bc03de): the
six BEFORE pages are byte-identical to the ones go.py makes; a clean clone
with no virtual environment and no installed packages makes the same 12
SVG hashes and scores; both engines draw the same SVG for the six seen asks.
Full suite: see the phase 0 report.

Untested: the script on Windows (Chrome or Edge paths, PowerShell); Aryan's
ratings (none yet); whether the automatic score agrees with Aryan's eye.

## 2026-12-08: Go engine build no longer races (PR #100 Windows CI)
- Done: `native_binary()` builds into a private file name and swaps it in with `os.replace`; if Windows has the old program locked, the new build is used from its own name, and later calls reuse that fresh build instead of building again. Builds also take turns through a lock file (~/.kosika/bin/kosika-native.building): runs that find the program stale wait for the first build, so 4 test workers no longer run 4 whole Go builds at once (that starved a Node component test past its 5 s limit on Windows CI, our best explanation). Six tests in tests/test_engines.py (NativeBuildTests).
- Why: parallel test workers each ran `go build -o ~/.kosika/bin/kosika-native.exe` into the same path, so one started the program while another was still writing it (WinError 32 in test_brain_page on Windows, twice).
- Verified: the new tests fail on the old code (2 of 3) and pass on the new; full pytest on Linux passes apart from 3 tests that also fail here without this change (rust adapter, services replay; environment). Windows: not run here.

## 2026-12-08: Chalkboard C0, fidelity measure (no drawing change)
- Done: tools/chalk-fidelity.py + tools/chalk-line.kos, designs/sheets/chalk-smoke.json (14), designs/sheets/chalk-unseen.json (6, frozen), chalk-before.json, tests/test_chalkfidelity.py (14 tests).
- BEFORE: smoke 72.6, unseen 78.4, all 74.4 of 100; 0 of 20 pass. Sentences are never written in lines; only 3 asked shapes (flow, cycle, tree) have their own form; link labels collide in sequence and back-edge flows.
- Verified: both engines give the same results (20 of 20); new tests pass. Not verified: Windows.

## 2026-12-08: Chalkboard C1, curved links and sentences
- Done: new std module `designs_chalk.kos` (prefix lc_, in kosika/std and native/std, byte-identical, about 19 KB). Chalk lines now draw links as curves like the older colour drawings: gentle bows between neighbours, arcs over the row for forward skips and under it for links back, outward bows round a loop, S-curves in trees. Link words sit beside the curve and step aside from boxes and other words. Sketch marks are smoothed. The structure's sentences are written under the picture ("IN WORDS", numbered). `designs.kos` only routes to it (dz_line_shape, dz_line_figure, dz_line_frame, dz_from_line); `designs_line.kos` exports more helpers, no drawing change. tools/chalk-line.kos draws through the module. Hash baseline rewritten (14 entries).
- AFTER (tools/chalk-fidelity.py --label after): smoke 72.6 -> 80.1, unseen 78.4 -> 87.5, all 74.4 -> 82.3; passing 0 -> 6 of 20; no diagram got worse. The other 14 still miss their own form (layers, hub, timeline, sequence and so on are drawn as flow or tree): that is C2 to C4.
- Verified (Linux): both engines give the same 20 of 20 results; designs.kos tests --with-imports 257/257 both engines; designs_chalk tests 5/5 both; conformance 154/154 both; agree 220/220; tests/test_chalkfidelity.py 15 passed; hash stability passes. Full pytest: 3 failures that also fail here without this change (rust adapter x2, services replay; environment).
- Not verified: Windows; Aryan's eye.

## 2026-12-08: Chalkboard C2, rows and lanes
- Done: `designs_chalk.kos` draws four more forms in chalk: layers (bands of one width stacked, first on top), timeline (time axis, a tick and the time per part, the box hanging under it), sequence (parts in a row, dashed lifelines, level messages in order; an answer to an earlier message is dashed; a message to itself loops), compare (things side by side, rows under them, aspects at the left, faint row rules). The figure keeps flow or tree for the line style's own rules (`lc_base`). `designs_line.kos` exports ln_line, ln_node_w, ln_node_h; no drawing change there.
- Checker: tools/chalk-fidelity.py now judges these four forms by their geometry in the SVG (stacked at one width; order on an axis with the times at their ticks; lifelines and messages in order; columns, level rows, aspects at the left), and a sequence message counts as a link when it joins the two lifelines. Changed before any drawing change: the C1 drawings score the same under it (82.3).
- AFTER (label c2-after): smoke 80.1 -> 87.5, unseen 87.5 -> 91.7, all 82.3 -> 88.8; passing 6 -> 11 of 20; no diagram worse. Unseen c6-login (sequence) still fails form: the checker reads "messages not in order", because two messages between the same two parts are both matched to the first one's arrow. That is a checker flaw, not fixed here (it would change an unseen score).
- Verified (Linux): both engines give the same 20 of 20 results; designs_chalk 10/10, designs.kos 262/262, designs_line 13/13 with imports, both engines; conformance 154/154 both; agree 220/220; test_chalkfidelity 19 passed; hash baseline rewritten (16 entries).
- Not verified: Windows; Aryan's eye.

## 2026-12-09: Chalkboard C3, hubs, rings and boxes in boxes
- Done: `designs_chalk.kos` draws hub (most-linked part in the middle, the others round it on an oval, a curved spoke to each, plain where no link says which way), orbit (centre part, each other part on its own dashed ring, rings growing outwards), nested (each part a dotted frame inside the part before it, or inside its parent) and containers (top parts as dotted frames side by side, their parts in a row inside, links between the inner boxes).
- Checker: these four forms are judged by geometry too (parts all round the hub with a spoke to each; each part on a ring round the centre, rings growing; each box inside the box that holds it). In nested and containers a box inside the box that holds it is not counted as an overlap. Changed before the drawing: C2 drawings score the same (88.8). One later change: "round the hub" first required equal distances (a circle); the seen hub is on an oval, so it now asks for no part inside the hub box and the farthest at most 2.2 times the nearest.
- AFTER (label c3-after): smoke 87.5 -> 94.6, unseen 91.7 -> 95.8, all 88.8 -> 95.0; passing 11 -> 16 of 20; no diagram worse. Unseen c5-teams (hub) passes. Unseen c6-login still fails on the known checker flaw (repeated messages between the same two parts).
- Verified (Linux): both engines give the same 20 of 20 results; designs_chalk 14/14 (97 with imports), designs.kos 266/266, both engines; conformance 154/154 both; agree 220/220; test_chalkfidelity 22 passed; hash baseline rewritten.
- Not verified: Windows; Aryan's eye.

## 2026-12-24 · Kosi builds a small offline study website from a brief

Changed: ask Kosi for a study website with your notes in the ask, and it
proposes a plan, waits for your yes, builds the site in a new folder of its own
(`~/.kosika/kosi/studies/<run>`), checks it in a hidden Edge or Chrome with no
internet, mends it once if a check fails, and keeps a record that can be
replayed (`kosika study-site plan|build|replay`). No model is asked. The builder
is `kosika/app_assets/study_site.kos`; the checks are `kosika/study_check.py`.

Verified (Linux): two briefs written by another model and sealed until the
builder was frozen both passed in round 2, and both replays from a fresh clone
gave identical pages. Round 1 was one pass and one fail. 24 practice briefs
pass. `study_site.kos` 31/31 on both engines, `test_study_site.py` 31. Full
Python suite: 3,012 passed, 3 failed that also fail here on studio. The whole
way from ask to site was run through Studio's server.

Not verified: Windows, the laptop, the Kosi window on a screen, and any brief
written by a person. The reader works by word rules and can miss a wish without
saying so; two cases are in `benchmarks/study_sites/README.md`.

## 2026-12-24 · A study site's plan accounts for every part of the brief

Changed: Kosi's plan for a study website lists each part of the ask, in your
words, as built, partly, left out, can't do, not understood or yours to judge.
The test record keeps the list with the check results, and a new check fails if
any word of the ask is missing from it.

Verified (Linux): two new sealed briefs passed, and replays in a fresh clone
were identical. `study_site.kos` 35/35 on both engines, `test_study_site.py` 34.

Not verified: Windows, the laptop, the look of the longer plan in Kosi's window,
or a brief written by a person.

## 2026-12-25 · Kosika imagines its own pictures

Changed: `std/imagine.kos` (im_) has ideas by joining things that are far apart, judges the
sketches for craft and for being unlike the others, and develops the kept ones.
`software/imagine.js` paints bodies, places and feelings in brush strokes on the CPU, and
`software/imagine.mjs` runs the rounds. `--photo` paints a portrait over a photograph.

Not verified: whether a person finds the pictures good (the judge measures contrast, focus,
balance and difference only), Windows, and the laptop's speed. Hosts and gifts are ten and twelve
hand-built kinds, so Kosika invents combinations and proportions, not a new kind of body.
