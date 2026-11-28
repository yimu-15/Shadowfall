import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
import baselines as b

class Tests(unittest.TestCase):
    def fixture(self,root):
        raw=root/'raw'; split=root/'split'
        for p in (raw/'public'/'frames',split/'public',split/'supervision'): p.mkdir(parents=True)
        for p in (raw,split): (p/'COMPLETE').write_text(b.SCHEMA)
        for j,name in enumerate(('train','calibration')):
            obs=[]; labels=[]
            for i in range(4):
                sid=f'{j*4+i:032x}'; paths=[f'frames/{sid}/pre.png',f'frames/{sid}/post.png']; folder=raw/'public'/'frames'/sid; folder.mkdir()
                a=np.full((540,960,3),60+j*40+(i//2)*10,dtype=np.uint8); z=a.copy(); z[100:160,200:320]=120+j*30+(i//2)*10
                for p,img in zip(paths,(a,z)): Image.fromarray(img).save(raw/'public'/p)
                obs.append({'sample_id':sid,'action':b.ACTION,'frames':paths}); labels.append({'sample_id':sid,'label':i%2})
            for folder,rows in [('public',obs),('supervision',labels)]: (split/folder/f'{name}.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
        return raw,split
    def test_end_to_end_without_test_or_private(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); raw,split=self.fixture(root); report=b.run(raw,split,root/'out',(4,4))
            self.assertFalse(report['test_accessed']); self.assertEqual(len(report['models']),7)
            self.assertTrue((root/'out'/'COMPLETE').exists())
            for m in report['models'].values(): self.assertAlmostEqual(m['accuracy'],.5)
    def test_forbid_test_split(self):
        with self.assertRaises(ValueError): b.load_split(Path('.'),Path('.'),'test',4)
    def test_reject_private_field(self):
        with tempfile.TemporaryDirectory() as d:
            raw,split=self.fixture(Path(d)); p=split/'public/train.jsonl'; rows=b.read_rows(p); rows[0]['fault_id']='clean'; p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
            with self.assertRaises(ValueError): b.load_split(raw,split,'train',4)
    def test_duplicate_supervision_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            raw,split=self.fixture(Path(d)); p=split/'supervision/train.jsonl'; rows=b.read_rows(p); rows[1]['sample_id']=rows[0]['sample_id']; p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
            with self.assertRaises(ValueError): b.load_split(raw,split,'train',4)
    def test_path_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            raw,split=self.fixture(Path(d)); p=split/'public/train.jsonl'; rows=b.read_rows(p); rows[0]['frames'][0]='../private/secret.png'; p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
            with self.assertRaises(ValueError): b.load_split(raw,split,'train',4)
    def test_rgb_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); raw,split=self.fixture(root); train=b.read_rows(split/'public/train.jsonl'); cal=b.read_rows(split/'public/calibration.jsonl'); (raw/'public'/cal[0]['frames'][0]).write_bytes((raw/'public'/train[0]['frames'][0]).read_bytes())
            with self.assertRaisesRegex(ValueError,'cross split RGB'): b.run(raw,split,root/'out',(4,4))
    def test_same_image_features(self):
        a=np.zeros((540,960,3),dtype=np.uint8); f=b.features(a,a); g=b.features(a.copy(),a.copy())
        for k in f: np.testing.assert_array_equal(f[k],g[k])
        self.assertEqual(float(f['ssim'][0]),1.); self.assertEqual(float(f['pixel'][-1]),0.)
    def test_invalid_shape(self):
        with self.assertRaises(ValueError): b.features(np.zeros((4,4,3),np.uint8),np.zeros((4,4,3),np.uint8))

    def test_unique_inference_scatter_preserves_all_labels(self):
        class RowSensitiveModel:
            # Simulates a numerical implementation whose outputs depend on batch row.
            def predict(self,x):
                self.pred_rows=len(x)
                return np.arange(len(x)) % 2
            def predict_proba(self,x):
                self.score_rows=len(x)
                p=np.where(np.arange(len(x))%2==0,.2,.8)
                return np.column_stack([1-p,p])
        model=RowSensitiveModel()
        x=np.array([[1.,2.],[3.,4.],[1.,2.],[3.,4.]],np.float32)
        y=np.array([0,1,1,0]); keys=[('a','a'),('b','b'),('a','a'),('b','b')]
        metrics,pred,score=b.evaluate(model,x,y,keys)
        self.assertEqual(model.pred_rows,2); self.assertEqual(model.score_rows,2)
        self.assertEqual(metrics['unique_observations'],2)
        self.assertEqual(metrics['accuracy'],.5)
        self.assertEqual(sum(map(sum,metrics['confusion_matrix'])),4)
        np.testing.assert_array_equal(pred,[0,1,0,1])
        np.testing.assert_array_equal(score,[.2,.8,.2,.8])
    def test_same_rgb_different_features_rejected(self):
        x=np.array([[1.,2.],[1.,3.]],np.float32)
        with self.assertRaisesRegex(ValueError,'identical observation features disagree'):
            b.unique_observations(x,[('a','b'),('a','b')])

if __name__=='__main__': unittest.main(verbosity=2)
