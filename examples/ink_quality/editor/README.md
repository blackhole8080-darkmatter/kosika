# Kosika Software: Visual Editor

Kosika Software V1 is a local editor with Gallery, Project and Stage. It does not need Kosika Studio or a cloud account. It can run scene workflows with either the Python or native Kosika engine.

## Start the editor

Tested on Linux with Python 3.10, ImageMagick 7 with the `RSVG` delegate, Fontconfig, DejaVu Sans Mono (regular and bold), and Python `fonttools`. The native Kosika CLI is optional. Linux/WSL has a straightforward dependency path; native Windows has not been tested.

From the repository root:

```sh
python -m pip install -e . fonttools
python examples/ink_quality/editor/serve.py
```

Open **http://127.0.0.1:8765** in a browser. It opens Gallery directly; **/gallery** is still an alias for the same page. Keep the terminal running. Use `--port 8766` for a different port or `--engine /path/to/kosika-native` to use the native CLI. On Windows, the launcher equivalent is `py -3.12 examples/ink_quality/editor/serve.py`; native Windows is not certified.

The old single-page art-lab UI and its browser-only assets were removed. The underlying `.kos` studies, render and edit APIs, and the separate `/knowledge` page remain available. This does not migrate saved projects from the retired poster UI into Gallery.

## Gallery, Stage and Project workspaces

Select **Open sample** in Gallery to open seven test shots in Stage: Threshold, Cartographer’s studio, Moss Reading Chair, Recognition, Lantern Landing, Windward and Ember Gate.

- **Gallery** opens the sample, resumes the current project, or creates an empty one.
- **Project** edits the project and shot names, adds test scenes, and duplicates or reorders shots. Each shot keeps its own ID, source and camera. **Stage** opens the selected shot without creating a copy.
- **Stage** fills its editor window. Small controls sit over the viewport, with mode buttons at the top, tools at the left, quick views at the upper right, and the shot selector and current camera or zoom at the bottom. Layers opens over the viewport without resizing it. The menu includes browser Full screen where supported. Gallery and Project remain separate views.
- **3D** offers live camera drag, corridor preset dolly, studio orbit presets, field of view, canvas picking and a linked Layers popover. The layer eyes change visibility immediately. 3D camera edits share project Undo and save with the shot. Selection, layer visibility and tool state are for the current session.
- **2D** and **2.5D** are available on the existing Threshold shot. In 2D, drag to pan and use the zoom control. In 2.5D, drag or scrub through the 40-frame depth preview; the step buttons move one frame at a time. The 2D viewport framing and 2.5D scrub position are remembered when switching modes in the same session, not in a saved project. These are stored test fixtures, not a new drawing or animation engine; other shots do not automatically get a 2D or 2.5D version.
- The project file keeps shot order, names, source refs and 3D cameras. Older Threshold v1 files migrate on open. **Export PNG** saves the viewport image without tools or selection highlights: the original still in 2D, the current 960 × 540 preview frame in 2.5D, and the current 3D camera at its preview resolution. No tool changes art or adds new geometry. Native Windows and mobile-device browsers haven't been certified.

The saved project model lives in `static/workbench-project.js`; runtime view controls live in `static/viewport.js` over the shared renderer. Run the project-model checks with `node --test examples/ink_quality/editor/test_workbench_project.cjs`.

### Onion skin

On **The Witness** and **The Wayfinder: Turn**, press **Onion skin** at the left to see the drawing before (red) and after (blue) as tinted lines over the current one. The menu sets how many drawings away to look; held drawings count once. The ghosts hide during playback, never appear in PNG export and are not saved in the project. Another moving shot needs one row in `onionShots()` in `static/onion-skin.js`. Run its checks with `node --test examples/ink_quality/editor/test_onion_skin.cjs`.

### Moss Reading Chair material study

Open the sample project and choose **Moss Reading Chair** from Stage's shot menu. Toggle **Plain / Styled** under the quick view buttons. Both finishes use the same rounded mesh, lens, angle and warm backdrop. Styled adds separate fabric and walnut color ramps, a procedural woven pattern, dark contour edges and a warmer ground-shadow cue. Your camera edits save as usual. The finish toggle is a session-only comparison; PNG exports the selected appearance. It is a 3D test shot, not part of Threshold or a new 2D preset.

