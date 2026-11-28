"""Trusted evaluator, separate from frozen predictor. No feedback into fit."""
from __future__ import annotations
import argparse,csv,json,sys
from pathlib import Path
from collections import defaultdict,Counter
import math
import validate_active_holdout as audit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import holdout_policy as h
import active_policy as a


def evaluate(rows,truth):
    groups=defaultdict(list); context=defaultdict(list); regime=defaultdict(list); seen=set()
    for r in rows:
        a.req(set(r)=={'sample_id','scenario','cost_id','policy','executed_policy','evidence','action','p','initial_p','queries','spent','initial_key','final_key','reads','stage_probabilities'},'prediction schema')
        sid,sc,ci,policy=(r[k] for k in ('sample_id','scenario','cost_id','policy')); key=(sc,ci,policy,sid)
        a.req(sid in truth and sc in h.SCENARIOS and type(ci) is int and ci in range(len(a.COSTS)) and policy in h.POLICIES and key not in seen,'prediction join/duplicate'); seen.add(key)
        q=r['queries']; a.req(q in ([],['bag'],['shop'],['bag','shop']) and r['reads']==[0,1]+[2 if x=='bag' else 3 for x in q],'query path')
        a.req(len(r['stage_probabilities'])==len(q)+1 and r['stage_probabilities'][0]==r['initial_p'] and r['stage_probabilities'][-1]==r['p'] and all(p in (0,.5,1) for p in r['stage_probabilities']),'evidence score')
        a.req(r['action']==(int(r['p']>.5) if policy=='forced' else a.terminal(r['p'])),'terminal decision')
        a.req(math.isclose(r['spent'],sum(a.COSTS[ci][0 if x=='bag' else 1] for x in q),abs_tol=1e-12),'query cost')
        a.req(len(r['initial_key'])==2 and len(r['final_key'])==2+len(q) and r['initial_key']==r['final_key'][:2] and all(isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in r['final_key']),'observed digest')
        t=truth[sid]; z=dict(r,label=int(t['truth']['true_outcome'])); k=(sc,ci,policy)
        groups[k].append(z); context[k+(t['context']['index'],)].append(z); regime[k+(t['regime'],)].append(z)
    expected={(sc,ci,p) for sc in h.SCENARIOS for ci in range(len(a.COSTS)) for p in h.POLICIES}
    a.req(set(groups)==expected and all(len(rs)==len(truth) for rs in groups.values()),'incomplete grid')
    def summarize(d,extra=None):
        out=[]
        for key,rs in sorted(d.items()):
            sc,ci,p=key[:3]; meta=dict(scenario=sc,cost_id=ci,bag_cost=a.COSTS[ci][0],shop_cost=a.COSTS[ci][1],policy=p)
            if extra:meta[extra]=key[3]
            out.append(dict(**meta,**a.summarize(rs)))
        return out
    return summarize(groups),summarize(context,'group'),summarize(regime,'regime')

def main(run,pred):
    a.req((pred/'PREDICTIONS_FROZEN').read_text(encoding='utf-8').strip()==h.PROTOCOL,'predictions not frozen')
    r=json.loads((pred/'prediction_report.json').read_text(encoding='utf-8'))
    a.req(r['protocol']==h.PROTOCOL and r['holdout_label_accessed'] is False and r['historical_test_accessed'] is False and r['provenance']['holdout_run']==run.name and r['train_endpoint_overlap']==0,'prediction provenance')
    a.req(a.sha((pred/'predictions.jsonl').read_bytes())==r['predictions_sha256'] and a.sha((pred/'frozen_values.json').read_bytes())==r['values_sha256'],'frozen output changed')
    a.req(r['provenance']['holdout_public_sha256']==a.sha((run/'public/observations.jsonl').read_bytes()),'public manifest changed')
    # Only here, after immutable prediction verification, read holdout truth.
    ar=audit.validate(run); t=audit.rows(run/'private/truth.jsonl'); lookup={z['sample_id']:z for z in t}
    hashes={e['rgb_sha256'] for z in t for e in [*z['capture'],*[q['frame'] for q in z['queries'].values()]]}
    a.req(a.sha('\n'.join(sorted(hashes)).encode())==r['holdout_endpoint_set_sha256'],'holdout endpoint fingerprint changed')
    rows=a.rows(pred/'predictions.jsonl'); a.req(len(rows)==r['rows']==240*len(h.SCENARIOS)*len(a.COSTS)*len(h.POLICIES),'prediction count')
    metrics,context,regime=evaluate(rows,lookup)
    out=pred/'evaluation';out.mkdir(exist_ok=False)
    for name,rs in [('metrics.csv',metrics),('primary_metrics.csv',[m for m in metrics if m['cost_id']==0]),('context_metrics.csv',context),('regime_metrics.csv',regime)]:
        with (out/name).open('x',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    report=dict(protocol=h.PROTOCOL,prediction_report_sha256=a.sha((pred/'prediction_report.json').read_bytes()),prediction_sha256=r['predictions_sha256'],audit=ar,results=metrics,note='240 independent-by-context source cases from the same simulator; paired offline perturbations on those same cases, not 1200 independent trials. No training on holdout. Same purchase action and fixed query order; no online or natural-fault generalization claim.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(h.PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_HOLDOUT_EVAL: PASS samples={len(lookup)} scenarios={len(h.SCENARIOS)} rows={len(metrics)} context_rows={len(context)} regime_rows={len(regime)} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('prediction',type=Path);args=p.parse_args();main(args.run,args.prediction)
