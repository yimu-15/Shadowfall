"""Evaluator only; all-view extraction and label-dependent oracles AFTER freeze."""
from __future__ import annotations
import argparse,csv,json,sys,math
from pathlib import Path
from collections import defaultdict
import numpy as np
import diagnose_robust as d
import evaluate_bidirectional as ev
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import representation_policy as p
import active_policy as a
import robust_policy as r
import bidirectional_policy as b
OLD_EVAL='f78e78ca3d8c6472bc1ec591b7cbf2b69048ef4da35ad384c038476f8eacbb3e'

def aggregate(rows,truth,observations,tables):
    overall=defaultdict(list);ctx=defaultdict(list);seen=set();prefix={}
    for z in rows:
        sid,rep,pol,ci=(z[k] for k in ('sample_id','rep','policy','cost_id'));k=(sid,rep,pol,ci);a.req(sid in truth and (rep,pol,ci) in tables and k not in seen,'prediction grid');seen.add(k)
        t=truth[sid];q=z['queries'];reads=[0,1]+[2 if x=='bag' else 3 for x in q];a.req(q in ev.PATHS and reads==z['reads'] and z['action'] in (0,1,2),'query path');hashes=t['rgb_sha256'];a.req(z['initial_key']==hashes[:2] and z['final_key']==[hashes[i] for i in reads],'RGB key');a.req(math.isclose(z['spent'],sum(a.COSTS[ci][0 if x=='bag' else 1] for x in q),abs_tol=1e-12),'query cost')
        stages=['initial']+(['bag','both'] if len(q)==2 else q);acts=q+[next(k for k,v in r.STOP.items() if v==z['action'])];a.req(len(z['trace'])==len(stages),'trace length')
        for j,(stage,act,trace) in enumerate(zip(stages,acts,z['trace'])):
            hh=observations[sid][rep][stage];entry=tables[rep,pol,ci][stage].get(tuple(hh));a.req(trace==dict(stage=stage,history=hh,decision=act,known=entry is not None) and act==('reject' if entry is None else entry['action']),'trace/table disagreement');key=(rep,pol,ci,tuple(q[:j]),tuple(z['final_key'][:2+j]));a.req(prefix.setdefault(key,act)==act,'same RGB decision disagreement')
        record=dict(z,label=t['label']);key=(t['scenario'],rep,pol,ci);overall[key].append(record);ctx[key+(t['group'],)].append(record)
    a.req(len(seen)==len(truth)*len(tables),'incomplete grid')
    def summarize(groups):return [dict(scenario=k[0],rep=k[1],policy=k[2],cost_id=k[3],**({'group':k[4]} if len(k)==5 else {}),**a.summarize(v)) for k,v in sorted(groups.items())]
    return summarize(overall),summarize(ctx)

def mixtures(metrics):
    lookup={(z['scenario'],z['rep'],z['policy'],z['cost_id']):z for z in metrics};mix=[];worst=[]
    for rep in p.REPS:
        for pol in p.POLICIES:
            for ci in range(4):
                zs=[lookup[sc,rep,pol,ci] for sc in b.SCENARIOS];cost=np.array([z['mean_total_cost'] for z in zs]);cov=np.array([z['coverage'] for z in zs]);fp=np.array([z['fp']/z['samples'] for z in zs]);fn=np.array([z['fn']/z['samples'] for z in zs]);qs=np.array([z['mean_queries'] for z in zs]);common=dict(rep=rep,policy=pol,cost_id=ci)
                for clean in (1.,.8,.5,.2,0.):
                    w=np.array([clean]+[(1-clean)/4]*4);mix.append(dict(**common,original_weight=clean,mean_total_cost=float(w@cost),coverage=float(w@cov),fp_fraction=float(w@fp),fn_fraction=float(w@fn),mean_queries=float(w@qs)))
                for rho in (0.,.25,.5,1.):
                    vs=r.vertices(r.NOMINAL,rho);worst.append(dict(**common,rho=rho,worst_mixture_cost=float(max(vs@cost)),minimum_mixture_coverage=float(min(vs@cov))))
    return mix,worst

