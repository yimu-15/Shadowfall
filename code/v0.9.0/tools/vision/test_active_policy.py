import tempfile,unittest
from pathlib import Path
import numpy as np
import active_policy as a

class Fixed:
    def prob(self,v): return .5 if len(v.images)==2 else .99

def synthetic():
    # Artificial RGB fixtures only. Six disjoint contexts, two totals,
    # five regimes and two labels. Pixel cues are intentionally simple.
    data=[]; images={}
    for g in range(6):
        for total in (5,10):
            for mode in range(5):
                for y in (0,1):
                    sid=f'{len(data)+1:032x}'; paths=tuple(f'{sid}/{i}' for i in range(4))
                    pre=np.full((18,32,3),30+g,np.uint8); pre[0,0]=[g,total,0]
                    fresh=pre.copy(); fresh[2:10,4:16]=240 if y else 5
                    # clean differs; stale queries exactly replay pre.
                    for i,ok in enumerate((False,mode==0,mode in (0,1,2),mode in (0,1,3))): images[paths[i]]=fresh.copy() if ok else pre.copy()
                    data.append((sid,y,g,paths))
    return data,images

class Tests(unittest.TestCase):
    def test_terminal(self):
        self.assertEqual([a.terminal(p) for p in (0,.5,1)],[0,2,1]); self.assertEqual(a.terminal(.2),2)
    def test_cost(self): self.assertEqual([a.loss(x,y) for x,y in [(1,0),(0,1),(2,0),(1,1)]],[5,1,.2,0])
    def test_no_query_reads(self):
        paths=tuple(range(4)); seen=[]
        def read(i): seen.append(i); return np.full((18,32,3),i,np.uint8)
        r=a.execute(paths,Fixed(),'reject',(.03,.08),reader=read); self.assertEqual(seen,[0,1]); self.assertEqual(r['queries'],[])
    def test_single_query_reads(self):
        seen=[]
        def read(i): seen.append(i); return np.full((18,32,3),i,np.uint8)
        r=a.execute(tuple(range(4)),Fixed(),'always_shop',(.03,.08),reader=read); self.assertEqual(seen,[0,1,3]); self.assertEqual(r['spent'],.08)
    def test_no_reverse(self):
        v=a.Revealed(tuple(range(4)),lambda i:np.full((18,32,3),i,np.uint8)); v.query('shop')
        with self.assertRaises(ValueError): v.query('bag')
    def test_unrevealed(self):
        v=a.Revealed(tuple(range(4)),lambda i:np.full((18,32,3),i,np.uint8))
        with self.assertRaises(ValueError): v.feature(2)
    def test_value_high_cost_stops(self):
        p={k:.5 for k in a.VIEWS}; st={k:a.bin_state(.5,tuple([True]*(1 if k=='initial' else 2 if k!='both' else 3))) for k in a.VIEWS}
        v=a.ValuePolicy([(0,p,st),(1,p,st)],(.25,.25),True); self.assertEqual(v.choose('initial',st['initial'],(0,1,2)),0)
    def test_value_low_cost_queries(self):
        p=dict(initial=.5,bag=.99,shop=.5,both=.99); st={k:a.bin_state(p[k],(True,)) for k in a.VIEWS}
        v=a.ValuePolicy([(1,p,st)],(.03,.08),True); self.assertEqual(v.choose('initial',st['initial'],(0,1,2)),1)
    def test_random_observation_consistency(self):
        rng=(np.random.default_rng(2),{}); rd=lambda i:np.full((18,32,3),i,np.uint8)
        x=a.execute(tuple(range(4)),Fixed(),'random',(.03,.08),rng=rng,reader=rd); y=a.execute(tuple(range(4)),Fixed(),'random',(.03,.08),rng=rng,reader=rd); self.assertEqual(x,y)
    def test_replay_prior(self):
        data,im=synthetic(); train=[(a.full_views(r,im.__getitem__),r[1]) for r in data if r[2]!=5]; m=a.Learner().fit(train)
        r=next(r for r in data if r[2]==5 and im[r[3][0]].tobytes()==im[r[3][1]].tobytes()); self.assertEqual(m.prob(a.Revealed(r[3],im.__getitem__)),.5)
    def test_inner_group_fit(self):
        data,im=synthetic(); train=[(r,a.full_views(r,im.__getitem__)) for r in data if r[2]!=5]; result=a.train_oof(train); self.assertEqual(len(result),100)
    def test_complete(self):
        data,im=synthetic()
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out'; r=a.run(data,out,{},im.__getitem__); self.assertEqual(len(r['results']),44); self.assertTrue((out/'COMPLETE').is_file()); self.assertEqual(len(a.rows(out/'decisions.jsonl')),5280)
            for row in a.rows(out/'decisions.jsonl'): self.assertEqual(row['reads'],[0,1]+[2 if q=='bag' else 3 for q in row['queries']])
    def test_zero_coverage(self):
        r=a.summarize([dict(action=2,label=0,queries=[],spent=0)]); self.assertIsNone(r['selective_error']); self.assertEqual(r['mean_total_cost'],.2)

if __name__=='__main__': unittest.main(verbosity=2)
