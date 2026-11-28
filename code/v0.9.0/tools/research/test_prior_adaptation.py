"""Synthetic tests only; no rendered gameplay or independent test labels."""
import unittest,json
import evaluate_prior_adaptation as b
import replay_prior as p
import test_constraints as tc

def fixture(perfect=False):
    out=[]
    for g in range(3):
        for j in range(25):
            x=str(j%5==0) if perfect else 'b';out.append((j,g,dict(initial=('i',),bag=('i',x),shop=('i','s'),both=('i',x,'s'))))
    return out

class Tests(unittest.TestCase):
    def test_known_prior(self):
        rr=fixture();t=b.fit(rr,p.COSTS[0],p.specs()['uniform_p0.1']);self.assertEqual(t['initial'][('i',)]['action'],'failure');self.assertAlmostEqual(t['initial'][('i',)]['value'],.1)
        t=b.fit(rr,p.COSTS[0],p.specs()['uniform_p0.5']);self.assertEqual(t['initial'][('i',)]['action'],'reject')
    def test_perfect_query(self):
        rr=fixture(True);vs=p.specs()['uniform_p0.5'];t=b.fit(rr,p.COSTS[0],vs);self.assertEqual(t['initial'][('i',)]['action'],'bag');self.assertAlmostEqual(t['initial'][('i',)]['value'],.03);self.assertEqual(b.gate_fit(rr,t,p.COSTS[0],vs)[0],'active')
    def test_gate(self):
        rr=fixture(True);vs=p.specs()['uniform_p0.5'];t=b.fit(rr,p.COSTS[2],vs);self.assertEqual(b.gate_fit(rr,t,p.COSTS[2],vs)[0],'reject');self.assertEqual(b.execute(rr[0][2],t,'active_gate','reject'),(2,0,0,0))
    def test_support(self):
        rr=[x for x in fixture(True) if x[1]==0];t=b.fit(rr,p.COSTS[0],p.specs()['uniform_p0.5']);self.assertEqual(t['initial'][('i',)]['action'],'reject')
    def test_robust(self):
        rr=fixture();t=b.fit(rr,p.COSTS[0],p.specs()['uniform_joint_robust']);self.assertEqual(t['initial'][('i',)]['action'],'reject')
    def test_unseen(self):
        rr=fixture();t=b.fit(rr,p.COSTS[0],p.specs()['uniform_p0.5']);self.assertEqual(b.execute(dict(initial=('new',)),t,'active'),(2,0,0,1))
    def test_raw_projection(self):
        d=tc.make();t=b.m.Templates.fit(d);h=[b.encode(z,t) for z in d];b.check_projection(h,'raw_action_fields','constraint_vector');b.check_projection(h,'constraint_vector','conjunctive')
    def test_legacy(self):
        d=tc.make();proto,f,tr,te=next(b.e.folds(d));t=b.m.Templates.fit(tr);train=[(z,b.encode(z,t)) for z in tr];orig=b.m.fit([b.e.encode(z,t) for z in tr])
        for rep in b.m.REPS:
            rr=[(b.stratum(z),z['group'],h[rep]) for z,h in train]
            for ci,c in enumerate(p.COSTS):
                for active,policy in [(True,'uniform_active'),(False,'uniform_static')]:
                    tab=b.fit(rr,c,p.specs()['uniform_p0.2'],active)
                    for s,entries in tab.items():
                        for h,x in entries.items():self.assertEqual(x['action'],orig[rep,policy,ci][s][h]['action']);self.assertAlmostEqual(x['value'],orig[rep,policy,ci][s][h]['value'])
    def test_grid(self):
        d=tc.make();spec={'uniform_p0.2':p.specs()['uniform_p0.2'],'uniform_p0.5':p.specs()['uniform_p0.5']}
        # Synthetic exact-state identifiers stand in for RGB hashes, never real screenshots.
        rgb={}
        for z in d:
            x=json.dumps([z['request'],z['states'][0],z['states'][1],z['states'][2]],sort_keys=True);y=json.dumps(z['states'][3],sort_keys=True);q=json.dumps(z['states'][4],sort_keys=True)
            rgb[z['sid']]=dict(initial=(x,),bag=(x,y),shop=(x,q),both=(x,y,q))
        n,met,ctx,strata,gates,rows=b.grid(d,rgb=rgb,specs=spec,cost_ids=(0,),progress=False)
        self.assertEqual((n,len(met),len(ctx),len(strata),len(gates)),(144000,120,720,3000,340))
        for x in met:self.assertEqual(x['samples'],1200);self.assertEqual(x['tp']+x['tn']+x['fp']+x['fn']+x['rejected'],1200)
        oo,part=b.oracle_rows(rows,spec,(0,));self.assertEqual((len(oo),len(part)),(36,72));idx={(x['protocol'],x['rep'],x['prior']):x['risk'] for x in oo}
        for x in met:self.assertLessEqual(idx[x['protocol'],x['rep'],x['prior']],x['risk']+1e-7)

if __name__=='__main__':unittest.main(verbosity=2)