The original chair proportions, upholstery colors, cushions, and walnut frame arrangement are authored numbers. `upholstery_study.kos` computes the rounded mesh, tilted parts, tonal ramps and 16 × 16 weave sample. The browser computes smooth normals, triplanar texture sampling, the depth buffer, contour pixels and projected soft ellipses for grounding. No texture image, Blender file, generative model or copied reference mesh is used. Ground shadows are stylized cues, not ray-traced or per-triangle light shadows. No generic sewing simulation, texture editing or material graph is added.

Local agent endpoint: `POST /api/upholstery-study` with `{"palette":"moss"}` or `{"palette":"lake"}`. Both use the same geometry; the workbench shows Moss. Older editor versions will not recognize the new chair fixture; apply the viewport-first patch before this follow-on.

### Recognition and the 3D surface grid

In the sample project, choose **Recognition · Prison corridor**. This is an alternate 2D shot setup for the existing Psycho Society recognition beat. It reuses the existing flat face drawings, with newly authored framing, staging, set, and cold-window/warm-lantern light cues. **Values / Color** keeps the framing locked; pan/zoom changes only the viewport, not the 960 × 540 PNG. No new story line, animated performance, or 3D character rig is implied. Kosika assembles the vector scene, repeats mortar and dust marks from rules, and emits both versions; the browser composites the SVG lights and rasterizes PNG. Windows and physical devices were not checked.

In 3D shots, **▦ Surface grid** draws visible mesh edges over shading; the chair suppresses its rounding patches' internal triangulation diagonals. This is not a floor grid or a topology editor. The overlay is off by default, belongs to the current shot session, and never appears in clean PNG export. Apply this patch after the optional Moss Chair delta, which it uses as the baseline.

### Lantern Landing: the same anime shot in 2.5D and 3D

Open **Lantern Landing** from the sample project's shot menu. The 3D view starts at the center camera mark. The 2.5D view starts at the matching mark and scrubs the same short camera path using four baked cards: back wall/floor, set, far figure, and near figure. Both modes export clean 960 × 540 PNGs. The card camera uses the default 27° lens; if you change the 3D lens, reset the 3D view to compare the matched framing. Drag or use the bottom slider. The 2.5D workflow is a fixed camera move for comparison, not a video export or a layer-depth authoring tool. The 3D view reprojects actual geometry and exposes the existing Layers, camera travel, lens, and surface grid; camera edits can be saved in the local project. There are no animation keys or pose joints in this fixture.

This new non-canon scene uses two original bust meshes, a cold window and a warm lantern. Kosika builds the mesh positions and triangles, set geometry, and pose transforms from authored sections, colors, and pose angles. The browser shades the scene, bakes each depth card once with overscan, and places the cards as flat surfaces at representative depths during the move. Cards keep their silhouettes and cannot reveal a newly visible side of a face; 3D can, but the hair, eyes, ears, cloth, and cel light need more work for a close-up production shot. No external models, drawings, or generated textures are imported. Apply this patch after Recognition and Surface Grid.

### Windward: a portrait print study in 2.5D

Open Sample in Kosika Software, then choose **Windward** from the Stage shot menu. Scrub from the 50% anchor to see five overscanned cards move at different depths. **Flat colors** and **Print ink** compare the same drawing without and with gradients, halftone and grain. Export PNG saves the current 640 × 900 poster without editor controls. The title is locked to the frame. This is a 2.5D poster, not a new 3D rig or a character animation.

`windward_poster.kos` computes 40 camera samples, five independent card transforms per sample, and 420 deterministic ink specks. `windward-art.js` holds the original authored pose, face, city, scarf, linework and shadow shapes. The browser rasterizes the cards, composites them and draws the screen-space ink and title. No exterior assets or network fonts are needed.

### Windward painterly light

Pick **Copper light** or **Moonwash** from **Finish** on Windward, then open **Light**. Change direction, shadow softness and strength while the camera and drawing stay fixed. Flat colors and Print ink are unchanged controls. PNG exports the selected finish without controls. Light settings are preview-only for the open session and do not change the saved project format.

Kosika supplies 73 projected light directions, a 21-step soft-shadow curve and two authored palettes. The browser applies continuous gradients to drawn receiver masks and projects soft hand-on-coat and fringe-on-face shadows opposite the key light. These are 2.5D paint-plane approximations on Windward, not 3D scene lighting, ray tracing, pose changes or a general tool for any imported art.

### Ember Gate: epic-fantasy poster and sketch

Choose **Ember Gate** in the Stage sample or add it in Project. Copper light and Moonwash use the same controls as Windward. **Pencil / ink** draws the same poses and costumes using narrower drawn contours, cross-hatching, construction guides and a muted paper palette. It is an alternate drawing treatment, not a filter fired on a finished bitmap. Each finish scrubs and exports as a clean 640 × 900 PNG. The character pose is fixed, and the finish and light controls remain session-only.

