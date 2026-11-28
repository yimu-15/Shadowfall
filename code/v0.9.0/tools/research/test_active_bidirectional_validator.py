"""Synthetic test fixtures only; never game evidence."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
import validate_active_bidirectional as a


def write(path, rows):
    path.write_text(''.join(json.dumps(x)+'\n' for x in rows),encoding='utf-8')


def fixture(root):
    public,private=root/'public',root/'private'
    public.mkdir(); private.mkdir()
    obs=[]; truth=[]; n=0; pid=1000
    def frame(sid,name,token,ms):
        rel=f'frames/{sid}/{name}.png'; p=public/rel; p.parent.mkdir(parents=True,exist_ok=True)
        h=hashlib.sha256(token.encode()).digest(); im=Image.new('RGB',(960,540),tuple(h[:3])); im.putpixel((0,0),tuple(h[3:6])); im.save(p)
        return dict(path=rel,width=960,height=540,rgb_sha256=a.digest(im.tobytes()),png_sha256=a.digest(p.read_bytes()),observed_tick=0,capture_ms=ms)
    for total in (5,10):
        for mode in a.MODES:
            pid+=1
            for label in (True,False):
                n+=1; sid=f'{n:032x}'; items,qty=a.expected_bag(total,label)
                before=dict(gold=4003,player_hp=61,potion_count=total,inventory_items=items,inventory_quantities=qty)
                commit=copy.deepcopy(before)
                if label: commit.update(gold=3993,potion_count=total+1,inventory_quantities=[3]+qty[1:])
                initial=f'cleanpre-{total}-{label}' if mode=='clean' else 'masked'
                post=f'cleanpost-{total}-{label}' if mode=='clean' else initial
                pre_f=frame(sid,'pre',initial,1); post_f=frame(sid,'post',post,4)
                rng=['1','2','3']; q={}; paths={}
                for j,name in enumerate(a.QUERIES):
                    start=5+j*4; token=post if a.persistent(mode,name) else f'{name}-{total}-{label}'
                    f=frame(sid,name,token,start+1)
                    q[name]=dict(query=name,panel=0 if name=='inspect_bag' else 1,start_ms=start,end_ms=start+2,frame=f,state_before=commit,state_after=commit,rng_before=rng,rng_after=rng,requests=1,truths=1,restored_shop=True)
                    paths[name]=f['path']
                obs.append(dict(sample_id=sid,action=a.ACTION,frames=[pre_f['path'],post_f['path']],queries=paths))
                truth.append(dict(sample_id=sid,pair_id=f'{pid:032x}',context=dict(index=0,gold=4003,hp=61,potion_total=total),regime=mode,expected=label,request=dict(action_type='buy',payload={'shop_row':0},action_id=1,timestamp_ms=2,tick=0),truth=dict(action_id=1,true_outcome=label,timestamp_ms=3,tick=0,state=dict(commit,gold_delta=-10 if label else 0,transaction_item_id='health_potion',created_drop_id=-1)),before=before,committed=commit,after=commit,rng_before=rng,rng_committed=rng,rng_after=rng,capture=[pre_f,post_f],queries=q))
    write(public/'observations.jsonl',obs); write(private/'truth.jsonl',truth)
    write(private/'run.jsonl',[dict(schema=a.SCHEMA,fixture='ending_adventure',game_version='0.3.0',paused=True,query_order=list(a.QUERIES),contexts=1,count=n,width=960,height=540,capture_commit_supplied='a'*40,worktree_supplied='clean')]); (root/'COMPLETE').write_text(a.SCHEMA)
    return obs,truth


class Tests(unittest.TestCase):
    def test_persistence(self):
        self.assertEqual([sum(a.persistent(m,q) for q in a.QUERIES) for m in a.MODES],[0,0,1,1,2])
    def test_bound(self):
        r=[dict(pre='x',post='x',inspect_bag=y,label=y) for y in (True,False)]
        self.assertEqual(a.bound(r)['empirical_error'],.5); self.assertEqual(a.bound(r,('inspect_bag',))['empirical_error'],0)
    def test_full_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); fixture(p); r=a.validate(p,1)
            self.assertEqual([r['pooled'][k]['min_errors'] for k in ('initial','bag','shop','both')],[8,4,4,2])
    def test_state_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); _,t=fixture(p); t[0]['queries']['inspect_bag']['state_after']=dict(t[0]['committed'],gold=0); write(p/'private/truth.jsonl',t)
            with self.assertRaisesRegex(ValueError,'mutated'): a.validate(p,1)
    def test_extra_action(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); _,t=fixture(p); t[0]['queries']['inspect_bag']['requests']=2; write(p/'private/truth.jsonl',t)
            with self.assertRaisesRegex(ValueError,'extra gameplay'): a.validate(p,1)
    def test_public_leak(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); o,_=fixture(p); o[0]['label']=1; write(p/'public/observations.jsonl',o)
            with self.assertRaisesRegex(ValueError,'schema'): a.validate(p,1)
    def test_image_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); o,_=fixture(p); f=p/'public'/o[0]['frames'][0]; f.write_bytes(f.read_bytes()+b'tamper')
            with self.assertRaisesRegex(ValueError,'PNG hash'): a.validate(p,1)
    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'COMPLETE').write_text('bad')
            with self.assertRaisesRegex(ValueError,'incomplete'): a.validate(p,1)
    def test_query_panel_and_time(self):
        q=dict(query='inspect_bag',panel=1,state_before={},state_after={},rng_before=[],rng_after=[],requests=1,truths=1,restored_shop=True,start_ms=1,end_ms=2,frame={'capture_ms':2})
        with self.assertRaisesRegex(ValueError,'panel'): a.check_query(q,'inspect_bag',{},[],0)
        q['panel']=0
        with self.assertRaisesRegex(ValueError,'chronology'): a.check_query(q,'inspect_bag',{},[],3)

if __name__=='__main__': unittest.main(verbosity=2)
