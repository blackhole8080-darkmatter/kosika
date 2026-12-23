# Nexus v0 | Local motion orchestrator

Nexus is separate from Kosi. Open it from the Kosika Software Workbench header. It does not need a project, network connection, model key or running Kosi session. Kosi can keep using its existing tools directly. In local Kosika Studio, ask Kosi `nexus demo` or `nexus motion courier place 2 left_elbow 17 82 100 3`. Kosi sends that bounded task to the real Nexus council and returns the independently checked result in the same chat. No separate Workbench server has to be running. The Workbench can still run Nexus with Studio closed.

## One task, three specialist handoffs

The supported task, `storyboard_hinge/v1`, asks for one bounded elbow or knee track inside an eight-second storyboard. Pick the brief, cut, beat, joint, angles, tick length and maximum degrees per interval. Nexus plans three fixed calls:

1. Creativity builds two cuts and returns the requested beat.
2. Maths verifies the exact interval count for that beat. A remainder stops the job before Movement.
3. Movement returns positions only if the supplied rig bounds and speed cap allow them.

The Council keeps its own receipts. The editor rechecks the result separately: registered skill IDs, the selected beat and both handoffs, exact interval count, every frame and its index, endpoint equality, direction, and measured peak speed. A failed task shows why and returns no track. Passing verifies only the number track, not physical motion, collision, deformation or rendering. The control panels are authored UI, not physical hologram hardware.

The recent task list is a five-result summary on this browser and editor origin. It does not save scene data, personal text or a growing model memory. Clear it from the panel; a new browser or port starts with separate history.

## The device recap

A small local journal keeps the latest 16 completed Nexus outcomes across restarts. It stores the time, entry surface (Kosi or Workbench), the named brief, beat, outcome and interval count. It does not store raw chat, tracks, user projects or activity outside Nexus. Kosi surfaces the last run on open; Briefing can show more detail. Workbench shows the same recap and a rule-based next suggestion. Filling the suggested brief never submits it. A withheld run suggests a check instead. Use Forget device recap to clear these saved summaries; it does not erase the separate browser history or Kosi's Brain. Neither cross-device sync nor automatic execution is part of this layer.

## Optical array

Nexus shares the Goldberg shell construction from Kosi's Studio HUD lineage (PR #123 and the subsequent Gold look). Its 162-cell shell, icosahedral core, three gimbal rings and reticle coordinates are computed by `examples/nexus_hud.kos`. The Workbench ships the fixed array as generated JSON, so opening Nexus does not wait for a geometry run or load anything off-device. The browser projects those points, adds color and light, and animates the optics. It breathes and turns at rest, scans while the request is running, and changes color when a track is verified or withheld. It does not simulate live per-worker progress. Closing the dialog or hiding the tab stops the draw loop. With reduced motion, each state is still drawn, without continuous movement.

To check the geometry, run `kosika test examples/nexus_hud.kos`. To reproduce the asset, put `{"a":{"lens":1}}` in a JSON input and run `kosika run examples/nexus_hud.kos --workflow nexus_hud --input lens.json --json`. The result should match the data in `static/nexus-hud.json` after parsing (formatting need not match). Both the Python and native outputs were compared to the asset.

## Run and test

Restart Kosika Software with the normal `py -3.12 examples/ink_quality/editor/serve.py` command on Windows, then click **Nexus**. A browser integration was verified on Linux with both engines; Windows wasn't run for this patch.

CLI contract: `kosika run examples/nexus.kos --workflow nexus --input task.json --json` takes `{"a":{"origin":"Nexus","story":"courier","cut":"Place first","beat":2,"tick_ms":100,"joint":"left_elbow","start_deg":17,"end_deg":82,"cap":3}}`. The CLI workflow returns `awaiting_verify` after Council success; the editor's `/api/nexus` applies the independent checker before marking the result `verified`. `origin` is a routing label, not authentication.

Default acceptance case: 2,400 ms at 100 ms gives 24 intervals and 25 samples from 17° to 82°, peak 3° per interval. Change the tick to 101 ms to see an early stop, or leave the tick at 100 ms and lower the cap to 2° to see Movement refuse.

The relay uses the existing Studio chat route and the same checked recipe as Workbench. It does not connect devices, enable arbitrary plans or implement free-form agent chat. No recursive agent creation, permission expansion, arbitrary tool access or external actions are part of this slice.