Kosika computes the 40-sample camera path for five depth cards, 420 ember placements and the reused directional light plan. The costume, silhouette, sketches and shadows' receiving shapes are original authored paths. The browser rasterizes the vector cards, overlays textures, paints the directional light and composites the finish. No external assets or character motion. Apply after the Windward painterly-light patch.

## Retained art-study APIs and archived lab notes

The controls described in this section belonged to the retired single-page UI unless a note names a current Stage fixture. Use the listed local API calls to run the retained studies. Raster export through these older APIs may require ImageMagick with RSVG, Fontconfig and fonts as noted above.

Use `../canvas.py` for file-based calls, or send local JSON to `POST /api/render`:

```json
{"premise":"A cartographer follows a quiet portrait coastline with an apprentice. | Salt Letters","seed":2}
```

A successful response includes `status: rendered`, a render ID, the structured brief, rank/rejection audit and file manifest. Read `/out/<id>/editable.svg`, `/out/<id>/full.png`, `/out/<id>/phone.png` or `/out/<id>/manifest.json`. A contradictory or unsupported brief returns `needs_input` without a render ID. `POST /api/edit` takes the ID of the original result and an `edits` map keyed by role (`background`, `lead`, `support`, `lettering`). Each role supports integer `x`, `y`, `opacity`, and boolean `visible`; `lettering` also accepts `color` as `#rrggbb`. Edits return a new render without overwriting the original. This local API is not stable yet.

Use `POST /api/lighting` with `scene` (`tide` or `reliquary`), `azimuth` (0–360), `elevation` (0–90), `key`, `fill`, `rim`, `bounce` (each 0–1) and boolean `lit`. The optional native engine must be rebuilt after adding the shared lighting module.

`POST /api/render` accepts optional `palette` (`auto`, `tide`, `ember`, `garden`), boolean `hierarchy`, boolean `lit`, and boolean `depth`. Turn depth off for the flat-background control. Response contrast measurements compare explicit sRGB palette pairs; they are not saliency or whole-image contrast scores.

## 3D scene (CPU)

Select **3D scene** to build and inspect Kosika's procedural arm. Change the elbow/wrist sliders and rebuild to compute a new pose. Select the scene root or a layer in the Inspector, or click a surface in solid mode. Use the eyes, **Solo layer** and **Show all** to inspect the layers. Drag to orbit, Shift-drag or middle-drag to pan, wheel to zoom. The focused viewport also supports arrows, Shift+arrows, +/− and Home. **Move** toggles the translation gizmo: drag one colored axis to move the selected root or layer, or enter an exact X/Y/Z offset in the Inspector. Offsets are in millimeters for the arm, meters for GLB. Undo is not implemented; **Reset placement** clears only the selected offset.

Import a self-contained GLB 2.0 with uncompressed triangle meshes. The file stays in the browser. Supports float32 positions, indexed or non-indexed triangles, 8/16/32-bit unsigned indices, nested node TRS/matrix transforms and basic material base colors. Imported transforms are baked for preview; the Inspector presents a scene root and mesh-primitive rows, not the original editable hierarchy. Limit: 20 MiB, 24,000 triangles and 128 mesh parts; dense close-ups can fall back to wireframe. No textures, transparent/PBR materials, skinning, animation, morph targets, lines, compressed geometry or external buffers. This is one scene at a time, with no multi-asset merge or persistent scene project yet. Procedural GLB export bakes placement, converts millimeters to meters, and includes all three anatomical layers, even hidden ones. Imported placement changes are session-only. No rotation/scale gizmos yet. Perspective orbit is available from the Camera section.

**Agent API**: `POST /api/geometry` with JSON `{"elbow":65,"wrist":0}` (elbow 0–145°, wrist −60–60°). Returns `title`, `elapsed_ms`, and `parts[]` with `name`, `layer`, and `mesh` containing `vertices[]` (`x,y,z` in millimeters) and `faces[]` (`a,b,c` zero-based indices and `hue`). Kosika computes anatomy in the existing Bio 3D module, from authored dimensions, profile templates and joint rules. The local browser handles projection, depth-buffer rasterization and interaction. No CUDA, WebGL/WebGPU or hosted services are required.

### Kosika styling for 3D

