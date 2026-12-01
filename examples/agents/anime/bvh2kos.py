"""Carry a BVH take into Kosika as a source file.

Kosika has no file-read builtin, and that is deliberate: a program is the whole
program. So a recording enters the language the same way a finished frame
leaves it — through a device driver that only decodes bytes. This script reads
a .bvh, keeps the skeleton verbatim and a window of motion, and writes the
recording back out as a Kosika module holding one Text.

It decides nothing about the dance. Parsing the take's grammar, naming its
joints, retargeting them onto the rig and deciding what 24 fps means are all in
kosika/std/mocap.kos, where they can be read and tested like the rest of the
animation system.

    python bvh2kos.py take.bvh mocap_dance.kos --start 300 --frames 72 --fps 24
"""

from __future__ import annotations

import argparse
from pathlib import Path


def read_take(path: Path) -> tuple[list[str], int, list[str]]:
    """The skeleton lines, the source frame rate, and the motion lines."""

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        motion_at = next(i for i, line in enumerate(lines) if line.strip() == "MOTION")
    except StopIteration:
        raise SystemExit(f"{path}: no MOTION section, so this is not a take")
    hierarchy = [line for line in lines[:motion_at] if line.strip()]
    frames = 0
    seconds = 1.0 / 30
    at = motion_at + 1
    while at < len(lines) and lines[at].strip()[:1].isalpha():
        head, _, rest = lines[at].partition(":")
        if head.strip().lower() == "frames":
            frames = int(rest.strip() or 0)
        elif head.strip().lower() == "frame time":
            seconds = float(rest.strip() or seconds)
        at += 1
    motion = [line.strip() for line in lines[at:] if line.strip()]
    if frames and len(motion) > frames:
        motion = motion[:frames]
    if not motion:
        raise SystemExit(f"{path}: MOTION section has no frames")
    return hierarchy, 1.0 / seconds, motion


def pick(motion: list[str], source_fps: float, start: int, count: int, fps: float) -> list[str]:
    """Every n-th recorded frame, from `start`, `count` of them.

    A take is recorded faster than a film is drawn. Keeping every n-th frame is
    the one decision this script makes, and it is arithmetic, not taste: the
    film plays at `fps`, so the take has to be sampled at `fps` or the dance
    runs fast.
    """

    step = max(1, round(source_fps / fps)) if fps > 0 else 1
    first = max(0, min(start, len(motion) - 1))
    kept = motion[first : first + count * step : step]
    if len(kept) < count:
        raise SystemExit(
            f"asked for {count} frames at {fps} fps but the take ends after {len(kept)}"
        )
    return kept[:count]


def text_literal(lines: list[str]) -> str:
    """One Kosika Text holding every line, escaped so the source stays one line."""

    body = "\n".join(lines)
    return '"' + body.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def module(name: str, source: str, fps: float, start: int, hierarchy: list[str], motion: list[str]) -> str:
    return (
        f"// A take, carried into Kosika by bvh2kos.py — do not edit; re-run the driver.\n"
        f"//\n"
        f"// Source: {source}\n"
        f"// Window: {len(motion)} frames at {fps:g} fps, beginning at recorded frame {start}.\n"
        f"//\n"
        f"// Read it with std/mocap.kos:\n"
        f"//   take = mo_parse({name}_text())\n"
        f"\n"
        f"export [{name}_text]\n"
        f"\n"
        f"fn {name}_text() -> Text {{\n"
        f"  return {text_literal(hierarchy + ['MOTION', f'Frames: {len(motion)}', f'Frame Time: {1 / fps:.6f}'] + motion)}\n"
        f"}}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path, help="the .bvh recording")
    parser.add_argument("out", type=Path, help="the .kos module to write")
    parser.add_argument("--start", type=int, default=0, help="first recorded frame to keep")
    parser.add_argument("--frames", type=int, default=72, help="how many frames to keep")
    parser.add_argument("--fps", type=float, default=24.0, help="the rate the film is drawn at")
    parser.add_argument("--name", default=None, help="the function name; defaults to the output stem")
    args = parser.parse_args()

    hierarchy, source_fps, motion = read_take(args.take)
    kept = pick(motion, source_fps, args.start, args.frames, args.fps)
    name = args.name or args.out.stem
    args.out.write_text(
        module(name, args.take.name, args.fps, args.start, hierarchy, kept), encoding="utf-8"
    )
    print(
        f"{args.take.name}: {len(motion)} frames at {source_fps:g} fps -> "
        f"{len(kept)} frames at {args.fps:g} fps ({args.start}..{args.start + len(kept)}), "
        f"{args.out} ({args.out.stat().st_size // 1024} KB)"
    )


if __name__ == "__main__":
    main()
