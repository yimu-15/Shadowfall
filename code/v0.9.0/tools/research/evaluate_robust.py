"""Read-only evaluation of frozen regression predictions. No fitting here."""
import argparse,csv,json,math,sys
from pathlib import Path
from collections import defaultdict
import numpy as np
import evaluate_bidirectional as ev
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import robust_policy as r
import bidirectional_policy as b
import active_policy as a
REFERENCE='eval_58697f9aa1664c3da1a732033d3d7b62'

def aggregate(rows,truth):
    groups=defaultdict(list);contexts=defaultdict(list);seen=set();prefix={}
    for z in rows:
        sid,p,ci=z['sample_id'],z['policy'],z['cost_id'];k=(sid,p,ci);a.req(sid in truth and p in r.POLICIES and type(ci) is int and ci in range(4) and k not in seen,'prediction grid');seen.add(k);t=truth[sid];q=z['queries']
        a.req(q in ev.PATHS and z['reads']==[0,1]+[2 if x=='bag' else 3 for x in q] and z['action'] in (0,1,2),'invalid path/action')
        hashes=t['rgb_sha256'];a.req(z['initial_key']==hashes[:2] and z['final_key']==[hashes[i] for i in z['reads']],'RGB key mismatch');a.req(math.isclose(z['spent'],sum(a.COSTS[ci][0 if x=='bag' else 1] for x in q),abs_tol=1e-12),'cost mismatch')
        for i,decision in enumerate(q+[z['action']]):
            k=(p,ci,tuple(q[:i]),tuple(z['final_key'][:2+i]));a.req(prefix.setdefault(k,decision)==decision,'inconsistent observed decision')
        x=dict(z,label=t['label']);k=(t['scenario'],ci,p);groups[k].append(x);contexts[k+(t['group'],)].append(x)
    a.req(len(seen)==len(truth)*4*len(r.POLICIES),'incomplete predictions')
    def summarize(d):
        return [dict(scenario=k[0],cost_id=k[1],policy=k[2],**({'group':k[3]} if len(k)==4 else {}),**a.summarize(v)) for k,v in sorted(d.items())]
    return summarize(groups),summarize(contexts)

def mixtures(metrics):
    d={(z['scenario'],z['cost_id'],z['policy']):z for z in metrics};out=[]
    for ci in range(4):
        for p in r.POLICIES:
            z=[d[sc,ci,p] for sc in b.SCENARIOS];cost=np.array([x['mean_total_cost'] for x in z]);cov=np.array([x['coverage'] for x in z]);fp=np.array([x['fp']/x['samples'] for x in z]);fn=np.array([x['fn']/x['samples'] for x in z]);
            for clean in (1.,.8,.5,.2,0.):
                w=np.array([clean]+[(1-clean)/4]*4);out.append(dict(cost_id=ci,policy=p,original_weight=clean,mean_total_cost=float(w@cost),coverage=float(w@cov),fp_fraction=float(w@fp),fn_fraction=float(w@fn)))
    return out

def worst(metrics):
    d={(z['scenario'],z['cost_id'],z['policy']):z['mean_total_cost'] for z in metrics};out=[]
    for ci in range(4):
        for p in r.POLICIES:
            costs=np.array([d[sc,ci,p] for sc in b.SCENARIOS])
            for rho in (0.,.25,.5,1.):out.append(dict(cost_id=ci,policy=p,rho=rho,worst_mixture_cost=float(max(r.vertices(r.NOMINAL,rho)@costs))))
    return out

def bootstrap(contexts):
    d={(z['scenario'],z['cost_id'],z['policy'],z['group']):z['mean_total_cost'] for z in contexts};gs=sorted({z['group'] for z in contexts});n=len(gs);draw=np.random.default_rng(20261125).integers(0,n,(2000,n));out=[]
    for ci in range(4):
        for p,p0 in [('robust25','bayes_active'),('robust50','bayes_active'),('robust100','bayes_active'),('robust50','robust50_static'),('robust50','reject_all'),('robust50','frozen_receipt')]:
            for clean in (.8,.2):
                w=np.array([clean]+[(1-clean)/4]*4);ds=np.array([w@np.array([d[sc,ci,p,g]-d[sc,ci,p0,g] for sc in b.SCENARIOS]) for g in gs]);lo,hi=np.quantile(ds[draw].mean(axis=1),[.025,.975]);out.append(dict(cost_id=ci,policy=p,reference=p0,original_weight=clean,clusters=n,reps=2000,seed=20261125,delta=float(ds.mean()),ci95_low=float(lo),ci95_high=float(hi)))
    return out

