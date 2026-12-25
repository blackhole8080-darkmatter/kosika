"""Do what the start page tells a newcomer, on a computer with only Python.

    python tools/newcomer/try_it.py ZIP_ADDRESS

It makes a fresh environment and a fresh home folder, installs Kosika from the
address, runs every command on the page in order and checks what a person would
see. GitHub runs it on Windows, macOS and Linux (first-five-minutes.yml), so a
step that stops working is found here and not by a newcomer.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(address: str) -> int:
    root = Path(tempfile.mkdtemp(prefix="kosika-newcomer-"))
    home = root / "home"
    home.mkdir()
    venv.create(root / "env", with_pip=True)
    programs = root / "env" / ("Scripts" if os.name == "nt" else "bin")
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "PYTHONUTF8": "1",
           "PYTHONUNBUFFERED": "1", "PATH": str(programs) + os.pathsep + os.environ["PATH"]}
    env.pop("PYTHONPATH", None)
    python = shutil.which("python", path=str(programs))
    began = time.monotonic()

    def do(*words: str, at: Path = home, sees: str, code: int = 0) -> str:
        start = time.monotonic()
        done = subprocess.run(words, cwd=at, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600, check=False)
        said = done.stdout + done.stderr
        print(f"{time.monotonic() - start:6.1f} s  {' '.join([Path(words[0]).stem, *words[1:]])}", flush=True)
        if done.returncode != code or sees not in said:
            raise SystemExit(f"Expected exit {code} and {sees!r}, got exit {done.returncode}:\n{said[-3000:]}")
        return said

    do(python, "-m", "pip", "install", address, sees="Successfully installed")
    kosika = shutil.which("kosika", path=str(programs))
    do(kosika, "--version", sees="Kosika ")

    do(kosika, "new", "hello", sees="Created a starter project")
    hello = home / "hello"
    do(kosika, "test", "main.kos", at=hello, sees="1 passed, 0 failed")
    program = hello / "main.kos"
    text = program.read_text(encoding="utf-8")
    program.write_text(text.replace("question.text", "question.txt"), encoding="utf-8")
    do(kosika, "check", "main.kos", at=hello, sees="Did you mean 'text'?", code=2)
    program.write_text(text, encoding="utf-8")
    do(kosika, "check", "main.kos", at=hello, sees="OK")
    studio(kosika, home, env)
    print(f"The five-minute part took {time.monotonic() - began:.0f} seconds of computer time.")

    shutil.copy(HERE / "brief.txt", home)
    said = do(kosika, "study-site", "build", "brief.txt", "--out", "sites", "--yes", sees="Your study site is ready")
    if not Path(home, re.search(r"Open (.+?index\.html)", said)[1]).is_file():
        raise SystemExit("The study site is not where it was said to be.")

    do(kosika, "new", "facts", "--kind", "researcher", sees="Created a starter project")
    facts = home / "facts"
    do(kosika, "test", "main.kos", at=facts, sees="4 passed, 0 failed")
    do(kosika, "run", "main.kos", "--input", "input.json", "--model-fixture", "responses.json",
       at=facts, sees="'unsupported': 1")
    do(kosika, "replay", "run_trace.jsonl", at=facts, sees="'unsupported': 1")
    print("Every step on the page worked.")
    return 0


def studio(kosika: str, home: Path, env: dict[str, str]) -> None:
    """`kosika start` makes the agents and answers on its address."""

    start = time.monotonic()
    running = subprocess.Popen([kosika, "start", "--no-browser", "--port", "8777"], cwd=home, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    giving_up = threading.Timer(90, running.kill)
    giving_up.start()
    said = ""
    try:
        for line in running.stdout:
            said += line
            found = re.search(r"http://127\.0\.0\.1:\d+/\S+", line)
            if found:
                with urllib.request.urlopen(found[0], timeout=30) as page:
                    if page.status == 200 and (home / "KosikaAgents" / "support" / "main.kos").is_file():
                        print(f"{time.monotonic() - start:6.1f} s  kosika start", flush=True)
                        return
        raise SystemExit(f"Studio did not open:\n{said}")
    finally:
        giving_up.cancel()
        running.kill()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