Open **Kosika styling** to apply the same Tide, Ember or Garden palette and key/fill/rim/bounce shader as the 2D modes. Choose a soft, matte or metal profile per layer in the Inspector. Use **Flat albedo control** to compare with the same palette but no shading, and **Neutral** to restore original colors. Preview styling is view-space, quantized by facet, and session-only. It does not cast shadows, simulate PBR or alter the exported GLB's colors.

`POST /api/scene-style` accepts a palette plus `azimuth` 0–360, `elevation` 0–90, and `key`, `fill`, `rim`, `bounce` 0–1. Kosika returns palette `sky` and `floor` colors and a `side` × `side` table of RGB samples for each material role. The viewport indexes those tables from face normals; it does not duplicate the Kosika shader in JavaScript.

## 2.5D parallax

Choose **2.5D parallax**, pick a sample or write a supported poster brief, then build. The shared Poster workflow generates the vector shapes, palette and surface shading; the Kosika depth workflow assigns default distances. Art is arranged as seven front-facing SVG planes plus a screen-locked title. Drag the frame or use the truck/pedestal controls to move the camera, wheel or use the dolly slider to push in, and use **Play camera** for a short loop. Toggle or set the depth of a plane in the Inspector. **Link planes** shows the flat-motion control. **Save frame SVG** exports the current camera and visible planes as an editable still.

Agents can call `POST /api/parallax` with `premise`, `seed`, optional `palette` (`auto`, `tide`, `ember`, `garden`), optional `lit` boolean, optional `camera` (`x`, `y`, `z` from −1 to 1 and `linked` boolean), and optional `planes` edits keyed by plane ID (`z` 2.6–50 for unlocked planes, `hidden` boolean). The response includes `svg` (untransformed cards), `frame_svg` (camera and plane edits applied), `planes[]`, `focal`, size and palette. For example, add `"camera":{"x":0.9,"z":0.5},"planes":{"foreground":{"z":3.2}}` to the sample poster request. If the brief is unsupported, the API returns `needs_input`. This is 2.5D camera motion, not 3D occlusion or fully rotatable art; one authored landscape/character grammar, no imported layer sets, saved camera animation, or video export in the app yet.

**Articulated lead study** under Poster palette and values compares the original silhouette against a projected joint rig, with pose-specific planted contact and wind-driven hair, scarf and coat. `POST /api/render` takes optional `articulated` boolean and `wind` from −1 to 1. Two authored rig variants drive computed projection and cloth curves; this is not anatomical simulation or automatic cloth physics. The original silhouette remains the default control.

### 3D asset library and assembly

Add a block, orb, halo, desk, chair or terraced ring. Start from an empty meter-scale scene or load one of two studies. Select an object and use the gizmo or Inspector for translation, and the Inspector numbers for yaw and uniform scale. Add a static GLB to a scene using **Add to current scene**. Export bakes positions and orientation into GLB; native project editing state and material preview are not saved. The original base colors, not the preview rig, export. No direct face modeling, textures, shadows or photoreal rendering.

For an agent, `POST /api/scene-asset` with `{"id":"desk"}` returns a named mesh kit. `POST /api/scene-compose` accepts `{"objects":[{"id":"desk"},{"id":"chair","at":[-0.67,0,1.19],"yaw":18,"scale":1}]}` and returns the placements and reusable generated meshes. Positions use meters. Allowed IDs: `box`, `sphere`, `halo`, `desk`, `chair`, `arena`. The API accepts up to 12 objects and 24,000 triangles; the UI supports up to 32 scene groups and 128 mesh parts within that triangle limit.

### Environment

Choose Studio, Outdoor or Dusk under **Environment**. Apply uses the selected Kosika styling palette to compute a sky gradient, ground tint and distance-fog table. Toggle ground and the placement grid separately. The ground is a preview plane in the assembly, not an editable mesh or a source of shadows. Fog blends by view depth within the preview's framing, not actual optical meters. Environment settings are preview-only and are not written to GLB.

`POST /api/environment` accepts `{"preset":"outdoor","palette":"ember","fog":0.58}`. The response includes `zenith`, `horizon`, `ground`, `mist`, and 65 depth samples in `attenuation`. This shares the Kosika palette library, with the surface rig still controlled separately.

### Painterly study

Open **Painterly study** to render the original *The Last Standard*. Toggle paint and haze for a same-pose control, switch Dawn/Neon or change the seed, and toggle the valley crowd. Artboard, phone preview, four role-layer edits, project save/open, SVG and PNG exports use the same controls as Poster composer. It is one authored 2D study, not a prompt-to-3D or character generator. Kosika computes brush placement, crowd projection and sampled form light; silhouette, damage shapes and rays are authored.

