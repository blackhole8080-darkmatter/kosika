"""Nexus's local typed editor route. No dynamic tools or commands from tasks."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from kosika.nexus_runtime import IDS, check_track, finish, validate_task


def run_nexus(task, folder, engine):
    validate_task(task)
    here = Path(__file__).resolve().parent
    repo = here.parents[2]
    input_path = folder/'nexus.json'
    input_path.write_text(json.dumps({'a':task}),encoding='utf8')
    cli = [str(engine)] if engine else [sys.executable,'-m','kosika.cli']
    report = json.loads(subprocess.check_output([*cli,'run',str(repo/'examples'/'nexus.kos'),'--workflow','nexus','--input',str(input_path),'--json'], cwd=folder, timeout=14, encoding='utf8',env={**os.environ,'PYTHONPATH':str(repo)}))
    return finish(task, report)
