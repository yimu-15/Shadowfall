"""Synthetic unit tests; never reads experiment data."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import json
import numpy as np
import calibration as c


def fixture():
    groups=[]; keys=[]; y=[]; s=[]
    for g in range(15):
        for j in range(19):
            labels=[0,0] if j<9 else [1,1] if j<18 else [0,1,0,1]
            for label in labels:
                groups.append(str(g)); keys.append((f'{g}:{j}',f'{g}:{j}')); y.append(label)
                s.append(.1 if j<9 else .9 if j<18 else .5)
    return groups,keys,np.array(y),np.array(s)

class Tests(unittest.TestCase):
    def test_folds(self):
        g,k,y,s=fixture(); f=c.build_folds(g,k,y)
        self.assertEqual(list(np.bincount(f)),[120]*5)
        self.assertTrue(all(len(set(f[np.array(g)==i]))==1 for i in set(g)))
        self.assertTrue(np.array_equal(f,c.build_folds(g,k,y)))
    def test_wrong_group_count(self):
        g,k,y,s=fixture(); g[0]='other'
        with self.assertRaises(ValueError): c.build_folds(g,k,y)
    def test_cross_group_endpoint(self):
        g,k,y,s=fixture(); k[40]=k[0]
        with self.assertRaises(ValueError): c.build_folds(g,k,y)
    def test_context_roi(self):
        a=np.zeros((540,960,3),dtype=np.uint8); z=a.copy(); z[200,200]=1
        self.assertEqual(c.context_key(a),c.context_key(z)); z[50,50]=1
        self.assertNotEqual(c.context_key(a),c.context_key(z))
    def test_probability_contract(self):
        with self.assertRaises(ValueError): c.raw_prob([1.1],'probability_uncalibrated')
        with self.assertRaises(ValueError): c.raw_prob([float('nan')],'decision_margin')
        np.testing.assert_array_equal(c.raw_prob([0,1],'probability_uncalibrated'),[0,1])
        np.testing.assert_allclose(c.raw_prob([0],'decision_margin'),[.5])
    def test_methods_oof(self):
        g,k,y,s=fixture(); f=c.build_folds(g,k,y)
        for kind,score in [('probability_uncalibrated',s),('decision_margin',(s-.5)*10)]:
            for method in c.METHODS:
                with self.subTest(method=method,kind=kind):
                    p,params=c.crossfit(score,y,f,k,method,kind)
                    self.assertEqual(len(p),600); self.assertEqual(len(params),5)
                    self.assertTrue(all(z['fit_count']==480 and z['eval_count']==120 for z in params))
                    self.assertTrue(np.isfinite(p).all()); self.assertTrue(np.all((p>=0)&(p<=1)))
                    seen={}
                    for key,v in zip(k,p): self.assertEqual(seen.setdefault(key,v),v)
                    self.assertAlmostEqual(c.metrics(y,p)[0]['accuracy'],.95)
    def test_held_out_labels_not_used_to_fit(self):
        g,k,y,s=fixture(); f=c.build_folds(g,k,y); changed=y.copy(); changed[f==0]=1-changed[f==0]
        for method in c.METHODS:
            a,_=c.crossfit(s,y,f,k,method,'probability_uncalibrated'); b,_=c.crossfit(s,changed,f,k,method,'probability_uncalibrated')
            np.testing.assert_array_equal(a[f==0],b[f==0])
    def test_inconsistent_scores_fail(self):
        g,k,y,s=fixture(); f=c.build_folds(g,k,y); s[0]=.2
        with self.assertRaises(ValueError): c.crossfit(s,y,f,k,'platt','probability_uncalibrated')
    def test_risk_ties(self):
        y=np.array([0,1,0,1]); p=np.array([.1,.9,.5,.5]); a,curve=c.risk_curve(y,p)
        self.assertEqual([r['accepted'] for r in curve],[2,4]); self.assertAlmostEqual(a,.125)
        self.assertEqual(curve[-1]['risk'],.25)
    def test_constant_and_extreme_scores(self):
        y=np.array([0,1]*4); s=np.zeros(8)
        for m in c.METHODS:
            fn,_=c.fit_calibrator(m,s,y,'probability_uncalibrated'); p=fn(s)
            self.assertTrue(np.isfinite(p).all()); self.assertTrue(np.isfinite(c.metrics(y,p)[0]['nll']))
    def test_source_metric_mismatch(self):
        ids=['a','b']; keys=[('a','a'),('b','b')]; y=np.array([0,1])
        metric={'score_type':'probability_uncalibrated','accuracy':1.,'auroc':1.,'confusion_matrix':[[1,0],[0,1]],'brier_uncalibrated':.01}
        rows=[{'sample_id':'a','prediction':0,'score':.1},{'sample_id':'b','prediction':1,'score':.9}]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'pred.jsonl'; path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            np.testing.assert_array_equal(c.load_scores(path,ids,keys,y,metric),[.1,.9])
            metric['accuracy']=.5
            with self.assertRaises(ValueError): c.load_scores(path,ids,keys,y,metric)
    def test_source_brier_lossless_float32(self):
        # Same dtype and reduction as historical sklearn; JSON restores values as float64.
        y=np.array([0,1,0,1]*150); original=np.array([.1,.9,.5,.5]*150,dtype=np.float32)
        expected=float(c.brier_score_loss(y,original)); s=np.array(json.loads(json.dumps(original.tolist())))
        info=c.audit_source_brier(y,s,expected)
        self.assertTrue(info['float32_roundtrip_exact']); self.assertIsNotNone(info['matched_arithmetic'])
        self.assertEqual(info['sklearn_float32_lossless'],expected)
        if abs(info['numpy_float64']-expected)>=1e-10:
            self.assertEqual(info['matched_arithmetic'],'sklearn_float32_lossless')
        np.testing.assert_array_equal(s,original.astype(np.float64))
    def test_source_brier_real_mismatch_rejected(self):
        y=np.array([0,1,0,1]*150); s=np.array([.1,.9,.5,.5]*150,dtype=np.float32).astype(np.float64)
        expected=float(c.brier_score_loss(y,s.astype(np.float32)))
        with self.assertRaisesRegex(ValueError,'source Brier mismatch'):
            c.audit_source_brier(y,s,expected+1e-5)
    def test_source_brier_no_lossy_cast(self):
        y=np.array([0,1]); s=np.array([.123456789123,.987654321987])
        expected=float(np.mean((s-y)**2)); info=c.audit_source_brier(y,s,expected)
        self.assertFalse(info['float32_roundtrip_exact']); self.assertIsNone(info['sklearn_float32_lossless'])
        with self.assertRaises(ValueError): c.audit_source_brier(y,s,expected+1e-8)
    def test_metrics(self):
        m,r,curve=c.metrics(np.array([0,1]),np.array([.5,.5])); self.assertAlmostEqual(m['brier'],.25); self.assertAlmostEqual(m['nll'],np.log(2)); self.assertEqual(m['ece10'],0); self.assertEqual(m['entropy_bits'],1); self.assertEqual(m['aurc_tie_block'],.5)

if __name__=='__main__': unittest.main(verbosity=2)