`POST /api/epic-study` takes `{"seed":23,"palette":"dawn","depth":true,"painted":true}` and returns the standard render and file manifest. Install DejaVu Sans and DejaVu Serif in addition to Mono for this study.

Choose **Salt Lantern** in the same mode to compare the original and refined coastal profile. It has a separate lamp gain control rather than the valley palette and crowd controls. Set the gain to zero to remove the warmth and reflected strips. `POST /api/epic-study` accepts `{"study":"lantern","seed":23,"painted":true,"strength":0.92,"refined":true}`. Reflection strips are a 2D graphic cue, not cast shadows or 3D light transport. Existing Last Standard projects keep their original request shape and can still open.

### Prison storyboard: scene finish

Open **Prison storyboard**, select one of the four held drawings, and choose **Painterly**. **Flat** is the default same-drawing comparison; **First draft** also restores the earlier character art. SVG and PNG save the selected shot and finish. The four shot timings describe a planned cut, not an animation.

The painterly library (`std/designs_painterly.kos`) supplies gradients in drawing-space coordinates, radial glazes, soft contour strokes and bounded seeded scumbling. The storyboard assigns each light direction, contour, tint and depth plane in its recipe. Only selected skin-shadow planes get a small local SVG blur. No raster texture, generated image, 3D lighting or automatic relighting is used. PNG is rasterized from the generated SVG in the browser; other image editors may interpret SVG filters differently.

The local API accepts `POST /api/psycho-prison-greeting` with `{"shot":"welcome","finish":"painterly"}`. Use `finish: "flat"` for the same drawing without paint. Shot IDs are `threshold`, `recognition`, `welcome` and `reverse`. Legacy `shot`-only and `shot` plus `characters` requests are unchanged. Rebuild the Go CLI to pick up the new embedded module.

**Drawing study** (`finish: "study"`) keeps the same shots and adds separately authored Adam and Vincent three-quarter models, a more detailed coat/neck construction, and local eye, hair, cloth, and light paint. The prior **Painterly** frames remain untouched for comparison. Existing characters have only the views and static poses drawn for this sequence. This is not pose synthesis, a rig, or animation.

**Detail pass** (`finish: "detail"`) keeps the Drawing study composition and adds narrower near/far eyelid shapes, layered irises, local bone and skin accents, different authored hair flow guides for the two characters, generated strands, a clipped jacket weave, and worn stone texture. SVG preserves the paths and material layers. `std/designs_strand.kos` generates bounded 2D cubic bundles around guide curves; it does not model individual fibers in 3D or simulate hair or clothing.

### Flat 2D face sheets

Open **Flat 2D faces** in Designs styles. Adam and Vincent have a front view and a single-eye side profile on the same landmark grid. Toggle **Landmark guides** to check the eye, nose and chin levels, and export the current view as PNG or editable SVG. This is a separate 2D model-sheet study, not a change to the storyboard, a 3D model or an animation. Vincent is a proposed visual design.

The local render endpoint is `POST /api/psycho-cel-faces` with `{"character":"adam","guides":false}`. The native workflow is `psycho_cel_faces` in `psycho_cel_faces.kos`; JSON CLI input wraps the object as `{"a":{"character":"adam","guides":false}}`.

**Flat cel storyboard:** Choose **Flat cel** in the prison storyboard. This uses the model sheet profile paths for the conversational shots, a separate rear walk silhouette for Threshold, and flat-colour corridor art. The local API uses `{"shot":"welcome","finish":"cel"}`. Prior finishes and shot metadata stay available.

Use **360° turn** in the Flat 2D faces panel to step through twelve poses, or **Play loop** to watch one full turn repeat. The approved front and profile are reused. The front arc includes drawings at 22.5°, 45° and 67.5° and their reflections; each holds for two ticks at 24 fps instead of a six-tick hold at 45°. The remaining anchors, including 135° and 180°, keep the six-tick hold. This is a stepped pose sequence, not a 3D model or a continuous camera orbit. The editor does not export video.

`POST /api/psycho-cel-turn` takes `{"character":"adam"}` or `{"character":"vincent"}` and returns the same ordered SVG frames and per-pose 24 fps hold counts as the `psycho_cel_turn` workflow in `psycho_cel_faces.kos` (CLI input `{"a":{"character":"adam"}}`).

### Recognition acting preview

