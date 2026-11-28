import unittest
import numpy as np
import replay_prior as m

def rows(perfect=False):
    return [('0',j,{'initial':('i',),'bag':('i',str(j%5==0) if perfect else 'b'),'shop':('i','s'),'both':('i',str(j%5==0) if perfect else 'b','s')}) for j in range(25)]

class Tests(unittest.TestCase):
    def test_weights(self):
        for v in m.specs().values():
            self.assertTrue(np.all(v>=0));np.testing.assert_allclose(v.sum(axis=1),1)
    def test_ambiguity(self):
        for z in m.partition(rows()):self.assertEqual(z['forced_error'],.2);self.assertEqual(z['zero_error_coverage'],0)
    def test_perfect_bag(self):
        r=rows(True);p=m.weights(.5,m.UNIFORM);z=m.oracle(m.build(r,m.COSTS[0]),p[None,:]);self.assertAlmostEqual(z['risk'],.03);self.assertAlmostEqual(z['base_success_recall'],1);self.assertAlmostEqual(z['risk'],m.known_dp(r,m.COSTS[0],p))
    def test_prior(self):
        r=rows();p=m.weights(.1,m.UNIFORM);self.assertAlmostEqual(m.oracle(m.build(r,m.COSTS[0]),p[None,:])['risk'],.1)
    def test_robust(self):
        r=rows();z=m.oracle(m.build(r,m.COSTS[0]),m.specs()['uniform_joint_robust']);self.assertAlmostEqual(z['risk'],.2)
    def test_fold_partition(self):
        r=rows();r=[(str(j%5==0),j,h) for _,j,h in r];self.assertAlmostEqual(m.oracle(m.build(r,m.COSTS[0]),m.specs()['uniform_p0.2'])['risk'],0)
    def test_inclusive_threshold(self):
        self.assertAlmostEqual(.03+.4*.425,.2);self.assertAlmostEqual(.06+.4*.35,.2)
if __name__=='__main__':unittest.main(verbosity=2)
