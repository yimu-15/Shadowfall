import json,sys,tempfile,unittest
from pathlib import Path
import numpy as np
import holdout_policy as h
import active_policy as a
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research'))
import evaluate_active_holdout as ev

class Unknown:
    last=[]
    def prob(self,v): return .5
class Stop:
    def choose(self,*args):return 0

def fixture():
    pre=np.full((540,960,3),37,np.uint8); post=pre.copy(); post[96:132,124:824]=99
    return pre,post

class Tests(unittest.TestCase):
    def test_original(self):
        pre,post=fixture(); self.assertIs(h.perturb(post,pre,1,'original'),post)
    def test_near_replay(self):
        pre,_=fixture(); out=h.perturb(pre,pre,1,'near_replay'); self.assertEqual(np.count_nonzero(out!=pre),1); self.assertTrue(np.array_equal(out[h.ROI],pre[h.ROI])); self.assertEqual(pre[0,0,0],37)
    def test_fresh_unchanged(self):
        pre,post=fixture(); self.assertIs(h.perturb(post,pre,1,'near_replay'),post)
    def test_stale_header(self):
        pre,post=fixture(); post[200,200]=100; out=h.perturb(post,pre,1,'stale_initial_header'); self.assertTrue(np.array_equal(out[h.ROI],pre[h.ROI])); self.assertTrue(np.array_equal(out[200,200],post[200,200])); self.assertIs(h.perturb(post,pre,3,'stale_initial_header'),post)
    def test_bag_occlusion(self):
        pre,post=fixture(); out=h.perturb(post,pre,2,'bag_header_occluded'); self.assertTrue(np.all(out[h.ROI]==[29,41,53])); self.assertTrue(np.all(post[h.ROI]==99))
    def test_combined(self):
        pre,post=fixture(); self.assertTrue(np.array_equal(h.perturb(post,pre,3,'combined_header_fault')[h.ROI],pre[h.ROI])); self.assertTrue(np.all(h.perturb(post,pre,2,'combined_header_fault')[h.ROI]==[29,41,53]))
    def test_lazy(self):
        pre,post=fixture(); log=[]; paths=tuple(range(4)); rd=h.SampleReader(paths,lambda p:(log.append(p),pre if p==0 else post)[1]); rd.scenario='combined_header_fault'; r=a.execute(paths,Unknown(),'reject',a.COSTS[0],reader=rd); self.assertEqual(log,[0,1]);self.assertEqual(r['reads'],[0,1])
    def test_grid_and_evaluator(self):
        pre,post=fixture(); data=[('a'*32,(0,1,2,3)),('b'*32,(0,1,2,3))]; vals=[({'value_sequential':Stop(),'value_guarded':Stop()},'reject') for _ in a.COSTS]; truth={sid:{'truth':{'true_outcome':i==0},'context':{'index':0},'regime':'clean'} for i,(sid,_) in enumerate(data)}
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'pred'; r=h.predict(data,out,Unknown,vals,[],{},set(),lambda p:pre if p==0 else post)
            rows=a.rows(out/'predictions.jsonl'); self.assertEqual(r['rows'],360);self.assertTrue((out/'PREDICTIONS_FROZEN').is_file());self.assertNotIn('label',rows[0]); self.assertEqual(a.sha((out/'predictions.jsonl').read_bytes()),r['predictions_sha256'])
            m,c,g=ev.evaluate(rows,truth);self.assertEqual((len(m),len(c),len(g)),(180,180,180)); self.assertAlmostEqual(next(x['mean_total_cost'] for x in m if x['policy']=='reject'),.2)
            rows[0]['spent']+=1
            with self.assertRaisesRegex(ValueError,'query cost'):ev.evaluate(rows,truth)
    def test_reject_train_overlap(self):
        pre,post=fixture(); vals=[({'value_sequential':Stop(),'value_guarded':Stop()},'reject') for _ in a.COSTS]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'pred';
            with self.assertRaisesRegex(ValueError,'overlap'):h.predict([('a'*32,(0,1,2,3))],out,Unknown,vals,[],{}, {a.sha(pre.tobytes())},lambda p:pre if p==0 else post)
            self.assertFalse((out/'PREDICTIONS_FROZEN').exists())

if __name__=='__main__':unittest.main(verbosity=2)
