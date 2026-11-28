import sys,tempfile,unittest
from pathlib import Path
import numpy as np
import freshness_policy as f
import active_policy as a
import structured_policy as s
import holdout_policy as h
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research'))
import evaluate_freshness as ev

# Simulated RGB and deterministic test OCR; not real game data.
class OCR:
    def decode(self,im):
        return {'text':{10:'100',20:'90',30:'100'}.get(int(im[10,10,0]))}

def frame(code,receipt=None):
    z=np.zeros((540,960,3),np.uint8); z[10:20,10:20,0]=code
    if receipt is not None:z[460:470,130+receipt*20:140+receipt*20]=[231,187,88]
    return z

class Tests(unittest.TestCase):
    def setUp(self):
        self.pre=frame(10);self.good=frame(20,1);self.fail=frame(30,0)
        self.r=f.Receipt();self.r.templates={f.receipt_key(self.good):1,f.receipt_key(self.fail):0}
        self.ocr={'shop':OCR(),'bag':OCR()}
    def score(self,variant,images):
        m=f.Evidence(self.ocr,self.r,variant);v=object.__new__(a.Revealed);v.images=dict(enumerate(images));v.hashes={i:a.sha(z.tobytes()) for i,z in v.images.items()};return m.prob(v)
    def test_near_replay(self):
        z=self.pre.copy();z[0,0,0]=1;self.assertTrue(f.near_replay(self.pre,z));self.assertEqual(self.score('near',[self.pre,z]),.5);self.assertEqual(self.score('exact',[self.pre,z]),0)
    def test_large_difference(self):self.assertFalse(f.near_replay(self.pre,self.good))
    def test_clean_receipts(self):
        self.assertEqual(self.score('strict_zero',[self.pre,self.good]),1);self.assertEqual(self.score('strict_zero',[self.pre,self.fail]),0)
    def test_stale_header(self):
        z=frame(30,1);self.assertEqual(self.score('near',[self.pre,z]),0);self.assertEqual(self.score('receipt',[self.pre,z]),.5);self.assertEqual(self.score('strict_zero',[self.pre,z,frame(20)]),1)
    def test_zero_without_receipt(self):
        self.assertEqual(self.score('receipt',[self.pre,self.pre,frame(30)]),0);self.assertEqual(self.score('strict_zero',[self.pre,self.pre,frame(30)]),.5)
    def test_conflict(self):self.assertEqual(self.score('strict_zero',[self.pre,self.good,frame(30)]),.5)
    def test_receipt_fit(self):
        imgs=[self.pre,self.good,self.fail];d=[(str(i),y,i,(0,1 if y else 2,0,0)) for i in range(3) for y in (0,1)];r=f.Receipt().fit(d,lambda i:imgs[i]);self.assertEqual(r.templates,self.r.templates)
    def test_receipt_missing_class(self):
        with self.assertRaises(ValueError):f.Receipt().fit([('x',1,0,(0,1,0,0))],lambda i:[self.pre,self.good][i])
    def test_lazy(self):
        log=[];m=f.Evidence(self.ocr,self.r,'strict_zero');r=a.execute((0,1,2,3),m,'reject',a.COSTS[0],reader=lambda i:(log.append(i),[self.pre,self.good,self.fail,self.fail][i])[1]);self.assertEqual(log,[0,1]);self.assertEqual(r['action'],1)
    def test_full_grid(self):
        img={0:self.pre,1:self.good,2:self.fail,3:self.pre,4:frame(20),5:frame(30)}
        train=[(str(i),y,g,(0,3,4 if y else 5,4 if y else 5)) for g in range(3) for i,y in enumerate((0,1))]
        models,fits,tables=f.build(train,self.ocr,self.r,lambda i:img[i]);self.assertEqual(len(tables),16)
        data=[('a'*32,(0,1,4,4)),('b'*32,(0,2,5,5))];truth={sid:{'truth':{'true_outcome':i==0},'context':{'index':i},'regime':'clean'} for i,(sid,_) in enumerate(data)}
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out';r=f.predict(data,out,models,fits,tables,{},set(),lambda i:img[i]);rows=a.rows(out/'predictions.jsonl');self.assertEqual(r['rows'],640);m,c,g=ev.evaluate(rows,truth);self.assertEqual((len(m),len(c),len(g)),(320,640,320));self.assertTrue((out/'PREDICTIONS_FROZEN').exists());self.assertNotIn('label',rows[0]);rows[0]['spent']+=1
            with self.assertRaisesRegex(ValueError,'query cost'):ev.evaluate(rows,truth)

if __name__=='__main__':unittest.main(verbosity=2)
