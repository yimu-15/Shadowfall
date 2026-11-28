"""Synthetic fixture tests, not rendered game results."""
import unittest,json,tempfile,copy,io
from PIL import Image
from validate_semantic_holdout import *
from pathlib import Path
import test_constraints as tc
import frozen_semantic as f
import validate_semantic_holdout as v

def transition(i,l,k,arm):
    y=arm=='success'
    before,slot=fixture(i,l,k); before['region_id']='town'
    committed=intervention_state(before,k,slot,arm); state=copy.deepcopy(committed)
    if k in ('buy','sell'): state.update(transaction_item_id='health_potion',gold_delta=committed['gold']-before['gold'],created_drop_id=-1)
    act=action(k,l)
    return dict(expected=y,dispatch=arm,dispatch_panel=1 if k=='buy' else 0,removed_popups=int(k=='use_potion' and y),before=before,committed=committed,after=copy.deepcopy(committed),rng_before=['1','2','3'],rng_committed=['1','2','3'],rng_after=['1','2','3'],request=dict(action_type=k,payload=act['payload'],action_id=1,timestamp_ms=3,tick=3),truth=dict(action_id=1,true_outcome=y,state=state,timestamp_ms=4,tick=4))


def make_smoke(run):
    pub=run/'public'; priv=run/'private'; pub.mkdir(); priv.mkdir()
    obs=[]; truth=[]; i=18; cache={}
    def frame(sid,name,code,ts):
        if code not in cache:
            im=Image.new('RGB',(960,540),(10,20,30)); im.paste((25,37,48),(118,456,828,484)); im.putpixel((0,0),(code%256,code//256,90)); buf=io.BytesIO(); im.save(buf,format="PNG"); png=buf.getvalue(); cache[code]=(png,digest(im.tobytes()),digest(png))
        png,rgb_hash,png_hash=cache[code]; rel=f'frames/{sid}/{name}.png'; p=pub/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(png)
        return dict(path=rel,width=960,height=540,rgb_sha256=rgb_hash,png_sha256=png_hash,capture_ms=ts,observed_tick=ts)
    for a,k in enumerate(ACTIONS):
        for l in range(4):
            for j,m in enumerate(MODES):
                pid=f'{1000+a*20+l*5+j:032x}'
                for z,arm in enumerate(ARMS):
                    sid=f'{1+a*100+l*25+j*5+z:032x}'; t=transition(i,l,k,arm); base=30*(a*4+l)+1
                    pb=frame(sid,'pre_bag',base,1); pre=frame(sid,'pre',base+1,2); post=frame(sid,'post',base+2+z if m=='clean' else base+1,5)
                    queries={}; paths={}
                    for h,q in enumerate(QUERIES):
                        # Equip intentionally has a fresh shop collision in this synthetic fixture.
                        code=(base if h==0 else base+1) if persistent(m,q) else base+7+5*h+(0 if k=='equip' and h==1 else z)
                        f=frame(sid,q,code,7+3*h); paths[q]=f['path']; queries[q]=dict(query=q,panel=h,start_ms=6+3*h,end_ms=8+3*h,frame=f,state_before=t['committed'],state_after=t['committed'],rng_before=t['rng_before'],rng_after=t['rng_after'],requests=1,truths=1,restored_shop=True)
                    t.update(sample_id=sid,pair_id=pid,context=dict(index=i,layout=l,kind=k),regime=m,capture=[pre,post],pre_bag=pb,queries=queries); truth.append(t)
                    obs.append(dict(sample_id=sid,action=action(k,l),frames=[pre['path'],post['path']],pre_bag=pb['path'],queries=paths))
    for p,data in [(pub/'observations.jsonl',sorted(obs,key=lambda r:r['sample_id'])),(priv/'truth.jsonl',truth),(priv/'run.jsonl',[dict(schema=SCHEMA,freeze_sha256="b"*64,split='smoke',fixture='ending_adventure',game_version='0.3.0',paused=True,failure_mechanism='research_semantic_intervention',query_order=list(QUERIES),worktree_supplied='clean',capture_commit_supplied='a'*40,width=960,height=540,contexts=1,count=400,actions=list(ACTIONS),layouts=4,heal_popup_suppressed=True,all_receipts_masked=True,arms=list(ARMS))])]:
        p.write_text(''.join(json.dumps(r)+'\n' for r in data),encoding='utf-8')
    (run/'COMPLETE').write_text(SCHEMA+'\n')
    return obs,truth



class Tests(unittest.TestCase):
    def test_capture_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);make_smoke(run);r,_=validate(run);self.assertEqual((r["samples"],r["public_frames"],r["matched_sets"]),(400,2000,80));self.assertEqual(r["pooled"]["pre_both"]["empirical_error"],.2);self.assertEqual(r["balanced_contrasts"]["partial"]["pooled"]["pre_both"]["samples"],160)
    def test_evaluator(self):
        import evaluate_frozen_semantic as ev
        import gzip,csv
        truth={}
        for l in range(4):
            for k in v.ACTIONS:
                for mode in v.MODES:
                    for arm in v.ARMS:
                        sid=f'{len(truth)+1:032x}';truth[sid]=dict(context=dict(index=18,layout=l,kind=k),regime=mode,dispatch=arm,expected=arm=='success')
        with tempfile.TemporaryDirectory() as tmp:
            pred=Path(tmp)/'p.csv.gz'
            with gzip.open(pred,'wt',newline='') as fp:
                w=csv.writer(fp);w.writerow(('sample_id','rep','prior','cost_id','policy','action','bag_queries','shop_queries','prebag_reads'))
                for sid in sorted(truth):
                    for rep,prior,ci,pol in ev.KEYS:
                        out=(f.b.r.STOP[pol],0,0,0) if rep=='constant' else (2,int(pol=='fixed_bag'),0,int(pol!='active_gate'))
                        w.writerow((sid,rep,prior,ci,pol,*out))
            groups,arr=ev.aggregate(pred,truth);out=ev.summarize(groups,arr)
            self.assertEqual(groups,[18]);self.assertEqual(len(out['metrics']),736);self.assertEqual(len(out['paired_bootstrap']),30)
            row=next(z for z in out['metrics'] if z['rep']=='constant' and z['policy']=='reject' and z['prior']=='uniform_p0.5' and z['cost_id']==0);self.assertAlmostEqual(row['risk_plus_prebag'],.2);self.assertEqual(row['rejected'],400)
    def test_train(self):
        data=tc.make();t,tab=f.train(data,{'uniform_p0.5':f.p.specs()['uniform_p0.5']},(0,));self.assertEqual(len(tab),5)
        tt,ts=f.deserialize(json.loads(json.dumps(dict(templates=t,tables=tab))));self.assertEqual(tt.export(),t)
        for z in data:
            h=f.b.encode(z,tt)
            for rep in f.b.REPS:
                for pol in f.b.POLICIES:
                    item=ts[rep,'uniform_p0.5',0];hist=h[rep];reads=[]
                    def read(i,r):reads.append(i);return hist[{2:'initial',3:'bag',4:'shop'}[i]][-1]
                    act=f.execute(read,rep,pol,'uniform_p0.5',0,ts);ref=f.b.execute(hist,item['static' if pol in ('static','fixed_bag') else 'active'],pol,item['gate']);self.assertEqual(act,ref)
                    self.assertEqual(reads,[] if not act[3] else [2]+[3]*act[1]+[4]*act[2])
    def test_constants(self):
        def fail(*args):raise AssertionError('read attempted')
        self.assertEqual(f.execute(fail,'constant','reject','uniform_p0.5',0,{}),(2,0,0,0))
        self.assertEqual(f.execute(fail,'constant','failure','uniform_p0.5',0,{}),(0,0,0,0))
    def test_missing(self):
        t={('constraint_vector','uniform_p0.5',0):dict(active={'initial':{}},gate='active')};self.assertEqual(f.execute(lambda i,r:'unseen','constraint_vector','active','uniform_p0.5',0,t),(2,0,0,1))
    def test_fixture(self):
        for i in (*range(6,18),18):
            for l in range(4):
                for k in v.ACTIONS:
                    x,s=v.fixture(i,l,k);self.assertEqual(s,f.SPEC['target_slots'][l]);self.assertLess(x['player_hp'],99)
                    states=[v.intervention_state(x,k,s,a) for a in v.ARMS];self.assertEqual(len({json.dumps(z,sort_keys=True) for z in states}),5)
                    if k=='buy':self.assertEqual(states[0]['inventory_quantities'][s],f.SPEC['potion_counts'][l]+1)
    def test_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            public=Path(tmp).resolve();sid='a'*32;paths=[f'frames/{sid}/{x}.png' for x in ('pre','pre_bag','post','inspect_bag','refresh_shop')];o=dict(sample_id=sid,action=v.action('equip',3),frames=[paths[0],paths[2]],pre_bag=paths[1],queries=dict(inspect_bag=paths[3],refresh_shop=paths[4]));self.assertEqual(f.public_paths(public,o),[public/p for p in paths]);o['queries']['inspect_bag']='../private/truth.jsonl'
            with self.assertRaises(ValueError):f.public_paths(public,o)
    def test_gate(self):
        item={('constraint_vector','uniform_p0.5',0):dict(gate='reject')};self.assertEqual(f.execute(lambda *_:self.fail('read'),'constraint_vector','active_gate','uniform_p0.5',0,item),(2,0,0,0))
if __name__=='__main__':unittest.main(verbosity=2)
