"""SF-P5-003: development-only, group cross-fitting of saved prediction scores.
No private, evaluator, test manifests or model deserialization. No GPU needed.
"""
from __future__ import annotations
import argparse, csv, json, uuid, math, platform
import scipy, sklearn
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
from scipy.special import expit, logit, xlogy
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score, accuracy_score, confusion_matrix, brier_score_loss
import baselines as b

PROTOCOL='sf-p5-003-dev-oof-v1'
CLASSIC='dev_19b6491b13ec441c86da7ef2cec9706a'
DEEP='dev_cee61524e82346c894f867262d7ded8a'
NAMES=(('majority','pixel_lr','ssim_lr','histogram_lr','hog_svm','fusion_lr','fusion_rf'),('resnet18','mobilenet_v3_small','dinov2_small','clip_b32'))
METHODS=('raw','platt','temperature','isotonic')
EPS=1e-7
EXPECTED_CAL={'public':'ee732e1e239efa9bb49ba02510f91cfc58ed26b86e24abb1560616f650a8521e','supervision':'71002b36add3e0972ac4d69aaad587a5bfd07e012e375da7ff0eb15759896fde'}
EXPECTED_ENDPOINT='511cec16ff84dd87ba817d76a38274dd3fd5f40dc0644cf67b09b8d07fa53c93'
# Logical HUD coordinates x=8:156, y=16:40, at 2x render scale.
# Pre images only: composite masks are far below the HUD; no pre dimming.
ROI=(16,32,312,80)

def context_key(a):
    x0,y0,x1,y1=ROI
    return b.sha(a[y0:y1,x0:x1].tobytes())

