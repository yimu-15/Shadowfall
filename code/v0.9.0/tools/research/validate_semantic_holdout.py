"""Read-only audit of counterfactual dispatch capture. Evaluator only."""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image
from validate_pilot import require, rows, digest
from validate_fault import image_hash
from validate_active_bidirectional import check_query, persistent, MODES, QUERIES

SCHEMA = 'sf-semantic-holdout-1'
ACTIONS = ('buy','sell','equip','use_potion')
ARMS = ('success','dropped','partial','wrong','nuisance')
SPLITS = {'smoke': (18,), 'holdout': tuple(range(6,18))}
ID = re.compile(r'[0-9a-f]{32}')
FRAMES = ('pre_bag','pre','post',*QUERIES)
VIEWS = {'pre_shop_only':('pre',), 'pre_bag_only':('pre_bag',), 'pre_both':('pre','pre_bag'),
         'initial_shop':('pre','post'), 'initial':('pre','pre_bag','post'),
         'bag':('pre','pre_bag','post','inspect_bag'), 'shop':('pre','pre_bag','post','refresh_shop'),
         'both':('pre','pre_bag','post',*QUERIES)}


def fixture(index, layout, kind):
    require(layout in range(4) and kind in ACTIONS,'fixture')
    slot=(0,3,2,6)[layout]
    items=['']*12; items[1]='rusted_blade'; items[5]='leather_armor'
    items[slot]=('rusted_blade' if layout%2==0 else 'leather_armor') if kind=='equip' else 'health_potion'
    qty=[int(bool(x)) for x in items]
    if kind!='equip': qty[slot]=(1,3,2,4)[layout]
    return dict(gold=11003+79*index,player_hp=(25,70,40,60)[layout]+index,player_max_hp=100,
                inventory_items=items,inventory_quantities=qty,potion_count=0 if kind=='equip' else qty[slot],
                equipped_weapon='',equipped_armor='',base_attack=12,attack_damage=12,defense=0),slot


def action(kind,layout):
    slot=(0,3,2,6)[layout]
    return dict(type=kind,payload={'shop_row':0} if kind=='buy' else dict(slot=slot,quick=False) if kind=='use_potion' else dict(slot=slot))


def expected_state(before,kind,slot,label):
    from copy import deepcopy
    state=deepcopy(before)
    if not label: return state
    items=state['inventory_items']; qty=state['inventory_quantities']
    if kind=='buy':
        state['gold']-=10; qty[slot]+=1; state['potion_count']+=1
    elif kind in ('sell','use_potion'):
        qty[slot]-=1; state['potion_count']-=1
        if qty[slot]==0: items[slot]=''
        if kind=='sell': state['gold']+=5
        else: state['player_hp']=min(state['player_max_hp'],state['player_hp']+35)
    else:
        item=items[slot]; items[slot]=''; qty[slot]=0
        if item=='rusted_blade': state.update(equipped_weapon=item,attack_damage=state['base_attack']+3)
        elif item=='leather_armor': state.update(equipped_armor=item,defense=2)
        else: raise ValueError('equip fixture item')
    return state


def intervention_state(before,kind,slot,arm):
    from copy import deepcopy
    require(arm in ARMS,'unknown arm')
    if arm in ('success','dropped'): return expected_state(before,kind,slot,arm=='success')
    state=deepcopy(before)
    if arm=='nuisance':
        key='gold' if kind=='use_potion' else 'player_hp'; state[key]+=1
    elif arm=='partial':
        if kind=='buy': state['gold']-=10
        elif kind=='sell': state['gold']+=5
        elif kind=='use_potion': state['player_hp']=min(state['player_max_hp'],state['player_hp']+35)
        else: state['inventory_items'][slot]=''; state['inventory_quantities'][slot]=0
    elif arm=='wrong':
        if kind in ('buy','sell'):
            state=expected_state(before,kind,slot,True)
            state['gold']=before['gold']+(-5 if kind=='buy' else 10)
        elif kind=='equip':
            state=expected_state(before,kind,5 if slot in (0,2) else 1,True)
        else:
            state=expected_state(before,kind,slot,True); state['player_hp']=before['player_hp']
    require(state!=before and state!=expected_state(before,kind,slot,True),'intervention overlaps success/drop')
    return state