In **Open prison storyboard**, choose **Recognition → Flat cel → Play recognition**. Adam's eyes move before his head turns; his torso, Vincent, the camera and the corridor remain fixed. After playing, use **Inspect beat** to pause on any of its five poses. The shot remains four seconds and silent; the spoken line stays in **Welcome**. The original Recognition still stays available, and its SVG and PNG exports are unchanged.

`POST /api/psycho-prison-notice` takes `{"shot":"recognition"}`. The native workflow `psycho_prison_notice` in `psycho_prison_cel.kos` consumes `{"a":{"shot":"recognition"}}` and returns the five SVG poses and hold lengths at 24 fps. The editor plays the SVGs, not a video file.

### Threshold depth comparison

Open **Prison greeting → Threshold → Flat cel → Compare 2.5D push**. Play the 3.2-second push or scrub the camera position beside the locked original. Near wall, arch, gate and distant corridor scale at different rates; Adam, floor and contact shadow travel together. The five depth cards reuse the original paths and paint; only camera transforms differ. The first frame matches the original, and the end approaches the arch rather than revealing unseen geometry. This is flat art on depth planes, not a camera moving through a 3D corridor.

`POST /api/psycho-prison-threshold-depth` accepts `{"shot":"threshold"}`. Native `psycho_prison_threshold_depth` in `psycho_prison_cel.kos` returns the locked SVG plus 40 poses held for two ticks at 25 fps. The browser shows those SVGs. Return to the still for the existing SVG/PNG export; this comparison does not add video export.

### 3D perspective camera and corridor blockout

Use **3D scene → Camera → Perspective orbit** on any supported mesh scene, or switch back to **Orthographic**. A vertical field-of-view slider changes the lens. In perspective orbit, the wheel dollies the camera closer or farther instead of scaling an orthographic image. The camera uses world-space view transforms, near-plane clipping and reciprocal depth per pixel for correct visibility at crossings. Existing solid and wireframe draw paths use the same projection. Mesh exports are unaffected by camera changes; they do not save a camera.

**Prison corridor** loads an authored arrangement of native Kosika meshes. The arch constructor builds solid front-to-back rings, reused for the near portal, two ribs and the far gate. Two colored blocks mark character positions. Choose **Corridor dolly**, then scrub **Camera travel** to pass through the near opening and see the next arch from inside. No painted plates, animated character mesh, film lighting, camera animation export or new canon detail. `POST /api/scene-asset` accepts `{"id":"prison"}` for the same mesh kit. The studio sample and imported GLBs can use the same generic perspective orbit; the corridor path is a preset, not a general keyframe editor.

### Focus ink lab (2D)

Open **Focus ink lab** under Designs styles, choose Breakwater relay or The midnight switchyard, then render. The base is unchanged on the left; the right adds directional vector hatches and screen dots outside an authored lead silhouette. A focus falloff keeps marks lighter near the character. Two offset boundary strokes separate the pose from the setting. The seed helps place marks and scene details; strength zero gives the exact base. Save the right-hand plate as editable SVG or a 960 × 540 PNG.

`POST /api/designs-print-press` accepts `{"scene":"breakwater","seed":19,"strength":0.89}`. Switchyard uses a different figure and background construction. Both use native `std/designs_focus_ink.kos`, which takes canvas, focus, direction, seed, pressure, pigment and caller-supplied SVG path outlines for the subject and allowed surfaces. Those paths and the poses are authored: the routine does not identify a character in arbitrary images or generate anatomy. It needs no image model, external texture or raster filter.

### Figure and weight lab

**Designs styles → Open figure and weight lab** compares the old silhouette with a newly drawn figure in the identical setting. The Breakwater courier plants the lead foot while the other swings. The Switchyard study uses a two-foot crouch. Change load to lower the hips and render again. Joint guides show the solved chains; gold marks the lead sole. SVG and 960 × 540 PNG export the entire clean scene, even when guides are on.

`POST /api/designs-figure-study` takes `{"scene":"breakwater","load":0.65,"guides":true}`. `std/designs_figure_pose.kos` exports an analytic two-bone chain, a continuous tapered limb path, and a local SVG frame to attach drawn details. Joint lengths, root, endpoint and bend sign are explicit inputs. The solver keeps reachable endpoints fixed and flags clamped targets; callers must author the contact targets and depth order. The study also draws a simple contact shadow. The head, clothing and pose intent are authored, not inferred. This is a 2D key-pose tool, not a physics or animation engine. Focus Ink is not included in the comparison so texture does not hide the changes.
