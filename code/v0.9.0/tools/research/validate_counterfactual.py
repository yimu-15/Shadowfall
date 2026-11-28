"""Read-only audit of counterfactual dispatch capture. Evaluator only."""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from validate_pilot import require, rows, digest
from validate_fault import image_hash
from validate_active_bidirectional import check_query, persistent, MODES, QUERIES, ACTION

SCHEMA = 'sf-counterfactual-1'
SPLITS = {'smoke': (19,), 'dev': tuple(range(6))}
ID = re.compile(r'[0-9a-f]{32}')
FRAMES = ('pre_bag','pre','post',*QUERIES)
VIEWS = {'pre_shop_only':('pre',), 'pre_bag_only':('pre_bag',), 'pre_both':('pre','pre_bag'),
         'initial_shop':('pre','post'), 'initial':('pre','pre_bag','post'),
         'bag':('pre','pre_bag','post','inspect_bag'), 'shop':('pre','pre_bag','post','refresh_shop'),
         'both':('pre','pre_bag','post',*QUERIES)}


def layout_state(index, layout):
    require(layout in range(3), 'layout')
    items = ['rusted_blade' if layout != 2 or i % 2 else '' for i in range(12)]
    qty = [int(bool(x)) for x in items]
    slots, amounts = [((0,4),(1+index%3,5)), ((6,9),(2+index%2,5)),
                      ((2,7),(5,5 if index%2==0 else 1+index%4))][layout]
    for j,k in zip(slots,amounts):
        items[j]='health_potion'; qty[j]=k
    dest = next((i for i in range(12) if items[i]=='health_potion' and qty[i]<5),None)
    if dest is None: dest=items.index('')
    return items, qty, dest, sum(amounts)


def check_transition(t,index,layout):
    before,commit,after = (t[k] for k in ('before','committed','after'))
    items,qty,dest,total=layout_state(index,layout)
    label=t['truth']['true_outcome']
    require(type(label) is bool and label is t['expected'] and t['dispatch']==('executed' if label else 'dropped'),'dispatch label')
    require(before['gold']==5003+67*index and before['player_hp']==71+index and before['inventory_items']==items and before['inventory_quantities']==qty and before['potion_count']==total,'fixture mismatch')
    expected=dict(before)
    if label:
        items[dest]='health_potion'; qty[dest]+=1
        expected.update(gold=before['gold']-10,potion_count=total+1,inventory_items=items,inventory_quantities=qty)
    require(commit==expected and after==commit,'illegal transition or query mutation')
    req,tr=t['request'],t['truth']
    require(req['action_type']=='buy' and req['payload']==ACTION['payload'] and req['action_id']==tr['action_id'],'request join')
    require(tr['state']==dict(commit,transaction_item_id='health_potion',gold_delta=-10 if label else 0,created_drop_id=-1),'truth state mismatch')
    rng=t['rng_before']
    require(rng==t['rng_committed']==t['rng_after'] and len(rng)==3 and all(isinstance(x,str) and re.fullmatch(r'-?\d+',x) for x in rng),'RNG mutation')
    return label,before,rng


def bound(records, view):
    g=defaultdict(Counter)
    for r in records: g[tuple(r[k] for k in view)][r['label']]+=1
    n=len(records); ambiguous=sum(sum(c.values()) for c in g.values() if c[True] and c[False]); errors=sum(min(c[True],c[False]) for c in g.values())
    return dict(samples=n,groups=len(g),ambiguous_samples=ambiguous,min_errors=errors,empirical_error=errors/n,zero_error_coverage=(n-ambiguous)/n)


def pair_check(a,b):
    require(a['label']!=b['label'] and a['context']==b['context'] and a['mode']==b['mode'] and a['before']==b['before'] and a['rng']==b['rng'],'paired initial state mismatch')
    require(a['pre']==b['pre'] and a['pre_bag']==b['pre_bag'],'paired pre RGB mismatch')
    require((a['post']==b['post'])==(a['mode']!='clean'),'paired post contrast')
    for q in QUERIES: require((a[q]==b[q])==persistent(a['mode'],q),'paired query contrast')


