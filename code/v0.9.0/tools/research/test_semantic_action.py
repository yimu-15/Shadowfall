"""Synthetic manifests exercise the audit, not real rendering."""
import copy,json,tempfile,unittest,io
from pathlib import Path
from PIL import Image
from validate_semantic_action import *


def transition(i,l,k,arm):
    y=arm=='success'
    before,slot=fixture(i,l,k); before['region_id']='town'
    committed=intervention_state(before,k,slot,arm); state=copy.deepcopy(committed)
    if k in ('buy','sell'): state.update(transaction_item_id='health_potion',gold_delta=committed['gold']-before['gold'],created_drop_id=-1)
    act=action(k,l)
    return dict(expected=y,dispatch=arm,dispatch_panel=1 if k=='buy' else 0,removed_popups=int(k=='use_potion' and y),before=before,committed=committed,after=copy.deepcopy(committed),rng_before=['1','2','3'],rng_committed=['1','2','3'],rng_after=['1','2','3'],request=dict(action_type=k,payload=act['payload'],action_id=1,timestamp_ms=3,tick=3),truth=dict(action_id=1,true_outcome=y,state=state,timestamp_ms=4,tick=4))


def make_smoke(run):
    pub=run/'public'; priv=run/'private'; pub.mkdir(); priv.mkdir()
    obs=[]; truth=[]; i=19; cache={}
    def frame(sid,name,code,ts):
        if code not in cache:
            im=Image.new('RGB',(960,540),(10,20,30)); im.paste((25,37,48),(118,456,828,484)); im.putpixel((0,0),(code,80,90)); buf=io.BytesIO(); im.save(buf,format="PNG"); png=buf.getvalue(); cache[code]=(png,digest(im.tobytes()),digest(png))
        png,rgb_hash,png_hash=cache[code]; rel=f'frames/{sid}/{name}.png'; p=pub/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(png)
        return dict(path=rel,width=960,height=540,rgb_sha256=rgb_hash,png_sha256=png_hash,capture_ms=ts,observed_tick=ts)
    for a,k in enumerate(ACTIONS):
        for l in range(2):
            for j,m in enumerate(MODES):
                pid=f'{1000+a*10+l*5+j:032x}'
                for z,arm in enumerate(ARMS):
                    sid=f'{1+a*50+l*25+j*5+z:032x}'; t=transition(i,l,k,arm); base=30*(a*2+l)+1
                    pb=frame(sid,'pre_bag',base,1); pre=frame(sid,'pre',base+1,2); post=frame(sid,'post',base+2+z if m=='clean' else base+1,5)
                    queries={}; paths={}
                    for h,q in enumerate(QUERIES):
                        # Equip intentionally has a fresh shop collision in this synthetic fixture.
                        code=(base if h==0 else base+1) if persistent(m,q) else base+7+5*h+(0 if k=='equip' and h==1 else z)
                        f=frame(sid,q,code,7+3*h); paths[q]=f['path']; queries[q]=dict(query=q,panel=h,start_ms=6+3*h,end_ms=8+3*h,frame=f,state_before=t['committed'],state_after=t['committed'],rng_before=t['rng_before'],rng_after=t['rng_after'],requests=1,truths=1,restored_shop=True)
                    t.update(sample_id=sid,pair_id=pid,context=dict(index=i,layout=l,kind=k),regime=m,capture=[pre,post],pre_bag=pb,queries=queries); truth.append(t)
                    obs.append(dict(sample_id=sid,action=action(k,l),frames=[pre['path'],post['path']],pre_bag=pb['path'],queries=paths))
    for p,data in [(pub/'observations.jsonl',sorted(obs,key=lambda r:r['sample_id'])),(priv/'truth.jsonl',truth),(priv/'run.jsonl',[dict(schema=SCHEMA,split='smoke',fixture='ending_adventure',game_version='0.3.0',paused=True,failure_mechanism='research_semantic_intervention',query_order=list(QUERIES),worktree_supplied='clean',capture_commit_supplied='a'*40,width=960,height=540,contexts=1,count=200,actions=list(ACTIONS),layouts=2,heal_popup_suppressed=True,all_receipts_masked=True,arms=list(ARMS))])]:
        p.write_text(''.join(json.dumps(r)+'\n' for r in data),encoding='utf-8')
    (run/'COMPLETE').write_text(SCHEMA+'\n')
    return obs,truth


class Tests(unittest.TestCase):
    def test_all_transitions(self):
        for i in (*range(6),19):
            for l in range(2):
                for k in ACTIONS:
                    states=[]
                    for arm in ARMS:
                        t=transition(i,l,k,arm); check_transition(t,i,l,k); states.append(t['committed'])
                    self.assertEqual(len({json.dumps(s,sort_keys=True) for s in states}),5)
    def test_partial(self):
        for k in ('buy','sell','use_potion'):
            t=transition(0,0,k,'partial'); self.assertEqual(t['before']['potion_count'],t['committed']['potion_count'])
        t=transition(0,0,'equip','partial'); self.assertEqual(t['committed']['equipped_weapon'],'')
    def test_wrong(self):
        self.assertEqual(transition(0,0,'buy','wrong')['committed']['gold'],10998)
        self.assertEqual(transition(0,0,'sell','wrong')['committed']['gold'],11013)
        self.assertEqual(transition(0,0,'equip','wrong')['committed']['equipped_armor'],'leather_armor')
        self.assertEqual(transition(0,1,'equip','wrong')['committed']['equipped_weapon'],'rusted_blade')
    def test_cap(self):
        self.assertEqual(transition(19,1,'use_potion','partial')['committed']['player_hp'],100)
    def test_label(self):
        t=transition(0,0,'buy','partial'); t['truth']['true_outcome']=True
        with self.assertRaises(ValueError): check_transition(t,0,0,'buy')
    def test_mutation(self):
        t=transition(0,0,'buy','partial'); t['committed']['gold']+=1
        with self.assertRaises(ValueError): check_transition(t,0,0,'buy')
    def test_event(self):
        t=transition(0,0,'equip','wrong'); t['request']['payload']['slot']=3
        with self.assertRaises(ValueError): check_transition(t,0,0,'equip')
    def test_rng(self):
        t=transition(0,0,'equip','wrong'); t['rng_after']=['0','0','0']
        with self.assertRaises(ValueError): check_transition(t,0,0,'equip')
    def test_full_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); make_smoke(run); r,_=validate(run)
            self.assertEqual(r['samples'],200); self.assertEqual(r['matched_sets'],40)
            self.assertEqual(r['pooled']['pre_both']['empirical_error'],.2)
            self.assertEqual(r['pooled']['pre_both']['zero_error_coverage'],0)
            for c in r['balanced_contrasts'].values():
                self.assertEqual(c['pooled']['pre_both']['samples'],80)
                self.assertEqual(c['pooled']['pre_both']['empirical_error'],.5)
    def test_public_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); obs,_=make_smoke(run); obs[0]['dispatch']='partial'; (run/'public/observations.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in obs))
            with self.assertRaisesRegex(ValueError,'public schema'): validate(run)

if __name__=='__main__': unittest.main(verbosity=2)
