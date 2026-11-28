"""Synthetic manifests exercise the audit, not real rendering."""
import copy,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from validate_multi_action import *


def transition(i,l,k,y):
    before,slot=fixture(i,l,k); before['region_id']='town'
    committed=expected_state(before,k,slot,y); state=copy.deepcopy(committed)
    if k in ('buy','sell'): state.update(transaction_item_id='health_potion',gold_delta=committed['gold']-before['gold'],created_drop_id=-1)
    act=action(k,l)
    return dict(expected=y,dispatch='executed' if y else 'dropped',dispatch_panel=1 if k=='buy' else 0,removed_popups=int(k=='use_potion' and y),before=before,committed=committed,after=copy.deepcopy(committed),rng_before=['1','2','3'],rng_committed=['1','2','3'],rng_after=['1','2','3'],request=dict(action_type=k,payload=act['payload'],action_id=1,timestamp_ms=3,tick=3),truth=dict(action_id=1,true_outcome=y,state=state,timestamp_ms=4,tick=4))


def make_smoke(run):
    pub=run/'public'; priv=run/'private'; pub.mkdir(); priv.mkdir()
    obs=[]; truth=[]; i=19
    def frame(sid,name,code,ts):
        im=Image.new('RGB',(960,540),(10,20,30)); im.putpixel((0,0),(code,80,90)); rel=f'frames/{sid}/{name}.png'; p=pub/rel; p.parent.mkdir(parents=True,exist_ok=True); im.save(p)
        return dict(path=rel,width=960,height=540,rgb_sha256=digest(im.tobytes()),png_sha256=digest(p.read_bytes()),capture_ms=ts,observed_tick=ts)
    for a,k in enumerate(ACTIONS):
        for l in range(2):
            for j,m in enumerate(MODES):
                pid=f'{1000+a*10+l*5+j:032x}'
                for y in (False,True):
                    sid=f'{1+a*20+l*10+j*2+int(y):032x}'; t=transition(i,l,k,y); base=20*(a*2+l)+1
                    pb=frame(sid,'pre_bag',base,1); pre=frame(sid,'pre',base+1,2); post=frame(sid,'post',base+2+int(y) if m=='clean' else base+1,5)
                    queries={}; paths={}
                    for h,q in enumerate(QUERIES):
                        # Equip intentionally has a fresh shop collision in this synthetic fixture.
                        code=(base if h==0 else base+1) if persistent(m,q) else base+4+2*h+(0 if k=='equip' and h==1 else int(y))
                        f=frame(sid,q,code,7+3*h); paths[q]=f['path']; queries[q]=dict(query=q,panel=h,start_ms=6+3*h,end_ms=8+3*h,frame=f,state_before=t['committed'],state_after=t['committed'],rng_before=t['rng_before'],rng_after=t['rng_after'],requests=1,truths=1,restored_shop=True)
                    t.update(sample_id=sid,pair_id=pid,context=dict(index=i,layout=l,kind=k),regime=m,capture=[pre,post],pre_bag=pb,queries=queries); truth.append(t)
                    obs.append(dict(sample_id=sid,action=action(k,l),frames=[pre['path'],post['path']],pre_bag=pb['path'],queries=paths))
    for p,data in [(pub/'observations.jsonl',sorted(obs,key=lambda r:r['sample_id'])),(priv/'truth.jsonl',truth),(priv/'run.jsonl',[dict(schema=SCHEMA,split='smoke',fixture='ending_adventure',game_version='0.3.0',paused=True,failure_mechanism='research_dispatch_drop',query_order=list(QUERIES),worktree_supplied='clean',capture_commit_supplied='a'*40,width=960,height=540,contexts=1,count=80,actions=list(ACTIONS),layouts=2,heal_popup_suppressed=True)])]:
        p.write_text(''.join(json.dumps(r)+'\n' for r in data),encoding='utf-8')
    (run/'COMPLETE').write_text(SCHEMA+'\n')
    return obs,truth


class Tests(unittest.TestCase):
    def test_transitions(self):
        for i in range(20):
            for l in range(2):
                for k in ACTIONS:
                    for y in (True,False): check_transition(transition(i,l,k,y),i,l,k)
    def test_gold(self):
        self.assertEqual(transition(0,0,'buy',True)['committed']['gold'],7993)
        self.assertEqual(transition(0,0,'sell',True)['committed']['gold'],8008)
    def test_equip(self):
        self.assertEqual(transition(0,0,'equip',True)['committed']['attack_damage'],15)
        self.assertEqual(transition(0,1,'equip',True)['committed']['defense'],2)
    def test_heal(self):
        self.assertEqual(transition(0,0,'use_potion',True)['committed']['player_hp'],60)
        self.assertEqual(transition(0,1,'use_potion',True)['committed']['player_hp'],100)
    def test_mutation(self):
        t=transition(1,1,'sell',False); t['committed']['gold']+=5
        with self.assertRaises(ValueError): check_transition(t,1,1,'sell')
    def test_event(self):
        t=transition(0,0,'equip',True); t['request']['payload']['slot']=3
        with self.assertRaises(ValueError): check_transition(t,0,0,'equip')
    def test_popup(self):
        t=transition(0,0,'use_potion',True); t['removed_popups']=0
        with self.assertRaises(ValueError): check_transition(t,0,0,'use_potion')
    def test_rng(self):
        t=transition(0,0,'buy',True); t['rng_after'][0]='0'
        with self.assertRaises(ValueError): check_transition(t,0,0,'buy')
    def test_bound_action(self):
        r=[dict(label=True,pre='a',action_key='buy'),dict(label=False,pre='a',action_key='sell')]
        self.assertEqual(bound(r,('pre',))['empirical_error'],0)
    def test_full_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); make_smoke(run); r,_=validate(run)
            self.assertEqual(r['samples'],80); self.assertEqual(r['pooled']['pre_both']['empirical_error'],.5)
            self.assertEqual(len(r['by_action']),4); self.assertEqual(r['by_action']['equip']['both']['samples'],20)
            self.assertGreater(r['by_action_regime']['equip']['transient']['shop']['empirical_error'],0)
    def test_public_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp); obs,_=make_smoke(run); obs[0]['label']=True; (run/'public/observations.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in obs))
            with self.assertRaisesRegex(ValueError,'public schema'): validate(run)

if __name__=='__main__': unittest.main(verbosity=2)
