import unittest,json
import diagnose_robust as d
import numpy as np
from collections import Counter

# Balanced examples with known observation histories; no game data.
def rows(kind='reveal'):
    out=[]
    for sc in d.b.SCENARIOS:
        for g in range(3):
            for y in (0,1):
                z=str(y) if kind=='reveal' else 'x'
                out.append(dict(scenario=sc,group=g,label=y,history={'initial':['i'],'bag':['i','b'+z],'shop':['i','s'],'both':['i','b'+z,'t'+z]}))
    return out

class Tests(unittest.TestCase):
    def test_reveal(self):
        x=d.global_solve(rows(),(.03,.08),d.UNIFORM,0.)
        self.assertAlmostEqual(x['worst'],.03);self.assertAlmostEqual(x['equal_coverage'],1.);self.assertAlmostEqual(x['equal_queries'],1.)
    def test_ambiguous(self):
        x=d.global_solve(rows('ambiguous'),(.03,.08),d.r.NOMINAL,.5)
        self.assertAlmostEqual(x['worst'],.2);self.assertAlmostEqual(x['equal_coverage'],0.)
    def test_frontier(self):
        x=d.global_solve(rows('ambiguous'),(.03,.08),d.UNIFORM,0.,min_coverage=.5)
        self.assertAlmostEqual(x['worst'],.35);self.assertAlmostEqual(x['equal_coverage'],.5)
    def test_binary(self):
        x=d.global_solve(rows('ambiguous'),(.03,.08),d.UNIFORM,0.,deterministic=True,min_coverage=.5)
        self.assertAlmostEqual(x['worst'],.5);self.assertAlmostEqual(x['equal_coverage'],1.)
    def test_support(self):
        x=d.global_solve(rows(),(.03,.08),d.UNIFORM,0.,min_groups=4,min_coverage=.1)
        self.assertFalse(x['feasible'])
    def test_second_query(self):
        rs=rows()
        for x in rs:
            x['history']['bag']=['i','b'];x['history']['both']=['i','b',str(x['label'])]
        z=d.global_solve(rs,(.03,.08),d.UNIFORM,0.)
        self.assertAlmostEqual(z['worst'],.11);self.assertAlmostEqual(z['equal_queries'],2.)
    def test_coarsening(self):
        d.check_coarsening(rows(),rows('ambiguous'))
        with self.assertRaises(ValueError):d.check_coarsening(rows('ambiguous'),rows())
    def test_stats(self):
        s={x['stage']:x for x in d.partition_stats(rows())}
        self.assertEqual(s['initial']['forced_error'],.5);self.assertEqual(s['both']['forced_error'],0.)
    def test_rectangular_known_prior(self):
        z=d.rectangular(rows(),(.03,.08),d.UNIFORM,0.,1)
        self.assertAlmostEqual(z['worst'],.03)
    def test_full_grid(self):
        z=d.diagnose(rows(),rows('ambiguous'),rows())
        self.assertEqual([len(z[k]) for k in ('partitions','solutions','frontier','gaps')],[12,140,28,20])
        self.assertAlmostEqual(z['gaps'][0]['compression_gap'],.17)
    def test_global_fixed_prior(self):
        # Opposite direction depending on hidden scenario. Both terminal classes
        # remain consistent within each history, but global mixtures couple them.
        rs=rows()
        for x in rs:
            flip=x['scenario'] in ('joint_swap','full_post_swap');v=str(x['label']^flip)
            x['history']={'initial':[v],'bag':[v,'b'],'shop':[v,'s'],'both':[v,'b','t']}
        lp=d.global_solve(rs,(.03,.08),d.r.NOMINAL,.5);dm=d.global_solve(rs,(.03,.08),d.r.NOMINAL,.5,deterministic=True);rect=d.rectangular(rs,(.03,.08),d.r.NOMINAL,.5,1)
        self.assertLessEqual(lp['worst'],dm['worst']+1e-8);self.assertLessEqual(dm['worst'],rect['worst']+1e-8)
if __name__=='__main__':unittest.main(verbosity=2)