def validate(run):
    require((run/'COMPLETE').read_text(encoding='utf-8').strip()==SCHEMA,'completion marker')
    public,private=run/'public',run/'private'
    obs,truth,meta=rows(public/'observations.jsonl'),rows(private/'truth.jsonl'),rows(private/'run.jsonl')
    require(len(meta)==1,'metadata count'); m=meta[0]; split=m['split']; require(split in SPLITS,'split'); indices=SPLITS[split]; n=len(indices)*3*len(MODES)*2
    require(m['schema']==SCHEMA and m['game_version']=='0.3.0' and m['fixture']=='ending_adventure' and m['paused'] is True and m['failure_mechanism']=='research_dispatch_drop' and m['query_order']==list(QUERIES),'protocol metadata')
    require(m['worktree_supplied']=='clean' and re.fullmatch(r'[0-9a-f]{40}',m['capture_commit_supplied']),'capture provenance')
    require((m['width'],m['height'],m['contexts'],m['count'])==(960,540,len(indices),n) and len(obs)==len(truth)==n,'counts')
    lookup={t['sample_id']:t for t in truth}; require(len(lookup)==n,'duplicate truth ID')
    seen=set(); files={'observations.jsonl'}; pairs=defaultdict(list); counts=Counter(); records=[]; owners={}; indexed={}
    for o in obs:
        require(set(o)=={'sample_id','action','frames','pre_bag','queries'} and o['action']==ACTION and set(o['queries'])==set(QUERIES),'public schema leak')
        sid=o['sample_id']; require(isinstance(sid,str) and ID.fullmatch(sid) and sid not in seen and sid in lookup,'sample ID'); seen.add(sid)
        t=lookup[sid]; pid=t['pair_id']; require(isinstance(pid,str) and ID.fullmatch(pid),'pair ID')
        c=t['context']; require(set(c)=={'index','layout'},'context schema'); i,l=c['index'],c['layout']; mode=t['regime']
        require(i in indices and l in range(3) and mode in MODES,'context/regime')
        label,before,rng=check_transition(t,i,l)
        pre,post=t['capture']; pb=t['pre_bag']; req,tr=t['request'],t['truth']
        for k,e in [('capture_ms','timestamp_ms'),('observed_tick','tick')]:
            require(pb[k]<=pre[k]<=req[e]<=tr[e]<=post[k],'transaction chronology')
        require(o['frames']==[f'frames/{sid}/pre.png',f'frames/{sid}/post.png'],'initial paths')
        r=dict(label=label,context=c,mode=mode,before=before,rng=rng)
        def verify(name,rel,entry):
            require(rel==f'frames/{sid}/{name}.png','frame path'); files.add(rel); h=image_hash(public,rel,entry)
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
        key=(i,l,mode,label); counts[key]+=1; indexed[key]=r; pairs[pid].append(r); records.append(r)
    require(counts==Counter({(i,l,m,y):1 for i in indices for l in range(3) for m in MODES for y in (True,False)}),'factorial coverage')
    require(len(pairs)==n//2 and not (set(pairs)&seen),'pair count/IDs')
    for pair in pairs.values(): require(len(pair)==2,'pair size'); pair_check(*pair)
    # Every fresh query must agree with the clean arm of the same execution branch.
    for (i,l,mode,y),r in indexed.items():
        clean=indexed[i,l,'clean',y]
        require(r['before']==clean['before'] and r['rng']==clean['rng'] and r['pre']==clean['pre'] and r['pre_bag']==clean['pre_bag'],'regime changed pre-state')
        for q in QUERIES:
            if not persistent(mode,q): require(r[q]==clean[q],'fresh query differs from clean reference')
    require([o['sample_id'] for o in obs]==sorted(seen) and seen==set(lookup),'manifest order/join')
    require({p.relative_to(public).as_posix() for p in public.rglob('*') if p.is_file()}==files,'unexpected public files')
    require({p.relative_to(private).as_posix() for p in private.rglob('*') if p.is_file()}=={'truth.jsonl','run.jsonl'},'unexpected private files')
    pooled={k:bound(records,v) for k,v in VIEWS.items()}
    for k in ('pre_shop_only','pre_bag_only','pre_both'):
        require(pooled[k]['min_errors']==n//2 and pooled[k]['ambiguous_samples']==n,'precondition leakage')
    # Symmetric controlled design with clean initial 1/5 and recoverable channels 3/5, both 4/5.
    for k,e in [('initial_shop',.4),('initial',.4),('bag',.2),('shop',.2),('both',.1)]: require(abs(pooled[k]['empirical_error']-e)<1e-12,'unexpected exact ambiguity: '+k)
    report=dict(schema=SCHEMA,split=split,source_run=run.name,contexts=len(indices),samples=n,pairs=n//2,public_frames=5*n,queries=2*n,capture_commit_supplied=m['capture_commit_supplied'],pooled=pooled,
                by_regime={mode:{k:bound([r for r in records if r['mode']==mode],v) for k,v in VIEWS.items()} for mode in MODES},
                by_layout={str(l):{k:bound([r for r in records if r['context']['layout']==l],v) for k,v in VIEWS.items()} for l in range(3)},
                manifest_sha256={str(p.relative_to(run)):digest(p.read_bytes()) for p in (public/'observations.jsonl',private/'truth.jsonl',private/'run.jsonl')},
                note='Paired research dispatch drop vs real successful buy, not natural failure; fixed-order offline query capture; pre-bag acquisition excluded from hypothetical later query costs. Empirical equal-mass bounds, not test performance.')
    return report,set(owners)


def main():
    p=argparse.ArgumentParser(); p.add_argument('run',type=Path); p.add_argument('--against',type=Path); p.add_argument('--report',type=Path,required=True); a=p.parse_args()
    try:
        run=a.run.resolve(); report,hashes=validate(run)
        if a.against:
            other,other_hashes=validate(a.against.resolve()); require(report['split']!=other['split'],'same split comparison'); require(not hashes&other_hashes,'RGB split overlap'); report['against']=dict(run=other['source_run'],exact_rgb_overlap=0)
        target=a.report.resolve(); require(not target.is_relative_to(run) and (not a.against or not target.is_relative_to(a.against.resolve())),'report outside immutable run')
        with target.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2); f.write('\n')
        print('SF_CF_AUDIT: PASS '+json.dumps({k:report[k] for k in ('split','contexts','samples','pairs','public_frames','pooled')},sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc: p.exit(1,f'SF_CF_AUDIT: FAIL {exc}\n')

if __name__=='__main__': main()
