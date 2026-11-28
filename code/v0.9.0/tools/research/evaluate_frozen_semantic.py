"""Join frozen predictions to independent truth only after prediction completion."""
import argparse,csv,gzip,json,uuid
from pathlib import Path
import numpy as np
import frozen_semantic as f
import validate_semantic_holdout as v
from frozen_semantic import p,b

KEYS=[(rep,prior,ci,pol) for rep,pol in f.CONFIGS for prior in p.specs() for ci in range(4)]
FIELDS=('rep','prior','cost_id','policy')

def aggregate(pred,truth):
    # Unique ordered factorial, 12 contexts x 4 layouts x 4 actions x 25 strata.
    groups=sorted({z['context']['index'] for z in truth.values()});gi={g:i for i,g in enumerate(groups)};ks=list(v.ACTIONS)
    arr=np.zeros((len(KEYS),len(groups),4,4,25,9),dtype=np.int64)
    with gzip.open(pred,'rt',encoding='utf-8',newline='') as file:
        rr=csv.reader(file);p.req(next(rr)==['sample_id','rep','prior','cost_id','policy','action','bag_queries','shop_queries','prebag_reads'],'prediction schema')
        for sid,t in sorted(truth.items()):
            c=t['context'];j=5*p.MODES.index(t['regime'])+p.ARMS.index(t['dispatch']);p.req(t['expected']==(j%5==0),'label mismatch');g,l,k=gi[c['index']],c['layout'],ks.index(c['kind'])
            for i,(rep,prior,ci,pol) in enumerate(KEYS):
                row=next(rr,None);p.req(row is not None and len(row)==9 and row[:5]==[sid,rep,prior,str(ci),pol],'missing or unordered prediction')
                act,nb,ns,pre=map(int,row[5:]);p.req(act in (0,1,2) and nb in (0,1) and ns in (0,1) and pre in (0,1) and (pre or nb+ns==0),'invalid decision')
                if rep=='constant':p.req((act,nb,ns,pre)==(b.r.STOP[pol],0,0,0),'constant read')
                if pol=='fixed_bag':p.req((nb,ns,pre)==(1,0,1),'fixed bag read')
                if pol=='static':p.req((nb,ns,pre)==(0,0,1),'static read')
                if not pre:p.req(rep=='constant' or pol=='active_gate','non-gated missing acquisition')
                arr[i,g,l,k,j]+=b.stat(j,(act,nb,ns,pre))
        p.req(next(rr,None) is None,'extra prediction')
    p.req(np.all(arr[...,0]==1),'factorial cells');return groups,arr

