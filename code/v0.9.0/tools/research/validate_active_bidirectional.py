"""Evaluator only: audit fresh active-query pilot, never read historical splits.
All truth and regime fields are private; oracle results are descriptive only.
"""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from validate_pilot import require, rows, digest
from validate_fault import image_hash
from validate_equivalence import expected_bag, ACTION

SCHEMA = 'sf-active-bidirectional-1'
MODES = ('clean','transient','shop_persistent','bag_persistent','global_persistent')
QUERIES = ('inspect_bag','refresh_shop')
ID = re.compile(r'[0-9a-f]{32}')


def persistent(mode, query):
    return mode == 'global_persistent' or (mode, query) in (('shop_persistent','refresh_shop'),('bag_persistent','inspect_bag'))


def bound(records, queries=()):
    groups = defaultdict(Counter)
    for row in records:
        groups[tuple(row[k] for k in ('pre','post',*queries))][row['label']] += 1
    n = len(records)
    errors = sum(min(c[True],c[False]) for c in groups.values())
    ambiguous = sum(sum(c.values()) for c in groups.values() if c[True] and c[False])
    return dict(samples=n,groups=len(groups),ambiguous_samples=ambiguous,min_errors=errors,empirical_error=errors/n)


def check_transition(t, label, gold, hp, total):
    before,commit,after = (t[k] for k in ('before','committed','after'))
    items,qty = expected_bag(total,label)
    require(before['gold']==gold and before['player_hp']==hp and before['potion_count']==total and before['inventory_items']==items and before['inventory_quantities']==qty,'illegal fixture')
    expected = dict(before)
    if label:
        expected.update(gold=gold-10,potion_count=total+1,inventory_quantities=[3]+qty[1:])
    require(commit==expected and after==commit,'transaction/query state mutation')
    req,tr = t['request'],t['truth']
    require(req['action_type']=='buy' and req['payload']==ACTION['payload'] and req['action_id']==tr['action_id'],'event join')
    require(tr['state']['gold_delta']==(-10 if label else 0) and tr['state']['transaction_item_id']=='health_potion' and tr['state']['created_drop_id']==-1 and all(tr['state'].get(k)==v for k,v in commit.items()),'truth state mismatch')
    rng=t['rng_before']
    require(rng==t['rng_committed']==t['rng_after'] and len(rng)==3 and all(isinstance(x,str) and re.fullmatch(r'-?\d+',x) for x in rng),'RNG mutation')
    return before,commit,rng


def check_query(q, name, commit, rng, last_ms):
    require(q['query']==name and q['panel']==(0 if name=='inspect_bag' else 1),'query panel mismatch')
    require(q['state_before']==q['state_after']==commit and q['rng_before']==q['rng_after']==rng,'query mutated authoritative state/RNG')
    require(q['requests']==q['truths']==1 and q['restored_shop'] is True,'extra gameplay action or bad restoration')
    require(last_ms<=q['start_ms']<=q['frame']['capture_ms']<=q['end_ms'],'query chronology')
    return q['end_ms']


