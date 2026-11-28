import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi.testclient import TestClient
from test_live_semantic import engine, png, ACT
import frozen_semantic as f
import live_semantic as live
import semantic_api as api

class Tests(unittest.TestCase):
    def setUp(self):
        self.clock = [0]
        self.app = api.create_app(engine(),capacity=2,ttl=10,clock=lambda:self.clock[0])
        self.c = TestClient(self.app); self.c.__enter__(); self.addCleanup(self.c.__exit__,None,None,None)
        self.image = png()

    def start(self, **kw):
        r=self.c.post('/v1/sessions',json={'action':ACT,**kw});self.assertEqual(r.status_code,201,r.text);return r.json()

    def frame(self, st, frame=None, data=None, media='image/png'):
        return self.c.put('/v1/sessions/'+st['session_id']+'/frames/'+(frame or st['next_frame']),content=self.image if data is None else data,headers={'content-type':media})

    def get(self,st):return self.c.get('/v1/sessions/'+st['session_id'])
    def delete(self,st):return self.c.delete('/v1/sessions/'+st['session_id'])

    def test_health(self):
        d=self.c.get('/health').json();self.assertEqual((d['sessions'],d['capacity'],d['protocol'],d['freeze_sha256']),(0,2,api.VERSION,live.FREEZE_SHA))
    def test_full_path(self):
        st=self.start();tok={2:'i',3:'b',4:'s'}
        with patch.object(f.PublicEvidence,'token',lambda _,j,r:tok[j]):
            while st['state']=='waiting':
                r=self.frame(st);self.assertEqual(r.status_code,200,r.text);st=r.json()
        self.assertEqual((st['action'],st['frames'],st['bag_queries'],st['shop_queries']), (1,['pre_bag','pre_shop','post_shop','inspect_bag','refresh_shop'],1,1))
        self.assertAlmostEqual(st['observation_cost'],.14);self.assertEqual(self.get(st).json(),st)
        self.assertEqual(self.delete(st).json()['state'],'done');self.assertEqual(self.get(st).status_code,404)
    def test_real_feature(self):
        st=self.start();e=self.app.state.registry.engine;s=e.start(ACT)
        while st['state']=='waiting':
            a=s.submit(st['next_frame'],self.image);st=self.frame(st).json()
            self.assertEqual((st['state'],st['next_frame'],st['action'],st['frames']),(a.state,a.next_frame,a.action,list(a.frames)))
    def test_order(self):
        st=self.start();self.assertEqual(self.frame(st,'pre_shop').status_code,409);self.assertEqual(self.get(st).json(),st)
        self.assertEqual(self.frame(st,'invalid').status_code,422);self.assertEqual(self.get(st).json(),st)
    def test_payload(self):
        for v in ({'cost_id':True},{'cost_id':'0'},{'action':{'type':'buy','payload':{'shop_row':False}}},{'label':1},{'policy':'missing'}):
            self.assertEqual(self.c.post('/v1/sessions',json={'action':ACT,**v}).status_code,422)
        self.assertEqual(self.c.post('/v1/sessions',content=b'bad',headers={'content-type':'application/json'}).status_code,422)
    def test_body_limits(self):
        st=self.start();self.assertEqual(self.frame(st,data=b'x'*(live.FRAME_LIMIT+1)).status_code,413)
        self.assertEqual(self.c.post('/v1/sessions',content=b'x'*(api.JSON_LIMIT+1),headers={'content-type':'application/json'}).status_code,413)
        # No Content-Length: streamed body still bounded.
        r=self.c.post('/v1/sessions',content=iter([b'x'*5000,b'y'*5000]),headers={'content-type':'application/json'})
        self.assertEqual(r.status_code,413)
        self.assertEqual(self.get(st).json(),st)
    def test_invalid_image(self):
        st=self.start()
        for data in (b'x',png((2,2)),png(fmt='JPEG')):self.assertEqual(self.frame(st,data=data).status_code,422)
        self.assertEqual(self.frame(st,media='text/plain').status_code,415);self.assertEqual(self.get(st).json(),st)
    def test_capacity(self):
        a=self.start();b=self.start();self.assertEqual(self.c.post('/v1/sessions',json={'action':ACT}).status_code,503)
        self.delete(a);self.start();self.assertEqual(self.c.get('/health').json()['sessions'],2)
    def test_cancel(self):
        st=self.start();st=self.frame(st).json();d=self.delete(st).json();self.assertEqual((d['state'],d['action'],d['observation_cost']),('cancelled',None,.03));self.assertEqual(self.get(st).status_code,404)
    def test_ttl(self):
        a=self.start();self.clock[0]=5;b=self.start();self.clock[0]=10
        self.assertEqual(self.get(a).status_code,404);self.assertEqual(self.get(b).status_code,200)
        self.clock[0]=20;self.assertEqual(self.c.get('/health').json()['sessions'],0)
    def test_isolation(self):
        a,b=self.start(),self.start();self.assertNotEqual(a['session_id'],b['session_id']);self.frame(a);self.assertEqual(self.get(b).json(),b)
    def test_duplicate_parallel(self):
        a=self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes=list(pool.map(lambda _:self.frame(a).status_code,range(2)))
        self.assertEqual(sorted(codes),[200,409]);self.assertEqual(self.get(a).json()['frames'],['pre_bag'])
    def test_inference_error(self):
        st=self.start();st=self.frame(st).json();st=self.frame(st).json()
        with patch.object(f.PublicEvidence,'token',side_effect=RuntimeError('synthetic fault')):self.assertEqual(self.frame(st).status_code,500)
        self.assertEqual(self.get(st).json()['state'],'error');self.assertIsNone(self.get(st).json()['action'])
    def test_constant(self):
        st=self.start(rep='constant',policy='reject');self.assertEqual((st['action'],st['state'],st['frames']),(2,'done',[]));self.assertEqual(self.frame(st,'pre_bag').status_code,409)
if __name__=='__main__':unittest.main(verbosity=2)
