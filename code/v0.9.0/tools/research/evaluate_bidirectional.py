"""Evaluator-only verification, empirical observation oracles, paired cluster CI.
Oracle uses labels in hindsight; never used by the frozen policy.
"""
from __future__ import annotations
import argparse,csv,json,math,sys,re
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import validate_active_bidirectional as audit
import prepare_bidirectional as prep
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import bidirectional_policy as b
import active_policy as a

PATHS=([],['bag'],['shop'],['bag','shop'])
BOOT=2000
SEED=20261125

def partition(rows,idx):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r['rgb_sha256'][i] for i in idx)].append(r)
    return list(groups.values())

def terminal_sum(rows):
    pos=sum(r['label'] for r in rows);neg=len(rows)-pos
    return min(a.FN*pos,a.FP*neg,a.REJECT*len(rows))

def view_bound(rows,idx):
    groups=partition(rows,idx);n=len(rows);err=ambiguous=0
    for g in groups:
        pos=sum(r['label'] for r in g);neg=len(g)-pos;err+=min(pos,neg);ambiguous+=len(g) if pos and neg else 0
    return dict(samples=n,groups=len(groups),ambiguous_samples=ambiguous,min_forced_errors=err,forced_error_bound=err/n,zero_error_coverage_bound=1-ambiguous/n,selective_cost_bound=sum(terminal_sum(g) for g in groups)/n)

def path_bound(rows,cost):
    cb,cs=cost; n=len(rows);total=0.
    for group in partition(rows,(0,1)):
        stop=terminal_sum(group)
        shop=cs*len(group)+sum(terminal_sum(g) for g in partition(group,(0,1,3)))
        bag=cb*len(group)
        for g in partition(group,(0,1,2)):
            bag+=min(terminal_sum(g),cs*len(g)+sum(terminal_sum(k) for k in partition(g,(0,1,2,3))))
        total+=min(stop,shop,bag)
    return total/n

def oracle(rows):
    return dict(views={k:view_bound(rows,idx) for k,idx in zip(a.VIEWS,((0,1),(0,1,2),(0,1,3),(0,1,2,3)))},adaptive_cost_bounds=[path_bound(rows,c) for c in a.COSTS])

def verify_data(root,stress,meta,n_contexts=12):
    raw=root/meta['raw_run'];a.req(re.fullmatch('active_bidirectional_[0-9a-f]{32}',raw.name),'raw run name')
    ar=audit.validate(raw,n_contexts);a.req(all(meta['raw_audit'].get(k)==v for k,v in ar.items()),'raw audit changed')
    orig,m=b.public_rows(raw,b.RAW_SCHEMA,20*n_contexts);original=dict(orig)
    truth={t['sample_id']:t for t in audit.rows(raw/'private/truth.jsonl')};pairs=prep.pairs(truth.values());donor={t['sample_id']:ts[1-i]['sample_id'] for ts in pairs.values() for i,t in enumerate(ts)}
    public,manifest=b.public_rows(stress,b.STRESS_SCHEMA,100*n_contexts)
    a.req(meta['public_sha256']==manifest and meta['mapping_sha256']==a.sha((stress/'private/mapping.jsonl').read_bytes()) and meta['generator_sha256']==a.sha(Path(prep.__file__).read_bytes()),'stress provenance changed')
    mapping=a.rows(stress/'private/mapping.jsonl');mp={r['sample_id']:r for r in mapping};a.req(len(mapping)==len(mp)==len(public) and set(mp)=={sid for sid,_ in public},'mapping join')
    pathmap=dict(public); bysrc=defaultdict(list);seen=set();result={};endpoints=set();changes=defaultdict(lambda:[0,0,0,0]); changed_cases=Counter()
    for sid,mp0 in mp.items():
        a.req(set(mp0)=={'sample_id','source_id','donor_id','scenario','rgb_sha256','changed_pixels'},'mapping schema');src,sc=mp0['source_id'],mp0['scenario']
        a.req(src in truth and mp0['donor_id']==donor[src] and sc in b.SCENARIOS and (src,sc) not in seen,'mapping pairing/coverage');seen.add((src,sc));bysrc[src].append(mp0)
    a.req(seen=={(src,sc) for src in truth for sc in b.SCENARIOS},'incomplete intervention grid')
    for src,mps in bysrc.items():
        own=[a.rgb(p) for p in original[src]];other=[a.rgb(p) for p in original[donor[src]]];t=truth[src]
        for r in mps:
            sc=r['scenario'];sid=r['sample_id'];actual=[];delta=[]
            for i,p in enumerate(pathmap[sid]):
                z=a.rgb(p);expected=prep.transform(own[i],other[i],i,sc);a.req(np.array_equal(z,expected),'transformed RGB mismatch')
                actual.append(a.sha(z.tobytes()));delta.append(int(np.count_nonzero(np.any(z!=own[i],axis=2))))
            a.req(actual==r['rgb_sha256'] and delta==r['changed_pixels'],'intervention metadata mismatch')
            endpoints.update(actual);label=int(t['truth']['true_outcome']);key=(sc,label)
            changes[key]=[x+y for x,y in zip(changes[key],delta)];changed_cases[key]+=int(any(delta))
            result[sid]=dict(**r,label=label,group=t['context']['index'],regime=t['regime'])
    summary=[dict(scenario=sc,label=y,changed_cases=changed_cases[sc,y],changed_pixels=changes[sc,y],samples=10*n_contexts) for sc in b.SCENARIOS for y in (0,1)]
    return ar,result,a.sha('\n'.join(sorted(endpoints)).encode()),summary

