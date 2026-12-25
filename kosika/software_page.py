"""Kosika Software in Studio: open, edit and save shots as Kosika code.

A shot is a Kosika file whose `main` workflow returns `{scene, problems}`
(see examples/software/). Studio's editor (software/player.html?edit=1)
opens one by running it, lets a person pose the figure, move the camera and
set keys, and saves the result as a new Kosika file built only from
std/software.kos and std/software_fight.kos. Saving runs the file again, so what is kept is what
Kosika itself checks: the problems shown are `sw_problems`, not the page's.

Examples in the repository are read only; your shots live in
`~/Kosika Software/shots` (or KOSIKA_SOFTWARE_HOME).
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
PLAYER = REPO / "software" / "player.html"
EXAMPLES = REPO / "examples" / "software"
# Examples that are not shots (the all-Kosika renderer benchmark).
NOT_SHOTS = {"rig.kos"}


class SoftwareError(Exception):
    """A shot could not be opened or saved, in words a person can act on."""


def home() -> Path:
    named = os.environ.get("KOSIKA_SOFTWARE_HOME", "")
    return Path(named) if named else Path.home() / "Kosika Software" / "shots"


def _engine() -> list[str]:
    from .designs import _engine as engine

    return engine()


def shots() -> dict[str, Any]:
    """Every shot Studio can open: the examples, then your own."""

    found: list[dict[str, Any]] = []
    for path in sorted(EXAMPLES.glob("*.kos")):
        if path.name not in NOT_SHOTS:
            found.append({"name": path.stem, "example": True, "title": _title_of(path)})
    folder = home()
    if folder.is_dir():
        for path in sorted(folder.glob("*.kos")):
            found.append({"name": path.stem, "example": False, "title": _title_of(path)})
    return {"shots": found, "folder": str(folder)}


def _title_of(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return path.stem
    said = re.search(r'sw_scene\(\s*"((?:[^"\\]|\\.)*)"', text)
    return said.group(1) if said else path.stem


def _clean_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", name.strip().lower()).strip("_")
    if not cleaned:
        raise SoftwareError("Give the shot a name, in letters and numbers.")
    return cleaned[:60]


def _find(name: str) -> Path:
    cleaned = _clean_name(name)
    mine = home() / (cleaned + ".kos")
    if mine.is_file():
        return mine
    example = EXAMPLES / (cleaned + ".kos")
    if example.is_file() and example.name not in NOT_SHOTS:
        return example
    raise SoftwareError(f"There is no shot called {name}.")


def run_shot(path: Path, timeout: float = 400) -> dict[str, Any]:
    """Run a shot's Kosika file and return {scene, problems}."""

    engine = _engine()
    json_flag = ["--json"] if "kosika-native" in Path(engine[0]).name else []
    with tempfile.TemporaryDirectory() as work:
        try:
            done = subprocess.run(  # noqa: S603 - our own engine and a shot file
                # a crowd of 16 checked frame by frame needs about 40,000 calls; the default is 10,000
                engine + ["run", str(path), "--max-function-calls", "400000"] + json_flag,
                cwd=work,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise SoftwareError("Kosika took too long to build the shot.") from exc
    printed = done.stdout.split("\nTrace:")[0].strip()
    if done.returncode or not printed:
        said = (done.stdout + "\n" + done.stderr).strip()
        raise SoftwareError("Kosika could not build the shot: " + (said[-600:] or "no answer"))
    start = printed.find("{")
    try:
        made = json.loads(printed[start:]) if json_flag else ast.literal_eval(printed[start:])
    except (ValueError, SyntaxError) as exc:
        raise SoftwareError("Kosika's answer was not a shot.") from exc
    if not isinstance(made, dict) or "scene" not in made:
        raise SoftwareError("That file is not a shot: its main workflow must return {scene, problems}.")
    made.setdefault("problems", [])
    return made


def open_shot(name: str) -> dict[str, Any]:
    path = _find(name)
    made = run_shot(path)
    return {
        "name": path.stem,
        "example": path.parent == EXAMPLES,
        "scene": made["scene"],
        "problems": made["problems"],
        "source": path.read_text(encoding="utf-8"),
    }


# ------------------------------------------------------------ writing Kosika


def _num(value: Any) -> str:
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise SoftwareError("A key has a value that is not a number.")
    text = f"{round(number, 4):.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _text(value: Any) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _nums(values: Any) -> str:
    return "[" + ", ".join(_num(v) for v in values) + "]"


def kosika_source(scene: dict[str, Any], name: str) -> str:
    """The Kosika file for a scene edited in Studio. Keys are written as
    record literals rather than calls, so a long shot stays inside the
    default call limit."""

    try:
        title = str(scene["title"])
        seconds = float(scene["seconds"])
        look = str(scene.get("look", "chalkboard"))
        tracks = scene["tracks"]
        camera = scene["camera"]
        props = scene.get("props", [])
        beats = scene.get("beats", [])
        parts = scene["parts"]
    except (KeyError, TypeError, ValueError) as exc:
        raise SoftwareError("The scene is missing a part Kosika needs: " + str(exc)) from exc
    lines = [
        f"// {title}: a shot made in the Kosika Software editor in Studio.",
        "// Open it in Studio's Software page to keep editing, or build it with",
        f"//   kosika-native run {name}.kos --json > scene.json",
        "",
        'import "std/software.kos"',
        'import "std/software_fight.kos"',
        "",
        "record Shot { scene: SwScene problems: Text[] }",
        "",
    ]
    lines.append("fn parts() -> SwPart[] {")
    lines.append("  return [")
    lines.append(",\n".join(
        f"    {{name: {_text(p['name'])}, parent: {_text(p['parent'])}, joint: {_nums(p['joint'])}, centre: {_nums(p['centre'])}, radii: {_nums(p['radii'])}}}"
        for p in parts
    ))
    lines.append("  ]")
    lines.append("}")
    lines.append("")
    lines.append("fn tracks() -> SwTrack[] {")
    lines.append("  return [")
    rows = []
    for tr in tracks:
        keys = ", ".join(f"{{t: {_num(k['t'])}, v: {_num(k['v'])}}}" for k in tr["keys"])
        rows.append(f"    {{part: {_text(tr['part'])}, axis: {_text(tr['axis'])}, keys: [{keys}]}}")
    lines.append(",\n".join(rows))
    lines.append("  ]")
    lines.append("}")
    lines.append("")
    lines.append("fn camera() -> SwCamKey[] {")
    lines.append("  return [")
    lines.append(",\n".join(
        f"    {{t: {_num(c['t'])}, eye: {_nums(c['eye'])}, look: {_nums(c['look'])}, fov: {_num(c['fov'])}}}"
        for c in camera
    ))
    lines.append("  ]")
    lines.append("}")
    lines.append("")
    lines.append("fn props() -> SwProp[] {")
    if props:
        lines.append("  return [")
        lines.append(",\n".join(
            f"    {{kind: {_text(p['kind'])}, at: {_nums(p['at'])}, size: {_num(p['size'])}, t0: {_num(p['t0'])}, t1: {_num(p['t1'])}}}"
            for p in props
        ))
        lines.append("  ]")
    else:
        lines.append("  let none: SwProp[] = []")
        lines.append("  return none")
    lines.append("}")
    lines.append("")
    lines.append("fn beats() -> SwBeat[] {")
    if beats:
        lines.append("  return [")
        lines.append(",\n".join(f"    {{t: {_num(b['t'])}, what: {_text(b['what'])}}}" for b in beats))
        lines.append("  ]")
    else:
        lines.append("  let none: SwBeat[] = []")
        lines.append("  return none")
    lines.append("}")
    lines.append("")
    lines += [
        "fn shot() -> Shot {",
        f"  let s = sw_with_look(sw_scene({_text(title)}, {_num(seconds)}, parts(), tracks(), camera(), props(), beats()), {_text(look)})",
        "  // the scene's own checks, then the figure against the set: through a set piece or the floor,",
        "  // and a set piece hiding it from the camera; then each sword against the other fighters",
        "  return {scene: s, problems: sw_problems(s).concat(sw_path_problems(s)).concat(sw_view_problems(s)).concat(sw_sword_problems(s))}",
        "}",
        "",
        "workflow main() -> Shot {",
        "  step make {",
        "    let out: Shot = shot()",
        "    return out",
        "  }",
        "}",
        "",
    ]
    return "\n".join(lines)


def save_shot(name: str, scene: dict[str, Any]) -> dict[str, Any]:
    """Write the scene as Kosika, build it, and keep it only if it builds."""

    cleaned = _clean_name(name)
    if not isinstance(scene, dict):
        raise SoftwareError("Nothing to save.")
    source = kosika_source(scene, cleaned)
    folder = home()
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / (cleaned + ".kos")
    trial = folder / (cleaned + ".trying.kos")
    trial.write_text(source, encoding="utf-8")
    try:
        made = run_shot(trial)
    except SoftwareError:
        trial.unlink(missing_ok=True)
        raise
    trial.replace(final)
    return {
        "name": cleaned,
        "path": str(final),
        "scene": made["scene"],
        "problems": made["problems"],
        "source": source,
    }


# ------------------------------------------------------------ the Kosi bar

WORDS = Path(__file__).resolve().parent / "std" / "software_words.kos"


def beat(text: str, at: Any, scene: Any) -> dict[str, Any]:
    """A fight beat in words, read by Kosika (std/software_words.kos) and keyed onto the shot
    from `at`: {plan: {steps, unknown, seconds}, scene, problems}. Plain rules, no model: the
    parts it can't read come back in plan.unknown."""

    said = " ".join(str(text or "").split())[:600]
    if not said:
        raise SoftwareError("Say what happens in the beat, for example: the rival attacks, Kiran ducks.")
    if not isinstance(scene, dict):
        raise SoftwareError("Open a shot first.")
    try:
        start_at = max(0.0, float(at))
    except (TypeError, ValueError):
        start_at = 0.0
    engine = _engine()
    json_flag = ["--json"] if "kosika-native" in Path(engine[0]).name else []
    with tempfile.TemporaryDirectory() as work:
        given = Path(work) / "ask.json"
        given.write_text(json.dumps({"ask": {"text": said, "at": start_at, "scene": scene}}), encoding="utf-8")
        try:
            done = subprocess.run(  # noqa: S603 - our own engine and our own file
                engine + ["run", str(WORDS), "--workflow", "beat", "--input", str(given), "--max-function-calls", "400000"] + json_flag,
                cwd=work,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise SoftwareError("Kosika took too long to key the beat.") from exc
    printed = done.stdout.split("\nTrace:")[0].strip()
    start = printed.find("{")
    if done.returncode or start < 0:
        raise SoftwareError("Kosika could not read the beat: " + ((done.stdout + done.stderr).strip()[-400:] or "no answer"))
    try:
        plan = json.loads(printed[start:]) if json_flag else ast.literal_eval(printed[start:])
    except (ValueError, SyntaxError) as exc:
        raise SoftwareError("Kosika's answer was not a keyed beat.") from exc
    if not isinstance(plan, dict) or "scene" not in plan:
        raise SoftwareError("Kosika's answer was not a keyed beat.")
    return plan


#: The crew's helpers in Kosika (std/software_crew.kos). Only the Writer asks a model.
CREW = REPO / "kosika" / "std" / "software_crew.kos"
#: Free text models the Writer asks, in turn: Groq with GROQ_API_KEY, then OpenRouter's free ones.
WRITER_MODELS = (
    ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "GROQ_API_KEY"),
    ("https://openrouter.ai/api/v1", "z-ai/glm-5.3:free", "OPENROUTER_API_KEY"),
    ("https://openrouter.ai/api/v1", "nvidia/nemotron-3-ultra-550b-a55b:free", "OPENROUTER_API_KEY"),
)


def _crew_run(workflow: str, ask: dict[str, Any], model: tuple[str, str, str] | None = None, timeout: float = 420) -> tuple[Any, str]:
    """Run one of the crew's workflows; with `model` (url, name, key), the Writer's model answers."""

    engine = _engine()
    json_flag = ["--json"] if "kosika-native" in Path(engine[0]).name else []
    env = dict(os.environ)
    flags: list[str] = []
    if model:
        url, name, key = model
        env["KOSIKA_MODEL_API_KEY"] = key
        flags = ["--model", name, "--model-url", url, "--model-protocol", "openai"]
    with tempfile.TemporaryDirectory() as work:
        given = Path(work) / "ask.json"
        given.write_text(json.dumps(ask), encoding="utf-8")
        try:
            done = subprocess.run(  # noqa: S603 - our own engine and our own file
                engine + ["run", str(CREW), "--workflow", workflow, "--input", str(given), "--max-function-calls", "1000000"] + flags + json_flag,
                cwd=work,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise SoftwareError("Kosika took too long.") from exc
    printed = done.stdout.split("\nTrace:")[0].strip()
    start = printed.find("{")
    if done.returncode or start < 0:
        return None, ((done.stdout + done.stderr).strip()[-400:] or "no answer")
    try:
        return (json.loads(printed[start:]) if json_flag else ast.literal_eval(printed[start:])), ""
    except (ValueError, SyntaxError):
        return None, "the answer was not readable"


def crew(role: str, body: dict[str, Any]) -> dict[str, Any]:
    """The Crew panel's helpers. writer: {idea, scene, at} -> {beats, dropped, problems, model}; animator:
    {beats, at, scene} -> {beats, scene, problems}; rigger: {scene} -> {figures}. The Writer's
    lines are a free model's; Kosika reads every one back, and keys, marks and checks the rest."""

    scene = body.get("scene")
    if not isinstance(scene, dict):
        raise SoftwareError("Open a shot first.")
    if role == "writer":
        idea = " ".join(str(body.get("idea") or "").split())[:600]
        if not idea:
            raise SoftwareError("Give the Writer an idea, for example: Kiran is ambushed by the rival and wins.")
        try:
            at = max(0.0, float(body.get("at", 0)))
        except (TypeError, ValueError):
            at = 0.0
        tried: list[str] = []
        for url, name, var in WRITER_MODELS:
            key = os.environ.get(var, "")
            if not key:
                continue
            try:
                said, why = _crew_run("writer", {"ask": {"idea": idea, "scene": scene, "at": at}}, (url, name, key), timeout=200)
            except SoftwareError:
                said, why = None, "took over 200 s"
            if said and said.get("beats"):
                return {**said, "model": name}
            tried.append(name + (" (" + why[-80:] + ")" if why else " (no beats)"))
        if not tried:
            raise SoftwareError("The Writer needs a free model: set GROQ_API_KEY or OPENROUTER_API_KEY.")
        raise SoftwareError("No free model wrote beats just now (" + "; ".join(tried) + "). Try again in a minute.")
    if role == "animator":
        beats = [" ".join(str(x).split())[:300] for x in (body.get("beats") or []) if str(x).strip()][:12]
        if not beats:
            raise SoftwareError("The Animator needs beats: write them, or ask the Writer.")
        try:
            at = max(0.0, float(body.get("at", 0)))
        except (TypeError, ValueError):
            at = 0.0
        said, why = _crew_run("animator", {"ask": {"beats": beats, "at": at, "scene": scene}})
        if not said:
            raise SoftwareError("Kosika could not key the beats: " + why)
        return said
    if role == "rigger":
        said, why = _crew_run("rigger", {"scene": scene})
        if not said:
            raise SoftwareError("Kosika could not read the rigs: " + why)
        return said
    raise SoftwareError("The crew has no " + role + ".")


#: Free vision models the Critic asks, in turn, until one answers: OpenRouter's free ones with
#: OPENROUTER_API_KEY, then any vision model a local Ollama has. A busy or rate-limited one is skipped.
CRITIC_MODELS = (
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
)
CRITIC_ASK = (
    "You are a fight choreographer and animation director reviewing one grey-pass frame of an anime "
    "sword fight: grey stand-in figures, no costumes or colour yet. Give at most 4 short, concrete notes "
    "on staging, pose, balance, line of action and how clearly the action reads, each one line starting "
    "with '- '. Don't comment on colour, texture, rendering quality or faces."
)


def _critic_post(url: str, body: dict[str, Any], key: str, timeout: float) -> str:
    import urllib.request

    asked = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Kosika/1.0", **({"Authorization": "Bearer " + key} if key else {})},
    )
    with urllib.request.urlopen(asked, timeout=timeout) as reply:  # noqa: S310 - OpenRouter or the person's own Ollama
        said = json.loads(reply.read())
    return str(((said.get("choices") or [{}])[0].get("message") or {}).get("content") or "")


def _local_vision_models() -> list[str]:
    import urllib.request

    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as reply:  # noqa: S310 - the person's own Ollama
            names = [m.get("name", "") for m in json.loads(reply.read()).get("models", [])]
    except (OSError, ValueError):
        return []
    return [n for n in names if re.search(r"llava|vision|-vl|qwen2\.5vl|gemma3|gemma4|moondream|minicpm-v", n)]


def critic(image: str, ask=None) -> dict[str, Any]:
    """Notes on one frame from a free vision model: {notes, model}. `image` is the frame as a
    data URL (JPEG or PNG). The notes are a model's opinion, not Kosika's check."""

    if not isinstance(image, str) or not image.startswith("data:image/") or len(image) > 3_000_000:
        raise SoftwareError("The Critic needs the frame as a picture.")
    content = [{"type": "text", "text": CRITIC_ASK}, {"type": "image_url", "image_url": {"url": image}}]
    tried: list[str] = []
    key = os.environ.get("OPENROUTER_API_KEY", "")
    chances = [("https://openrouter.ai/api/v1/chat/completions", m, key) for m in (CRITIC_MODELS if key else ())]
    chances += [("http://127.0.0.1:11434/v1/chat/completions", m, "") for m in _local_vision_models()]
    for url, model, k in chances:
        body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 500}
        try:
            said = (ask or _critic_post)(url, body, k, 150)
        except Exception as exc:  # noqa: BLE001 - a busy model is skipped, the next is asked
            tried.append(model + " (" + (str(getattr(exc, "code", "")) or type(exc).__name__) + ")")
            continue
        notes = [line.strip().lstrip("-*• ").strip() for line in said.splitlines() if line.strip().startswith(("-", "*", "•"))]
        notes = [n for n in notes if n][:4] or [s for s in [said.strip()[:400]] if s]
        if notes:
            return {"notes": notes, "model": model}
        tried.append(model + " (empty)")
    if not chances:
        raise SoftwareError("The Critic needs a free vision model: set OPENROUTER_API_KEY, or run Ollama with a vision model.")
    raise SoftwareError("No free vision model answered just now (" + ", ".join(tried) + "). Try again in a minute.")


def player() -> bytes:
    """The player page with its painted-look renderer, sculptor and film styles inlined, so Studio can
    serve it as one self-contained page."""
    page = PLAYER.read_text(encoding="utf-8")
    for name in ("painted.js", "sculpt.js", "figure.js", "life.js", "wardrobe.js", "cloth.js", "city.js", "country.js", "styles_data.js", "styles.js"):
        code = (PLAYER.parent / name).read_text(encoding="utf-8")
        tag = f'<script src="{name}"></script>'
        page = page.replace(tag, "<script>\n" + code.replace("</script", "<\\/script") + "\n</script>")
    return page.encode("utf-8")
