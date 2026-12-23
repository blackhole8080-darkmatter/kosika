"""Typed Nexus input and the shared independent result verifier."""

KEYS = {'origin', 'story', 'cut', 'beat', 'tick_ms', 'joint', 'start_deg', 'end_deg', 'cap'}
CHOICES = {'origin': ('Nexus', 'Kosi'), 'story': ('courier', 'wayfinder'),
           'cut': ('Place first', 'Person first'),
           'joint': ('left_elbow', 'right_elbow', 'left_knee', 'right_knee')}
LIMITS = {'beat': (1, 3), 'tick_ms': (20, 1000), 'start_deg': (0, 115),
          'end_deg': (0, 115), 'cap': (1, 115)}
STEPS = [('creativity','ready'), ('maths','solved'), ('movement','checked')]
IDS = ['kosika.brain.' + skill + '/v1' for skill, _ in STEPS]
NAMES = ['Creativity', 'Maths', 'Movement']


def check_track(task, report):
    """Check the original receipts and all frame samples before returning a track."""
    try:
        c = report['council']
        if report['version'] != 'nexus/1' or report['state'] != 'awaiting_verify' or c['state'] != 'completed' or c['not_run'] != [] or c['recipe'] != 'storyboard_hinge/v1':
            return None
        steps, edges = c['steps'], c['handoffs']
        if len(steps) != 3 or len(edges) != 2:
            return None
        for i, step in enumerate(steps):
            skill, state = STEPS[i]
            result = step['result']
            if (step['selected'], step['state'], step['check_status'], step['source']) != (IDS[i], state, 'checked', 'computed') or result['$case'] != f'core_{skill}_result' or result['receipt']['skill'] != IDS[i] or result['receipt']['source'] != 'computed':
                return None
        outcomes = [s['result']['receipt']['outcome'] for s in steps]
        picks = [p for p in outcomes[0]['plans'] if p['approach'] == task['cut']]
        if len(picks) != 1:
            return None
        beats = picks[0]['beats']
        if len(beats) != 3 or beats[0]['start_ms'] != 0 or beats[-1]['end_ms'] != 8000 or any(left['end_ms'] != right['start_ms'] for left,right in zip(beats, beats[1:])):
            return None
        beat = beats[task['beat']-1]
        duration = beat['end_ms'] - beat['start_ms']
        intervals, remainder = divmod(duration, task['tick_ms'])
        if remainder or not isinstance(intervals, int) or not 1 <= intervals <= 120:
            return None
        for i, (unit, value) in enumerate((('ms',duration), ('frame intervals',intervals))):
            e = edges[i]
            if (e['from_skill'],e['to_skill'],e['state'],e['unit'],e['value']) != (IDS[i],IDS[i+1],'checked',unit,value):
                return None
        track = outcomes[2]
        frames = track['frames']; angles = [f['angle_deg'] for f in frames]
        if track['joint'] != task['joint'] or len(frames) != intervals+1 or [f['index'] for f in frames] != list(range(intervals+1)) or (angles[0],angles[-1]) != (task['start_deg'],task['end_deg']):
            return None
        if any(type(n) is not int or not 0 <= n <= 115 for n in angles):
            return None
        changes = [b-a for a,b in zip(angles,angles[1:])]
        peak = max(map(abs,changes))
        direction = 1 if angles[-1] >= angles[0] else -1
        if (peak != track['peak_deg_per_frame'] or peak > task['cap'] or any(d*direction < 0 for d in changes)):
            return None
        return {'start_ms':beat['start_ms'],'end_ms':beat['end_ms'],'intervals':intervals,'peak':peak,'angles':angles}
    except (KeyError, TypeError, IndexError, ValueError, AttributeError):
        return None


def validate_task(task):
    if (set(task) != KEYS or any(task[k] not in opts for k,opts in CHOICES.items()) or
        any(type(task[k]) is not int or not lo <= task[k] <= hi for k,(lo,hi) in LIMITS.items())):
        raise ValueError('Use the supported motion task, with whole numbers inside the shown limits.')


def finish(task, report):
    c = report.get('council') or {}
    if report.get('version') != 'nexus/1' or not isinstance(report.get('plan'), list) or not isinstance(c, dict):
        raise ValueError('Nexus did not return a readable council receipt.')
    measured = check_track(task,report)
    return {'version':'nexus/1','state':'verified' if measured else 'stopped','origin':task['origin'],'plan':report['plan'],
            'workers':[{'name':name,'state':next((step['state'] for step in c.get('steps',[]) if step['selected']==key),'not run')} for name,key in zip(NAMES,IDS)],
            'handoffs':c.get('handoffs',[]), 'summary': 'The checker verified both endpoints, every frame and the speed cap.' if measured else ('The independent checker rejected the returned track.' if c.get('state') == 'completed' else c.get('summary','The task did not produce a verified track.')), 'track':measured}
