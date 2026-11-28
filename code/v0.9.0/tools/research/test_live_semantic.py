"""Synthetic state tests; optional actual frozen table parity without RGB or labels."""
import unittest,io,json,os
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import numpy as np
import live_semantic as l
import frozen_semantic as f

ACT={'type':'buy','payload':{'shop_row':0}}

def png(size=(960,540),fmt='PNG'):
    buf=io.BytesIO();Image.new('RGB',size,(25,37,48)).save(buf,format=fmt);return buf.getvalue()

class OCR:
    def decode(self,im):return {'text':'100'}

def engine(gate='active',initial='bag',bag='shop'):
    tab={'initial':{('i',):{'action':initial}},'bag':{('i','b'):{'action':bag}},'shop':{('i','s'):{'action':'failure'}},'both':{('i','b','s'):{'action':'success'}}}
    t={'gate':gate,'static':tab,'active':tab}
    return l.Engine(f.b.m.Templates({}),{('constraint_vector',p,0):t for p in ('uniform_p0.5','uniform_p0.2')},{'bag':OCR(),'shop':OCR()})

class Tests(unittest.TestCase):
    def setUp(self):self.image=png()
    def run_session(self,e,policy='active_gate',tokens=None):
        tok=tokens or {2:'i',3:'b',4:'s'};s=e.start(ACT,policy=policy)
        with patch.object(f.PublicEvidence,'token',lambda _,j,r:tok[j]):
            while s.status().state=='waiting':s.submit(s.status().next_frame,self.image)
        return s
    def test_gate(self):
        for gate in ('reject','failure','success'):
            st=engine(gate).start(ACT).status();self.assertEqual((st.state,st.action,st.frames,st.observation_cost),('done',l.STOP[gate],(),0))
    def test_constants(self):
        for pol in ('reject','failure'):
            st=engine().start(ACT,'constant',pol).status();self.assertEqual(st.action,l.STOP[pol]);self.assertEqual(st.frames,())
    def test_both(self):
        s=self.run_session(engine());st=s.status();self.assertEqual((st.action,st.frames),(1,('pre_bag','pre_shop','post_shop','inspect_bag','refresh_shop')));self.assertAlmostEqual(st.observation_cost,.14);self.assertFalse(s._frames);self.assertIsNone(s._ev)
    def test_shop(self):
        st=self.run_session(engine(initial='shop')).status();self.assertEqual((st.action,st.bag_queries,st.shop_queries),(0,0,1));self.assertAlmostEqual(st.observation_cost,.11)
    def test_fixed_bag(self):
        st=self.run_session(engine(initial='reject',bag='reject'),'fixed_bag').status();self.assertEqual((st.action,st.bag_queries,st.shop_queries),(2,1,0))
    def test_missing(self):
        st=self.run_session(engine(),tokens={2:'unseen'}).status();self.assertEqual((st.action,st.bag_queries,st.shop_queries),(2,0,0))
    def test_wrong_order_and_invalid_image(self):
        s=engine().start(ACT);before=s.status()
        for frame,data in [('pre_shop',self.image),('pre_bag',b'x'),('pre_bag',png((2,2))),('pre_bag',png(fmt='JPEG')),('pre_bag',b'x'*(l.FRAME_LIMIT+1))]:
            with self.assertRaises(ValueError):s.submit(frame,data)
            self.assertEqual(before,s.status())
        s.submit('pre_bag',self.image)
        with self.assertRaises(ValueError):s.submit('pre_bag',self.image)
    def test_cancel(self):
        s=engine().start(ACT);s.submit('pre_bag',self.image);st=s.cancel();self.assertEqual((st.state,st.action,st.observation_cost),('cancelled',None,.03));self.assertFalse(s._frames)
        with self.assertRaises(ValueError):s.submit('pre_shop',self.image)
    def test_action_validation(self):
        for x in [{'type':'buy','payload':{'shop_row':False}},{'type':'sell','payload':{'slot':1}},{'type':'use_potion','payload':{'slot':0,'quick':True}},{'type':'buy','payload':{'shop_row':0},'label':1}]:
            with self.assertRaises(ValueError):engine().start(x)
        a={'type':'sell','payload':{'slot':2}};s=engine().start(a);a['payload']['slot']=3;self.assertEqual(s._ev.ob['action']['payload']['slot'],2)
    def test_error(self):
        s=engine().start(ACT);s.submit('pre_bag',self.image);s.submit('pre_shop',self.image)
        with patch.object(f.PublicEvidence,'token',side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):s.submit('post_shop',self.image)
        self.assertEqual(s.status().state,'error');self.assertIsNone(s.status().action);self.assertFalse(s._frames)
    def test_interleaved(self):
        e=engine();s=e.start(ACT);t=e.start(ACT);s.submit('pre_bag',self.image);self.assertEqual(t.status().frames,());self.assertIsNot(s._ev.ocr,t._ev.ocr);self.assertIsNot(s._ev.ocr.cache,t._ev.ocr.cache)
    def test_real_feature_path(self):
        # Real PublicEvidence + frozen extractor, synthetic PNG and stub numeric OCR.
        e=engine();s=e.start(ACT);imgs={j:l.decode_png(self.image) for j in range(5)};ref=f.PublicEvidence({'action':ACT},imgs.__getitem__,e.templates,f.b.e.rel.Model(e.ocr,f.b.e.rel.Templates()));expected=f.execute(ref.token,'constraint_vector','active_gate','uniform_p0.5',0,e.tables)
        while s.status().state=='waiting':s.submit(s.status().next_frame,self.image)
        st=s.status();self.assertEqual((st.action,st.bag_queries,st.shop_queries,st.prebag_reads),expected)
    def test_frozen_table_parity(self):
        path=Path(os.environ.get('SF_TEST_BUNDLE','data/research/frozen_semantic_v072/bundle.json'))
        if not path.is_file():self.skipTest('actual frozen bundle not supplied')
        self.assertEqual(f.p.sha(path),l.FREEZE_SHA);d=f.read_json(path);t,tab=f.deserialize(d);e=l.Engine(t,tab,{});checks=0
        # Enumerate actual terminal histories (each path uses consistent prefixes); also unseen tokens.
        with patch.object(l,'decode_png',return_value=np.zeros((1,1,3),dtype=np.uint8)):
            for rep,pol in f.CONFIGS:
                for prior in f.SPEC['priors']:
                    for ci in range(4):
                        histories=[{2:'unseen',3:'unseen',4:'unseen'}]
                        if rep!='constant':
                            table=tab[rep,'uniform_p0.2' if pol=='legacy_active' else prior,ci]['static' if pol in ('static','fixed_bag') else 'active']
                            for stage,keys in table.items():
                                order={'initial':(2,), 'bag':(2,3),'shop':(2,4),'both':(2,3,4)}[stage]
                                histories.extend({**histories[0],**dict(zip(order,h))} for h in keys)
                        for tok in histories:
                            ref=f.execute(lambda j,r:tok[j],rep,pol,prior,ci,tab);s=e.start(ACT,rep,pol,prior,ci)
                            with patch.object(f.PublicEvidence,'token',lambda _,j,r:tok[j]):
                                while s.status().state=='waiting':s.submit(s.status().next_frame,b'x')
                            st=s.status();self.assertEqual((st.action,st.bag_queries,st.shop_queries,st.prebag_reads),ref);checks+=1
        print(f'SF_LIVE_TABLE_PARITY: PASS cases={checks}')

if __name__=='__main__':unittest.main(verbosity=2)
