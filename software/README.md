# Kosika Software

A 3D animation studio inside Kosika. Kosika writes and checks the shot; the
GPU draws it.

![Kiran looks up](../docs/images/software/kiran-looks-up.gif)

*"Kiran looks up", milestone 1: a 10-second original short in the Kosika
chalkboard look. Every key, the camera and the props were written by Kosika
([examples/software/first_short.kos](../examples/software/first_short.kos));
the viewport below drew it.*

![Kiran catches a spark](../docs/images/software/kiran-catches-a-spark.gif)

*"Kiran catches a spark", milestone 2: an 8-second original short in the
**comic** look. Colour lit in hard bands, halftone dots and hatching in the
shadows, ink printed slightly out of register, speed lines, and one impact
frame. The run and the jump come from the anime library
([std/moves3d.kos](../kosika/std/moves3d.kos)), played on this figure by
[std/software_moves.kos](../kosika/std/software_moves.kos)
([examples/software/spark.kos](../examples/software/spark.kos)).*

![Kiran finds a lantern](../docs/images/software/kiran-finds-a-lantern.gif)

*"Kiran finds a lantern", characters: Kiran crouches with both feet planted,
reaches down for a lantern and lifts it, and the face goes from curious to
surprised to delighted. Nobody keyed the knees or the reaching arm: Kosika
worked them out from "keep this foot here" and "put this hand there"
([std/software_ik.kos](../kosika/std/software_ik.kos),
[examples/software/lantern.kos](../examples/software/lantern.kos)).*

![Kiran finds a lantern, painted](../docs/images/software/kiran-finds-a-lantern-painted.gif)

*The same shot in the **painted** look: semi-realistic bodies with real
proportions, a face that blinks, squints and smiles, lit like a film still
(a cold rim from the moon, the lantern as the warm key light, deep cool
shadows), then painted over with brush strokes, bloom and haze. A floor
becomes a stone roof, a skyline becomes a city of lit windows round the
shot, and stars make it night. Same Kosika file, one word changed: the look.
[`software/look_epic.html`](look_epic.html) is the target frame this look
grew from: an original hero, Veer, raising an orb on a rampart at dusk.*

![Five film styles](../docs/images/software/film-styles.jpg)
*The five film styles: Rangoli and Chhaya, Agni and Vira, Sandhya and Vira's
sword trail. Five are frames of "The clash" and one is from "The standoff",
with only the look changed.*

![The Wind Courier](../docs/images/software/wind-courier.jpg)
*A poster made with `poster.mjs` from "The Wind Courier", in the Nagari style.*

`examples/software/letter.kos` is the next scene in the same city, with two characters and sound: Ira
drops onto the roof of Bhanu, an old kite maker, with a letter.

![A Letter for Bhanu](../docs/images/software/letter-for-bhanu.jpg)

![Veer, the painted target frame](../docs/images/software/veer-painted-frame.jpg)

![Veer raises the orb](../docs/images/software/veer-raises-the-orb.gif)

*"Veer raises the orb", the first short made for the painted look
([examples/software/veer.kos](../examples/software/veer.kos)): dusk, a
planted stance, the head comes up, the arm lifts, the orb lights and its
rings open while the camera circles low, then pushes in to his face.
The painted look also has a depth of field (the focus follows the head, so
the background goes soft in a close-up), drifting embers and film grain;
`draw()` takes `focus`, `dof`, `embers` and `grain` to change them.*

## Kosika imagines

`imagine.mjs` makes pictures nobody asked for in detail. Kosika has a page of ideas, sketches them
all, keeps the few that are both well made and unlike the others, changes those, and paints the
survivors with a brush.

    node software/imagine.mjs OUTDIR --seed 12 --kind being
    node software/imagine.mjs OUTDIR --about "an elephant and a forest"
    node software/imagine.mjs OUTDIR --kind abstract --memory seen.json

![Eight pictures Kosika imagined](../docs/images/software/imagined.jpg)

* **Having ideas** ([`kosika/std/imagine.kos`](../kosika/std/imagine.kos), prefix `im_`). A thing is
  joined to a gift from something far away from it (an elephant, wings), and given a stuff, a place
  and a light. An abstract picture blends two feelings instead, and where they disagree it pulls hard.
* **Being hard to please.** The painter measures every sketch: light against dark, whether the
  subject stands clear, where the eye goes. `im_judge` scores that and how unlike the picture is to
  the others and to older ones (`--memory`), and says why each was kept or dropped (`journal.json`).
* **Developing.** `im_breed` changes what was kept, crosses two, or pushes one part too far.
* **Painting** ([`imagine.js`](imagine.js)). Bodies are melted limbs and thin sheets, lit once, then
  laid down again as tens of thousands of brush strokes that follow the form. It needs no GPU.
* **A real person.** `--photo FACE.png` paints over a photograph you may use. The likeness comes from
  the photograph; Kosika chooses only the light's colour and the brush. It does not draw a real
  person from memory.

The judge measures how a picture is built, not whether it is moving. That stays with a person:
`--like ID` brings back half of a picture you liked in later ones.

## How it fits together

