import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from kosika import nexus_activity as activity
from kosika import kosi_watch


class LocalNexusActivity(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)
        env = patch.dict(os.environ, {'KOSIKA_KOSI_HOME':str(self.path)})
        env.start(); self.addCleanup(env.stop)
        self.now = datetime(2026,12,22,9,5)

    def result(self, ok=True):
        return {'state':'verified' if ok else 'stopped', 'track':{'intervals':24} if ok else None,
                'workers':[{'state':s} for s in ('ready','solved','checked' if ok else 'not run')],
                'handoffs':[] if ok else [{'unit':'frame intervals','state':'refused'}]}

    def test_reads_previous_workbench_activity_as_a_briefing(self):
        self.assertEqual(activity.recap(self.now)['status'],'empty')
        yesterday = datetime(2026,12,21,22,0)
        self.assertTrue(activity.remember({'story':'courier','beat':2},self.result(),'Workbench',yesterday.timestamp()))
        got=activity.recap(self.now)
        self.assertIn('verified (24 intervals)',got['headline'])
        self.assertIn('1 saved run since 21 Dec, 18:00',got['detail'])
        self.assertEqual(got['next_story'],'wayfinder')
        brief=kosi_watch.briefing(self.now,waiting=lambda:[],morning_approved=lambda _:True,
                                   failed_today=lambda _:[],scores=lambda:(True,[]))
        self.assertEqual(brief['need'],0)
        self.assertEqual(brief['items'][0]['title'],got['headline'])
        self.assertNotIn('action',brief['items'][0])

    def test_withheld_run_suggests_review_not_a_different_scene(self):
        activity.remember({'story':'wayfinder','beat':1}, self.result(False),'Kosi',self.now.timestamp())
        got=activity.recap(self.now)
        self.assertIn('withheld',got['headline'])
        self.assertIn('via Kosi',got['detail'])
        self.assertIn('Review the tick',got['suggestion'])
        self.assertIsNone(got['next_story'])

    def test_capped_and_clearable_without_project_or_chat_data(self):
        for _ in range(23):activity.remember({'story':'courier','beat':2,'prompt':'not persisted'},self.result(),'Workbench',self.now.timestamp())
        self.assertEqual(len(activity._past(self.now)),16)
        self.assertNotIn(b'not persisted', activity._file().read_bytes())
        self.assertTrue(activity.clear())
        self.assertEqual(activity.recap(self.now)['status'],'empty')

    def test_bad_storage_does_not_break_relay(self):
        activity._file().write_text('unreadable')
        self.assertFalse(activity.remember({'story':'courier','beat':2},self.result(),'Workbench',self.now.timestamp()))
        self.assertEqual(activity.recap(self.now)['status'],'unavailable')
