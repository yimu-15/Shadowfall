import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import torch
import deep_baselines as d
import test_baselines as previous

class Tiny(torch.nn.Module):
    def forward(self,x):
        return x.mean((2,3)).repeat(1,171)[:,:512]

class Tests(unittest.TestCase):
    def setUp(self): torch.set_num_threads(2)
    def test_preprocess(self):
        x=np.full((540,960,3),255,np.uint8)
        y=d.preprocess(x,'resnet18'); self.assertEqual(tuple(y.shape),(3,224,224)); self.assertLess(float(y[0,0,0]),0); self.assertGreater(float(y[0,112,112]),0)
        self.assertFalse(torch.equal(y,d.preprocess(x,'clip_b32')))
    def test_cnn_architectures(self):
        for n in d.NAMES[:2]:
            m,_=d.build_encoder(n,pretrained=False)
            self.assertFalse(m.training); self.assertFalse(any(p.requires_grad for p in m.parameters()))
            with torch.inference_mode(): z=d.encode_batch(m,n,torch.randn(2,3,224,224))
            self.assertEqual(tuple(z.shape),(2,d.DIM[n])); torch.testing.assert_close(z.norm(dim=1),torch.ones(2))
    def test_transformer_adapter_contract(self):
        class Mock(torch.nn.Module):
            def forward(self,pixel_values):
                n=len(pixel_values); return SimpleNamespace(last_hidden_state=torch.ones(n,3,384),pooler_output=torch.ones(n,768))
        for n in d.NAMES[2:]:
            z=d.encode_batch(Mock(),n,torch.zeros(2,3,224,224)); self.assertEqual(tuple(z.shape),(2,d.DIM[n])); torch.testing.assert_close(z.norm(dim=1),torch.ones(2))
    def test_pair_features(self):
        a=np.array([1.,2.],np.float32); b=np.array([3.,1.],np.float32); x=d.pair_features([('a','b'),('b','a'),('a','b')],{'a':a,'b':b})
        np.testing.assert_array_equal(x[0],[1,2,3,1,2,-1,2,1]); np.testing.assert_array_equal(x[0],x[2]); self.assertFalse(np.array_equal(x[0],x[1]))
    def test_weight_hash(self):
        m=torch.nn.Linear(2,2); h=d.state_hash(m); self.assertEqual(h,d.state_hash(m))
        with torch.no_grad(): m.weight[0,0]+=1
        self.assertNotEqual(h,d.state_hash(m))
    def test_end_to_end_no_test_or_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); raw,split=previous.Tests().fixture(root)
            report=d.run(raw,split,root/'out',names=('resnet18',),counts=(4,4),builder=lambda _: (Tiny(),'test-only'),strict=False)
            self.assertFalse(report['test_accessed']); self.assertEqual(report['models']['resnet18']['accuracy'],.5); self.assertTrue((root/'out'/'COMPLETE').is_file())
            self.assertEqual(report['models']['resnet18']['calibration_encoding']['unique_frames'],4)
    def test_reject_changed_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); raw,split=previous.Tests().fixture(root)
            with self.assertRaisesRegex(ValueError,'frozen manifest'): d.run(raw,split,root/'out',counts=(4,4))
            self.assertFalse((root/'out').exists())
    def test_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); raw,split=previous.Tests().fixture(root)
            train=d.b.read_rows(split/'public/train.jsonl'); cal=d.b.read_rows(split/'public/calibration.jsonl')
            (raw/'public'/cal[0]['frames'][0]).write_bytes((raw/'public'/train[0]['frames'][0]).read_bytes())
            with self.assertRaisesRegex(ValueError,'cross split RGB'): d.run(raw,split,root/'out',counts=(4,4),strict=False)

if __name__=='__main__': unittest.main(verbosity=2)
