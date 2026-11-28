"""Local unit tests; ORT/export integration is the separate real benchmark."""
import unittest
import numpy as np
import torch
import benchmark_onnx_encoders as m

class Tests(unittest.TestCase):
    def test_parity(self):
        a=np.eye(4,dtype=np.float32)
        self.assertEqual(m.compare(a,a)["max_abs"],0)
        self.assertEqual(m.compare(a,a)["min_cosine"],1)
    def test_bad_parity(self):
        a=np.eye(4,dtype=np.float32)
        with self.assertRaises(ValueError): m.compare(a,a[:,::-1])
        with self.assertRaises(ValueError): m.compare(a,a[:,:2])
        with self.assertRaises(ValueError): m.compare(a,np.zeros_like(a))
        with self.assertRaises(ValueError): m.compare(a,a*np.nan)
    def test_stats(self):
        self.assertEqual(m.stats([1,2,3,4])["p50"],2.5)
        with self.assertRaises(ValueError): m.stats([0])
    def test_benchmark(self):
        a=np.eye(8,dtype=np.float32)
        for batch in (1,8):
            rows,report=m.benchmark(lambda x:x.copy(),lambda x:x.copy(),a,batch,3,1)
            self.assertEqual(len(rows),2*3*8//batch)
            self.assertEqual(report["backends"]["pytorch"]["images"],24)
            self.assertEqual(report["parity"]["max_abs"],0)
    def test_wrapper(self):
        torch.manual_seed(7)
        torch.set_num_threads(4)
        for name in m.NAMES:
            model,_=m.d.build_encoder(name,pretrained=False)
            x=torch.randn(2,3,224,224)
            with torch.inference_mode():
                ref=m.d.encode_batch(model,name,x).numpy()
                got=m.Encoder(model)(x).numpy()
            self.assertEqual(got.shape,(2,m.d.DIM[name]))
            m.compare(ref,got)
    def test_sources(self):
        m.check_sources()

if __name__=="__main__":
    unittest.main(verbosity=2)