def summarize(groups,arr):
    metrics=[];contexts=[];layouts=[];families=[];actions=[];strata=[];contrasts=[];spec=p.specs()
    for key,mat in zip(KEYS,arr):
        rep,prior,ci,pol=key;meta=dict(zip(FIELDS,key));vs=spec[prior];cost=p.COSTS[ci];c=mat.sum(axis=(0,1,2));metrics.append(dict(**meta,**b.summarize(c,cost,vs)))
        for g,x in zip(groups,mat.sum(axis=(1,2))):contexts.append(dict(**meta,group=g,**b.summarize(x,cost,vs)))
        for l,x in enumerate(mat.sum(axis=(0,2))):layouts.append(dict(**meta,layout=l,**b.summarize(x,cost,vs)))
        for name,sl in [('seen',slice(0,2)),('novel',slice(2,4))]:families.append(dict(**meta,family=name,**b.summarize(mat[:,sl].sum(axis=(0,1,2)),cost,vs)))
        for kind,x in zip(v.ACTIONS,mat.sum(axis=(0,1))):actions.append(dict(**meta,kind=kind,**b.summarize(x,cost,vs)))
        for j,x in enumerate(c):strata.append(dict(**meta,mode=p.MODES[j//5],arm=p.ARMS[j%5],**dict(zip(b.COLS,map(int,x)))))
        for i,arm in enumerate(p.ARMS[1:],1):
            w=np.zeros((1,25));w[0,::5]=w[0,i::5]=.1;z=b.summarize(c,cost,w);contrasts.append(dict(**meta,contrast=arm,**{k:z[k] for k in ('risk','risk_plus_prebag','min_coverage','min_correct_coverage','min_success_recall','max_fpr','max_queries','max_prebag_rate')},samples=int(c[::5,0].sum()+c[i::5,0].sum())))
    ctx={(z['rep'],z['prior'],z['cost_id'],z['policy'],z['group']):z for z in contexts};boot=[];ids=np.random.default_rng(f.SPEC['bootstrap_seed']).integers(0,len(groups),(f.SPEC['bootstrap_reps'],len(groups)))
    # Only primary prior/cost; paired context differences, not 4800 IID.
    for rep,pol in f.SPEC['controls']:
        for metric in ('risk_plus_prebag','risk','min_success_recall','max_fpr','min_coverage'):
            ds=np.array([ctx['constraint_vector','uniform_p0.5',0,'active_gate',g][metric]-ctx[rep,'uniform_p0.5',0,pol,g][metric] for g in groups]);lo,hi=np.quantile(ds[ids].mean(axis=1),[.025,.975]);boot.append(dict(control_rep=rep,control_policy=pol,prior='uniform_p0.5',cost_id=0,metric=metric,delta=float(ds.mean()),ci_low=float(lo),ci_high=float(hi),clusters=len(groups),degenerate=bool(np.ptp(ds)<1e-12)))
    return dict(metrics=metrics,context_metrics=contexts,layout_metrics=layouts,layout_family_metrics=families,action_metrics=actions,stratum_metrics=strata,balanced_contrasts=contrasts,paired_bootstrap=boot)

def main(pred):
    root=f.ROOT;bundle,sha=f.check(root);pred=pred.resolve();p.req(pred.parent== (root/'frozen_semantic_runs').resolve() and (pred/'COMPLETE').read_text().strip()==f.PROTOCOL,'prediction directory/marker');p.req(not (pred/'evaluation').exists(),'evaluation exists')
    meta=f.read_json(pred/'prediction_report.json');p.req(meta['protocol']==f.PROTOCOL and meta['freeze_sha256']==sha and meta['rows']==4800*len(KEYS) and meta['samples']==4800 and meta['holdout_private_read_by_predictor'] is False,'prediction provenance')
    for name,h in meta['file_sha256'].items():p.req(p.sha(pred/name)==h,'prediction file changed')
    run=root/meta['source_run'];p.req(run.parent==root and run.name.startswith('semantic_holdout_holdout_'),'formal run');audit=f.read_json(root/(run.name+'_audit.json'));p.req(audit['split']=='holdout' and audit['samples']==4800 and audit['freeze_sha256']==sha and audit['capture_commit_supplied']==bundle['commit'],'audit provenance')
    # Revalidate entire independent capture, including pixel hashes, before joining.
    actual,_=v.validate(run);p.req(actual=={k:x for k,x in audit.items() if k!='against'},'audit mismatch');smoke=f.smoke_check(root,bundle,sha);p.req(audit['against']==[dict(run=x,exact_rgb_overlap=0) for x in (b.e.DEV,f.SMOKE_OLD,smoke['source_run'])],'independence audit');p.req(p.sha(run/'public/observations.jsonl')==meta['public_manifest_sha256'],'public manifest changed')
    truth={z['sample_id']:z for z in v.rows(run/'private/truth.jsonl')};p.req(len(truth)==4800,'truth count')
    ledger=v.rows(pred/'public_read_hashes.jsonl');p.req(len(ledger)==4800 and {z['sample_id'] for z in ledger}==set(truth),'read ledger')
    for z in ledger:
        t=truth[z['sample_id']];frames=[*t['capture'],t['pre_bag'],*(x['frame'] for x in t['queries'].values())];expected={x['path']:x['png_sha256'] for x in frames};p.req(all(expected.get(name)==h for name,h in z['files'].items()),'read RGB provenance')
    groups,arr=aggregate(pred/'predictions.csv.gz',truth);p.req(groups==list(range(6,18)),'context ids');outputs=summarize(groups,arr);out=pred/'evaluation';out.mkdir(exist_ok=False)
    for name,rows in outputs.items():b.write_csv(out/(name+'.csv'),rows)
    f.write_json(out/'report.json',dict(protocol=f.PROTOCOL,freeze_sha256=sha,prediction_report_sha256=p.sha(pred/'prediction_report.json'),audit_sha256=p.sha(root/(run.name+'_audit.json')),source_run=run.name,rows=meta['rows'],samples=4800,contexts=12,counts={k:len(x) for k,x in outputs.items()},file_sha256={x.name:p.sha(x) for x in out.iterdir()},note='Frozen holdout evaluation; no refitting; costs hypothetical, paired context bootstrap descriptive. Strata reweighted using prespecified prior vertices. Novel layouts contain same item catalog, not unseen actions. No population guarantee.'))
    (out/'COMPLETE').write_text(f.PROTOCOL+'\n',encoding='utf-8');print(f'SF_SEM_EVAL: PASS rows={meta["rows"]} metrics={len(outputs["metrics"])} path={out}')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('prediction',type=Path);main(ap.parse_args().prediction)