def evaluate(rows,truth):
    all_rows=defaultdict(list);ctx=defaultdict(list);reg=defaultdict(list);seen=set();first={};second={};last={}
    for r in rows:
        sid,v,ci,p=(r[k] for k in ('sample_id','variant','cost_id','policy'))
        a.req(sid in truth and v in b.VARIANTS and type(ci) is int and ci in range(4) and p in b.POLICIES and (sid,v,ci,p) not in seen,'prediction grid');seen.add((sid,v,ci,p))
        t=truth[sid];q=r['queries'];a.req(q in PATHS and r['reads']==[0,1]+[2 if x=='bag' else 3 for x in q],'query path')
        k0=tuple(t['rgb_sha256'][:2]);kf=tuple(t['rgb_sha256'][i] for i in r['reads']);a.req(tuple(r['initial_key'])==k0 and tuple(r['final_key'])==kf,'observation key mismatch')
        ps=r['stage_probabilities'];a.req(len(ps)==len(q)+1 and ps[0]==r['initial_p'] and ps[-1]==r['p'] and all(x in (0,.5,1) for x in ps) and r['action']==a.terminal(r['p']),'terminal')
        a.req(math.isclose(r['spent'],sum(a.COSTS[ci][0 if x=='bag' else 1] for x in q),abs_tol=1e-12),'query cost')
        k=(v,ci,p,k0);z=(ps[0],q[0] if q else None);a.req(first.setdefault(k,z)==z,'initial inconsistent')
        if q and q[0]=='bag':
            k=(v,ci,p,kf[:3]);z=(ps[1],len(q)==2);a.req(second.setdefault(k,z)==z,'second query inconsistent')
        k=(v,ci,p,tuple(q),kf);z=(r['p'],r['action']);a.req(last.setdefault(k,z)==z,'final inconsistent')
        key=(t['scenario'],v,ci,p);record=dict(r,label=t['label']);all_rows[key].append(record);ctx[key+(t['group'],)].append(record);reg[key+(t['regime'],)].append(record)
    a.req(len(seen)==len(truth)*len(b.VARIANTS)*4*len(b.POLICIES),'incomplete prediction grid')
    def aggregate(groups,extra=None):
        out=[]
        for k,rs in sorted(groups.items()):
            sc,v,ci,p=k[:4];m=dict(scenario=sc,variant=v,cost_id=ci,bag_cost=a.COSTS[ci][0],shop_cost=a.COSTS[ci][1],policy=p)
            if extra:m[extra]=k[4]
            out.append(dict(**m,**a.summarize(rs)))
        return out
    return aggregate(all_rows),aggregate(ctx,'group'),aggregate(reg,'regime')

COMPARISONS=(('receipt_status_vs_exact_status','receipt','status_value','exact','status_value'),('receipt_status_vs_receipt_fixed','receipt','status_value','receipt','train_fixed_best'),('strict_status_vs_receipt_status','strict_zero','status_value','receipt','status_value'))
def paired_bootstrap(contexts):
    d={(r['scenario'],r['variant'],r['cost_id'],r['policy'],r['group']):r['mean_total_cost'] for r in contexts};groups=sorted({r['group'] for r in contexts});n=len(groups);a.req(n>=2,'need at least two context clusters')
    draws=np.random.default_rng(SEED).integers(0,n,size=(BOOT,n));out=[]
    for name,v,p,v0,p0 in COMPARISONS:
        for ci in range(4):
            for sc in (*b.SCENARIOS,'equal_weight_macro'):
                scs=b.SCENARIOS if sc=='equal_weight_macro' else (sc,)
                diff=np.array([np.mean([d[s,v,ci,p,g]-d[s,v0,ci,p0,g] for s in scs]) for g in groups]);means=diff[draws].mean(axis=1);lo,hi=np.quantile(means,[.025,.975]);out.append(dict(comparison=name,scenario=sc,cost_id=ci,clusters=n,bootstrap_reps=BOOT,seed=SEED,delta_mean_total_cost=float(diff.mean()),ci95_low=float(lo),ci95_high=float(hi),negative_clusters=int((diff < -1e-12).sum()),positive_clusters=int((diff > 1e-12).sum())))
    return out

