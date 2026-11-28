"""SF-P5-004: fixed-cost decision experiment on frozen development OOF scores.
Only public calibration RGB, calibration supervision and accepted development runs.
Empirical oracle uses labels for evaluation only, never for inference.
"""
from __future__ import annotations
import argparse, csv, json, uuid, platform
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
import baselines as b
import calibration as c

PROTOCOL='sf-p5-004-dev-v1'
CAL_RUN='dev_8d7fba2327154294b6aac149c514f926'
MODELS=('histogram_lr','mobilenet_v3_small')
METHODS=('raw','isotonic')
FP_COSTS=(1.,2.,5.,10.)
REJECT_COSTS=(.05,.1,.2,.4)
PRIMARY=(5.,1.,.2)
POLICIES=('hist_raw_forced','hist_cost_forced','hist_symmetric_reject',
          'hist_raw_bayes','hist_iso_bayes','mobile_raw_bayes','mobile_iso_bayes',
          'mean_iso_bayes','interval_iso','interval_raw_iso')
# action encoding: 0 failure, 1 success, 2 reject; prefer reject on exact ties,
# otherwise prefer failure. No label or observation identity used to decide.
def decision(lo,hi,fp,fn,r,allow_reject=True):
    lo=np.asarray(lo,dtype=float); hi=np.asarray(hi,dtype=float)
    b.require(lo.shape==hi.shape and lo.ndim==1 and np.isfinite(lo).all() and np.isfinite(hi).all() and np.all((0<=lo)&(lo<=hi)&(hi<=1)),'invalid probability interval')
    b.require(all(np.isfinite(v) and v>0 for v in (fp,fn,r)),'invalid costs')
    fail=fn*hi; success=fp*(1-lo)
    a=np.where(success<fail,1,0)
    if allow_reject: a=np.where(r<=np.minimum(fail,success),2,a)
    return a.astype(int)

def policies(p,fp,fn,r):
    h,hi,m,mi=(p[f'{name}__{method}'] for name in MODELS for method in METHODS)
    mean=(hi+mi)/2
    iso=np.stack([hi,mi]); allp=np.stack([h,hi,m,mi])
    return {
        'hist_raw_forced':(h>.5).astype(int),
        'hist_cost_forced':decision(h,h,fp,fn,r,False),
        'hist_symmetric_reject':decision(h,h,1.,1.,r),
        'hist_raw_bayes':decision(h,h,fp,fn,r),
        'hist_iso_bayes':decision(hi,hi,fp,fn,r),
        'mobile_raw_bayes':decision(m,m,fp,fn,r),
        'mobile_iso_bayes':decision(mi,mi,fp,fn,r),
        'mean_iso_bayes':decision(mean,mean,fp,fn,r),
        'interval_iso':decision(iso.min(0),iso.max(0),fp,fn,r),
        'interval_raw_iso':decision(allp.min(0),allp.max(0),fp,fn,r),
    }

def group_indices(keys):
    groups=defaultdict(list)
    for i,k in enumerate(keys): groups[k].append(i)
    return list(groups.values())

def oracle(y,keys,fp,fn,r):
    """Empirical label-aware oracle for fixed RGB observation; evaluation only."""
    cost=0.; mixed=np.zeros(len(y),dtype=bool)
    for ix in group_indices(keys):
        pos=int(y[ix].sum()); neg=len(ix)-pos
        cost+=min(fn*pos,fp*neg,r*len(ix))
        if pos and neg: mixed[ix]=True
    return cost/len(y),mixed

def summarize(y,a,fp,fn,r,mixed):
    b.require(len(y)==len(a)==len(mixed)>0 and np.isin(y,[0,1]).all() and np.isin(a,[0,1,2]).all(),'invalid evaluation arrays')
    n=len(y); accept=a!=2; na=int(accept.sum()); rej=n-na
    false_success=int(((a==1)&(y==0)).sum()); false_failure=int(((a==0)&(y==1)).sum()); err=false_success+false_failure
    def ratio(n,d): return float(n/d) if d else None
    return {'samples':n,'accepted':na,'rejected':rej,'coverage':na/n,'fp':false_success,'fn':false_failure,
            'selective_error':ratio(err,na),'false_success_per_negative':ratio(false_success,int((y==0).sum())),
            'false_success_per_confirmed_success':ratio(false_success,int((a==1).sum())),
            'mean_cost':(fp*false_success+fn*false_failure+r*rej)/n,
            'ambiguous_samples':int(mixed.sum()),'ambiguous_reject_rate':ratio(int(((a==2)&mixed).sum()),int(mixed.sum())),
            'unambiguous_reject_rate':ratio(int(((a==2)&~mixed).sum()),int((~mixed).sum()))}

def validate_actions(a,keys):
    seen={}
    for k,v in zip(keys,a): b.require(seen.setdefault(k,int(v))==int(v),'same observation different decision')