def bootstrap(ctx):
    lookup={(z['scenario'],z['rep'],z['policy'],z['cost_id'],z['group']):z['mean_total_cost'] for z in ctx};gs=sorted({z['group'] for z in ctx});draw=np.random.default_rng(20261125).integers(0,len(gs),(2000,len(gs)));out=[]
    for rep,pol,ref,refpol in [('fused','robust50','symbol','robust50'),('fused','robust50','pre_condition','robust50'),('fused','robust50','fused','robust50_static')]:
        for ci in range(4):
            for clean in (.8,.2):
                w=np.array([clean]+[(1-clean)/4]*4);ds=np.array([w@np.array([lookup[sc,rep,pol,ci,g]-lookup[sc,ref,refpol,ci,g] for sc in b.SCENARIOS]) for g in gs]);lo,hi=np.quantile(ds[draw].mean(axis=1),[.025,.975]);out.append(dict(rep=rep,policy=pol,reference_rep=ref,reference_policy=refpol,cost_id=ci,original_weight=clean,clusters=len(gs),reps=2000,delta=float(ds.mean()),ci95_low=float(lo),ci95_high=float(hi)))
    return out

def diagnostics(train,sym,raw):
    part=[];oracle=[]
    # All in-sample diagnostic oracles; no claim of deployability.
    for name,rows in [('train',train),('regression',sym)]:
        base=[dict(label=z['label'],group=z['group'],scenario=z['scenario'],history=z['histories']['symbol']) for z in rows]
        for rep in p.REPS:
            rr=[dict(label=z['label'],group=z['group'],scenario=z['scenario'],history=z['histories'][rep]) for z in rows];d.check_coarsening(rr,base)
            if name=='regression':d.check_coarsening(raw,rr)
            part.extend(dict(dataset=name,rep=rep,**z) for z in d.partition_stats(rr))
            for label,prior,rho in (d.SETS[0],d.SETS[3]):
                x=d.global_solve(rr,a.COSTS[0],prior,rho,min_groups=1);a.req(x['feasible'],'oracle infeasible');oracle.append(dict(dataset=name,rep=rep,uncertainty=label,**x))
    part.extend(dict(dataset='regression',rep='rgb',**z) for z in d.partition_stats(raw))
    for label,prior,rho in (d.SETS[0],d.SETS[3]):oracle.append(dict(dataset='regression',rep='rgb',uncertainty=label,**d.global_solve(raw,a.COSTS[0],prior,rho)))
    ix={(z['dataset'],z['rep'],z['uncertainty']):z['worst'] for z in oracle}
    for rep in p.REPS:
        for u in ('uniform','rho50'):
            a.req(ix['regression','rgb',u]<=ix['regression',rep,u]+1e-7<=ix['regression','symbol',u]+2e-7,'representation oracle ordering')
            a.req(ix['train',rep,u]<=ix['train','symbol',u]+1e-7,'train coarsening oracle')
    return part,oracle

def write(pth,rows):
    with pth.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for z in rows for k in z)));w.writeheader();w.writerows(rows)

