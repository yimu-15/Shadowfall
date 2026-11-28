"""SF-P5-001: development-only RGB baselines. Never read test/private/evaluator files."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import platform
import re
import time
import uuid
from pathlib import Path
from collections import Counter
import cv2
import joblib
import numpy as np
import PIL
from PIL import Image
import sklearn
import skimage
from skimage.metrics import structural_similarity
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score, brier_score_loss, confusion_matrix

SEED=20261124
ACTION={'type':'buy','payload':{'shop_row':0}}
RUN='dataset_formal_212e52c63b01c15b2da87f657be6dd6b'
ID=re.compile(r'[0-9a-f]{32}')
SCHEMA='sf-dataset-1'
HOG=cv2.HOGDescriptor((128,72),(16,16),(8,8),(8,8),9)

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(data): return hashlib.sha256(data).hexdigest()

def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def load_split(raw, split_root, name, expected):
    require(name in ('train','calibration'),'only development splits allowed')
    obs_path=split_root/'public'/f'{name}.jsonl'; label_path=split_root/'supervision'/f'{name}.jsonl'
    obs,labels=read_rows(obs_path),read_rows(label_path)
    require(len(obs)==len(labels)==expected,'unexpected split count')
    y={}
    for row in labels:
        require(set(row)=={'sample_id','label'} and isinstance(row['sample_id'],str) and ID.fullmatch(row['sample_id']) and type(row['label']) is int and row['label'] in (0,1),'bad supervision schema')
        require(row['sample_id'] not in y,'duplicate label'); y[row['sample_id']]=row['label']
    require(Counter(y.values())=={0:expected//2,1:expected//2},'label balance')
    result=[]; seen=set(); public=(raw/'public').resolve()
    for row in obs:
        require(set(row)=={'sample_id','action','frames'} and row['action']==ACTION,'bad public schema')
        sid=row['sample_id']; require(isinstance(sid,str) and ID.fullmatch(sid) and sid not in seen and sid in y,'bad observation ID')
        paths=[f'frames/{sid}/pre.png',f'frames/{sid}/post.png']; require(row['frames']==paths,'unexpected frame path')
        paths=[(public/p).resolve() for p in paths]
        require(all(p.is_relative_to(public/'frames') and p.is_file() for p in paths),'invalid frame path')
        seen.add(sid); result.append((sid,paths,y[sid]))
    require(seen==set(y),'observation/label join mismatch')
    return result, {'public':sha(obs_path.read_bytes()),'supervision':sha(label_path.read_bytes())}

def read_rgb(path):
    with Image.open(path) as im:
        require(im.format=='PNG' and im.size==(960,540),'unexpected image format/size')
        return np.asarray(im.convert('RGB'),dtype=np.uint8)

def features(a,b):
    """Pure deterministic RGB pair -> features; no metadata."""
    require(a.shape==b.shape==(540,960,3) and a.dtype==b.dtype==np.uint8,'RGB shape/type')
    # Low-res signed and absolute color differences + scalar full-res change statistics.
    d=b.astype(np.float32)-a.astype(np.float32); absd=np.abs(d)
    tiny=cv2.resize(d,(32,18),interpolation=cv2.INTER_AREA)/255.
    pixel=np.r_[tiny.ravel(),np.abs(tiny).ravel(),absd.mean()/255.,np.mean(np.any(d!=0,axis=2))]
    # SSIM on deterministic 240x135 grayscale and 4x4 tiled local structure.
    g=[cv2.resize(cv2.cvtColor(x,cv2.COLOR_RGB2GRAY),(240,135),interpolation=cv2.INTER_AREA) for x in (a,b)]
    ssim, smap=structural_similarity(*g,data_range=255,full=True)
    structure=np.r_[ssim,cv2.resize(smap,(4,4),interpolation=cv2.INTER_AREA).ravel()]
    def hist(x):
        return np.concatenate([np.bincount(x[:,:,k].ravel()//16,minlength=16)/float(x.shape[0]*x.shape[1]) for k in range(3)])
    ha,hb=hist(a),hist(b); histogram=np.r_[ha,hb,hb-ha,np.abs(hb-ha)]
    def hog(x): return HOG.compute(cv2.resize(cv2.cvtColor(x,cv2.COLOR_RGB2GRAY),(128,72),interpolation=cv2.INTER_AREA)).ravel()
    h0,h1=hog(a),hog(b); hog_pair=np.r_[h0,h1,h1-h0]
    # Compact fusion avoids a very high-dimensional RF.
    combined=np.r_[pixel[-2:],structure,histogram, np.mean(np.abs(h1-h0)),np.linalg.norm(h1-h0)]
    return {k:np.asarray(v,dtype=np.float32) for k,v in {'majority':[0.], 'pixel':pixel,'ssim':structure,'histogram':histogram,'hog':hog_pair,'fusion':combined}.items()}

def extract(records):
    ids=[]; y=[]; columns={}; endpoints=set(); times=[]; keys=[]; cache={}
    for sid,paths,label in records:
        start=time.perf_counter()
        a,b=(read_rgb(p) for p in paths)
        ha,hb=sha(a.tobytes()),sha(b.tobytes()); key=(ha,hb); endpoints.update(key)
        if key not in cache: cache[key]=features(a,b)
        for name,vec in cache[key].items(): columns.setdefault(name,[]).append(vec)
        ids.append(sid); y.append(label); keys.append(key); times.append((time.perf_counter()-start)*1000)
    return ids,np.asarray(y),{k:np.stack(v) for k,v in columns.items()},endpoints,keys,times

def models():
    def lr(): return make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=2000,random_state=SEED))
    return {'majority':('majority',DummyClassifier(strategy='most_frequent')),'pixel_lr':('pixel',lr()),'ssim_lr':('ssim',lr()),'histogram_lr':('histogram',lr()),'hog_svm':('hog',make_pipeline(StandardScaler(),LinearSVC(C=0.1,random_state=SEED,max_iter=10000,dual='auto'))),'fusion_lr':('fusion',lr()),'fusion_rf':('fusion',RandomForestClassifier(n_estimators=200,max_depth=12,min_samples_leaf=2,random_state=SEED,n_jobs=1))}

def unique_observations(x,keys):
    """Group by exact ordered RGB digest pair, never by label or sample ID.

    Fail closed if feature extraction disagrees within an observation group.
    Sort digest pairs for a stable inference order; restore original row order
    with inverse indices, retaining all samples and their original labels.
    """
    require(len(x)==len(keys) and len(keys)>0,'invalid observation batch')
    first={}
    for i,key in enumerate(keys):
        j=first.setdefault(key,i)
        require(np.array_equal(x[j],x[i]),'identical observation features disagree')
    ordered=sorted(first)
    index={key:i for i,key in enumerate(ordered)}
    unique=x[np.asarray([first[key] for key in ordered],dtype=np.intp)]
    inverse=np.asarray([index[key] for key in keys],dtype=np.intp)
    return unique,inverse

def evaluate(model,x,y,keys):
    require(len(x)==len(y),'feature/label count mismatch')
    unique,inverse=unique_observations(x,keys)
    start=time.perf_counter(); unique_pred=model.predict(unique)
    unique_prob=model.predict_proba(unique)[:,1] if hasattr(model,'predict_proba') else None
    unique_score=unique_prob if unique_prob is not None else model.decision_function(unique)
    batch_ms=(time.perf_counter()-start)*1000
    require(np.isfinite(unique_score).all(),'nonfinite scores')
    pred=np.asarray(unique_pred)[inverse]; score=np.asarray(unique_score)[inverse]
    prob=score if unique_prob is not None else None
    same={}
    for key,p,s in zip(keys,pred,score):
        prior=same.setdefault(key,(int(p),float(s)))
        require(prior==(int(p),float(s)),'identical observation predictions disagree')
    metrics={'accuracy':float(accuracy_score(y,pred)),'balanced_accuracy':float(balanced_accuracy_score(y,pred)),'f1_positive':float(f1_score(y,pred,zero_division=0)),'auroc':float(roc_auc_score(y,score)),'brier_uncalibrated':None if prob is None else float(brier_score_loss(y,prob)),'confusion_matrix':confusion_matrix(y,pred,labels=[0,1]).tolist(),'batch_predict_ms':batch_ms,'batch_predict_ms_per_sample':batch_ms/len(y),'batch_predict_ms_per_unique_observation':batch_ms/len(unique),'unique_observations':len(unique),'score_type':'probability_uncalibrated' if prob is not None else 'decision_margin'}
    return metrics,pred,score

def run(raw,split_root,out,counts=(1800,600)):
    require((raw/'COMPLETE').read_text().strip()==SCHEMA and (split_root/'COMPLETE').read_text().strip()==SCHEMA,'incomplete dataset')
    train,th=load_split(raw,split_root,'train',counts[0]); cal,ch=load_split(raw,split_root,'calibration',counts[1])
    require(not ({r[0] for r in train}&{r[0] for r in cal}),'cross split IDs')
    ti,ty,tx,te,tk,tt=extract(train); ci,cy,cx,ce,ck,ct=extract(cal)
    require(not te&ce,'cross split RGB endpoints')
    out.mkdir(parents=True,exist_ok=False)
    report={'protocol':'sf-p5-001-dev-v2','prediction_protocol':'one inference row per exact ordered RGB pair, scatter to all original rows; batch timing excludes grouping and feature extraction','seed':SEED,'script_sha256':sha(Path(__file__).read_bytes()),'rgb_endpoint_set_sha256':{'train':sha('\n'.join(sorted(te)).encode()),'calibration':sha('\n'.join(sorted(ce)).encode())},'dataset':raw.name,'source_manifest_sha256':{'train':th,'calibration':ch},'train_count':len(ty),'calibration_count':len(cy),'test_accessed':False,'exact_rgb_endpoint_overlap':0,'versions':{'python':platform.python_version(),'numpy':np.__version__,'opencv':cv2.__version__,'sklearn':sklearn.__version__,'skimage':skimage.__version__,'pillow':PIL.__version__},'feature_extract_ms':{'train_mean_cached_io':float(np.mean(tt)),'calibration_mean_cached_io':float(np.mean(ct))},'models':{}}
    for name,(feature,model) in models().items():
        print('SF_BASELINE_FIT '+name,flush=True)
        start=time.perf_counter(); model.fit(tx[feature],ty); fit_s=time.perf_counter()-start
        metrics,pred,score=evaluate(model,cx[feature],cy,ck); metrics['fit_seconds']=fit_s; metrics['feature_dimension']=tx[feature].shape[1]
        report['models'][name]=metrics
        joblib.dump({'model':model,'feature':feature,'protocol':report['protocol']},out/f'{name}.joblib')
        (out/f'{name}_calibration_predictions.jsonl').write_text(''.join(json.dumps({'sample_id':sid,'prediction':int(p),'score':float(s)})+'\n' for sid,p,s in zip(ci,pred,score)),encoding='utf-8')
        print('SF_BASELINE_DEV '+name+' '+json.dumps(metrics,sort_keys=True),flush=True)
    with (out/'metrics.csv').open('w',encoding='utf-8',newline='') as handle:
        fields=['model','accuracy','balanced_accuracy','f1_positive','auroc','brier_uncalibrated','fit_seconds','batch_predict_ms_per_sample','batch_predict_ms_per_unique_observation','unique_observations','feature_dimension','score_type']
        writer=csv.DictWriter(handle,fieldnames=fields); writer.writeheader()
        for name,metric in report['models'].items(): writer.writerow({'model':name,**{k:metric[k] for k in fields[1:]}})
    (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    (out/'COMPLETE').write_text(report['protocol']+'\n',encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser(); p.add_argument('--research-root',type=Path,default=Path('data/research')); p.add_argument('--out-root',type=Path,default=Path('data/research/baseline_runs')); args=p.parse_args()
    raw=args.research_root/RUN; split=args.research_root/('split_'+RUN); out=args.out_root/('dev_'+uuid.uuid4().hex)
    cv2.setNumThreads(1)
    report=run(raw,split,out)
    print(f'SF_BASELINE: PASS models={len(report["models"])} train={report["train_count"]} calibration={report["calibration_count"]} test_accessed=false path={out.resolve()}')

if __name__=='__main__': main()