| piece | what it does |
| --- | --- |
| [`kosika/std/software.kos`](../kosika/std/software.kos) | The scene format: parts on a skeleton, keyed tracks, camera keys, props, beats. Ready-made moves (`sw_walk`, `sw_stop`, `sw_look_up`, `sw_point`) and checks (`sw_problems`: unknown parts, keys outside the shot, impossible joint turns, a foot through the floor). |
| [`kosika/std/software_moves.kos`](../kosika/std/software_moves.kos) | Moves from the anime library on this figure: `sw_run`, `sw_jump`, `sw_kick`, or any move with `sw_from_move`. Bones are mapped to parts, and the hips are set by the legs so no foot goes through the floor. |
| [`examples/software/first_short.kos`](../examples/software/first_short.kos) | The first short, as one Kosika file (chalkboard look). |
| [`kosika/std/software_ik.kos`](../kosika/std/software_ik.kos) | Characters. `sw_plant` keeps a foot on its spot while the body moves, and `sw_reach_for` sends a hand to a point, by working out the two-bone turns of the leg or arm (inverse kinematics). The answer is written as ordinary keys, so the viewport, the editor and the checks read it as before. Faces: `sw_face` turns named expressions (calm, happy, joy, surprised, curious, determined, angry, sad, asleep) into four head tracks (smile, brow, open, blink), and `sw_blinks` adds blinking. |
| [`examples/software/spark.kos`](../examples/software/spark.kos) | The second short (comic look): a run, a jump, a catch, and an arm laid over the jump with `sw_over`. |
| [`examples/software/lantern.kos`](../examples/software/lantern.kos) | The third short (comic look): planted feet, a reaching hand, and a face that changes. |
| [`examples/software/veer.kos`](../examples/software/veer.kos) | The fourth short (painted look): Veer at dusk on a rampart, head bowed, then looks up and raises a cyan orb while rings of energy open round him and the camera circles in. Props `warrior` (the bare-chested costume) and `orb` (a glow held in the right hand that also opens the rings). |
| [`software/player.html`](player.html) | The viewport. WebGL2, no libraries, works offline. Three looks (the third, painted, is below), chosen by the scene (`sw_with_look`). **Chalkboard** (the default): white ink, silhouettes found every frame, hidden lines removed with a depth pass, faint guide rings. **Comic**: colour bodies in three light bands, halftone dots in the half-shadow and hatching in the deep shadow, a cool rim light, a halftone sky, ink with magenta and cyan passes out of register, speed lines along the body's motion on screen, impact frames (ink on paper with a burst), and a camera shake after them. Both draw the figure on twos (12 poses a second) while the camera moves on ones. Play, scrub, and record a WebM. |
| [`software/painted.js`](painted.js) | The **painted** look (`sw_with_look(scene, "painted")`). The body is drawn from smooth shapes (round cones blended together) on the same skeleton, by ray marching on the GPU: muscles or a long coat, hands with fingers, a real head with a painted face driven by the face tracks. Lights come from the world: the sun or the moon behind (a hard rim), and every glowing prop (lantern, spark, comet) as a key light. A second pass paints it: a Kuwahara brush filter, broken contours, light rays, bloom with drifting sparks, dust, a film grade. While playing it renders at a lower size and the brush pass scales it up; exports are full size. Studio inlines it into the player page. |
| [`kosika/std/anime_world.kos`](../kosika/std/anime_world.kos) | **Painted 2D worlds** from a few words (`dusk`, `night`, `dawn`; `mountains`, `fort`, `banners`, `cliff`): a three-colour sky with the sun or moon, mountain ranges, a fort with domed towers and banners behind a hill, mist between the layers and dark ground near us. Kosika checks it like a background painter: each layer darker than the one behind it (aerial perspective), the horizon brighter than the top of the sky, every point in the frame. |
| [`software/world.js`](world.js), [`software/world.mjs`](world.mjs) | Paints that world on a 2D canvas: cloud streaks lit from below, a wide sun glow, slopes turned from the sun in shadow, brushed texture, a rim of sunlight on the edges facing the sky, mist bands. `node software/world.mjs "dusk mountains fort banners" out.png` paints one and measures it: the horizon must stay clearly brighter than the ground, each layer darker than the one behind as painted, and the sky must glow. `software/hero.mjs` paints it behind the hero shot (`--no-world` for the old backdrop). |
| [`kosika/std/anime_stage.kos`](../kosika/std/anime_stage.kos), [`software/stage.mjs`](stage.mjs) | **Puppets in a painted world.** Each actor (a `std/puppet2d.kos` pose, an x, a height, facing left or right) stands on the world's uneven ground at its x. Kosika checks the staging: in the frame, not on top of each other, no arm across the face, the sun behind them. `node software/stage.mjs` paints a dusk duel on a cliff: two sword fighters (`as_fighter`, `pp_armed`) drawn as one flowing silhouette each (tapered limbs, feet, a topknot and a sash streaming behind), backlit with a rim of sunlight, a glint along each blade and contact shadows, and measures that each figure is clearly darker than the world behind it and its rim shows (but does not light it from the front). With `clash` in the words, Kosika puts a story light where the two sword points meet (cold steel against a warm dusk, a hot spark against the night) and a mood grade (`as_grade_of`); it refuses a clash when the points are too far apart, the swords are missing, or the flash is the sun's colour. The painter lights the side of each fighter that faces the flash, adds the flash with sparks, and split-tones the frame; the measure says how much of each fighter the clash lights (at least 3%). `--words "dusk mountains fort banners cliff"` gives the frame without it. |
| [`kosika/std/anime_stage.kos`](../kosika/std/anime_stage.kos) (`as_film`, `as_duel_film`), [`software/duel.mjs`](duel.mjs), [`software/stage.js`](stage.js) | **A duel in motion.** Each player is a list of moves (`as_move`: at time t, strike a pose, standing at x, with an ease). Kosika eases the pose and the place between moves and makes a drawing on 2s (12 a second, each held two frames at 24 fps). It checks every drawing: the frame, the ground, the look of every in-between pose, bodies apart, no body part jumping more than 8 in one drawing, the blades meeting at each clash time, each strike's sword point reaching the other's body, and no sword running into a body when no strike is called. A clash flashes and dies away over half a second; a strike flashes where it lands. `node software/duel.mjs` paints the first duel (12 s: closing in, the clash, an attack dodged, the counter-cut, the fall) to an MP4 and a contact sheet, with a slow camera push and a shake on each flash, and measures every drawing as `stage.mjs` does. `stage.js` is the painter both share. The fighters wear clothes drawn over the rig (a tunic skirt that trails in the wind, a broad chest, shoulder guards, wrist wraps, a face in profile), and where Kosika finds a sword point moving more than 6 in one drawing (`as_trails`) the painter draws the smear of the cut: a dark veil of the sweep, ghost blades and a bright edge on the arc. The film is directed: Kosika's shot list (`AsShot`: from a time, a size of wide, medium or close, on both, a player, the clash or the strike; `as_duel_shots`) sets a camera for every drawing that follows its subject, or locks on where a clash or a strike happens. An editor's checks catch a shot under 0.6 s, a jump cut between two shots of the same framing, the clash or the cut happening off screen, a face cut by the frame in a close-up and a fighter cut at the side. The painter paints each shot at its own zoom, so close-ups are sharp. The film is planned half a second at a time so no run passes Kosika's usual call limit. |
| [`kosika/std/anime_planes.kos`](../kosika/std/anime_planes.kos), [`software/planes.js`](planes.js), [`software/ways.mjs`](ways.mjs), [`dusk_ways.kos`](../examples/software/dusk_ways.kos) | **One dusk, three ways.** The same warrior, cut and close-up in 2D (flat drawings), in 2.5D (the same drawings hung at different distances, with a camera moving past them, soft where they are out of focus) and in 3D, to compare what each is good at. |
| [`kosika/std/anime_hang.kos`](../kosika/std/anime_hang.kos), [`software/hang.mjs`](hang.mjs), [`dusk_hung.kos`](../examples/software/dusk_hung.kos) | **A solid man in a painted world.** The 3D figure is drawn on nothing (`KS.cutout` in the player), lit from where the painted sun is, and laid on the painted ground, with a 3D camera that follows the planes' camera. The same cut and close-up as the row above. `node software/hang.mjs OUTDIR` films it. The painted world has one side, so the camera can turn a little round him but not go behind him. |
| [`software/cloth.js`](cloth.js), [`kosika/std/software_heroic.kos`](../kosika/std/software_heroic.kos), [`dusk_cloak.kos`](../examples/software/dusk_cloak.kos) | **Cloth in the wind.** Say "red cloak" or "long sash" in a figure's kit and it hangs free, follows the body and blows in `sw_blow`. `software_heroic.kos` has a guard, wind-up, cut, follow-through and stand with one strong line each. |
| [`software/styles.js`](styles.js) | **Painted skin and hair** in the six film styles: eye sockets, nose, cheekbones, lips, collarbones and muscles are painted where they sit on the figure at rest, so they move with the body. Hair and beards have strands. How strong the muscles read follows the kit words. |
| [`kosika/std/software_acting.kos`](../kosika/std/software_acting.kos), [`close_up.kos`](../examples/software/close_up.kos) | **Acting.** `ac_play([{t: 0, what: "calm"}, {t: 1.2, what: "afraid"}], seconds)` turns one feeling into the next the way a person does: the eyes shut for a moment, the brows lead, the mouth follows, the head joins in, and each passes its place a little and settles. `ac_look` sends the eyes somewhere and back. The feelings are those in `sw_expressions()`, now with afraid, shouting, weeping, laughing, tender, smirking and doubtful. In the film styles the skin moves too: cheeks lift, brows knot, tears run. |
| [`software/wardrobe.js`](wardrobe.js), [`wardrobe.kos`](../examples/software/wardrobe.kos) | **Modern clothes.** Say what a figure wears in its kit, with a colour before each piece: `"young man, yellow bomber jacket, white t shirt, jeans, red trainers, headphones"`. Outer: bomber jacket, hoodie, overcoat (or trench coat, long coat), kurta, dress. Blazer. Under it: t shirt, or shirt (with a collar). Legs: jeans, wide trousers, trousers, pleated skirt. Feet: trainers, loafers, knee socks. Also tie, scarf, headphones, watch, chain, and a hair colour ("pink hair"). Zips, pockets, stitching, buttons and embroidery are painted where they sit on the garment, so they move with it. Film styles only. |
| [`kosika/std/software_hands.kos`](../kosika/std/software_hands.kos) | **Gestures.** `hd_play("", "r", [{t: 0, what: "rest"}, {t: 1, what: "two"}], seconds)` turns one gesture into the next: the wrist leads and the fingers follow one after another. Twelve gestures: rest, open, stop, fist, point, two, thumbs_up, call, pinch, grip, droop, beckon. `hd_wave` waves. Each finger also has its own track on a forearm (`index`, `middle`, `ring`, `little`, `thumb`, 0 to 1), and the wrist has `bow` and `tilt`. |
| [`software/look_epic.html`](look_epic.html) | The painted target frame (Veer, dusk, an orb and energy rings), drawn with `painted.js`. `?cam=ex,ey,ez,lx,ly,lz,fov,roll` moves the camera. |
| Grey pass (`clay` look) | Animate in grey first, then style, like a 3D package's solid view. Every body is one light grey under smooth studio light (a key, a fill, sky light, a soft highlight and a faint rim) on a metre grid floor with a soft contact shadow, and nothing is coloured, so staging, timing, the camera and the light can be judged on their own. The **Grey pass** button under the viewport flips any shot to clay and **Style pass** flips it back to its own look at the same moment; in the editor the Look menu has **Grey (clay)**, and `player.html?look=clay` opens any shot grey. The animation is the same in both. |
| Set pieces and the 360° camera | Grey stand-ins for building a set, like blocking out a level: `sw_block` (a box), `sw_steps` (a flight of steps) and `sw_pillar`, each placed by number and turned any way, drawn in every look. In the editor, **+ Block**, **+ Steps** and **+ Pillar** add one and its dials move, resize and turn it; Save writes it into the shot. `sw_orbit` writes a camera that circles a point (a full 360° or any part of it) while its distance and height change, aimed at the subject the whole way; the viewport glides through its keys at an even speed. Kosika checks every shot for a set piece standing between the camera and what it looks at (or the body below it) and says when, as in `examples/software/temple_steps.kos` and `examples/software/turnaround.kos`. `sw_frame_problems` is a director's framing check, five times a second along the real camera path: the figure out of the frame, the frame cutting it at the ankles (show the feet or cut well above the knees), and the top of the head cut off in a shot wide enough to show the feet. It is advice, not an error, so a shot adds it to its problems when it wants it, as those two shots do. |
| Moving set pieces | The grey pass is for animating the set too, not just the figure. `sw_ball` and `sw_ramp` join the block, steps and pillar. `sw_move(n, axis, keys)` keys set piece n (counted from 1 as the editor lists them) on `x` and `z` (slide, metres), `lift`, `turn` (degrees), `swing` (a block turning on its left edge, like a door) and `roll` (a ball, which rolls toward its own +z, so its turn sets the direction). In the editor, pick a piece, scrub to a moment and turn its **Move** dials to key it there; its keys show on the timeline, and **Clear its moves** removes them. Kosika says when a track names a piece that is not there, uses an axis the piece cannot (only a ball rolls, only a block swings) or sinks a piece into the floor, and the view check follows moving pieces, so it says when one comes between the camera and the figure. See `examples/software/yard.kos`. |
| Anime timing ([`kosika/std/software_anime.kos`](../kosika/std/software_anime.kos)) | What makes action read as anime is mostly timing. `sw_on_twos` holds the body on each pose for two frames and then snaps to the next, while the camera keeps moving smoothly on ones. `sw_freeze` stops the whole shot for a beat on a hit, and `sw_shake` jolts the camera and lets it settle. `sw_lean` leans a move, such as a run driving forward. Key poses are joint lists that `sw_pose` drops in at any moment: `sw_neutral` (rest), `sw_ready` (wind-up crouch), `sw_tuck` (top of a jump), `sw_hero_landing` (three-point landing) and `sw_hero_stance`. In the editor, the **Pose** menu keys any of them at the playhead. See `examples/software/leap.kos`: a wind-up, a run, a tucked leap over a crate, a hero landing with a freeze and shake, then a stance and a push in. The framing check now knows a crouched or kneeling figure keeps its feet on the floor. |
| Trees grown by rule | `sw_tree(x, z, height, spread, seed)` grows a grey stand-in tree from a seed: a trunk that splits three ways, branches that split twice more, and leaf masses at the tips. The same seed always grows the same tree, another seed a different one, and the viewport draws exactly what Kosika grew. It is a blockout: styling can later turn the same tree into a magical or heavenly one. A `sway` track sets how far its crown moves in the wind; `sw_wind` makes a breeze with gusts at chosen moments. In the editor, **+ Tree** grows one and its Move dials include **Sway (wind)**. |
| Flight and following cameras ([`kosika/std/software_fly.kos`](../kosika/std/software_fly.kos)) | `sw_fly(t0, t1, points)` is a move made from a path, the way games do it: the hips follow a smooth curve through the points at a steady speed that eases to a stop. Kosika works out the body from the motion: it faces where it travels, tips over toward level at speed, stands up as it climbs, goes head first in a dive, banks into turns by how fast it turns, and comes upright to land. `sw_track_cam` is a tripod camera that turns to watch the figure; `sw_chase_cam` rides behind it like a third-person game camera. `sw_path_problems` says when the figure goes through a set piece or the floor. See `examples/software/flight.kos`: Kiran takes off by a tree, climbs around it, turns hard behind it, comes over the top and dives into a hero landing, with the tree swaying in the gusts. |
| Action: swords, knockdowns, throws ([`kosika/std/software_fight.kos`](../kosika/std/software_fight.kos)) | A `sword` prop is held in the right hand; when a swing moves the tip fast, the viewport fills in the blade's smear across that drawing, the way drawn action does (a running arm does not trigger it). `sw_swing(tracks, t0)` lays a swing over any move: guard, a wind-up that holds, a strike that arrives in two frames, follow-through, back to guard. `sw_knockdown` throws the figure back onto its back with a bounce; `sw_get_up` brings it back through held poses (sitting, squatting, crouched, guard) so the feet never pass through the floor. `sw_throw(n, t0, t1, from, velocity, r)` moves a set piece under gravity: it bounces lower each time and rolls to a stop. See `examples/software/sword.kos`: Kiran cuts a ball off one post, then another, and the second comes down on his head. |
| Motion path | **Show path** under the viewport draws where the figure's hips go over the whole shot, brighter up to the playhead, with a tick each second, like a 3D package's motion path. In the editor each second has a handle: drag it to reshape the path there, and the keys near that moment move with it, most at the handle and fading to nothing at the **Drag reach** (half a second to two either side, or that key alone), like proportional editing. Shift-drag lifts it. With **turn with it**, where the path bends the figure turns by the same angle, so it keeps facing the way it was going. |
| Combos, dodges and footwork, in grey | `std/software_fight.kos` adds the moves a sword fight is made of. Attacks: a backhand return cut and a lunging thrust, chained with the forward cut into `sw_combo` (three blows in a breath, 1.5 s). Answers: `sw_sway_back` (lean away and give ground), `sw_duck_at` (drop under a flat cut) and `sw_side_step` (step off the line of a thrust). `sw_shift` carries the hips from place to place with a dip as the weight changes feet, and `sw_feet_of` plants and steps the feet under them. Each forearm has a wrist (a `wrist` track, -90 to 100 degrees; the editor shows it as a dial): 0 holds the blade out ahead of the fist and about 80 runs it on along the arm, so a thrust is in line and a raised sword points at the sky. `sw_keep_up` (in `std/software_ik.kos`) reads the feet 24 times a second and lifts the hips just enough wherever a blend between poses would sink a foot. The new poses and the combo are in the editor's Pose and Move menus. Live checks and the Critic: while editing, a box at the top right of the view lists what is wrong in the drawing at the playhead by the rules Kosika's checker uses on Save (a foot more than 2 cm into the floor, a blade's cutting two thirds within 15 cm of another figure's body, two bodies within 28 cm, a joint keyed past 170 degrees), and a foot handle in the floor turns red. Kosika and the viewport now read every track along one curve (`sw_slope`/`keySlope`: a cubic through the keys that is flat where the motion turns or holds, so it never overshoots a key); before, Kosika read straight lines between keys while the view drew Catmull-Rom curves, up to 2 cm apart, so a dip on screen could pass Kosika's check. "Critic" sends the frame as drawn to a free vision model (OpenRouter's free ones, then a local Ollama vision model) and shows its notes, labelled as that model's opinion. Onion skin and paths for any figure: "Onion skin" draws the chosen figure's bones a sixth, a third and half a second either side of the playhead (before in the look's ink, after in its accent), and "Show path" now shows, and lets you drag, the path of whichever figure the chosen part belongs to (the first figure when nothing is chosen). A crowd is one item: the editor lists its members as "crowd (16)", and picking it, then one of its joints, gives dials that move that joint on every member at once, each keeping its own lean; with Ripple on, each member's key lands later the further it stands from Kiran (6 m a second, the front rank first), and it holds still until its turn. One dashed purple handle in the view moves the whole crowd along the floor. Studio gives a saved shot 120,000 calls, since checking a crowd of 16 frame by frame takes about 40,000. Grab and pose: in the editor every hand and foot of every figure has a handle in the view (orange hands, blue feet). Drag one and the arm or leg follows it, solved the way `sw_solve_limb` solves a limb (the page's copy gives the same turns to seven decimals), keyed at the playhead and held within Kosika's 170-degree joint limit; Shift-drag moves a foot along the floor, and dragging a selected part's own body bends and leans it. A spot out of reach is reached for as far as the limb goes. The Kosi bar (the editor's line above the view): type a beat in words, "the rival attacks with a combo, Kiran ducks, then he thrusts and the rival falls", and Studio hands it to `std/software_words.kos`, which reads who does what and when by plain rules (no model), keys each move from the playhead, lifts the hips where a blend would sink a foot, and names any part it couldn't read rather than guessing. Pass-through: `sw_contact_problems` reads a whole fight eight times a second and tells you, with times, wherever a blade is inside the other fighter outside a planned hit, or the two bodies stand in one place; it reads every figure many times over, so it belongs in a test rather than in the shot. Hits that land: `sw_combo_parried` stops the first cut dead on a parry and bounces it off, and `sw_blade` and `sw_blade_gap` let Kosika measure where two blades are and check they really meet; `sw_struck` folds a body round a landed thrust and throws it back, with `sw_freeze` (a hit-stop) and `sw_shake` (a camera jolt). `examples/software/exchange.kos` is a 7 s fight built from them, in the grey pass: the rival's combo, Kiran's sway, duck and side-step, his answer (the first cut parried, the blades measured 3 to 10 cm apart through the bind), the thrust landing with a hit-stop, the rival down on one knee, the sword raised. |
| A real body on the stickman, the Blender way | Blender puts a character on a skeleton by binding one mesh to an armature "With Automatic Weights". `std/software_skin.kos` does the same with Kosika's own pieces: the mesh is the measured person from `std/bio3d_skin.kos` (about 31,900 points), the armature is the stickman, the person's joints are fitted onto the stickman's, and each point gets weights for its two nearest bones among those its part may follow (a leg never follows the other leg, the chest never follows a raised arm). `examples/software/bind_person.kos` binds and checks it; `node software/bake_skin.mjs bound.json person` bakes it to `software/skin_person.js`, as Blender saves a bound body in the .blend. A kit prop `kit: measured person` then draws that figure with the body, posed on the GPU from the same tracks as the stickman; `examples/software/clash_measured.kos` is the clash with Kiran as the measured person. Limits: the hands do not grip (no wrist or finger bones yet), the head has no drawn face, and a shoulder folds a little when the arm swings far back. |
| Cutting to music | `std/software_edit.kos` cuts shots from several scenes together. `sw_cut` takes a stretch of one scene; `sw_edit` lays the cuts end to end at a tempo, makes each a whole number of beats, and slides a cut with an impact in it so the impact lands on the beat. `sw_score` writes the music from the picture with `std/designs_music.kos` (a drum on every beat, a chord per bar, a hit on every cut, a thump and a rising tone into every impact, a knock where dust puffs up) and `sw_edit_graph` turns it into an ffmpeg graph, so the sound is synthesised locally. `sw_edit_problems` flags a missing scene, a cut past its scene's end, or one under half a second. "Trailer" cuts the valley, the standoff, the fort and the clash into 11 seconds at 120 beats a minute. Building four scenes takes about 20,000 calls, over Studio's 10,000, so run it from the command line with `--max-function-calls 20000`. |
| Films: [`kosika/std/software_film.kos`](../kosika/std/software_film.kos), [`software/film.mjs`](film.mjs), [`meghpur.kos`](../examples/software/meghpur.kos) | **Several shots joined into one film, cut to any music.** A cut list says which stretch of which shot, how each joins the one before (`cut`, `dissolve`, `wipe`, `black`, `flash`), the titles and the music. Kosika moves each cut to the nearest beat, puts a chosen moment (`sf_hit`: a landing, a door) on a beat, lets a spoken line finish, never lets in frames of a shot's next camera angle, and says in plain words what an editor would object to. `node software/film.mjs examples/software/meghpur.kos film.mp4` draws the shots, shows spoken lines as captions, writes a score that follows the cuts, and joins it all to the frame. Add `--music my_track.wav` for a track of your own: [`software/beat.js`](beat.js) finds its beats, also when it was played by hand, and the cuts move to them. Voices are off unless the cut list says `voices: true`; then the music drops while somebody speaks. It also writes subtitles and a sheet with the whole edit on one page. Drawn shots are kept, so a new cut or a new track takes seconds. Videos (MP4, MOV, WebM) can be shots too. |
| Effects and worlds | `std/software_fx.kos` declares effects as props the viewport draws in every look: `sw_dust` (puffs that grow, spread and settle), `sw_debris` (chunks thrown out with gravity that come to rest, the same every time from a seed), `sw_fire` (flames flickering on twos, rising embers) and `sw_water` (a pool with drifting ripples). Dust can be worked out instead of placed: `sw_landings` finds each moment a foot comes down from the air and how fast, and `sw_dust_on_landings` puts a puff there, bigger for a harder landing, so moving the jump moves the dust. "The fort" uses them all: a leap off a 3 m wall into a courtyard. |
| Fight moves and poster poses | `std/software_fight.kos` adds `sw_parry` (the blade held across above the head in both hands) and `sw_parry_at` (snap into it, hold the blow, back to guard), `sw_low_draw` (the crouch before a lunge), `sw_leap_strike` (the top of a leap, blade over the head), `sw_kneel` and `sw_sky_raise` (the sword held high: a poster frame). Every grounded one stands on the floor (a test). The Pose menu keys any of them at the playhead. "The clash" is a whole fight built from them: parry and counter, the blades meeting with a freeze, springing apart, a leaping strike, the rival cut down, and a poster frame to end. The hand has no wrist yet, so a raised blade lies level rather than pointing up. |
| Simple stand-ins | `sw_hill(x, z, width, height, depth, turn, ...)` is a mountain or raised ground: a block whose top is narrower than its base, so its sides slope; big ones make a range behind a scene. `sw_plain_tree(x, z, height, crown, ...)` is an ordinary tree: a trunk and one round crown, which the wind can sway. Grow a full tree (`sw_tree`) only for a tree that matters. Both are set pieces: **+ Hill** and **+ Plain tree** add them in the editor, and Kosika checks that no figure walks through them and that they never hide the figure from the camera. "The valley" uses both. |
| X-ray layout view | The **X-ray** button (or the Look menu's "X-ray (layout)", or `"look": "xray"` in a shot) shows every figure as a see-through stickman with its skeleton inside: a bone from each joint to the next and a ring at every joint, shown through bodies and set pieces alike, with set pieces see-through and drawn by their edges. No characters and no colour: block out scenes, poses and motion here; the characters (kits) and the look go on afterwards, on the same skeletons. Press **Characters** to go back to the look the shot had. |
| Crowds | `std/software_crowd.kos`: `sw_crowd` lays members ("crowd0", "crowd1", ...) out in staggered ranks facing a point, with a little jitter in place and heading; `sw_crowd_parts` gives each a slightly different build; `sw_crowd_moves` holds them on guard, breathing at their own rates (`sw_sway`), and sends an action through them like a wave from a leader, reaching each member as the wave front gets there. Everything comes from the member's index and a seed, so a crowd is the same on every engine. A kit at -1 (`sw_crowd_kits`) describes every member without its own; several take turns down the ranks. The viewport sculpts a crowd from a few shared meshes, colours each member a little differently and gives each a contact shadow; Kosika's checks read one figure at a time, so a crowd of sixteen checks in a few thousand steps. "The standoff" is Kiran against a band of sixteen. |
| Weight | `sw_feet_of(scene, who, t0, t1, step)` (std/software_ik.kos) keeps feet planted the way game engines do: the keys say where the hips go, and each foot stays where it landed while the body moves over it, stepping (lifting 8 cm over `step` seconds) when the hips travel 28 cm from its place in the stance, and stepping back into place when the hips stop. `sw_slide_problems(scene)` says when a planted foot skates more than 10 cm, for any figure; it found glides in most of the older example shots. `sw_hit(tracks, t, power)` (std/software_anime.kos) is taking a blow: the chest snaps back and springs, the head whips back a beat later and further, the arms fling; `sw_wave` is the damped spring under it, for any follow-through; `sw_breathe` keeps a standing figure alive. The duel uses all four and its feet never slide. |
| Characters by description | A `kit: <words>` prop sculpts a figure from plain words in the grey pass and the comic look too, not only the painted one: a body with muscles, hands, a head with brow, nose and ears, hair, and a thin ink outline. `anime` gives it an anime face: a small nose, a pointed chin, and drawn eyes with a white, a coloured iris, a pupil and a shine, which blink, squint and widen with the face tracks. `spiky hair` gives anime locks. The prop's `at[0]` says which figure (0 the first, 1 the second), so each can be described on its own. Colours come from the look: greys in the grey pass, a teal jacket and amber eyes for the first figure and a crimson sash and blue eyes for the second in comic. |
| Two figures | A second figure's parts are named `rival.chest` and so on, hanging from `rival.root`. `sw_figure_as("rival", 1.18)` builds one as tall as the first but heavier (`bulk` widens the body and spreads the shoulders and hips), and `sw_as("rival", tracks)` hands it any move or pose from the library. The viewport draws it in its own colours (a shade darker in the grey pass; a crimson coat and white hair in comic), with its own face, hair and shadow; a `sword` prop with `at: [1, 0, 0]` goes in its hand. Kosika checks both figures' feet and both against the set, and says when the two pass through each other. See `examples/software/duel.kos`. |
| Move menu | **Move** adds a whole move at the playhead as keys you can then adjust: a sword swing, a jump forward (`sw_hop` in [`std/software_anime.kos`](../kosika/std/software_anime.kos): a crouch, the knees tucked at the top, a held landing, a snap up into the stance), being knocked down, or getting up. The figure starts where it stands and travels the way it faces; inside the span a move covers, its keys replace the old ones, as `sw_over` does in Kosika. The poses and moves are a table of data in the page that `tests/test_software_moves.py` checks against Kosika's own, so the menu and the language cannot drift apart. |
| Film styles (`agni`, `chhaya`, `vira`, `rangoli`, `sandhya`, `nagari`) | Six original looks any shot can wear, whatever it was animated in. **Agni**: a dusk of slate and ember, heavy ink, sword cuts that burn. **Chhaya**: moonlight, deep blacks, one cold accent, ink in the air. **Vira**: bright, clean, glossy hero colour with beams. **Rangoli**: many prints in one frame, with dots, splatter and colour out of register. **Sandhya**: golden dusk, long shadows, soft painted ranges. **Nagari**: ink line and watercolour, with washes that slip outside their lines. A style is data in [`kosika/std/anime_styles.kos`](../kosika/std/anime_styles.kos), and Kosika checks it before it is painted: ink is the darkest thing, each figure stands off the ground, the horizon and the other figure, hills pale with distance, the accent is kept for what matters, and no two styles look alike. [`software/styles.js`](styles.js) paints it (cast shadows, cel light cut hard, contours that swell and taper, hatching or dots, rim light, a sky for each style, trails behind a fast blade, bloom and grain). To change one, edit the Kosika file, run `kosika-native run examples/software/film_styles.kos --json > styles.json`, then `node software/bake_styles.mjs styles.json`. Pick one in the Look menu, or export with `node software/export.mjs scene.json out.mp4 1280 720 rangoli`. |
| Hands and clothes | In the film styles each hand has five fingers of two joints. A `hand` track on a forearm runs from -1 (spread flat) through 0 (at rest) to 1 (a fist), and an `index` track straightens the pointing finger: `sw_track("fore_l", "hand", [sw_key(0, 0), sw_key(0.4, 1)])`. Without a track the fingers follow the arm: a guarding arm makes a fist, an arm thrown wide opens, a hanging one rests, and a hand with a sword stays shut. Clothes carry woven borders, pleats and creases, a stripe down the trousers and a crest on the back, laid out on the garment so they move with it. The kit word `satchel` adds a courier's bag. |
| A whole city | `sw_city(base, clear, tall, seed, size, from, to)` grows a city of hundreds of towers round a scene: stacked blocks, banded towers, temple spires, domed halls, and ropeways between the roofs. The same seed always grows the same city, and `clear` keeps the middle open for the figures. `sw_city_rising` makes it rush past, for a fall. `sw_spire` is a carved temple top to stand on. The film styles paint windows, doors, ledges and washes on every wall; the plain looks draw boxes. Kosika says when a city would stand on the figures. [`software/city.js`](city.js) builds it. See "The Wind Courier" (`examples/software/courier.kos`), a short in four shots. Near towers are carved: windows sunk into the wall, so their reveals shift as the camera moves, with frames and sills; ledges that throw shade; carved bands of diamonds, petals or discs; pillars, corner piers and tiled, ribbed domes; and balconies on the closest. Far ones keep only their shape. |
| A rooftop, a kite, a letter | `sw_terrace(x, z, w, d, drop, from, to)` is a carved rooftop to stand on, with a rail and a small pavilion. `sw_kite(x, y, z, who, size, from, to)` flies a paper kite on a line from a figure's right hand, and `sw_letter(who, side, from, to)` puts a sealed letter in a hand; two of them, end to end, pass it on. `sw_reach_of` sends any figure's hand to a spot. A `scarf` may end its `at` with the way the wind blows, `[x, z]`. |
| Older characters and their clothes | New kit words for the film styles: `elder`, `turban`, `shawl`, `robe` and `long beard`. Words that name a colour (`brown skin`, `saffron cloth`, `indigo coat`) are mixed into the style's own palette. |
| Life in a figure | `sw_life(who, side, amount, from, to)` gives a figure what happens between its key poses. Standing, it carries its weight on one leg (`"l"` or `"r"`), with the hips and chest tilted against each other, and drifts a little. Its head moves first and its arms last, and a quick move gets a small wind-up and a settle. The feet stay planted, and so does a hand on a sword, on the floor or passing a letter. [`software/life.js`](life.js) adds it as each frame is drawn, so it costs no keys, and a scene without it looks as it did. A shot paused in the editor shows its keys alone |
| Speech | `sw_say(who, t, "This letter is for you.", pace)` in a scene's props makes a figure say a line, and `sw_talk(scene)` moves its lips. `std/software_speech.kos` works out the sounds, their lengths and the tune of the voice, and both the lips and the voice come from that one plan. [`software/voice.js`](voice.js) speaks it from numbers, with no recording and no model, in a voice that fits the figure's kit words (`young woman`, `elder`, `child`). A word it does not know is spelled out in place, as in `{AY1-R-AH0}`. `sound.mjs` writes the words as subtitles, in an `.srt` file, and speaks them only with `--voices` |
| Sound | `std/software_sound.kos` reads a finished scene and plans its sound: wind and cloth from how fast the figures move, a step or a thud where a foot comes down, paper as a letter changes hands, and music whose phrases start on the scene's beats. `software/sound.js` plays the plan from its numbers, with no recordings: `node software/sound.mjs scene.json film.wav`, then `node software/export.mjs scene.json film.mp4 1280 720 --sound film.wav`. |
| Posters | `node software/poster.mjs scene.json poster.png --at 7.5 --title "THE WIND\|COURIER"` draws one moment of a scene at poster size, with its own camera if you give `--eye`, `--aim` and `--fov`. The title is set in Kosika's own block capitals ([`software/lettering.js`](lettering.js)), so no font is needed. |
| Film figures | In the film styles every figure is built by [`software/figure.js`](figure.js) instead of the plainer body the other looks use: a trunk, limbs and face cut from measured sections (seven and a half heads high, shoulders about twice the waist, a woman's build of its own), hands with fingers, a coat with collar, lapels, sash and boots for a hero or a bare chest and gathered trousers for a warrior, a smooth face with drawn eyes, brows and mouth that follow the face tracks, and hair made of tapering locks (`spiky`, `short` or `long` hair, a `braid`, a `topknot`). The words in a `kit:` prop choose the hair, beard and build, and the face: `square jaw`, `narrow jaw`, `high cheekbones`, `big nose`, `hooked nose`, `small nose`, `heavy brow`. Hair, the sash's tails and the coat's skirt hang on damped springs: they are late when the figure sets off, swing past when it stops, and settle, with a little wind. The springs are run over the last second before each frame, so any frame can still be drawn alone. The four face tracks are read together as a feeling: brows down bares the teeth and flattens the lids, brows up with a frown is grief, a full smile shuts the eyes into arcs. The jaw drops as the mouth opens, and the eyes follow the nearest other fighter. It wears the same skeleton, so no animation changes, and the grey, comic and chalkboard looks are untouched. |
| [`software/export.mjs`](export.mjs) | Exact frame-by-frame export to MP4 (Node, Playwright, ffmpeg). A fifth argument draws the shot in another look: `node software/export.mjs spark.json spark_grey.mp4 1280 720 clay` for the grey pass, or `comic`, `chalkboard` or `painted` for a styled pass. |

## Make the short

```
kosika-native run examples/software/first_short.kos --json > software/scene.json
kosika-native run examples/software/spark.kos --json > software/spark.json
kosika-native run examples/software/lantern.kos --json > software/lantern.json
```

Open `player.html?scene=spark.json` for the second one.

Then open `software/player.html` from a local server (for example
`python -m http.server` in the repo, then
`http://localhost:8000/software/player.html`), or drop `scene.json` onto the
page. **Record video** saves a WebM. For an MP4 with every frame exact:

```
node software/export.mjs software/scene.json kiran.mp4 1920 1080
```

## Edit a shot in Studio

Open Studio and choose **Software** in the menu. The editor opens a shot by
running its Kosika file, so what you see is what Kosika built.

- **Pick a part** by clicking it in the viewport or choosing it in the list.
  The dials turn it: Bend, Twist and Lean. The root also has Place dials that
  move the whole body.
- **Autokey**: moving a dial sets a key at the playhead (snapped to 1/12 s).
  `K` keys every axis of the part, `Delete` removes its key, `Ctrl+Z` undoes,
  and the arrow keys step a frame.
- **Timeline**: amber diamonds are the selected part's keys, blue squares are
  camera keys, and beats are written along the top. Click or drag to move the
  playhead.
- **Camera**: **Free view** lets you drag to orbit, Shift-drag to pan and
  scroll to zoom. **Key camera** keeps that view at the playhead.
- **Save** writes the shot as a new Kosika file made only from
  `std/software.kos`, runs it, and keeps it only if it builds.
- **Faces**: pick the head to get Smile, Brows, Mouth and Blink dials, and an
  Expression list that keys a whole named face at the playhead. The problems
  shown are Kosika's own (`sw_problems`). The Kosika source is under
  **Kosika code**.

The examples are read only. Your shots are saved in
`~/Kosika Software/shots` (or the folder named by `KOSIKA_SOFTWARE_HOME`),
and each one runs on its own:

```
kosika-native run "~/Kosika Software/shots/my_shot.kos" --json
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

- The comic short (20 tracks, all checks) builds in about 0.8 s on the Go
  engine inside the default limits of 10,000 calls, and exports 192 frames
  at 1920x1080 in about a minute on the same cloud machine.

## Kosika Anime

Whole episodes from a plain-words request: `node software/anime.mjs
examples/anime/first_light.json first_light.mp4` checks the request, draws a
storyboard with Kosika Designs and films every shot. See `ANIME_GUIDE.md`.

## Kosika Face

`std/face_planes.kos` builds a face from words ("broad warrior, square jaw,
heavy brow, hooked nose, full beard, topknot, earrings") the way a portrait
artist builds one: the eye line at half the head, three equal thirds, eyes a
fifth of the face wide and one eye apart, the nose as wide as that gap, the
mouth as wide as the pupils. The head is a table of rows and forms anyone can
read or extend, with six expressions (calm, resolve, rage, pain, shout,
grief). `fp_problems` measures the proportions and refuses a face that breaks
the canon.

`software/face.js` draws it from any turn: cel light with cast shadows from
the nose, brow and jaw, a rim light, ink that is thick in shadow and thin in
the light, eyes, lips, beard and hair strands, jewellery.

```
node software/faces.mjs faces.png          # the sample cast, three turns, six expressions
node software/faces.mjs --check            # measure every head as drawn; fails if off the canon
node software/faces.mjs out.png --words "young woman, braid, full lips, nose ring"
```

## Next

Planting and reaching from the editor (drag a hand to a spot), the anime
library's 32-joint body in the viewport, glTF in and out, and the agent film crew (Writer, Storyboard, Modeller,
Rigger, Animator, Critic).
