"""Read only the status of the study step, not private prompts or answers."""
import argparse
import json
from pathlib import Path


def events(rows):
    for row in rows:
        yield row
        children = row.get("events")
        if isinstance(children, list):
            yield from events(children)


def describe(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    returns = [row for row in events(json.loads(line) for line in lines)
               if row.get("event") == "model_return" and row.get("model") == "study_writer"]
    if len(returns) == 1:
        answer, = returns
        if (answer.get("learned") or {}).get("how") == "same":
            return "Trace | exact saved lesson reused."
        return f"Trace | accepted provider-path answer; rejected attempts: {len(answer.get('rejected') or [])}."
    return "Trace | no accepted study model return."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    print(describe(parser.parse_args().trace))
