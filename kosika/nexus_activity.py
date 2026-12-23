"""Bounded device-local Nexus receipts. No prompts, tracks or project paths."""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import os
import sqlite3
import time

LIMIT = 16
TITLES = {'courier':'Night courier', 'wayfinder':'Wayfinder'}


def _file():
    home = Path(os.environ.get('KOSIKA_KOSI_HOME') or Path.home()/'.kosika'/'kosi')
    return home / 'nexus-activity-v1.sqlite3'


def _db():
    return sqlite3.connect(_file(), timeout=.40)


def remember(task, receipt, source, now=None):
    if source not in ('Kosi','Workbench') or receipt['state'] not in ('verified','stopped'):
        return False
    at = int(time.time() if now is None else now)
    track = receipt.get('track')
    workers = [w['state'] for w in receipt['workers']]
    timing_refused = any(h.get('unit') == 'frame intervals' and h.get('state') == 'refused'
                         for h in receipt.get('handoffs', []))
    reason = ('verified' if track else 'timing' if timing_refused else
              'movement' if workers[2] == 'impossible' else 'review')
    try:
        _file().parent.mkdir(parents=True, exist_ok=True)
        with closing(_db()) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS receipts (
                seq INTEGER PRIMARY KEY, at INTEGER, source TEXT, story TEXT,
                beat INTEGER, reason TEXT, intervals INTEGER)''')
            db.execute('INSERT INTO receipts (at,source,story,beat,reason,intervals) VALUES (?,?,?,?,?,?)',
                       (at, source, task['story'], task['beat'], reason, track['intervals'] if track else 0))
            db.execute('DELETE FROM receipts WHERE seq NOT IN (SELECT seq FROM receipts ORDER BY seq DESC LIMIT ?)', (LIMIT,))
        return True
    except (OSError, sqlite3.Error):
        return False


def _past(now):
    if not _file().exists():
        return []
    with closing(_db()) as db:
        return db.execute('SELECT at,source,story,beat,reason,intervals FROM receipts WHERE at<=? ORDER BY seq DESC LIMIT ?',
                          (int(now.timestamp()), LIMIT)).fetchall()


def recap(now=None):
    """Return only local evidence and one closed-set, optional next suggestion."""
    now = now or datetime.now()
    try:
        rows = _past(now)
    except (OSError, sqlite3.Error):
        return {'status':'unavailable','headline':'Local Nexus recap is unavailable.'}
    if not rows:
        return {'status':'empty','headline':'No saved Nexus runs on this device.'}
    at, source, story, beat, reason, intervals = rows[0]
    if (source not in ('Kosi','Workbench') or story not in TITLES or beat not in (1,2,3) or
            reason not in ('verified','timing','movement','review') or not isinstance(intervals,int) or not 0<=intervals<=120):
        return {'status':'unavailable','headline':'Local Nexus recap is unavailable.'}
    when = datetime.fromtimestamp(at).strftime('%d %b, %H:%M')
    since = now.replace(hour=18, minute=0, second=0, microsecond=0) - timedelta(days=1)
    count = sum(row[0]>=since.timestamp() for row in rows)
    countline = f"{'At least ' if count == LIMIT else ''}{count} saved run{'s' if count!=1 else ''} since {since.strftime('%d %b, %H:%M')}."
    if reason == 'verified':
        next_story = 'wayfinder' if story=='courier' else 'courier'
        suggestion = f"Try {TITLES[next_story]} next, to check the same recipe on a different storyboard."
    else:
        next_story = None
        suggestion = {'timing':'Review the tick before retrying. Maths needs a whole number of frame intervals.',
                      'movement':'Review the speed cap and angle span before retrying.',
                      'review':'Read the withheld receipt before retrying.'}[reason]
    result = f'verified ({intervals} intervals)' if reason=='verified' else 'withheld'
    return {'status':'ready','headline':f'Last Nexus run: {TITLES[story]}, beat {beat}, {result}.',
            'detail':f'{when} local time via {source}. {countline}', 'suggestion':suggestion,'next_story':next_story}


def clear():
    try:
        if _file().exists():
            with closing(_db()) as db, db:
                db.execute('DELETE FROM receipts')
        return True
    except (OSError, sqlite3.Error):
        return False
