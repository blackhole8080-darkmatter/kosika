"""Let a model teach the language experts, starting from an empty book.

    python benchmarks/experts/teach.py --model M --model-url URL --out FILE.json

Every phrase in `kosika.experts.MEANINGS` is one lesson, in each language, with
up to three tries. An answer is kept only when it gives what Kosika gives on
every input, most of which the model never saw. The file has the book, and how
each lesson went.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kosika import experts  # noqa: E402
from kosika.model import (  # noqa: E402
    ChatMessage,
    ModelRequest,
    OpenAICompatibleProvider,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--language", choices=experts.LANGUAGES, action="append")
    parser.add_argument("--phrase", action="append")
    args = parser.parse_args()
    provider = OpenAICompatibleProvider(args.model_url, args.model, timeout=600)

    def ask(question: str) -> str:
        request = ModelRequest(
            (ChatMessage(role="user", content=question),),
            temperature=0,
            max_output_tokens=600,
        )
        return provider.complete(request).content or ""

    report: dict[str, dict] = {}
    for language in args.language or experts.LANGUAGES:
        lessons = report[language] = {}
        for name in args.phrase or experts.MEANINGS:
            started = time.time()
            made = experts.teach(language, name, ask)
            lessons[name] = {
                "body": made.body,
                "tries": made.tries,
                "inputs": made.proof.answered + made.proof.failed,
                "problem": made.proof.problem,
                "seconds": round(time.time() - started, 1),
            }
            said = "learned" if made.body else "refused"
            print(
                f"{language:6} {said} {name:18} {made.tries} tries "
                f"{lessons[name]['seconds']:6} s  {made.proof.problem[:160]}",
                flush=True,
            )
            args.out.write_text(
                json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        kept = sum(1 for one in lessons.values() if one["body"])
        print(
            f"{language}: {kept} of {len(lessons)} phrases learned and proved.",
            flush=True,
        )


if __name__ == "__main__":
    main()
