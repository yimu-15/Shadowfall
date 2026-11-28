import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import risk_decision as r
import calibration as c

def fixture():
    y=[]; keys=[]; groups=[]; base=[]
    for g in range(15):
        for j in range(19):
            labels=[0,0] if j<9 else [1,1] if j<18 else [0,1,0,1]
            for lab in labels:
                y.append(lab); keys.append((f'{g}:{j}',f'{g}:{j}')); groups.append(str(g)); base.append(.01 if j<9 else .99 if j<18 else .5)
    p={f'{n}__{m}':np.array(base) for n in r.MODELS for m in r.METHODS}
    return np.array(y),keys,groups,p

class Tests(unittest.TestCase):
    def test_point_bayes(self):
        p=np.array([0,.1,.3,.5,.95,.98,1.]); np.testing.assert_array_equal(r.decision(p,p,5,1,.2),[0,0,2,2,2,1,1])
    def test_reject_ties(self):
        p=np.array([.25,.5,.75]); np.testing.assert_array_equal(r.decision(p,p,1,1,.25),[2,2,2])
    def test_forced_cost(self):
        p=np.array([.5,.8,.9]); np.testing.assert_array_equal(r.decision(p,p,5,1,.2,False),[0,0,1])
    def test_interval_worst_case(self):
        np.testing.assert_array_equal(r.decision([.97,.95,.01],[.99,.99,.3],5,1,.2),[1,2,2])
    def test_invalid_interval_cost(self):
        for lo,hi,fp in [([.9],[.1],5),([np.nan],[1],5),([0],[1],0),([-1],[1],5)]:
            with self.assertRaises(ValueError): r.decision(lo,hi,fp,1,.2)
    def test_empirical_oracle(self):
        y,k,g,p=fixture(); bound,mixed=r.oracle(y,k,5,1,.2); self.assertAlmostEqual(bound,.02); self.assertEqual(mixed.sum(),60)
        bound,_=r.oracle(y,k,5,1,1.); self.assertAlmostEqual(bound,.05)
    def test_zero_coverage(self):
        m=r.summarize(np.array([0,1]),np.array([2,2]),5,1,.2,np.array([True,True])); self.assertIsNone(m['selective_error']); self.assertEqual(m['coverage'],0); self.assertEqual(m['mean_cost'],.2)
    def test_metrics(self):
        m=r.summarize(np.array([0,1,0,1]),np.array([1,0,2,1]),5,1,.2,np.array([False]*4)); self.assertEqual((m['fp'],m['fn'],m['rejected']),(1,1,1)); self.assertAlmostEqual(m['mean_cost'],1.55); self.assertAlmostEqual(m['selective_error'],2/3)
    def test_grid_and_group_counts(self):
        y,k,g,p=fixture(); rows,ctx,primary=r.evaluate_grid(y,k,g,p); self.assertEqual((len(rows),len(ctx),len(primary)),(160,2400,10)); self.assertTrue(all(m['regret']>=0 for m in rows)); self.assertEqual(set(primary),set(r.POLICIES)); np.testing.assert_array_equal(primary['interval_raw_iso'],primary['hist_raw_bayes'])
    def test_same_observation_different_score_rejected(self):
        y,k,g,p=fixture(); p['histogram_lr__raw'][0]=.3
        with self.assertRaises(ValueError): r.evaluate_grid(y,k,g,p)
    def test_same_observation_different_action_rejected(self):
        with self.assertRaises(ValueError): r.validate_actions([0,1],[('a','b')]*2)
    def test_oof_join(self):
        ids=['a','b']; fold=np.array([0,0]); keys=[('a','b')]*2
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'oof.jsonl'; rows=[{'sample_id':i,'fold':0,'probability':.5} for i in ids[::-1]]
            path.write_text(''.join(json.dumps(x)+'\n' for x in rows)); np.testing.assert_array_equal(r.verify_oof(path,ids,fold,[.5,.5],keys),[.5,.5])
            rows[0]['probability']=.6; path.write_text(''.join(json.dumps(x)+'\n' for x in rows))
            with self.assertRaises(ValueError): r.verify_oof(path,ids,fold,[.5,.5],keys)
    def test_fold_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'folds.jsonl'; path.write_text(json.dumps({'sample_id':'a','fold':1,'group_digest':'g'})+'\n')
            with self.assertRaises(ValueError): r.verify_fold_file(path,['a'],['g'],[0])
    def test_end_to_end_output(self):
        y,k,g,p=fixture(); f=c.build_folds(g,k,y); ids=[str(i) for i in range(len(y))]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out'
            with patch.object(r,'load_inputs',return_value=(ids,y,k,g,f,p,{})):
                report=r.run(Path(tmp),out)
                self.assertEqual((out/'COMPLETE').read_text().strip(),r.PROTOCOL); self.assertFalse(report['test_accessed']); self.assertFalse(report['private_accessed']); self.assertEqual(len(report['results']),160)
                self.assertEqual(len((out/'primary_decisions.jsonl').read_text().splitlines()),600)
                with self.assertRaises(FileExistsError): r.run(Path(tmp),out)
if __name__=='__main__': unittest.main(verbosity=2)
