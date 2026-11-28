import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from validate_dataset import indices,context,split_plan,register_frame,check_pair,publish

class DatasetTests(unittest.TestCase):
    def test_profiles_disjoint(self):
        self.assertEqual(len(indices('formal')),75); self.assertEqual(len(indices('smoke')),15)
        self.assertFalse(set(indices('formal')) & set(indices('smoke')))
    def test_unique_hp_gold(self):
        c=[context(i) for i in range(90)]
        self.assertEqual(len({x[0] for x in c}),90); self.assertEqual(len({x[1] for x in c}),90)
        self.assertTrue(all(0<h<=100 for _,h in c))
    def test_split_plan(self):
        self.assertEqual(Counter(split_plan('formal').values()),{'train':45,'calibration':15,'test':15})
        self.assertEqual(Counter(split_plan('smoke').values()),{'train':9,'calibration':3,'test':3})
        self.assertEqual(split_plan('formal'),split_plan('formal'))
    def test_same_context_frame(self):
        a={}; register_frame(a,'x',0); register_frame(a,'x',0); self.assertEqual(a,{'x':0})
    def test_cross_context_frame_rejected(self):
        a={}; register_frame(a,'x',0)
        with self.assertRaises(ValueError): register_frame(a,'x',1)
    def test_pair_balance_rejected(self):
        with self.assertRaises(ValueError): check_pair([{'label':True},{'label':True}])
    def test_exact_pair_bytes(self):
        with TemporaryDirectory() as d:
            a,b=Path(d)/'a.png',Path(d)/'b.png'
            for p in (a,b): Image.new('RGB',(2,2),'red').save(p)
            common={'context':{'index':0},'mode':'masked_replay','rng':['1','2','3'],'before':{'gold':100},'key':('buy','x','x')}
            pair=[dict(common,label=True,clean_pre='1',clean_post='2',paths=[a,a]),dict(common,label=False,clean_pre='3',clean_post='4',paths=[b,b])]
            check_pair(pair)
            Image.new('RGB',(2,2),'blue').save(b)
            with self.assertRaises(ValueError): check_pair(pair)
    def test_publish_no_test_labels_no_overwrite(self):
        with TemporaryDirectory() as d:
            run=Path(d)/'dataset'; run.mkdir(); splits={x:[] for x in ('train','calibration','test')}
            target=publish(run,{'profile':'smoke'},splits,splits)
            self.assertFalse((target/'supervision'/'test.jsonl').exists())
            self.assertTrue((target/'public'/'test.jsonl').exists())
            with self.assertRaises(ValueError): publish(run,{},splits,splits)
if __name__=='__main__': unittest.main(verbosity=2)
