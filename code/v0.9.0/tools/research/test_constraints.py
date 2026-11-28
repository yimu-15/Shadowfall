"""Synthetic tests, not rendered-game results."""
import unittest,copy,hashlib
import numpy as np
import evaluate_constraints as e
from evaluate_constraints import m,v,old

def keys(state):
    return {k:hashlib.sha256(repr(x).encode()).hexdigest() for k,x in m.annotations(state).items()}

def base(x,y,k):
    g0,g1=x['gold'],y['gold'];h0,h1=x['player_hp']/100,y['player_hp']/100
    sem=old.gold_relation(g0,g1,k) if k in ('buy','sell') else old.hp_relation(h0,h1) if k=='use_potion' else 'consistent' if x['inventory_items']!=y['inventory_items'] or x['equipped_weapon']!=y['equipped_weapon'] or x['equipped_armor']!=y['equipped_armor'] else 'unchanged'
    if k in ('equip','use_potion') and g1!=g0:sem='other'
    return dict(gold_before=g0,gold_after=g1,hp_before=h0,hp_after=h1,conditioned=sem,generic='changed' if x!=y else 'unchanged')

def make():
    data=[]
    for g in range(6):
        for k in v.ACTIONS:
            for l in range(2):
                x,slot=v.fixture(g,l,k)
                for mode in v.MODES:
                    for arm in v.ARMS:
                        y=v.intervention_state(x,k,slot,arm)
                        states=[x,x,y if mode=='clean' else x,x if v.persistent(mode,'inspect_bag') else y,x if v.persistent(mode,'refresh_shop') else y]
                        data.append(dict(sid=str(len(data)),group=g,kind=k,layout=l,mode=mode,arm=arm,label=int(arm=='success'),request=v.action(k,l),states=states,base={i:base(x,states[i],k) for i in (2,3,4)},bag_keys={i:keys(states[i]) for i in (1,3)}))
    return data

class Tests(unittest.TestCase):
    def test_truth_table(self):
        self.assertEqual(m.AND(m.S,m.U),m.U);self.assertEqual(m.AND(m.V,m.U),m.V);self.assertEqual(m.AND(m.S,m.S),m.S)
    def test_all_arms(self):
        for k in v.ACTIONS:
            for l in range(2):
                x,slot=v.fixture(0,l,k)
                for arm in v.ARMS:
                    y=v.intervention_state(x,k,slot,arm);c=m.constraints(v.action(k,l),base(x,y,k),m.annotations(x),m.annotations(y))
                    self.assertEqual(m.AND(*c),m.S if arm=='success' else m.V,(k,l,arm,c))
    def test_missing(self):
        x,slot=v.fixture(0,0,'buy');y=v.expected_state(x,'buy',slot,True);ev=base(x,y,'buy')
        self.assertEqual(m.constraints(v.action('buy',0),ev,m.annotations(x),None),(m.S,m.U))
        b=m.annotations(y);b['row7']=None;self.assertEqual(m.constraints(v.action('buy',0),ev,m.annotations(x),b),(m.S,m.U))
    def test_gear_target(self):
        x,slot=v.fixture(0,0,'equip');y=v.intervention_state(x,'equip',slot,'wrong')
        self.assertEqual(m.constraints(v.action('equip',0),base(x,y,'equip'),m.annotations(x),m.annotations(y)),(m.V,m.V))
    def test_cap(self):
        x,slot=v.fixture(0,1,'use_potion');y=v.expected_state(x,'use_potion',slot,True)
        self.assertEqual(m.constraints(v.action('use_potion',1),base(x,y,'use_potion'),m.annotations(x),m.annotations(y)),(m.S,m.S))
    def test_template_support(self):
        z=make()[0];t=m.Templates.fit([z]);self.assertTrue(all(x is None for x in t.decode(z['bag_keys'][1]).values()))
        z2=copy.deepcopy(z);z2['group']=1;t=m.Templates.fit([z,z2]);self.assertEqual(t.decode(z['bag_keys'][1]),m.annotations(z['states'][1]))
        z2['states'][1]['inventory_items'][0]='wrong';t=m.Templates.fit([z,z2]);self.assertIsNone(t.decode(z['bag_keys'][1])['row0'])
    def test_crop(self):
        x=np.zeros((540,960,3),dtype=np.uint8);y=x.copy();y[182,130]=255
        k0,k1=m.bag_keys(x),m.bag_keys(y);self.assertNotEqual(k0['row0'],k1['row0']);self.assertTrue(all(k0[k]==k1[k] for k in k0 if k!='row0'))
    def test_split(self):
        d=make();fs=list(e.folds(d));self.assertEqual(len(fs),34)
        for p,f,tr,te in fs:
            self.assertEqual((len(tr),len(te)),{'loco':(1000,200),'loao':(900,300),'joint':(750,50)}[p]);self.assertFalse({x['sid'] for x in tr}&{x['sid'] for x in te})
            if p=='joint':self.assertFalse({x['kind'] for x in tr}&{x['kind'] for x in te});self.assertFalse({x['group'] for x in tr}&{x['group'] for x in te})
    def test_lazy(self):
        reads=[];feat={2:{'generic':'changed'},3:{'generic':'unchanged'},4:{'generic':'changed'}}
        def read(i):reads.append(i);return feat[i]
        tab={s:{} for s in m.rel.STAGES};out=m.execute(read,'generic','fixed_bag',0,tab);self.assertEqual(reads,[2,3]);self.assertEqual(out['action'],2)
        reads.clear();out=m.execute(read,'generic','always_failure',0,None);self.assertEqual(reads,[]);self.assertEqual(out['action'],0)
    def test_full_grid(self):
        rows,tables,out=e.evaluate(make(),progress=False);e.extras(out)
        self.assertEqual((rows,len(tables),len(out['metrics']),len(out['context_metrics']),len(out['contrast_metrics']),len(out['paired_bootstrap'])),(460800,34,384,2304,1536,336))
        for z in out['metrics']:
            self.assertEqual(z['samples'],1200);self.assertEqual(z['positives'],240);self.assertEqual(z['tp']+z['tn']+z['fp']+z['fn']+z['rejected'],1200)
            if z['policy']=='always_failure':self.assertAlmostEqual(z['mean_total_cost'],.2)
        for z in out['contrast_metrics']:self.assertEqual((z['samples'],z['positives']),(480,240))
        self.assertEqual(len(out['decoder']),480)

if __name__=='__main__':unittest.main(verbosity=2)