def evaluate_grid(y,keys,groups,p):
    b.require(set(p)=={f'{n}__{m}' for n in MODELS for m in METHODS},'missing OOF scores')
    for z in p.values():
        b.require(len(z)==len(y),'probability count'); c.raw_prob(z,'probability_uncalibrated')
        seen={}
        for k,v in zip(keys,z): b.require(seen.setdefault(k,float(v))==float(v),'same observation different probability')
    rows=[]; context=[]; primary={}
    g=np.asarray(groups)
    for fp in FP_COSTS:
        for r in REJECT_COSTS:
            fn=1.; bound,mixed=oracle(y,keys,fp,fn,r)
            for name,a in policies(p,fp,fn,r).items():
                validate_actions(a,keys)
                m=summarize(y,a,fp,fn,r,mixed)
                regret=m['mean_cost']-bound
                b.require(regret>=-1e-12,'policy below empirical observation oracle')
                row={'policy':name,'fp_cost':fp,'fn_cost':fn,'reject_cost':r,**m,'oracle_mean_cost':bound,'regret':max(0.,regret)}; rows.append(row)
                for gid in sorted(set(groups)):
                    sel=g==gid
                    context.append({'policy':name,'fp_cost':fp,'fn_cost':fn,'reject_cost':r,'group_digest':gid,**summarize(y[sel],a[sel],fp,fn,r,mixed[sel])})
                if (fp,fn,r)==PRIMARY: primary[name]=a
    return rows,context,primary

def read_join(path,ids,fields):
    rows=b.read_rows(path); lookup={}
    for row in rows:
        b.require(set(row)==set(fields) and row['sample_id'] not in lookup,'invalid or duplicate row: '+str(path))
        lookup[row['sample_id']]=row
    b.require(set(lookup)==set(ids),'sample IDs mismatch: '+str(path))
    return [lookup[i] for i in ids]

def verify_fold_file(path,ids,groups,fold):
    rows=read_join(path,ids,('sample_id','group_digest','fold'))
    for row,g,f in zip(rows,groups,fold):
        b.require(row['group_digest']==g and type(row['fold']) is int and row['fold']==f,'saved fold mismatch')

def verify_oof(path,ids,fold,expected,keys):
    rows=read_join(path,ids,('sample_id','fold','probability'))
    b.require(all(type(r['fold']) is int and r['fold']==f and type(r['probability']) in (int,float) for r,f in zip(rows,fold)),'invalid OOF row')
    p=np.array([r['probability'] for r in rows],dtype=float)
    c.raw_prob(p,'probability_uncalibrated')
    b.require(np.allclose(p,expected,rtol=0,atol=1e-10),'saved OOF probability not reproducible')
    seen={}
    for key,v in zip(keys,p): b.require(seen.setdefault(key,float(v))==float(v),'same observation different OOF probabilities')
    return p

