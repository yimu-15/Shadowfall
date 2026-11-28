"""Synthetic region tests; no real Godot data accessed."""
import unittest,json,sys,tempfile
from pathlib import Path
import numpy as np
import representation_policy as p
import active_policy as a
import bidirectional_policy as b
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research'))
import evaluate_representation as e

class Model:
    last=[]
    def prob(self,v):return .5

def image(kind='shop',color='unknown',wide=0):
    im=np.zeros((540,960,3),np.uint8);im[:]=[18,27,37]
    if kind=='shop':im[156:168,130:150]=[231,187,88]
    elif kind=='bag':im[156:168,130:150]=[224,223,206]
    if color in ('red','green'):im[346:360,562:580]=[255,146,146] if color=='red' else [157,229,164]
    if kind=='bag':
        for i in range(8):im[182+30*i:194+30*i,130:170+(16 if i<wide else 0)]=[224,223,206]
    return im

def synthetic():
    ims={y:[image(),image(),image('bag',wide=y+1),image()] for y in (0,1)};hist={y:p.all_histories(tuple(range(4)),Model(),lambda i:ims[y][i]) for y in ims};train=[]
    for sc in b.SCENARIOS:
        for g in range(6):
            for y in (0,1):
                for j in range(10):train.append(dict(source_id=f'{g}_{y}_{j}',label=y,group=g,scenario=sc,histories=hist[y]))
    return ims,train

class Tests(unittest.TestCase):
    def test_panel(self):
        self.assertEqual(p.panel(image()),'shop');self.assertEqual(p.panel(image('bag')),'bag');self.assertEqual(p.panel(image('none')),'unknown')
    def test_eligibility(self):
        for c in ('red','green','unknown'):self.assertEqual(p.eligibility(image(color=c)),c)
        self.assertEqual(p.eligibility(image('bag','green')),'unknown')
    def test_bag(self):
        self.assertNotEqual(p.bag_layout(image('bag',wide=1)),p.bag_layout(image('bag',wide=2)));self.assertEqual(p.bag_layout(image()),['unknown'])
    def test_bag_missing(self):
        im=image('bag');im[180:210,128:484]=0;self.assertEqual(p.bag_layout(im),['unknown'])
    def test_excluded_regions(self):
        im=image('shop','green');z=im.copy();z[:96]=255;z[96:132]=255;z[456:484]=255;self.assertEqual(p.eligibility(im),p.eligibility(z))
    def test_prefix(self):
        _,train=synthetic();p.validate(train);self.assertEqual(len(train),600)
        for rep,h in train[0]['histories'].items():self.assertEqual(h['both'][:2],h['bag']);self.assertEqual(h['shop'][:1],h['initial'])
    def test_lazy(self):
        ims,train=synthetic();tab=p.fit(train);reads=[]
        def reader(i):reads.append(i);return ims[1][i]
        z=p.execute(tuple(range(4)),Model(),'symbol',0,tab['symbol','robust50',0],reader);self.assertEqual(reads,[0,1]);self.assertEqual(z['action'],2)
        reads.clear();z=p.execute(tuple(range(4)),Model(),'fused',0,tab['fused','robust50',0],reader);self.assertEqual(reads,[0,1,2]);self.assertEqual(z['action'],1)
    def test_unknown(self):
        ims,train=synthetic();tab=p.fit(train);x=[image('shop','green'),*ims[1][1:]];z=p.execute(tuple(range(4)),Model(),'fused',0,tab['fused','robust50',0],lambda i:x[i]);self.assertEqual(z['action'],2);self.assertEqual(z['reads'],[0,1])
    def test_full_grid(self):
        ims,train=synthetic();tables=p.fit(train);self.assertEqual(len(tables),60);data=[];truth={};obs={};imgmap={}
        for sc in b.SCENARIOS:
            for y in (0,1):
                sid=f'{sc}_{y}';paths=tuple((sid,i) for i in range(4));data.append((sid,paths));imgmap.update(zip(paths,ims[y]));truth[sid]=dict(label=y,group=0,scenario=sc,rgb_sha256=[a.sha(z.tobytes()) for z in ims[y]]);obs[sid]=p.all_histories(paths,Model(),imgmap.__getitem__)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'run';report=p.predict(data,out,Model(),tables,{},set(),imgmap.__getitem__);self.assertEqual(report['rows'],600);rows=a.rows(out/'predictions.jsonl');m,c=e.aggregate(rows,truth,obs,tables);self.assertEqual((len(m),len(c)),(300,300));mix,w=e.mixtures(m);self.assertEqual((len(mix),len(w),len(e.bootstrap(c))),(300,240,24));f=next(z for z in m if z['rep']=='fused' and z['policy']=='robust50' and z['cost_id']==0);self.assertAlmostEqual(f['mean_total_cost'],.03);rows[0]['trace'][0]['history']=['tampered'];self.assertRaises(ValueError,e.aggregate,rows,truth,obs,tables)
    def test_oracles(self):
        ims,train=synthetic();sym=[dict(label=z['label'],scenario=z['scenario'],group=z['group'],histories=z['histories']) for z in train];raw=[dict(label=z['label'],scenario=z['scenario'],group=z['group'],history=e.d.rgb_history([a.sha(i.tobytes()) for i in ims[z['label']]])) for z in sym];parts,oracles=e.diagnostics(train,sym,raw);self.assertEqual((len(parts),len(oracles)),(44,22));ix={(z['dataset'],z['rep'],z['uncertainty']):z['worst'] for z in oracles};self.assertAlmostEqual(ix['regression','fused','rho50'],.03);self.assertAlmostEqual(ix['regression','symbol','rho50'],.2)

if __name__=='__main__':unittest.main(verbosity=2)
