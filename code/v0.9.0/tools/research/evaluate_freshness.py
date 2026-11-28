"""Post-hoc evaluator. Read regression truth only after frozen output validation."""
from __future__ import annotations
import argparse,csv,json,math,sys
from pathlib import Path
from collections import defaultdict
import validate_active_holdout as audit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import freshness_policy as f
import active_policy as a

def evaluate(rows,truth):
    all_rows=defaultdict(list); contexts=defaultdict(list); regimes=defaultdict(list); seen=set(); consistency={}; finals={}
    for r in rows:
        sid,sc,v,ci,p=(r[k] for k in ('sample_id','scenario','variant','cost_id','policy')); k=(sc,v,ci,p)
        a.req(sid in truth and sc in f.SCENARIOS and v in f.VARIANTS and type(ci) is int and ci in range(len(a.COSTS)) and p in f.POLICIES and k+(sid,) not in seen,'bad join/duplicate');seen.add(k+(sid,))
        q=r['queries']; a.req(q in ([],['bag'],['shop'],['bag','shop']) and r['reads']==[0,1]+[2 if x=='bag' else 3 for x in q],'query path')
        a.req(r['p'] in (0,.5,1) and r['action']==a.terminal(r['p']) and len(r['stage_probabilities'])==len(q)+1 and r['stage_probabilities'][0]==r['initial_p'] and r['stage_probabilities'][-1]==r['p'] and all(z in (0,.5,1) for z in r['stage_probabilities']),'decision')
        a.req(math.isclose(r['spent'],sum(a.COSTS[ci][0 if x=='bag' else 1] for x in q),abs_tol=1e-12),'query cost')
        a.req(len(r['initial_key'])==2 and len(r['final_key'])==2+len(q) and r['final_key'][:2]==r['initial_key'] and all(isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in r['final_key']),'digest schema')
        ik=(v,ci,p,tuple(r['initial_key']));iv=(r['initial_p'],q[0] if q else None);a.req(consistency.setdefault(ik,iv)==iv,'initial inconsistency')
        fk=(v,ci,p,tuple(q),tuple(r['final_key']));fv=(r['p'],r['action']);a.req(finals.setdefault(fk,fv)==fv,'final inconsistency')
        t=truth[sid];z=dict(r,label=int(t['truth']['true_outcome']));all_rows[k].append(z);contexts[k+(t['context']['index'],)].append(z);regimes[k+(t['regime'],)].append(z)
    expected={(sc,v,ci,p) for sc in f.SCENARIOS for v in f.VARIANTS for ci in range(len(a.COSTS)) for p in f.POLICIES}
    a.req(set(all_rows)==expected and all(len(rs)==len(truth) for rs in all_rows.values()),'incomplete grid')
    def aggregate(d,extra=None):
        out=[]
        for key,rs in sorted(d.items()):
            sc,v,ci,p=key[:4];m=dict(scenario=sc,variant=v,cost_id=ci,bag_cost=a.COSTS[ci][0],shop_cost=a.COSTS[ci][1],policy=p)
            if extra:m[extra]=key[4]
            out.append(dict(**m,**a.summarize(rs)))
        return out
    return aggregate(all_rows),aggregate(contexts,'group'),aggregate(regimes,'regime')

def main(root,pred):
    run=root/f.RUN
    a.req((pred/'PREDICTIONS_FROZEN').read_text(encoding='utf-8').strip()==f.PROTOCOL,'not frozen')
    r=json.loads((pred/'prediction_report.json').read_text(encoding='utf-8'))
    a.req(r['protocol']==f.PROTOCOL and r['regression_label_accessed'] is False and r['historical_test_accessed'] is False and r['provenance']['regression_run']==f.RUN and r['provenance']['regression_public_sha256']==f.MANIFEST==a.sha((run/'public/observations.jsonl').read_bytes()),'source mismatch')
    a.req(r['prediction_sha256']==a.sha((pred/'predictions.jsonl').read_bytes()) and r['values_sha256']==a.sha((pred/'value_tables.json').read_bytes()),'prediction changed')
    ar=audit.validate(run); t=audit.rows(run/'private/truth.jsonl');lookup={z['sample_id']:z for z in t}
    hashes={e['rgb_sha256'] for z in t for e in [*z['capture'],*[q['frame'] for q in z['queries'].values()]]}
    a.req(a.sha('\n'.join(sorted(hashes)).encode())==r['endpoint_sha256'],'raw frame changed')
    rows=a.rows(pred/'predictions.jsonl');a.req(len(rows)==r['rows']==240*len(f.SCENARIOS)*len(f.VARIANTS)*len(a.COSTS)*len(f.POLICIES),'prediction count')
    m,c,g=evaluate(rows,lookup)
    # Previous unchanged-policy controls must reproduce the original evaluation.
    ref=root/'holdout_runs/eval_1224ef3ac5f645e19e0771718809fc1c/evaluation/report.json'
    old=json.loads(ref.read_text(encoding='utf-8'))
    a.req(old['protocol']=='sf-p5-005d-frozen-v1' and old['audit']['source_run']==f.RUN,'reference provenance')
    lookup_old={(z['scenario'],z['cost_id'],z['policy']):z for z in old['results']}
    reference_rows=0
    for z in m:
        if z['variant']!='exact' or z['policy'] not in ('reject','confidence_bag_then_shop'):continue
        prior=lookup_old[(z['scenario'],z['cost_id'],z['policy'])]
        for key in ('samples','accepted','fp','fn','rejected','queries','coverage','mean_query_cost','mean_total_cost','query_rate','mean_queries','selective_error'):
            if z[key] is None or prior[key] is None:a.req(z[key]==prior[key],'reference mismatch '+key)
            else:a.req(math.isclose(z[key],prior[key],rel_tol=0,abs_tol=1e-10),'reference mismatch '+key)
        reference_rows+=1
    a.req(reference_rows==40,'reference row count')
    out=pred/'evaluation';out.mkdir(exist_ok=False)
    for name,rs in [('metrics.csv',m),('primary_metrics.csv',[z for z in m if z['cost_id']==0]),('context_metrics.csv',c),('regime_metrics.csv',g)]:
        with (out/name).open('x',encoding='utf-8',newline='') as stream:w=csv.DictWriter(stream,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    report=dict(protocol=f.PROTOCOL,prediction_report_sha256=a.sha((pred/'prediction_report.json').read_bytes()),prediction_sha256=r['prediction_sha256'],audit=ar,reference_control_rows=reference_rows,reference_report_sha256=a.sha(ref.read_bytes()),results=m,note='Regression on previously examined 240 source cases; paired perturbations; no independent confirmation; no reverse or online query, no measured costs.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(f.PROTOCOL+'\n',encoding='utf-8')
    print(f'SF_FRESHNESS_EVAL: PASS samples={len(lookup)} rows={len(m)} context_rows={len(c)} regime_rows={len(g)} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('prediction',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.prediction)
