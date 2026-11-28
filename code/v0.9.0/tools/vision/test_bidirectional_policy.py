"""Synthetic regression tests, no real gameplay or holdout labels."""
import json,sys,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
import bidirectional_policy as b
import active_policy as a
import freshness_policy as f
import holdout_policy as h
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research'))
import prepare_bidirectional as prep
import evaluate_bidirectional as ev

class OCR:
    def decode(self,im):return {'text':{10:'100',20:'90',30:'100'}.get(int(im[100,130,0]))}

def frame(code,receipt=None):
    z=np.zeros((540,960,3),np.uint8);z[100:110,130:140,0]=code
    if receipt is not None:z[460:470,130+receipt*20:140+receipt*20]=[231,187,88]
    return z

def record(y,seq):return dict(label=y,rgb_sha256=seq)

class Tests(unittest.TestCase):
    def setUp(self):
        self.pre=frame(10);self.good=frame(20,1);self.fail=frame(30,0)
        self.receipt=f.Receipt();self.receipt.templates={f.receipt_key(self.good):1,f.receipt_key(self.fail):0};self.ocr={'shop':OCR(),'bag':OCR()}
    def test_pre_unchanged(self):
        for sc in b.SCENARIOS:self.assertTrue(np.array_equal(prep.transform(self.pre,self.good,0,sc),self.pre))
    def test_header_only(self):
        z=prep.transform(self.good,self.fail,1,'header_swap');self.assertTrue(np.array_equal(z[h.ROI],self.fail[h.ROI]));self.assertEqual(f.receipt_key(z),f.receipt_key(self.good));self.assertFalse(np.array_equal(z,self.good))
    def test_receipt_only(self):
        z=prep.transform(self.good,self.fail,1,'receipt_swap');self.assertTrue(np.array_equal(z[h.ROI],self.good[h.ROI]));self.assertEqual(f.receipt_key(z),f.receipt_key(self.fail));self.assertTrue(np.array_equal(prep.transform(self.good,self.fail,3,'receipt_swap'),self.good))
    def test_joint_both_directions(self):
        for own,other in [(self.good,self.fail),(self.fail,self.good)]:
            self.assertTrue(np.array_equal(prep.transform(own,other,1,'joint_swap'),other))
            self.assertTrue(np.array_equal(prep.transform(own,other,3,'full_post_swap'),other))
    def test_ambiguous_oracle(self):
        rows=[record(y,['a','b','c','d']) for y in (0,1)];o=ev.oracle(rows)
        self.assertEqual(o['views']['both']['forced_error_bound'],.5);self.assertEqual(o['views']['both']['zero_error_coverage_bound'],0);self.assertAlmostEqual(o['adaptive_cost_bounds'][0],.2)
    def test_query_rescue(self):
        rows=[record(y,['a','b',str(y),'d']) for y in (0,1)];self.assertAlmostEqual(ev.path_bound(rows,(.03,.08)),.03);self.assertAlmostEqual(ev.path_bound(rows,(.25,.25)),.2)
    def test_conditional_second_query(self):
        rows=[record(0,['a','b','unique','1']),record(0,['a','b','amb','0']),record(1,['a','b','amb','1'])]
        self.assertAlmostEqual(ev.path_bound(rows,(.03,.08)),.03+2*.08/3)
    def test_reject_tampered_values(self):
        with self.assertRaises(ValueError):b.load_values([])
    def test_full_workflow(self):
        # Two synthetic groups, 4 original trials, each with 5 paired variants.
        img={0:self.pre,1:self.good,2:self.fail,3:self.pre,4:frame(20),5:frame(30)}
        train=[(str(i),y,g,(0,3,4 if y else 5,4 if y else 5)) for g in range(3) for i,y in enumerate((0,1))]
        models,fits,tables=f.build(train,self.ocr,self.receipt,lambda i:img[i]);fits=b.load_values(json.loads(json.dumps(tables)));self.assertEqual(len(fits),16)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=root/'raw';raw.mkdir();paths={};truth=[]
            for g in range(2):
                for y in (0,1):
                    sid=f'{g*2+y+1:032x}';p=raw/sid;p.mkdir();seq=[self.pre.copy(),(self.good if y else self.fail).copy(),frame(20 if y else 30),frame(20 if y else 30)]
                    for i,z in enumerate(seq):z[5:8,5:8]=g+10;Image.fromarray(z).save(p/(b.NAMES[i]+'.png'))
                    paths[sid]=tuple(p/(n+'.png') for n in b.NAMES);truth.append(dict(sample_id=sid,pair_id=str(g),context={'index':g},regime='clean',truth={'true_outcome':bool(y)}))
            stress=root/'stress';meta=prep.materialize(raw,stress,{},truth,paths);self.assertEqual(meta['rows'],20)
            data,_=b.public_rows(stress,b.STRESS_SCHEMA,20);mp=a.rows(stress/'private/mapping.jsonl');lookup={t['sample_id']:t for t in truth};labels={r['sample_id']:dict(**r,label=int(lookup[r['source_id']]['truth']['true_outcome']),group=lookup[r['source_id']]['context']['index'],regime='clean') for r in mp}
            pred=root/'pred';rep=b.predict(data,pred,models,fits,json.dumps(tables).encode(),{},set());self.assertEqual(rep['rows'],1280)
            rows=a.rows(pred/'predictions.jsonl');self.assertTrue(all('scenario' not in r and 'label' not in r for r in rows));m,c,g=ev.evaluate(rows,labels);self.assertEqual((len(m),len(c),len(g)),(320,640,320))
            oracles={sc:ev.oracle([r for r in labels.values() if r['scenario']==sc]) for sc in b.SCENARIOS};oracles['pooled_hidden_scenario']=ev.oracle(list(labels.values()));ev.check_oracles(m,oracles)
            self.assertEqual(len(ev.paired_bootstrap(c)),72);self.assertEqual(oracles['pooled_hidden_scenario']['views']['both']['forced_error_bound'],.4)
            rows[0]['final_key'][0]='0'*64
            with self.assertRaisesRegex(ValueError,'observation key'):ev.evaluate(rows,labels)
    def test_materialized_reverification(self):
        import test_active_bidirectional_validator as fixtures
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=root/('active_bidirectional_'+'a'*32);raw.mkdir();_,truth=fixtures.fixture(raw)
            ar=prep.audit.validate(raw,1);data,_=b.public_rows(raw,b.RAW_SCHEMA,20)
            stress=root/'stress';meta=prep.materialize(raw,stress,ar,truth,dict(data))
            ar2,lookup,_,effects=ev.verify_data(root,stress,meta,1);self.assertEqual(ar,ar2);self.assertEqual(len(lookup),100);self.assertEqual(len(effects),10)
            files,_=b.public_rows(stress,b.STRESS_SCHEMA,100);p=files[0][1][1];z=a.rgb(p).copy();z[0,0,0]^=1;Image.fromarray(z).save(p)
            with self.assertRaisesRegex(ValueError,'transformed RGB mismatch'):ev.verify_data(root,stress,meta,1)
    def test_bad_pair(self):
        with self.assertRaisesRegex(ValueError,'symmetric pair'):prep.pairs([dict(pair_id='x')])

if __name__=='__main__':unittest.main(verbosity=2)