def check_transition(t,index,layout,kind):
    before,commit,after=(t[k] for k in ('before','committed','after'))
    fields,slot=fixture(index,layout,kind); label=t['truth']['true_outcome']
    arm=t['dispatch']; require(arm in ARMS and type(label) is bool and label is t['expected'] and label==(arm=='success'),'dispatch label')
    require(all(before[k]==v for k,v in fields.items()) and before['region_id']=='town','fixture mismatch')
    require(t['dispatch_panel']==(1 if kind=='buy' else 0),'dispatch panel')
    require(t['removed_popups']==int(kind=='use_potion' and label),'popup suppression')
    require(commit==intervention_state(before,kind,slot,arm) and after==commit,'illegal transition or query mutation')
    req,tr=t['request'],t['truth']; act=action(kind,layout)
    require(req['action_type']==act['type'] and req['payload']==act['payload'] and req['action_id']==tr['action_id'],'request join')
    truth=dict(commit)
    if kind in ('buy','sell'): truth.update(transaction_item_id='health_potion',gold_delta=commit['gold']-before['gold'],created_drop_id=-1)
    require(tr['state']==truth,'truth state mismatch')
    rng=t['rng_before']; require(rng==t['rng_committed']==t['rng_after'] and len(rng)==3 and all(isinstance(x,str) and re.fullmatch(r'-?\d+',x) for x in rng),'RNG mutation')
    return label,before,rng


def bound(records, view):
    g=defaultdict(Counter)
    for r in records: g[(r['action_key'],*tuple(r[k] for k in view))][r['label']]+=1
    n=len(records); ambiguous=sum(sum(c.values()) for c in g.values() if c[True] and c[False]); errors=sum(min(c[True],c[False]) for c in g.values())
    return dict(samples=n,groups=len(g),ambiguous_samples=ambiguous,min_errors=errors,empirical_error=errors/n,zero_error_coverage=(n-ambiguous)/n)


def pair_check(a,b):
    require(a['arm']!=b['arm'] and a['context']==b['context'] and a['mode']==b['mode'] and a['before']==b['before'] and a['rng']==b['rng'],'paired initial state mismatch')
    require(a['pre']==b['pre'] and a['pre_bag']==b['pre_bag'],'paired pre RGB mismatch')
    if a['mode']!='clean': require(a['post']==b['post'],'paired post replay')
    for q in QUERIES:
        if persistent(a['mode'],q): require(a[q]==b[q],'paired query replay')


