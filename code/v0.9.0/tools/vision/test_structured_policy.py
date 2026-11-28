import tempfile,unittest
from pathlib import Path
import numpy as np
import cv2
import active_policy as a
import structured_policy as s
from test_active_policy import synthetic

# Synthetic rendered OpenCV text, not a claim about actual Godot font rendering.
GOLD=(231,187,88)
def frame(text,panel='shop',base=61,im=None,step=18):
    if im is None: im=np.zeros((540,960,3),np.uint8); im[:]=(29,41,53)
    prefix='SHOP' if panel=='shop' else 'BAG'
    cv2.putText(im,prefix,(124,2*base),cv2.FONT_HERSHEY_SIMPLEX,.65,GOLD,1,cv2.LINE_8)
    x=124+cv2.getTextSize(prefix,cv2.FONT_HERSHEY_SIMPLEX,.65,1)[0][0]+12
    for ch in text:
        cv2.putText(im,ch,(x,2*base),cv2.FONT_HERSHEY_SIMPLEX,.65,GOLD,1,cv2.LINE_8);x+=step
    return im

def atlas(panel,mixed=False,single=False,step=18):
    im=np.zeros((540,960,3),np.uint8); im[:]=(29,41,53)
    for i in range(11):frame(('' if i==10 else s.MIXED[i] if mixed else str(i) if single else str(i)*4),panel,15+22*i,im,step)
    return im

class MockEvidence:
    def prob(self,v):
        self.last=[]
        for i in sorted(v.images):
            if i and not v.replay(i):return 1. if v.images[i][4,5,0]>100 else 0.
        return .5

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.ocr={p:s.PanelOCR(atlas(p),atlas(p,single=True)) for p in ('shop','bag')}
    def test_digits(self):
        for p in self.ocr:self.ocr[p].check(atlas(p,True))
    def test_unseen_values(self):
        for n in ('2037','109','9','999999','2100','2090'):
            self.assertEqual(self.ocr['shop'].decode(frame(n))['text'],n)
    def test_touching_digits(self):
        repeated=atlas('shop',step=10)
        m=s.crop(repeated,15+22*4)
        prefix=s.crop(atlas('shop',single=True,step=10),15+22*10)
        cut=int(np.flatnonzero(prefix.any(axis=0))[-1])+1
        self.assertLess(len(s.segments(m[:,cut:])),4)
        ocr=s.PanelOCR(repeated,atlas('shop',single=True,step=10))
        ocr.check(atlas('shop',mixed=True,step=10))
        self.assertEqual(ocr.decode(frame('4444',step=10))['text'],'4444')
    def test_invalid_single_atlas(self):
        with self.assertRaises(ValueError):s.PanelOCR(atlas('shop'),np.zeros((540,960,3),np.uint8))
    def test_wrong_panel(self): self.assertIsNone(self.ocr['bag'].decode(frame('1234','shop'))['text'])
    def test_occlusion(self): self.assertIsNone(self.ocr['shop'].decode(np.zeros((540,960,3),np.uint8))['text'])
    def test_missing_digits(self): self.assertIsNone(self.ocr['shop'].decode(frame(''))['text'])
    def view(self,before,post,bag=None,shop=None):
        imgs=[before,post,bag,shop];v=a.Revealed(tuple(range(4)),lambda i:imgs[i]);
        if bag is not None:v.query('bag')
        if shop is not None:v.query('shop')
        return v
    def test_replay_abstain(self):
        pre=frame('2100');m=s.GoldEvidence(self.ocr);self.assertEqual(m.prob(self.view(pre,pre.copy())),.5)
    def test_price_delta(self):
        pre=frame('2100');m=s.GoldEvidence(self.ocr);self.assertEqual(m.prob(self.view(pre,pre.copy(),frame('2090','bag'))),1.)
    def test_zero_delta_fresh(self):
        pre=frame('2100');m=s.GoldEvidence(self.ocr);self.assertEqual(m.prob(self.view(pre,pre.copy(),frame('2100','bag'))),0.)
    def test_conflict(self):
        pre=frame('2100');m=s.GoldEvidence(self.ocr);fresh=frame('2100');fresh[0,0]=1
        self.assertEqual(m.prob(self.view(pre,pre.copy(),frame('2090','bag'),fresh)),.5)
    def test_unexpected_delta(self):
        pre=frame('2100');m=s.GoldEvidence(self.ocr);self.assertEqual(m.prob(self.view(pre,pre.copy(),frame('2080','bag'),frame('2090'))),.5)
    def test_lazy(self):
        pre=frame('2100');images=[pre,pre.copy(),frame('2090','bag'),frame('2090')];seen=[]
        def read(i):seen.append(i);return images[i]
        r=a.execute(tuple(range(4)),s.GoldEvidence(self.ocr),'confidence_bag',(.03,.08),reader=read);self.assertEqual(r['action'],1);self.assertEqual(seen,[0,1,2])
    def test_guard_support_and_gain(self):
        st={k:a.bin_state(.5,(True,)) for k in a.VIEWS};p=dict(initial=.5,bag=1.,shop=.5,both=1.)
        rows=[(g,1,p,st) for g in range(3)];self.assertEqual(s.GuardedValue(rows,(.03,.08)).choose('initial',st['initial'],(0,1,2)),1)
        self.assertEqual(s.GuardedValue(rows[:2],(.03,.08)).choose('initial',st['initial'],(0,1,2)),0)
        self.assertEqual(s.GuardedValue(rows,(.25,.25)).choose('initial',st['initial'],(0,1,2)),0)
    def test_complete(self):
        data,images=synthetic()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out';report=s.run(data,out,{},MockEvidence,images.__getitem__);self.assertEqual(len(report['results']),52);self.assertEqual(len(a.rows(out/'decisions.jsonl')),6240);self.assertEqual(len(a.rows(out/'view_diagnostics.jsonl')),480);self.assertTrue((out/'COMPLETE').is_file())
            for r in a.rows(out/'decisions.jsonl'):self.assertEqual(r['reads'],[0,1]+[2 if q=='bag' else 3 for q in r['queries']])

if __name__=='__main__':unittest.main(verbosity=2)