def main(root,pred):
    a.req((pred/'PREDICTIONS_FROZEN').read_text().strip()==p.PROTOCOL,'not frozen');report=json.loads((pred/'prediction_report.json').read_bytes());prov=report['provenance'];trainfile=root/'representation_training_v062.json'
    a.req(report['protocol']==p.PROTOCOL and report['regression_label_accessed'] is False and report['historical_test_accessed'] is False and prov['feature_sha256']==a.sha(Path(p.__file__).read_bytes()) and prov['robust_source_sha256']==a.sha(Path(r.__file__).read_bytes()) and prov['training_sha256']==a.sha(trainfile.read_bytes()),'provenance mismatch')
    for name,k in [('predictions.jsonl','prediction_sha256'),('policy_tables.json','tables_sha256')]:a.req(a.sha((pred/name).read_bytes())==report[k],'frozen file changed')
    train=p.check_training(root,json.loads(trainfile.read_bytes()));tables=p.fit(train);frozen=json.loads((pred/'policy_tables.json').read_bytes());fresh=p.serialize(tables)
    a.req(len(frozen)==len(fresh)==60,'table count')
    # Compare exact structural fields and numeric fields with floating tolerance.
    for x,y in zip(frozen,fresh):
        a.req(all(x[k]==y[k] for k in ('rep','policy','cost_id')),'table identity')
        for stage in a.VIEWS:
            a.req(len(x['stages'][stage])==len(y['stages'][stage]),'table size')
            for u,v in zip(x['stages'][stage],y['stages'][stage]):
                a.req(all(u[k]==v[k] for k in ('history','action','groups','samples')) and set(u['options'])==set(v['options']) and np.allclose(u['posterior_interval'],v['posterior_interval'],atol=1e-10,rtol=0) and abs(u['value']-v['value'])<1e-10 and all(abs(u['options'][k]-v['options'][k])<1e-10 for k in u['options']),'table mismatch')
    stress=root/r.STRESS;data,m=b.public_rows(stress,b.STRESS_SCHEMA,1200);a.req(m==prov['stress_manifest_sha256'] and prov['stress_run']==r.STRESS,'stress provenance');models,_,_,_,hashes=b.freeze(root)
    # Label access starts here, after frozen prediction/table checks.
    ar,truth,digest,_=ev.verify_data(root,stress,json.loads((stress/'private/meta.json').read_bytes()));a.req(digest==report['endpoint_sha256']==prov['expected_endpoint_sha256'],'endpoint mismatch')
    observations={};sym=[];raw=[]
    for j,(sid,paths) in enumerate(data):
        ims=[a.rgb(q) for q in paths];hs=[a.sha(z.tobytes()) for z in ims];t=truth[sid];a.req(hs==t['rgb_sha256'] and not set(hs)&hashes,'image audit');h=p.all_histories(tuple(range(4)),models['receipt'],lambda i:ims[i]);observations[sid]=h;common={k:t[k] for k in ('label','group','scenario')};sym.append(dict(**common,histories=h));raw.append(dict(**common,history=d.rgb_history(hs)))
        if (j+1)%100==0:print(f'SF_REPR_AUDIT {j+1}/1200',flush=True)
    rows=a.rows(pred/'predictions.jsonl');a.req(len(rows)==report['rows']==72000,'prediction count');metrics,ctx=aggregate(rows,truth,observations,tables);mix,worst=mixtures(metrics);boot=bootstrap(ctx);part,oracle=diagnostics(train,sym,raw)
    oldfile=root/'robust_runs'/p.OLD_RUN/'evaluation/report.json';a.req(a.sha(oldfile.read_bytes())==OLD_EVAL,'old evaluation changed');old=json.loads(oldfile.read_bytes());ref={(z['scenario'],z['policy'],z['cost_id']):z for z in old['results']};checks=0
    for z in metrics:
        if z['rep']=='symbol':
            v=ref[z['scenario'],z['policy'],z['cost_id']];a.req(all(z[k]==v[k] if z[k] is None or v[k] is None else abs(z[k]-v[k])<1e-10 for k in a.summarize([dict(action=2,label=0,queries=[],spent=0)])),'old symbol metric mismatch');checks+=1
    a.req((len(metrics),len(ctx),len(mix),len(worst),len(boot),len(part),len(oracle),checks)==(300,3600,300,240,24,44,22,60),'result counts')
    out=pred/'evaluation';out.mkdir(exist_ok=False);payload=dict(metrics=metrics,primary_metrics=[z for z in metrics if z['cost_id']==0],context_metrics=ctx,mixture_metrics=mix,worst_mixture=worst,paired_bootstrap=boot,partitions=part,oracle=oracle)
    for k,v in payload.items():write(out/(k+'.csv'),v)
    (out/'report.json').write_text(json.dumps(dict(protocol=p.PROTOCOL,raw_audit=ar,reference_rows=checks,prediction_report_sha256=a.sha((pred/'prediction_report.json').read_bytes()),regression_labels_accessed=True,historical_test_accessed=False,note='Post-hoc regression and empirical in-sample oracles. No new independent test. Precondition and stack-shape cues may exploit fixture design.',**payload),indent=2,allow_nan=False)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(p.PROTOCOL+'\n',encoding='utf-8');print(f'SF_REPR_EVAL: PASS rows={len(metrics)} context_rows={len(ctx)} mixtures={len(mix)} worst={len(worst)} bootstrap={len(boot)} partitions={len(part)} oracles={len(oracle)} reference={checks} path={out}')
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('prediction',type=Path);q.add_argument('--research-root',type=Path,default=Path('data/research'));args=q.parse_args();main(args.research_root,args.prediction)
