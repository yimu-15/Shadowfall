"""Synthetic regression only: no actual game frames."""
import unittest
from collections import Counter
import numpy as np
import evaluate_relational as e
import relational_policy as m
import active_policy as a

class OCR:
    def decode(self,im):return {'text':str(int(im[0,0,0])+5000)}


def image(gold,qs=None,receipt=None):
    im=np.zeros((540,960,3),np.uint8);im[0,0,0]=gold
    # Fake gold header mask distinguishes OCR cache entries.
    im[97:100,125:128+gold%100]=[231,187,88]
    if qs is not None:
        for i,q in enumerate(qs):im[180+30*i:184+30*i,128:136+q*4]=[224,223,206]
    if receipt is not None:im[460:464,130:138+receipt*8]=[231,187,88]
    return im


class Tests(unittest.TestCase):
    def test_delta(self):
        self.assertEqual(m.delta(4990,5000,10),10);self.assertEqual(m.delta(1,1,1),0);self.assertEqual(m.delta(2,0,1),'other');self.assertEqual(m.delta(None,0,1),'unknown')
    def test_template(self):
        q=[1,0,0,0,0,0,0,0];im=image(20,q);t=m.Templates.fit([('bag',im,q,g) for g in (1,2)])
        self.assertEqual(t.quantities(im),q);self.assertIsNone(t.quantities(image(20,[5]+q[1:]))[0])
    def test_ambiguous_template(self):
        im=image(20,[1]*8);t=m.Templates.fit([('bag',im,[1]*8,0),('bag',im,[2]*8,1)]);self.assertEqual(t.quantities(im),[None]*8)
    def test_support(self):
        im=image(20,[1]*8);t=m.Templates.fit([('bag',im,[1]*8,0)]*4);self.assertEqual(t.quantities(im),[None]*8)
    def test_zero_not_failure(self):
        im=image(20,[1]*8);model=m.Model({'shop':OCR(),'bag':OCR()},m.Templates());z=model.token({0:im,2:im},2,'gold');self.assertEqual(z,'[0]')
    def test_lazy(self):
        im=image(20);model=m.Model({'shop':OCR(),'bag':OCR()},m.Templates());seen=[]
        def read(i):seen.append(i);return im
        z=m.execute(tuple(range(5)),model,'gold','reject_all',0,reader=read);self.assertEqual(seen,[0,1,2]);self.assertEqual(z['action'],2)
        seen.clear();z=m.execute(tuple(range(5)),model,'gold','fixed_both',0,reader=read);self.assertEqual(seen,list(range(5)));self.assertAlmostEqual(z['spent'],.11)
    def test_receipt(self):
        im=image(20,receipt=1);t=m.Templates.fit([('receipt',im,1,g) for g in (0,1)]);self.assertEqual(t.receipt(im),1);self.assertIsNone(t.receipt(image(20)))
    def test_full_grid(self):
        before=image(20,[1,0,0,0,0,0,0,0]);after=image(10,[2,0,0,0,0,0,0,0]);post0=image(20,receipt=0);post1=image(10,receipt=1)
        frames={};data=[]
        st=lambda gold,q:dict(gold=gold,inventory_items=['health_potion']+['rusted_blade']*11,inventory_quantities=[q]+[1]*11)
        for g in range(6):
            for l in range(3):
                for mode in m.MODES:
                    for y in (0,1):
                        sid=f'{g}-{l}-{mode}-{y}';paths=tuple((sid,i) for i in range(5));b=st(5020,1);c=st(5010,2) if y else b
                        state=[b,b,c if mode=='clean' else b,b if e.cf.persistent(mode,'inspect_bag') else c,b if e.cf.persistent(mode,'refresh_shop') else c]
                        imgs=[before,before,(post1 if y else post0) if mode=='clean' else before,after if state[3] is not b else before,after if state[4] is not b else before]
                        frames.update(zip(paths,imgs));data.append(dict(sid=sid,group=g,layout=l,mode=mode,label=y,paths=paths,state=state))
        records,tables,parts,oracle,decoder=e.run_cv(data,{'shop':OCR(),'bag':OCR()},frames.__getitem__)
        self.assertEqual((len(records),len(tables),len(parts),len(oracle),len(decoder)),(23040,6,96,192,11));self.assertEqual(len(e.aggregate(records,('rep','policy','cost_id'))),128)
        for z in e.aggregate(records,('rep','policy','cost_id')):
            if z['policy']=='reject_all':self.assertAlmostEqual(z['mean_total_cost'],.2)
        self.assertTrue(all(x['solver_status']==0 for x in oracle))
        self.assertTrue(all(len(x['train_groups'])==5 and x['group'] not in x['train_groups'] for x in tables))

if __name__=='__main__':unittest.main(verbosity=2)