def check_oracles(metrics,oracles):
    d=defaultdict(list)
    for r in metrics:
        sc,v,ci,p=r['scenario'],r['variant'],r['cost_id'],r['policy'];x=r['mean_total_cost'];a.req(x+1e-10>=oracles[sc]['adaptive_cost_bounds'][ci],'policy below empirical scenario oracle');d[v,ci,p].append(x)
    for (v,ci,p),xs in d.items():a.req(len(xs)==len(b.SCENARIOS) and np.mean(xs)+1e-10>=oracles['pooled_hidden_scenario']['adaptive_cost_bounds'][ci],'policy below pooled oracle')

def main(root,stress,pred):
    a.req(re.fullmatch('bidir_stress_[0-9a-f]{32}',stress.name) and stress.resolve().parent==root.resolve(),'stress path')
    a.req((pred/'PREDICTIONS_FROZEN').read_text(encoding='utf-8').strip()==b.PROTOCOL,'not frozen')
    r=json.loads((pred/'prediction_report.json').read_text(encoding='utf-8'));a.req(r['protocol']==b.PROTOCOL and r['new_label_accessed'] is False and r['historical_test_accessed'] is False and r['provenance']['stress_run']==stress.name and r['provenance']['stress_manifest_sha256']==a.sha((stress/'public/observations.jsonl').read_bytes()) and r['provenance']['predictor_sha256']==a.sha(Path(b.__file__).read_bytes()),'prediction provenance')
    a.req(r['prediction_sha256']==a.sha((pred/'predictions.jsonl').read_bytes()) and r['values_sha256']==b.FROZEN_VALUES==a.sha((pred/'value_tables.json').read_bytes()),'frozen output changed')
    # Label access starts after frozen prediction checks.
    meta=json.loads((stress/'private/meta.json').read_text(encoding='utf-8'));ar,truth,dig,changes=verify_data(root,stress,meta);a.req(dig==r['endpoint_sha256'],'endpoint digest')
    rows=a.rows(pred/'predictions.jsonl');a.req(len(rows)==r['rows']==76800,'prediction count');m,c,g=evaluate(rows,truth);a.req((len(m),len(c),len(g))==(320,3840,1600),'aggregate counts')
    oracles={sc:oracle([t for t in truth.values() if t['scenario']==sc]) for sc in b.SCENARIOS};oracles['pooled_hidden_scenario']=oracle(list(truth.values()));check_oracles(m,oracles)
    ci=paired_bootstrap(c);a.req(len(ci)==72,'CI count')
    out=pred/'evaluation';out.mkdir(exist_ok=False)
    for name,rs in [('metrics.csv',m),('primary_metrics.csv',[z for z in m if z['cost_id']==0]),('context_metrics.csv',c),('regime_metrics.csv',g),('paired_bootstrap.csv',ci),('intervention_effects.csv',[dict(scenario=z['scenario'],label=z['label'],samples=z['samples'],changed_cases=z['changed_cases'],**dict(zip(('pre_changed_pixels','post_changed_pixels','bag_changed_pixels','shop_changed_pixels'),z['changed_pixels']))) for z in changes])]:
        with (out/name).open('x',encoding='utf-8',newline='') as stream:w=csv.DictWriter(stream,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    (out/'oracle_bounds.json').write_text(json.dumps(oracles,indent=2)+'\n',encoding='utf-8')
    report=dict(protocol=b.PROTOCOL,raw_audit=ar,stress_run=stress.name,prediction_report_sha256=a.sha((pred/'prediction_report.json').read_bytes()),prediction_sha256=r['prediction_sha256'],intervention_effects=changes,results=m,oracle_bounds=oracles,bootstrap_clusters=12,bootstrap_reps=BOOT,note='New raw contexts; offline symmetric matched-pair image swaps, not live faults. 240 original cases, 12 clusters; five paired variants, equal empirical mass only. Oracle is hindsight with exact RGB, known-scenario bounds may be optimistic; pooled oracle hides scenario. Bootstrap descriptive, not population guarantee. No reverse queries or measured costs.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(b.PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_BIDIR_EVAL: PASS sources=240 samples={len(truth)} rows={len(m)} context_rows={len(c)} regime_rows={len(g)} bootstrap_rows={len(ci)} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stress',type=Path);p.add_argument('prediction',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.stress,args.prediction)
