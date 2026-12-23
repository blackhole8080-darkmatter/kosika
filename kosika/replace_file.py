"""Write a file whole or not at all, also when several runs write it at once."""

from __future__ import annotations

import os
import secrets
import time
from pathlib import Path


def replace_file(path: Path, text: str) -> None:
    """Write `text` beside `path`, then move it there.

    The unfinished file has a name no other run uses. With one shared name, a
    run moved away what another was still writing, and that other run failed.
    The last run to finish is the one kept.
    """

    unfinished = path.with_name(f"{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        unfinished.write_text(text, encoding="utf-8")
        for attempt in range(100):
            try:
                unfinished.replace(path)
                return
            except PermissionError:
                # Windows refuses to replace a file in the moment another
                # program has it open.
                if os.name != "nt" or attempt == 99:
                    raise
                time.sleep(0.01)
    finally:
        unfinished.unlink(missing_ok=True)
