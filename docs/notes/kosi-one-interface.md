# Kosi as Kosika Studio's one interface

Proposal written 9 December 2026, against `studio` at 10843e3 (after PR #104).

## Status, 9 December 2026: built

- **#104** and **#106** (merged): Kosi's front door and plan-first answers.
  Kosi asks the Brain, shows a plan with each tool marked connected or not,
  then runs the steps.
- **#116** and **#119** (merged): Kosi is Studio's only window, a native Go
  window (Gio) with no browser inside. Studio's old parts are reached through
  Kosi's answers and a side panel. `--web` still opens the old WebView2 page
  as a way back. The HTML pages were kept, only no longer opened.
- **#120** (draft): Instinct's chains 18 to 38 on current `studio`.
- Not yet tested: the native window on Windows. It needs a fresh
  `Kosika Studio Setup.exe`, because "Update to the latest" does not replace
  the launcher. Voice, panel actions (Keep, run) and the swarm view are not
  built in the native window yet.

## The proposal

Kosi becomes Studio's home screen and the one place you ask for everything.
You ask, Kosi plans the steps, shows which tools it will use (connected or
not), then does them. Today's Studio pages keep working, but you reach them
through Kosi's answers rather than a menu. The desktop app stays the window.

One decision was left open: keep a small "all pages" button as a way in for
the first version, or leave it out so Kosi is the only way in. (#106 kept it.)

### Studio at the time

- The desktop app (`desktop/app`, Go + WebView2) opened a window on a local
  server run by `kosika/app.py`, which served the page at `/` and about 40
  JSON routes: agents, runs, Coders and Keep, Brain, Models, services, look.
- Studio already ran Kosika in process: `home.kos`, `brain.kos` and the brand
  mark are loaded and run inside `app.py` (`load_program` + `run`), so Kosi's
  programs could run the same way.
- Every request except the icon and fonts must carry Studio's token and come
  from 127.0.0.1. Kosi's page has to send that token too.
- The installer shipped the repo and its own Python, but not `kosika.wasm`
  (git ignores it), so the page falls back to the server computing Kosi's body.

### The change, step by step

1. **Kosi's page inside Studio.** Copy `examples/front_door/kosi_kosika.html`
   to `kosika/app_assets/kosi.html`, sending Studio's token and following
   Studio's light or dark look.
2. **Kosi's brain in process.** `kosika/kosi_door.py` runs `front_plan`,
   `front_designs`, `front_code` and `front_caps` in process and times each
   step for the dive. Research runs kosika-agents' `research_mode`, or offline
   from saved notes; without kosika-agents it is marked not connected.
3. **Routes.** `/` shows Kosi; the old page moves to `/studio`. New:
   `POST /api/kosi/ask`, `POST /api/kosi/teach`, `/kosi.json`,
   `/kosika.wasm`, `/wasm_exec.js`.
4. **Old pages through Kosi.** The capability list gains Studio's real parts
   (Agents, Coders and Keep, Brain, Models, Services, Look), each marked
   connected or not. "Show what is waiting for Keep" plans one step and opens
   that part from the answer.
5. **Kosi's body** is computed once and kept on disk.
6. **Desktop shell**: no change; it opens `/`, which is now Kosi.

### Where it differed from Instinct's step list

| Instinct's step list | This proposal | Why |
| --- | --- | --- |
| Port `front_door_server.py` and shell out to the command line | Run the `.kos` programs in process | Studio already does this; faster, no second Python |
| `GET /ask` and `GET /teach` | `POST` with Studio's token | Teach writes to memory; another web page must not trigger it |
| Old page at `/studio` plus an "all pages" button | The same; the button goes once Kosi links to every part | A safety net while links are missing |
| Voice test on day one | The same; without speech input in WebView2 the mic hides with a note | No paid speech service |

### Risks named at the time

- People used to the menu lose it; the "all pages" button covers that first.
- Kosi's body takes about 20 s in Python the first time; kept on disk after.
- The plan uses word rules (split on "then" and ", and"), not real reasoning yet.
