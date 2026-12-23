"""Local demonstration host for the typed Brain door, with honest provenance."""
import argparse
import json
from pathlib import Path

from kosika.lessons import Lessons
from kosika.model import ModelResponse, ScriptedModelProvider
from kosika.modules import load_program
from kosika.runtime import run

EXAMPLES = Path(__file__).resolve().parents[1]


def run_core(inputs, *, project_root=None, demo_fixture=False):
    """The trusted local caller, never the request body, supplies a project root."""
    program = load_program(EXAMPLES / "brain_core_door.kos")
    lessons = None if project_root is None else Lessons(Path(project_root) / "private-brain-lessons" / "learning-v1")
    provider = None
    if demo_fixture:
        path = EXAMPLES / "brain_v2" / "learning" / "fixture.json"
        answers = json.loads(path.read_text(encoding="utf-8"))["study_writer"]
        provider = ScriptedModelProvider([ModelResponse(content=json.dumps(a)) for a in answers])
    returned = []

    def collect(event, _depth):
        if event.get("event") == "model_return" and event.get("model") == "study_writer":
            returned.append(event)

    result = run(program, "brain_core", None, inputs=inputs, lessons=lessons,
                  model_bindings={"study_writer": provider} if provider is not None else None, on_event=collect)
    if len(result["steps"]) != 1 or result["steps"][0]["source"] != "see_trace":
        return result
    receipt, = result["steps"]
    # A request cannot assert provenance. For this one skill compare the
    # accepted runtime event with the checked result before labeling it.
    checked = receipt["result"]["receipt"]["outcome"]
    source = "unconfirmed"
    if checked["state"] != "checked":
        source = "no_checked_answer"
    elif len(returned) == 1 and returned[0].get("result") == {"total": checked["total"]}:
        accepted, = returned
        if (accepted.get("learned") or {}).get("how") == "same":
            source = "verified_recall"
        elif provider is not None and provider.requests:
            source = "fixture"
    return {**result, "steps": [{**receipt, "source": source}]}



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--demo-fixture", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run_core(json.loads(args.input.read_text(encoding="utf-8")),
                             project_root=args.project_root, demo_fixture=args.demo_fixture)))