def write_csv(p,rs):
    with p.open('x',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)

def main(root,pred):
    a.req((pred/'PREDICTIONS_FROZEN').read_text(encoding='utf-8').strip()==r.PROTOCOL,'not frozen');report=json.loads((pred/'prediction_report.json').read_text(encoding='utf-8'));stress=root/r.STRESS
    a.req(report['protocol']==r.PROTOCOL and report['regression_label_accessed'] is False and report['historical_test_accessed'] is False and report['provenance']['stress_run']==r.STRESS and report['provenance']['stress_manifest_sha256']==a.sha((stress/'public/observations.jsonl').read_bytes()) and report['provenance']['predictor_sha256']==a.sha(Path(r.__file__).read_bytes()),'prediction provenance')
    a.req(report['prediction_sha256']==a.sha((pred/'predictions.jsonl').read_bytes()) and report['tables_sha256']==a.sha((pred/'policy_tables.json').read_bytes()),'prediction changed')
    # Read regression labels only after checking frozen output.
    meta=json.loads((stress/'private/meta.json').read_text(encoding='utf-8'));ar,truth,dig,_=ev.verify_data(root,stress,meta);a.req(dig==report['endpoint_sha256'],'endpoint mismatch')
    rows=a.rows(pred/'predictions.jsonl');a.req(len(rows)==report['rows']==43200,'row count');m,c=aggregate(rows,truth);a.req((len(m),len(c))==(180,2160),'aggregate count')
    prior_bytes=(root/'bidirectional_runs'/REFERENCE/'evaluation/report.json').read_bytes();a.req(a.sha(prior_bytes)=='2aeb3f7138dca1908a75f0ea8b16d94f3078e4f3013da74916c888da91248600','v0.5.9 reference report changed');prior=json.loads(prior_bytes);a.req(prior['stress_run']==r.STRESS,'reference stress mismatch');ref={(z['scenario'],z['cost_id']):z for z in prior['results'] if z['variant']=='receipt' and z['policy']=='status_value'}
    a.req(len(ref)==20,'missing frozen reference');checks=0
    for z in m:
        if z['policy']=='frozen_receipt':
            old=ref[z['scenario'],z['cost_id']];a.req(all(math.isclose(z[k],old[k],abs_tol=1e-10) if z[k] is not None and old[k] is not None else z[k]==old[k] for k in a.summarize([dict(action=2,label=0,queries=[],spent=0)])),'legacy reference mismatch');checks+=1
    a.req(checks==20,'reference count');bounds=prior['oracle_bounds'];
    for z in m:a.req(z['mean_total_cost']+1e-10>=bounds[z['scenario']]['adaptive_cost_bounds'][z['cost_id']],'below scenario oracle')
    mix=mixtures(m);w=worst(m);boot=bootstrap(c);
    for z in mix:
        if z['original_weight']==.2:a.req(z['mean_total_cost']+1e-10>=bounds['pooled_hidden_scenario']['adaptive_cost_bounds'][z['cost_id']],'below pooled oracle')
    a.req((len(mix),len(w),len(boot))==(180,144,48),'analysis counts')
    out=pred/'evaluation';out.mkdir(exist_ok=False)
    for name,rs in [('metrics.csv',m),('primary_metrics.csv',[z for z in m if z['cost_id']==0]),('context_metrics.csv',c),('mixture_metrics.csv',mix),('worst_mixture.csv',w),('paired_bootstrap.csv',boot)]:write_csv(out/name,rs)
    payload=dict(protocol=r.PROTOCOL,raw_audit=ar,prediction_report_sha256=a.sha((pred/'prediction_report.json').read_bytes()),reference_rows=checks,reference_oracle_bounds=bounds,results=m,mixtures=mix,worst=w,bootstrap=boot,note='Post-hoc regression on v0.5.9; hypothetical prior mixtures. Cluster CI conditional on observed contexts, not a population safety guarantee.')
    (out/'report.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(r.PROTOCOL+'\n',encoding='utf-8');print(f'SF_ROBUST_EVAL: PASS rows={len(m)} context_rows={len(c)} mixtures={len(mix)} worst={len(w)} bootstrap={len(boot)} reference={checks} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('prediction',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.prediction)
