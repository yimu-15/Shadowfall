"""Synthetic audit tests; no claim of Godot rendering validation."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from validate_counterfactual import *


def transition(i,l,y):
    items,qty,dest,total=layout_state(i,l)
    before=dict(gold=5003+67*i,player_hp=71+i,inventory_items=items,inventory_quantities=qty,potion_count=total,region_id='town')
    commit=copy.deepcopy(before)
    if y:
        commit['gold']-=10; commit['potion_count']+=1
        commit['inventory_items'][dest]='health_potion'; commit['inventory_quantities'][dest]+=1
    return dict(expected=y,dispatch='executed' if y else 'dropped',before=before,committed=commit,after=copy.deepcopy(commit),rng_before=['1','2','3'],rng_committed=['1','2','3'],rng_after=['1','2','3'],request=dict(action_type='buy',payload={'shop_row':0},action_id=1,timestamp_ms=3,tick=3),truth=dict(action_id=1,true_outcome=y,state=dict(commit,transaction_item_id='health_potion',gold_delta=-10 if y else 0,created_drop_id=-1),timestamp_ms=4,tick=4))


def make_smoke(run):
    pub=run/'public'; priv=run/'private'; pub.mkdir(); priv.mkdir()
    obs=[]; truth=[]; i=19
    def frame(sid,name,code,ts):
        im=Image.new('RGB',(960,540),(10,20,30)); im.putpixel((0,0),(code,80,90)); rel=f'frames/{sid}/{name}.png'; p=pub/rel; p.parent.mkdir(parents=True,exist_ok=True); im.save(p)
        return dict(path=rel,width=960,height=540,rgb_sha256=digest(im.tobytes()),png_sha256=digest(p.read_bytes()),capture_ms=ts,observed_tick=ts)
    for l in range(3):
        for j,m in enumerate(MODES):
            pid=f'{1000+l*5+j:032x}'
            for y in (False,True):
                sid=f'{1+l*10+j*2+int(y):032x}'; t=transition(i,l,y); base=30*l+1
                pb=frame(sid,'pre_bag',base,1); pre=frame(sid,'pre',base+1,2); post=frame(sid,'post',base+2+int(y) if m=='clean' else base+1,5)
                queries={}; paths={}
                for k,q in enumerate(QUERIES):
                    code=(base if k==0 else base+1) if persistent(m,q) else base+4+2*k+int(y)
                    f=frame(sid,q,code,7+3*k); paths[q]=f['path']; queries[q]=dict(query=q,panel=k,start_ms=6+3*k,end_ms=8+3*k,frame=f,state_before=t['committed'],state_after=t['committed'],rng_before=t['rng_before'],rng_after=t['rng_after'],requests=1,truths=1,restored_shop=True)
                t.update(sample_id=sid,pair_id=pid,context=dict(index=i,layout=l),regime=m,capture=[pre,post],pre_bag=pb,queries=queries); truth.append(t)
                obs.append(dict(sample_id=sid,action=ACTION,frames=[pre['path'],post['path']],pre_bag=pb['path'],queries=paths))
    for p,data in [(pub/'observations.jsonl',sorted(obs,key=lambda r:r['sample_id'])),(priv/'truth.jsonl',truth),(priv/'run.jsonl',[dict(schema=SCHEMA,split='smoke',fixture='ending_adventure',game_version='0.3.0',paused=True,failure_mechanism='research_dispatch_drop',query_order=list(QUERIES),worktree_supplied='clean',capture_commit_supplied='a'*40,width=960,height=540,contexts=1,count=30)])]:
        p.write_text(''.join(json.dumps(r)+'\n' for r in data),encoding='utf-8')
    (run/'COMPLETE').write_text(SCHEMA+'\n')
    return obs,truth


class Tests(unittest.TestCase):
    def test_layouts(self):
        for i in range(20):
            for l in range(3):
                for y in (True,False): check_transition(transition(i,l,y),i,l)
        self.assertEqual(layout_state(0,2)[2],0)
        self.assertEqual(layout_state(1,2)[2],7)
    def test_mutation(self):
        t=transition(1,1,False); t['committed']['gold']-=10
        with self.assertRaises(ValueError): check_transition(t,1,1)
    def test_wrong_destination(self):
        t=transition(0,2,True); t['committed']['inventory_quantities'][0]=0
        with self.assertRaises(ValueError): check_transition(t,0,2)
    def test_event(self):
        t=transition(0,0,True); t['truth']['action_id']=2
        with self.assertRaises(ValueError): check_transition(t,0,0)
    def test_rng(self):
        t=transition(0,0,True); t['rng_after'][0]='0'
        with self.assertRaises(ValueError): check_transition(t,0,0)
    def test_pair(self):
        a=dict(label=True,context={},mode='global_persistent',before={},rng=[],pre='a',pre_bag='b',post='a',inspect_bag='b',refresh_shop='a'); b=dict(a,label=False)
        pair_check(a,b); b['pre_bag']='c'
        with self.assertRaises(ValueError): pair_check(a,b)
    def test_bound(self):
        r=[dict(label=True,pre='a'),dict(label=False,pre='a')]
        self.assertEqual(bound(r,('pre',))['empirical_error'],.5)
        self.assertEqual(bound(r,('pre',))['zero_error_coverage'],0)
    def test_full_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); make_smoke(run); r,_=validate(run)
            self.assertEqual(r['samples'],30); self.assertEqual(r['pooled']['both']['min_errors'],3)
            self.assertEqual(r['pooled']['pre_both']['empirical_error'],.5)
    def test_wrong_panel_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); _,truth=make_smoke(run); t=next(t for t in truth if t['regime']=='global_persistent'); v=t['queries']['inspect_bag']['frame']; p=run/'public'/v['path']; p.write_bytes((run/'public'/t['capture'][0]['path']).read_bytes()); v.update(png_sha256=digest(p.read_bytes()),rgb_sha256=t['capture'][0]['rgb_sha256']); (run/'private/truth.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in truth))
            with self.assertRaisesRegex(ValueError,'wrong-panel'): validate(run)
    def test_public_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); obs,_=make_smoke(run); obs[0]['label']=True; (run/'public/observations.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in obs))
            with self.assertRaisesRegex(ValueError,'public schema'): validate(run)

if __name__=='__main__': unittest.main(verbosity=2)
