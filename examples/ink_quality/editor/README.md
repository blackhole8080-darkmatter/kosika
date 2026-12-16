# Kosika Software: Visual Editor

A local visual editor for Kosika's poster canvas, lighting lab, and static 3D scenes. It does not need Kosika Studio or a cloud account. The editor runs the same Kosika workflow from Python or the native CLI, then exposes the result as editable vector layers and export files.

## Start the editor

Tested on Linux with Python 3.10, ImageMagick 7 with the `RSVG` delegate, Fontconfig, DejaVu Sans Mono (regular and bold), and Python `fonttools`. The native Kosika CLI is optional. Linux/WSL has a straightforward dependency path; native Windows has not been tested.

From the repository root:

```sh
python -m pip install -e . fonttools
python examples/ink_quality/editor/serve.py
```

Open **http://127.0.0.1:8765** in a browser. Keep the terminal running. Change the port with `--port 8766`. Use `--engine /path/to/kosika-native` if you want the native CLI. To verify ImageMagick, run `magick -list format` and look for `RSVG`; the ImageMagick 6 `convert` command alone is not enough. To check the font, run `fc-match 'DejaVu Sans Mono:weight=bold'`.

Try a sample. Edit the brief or use **Variant** to change the seed and render again. **Artboard** shows the editable composition. **Phone** shows the raster that will actually be downloaded. Click a layer to set its opacity and offsets, or toggle visibility with the eye. Title lettering has a color control. Use **Apply changes** to update the canvas and exports. Layers do not reorder in this version. The Draft review shows what the generator selected and why it rejected alternatives; it describes the generated layout before manual edits. If you edit a brief after a render, those input changes only enter the saved project after a successful render.

**Save project** downloads a Kosika JSON file containing the request, seed, view, and your manual edits. **Open project** reruns the source request and restores its saved layer edits. **Export** downloads editable SVG, full PNG or 320 px phone PNG. Unsaved renders are session-only. Keep the SVG or PNG as a final copy, because future engine revisions may render a project differently.

Lighting lab is live. Choose a material study, adjust the common light direction, elevation and key/fill/rim/bounce gains, then render. The flat checkbox gives an albedo control. Poster mode also offers a flat material control to compare the same scene with and without shading. The four poster surfaces are painted on the authored lead silhouette; the visor uses SVG transparency rather than refraction. Both studies share one material shader; the silhouettes and profiles are authored. The lighting lab saves and exports using the same controls.

Poster composer now has named Tide, Ember and Garden palettes and a same-accent control under Palette and values. There is no standalone palette designer, diagram mode, simulation or motion mode yet. Poster mode parses a small brief vocabulary, arranges authored shapes into layouts and runs checks; it does not invent arbitrary artwork. This is a single-user prototype listening on loopback only. Don't expose its port on a network. Windows/WSL routing, cloud collaboration, and import of older Kosika visuals are not part of this proof.

## For an agent or model

Use `../canvas.py` for file-based calls, or send local JSON to `POST /api/render`:

```json
{"premise":"A cartographer follows a quiet portrait coastline with an apprentice. | Salt Letters","seed":2}
```

A successful response includes `status: rendered`, a render ID, the structured brief, rank/rejection audit and file manifest. Read `/out/<id>/editable.svg`, `/out/<id>/full.png`, `/out/<id>/phone.png` or `/out/<id>/manifest.json`. A contradictory or unsupported brief returns `needs_input` without a render ID. `POST /api/edit` takes the ID of the original result and an `edits` map keyed by role (`background`, `lead`, `support`, `lettering`). Each role supports integer `x`, `y`, `opacity`, and boolean `visible`; `lettering` also accepts `color` as `#rrggbb`. Edits return a new render without overwriting the original. This local API is not stable yet.

Use `POST /api/lighting` with `scene` (`tide` or `reliquary`), `azimuth` (0–360), `elevation` (0–90), `key`, `fill`, `rim`, `bounce` (each 0–1) and boolean `lit`. The optional native engine must be rebuilt after adding the shared lighting module.

`POST /api/render` accepts optional `palette` (`auto`, `tide`, `ember`, `garden`), boolean `hierarchy`, boolean `lit`, and boolean `depth`. Turn depth off for the flat-background control. Response contrast measurements compare explicit sRGB palette pairs; they are not saliency or whole-image contrast scores.

## 3D scene (CPU)

Select **3D scene** to build and inspect Kosika's procedural arm. Change the elbow/wrist sliders and rebuild to compute a new pose. Select the scene root or a layer in the Inspector, or click a surface in solid mode. Use the eyes, **Solo layer** and **Show all** to inspect the layers. Drag to orbit, Shift-drag or middle-drag to pan, wheel to zoom. The focused viewport also supports arrows, Shift+arrows, +/− and Home. **Move** toggles the translation gizmo: drag one colored axis to move the selected root or layer, or enter an exact X/Y/Z offset in the Inspector. Offsets are in millimeters for the arm, meters for GLB. Undo is not implemented; **Reset placement** clears only the selected offset.

Import a self-contained GLB 2.0 with uncompressed triangle meshes. The file stays in the browser. Supports float32 positions, indexed or non-indexed triangles, 8/16/32-bit unsigned indices, nested node TRS/matrix transforms and basic material base colors. Imported transforms are baked for preview; the Inspector presents a scene root and mesh-primitive rows, not the original editable hierarchy. Limit: 20 MiB, 24,000 triangles and 128 mesh parts; dense close-ups can fall back to wireframe. No textures, transparent/PBR materials, skinning, animation, morph targets, lines, compressed geometry or external buffers. This is one scene at a time, with no multi-asset merge or persistent scene project yet. Procedural GLB export bakes placement, converts millimeters to meters, and includes all three anatomical layers, even hidden ones. Imported placement changes are session-only. No rotation/scale gizmos or viewport perspective yet.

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
