"""Has a free model write briefs for whole apps, for Kosi to build from.

    python benchmarks/app_briefs/write_briefs.py FOLDER HOW_MANY SEED

The model (Qwen3 4B, in Ollama) is told who it is and what is on that person's
mind, and nothing about what Kosi can build. Sealed briefs are written straight
to files that nobody opens; only their SHA-256 sums are kept beside the builder
(`sealed/SHA256SUMS`) until a round begins.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import urllib.request
from pathlib import Path

WHO = ("a student", "a parent of two", "a nurse on shifts", "a hobby gardener", "a runner", "someone who shares a flat",
       "a small shop owner", "a language learner", "a home cook", "a piano teacher", "a freelance designer", "a cyclist",
       "a book lover", "someone who looks after an old dog", "a football coach", "a person saving for a trip")
PROMPT = ("You are {who}. You want a small app for your own use, about something you really have to keep track of or plan in your life. "
          "Write the message you would send to somebody who will build it for you. Say what the app is for, and three to six things it should do, "
          "in your own everyday words, as one or two short paragraphs or a short list. Do not write about technology, screens or design unless you care about it. "
          "Write only the message. No greeting, no name, no title.")


def write(who: str, seed: int) -> str:
    body = {"model": "qwen3:4b-instruct", "messages": [{"role": "user", "content": PROMPT.format(who=who)}], "stream": False,
            "options": {"temperature": 0.9, "num_predict": 400, "seed": seed}}
    ask = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(ask, timeout=600) as answer:
        return str(json.loads(answer.read().decode().splitlines()[0])["message"]["content"]).strip() + "\n"


def main() -> None:
    folder, many, seed = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    people = random.Random(seed).sample(WHO, many)
    folder.mkdir(parents=True, exist_ok=True)
    sums = []
    for number, who in enumerate(people, 1):
        text = write(who, seed + number)
        name = f"brief-{number}.txt"
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
        sums.append(f"{hashlib.sha256(text.encode()).hexdigest()}  {name}")
    (folder / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
