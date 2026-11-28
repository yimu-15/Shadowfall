"""Synthetic tests. No Godot renderer or independent game data used."""
import unittest,tempfile,json,copy
from pathlib import Path
from unittest.mock import patch
import numpy as np
import frozen_relational as f
import test_relational as tr
import validate_counterfactual_holdout as h
from PIL import Image

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ocr={'shop':tr.OCR(),'bag':tr.OCR()};b=tr.image(20,[1,0,0,0,0,0,0,0]);c=tr.image(10,[2,0,0,0,0,0,0,0]);post=[tr.image(20,receipt=0),tr.image(10,receipt=1)];cls.data=[];cls.frames={}
        st=lambda gold,q:dict(gold=gold,inventory_items=['health_potion']+['rusted_blade']*11,inventory_quantities=[q]+[1]*11)
        for g in range(6):
            for l in range(3):
                for mode in f.m.MODES:
                    for y in (0,1):
                        sid=f'{g}-{l}-{mode}-{y}';paths=tuple((sid,i) for i in range(5));before=st(5020,1);commit=st(5010,2) if y else before
                        state=[before,before,commit if mode=='clean' else before,before if h.persistent(mode,'inspect_bag') else commit,before if h.persistent(mode,'refresh_shop') else commit]
                        cls.frames.update(zip(paths,[b,b,post[y] if mode=='clean' else b,c if state[3] is not before else b,c if state[4] is not before else b]));cls.data.append(dict(sid=sid,group=g,layout=l,mode=mode,label=y,paths=paths,state=state))
        templates,tables=f.fit_bundle(cls.data,cls.ocr,cls.frames.__getitem__);cls.bundle=dict(templates=templates,tables=tables);cls.model,cls.tabs=f.decode_bundle(cls.bundle,cls.ocr)
    def test_layouts(self):
        for i in range(6,19):
            layouts=[]
            for l in range(6):
                items,qty,dest,total=h.layout_state(i,l);self.assertLess(dest,8);self.assertEqual(sum(q for k,q in zip(items,qty) if k=='health_potion'),total);layouts.append((tuple(items),tuple(qty)))
            self.assertEqual(len(set(layouts)),6)
    def test_fit(self):
        self.assertEqual(len(self.tabs),80);self.assertEqual(len(f.CONFIGS),46)
        self.assertTrue(self.bundle['templates']['receipts'])
    def test_legacy_reproduction(self):
        for z in self.data[:30]:
            sample=f.Sample(z['paths'],self.model,self.frames.__getitem__)
            for rep in f.m.REPS:
                for p in f.m.POLICIES:
                    for ci in range(4):
                        table=self.tabs.get((rep,'uniform_static' if p.startswith('fixed_') else p,ci))
                        expected=f.m.execute(z['paths'],self.model,rep,p,ci,table,self.frames.__getitem__)
                        self.assertEqual(sample.run(rep,p,ci,self.tabs),expected)
    def test_lean(self):
        z=self.data[0];reads=[]
        def read(p):reads.append(p[1]);return self.frames[p]
        res=f.Sample(z['paths'],self.model,read).run(f.LEAN,'fixed_both',0,self.tabs)
        self.assertEqual(reads,[0,2,3,4]);self.assertEqual(res['reads'],reads)
    def test_lean_reference(self):
        z=self.data[0];images={0:tr.image(20),3:tr.image(10)}
        self.assertEqual(f.model_token(self.model,images,3,f.LEAN),'[10]')
    def test_backoff(self):
        for z in self.data[:30]:
            sample=f.Sample(z['paths'],self.model,self.frames.__getitem__)
            for rep in f.BACKOFF:
                p='uniform_active';ci=0;fine=self.tabs['fused',p,ci];base=self.tabs['gold_receipt',p,ci];images={i:self.frames[q] for i,q in enumerate(z['paths'])};hh=f.m.histories(self.model,images,'fused')
                actual=sample.run(rep,p,ci,self.tabs);expected=f.miss.execute(rep,fine,base,lambda stage:hh[stage][-1],f.a.COSTS[ci]);self.assertEqual({k:actual[k] for k in ('action','queries','spent')},{k:expected[k] for k in ('action','queries','spent')})
    def test_assessment(self):
        rows=[]
        for z in self.data[:60]:
            sample=f.Sample(z['paths'],self.model,self.frames.__getitem__)
            for rep,p in f.CONFIGS:
                for ci in range(4):rows.append(dict(rep=rep,policy=p,cost_id=ci,group=z['group'],mode=z['mode'],layout=z['layout'],layout_family='seen' if z['layout']<2 else 'novel',label=z['label'],**sample.run(rep,p,ci,self.tabs)))
        rs=f.assess(rows);self.assertEqual([len(rs[k]) for k in ('metrics','context_metrics','regime_metrics','layout_metrics','layout_family_metrics','worst_mixture','paired_bootstrap')],[184,368,920,552,368,368,128]);self.assertTrue(all(z['clusters']==2 for z in rs['paired_bootstrap']))
        for z in rs['metrics']:
            self.assertAlmostEqual(z['mean_required_cost']-z['mean_total_cost'],0 if z['rep']==f.LEAN else f.a.COSTS[z['cost_id']][0])
    def test_oracle(self):
        from collections import defaultdict
        hist=defaultdict(list)
        for z in self.data[:30]:
            sample=f.Sample(z['paths'],self.model,self.frames.__getitem__)
            for rep,x in f.oracle_rows(sample,z['group'],z['mode'],z['label']).items():hist[rep].append(x)
        part,oracle=f.oracle_summary(hist);self.assertEqual((len(part),len(oracle)),(28,56))
    def test_public_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);sid='a'*32;rel=[f'frames/{sid}/{n}.png' for n in f.m.NAMES]
            for q in rel:(p/q).parent.mkdir(parents=True,exist_ok=True);(p/q).touch()
            row=dict(sample_id=sid,action=f.a.ACTION,frames=[rel[0],rel[2]],pre_bag=rel[1],queries=dict(inspect_bag=rel[3],refresh_shop=rel[4]));manifest=p/'observations.jsonl';manifest.write_text(json.dumps(row)+'\n');self.assertEqual(len(f.public_rows(p,1)),1)
            row['label']=1;manifest.write_text(json.dumps(row)+'\n')
            with self.assertRaises(ValueError):f.public_rows(p,1)
    def test_freeze_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/f.FREEZE;d.mkdir();b=dict(spec=f.SPEC,commit='a'*40,runtime=f.runtime(),source_sha256={},train_samples=180,train_groups=list(range(6)));f.jwrite(d/'bundle.json',b);(d/'COMPLETE').write_text(f.digest(d/'bundle.json'))
            with patch.object(f,'current',return_value='a'*40),patch.object(f,'source_hashes',return_value={}):
                f.get_freeze(root);(d/'bundle.json').write_text('{}')
                with self.assertRaises(ValueError):f.get_freeze(root)
    def test_capture_smoke(self):
        # Full synthetic 60-sample manifest with independently constructed transition.
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);pub=run/'public';priv=run/'private';pub.mkdir();priv.mkdir();obs=[];truth=[];i=18
            def frame(sid,name,code,ts):
                im=Image.new('RGB',(960,540),(10,20,30));im.putpixel((0,0),(code,80,90));rel=f'frames/{sid}/{name}.png';p=pub/rel;p.parent.mkdir(parents=True,exist_ok=True);im.save(p);return dict(path=rel,width=960,height=540,rgb_sha256=h.digest(im.tobytes()),png_sha256=h.digest(p.read_bytes()),capture_ms=ts,observed_tick=ts)
            for l in range(6):
                for j,mode in enumerate(h.MODES):
                    pid=f'{1000+l*5+j:032x}'
                    for y in (False,True):
                        sid=f'{1+l*10+j*2+int(y):032x}';items,qty,dest,total=h.layout_state(i,l);before=dict(gold=5003+67*i,player_hp=71+i,inventory_items=items,inventory_quantities=qty,potion_count=total,region_id='town');c=copy.deepcopy(before)
                        if y:c['gold']-=10;c['potion_count']+=1;c['inventory_items'][dest]='health_potion';c['inventory_quantities'][dest]+=1
                        t=dict(expected=y,dispatch='executed' if y else 'dropped',before=before,committed=c,after=copy.deepcopy(c),rng_before=['1','2','3'],rng_committed=['1','2','3'],rng_after=['1','2','3'],request=dict(action_type='buy',payload={'shop_row':0},action_id=1,timestamp_ms=3,tick=3),truth=dict(action_id=1,true_outcome=y,state=dict(c,transaction_item_id='health_potion',gold_delta=-10 if y else 0,created_drop_id=-1),timestamp_ms=4,tick=4))
                        base=30*l+1;pb=frame(sid,'pre_bag',base,1);pre=frame(sid,'pre',base+1,2);post=frame(sid,'post',base+2+int(y) if mode=='clean' else base+1,5);queries={};paths={}
                        for k,q in enumerate(h.QUERIES):
                            code=(base if k==0 else base+1) if h.persistent(mode,q) else base+4+2*k+int(y);v=frame(sid,q,code,7+3*k);paths[q]=v['path'];queries[q]=dict(query=q,panel=k,start_ms=6+3*k,end_ms=8+3*k,frame=v,state_before=c,state_after=c,rng_before=t['rng_before'],rng_after=t['rng_after'],requests=1,truths=1,restored_shop=True)
                        t.update(sample_id=sid,pair_id=pid,context=dict(index=i,layout=l),regime=mode,capture=[pre,post],pre_bag=pb,queries=queries);truth.append(t);obs.append(dict(sample_id=sid,action=h.ACTION,frames=[pre['path'],post['path']],pre_bag=pb['path'],queries=paths))
            meta=dict(schema=h.SCHEMA,split='holdout_smoke',fixture='ending_adventure',game_version='0.3.0',paused=True,failure_mechanism='research_dispatch_drop',query_order=list(h.QUERIES),worktree_supplied='clean',capture_commit_supplied='a'*40,freeze_sha256='b'*64,width=960,height=540,contexts=1,count=60)
            for p,rs in [(pub/'observations.jsonl',obs),(priv/'truth.jsonl',truth),(priv/'run.jsonl',[meta])]:p.write_text(''.join(json.dumps(z)+'\n' for z in rs),encoding='utf-8')
            (run/'COMPLETE').write_text(h.SCHEMA+'\n');audit,_=h.validate(run);self.assertEqual(audit['samples'],60);self.assertEqual(audit['pooled']['pre_both']['empirical_error'],.5)

if __name__=='__main__':unittest.main(verbosity=2)