def load_inputs(root):
    raw=root/b.RUN; split=root/('split_'+b.RUN); cal=root/'calibration_runs'/CAL_RUN
    b.require((raw/'COMPLETE').read_text().strip()==b.SCHEMA and (split/'COMPLETE').read_text().strip()==b.SCHEMA,'incomplete dataset')
    records,hashes=b.load_split(raw,split,'calibration',600)
    ids=[]; keys=[]; groups=[]; labels=[]
    for sid,paths,label in records:
        a,z=(b.read_rgb(path) for path in paths); ids.append(sid); labels.append(label); groups.append(c.context_key(a)); keys.append((b.sha(a.tobytes()),b.sha(z.tobytes())))
    y=np.array(labels,dtype=int); fold=c.build_folds(groups,keys,y)
    endpoint=b.sha('\n'.join(sorted({h for key in keys for h in key})).encode())
    b.require(hashes==c.EXPECTED_CAL and endpoint==c.EXPECTED_ENDPOINT,'frozen data changed')
    report=json.loads((cal/'report.json').read_text(encoding='utf-8'))
    b.require((cal/'COMPLETE').read_text().strip()==c.PROTOCOL and report['protocol']==c.PROTOCOL and report['dataset']==b.RUN and report['test_accessed'] is False and report['private_accessed'] is False and report['folds']==5 and len(report['results'])==44,'calibration source protocol mismatch')
    b.require(report['calibration_manifest_sha256']==hashes and report['calibration_endpoint_sha256']==endpoint,'calibration report fingerprints changed')
    script=Path(c.__file__).read_bytes(); lf=script.replace(b'\r\n',b'\n')
    b.require(report['script_sha256'] in {b.sha(script),b.sha(lf),b.sha(lf.replace(b'\n',b'\r\n'))},'calibration script differs from accepted run (excluding CRLF normalization)')
    verify_fold_file(cal/'folds.jsonl',ids,groups,fold)
    p={}; provenance={'calibration_report_sha256':b.sha((cal/'report.json').read_bytes()),'fold_file_sha256':b.sha((cal/'folds.jsonl').read_bytes()),'manifest_sha256':hashes,'endpoint_sha256':endpoint,'sources':{}}
    for name,source,protocol in zip(MODELS,(root/'baseline_runs'/c.CLASSIC,root/'deep_runs'/c.DEEP),('sf-p5-001-dev-v2','sf-p5-002-dev-v1')):
        r=json.loads((source/'report.json').read_text(encoding='utf-8')); src=report['source_reports'][source.name]
        pred=source/f'{name}_calibration_predictions.jsonl'
        b.require((source/'COMPLETE').read_text().strip()==protocol and r['protocol']==protocol and r['test_accessed'] is False and r['dataset']==b.RUN and r['source_manifest_sha256']['calibration']==hashes and r['rgb_endpoint_set_sha256']['calibration']==endpoint,'base run protocol mismatch')
        b.require(src['sha256']==b.sha((source/'report.json').read_bytes()) and src['prediction_sha256'][name]==b.sha(pred.read_bytes()),'base prediction/report fingerprint changed')
        metric=r['models'][name]; s=c.load_scores(pred,ids,keys,y,metric); kind=metric['score_type']; provenance['sources'][name]={'report_sha256':src['sha256'],'prediction_sha256':src['prediction_sha256'][name],'oof':{}}
        for method in METHODS:
            tag=f'{name}__{method}'; path=cal/f'{tag}_oof.jsonl'
            expected,_=c.crossfit(s,y,fold,keys,method,kind); p[tag]=verify_oof(path,ids,fold,expected,keys)
            mr=[z for z in report['results'] if z['model']==name and z['method']==method]; b.require(len(mr)==1,'duplicate/missing report row')
            current=c.metrics(y,p[tag])[0]
            for k in ('accuracy','auroc','brier','nll','ece10','aurc_tie_block'):
                b.require(abs(current[k]-mr[0][k])<=1e-10,'OOF metric mismatch: '+tag+' '+k)
            provenance['sources'][name]['oof'][method]=b.sha(path.read_bytes())
    _,mixed=oracle(y,keys,*PRIMARY)
    b.require(len(group_indices(keys))==285 and int(mixed.sum())==60,'unexpected empirical ambiguity structure')
    for ix in group_indices(keys):
        if mixed[ix[0]]: b.require(int(y[ix].sum())*2==len(ix),'unexpected mixed observation balance')
    return ids,y,keys,groups,fold,p,provenance

def write_csv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def run(root,out):
    ids,y,keys,groups,fold,p,provenance=load_inputs(root)
    rows,contexts,primary=evaluate_grid(y,keys,groups,p)
    out.mkdir(parents=True,exist_ok=False)
    write_csv(out/'metrics.csv',rows); write_csv(out/'context_metrics.csv',contexts)
    primary_rows=[r for r in rows if (r['fp_cost'],r['fn_cost'],r['reject_cost'])==PRIMARY]
    write_csv(out/'primary_metrics.csv',primary_rows)
    (out/'primary_decisions.jsonl').write_text(''.join(json.dumps({'sample_id':sid,'fold':int(f),'actions':{name:int(a[i]) for name,a in primary.items()}})+'\n' for i,(sid,f) in enumerate(zip(ids,fold))),encoding='utf-8')
    report={'protocol':PROTOCOL,'dataset':b.RUN,'calibration_run':CAL_RUN,'samples':len(y),'groups':len(set(groups)),'unique_observations':len(group_indices(keys)),'test_accessed':False,'private_accessed':False,'cost_grid':{'fp':FP_COSTS,'fn':1.,'reject':REJECT_COSTS},'primary_cost':PRIMARY,'policies':POLICIES,'provenance':provenance,'script_sha256':b.sha(Path(__file__).read_bytes()),'versions':{'python':platform.python_version(),'numpy':np.__version__},'note':'Development only; assumed costs, fixed policies; intervals are heuristic model/calibrator envelopes, not confidence intervals; oracle and ambiguity labels used for evaluation only; no generalization or statistical guarantee. Actions 0 failure,1 success,2 reject. Reject ties preferred. Symmetric policy uses equal cost thresholds, evaluated at actual asymmetric costs.','primary_results':primary_rows,'results':rows}
    (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    for row in primary_rows: print('SF_RISK_PRIMARY '+json.dumps(row,sort_keys=True),flush=True)
    (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8'); return report

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--research-root',type=Path,default=Path('data/research')); a=ap.parse_args()
    out=a.research_root/'risk_runs'/('dev_'+uuid.uuid4().hex); report=run(a.research_root,out)
    print(f'SF_RISK: PASS policies={len(POLICIES)} cost_settings={len(FP_COSTS)*len(REJECT_COSTS)} rows={len(report["results"])} groups=15 samples=600 test_accessed=false private_accessed=false path={out.resolve()}')
if __name__=='__main__': main()
