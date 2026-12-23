import copy
import unittest

from nexus_io import check_track, IDS


class NexusVerifierTest(unittest.TestCase):
    def setUp(self):
        self.task = dict(cut='Place first', beat=2, tick_ms=100, joint='left_elbow', start_deg=17,end_deg=82,cap=3)
        beats = [dict(start_ms=a,end_ms=b) for a,b in [(0,3600),(3600,6000),(6000,8000)]]
        samples = [{'index':i,'angle_deg':17+(65*i)//24} for i in range(25)]
        outcomes = [dict(plans=[dict(approach='Place first',beats=beats)]),{},dict(joint='left_elbow',frames=samples,peak_deg_per_frame=3)]
        steps = []
        for i,(name,state) in enumerate([('creativity','ready'),('maths','solved'),('movement','checked')]):
            steps.append(dict(selected=IDS[i],state=state,check_status='checked',source='computed',result={'$case':f'core_{name}_result','receipt':dict(skill=IDS[i],source='computed',outcome=outcomes[i])}))
        handoffs = [dict(from_skill=IDS[i],to_skill=IDS[i+1],state='checked',unit=unit,value=value) for i,(unit,value) in enumerate([('ms',2400),('frame intervals',24)])]
        self.report=dict(version='nexus/1',state='awaiting_verify', council=dict(state='completed',not_run=[],recipe='storyboard_hinge/v1',steps=steps,handoffs=handoffs))

    def test_valid_track(self):
        checked=check_track(self.task,self.report)
        self.assertEqual((checked['intervals'], checked['peak'], checked['angles'][0], checked['angles'][-1]), (24,3,17,82))

    def test_reject_overspeed_even_with_forged_success_label(self):
        forged = copy.deepcopy(self.report)
        forged['council']['steps'][2]['result']['receipt']['outcome']['frames'][4]['angle_deg'] += 9
        self.assertIsNone(check_track(self.task,forged))

    def test_reject_wrong_unit_or_uncomputed_receipt(self):
        forged=copy.deepcopy(self.report)
        forged['council']['handoffs'][1]['unit']='ms'
        self.assertIsNone(check_track(self.task,forged))
        forged=copy.deepcopy(self.report)
        forged['council']['steps'][0]['result']['receipt']['source']='fixture'
        self.assertIsNone(check_track(self.task,forged))

    def test_reject_fractional_ticks_and_bad_endpoints(self):
        self.assertIsNone(check_track({**self.task,'tick_ms':101},self.report))
        self.assertIsNone(check_track({**self.task,'end_deg':81},self.report))


if __name__ == '__main__':
    unittest.main()
