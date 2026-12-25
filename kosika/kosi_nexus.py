"""An explicit Kosi chat handoff to the fixed Nexus motion workflow."""
from __future__ import annotations

import re
import time

from . import agent_room
from .agents_home import KOSIKA_HOME
from .nexus_activity import remember
from .nexus_runtime import finish, validate_task

PROGRAM = KOSIKA_HOME / 'examples' / 'nexus.kos'
INSTRUCTION = ('Try `nexus demo` or `nexus motion courier place 2 left_elbow 17 82 100 3`. '
               'After motion: story, cut, beat, joint, start°, end°, tick ms, cap°/interval. '
               'Stories: courier or wayfinder. Cuts: place or person.')
DEMO = dict(origin='Kosi', story='courier', cut='Place first', beat=2, joint='left_elbow',
            start_deg=17, end_deg=82, tick_ms=100, cap=3)


def _task(words):
    if words == ['nexus', 'demo']:
        return dict(DEMO)
    if len(words) != 10 or words[1] != 'motion':
        raise ValueError(INSTRUCTION)
    _, _, story, cut, b, joint, a0, a1, tick, cap = words
    if cut not in ('place', 'person') or any(not re.fullmatch(r'[0-9]{1,4}', w) for w in (b, a0, a1, tick, cap)):
        raise ValueError(INSTRUCTION)
    task = dict(origin='Kosi', story=story, cut={'place':'Place first','person':'Person first'}[cut],
                joint=joint, beat=int(b), start_deg=int(a0), end_deg=int(a1), tick_ms=int(tick), cap=int(cap))
    validate_task(task)
    return task


def relay(text, run, emit):
    """Return None for ordinary Kosi chat. Named requests never fall through to tools."""
    words = text.lower().split()
    if not words or words[0] != 'nexus':
        return None
    plan = {'tools':['Nexus'],'steps':['Run the local Nexus motion recipe.'], 'on':[True],
            'by':'fixed route', 'why':'you named Nexus'}
    start = time.perf_counter()
    steps = []
    if emit:
        emit({'plan':plan})
    try:
        task = _task(words)
    except ValueError:
        return {'tool':'Nexus','plan':plan,'steps':steps,'nexus':{'state':'not_run','summary':INSTRUCTION}}
    shown = {'label':'Kosi handed one motion task to Nexus', 'short':'Hand off to Nexus', 'graph':'Nexus',
             'ms':round((time.perf_counter()-start)*1000)}
    steps.append(shown)
    if emit:
        emit({'step':shown})
    agent_room.say('Kosi', f"Please work out one movement for me: the {task['joint'].replace('_', ' ')} from {task['start_deg']} to {task['end_deg']} degrees, in frames of {task['tick_ms']} ms.",
                   to='Nexus', about=f"{task['story']}, beat {task['beat']}")
    start = time.perf_counter()
    try:
        report = run(PROGRAM, 'nexus', {'a':task})
        told = finish(task, report)
        remember(task, told, 'Kosi')
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        told = {'state':'unavailable','track':None,'summary':'Nexus could not run on this Studio build. No track was returned.'}
    if told['state'] == 'verified':
        t = told['track']
        told['summary'] = (f"Verified track: {t['angles'][0]}° to {t['angles'][-1]}° in {t['intervals']} intervals "
                           f"({t['end_ms']-t['start_ms']} ms), peak {t['peak']}° per interval.")
    elif told['state'] == 'stopped':
        told['summary'] = 'No track. ' + told['summary']
    good = told['state'] == 'verified'
    agent_room.say('Nexus', 'The movement is ready.' if good else f"I made no movement. {told['summary']}"[:800], to='Kosi',
                   about=f"{task['story']}, beat {task['beat']}", kind='did' if good else 'stuck', proof=told['summary'][:300] if good else '')
    step = {'label': 'Nexus checked the council result' if told['state']=='verified' else 'Nexus returned no track',
            'short':'Read the Nexus receipt','graph':'Nexus','ms':round((time.perf_counter()-start)*1000)}
    steps.append(step)
    if emit:
        emit({'step':step})
    return {'tool':'Nexus','plan':plan,'steps':steps,'nexus':told}
