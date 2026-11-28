import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from test_live_semantic import engine,png,ACT
import semantic_api as api
import frozen_semantic as f
import stress_semantic_api as s

class Tests(unittest.TestCase):
    def setUp(self):
        self.c=TestClient(api.create_app(engine(bag='success')))
        self.c.__enter__(); self.addCleanup(self.c.__exit__,None,None,None)
        self.addCleanup(patch.stopall)
        patch.object(f.PublicEvidence,'token',lambda _,j,r:{2:'i',3:'b',4:'s'}[j]).start()
        frames=['pre_bag','pre_shop','post_shop','inspect_bag']; image=png()
        self.case=dict(sample_id='test',action=ACT,frames=frames,data={k:image for k in frames},result=(1,1,0,1),cost=.06)
    def test_one(self):
        r=s.one(self.c,self.case); self.assertEqual((r['action'],r['frames'],r['requests']),(1,4,5));self.assertEqual(self.c.get('/health').json()['sessions'],0)
    def test_parallel(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as p: rows=list(p.map(lambda _:s.one(self.c,self.case),range(8)))
        self.assertEqual(len({r['session_id'] for r in rows}),8);self.assertEqual(self.c.get('/health').json()['sessions'],0)
    def test_bad_path(self):
        with self.assertRaises(RuntimeError):s.one(self.c,{**self.case,'frames':['pre_shop']})
        self.assertEqual(self.c.get('/health').json()['sessions'],0)
    def test_wrong_decision(self):
        with self.assertRaises(RuntimeError):s.one(self.c,{**self.case,'result':(0,1,0,1)})
        self.assertEqual(self.c.get('/health').json()['sessions'],0)
    def test_summary(self):
        r=dict(action=1,frames=4,requests=5,engine_ns=1000000,decision_ns=2000000,complete_ns=3000000)
        d=s.summarize([r,r],1000000000);self.assertEqual((d['sessions_per_second'],d['frames'],d['requests'],d['complete_ms']['p50']),(2,8,10,3))
    def test_probes(self):
        # Real registry behavior through ASGI. Patch only test transport and provenance check.
        from contextlib import nullcontext
        with patch.object(s,'client',lambda *a:nullcontext(self.c)),patch.object(s,'health',lambda c: c.get('/health').json()):
            out=s.probes('test',self.case)
        self.assertEqual(len(out),16); self.assertEqual(self.c.get('/health').json()['sessions'],0)
if __name__=='__main__':unittest.main(verbosity=2)