def validate(run):
    require((run/'COMPLETE').read_text(encoding='utf-8').strip()==SCHEMA,'completion marker')
    public,private=run/'public',run/'private'
    obs,truth,meta=rows(public/'observations.jsonl'),rows(private/'truth.jsonl'),rows(private/'run.jsonl')
    require(len(meta)==1,'metadata count'); m=meta[0]; split=m['split']; require(split in SPLITS,'split'); indices=SPLITS[split]; n=len(indices)*len(ACTIONS)*4*len(MODES)*len(ARMS)
    require(m['schema']==SCHEMA and re.fullmatch(r'[0-9a-f]{64}',m['freeze_sha256']) and m['game_version']=='0.3.0' and m['fixture']=='ending_adventure' and m['paused'] is True and m['failure_mechanism']=='research_semantic_intervention' and m['query_order']==list(QUERIES),'protocol metadata')
    require(m['worktree_supplied']=='clean' and re.fullmatch(r'[0-9a-f]{40}',m['capture_commit_supplied']) and m['actions']==list(ACTIONS) and m['layouts']==4 and m['heal_popup_suppressed'] is True and m['all_receipts_masked'] is True and m['arms']==list(ARMS),'capture provenance')
    require((m['width'],m['height'],m['contexts'],m['count'])==(960,540,len(indices),n) and len(obs)==len(truth)==n,'counts')
    lookup={t['sample_id']:t for t in truth}; require(len(lookup)==n,'duplicate truth ID')
    seen=set(); files={'observations.jsonl'}; pairs=defaultdict(list); counts=Counter(); records=[]; owners={}; indexed={}
    for o in obs:
        require(set(o)=={'sample_id','action','frames','pre_bag','queries'} and set(o['queries'])==set(QUERIES),'public schema leak')
        sid=o['sample_id']; require(isinstance(sid,str) and ID.fullmatch(sid) and sid not in seen and sid in lookup,'sample ID'); seen.add(sid)
        t=lookup[sid]; pid=t['pair_id']; require(isinstance(pid,str) and ID.fullmatch(pid),'pair ID')
        c=t['context']; require(set(c)=={'index','layout','kind'},'context schema'); i,l,kind=c['index'],c['layout'],c['kind']; mode=t['regime']
        require(i in indices and l in range(4) and kind in ACTIONS and mode in MODES and o['action']==action(kind,l),'context/regime')
        label,before,rng=check_transition(t,i,l,kind)
        pre,post=t['capture']; pb=t['pre_bag']; req,tr=t['request'],t['truth']
        for k,e in [('capture_ms','timestamp_ms'),('observed_tick','tick')]:
            require(pb[k]<=pre[k]<=req[e]<=tr[e]<=post[k],'transaction chronology')
        require(o['frames']==[f'frames/{sid}/pre.png',f'frames/{sid}/post.png'],'initial paths')
        arm=t['dispatch']; r=dict(label=label,arm=arm,context=c,mode=mode,before=before,rng=rng,action_key=json.dumps(o['action'],sort_keys=True))
        def verify(name,rel,entry):
            require(rel==f'frames/{sid}/{name}.png','frame path'); files.add(rel); h=image_hash(public,rel,entry)
            with Image.open(public/rel) as im:
                crop=im.convert('RGB').crop((124,458,824,482)); require(all(lo==hi for lo,hi in crop.getextrema()),'receipt mask not uniform')
                color=crop.getpixel((0,0)); require(color==(25,37,48),'receipt mask color')
            require(owners.setdefault(h,i)==i,'exact RGB crosses contexts'); return h
        for name,rel,entry in [('pre_bag',o['pre_bag'],pb),('pre',o['frames'][0],pre),('post',o['frames'][1],post)]: r[name]=verify(name,rel,entry)
        if mode!='clean': require(r['post']==r['pre'],'post not own replay')
        require(set(t['queries'])==set(QUERIES),'query schema')
        last=post['capture_ms']; tick=post['observed_tick']
        for q in QUERIES:
            v=t['queries'][q]; last=check_query(v,q,t['committed'],rng,last)
            require(tick<=v['frame']['observed_tick'],'query tick order'); tick=v['frame']['observed_tick']
            r[q]=verify(q,o['queries'][q],v['frame'])
            if persistent(mode,q): require(r[q]==r['pre_bag' if q=='inspect_bag' else 'pre'],'wrong-panel or non-own replay')
        key=(i,l,kind,mode,arm); counts[key]+=1; indexed[key]=r; pairs[pid].append(r); records.append(r)
    require(counts==Counter({(i,l,k,m,y):1 for i in indices for l in range(4) for k in ACTIONS for m in MODES for y in ARMS}),'factorial coverage')
    require(len(pairs)==n//len(ARMS) and not (set(pairs)&seen),'pair count/IDs')
    for pair in pairs.values():
        require(len(pair)==len(ARMS) and {r['arm'] for r in pair}==set(ARMS),'matched set arms')
        for other in pair[1:]: pair_check(pair[0],other)
    # Every fresh query must agree with the clean arm of the same execution branch.
    for (i,l,kind,mode,y),r in indexed.items():
        clean=indexed[i,l,kind,'clean',y]
        require(r['before']==clean['before'] and r['rng']==clean['rng'] and r['pre']==clean['pre'] and r['pre_bag']==clean['pre_bag'],'regime changed pre-state')
        for q in QUERIES:
            if not persistent(mode,q): require(r[q]==clean[q],'fresh query differs from clean reference')
    require([o['sample_id'] for o in obs]==sorted(seen) and seen==set(lookup),'manifest order/join')
    require({p.relative_to(public).as_posix() for p in public.rglob('*') if p.is_file()}==files,'unexpected public files')
    require({p.relative_to(private).as_posix() for p in private.rglob('*') if p.is_file()}=={'truth.jsonl','run.jsonl'},'unexpected private files')
    pooled={k:bound(records,v) for k,v in VIEWS.items()}
    for k in ('pre_shop_only','pre_bag_only','pre_both'):
        require(pooled[k]['min_errors']==n//len(ARMS) and pooled[k]['ambiguous_samples']==n,'precondition leakage')
    report=dict(schema=SCHEMA,split=split,source_run=run.name,contexts=len(indices),samples=n,matched_sets=n//len(ARMS),arms=list(ARMS),successes=n//len(ARMS),negatives=n-n//len(ARMS),public_frames=5*n,queries=2*n,capture_commit_supplied=m['capture_commit_supplied'],freeze_sha256=m['freeze_sha256'],actions=list(ACTIONS),pooled=pooled,
                by_regime={mode:{k:bound([r for r in records if r['mode']==mode],v) for k,v in VIEWS.items()} for mode in MODES},
                by_layout={str(l):{k:bound([r for r in records if r['context']['layout']==l],v) for k,v in VIEWS.items()} for l in range(4)},
                by_action={kind:{k:bound([r for r in records if r['context']['kind']==kind],v) for k,v in VIEWS.items()} for kind in ACTIONS},
                by_action_regime={kind:{mode:{k:bound([r for r in records if r['context']['kind']==kind and r['mode']==mode],v) for k,v in VIEWS.items()} for mode in MODES} for kind in ACTIONS},
                manifest_sha256={str(p.relative_to(run)):digest(p.read_bytes()) for p in (public/'observations.jsonl',private/'truth.jsonl',private/'run.jsonl')},
                balanced_contrasts={arm:{'pooled':{k:bound([r for r in records if r['arm'] in ('success',arm)],v) for k,v in VIEWS.items()},'by_action':{kind:{k:bound([r for r in records if r['arm'] in ('success',arm) and r['context']['kind']==kind],v) for k,v in VIEWS.items()} for kind in ACTIONS}} for arm in ARMS[1:]},
                note='Matched five-arm synthetic authority interventions; success prevalence 1/5; balanced contrasts reuse successes and are not independent. All receipts masked, heal popup suppressed, fixed-order offline queries, empirical RGB bounds not model test performance.')
    return report,set(owners)


def main():
    import frozen_semantic as f
    import validate_semantic_action as legacy
    p=argparse.ArgumentParser(); p.add_argument('run',type=Path); p.add_argument('--report',type=Path,required=True); a=p.parse_args()
    root=Path('data/research'); bundle,sha=f.check(root); run=a.run.resolve()
    require(run.parent==root.resolve(),'research root')
    report,hashes=validate(run)
    require(report['freeze_sha256']==sha and report['capture_commit_supplied']==bundle['commit'],'freeze/capture mismatch')
    against=[]
    for name in (f.b.e.DEV,f.SMOKE_OLD):
        old,hh=legacy.validate(root/name); ref=f.read_json(root/(name+'_audit.json')); require(f.p.sha(root/(name+'_audit.json'))==(f.b.e.AUDIT if name==f.b.e.DEV else f.OLD_SMOKE_SHA),'legacy audit changed'); require(old=={k:x for k,x in ref.items() if k!='against'},'legacy capture audit mismatch'); require(not hashes&hh,'legacy RGB overlap'); against.append(dict(run=name,exact_rgb_overlap=0))
    if report['split']=='holdout':
        smoke=f.smoke_check(root,bundle,sha); sr,hh=validate(root/smoke['source_run']); require(not hashes&hh,'smoke RGB overlap'); against.append(dict(run=sr['source_run'],exact_rgb_overlap=0))
    report['against']=against
    target=a.report.resolve(); require(target==root.resolve()/(run.name+'_audit.json'),'audit report path')
    with target.open('x',encoding='utf-8',newline='\n') as out:json.dump(report,out,indent=2);out.write('\n')
    print('SF_SEM_HOLD_AUDIT: PASS '+json.dumps({k:report[k] for k in ('split','contexts','samples','matched_sets','public_frames','pooled','against')},sort_keys=True))

if __name__=='__main__':main()