def validate(run, n_contexts=12):
    require((run/'COMPLETE').read_text(encoding='utf-8').strip()==SCHEMA,'incomplete capture')
    public,private=run/'public',run/'private'
    obs,truth,meta=rows(public/'observations.jsonl'),rows(private/'truth.jsonl'),rows(private/'run.jsonl')
    n=n_contexts*2*len(MODES)*2
    require(len(meta)==1,'metadata count')
    m=meta[0]
    require(m['worktree_supplied']=='clean' and re.fullmatch(r'[0-9a-f]{40}',m['capture_commit_supplied']),'capture provenance')
    require(m['schema']==SCHEMA and m['fixture']=='ending_adventure' and m['game_version']=='0.3.0' and m['paused'] is True and m['query_order']==list(QUERIES),'protocol metadata')
    require((m['contexts'],m['count'],m['width'],m['height'])==(n_contexts,n,960,540) and len(obs)==len(truth)==n,'counts')
    lookup={t['sample_id']:t for t in truth}
    require(len(lookup)==n,'duplicate truth ID')
    seen=set(); files={'observations.jsonl'}; pairs=defaultdict(list); counts=Counter(); records=[]; owners={}
    for o in obs:
        require(set(o)=={'sample_id','action','frames','queries'} and o['action']==ACTION and set(o['queries'])==set(QUERIES),'public schema/action leak')
        sid=o['sample_id']; require(isinstance(sid,str) and ID.fullmatch(sid) and sid not in seen and sid in lookup,'sample ID')
        seen.add(sid); t=lookup[sid]; pid=t['pair_id']; require(isinstance(pid,str) and ID.fullmatch(pid),'pair ID')
        c=t['context']; require(set(c)=={'index','gold','hp','potion_total'},'context schema')
        i,gold,hp,total=(c[k] for k in ('index','gold','hp','potion_total')); mode=t['regime']; label=t['truth']['true_outcome']
        require(type(label) is bool and label is t['expected'] and i in range(n_contexts) and gold==4003+53*i and hp==61+i and total in (5,10) and mode in MODES,'fixture context/label')
        before,commit,rng=check_transition(t,label,gold,hp,total)
        pre,post=t['capture']; req,tr=t['request'],t['truth']
        for key,ev in (('capture_ms','timestamp_ms'),('observed_tick','tick')):
            require(pre[key]<=req[ev]<=tr[ev]<=post[key],'transaction chronology')
        require(o['frames']==[f'frames/{sid}/pre.png',f'frames/{sid}/post.png'],'initial paths')
        result={'label':label,'mode':mode,'context':c,'before':before,'rng':rng}
        def verified(name,path,entry):
            require(path==f'frames/{sid}/{name}.png','frame path')
            h=image_hash(public,path,entry); files.add(path)
            require(owners.setdefault(h,i)==i,'exact RGB crosses pilot contexts')
            return h
        for name,path,entry in zip(('pre','post'),o['frames'],(pre,post)):
            result[name]=verified(name,path,entry)
        require((result['pre']==result['post'])==(mode!='clean'),'initial own replay mismatch')
        require(set(t['queries'])==set(QUERIES),'private query schema')
        last=post['capture_ms']; last_tick=post['observed_tick']
        for name in QUERIES:
            q=t['queries'][name]; last=check_query(q,name,commit,rng,last)
            require(last_tick<=q['frame']['observed_tick'],'query tick order'); last_tick=q['frame']['observed_tick']
            result[name]=verified(name,o['queries'][name],q['frame'])
            require((result[name]==result['post'])==persistent(mode,name),'query persistence mismatch')
        counts[(i,total,mode,label)]+=1; pairs[pid].append(result); records.append(result)
    require(counts==Counter({(i,t,m,y):1 for i in range(n_contexts) for t in (5,10) for m in MODES for y in (True,False)}),'factorial coverage')
    require(len(pairs)==n//2 and not (set(pairs)&seen),'pair count/ID collision')
    for a,b in pairs.values():
        require(a['label']!=b['label'] and a['context']==b['context'] and a['mode']==b['mode'] and a['rng']==b['rng'],'pair metadata')
        require({k:v for k,v in a['before'].items() if k not in {'inventory_items','inventory_quantities'}}=={k:v for k,v in b['before'].items() if k not in {'inventory_items','inventory_quantities'}},'pair differs outside hidden allocation')
        for name in ('pre','post',*QUERIES):
            same=(a['mode']!='clean') if name in ('pre','post') else persistent(a['mode'],name)
            require((a[name]==b[name])==same,'paired RGB contrast/equivalence')
    require([o['sample_id'] for o in obs]==sorted(seen) and seen==set(lookup),'manifest order/join')
    require({p.relative_to(public).as_posix() for p in public.rglob('*') if p.is_file()}==files,'unexpected public files')
    require({p.relative_to(private).as_posix() for p in private.rglob('*') if p.is_file()}=={'truth.jsonl','run.jsonl'},'unexpected private files')
    views={'initial':(), 'bag':('inspect_bag',), 'shop':('refresh_shop',), 'both':QUERIES}
    pooled={name:bound(records,q) for name,q in views.items()}
    by_mode={mode:{name:bound([r for r in records if r['mode']==mode],q) for name,q in views.items()} for mode in MODES}
    # These expected values are design checks, not hardcoded measured results.
    require([pooled[k]['min_errors'] for k in views]==[8*n_contexts,4*n_contexts,4*n_contexts,2*n_contexts],'unexpected pooled observation ambiguity')
    return {'schema':SCHEMA,'source_run':run.name,'contexts':n_contexts,'samples':n,'pairs':n//2,'public_frames':4*n,'queries':2*n,'capture_commit_supplied':m['capture_commit_supplied'],'worktree_supplied':m['worktree_supplied'],'pooled':pooled,'by_regime_evaluator_only':by_mode,'manifest_sha256':{str(p.relative_to(run)):digest(p.read_bytes()) for p in (public/'observations.jsonl',private/'truth.jsonl',private/'run.jsonl')},'note':'Fresh controlled holdout of new contexts, same action and original regimes. Equal RGB observations grouped under empirical uniform mass. No policy performance or measured query cost. Fixed query order; both captured, not an online adaptive policy. Regime, truth and ID are forbidden predictive features.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('run',type=Path); p.add_argument('--report',type=Path); a=p.parse_args()
    try:
        run=a.run.resolve(); report=validate(run)
        if a.report:
            target=a.report.resolve(); require(not target.is_relative_to(run),'report must be outside immutable raw run')
            with target.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,sort_keys=True); f.write('\n')
        print('SF_BIDIR_AUDIT: PASS '+json.dumps({k:report[k] for k in ('contexts','samples','pairs','public_frames','queries','pooled')},sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        p.exit(1,f'SF_BIDIR_AUDIT: FAIL {exc}\n')
