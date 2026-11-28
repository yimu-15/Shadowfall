import unittest,sys,tempfile,json
from pathlib import Path
import numpy as np
import robust_policy as r
import active_policy as a
import bidirectional_policy as b
import freshness_policy as f
from test_bidirectional_policy import OCR,frame
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research'))
import evaluate_robust as ev

def row(y,g,sc,i,ba,sh,bo):return dict(source_id=str(g)+str(y),label=y,group=g,scenario=sc,history={'initial':[i],'bag':[i,ba],'shop':[i,sh],'both':[i,ba,bo]})
class Tests(unittest.TestCase):
    def test_vertices(self):
        self.assertTrue(np.allclose(r.vertices(r.NOMINAL,1),np.eye(5)));self.assertTrue(np.allclose(r.vertices(r.NOMINAL,.5).sum(axis=1),1))
    def test_nominal_vs_robust(self):
        rows=[row(int(sc=='original'),g,sc,'x','a','b','c') for g in range(3) for sc in b.SCENARIOS];nom=r.solve(rows,(.25,.25),(.98,.005,.005,.005,.005),0);rob=r.solve(rows,(.25,.25),r.NOMINAL,1)
        self.assertEqual(nom['initial']['x',]['action'],'success');self.assertEqual(rob['initial']['x',]['action'],'reject')
    def test_query(self):
        rows=[row(y,g,sc,'x',str(y),'b',str(y)) for y in (0,1) for g in range(3) for sc in b.SCENARIOS];t=r.solve(rows,(.03,.08),r.NOMINAL,1);self.assertEqual(t['initial']['x',]['action'],'bag');self.assertAlmostEqual(t['initial']['x',]['value'],.03)
    def test_second_query(self):
        rows=[row(y,g,sc,'x','a','b',str(y)) for y in (0,1) for g in range(3) for sc in b.SCENARIOS];t=r.solve(rows,(.03,.08),r.NOMINAL,1);self.assertEqual(t['initial']['x',]['action'],'bag');self.assertEqual(t['bag']['x','a']['action'],'shop');self.assertAlmostEqual(t['initial']['x',]['value'],.11)
    def test_support(self):
        t=r.solve([row(1,0,'original','x','a','b','c')],(.01,.01),r.NOMINAL,0);self.assertEqual(t['initial']['x',]['action'],'reject')
    def test_unseen_lazy(self):
        m=f.ObservedModel(f.Evidence({'shop':OCR(),'bag':OCR()},f.Receipt(),'receipt'));images=[frame(10),frame(10),frame(20),frame(30)];seen=[]
        def reader(i):seen.append(i);return images[i]
        z=r.execute(tuple(range(4)),m,'robust50',0,{s:{} for s in a.VIEWS},reader=reader);self.assertEqual(seen,[0,1]);self.assertEqual(z['action'],2)
    def test_history_prefix(self):
        m=f.ObservedModel(f.Evidence({'shop':OCR(),'bag':OCR()},f.Receipt(),'receipt'));images=[frame(10),frame(10),frame(20),frame(30)];h=r.histories(tuple(range(4)),m,lambda i:images[i]);self.assertEqual(h['initial'],h['shop'][:1]);self.assertEqual(h['bag'],h['both'][:2])
    def test_train_counts(self):
        rows=[row(y,g,sc,'x','a','b','c')|{'source_id':f'{g}-{y}-{i}'} for g in range(6) for y in (0,1) for i in range(10) for sc in b.SCENARIOS];r.validate_train(rows);self.assertEqual(len(r.freeze_tables(rows)),28)
        with self.assertRaises(ValueError):r.validate_train(rows[:-1])
    def test_aggregation(self):
        truth={};rows=[]
        for g in range(2):
            for sc in b.SCENARIOS:
                for y in (0,1):
                    sid=f'{g}-{sc}-{y}';hashes=[sid+str(i) for i in range(4)];truth[sid]=dict(label=y,group=g,scenario=sc,rgb_sha256=hashes)
                    for ci in range(4):
                        for p in r.POLICIES:rows.append(dict(sample_id=sid,policy=p,cost_id=ci,action=2,queries=[],spent=0,reads=[0,1],initial_key=hashes[:2],final_key=hashes[:2]))
        m,c=ev.aggregate(rows,truth);self.assertEqual((len(m),len(c)),(180,360));self.assertEqual(len(ev.mixtures(m)),180);self.assertEqual(len(ev.worst(m)),144);self.assertEqual(len(ev.bootstrap(c)),48);self.assertTrue(all(abs(z['mean_total_cost']-.2)<1e-12 for z in m))
        rows[0]['final_key']=['bad'];
        with self.assertRaises(ValueError):ev.aggregate(rows,truth)
    def test_predict_then_evaluate(self):
        images={0:frame(10),1:frame(10),2:frame(20),3:frame(30),4:frame(30),5:frame(20)}
        receipt=f.Receipt();model=f.ObservedModel(f.Evidence({'shop':OCR(),'bag':OCR()},receipt,'receipt'))
        class Legacy:
            def pick(self,stage,key,allowed):return 0
        train=[]
        for g in range(6):
            for y in (0,1):
                paths=(0,1,2 if y else 3,5 if y else 4)
                hist=r.histories(paths,model,lambda i:images[i])
                for i in range(10):
                    for sc in b.SCENARIOS:train.append(dict(source_id=f'{g}-{y}-{i}',label=y,group=g,scenario=sc,history=hist))
        tables=r.freeze_tables(train);data=[];truth={}
        for g in range(2):
            for sc in b.SCENARIOS:
                for y in (0,1):
                    sid=f'{g}-{sc}-{y}';paths=(0,1,2 if y else 3,5 if y else 4);data.append((sid,paths));truth[sid]=dict(label=y,group=g,scenario=sc,rgb_sha256=[a.sha(images[i].tobytes()) for i in paths])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'pred';report=r.predict(data,out,model,tables,{ci:Legacy() for ci in range(4)},{},set(),lambda i:images[i]);self.assertEqual(report['rows'],720)
            predictions=a.rows(out/'predictions.jsonl');self.assertTrue(all('label' not in x and 'scenario' not in x for x in predictions));m,c=ev.aggregate(predictions,truth);self.assertEqual((len(m),len(c)),(180,360));self.assertEqual(report['prediction_sha256'],a.sha((out/'predictions.jsonl').read_bytes()))
if __name__=='__main__':unittest.main(verbosity=2)