def build_folds(groups,keys,y,n_groups=15,rows_per_group=40,k=5):
    b.require(len(groups)==len(keys)==len(y) and n_groups%k==0,'fold input')
    by=defaultdict(list); owners={}
    for i,(g,key) in enumerate(zip(groups,keys)):
        by[g].append(i)
        for h in key: b.require(owners.setdefault(h,g)==g,'RGB endpoint crosses HUD groups')
    b.require(len(by)==n_groups,'HUD grouping count mismatch')
    for ids in by.values():
        b.require(len(ids)==rows_per_group and Counter(y[ids])=={0:rows_per_group//2,1:rows_per_group//2},'HUD group count/balance')
        if rows_per_group==40: b.require(len({keys[i] for i in ids})==19,'HUD group observation count')
    ordered=sorted(by,key=lambda g:b.sha(f'{PROTOCOL}:{g}'.encode()))
    assignment={g:i%k for i,g in enumerate(ordered)}
    fold=np.array([assignment[g] for g in groups],dtype=int)
    b.require(Counter(fold)=={i:len(y)//k for i in range(k)},'fold count')
    return fold

def raw_prob(s,kind):
    s=np.asarray(s,dtype=np.float64)
    b.require(np.isfinite(s).all(),'nonfinite score')
    if kind=='probability_uncalibrated':
        b.require(np.all((s>=0)&(s<=1)),'invalid probability')
        return s
    b.require(kind=='decision_margin','unknown score type')
    return expit(s) # heuristic, not native SVM probability

def log_score(s,kind):
    p=raw_prob(s,kind)
    return np.asarray(s,dtype=np.float64) if kind=='decision_margin' else logit(np.clip(p,EPS,1-EPS))

def nll(y,p):
    p=np.clip(p,EPS,1-EPS)
    return float(-np.mean(xlogy(y,p)+xlogy(1-y,1-p)))

def fit_calibrator(method,s,y,kind):
    z=log_score(s,kind)
    if method=='raw': return lambda a:raw_prob(a,kind),{}
    if method=='platt':
        m=LogisticRegression(C=1.,solver='lbfgs',max_iter=2000,random_state=b.SEED).fit(z[:,None],y)
        b.require(m.n_iter_[0]<2000,'Platt did not converge')
        coef,inter=float(m.coef_[0,0]),float(m.intercept_[0])
        return lambda a:expit(coef*log_score(a,kind)+inter),{'coefficient':coef,'intercept':inter}
    if method=='temperature':
        opt=minimize_scalar(lambda t:nll(y,expit(z/np.exp(t))),bounds=(math.log(.05),math.log(100.)),method='bounded',options={'xatol':1e-9})
        b.require(opt.success and np.isfinite(opt.fun),'temperature optimization failed')
        t=float(np.exp(opt.x)); return lambda a:expit(log_score(a,kind)/t),{'temperature':t,'bounds':[.05,100.]}
    b.require(method=='isotonic','unknown method')
    m=IsotonicRegression(out_of_bounds='clip',increasing=True).fit(z,y)
    return lambda a:m.predict(log_score(a,kind)),{'x':m.X_thresholds_.tolist(),'y':m.y_thresholds_.tolist()}

def crossfit(s,y,fold,keys,method,kind):
    b.require(len(s)==len(y)==len(fold)==len(keys),'crossfit count')
    result=np.full(len(y),np.nan); params=[]
    for f in sorted(set(fold)):
        tr=fold!=f; va=~tr
        b.require(set(np.asarray(keys,dtype=object)[tr,0]).isdisjoint(set(np.asarray(keys,dtype=object)[va,0])),'pre RGB fold overlap')
        fn,param=fit_calibrator(method,s[tr],y[tr],kind)
        # predict once per ordered RGB pair, preserving all labels and samples
        indices=np.flatnonzero(va); first={}; inverse=[]
        for i in indices:
            key=keys[i]
            if key not in first: first[key]=i
            b.require(s[i]==s[first[key]],'same RGB has different base scores')
        order=sorted(first); idx={key:j for j,key in enumerate(order)}
        inverse=[idx[keys[i]] for i in indices]
        result[indices]=np.asarray(fn(s[[first[key] for key in order]]))[inverse]
        params.append({'fold':int(f),'fit_count':int(tr.sum()),'eval_count':int(va.sum()),**param})
    b.require(np.isfinite(result).all() and np.all((result>=0)&(result<=1)),'invalid OOF probabilities')
    return result,params

def risk_curve(y,p):
    # Confidence ties accepted atomically. Right step integral across attainable coverages.
    pred=(p>.5).astype(int); conf=np.maximum(p,1-p); err=(pred!=y).astype(int)
    order=np.argsort(-conf,kind='stable'); c=conf[order]; e=err[order]
    ends=np.r_[np.flatnonzero(c[1:]!=c[:-1])+1,len(y)]
    coverage=ends/len(y); risk=np.cumsum(e)[ends-1]/ends
    aurc=float(np.sum(np.diff(np.r_[0.,coverage])*risk))
    return aurc,[{'threshold':float(c[j-1]),'accepted':int(j),'coverage':float(v),'risk':float(r)} for j,v,r in zip(ends,coverage,risk)]

def metrics(y,p):
    pred=(p>.5).astype(int); ent=-(xlogy(p,p)+xlogy(1-p,1-p))/np.log(2)
    # fixed equal-width probability bins, includes p=1 in final bin
    bins=np.minimum((p*10).astype(int),9); ece=0.; rel=[]
    for i in range(10):
        sel=bins==i; n=int(sel.sum())
        if n:
            mp=float(p[sel].mean()); my=float(y[sel].mean()); ece+=n/len(y)*abs(mp-my)
            rel.append({'bin':i,'count':n,'mean_probability':mp,'positive_fraction':my})
    aurc,curve=risk_curve(y,p)
    return {'accuracy':float(accuracy_score(y,pred)),'auroc':float(roc_auc_score(y,p)), 'brier':float(np.mean((p-y)**2)), 'nll':nll(y,p),'ece10':float(ece),'entropy_bits':float(ent.mean()),'aurc_tie_block':aurc,'confusion_matrix':confusion_matrix(y,pred,labels=[0,1]).tolist()},rel,curve

def audit_source_brier(y,s,expected):
    """Reproduce legacy Brier arithmetic without changing any saved score.

    Historical classifiers may emit float32 probabilities. JSON float() retains
    the exact value but reading as float64 changes the Brier reduction precision.
    Only try the float32 library calculation when all scores round-trip exactly.
    Keep the original absolute tolerance for matching a reproduced metric.
    """
    s=np.asarray(s,dtype=np.float64)
    b.require(type(expected) in (int,float) and np.isfinite(expected) and 0<=expected<=1,'invalid source Brier')
    direct=float(np.mean((s-y)**2))
    native64=float(brier_score_loss(y,s))
    s32=s.astype(np.float32)
    lossless=bool(np.array_equal(s,s32.astype(np.float64)))
    native32=float(brier_score_loss(y,s32)) if lossless else None
    candidates={'numpy_float64':direct,'sklearn_float64':native64}
    if lossless: candidates['sklearn_float32_lossless']=native32
    matches=[name for name,value in candidates.items() if abs(value-expected)<1e-10]
    info={'reported_brier':float(expected),'numpy_float64':direct,'sklearn_float64':native64,'sklearn_float32_lossless':native32,'float32_roundtrip_exact':lossless,'abs_delta_float64':abs(direct-expected),'matched_arithmetic':matches[0] if matches else None,'match_tolerance':1e-10}
    b.require(bool(matches),'source Brier mismatch: '+json.dumps(info,sort_keys=True))
    return info

def load_scores(path,ids,keys,y,metric,audit=None):
    rows=b.read_rows(path); lookup={}
    for r in rows:
        b.require(set(r)=={'sample_id','prediction','score'} and r['sample_id'] not in lookup and type(r['prediction']) is int and r['prediction'] in (0,1) and type(r['score']) in (float,int),'bad prediction row')
        lookup[r['sample_id']]=r
    b.require(set(lookup)==set(ids),'prediction IDs mismatch')
    s=np.array([lookup[i]['score'] for i in ids],dtype=float); pred=np.array([lookup[i]['prediction'] for i in ids]); seen={}
    raw_prob(s,metric['score_type'])
    for key,v,p in zip(keys,s,pred): b.require(seen.setdefault(key,(v,p))==(v,p),'identical score/prediction mismatch')
    b.require(abs(accuracy_score(y,pred)-metric['accuracy'])<1e-10 and abs(roc_auc_score(y,s)-metric['auroc'])<1e-10 and confusion_matrix(y,pred,labels=[0,1]).tolist()==metric['confusion_matrix'],'source metrics mismatch')
    if metric['score_type']=='probability_uncalibrated':
        try: info=audit_source_brier(y,s,metric['brier_uncalibrated'])
        except ValueError as exc: raise ValueError(f'{path}: {exc}') from exc
        if audit is not None: audit.update(info)
    return s

def run(root,out):
    raw=root/b.RUN; split=root/('split_'+b.RUN)
    b.require((raw/'COMPLETE').read_text().strip()==b.SCHEMA and (split/'COMPLETE').read_text().strip()==b.SCHEMA,'incomplete dataset')
    records,hashes=b.load_split(raw,split,'calibration',600)
    ids=[]; keys=[]; groups=[]; y=[]
    for sid,paths,label in records:
        a,z=(b.read_rgb(p) for p in paths); ids.append(sid); y.append(label); groups.append(context_key(a)); keys.append((b.sha(a.tobytes()),b.sha(z.tobytes())))
    y=np.array(y,dtype=int); fold=build_folds(groups,keys,y)
    endpoint=b.sha('\n'.join(sorted({h for key in keys for h in key})).encode())
    b.require(hashes==EXPECTED_CAL and endpoint==EXPECTED_ENDPOINT,'accepted calibration fingerprints changed')
    paths=(root/'baseline_runs'/CLASSIC,root/'deep_runs'/DEEP)
    out.mkdir(parents=True,exist_ok=False)
    report={'protocol':PROTOCOL,'dataset':b.RUN,'test_accessed':False,'private_accessed':False,'grouping':'pre-frame HP HUD RGB digest; fixture-derived proxy validated by 15 x 40, 19 observations per group and no cross-group RGB endpoints','roi':ROI,'folds':5,'fit_per_fold':480,'eval_per_fold':120,'calibration_manifest_sha256':hashes,'calibration_endpoint_sha256':endpoint,'source_reports':{},'source_brier_audit':{},'source_brier_audit_version':'lossless-float32-reproduction-v1','results':[],'script_sha256':b.sha(Path(__file__).read_bytes()),'versions':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'sklearn':sklearn.__version__},'decision_rule':'positive iff p > 0.5; ties negative','ece_definition':'10 equal-width positive probability bins','nll_clip':EPS,'aurc_definition':'right-step integral over attainable tie-block coverages','margin_raw_definition':'sigmoid of SVM margin, heuristic only','note':'development OOF only; calibration set previously used for model comparison; no independent generalization claim'}
    curves={}; reliability={}; parameters={}
    for source,names,expected in zip(paths,NAMES,('sf-p5-001-dev-v2','sf-p5-002-dev-v1')):
        r=json.loads((source/'report.json').read_text(encoding='utf-8'))
        b.require((source/'COMPLETE').read_text().strip()==expected and r['protocol']==expected and r['dataset']==b.RUN and r['test_accessed'] is False and r['train_count']==1800 and r['calibration_count']==600 and set(r['models'])==set(names),'source protocol mismatch')
        b.require(r['source_manifest_sha256']['calibration']==hashes and r['rgb_endpoint_set_sha256']['calibration']==endpoint,'frozen calibration fingerprint mismatch')
        report['source_reports'][source.name]={'sha256':b.sha((source/'report.json').read_bytes()),'prediction_sha256':{}}
        for name in names:
            path=source/f'{name}_calibration_predictions.jsonl'; metric=r['models'][name]; kind=metric['score_type']; audit={}; s=load_scores(path,ids,keys,y,metric,audit)
            if audit:
                report['source_brier_audit'][name]=audit
                print('SF_CAL_SOURCE_BRIER '+name+' '+json.dumps(audit,sort_keys=True),flush=True)
            report['source_reports'][source.name]['prediction_sha256'][name]=b.sha(path.read_bytes())
            for method in METHODS:
                p,params=crossfit(s,y,fold,keys,method,kind); m,rel,curve=metrics(y,p); tag=f'{name}__{method}'
                row={'model':name,'method':method,'input_score_type':kind,'status':'exploratory_unconverged_source' if name=='hog_svm' else 'development',**m}; report['results'].append(row); curves[tag]=curve; reliability[tag]=rel; parameters[tag]=params
                (out/f'{tag}_oof.jsonl').write_text(''.join(json.dumps({'sample_id':i,'fold':int(f),'probability':float(v)})+'\n' for i,f,v in zip(ids,fold,p)),encoding='utf-8')
                print('SF_CAL_DEV '+tag+' '+json.dumps(m,sort_keys=True),flush=True)
    (out/'folds.jsonl').write_text(''.join(json.dumps({'sample_id':i,'group_digest':g,'fold':int(f)})+'\n' for i,g,f in zip(ids,groups,fold)),encoding='utf-8')
    for name,obj in [('report',report),('risk_coverage',curves),('reliability',reliability),('fold_parameters',parameters)]: (out/f'{name}.json').write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    with (out/'metrics.csv').open('w',encoding='utf-8',newline='') as handle:
        fields=[k for k in report['results'][0] if k!='confusion_matrix']; w=csv.DictWriter(handle,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(report['results'])
    (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser(); p.add_argument('--research-root',type=Path,default=Path('data/research')); a=p.parse_args()
    out=a.research_root/'calibration_runs'/('dev_'+uuid.uuid4().hex); r=run(a.research_root,out)
    print(f'SF_CALIBRATION: PASS models=11 methods=4 rows={len(r["results"])} groups=15 folds=5 samples=600 test_accessed=false private_accessed=false path={out.resolve()}')
if __name__=='__main__': main()
