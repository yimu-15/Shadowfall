import unittest
import evaluate_missingness as e
import missingness_policy as m

def entry(action='reject',groups=2,interval=(1.,1.)):
    return dict(action=action,groups=groups,posterior_interval=interval)

class Tests(unittest.TestCase):
    def setUp(self):
        self.h=('[0,null]','[10,"unknown"]');self.c=('[0,null]','[10]');self.fine={'bag':{self.h:entry()}};self.base={'bag':{self.c:entry('success',5)}}
    def choose(self,method):return m.choose(method,'bag',self.h,self.fine,self.base)[0]
    def test_projection(self):
        self.assertEqual(m.coarse('bag',self.h),self.c);self.assertEqual(m.coarse('both',self.h+('[0]',)),self.c+('[0]',))
    def test_supported(self):self.assertEqual(self.choose('supported_backoff'),'success')
    def test_unseen(self):
        self.fine['bag'].clear();self.assertEqual(self.choose('supported_backoff'),'reject');self.assertEqual(self.choose('sensitivity_backoff'),'success')
    def test_conditional_conflict(self):
        self.fine['bag'][self.h]=entry(interval=(.8,1.));self.assertEqual(self.choose('naive_backoff'),'success');self.assertEqual(self.choose('supported_backoff'),'reject');self.assertEqual(self.choose('sensitivity_backoff'),'reject')
    def test_sensitivity(self):
        self.fine['bag'].clear();self.base['bag'][self.c]=entry('success',5,(.97,.99));self.assertEqual(self.choose('sensitivity_backoff'),'reject');self.assertAlmostEqual(m.tilt(.5,2),2/3)
    def test_known_conflict(self):
        for v in ('0','1','"other"'):
            h=(self.h[0],'[10,'+v+']');self.assertEqual(m.choose('naive_backoff','bag',h,self.fine,self.base)[0],'reject')
    def test_keep_query(self):
        self.fine['bag'][self.h]=entry('shop');self.assertEqual(self.choose('naive_backoff'),'shop')
    def test_lazy(self):
        seen=[];fine={'initial':{(self.h[0],):entry('bag',5)},**self.fine};base={'initial':{},**self.base};tokens={'initial':self.h[0],'bag':self.h[1]}
        def reveal(s):seen.append(s);return tokens[s]
        z=m.execute('supported_backoff',fine,base,reveal,(.03,.08));self.assertEqual(seen,['initial','bag']);self.assertEqual(z['action'],1);self.assertEqual(z['spent'],.03)
    def test_cost(self):
        z=e.summary([dict(action=1,label=0,queries=['bag'],spent=.03,cost_id=0),dict(action=2,label=1,queries=[],spent=0,cost_id=0)]);self.assertAlmostEqual(z['mean_total_cost'],2.615);self.assertAlmostEqual(z['mean_inclusive_cost'],2.645)
if __name__=='__main__':unittest.main(verbosity=2)
