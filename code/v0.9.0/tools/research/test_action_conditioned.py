import unittest
import numpy as np
import evaluate_action_conditioned as ev
import action_conditioned_policy as m

class Tests(unittest.TestCase):
    def test_gold(self):
        self.assertEqual(m.gold_relation(100,90,'buy'),'consistent')
        self.assertEqual(m.gold_relation(100,105,'sell'),'consistent')
        self.assertEqual(m.gold_relation(100,90,'sell'),'other')
        self.assertEqual(m.gold_relation(100,100,'buy'),'unchanged')
        self.assertEqual(m.gold_relation(None,90,'buy'),'unknown')
    def test_hp(self):
        im=np.zeros((540,960,3),np.uint8)
        im[64:70,22:122]=[180,79,92]
        self.assertAlmostEqual(m.hp_fraction(im),100/286)
        self.assertIsNone(m.hp_fraction(np.zeros_like(im)))
        self.assertEqual(m.hp_relation(.70,1.),'consistent')
        self.assertEqual(m.hp_relation(.25,.60),'consistent')
        self.assertEqual(m.hp_relation(.25,.80),'other')
        self.assertEqual(m.hp_relation(.70,.70),'unchanged')
    def test_equip(self):
        x=np.zeros((540,960,3),np.uint8);y=x.copy()
        y[190,520]=1
        self.assertEqual(m.equip_relation(x,y,'bag'),'consistent')
        self.assertEqual(m.equip_relation(x,y,'shop'),'unchanged')
    def test_footer(self):
        class OCR:
            def gold(self,im,panel):return 100
        x=np.zeros((540,960,3),np.uint8);y=x.copy();y[470,200]=255
        e=m.evidence(x,y,'shop','buy',OCR(),True)
        self.assertEqual(e['generic'],'unchanged')
    def test_receipts(self):
        def row(g,y,k):return dict(group=g,label=y,mode='clean',features={2:dict(receipt=k,pre_receipt=None)})
        rows=[row(0,1,'a'),row(1,1,'a'),row(0,0,'b'),row(1,1,'b'),row(0,1,'c')]
        self.assertEqual(m.fit_receipts(rows),{'a':1})
    def test_lazy(self):
        reads=[]
        def read(j):
            reads.append(j);return dict(conditioned='unchanged',receipt=None,pre_receipt=None)
        out=m.execute(read,'conditioned','reject_all',0,None,{})
        self.assertEqual(reads,[2]);self.assertEqual(out['action'],2)
    def test_grid(self):
        data=[]
        modes=('clean','transient','shop_persistent','bag_persistent','global_persistent')
        for g in range(6):
            for kind in m.ACTIONS:
                for l in range(2):
                    for mode in modes:
                        for label in (0,1):
                            features={}
                            for j in (2,3,4):
                                active=(j==2 and mode=='clean') or (j==3 and mode in ('clean','transient','shop_persistent')) or (j==4 and mode in ('clean','transient','bag_persistent'))
                                ch=active and label
                                features[j]=dict(gold=(-10 if kind=='buy' else 5 if kind=='sell' else 0) if ch else 0,conditioned='consistent' if ch else 'unchanged',generic='changed' if ch else 'unchanged',receipt=str(label) if j==2 and active else None,pre_receipt=None)
                            data.append(dict(sid=str(len(data)),group=g,kind=kind,layout=l,mode=mode,label=label,features=features))
        rs,tables=ev.evaluate(data)
        self.assertEqual(len(rs),184320);self.assertEqual(len(tables),10)
        self.assertEqual(len(ev.aggregate(rs,('protocol','rep','policy','cost_id'))),384)
        self.assertEqual(len(ev.aggregate(rs,('protocol','rep','policy','cost_id','kind'))),1536)
        selected=[z for z in ev.aggregate(rs,('protocol','rep','policy','cost_id')) if z['rep']=='conditioned_receipt' and z['policy']=='uniform_active' and z['cost_id']==0]
        self.assertEqual(len(selected),2)
        for z in selected:
            self.assertEqual(z['fp'],0);self.assertEqual(z['fn'],0);self.assertAlmostEqual(z['mean_total_cost'],.144)

if __name__=='__main__':unittest.main(verbosity=2)
