"""Evaluator-only: audit immutable raw dataset, then emit disjoint public manifests.
No model may import this module. No historic pilot rows are pooled.
"""
from __future__ import annotations
import argparse
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from validate_pilot import require, rows, digest
from validate_equivalence import expected_bag, rgb, equal_outside_mask, bayes_bound, ACTION
from validate_fault import MODES

SCHEMA = 'sf-dataset-1'
MODES = (*MODES, 'masked_replay')
SPLIT_SEED = 'shadowfall-p4-004-v1'


def indices(profile):
    require(profile in ('smoke', 'formal'), 'unknown profile')
    return list(range(75)) if profile == 'formal' else list(range(75,90))


def context(index):
    return 100+20*index, 25+index if index < 75 else 10+index-75


def split_plan(profile):
    ids = sorted(indices(profile), key=lambda i: digest(f'{SPLIT_SEED}:{i}'.encode()))
    n = len(ids)
    return {i: ('train' if j < n*3//5 else 'calibration' if j < n*4//5 else 'test') for j,i in enumerate(ids)}


def register_frame(owners, h, idx):
    # Stronger than pair grouping: no single endpoint may cross contexts.
    require(owners.setdefault(h, idx) == idx, 'identical RGB endpoint across contexts; stop, revise protocol')


def check_pair(members):
    require(len(members)==2 and {m['label'] for m in members}=={True,False}, 'pair label balance')
    a,b=members
    require(a['context']==b['context'] and a['mode']==b['mode'] and a['rng']==b['rng'], 'pair context/RNG mismatch')
    require(a['clean_pre']!=b['clean_pre'] and a['clean_post']!=b['clean_post'], 'clean contrast absent')
    require({k:v for k,v in a['before'].items() if k not in {'inventory_items','inventory_quantities'}}=={k:v for k,v in b['before'].items() if k not in {'inventory_items','inventory_quantities'}}, 'pair differs outside hidden allocation')
    if a['mode']=='masked_replay':
        require(a['key']==b['key'], 'cross-label hash mismatch')
        for pa,pb in zip(a['paths'],b['paths']):
            from PIL import Image
            with Image.open(pa) as ia, Image.open(pb) as ib:
                require(ia.convert('RGB').tobytes()==ib.convert('RGB').tobytes(), 'cross-label decoded RGB mismatch')


def validate(run):
    require((run/'COMPLETE').read_text(encoding='utf-8').strip()==SCHEMA,'incomplete capture')
    public, private = run/'public', run/'private'
    obs, truth, metas = rows(public/'observations.jsonl'), rows(private/'truth.jsonl'), rows(private/'run.jsonl')
    require(len(metas)==1,'metadata count')
    m=metas[0]; profile=m['profile']; ids=indices(profile); n=len(ids)*40
    require(m['schema']==SCHEMA and m['game_version']=='0.3.0' and m['fixture']=='ending_adventure' and m['mode']=='paused_controlled_buy_dataset' and m['fault_injection'] is True,'protocol metadata')
    require(m['capture_worktree_supplied']=='clean' and re.fullmatch(r'[0-9a-f]{40}',m['capture_git_commit_supplied']) and m['baseline_git_commit_supplied']=='4b9c40b','capture provenance')
    require((m['width'],m['height'],m['count'],m['pairs'])==(960,540,n,n//2) and len(obs)==len(truth)==n,'capture count')
    lookup={t['sample_id']:t for t in truth}; require(len(lookup)==n,'duplicate truth IDs')
    plan=split_plan(profile)
    seen=set(); files={'observations.jsonl'}; refs={'truth.jsonl','run.jsonl'}
    counts=Counter(); pairs=defaultdict(list); owners={}; groups=defaultdict(Counter)
    by_split=defaultdict(list); labels=defaultdict(list); summary=defaultdict(Counter)
    for o in obs:
        require(set(o)=={'sample_id','action','frames'} and o['action']==ACTION,'public schema/action leak')
        sid=o['sample_id']; require(isinstance(sid,str) and re.fullmatch(r'[0-9a-f]{32}',sid) and sid not in seen and sid in lookup,'sample ID')
        seen.add(sid); t=lookup[sid]; c=t['context']; idx=c['index']; total=c['potion_total']; mode=t['fault_id']; pid=t['pair_id']
        require(type(idx) is int and idx in plan and total in (5,10) and mode in MODES and re.fullmatch(r'[0-9a-f]{32}',pid),'context/mode/pair')
        gold,hp=context(idx)
        require(c=={'index':idx,'gold':gold,'hp':hp,'potion_total':total},'context mismatch')
        req,tr=t['request'],t['truth']; label=tr['true_outcome']
        require(type(label) is bool and label is t['expected'],'actual outcome')
        require(req['action_type']=='buy' and req['payload']==ACTION['payload'] and req['action_id']==tr['action_id'],'request/truth join')
        before,commit,after=t['before'],t['committed'],t['after']; items,quantities=expected_bag(total,label)
        require(before['player_hp']==hp and before['gold']==gold and before['potion_count']==total and before['inventory_items']==items and before['inventory_quantities']==quantities,'legal initial state')
        expected=dict(before)
        if label: expected.update(gold=gold-10,potion_count=total+1,inventory_quantities=[3]+quantities[1:])
        require(commit==expected and after==commit,'real transaction/state invariance')
        require(tr['state']['gold_delta']==(-10 if label else 0) and tr['state']['transaction_item_id']=='health_potion' and all(tr['state'].get(k)==v for k,v in commit.items()),'gateway truth mismatch')
        require(t['rng_before']==t['rng_committed']==t['rng_after'] and len(t['rng_after'])==3 and all(isinstance(x,str) and re.fullmatch(r'-?\d+',x) for x in t['rng_after']),'RNG changed')
        paths=[f'frames/{sid}/pre.png',f'frames/{sid}/post.png']; rp=[f'reference/{sid}_pre.png',f'reference/{sid}_post.png']
        require(o['frames']==paths and len(t['capture'])==len(t['references'])==2,'paths/counts')
        pre,post=t['capture']; cp,cz=t['references']
        for k,e in [('capture_ms','timestamp_ms'),('observed_tick','tick')]:
            require(cp[k]<=pre[k]<=req[e]<=tr[e]<=cz[k]<=post[k],'time/tick order')
        a,b=(rgb(public,p,r) for p,r in zip(paths,(pre,post)))
        ca,cb=(rgb(private,p,r) for p,r in zip(rp,(cp,cz)))
        aa,bb,cc,dd=(x.tobytes() for x in (a,b,ca,cb))
        if mode=='masked_replay':
            require(aa!=cc and equal_outside_mask(ca,a),'mask ROI violation')
        else: require(aa==cc,'unexpected pre intervention')
        require((bb==dd)==(mode=='clean'),'post fault/control mismatch')
        if mode in ('masked_replay','stale_frame'): require(aa==bb,'own replay mismatch')
        ha,hb=digest(aa),digest(bb); key=(json.dumps(o['action'],sort_keys=True),ha,hb)
        for h in (ha,hb): register_frame(owners,h,idx)
        groups[key][label]+=1
        pairs[pid].append({'label':label,'context':c,'mode':mode,'rng':t['rng_before'],'before':before,'clean_pre':digest(cc),'clean_post':digest(dd),'key':key,'paths':[public/p for p in paths]})
        counts[(idx,total,mode,label)]+=1; files.update(paths); refs.update(rp)
        split=plan[idx]; by_split[split].append(o); labels[split].append({'sample_id':sid,'label':int(label)})
        summary[split][mode]+=1; summary[split]['positive' if label else 'negative']+=1
    require(counts==Counter({(i,t,m,y):1 for i in ids for t in (5,10) for m in MODES for y in (True,False)}),'factorial coverage')
    require(len(pairs)==n//2 and not (set(pairs)&seen),'pair IDs/count')
    for pair in pairs.values(): check_pair(pair)
    require([o['sample_id'] for o in obs]==sorted(seen) and seen==set(lookup),'manifest order/join')
    require({p.relative_to(public).as_posix() for p in public.rglob('*') if p.is_file()}==files,'unexpected public files')
    require({p.relative_to(private).as_posix() for p in private.rglob('*') if p.is_file()}==refs,'unexpected private files')
    errors,bound=bayes_bound(groups)
    require(errors>=len(ids)*2,'missing designed ambiguity')
    report={'schema':SCHEMA,'profile':profile,'source_run':run.name,'capture_commit_supplied':m['capture_git_commit_supplied'],'samples':n,'contexts':len(ids),'exact_composite_pairs':len(ids)*2,'rgb_observation_groups':len(groups),'unique_rgb_frames':len(owners),'frame_hashes':sorted(owners),'empirical_min_errors':errors,'empirical_error_bound':bound,'split_seed':SPLIT_SEED,'context_split':plan,'split_counts':{s:len(v) for s,v in by_split.items()},'split_modes_and_labels':{s:dict(v) for s,v in summary.items()},'source_manifest_sha256':{str(p.relative_to(run)):digest(p.read_bytes()) for p in (public/'observations.jsonl',private/'truth.jsonl',private/'run.jsonl')}}
    return report,by_split,labels


def write_rows(path, items):
    path.write_text(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in items),encoding='utf-8')


def publish(run, report, by_split, labels):
    target=run.parent/('split_'+run.name)
    require(not target.exists(),'split already exists; refusing overwrite')
    with tempfile.TemporaryDirectory(prefix='.split_tmp_',dir=run.parent) as temp:
        root=Path(temp)/'ready'; root.mkdir()
        for sub in ('public','supervision','evaluator'): (root/sub).mkdir()
        for split in ('train','calibration','test'):
            write_rows(root/'public'/f'{split}.jsonl',by_split[split])
        for split in ('train','calibration'):
            write_rows(root/'supervision'/f'{split}.jsonl',labels[split])
        # Test labels remain only in raw private truth; evaluator report private.
        (root/'evaluator'/'audit.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
        (root/'COMPLETE').write_text(SCHEMA+'\n',encoding='utf-8')
        root.rename(target)
    return target


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('run',type=Path); p.add_argument('--publish',action='store_true'); p.add_argument('--smoke-run',type=Path); args=p.parse_args()
    try:
        run=args.run.resolve(); report,obs,labels=validate(run)
        if report['profile']=='formal':
            require(args.smoke_run is not None,'formal audit requires accepted smoke run')
            smoke,_,_=validate(args.smoke_run.resolve())
            require(smoke['profile']=='smoke' and smoke['capture_commit_supplied']==report['capture_commit_supplied'],'smoke provenance mismatch')
            require(not set(smoke['frame_hashes']) & set(report['frame_hashes']),'RGB endpoint shared between smoke and formal')
            report['smoke_source_run']=smoke['source_run']
            report['smoke_rgb_overlap']=0
        print('SF_DATASET_AUDIT: PASS '+json.dumps({k:report[k] for k in ('profile','samples','contexts','exact_composite_pairs','rgb_observation_groups','unique_rgb_frames','empirical_error_bound','split_counts')},sort_keys=True))
        if args.publish: print('SF_DATASET_SPLIT: PASS path='+str(publish(run,report,obs,labels)))
        print('Controlled single-action dataset; no IID, natural prevalence, or cross-action generalization claim.')
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        p.exit(1,f'SF_DATASET_AUDIT: FAIL {exc}\n')
