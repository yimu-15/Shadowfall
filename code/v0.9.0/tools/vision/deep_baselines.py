"""SF-P5-002: frozen RGB encoders, development only. No test or private access."""
from __future__ import annotations
import argparse
import csv
import gc
import hashlib
import json
import platform
import time
import uuid
import warnings
from pathlib import Path
from importlib.metadata import version
import joblib
import numpy as np
from PIL import Image, ImageOps
import torch
import torchvision as tv
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import baselines as b

PROTOCOL = 'sf-p5-002-dev-v1'
NAMES = ('resnet18','mobilenet_v3_small','dinov2_small','clip_b32')
DIM = dict(zip(NAMES,(512,576,384,768)))
HF = {
    'dinov2_small': ('facebook/dinov2-small','ed25f3a31f01632728cabb09d1542f84ab7b0056'),
    'clip_b32': ('openai/clip-vit-base-patch32','bf8895cff1da285aa497db31204d14464adcaa7c'),
}
EXPECTED_MANIFEST = {
    'train': {'public':'e746371a1d152db581f92aaef0ea3de9b081a95906127158da6c95c8c58a3e69','supervision':'f781c66e978c76ef191ecb9252cec130806b16c88f812eecda3ba2145fd8cefd'},
    'calibration': {'public':'ee732e1e239efa9bb49ba02510f91cfc58ed26b86e24abb1560616f650a8521e','supervision':'71002b36add3e0972ac4d69aaad587a5bfd07e012e375da7ff0eb15759896fde'},
}
EXPECTED_RGB = {'train':'6caf406a31bbd4f3fce979ff67f726330778c80f2a59aeaec47e915750d2e88a','calibration':'511cec16ff84dd87ba817d76a38274dd3fd5f40dc0644cf67b09b8d07fa53c93'}


def preprocess(rgb, name):
    b.require(rgb.shape == (540,960,3) and rgb.dtype == np.uint8,'bad RGB')
    # Preserve all UI content; no crop or random augmentation.
    im = ImageOps.contain(Image.fromarray(rgb), (224,224), Image.Resampling.BICUBIC)
    canvas = Image.new('RGB',(224,224),(0,0,0))
    canvas.paste(im,((224-im.width)//2,(224-im.height)//2))
    x = np.asarray(canvas,dtype=np.float32)/255.
    mean,std = ((.48145466,.4578275,.40821073),(.26862954,.26130258,.27577711)) if name=='clip_b32' else ((.485,.456,.406),(.229,.224,.225))
    x = (x-np.array(mean,np.float32))/np.array(std,np.float32)
    return torch.from_numpy(np.ascontiguousarray(x.transpose(2,0,1)))


def build_encoder(name, pretrained=True):
    if name=='resnet18':
        w=tv.models.ResNet18_Weights.IMAGENET1K_V1
        m=tv.models.resnet18(weights=w if pretrained else None); m.fc=torch.nn.Identity()
        source=w.url if pretrained else 'random-test-only'
    elif name=='mobilenet_v3_small':
        w=tv.models.MobileNet_V3_Small_Weights.IMAGENET1K_V1
        m=tv.models.mobilenet_v3_small(weights=w if pretrained else None); m.classifier=torch.nn.Identity()
        source=w.url if pretrained else 'random-test-only'
    else:
        b.require(name in HF and pretrained,'unsupported encoder')
        from transformers import Dinov2Model, CLIPVisionModel
        cls=Dinov2Model if name=='dinov2_small' else CLIPVisionModel
        repo,revision=HF[name]
        m,info=cls.from_pretrained(repo,revision=revision,use_safetensors=True,output_loading_info=True)
        b.require(not info.get('missing_keys') and not info.get('mismatched_keys') and not info.get('error_msgs'),'incomplete pretrained encoder: '+str(info))
        source=repo+'@'+revision
    m.eval().requires_grad_(False)
    return m,source


def state_hash(m):
    h=hashlib.sha256()
    for k,t in sorted(m.state_dict().items()):
        a=t.detach().cpu().contiguous().numpy()
        h.update(json.dumps([k,str(a.dtype),list(a.shape)],separators=(',',':')).encode()); h.update(b'\0'); h.update(a.tobytes())
    return h.hexdigest()


def encode_batch(m,name,x):
    if name=='dinov2_small': z=m(pixel_values=x).last_hidden_state[:,0]
    elif name=='clip_b32': z=m(pixel_values=x).pooler_output
    else: z=m(x)
    b.require(z.ndim==2 and z.shape==(len(x),DIM[name]),'unexpected encoder shape')
    b.require(bool(torch.isfinite(z).all()),'nonfinite embedding')
    return torch.nn.functional.normalize(z.float(),p=2,dim=1)


def inventory(records):
    ids=[]; keys=[]; labels=[]; paths={}
    for sid,pp,y in records:
        key=[]
        for p in pp:
            rgb=b.read_rgb(p); digest=b.sha(rgb.tobytes()); paths.setdefault(digest,p); key.append(digest)
        ids.append(sid); keys.append(tuple(key)); labels.append(y)
    return ids,np.asarray(labels),keys,paths


def endpoint_hash(paths): return b.sha('\n'.join(sorted(paths)).encode())


def embeddings(m,name,paths,device,batch):
    result={}; order=sorted(paths); t0=time.perf_counter()
    if device.type=='cuda': torch.cuda.reset_peak_memory_stats(device)
    with torch.inference_mode():
        for off in range(0,len(order),batch):
            kk=order[off:off+batch]; inputs=[]
            for k in kk:
                rgb=b.read_rgb(paths[k]); b.require(b.sha(rgb.tobytes())==k,'RGB changed after scan'); inputs.append(preprocess(rgb,name))
            z=encode_batch(m,name,torch.stack(inputs).to(device)).cpu().numpy()
            for k,v in zip(kk,z): result[k]=v.copy()
    if device.type=='cuda': torch.cuda.synchronize(device)
    ms=(time.perf_counter()-t0)*1000
    return result,{'unique_frames':len(order),'total_ms_including_io_preprocess':ms,'ms_per_unique_frame':ms/len(order),'peak_cuda_allocated_mib':torch.cuda.max_memory_allocated(device)/2**20 if device.type=='cuda' else None}


def pair_features(keys,emb):
    cache={}; rows=[]
    for key in keys:
        if key not in cache:
            a,z=(emb[k] for k in key); delta=z-a
            cache[key]=np.concatenate([a,z,delta,np.abs(delta)]).astype(np.float32)
        rows.append(cache[key])
    return np.stack(rows)


def run(raw,split,out,names=NAMES,device=torch.device('cpu'),batch=8,counts=(1800,600),builder=build_encoder,strict=True):
    b.require(names and len(set(names))==len(names) and all(n in NAMES for n in names),'invalid model list')
    b.require(1<=batch<=32,'invalid batch size')
    b.require((raw/'COMPLETE').read_text().strip()==b.SCHEMA and (split/'COMPLETE').read_text().strip()==b.SCHEMA,'incomplete dataset')
    train,th=b.load_split(raw,split,'train',counts[0]); cal,ch=b.load_split(raw,split,'calibration',counts[1])
    manifests={'train':th,'calibration':ch}
    if strict: b.require(manifests==EXPECTED_MANIFEST,'frozen manifest hash mismatch')
    ti,ty,tk,tp=inventory(train); ci,cy,ck,cp=inventory(cal)
    b.require(not set(ti)&set(ci),'cross split IDs'); b.require(not tp.keys()&cp.keys(),'cross split RGB endpoints')
    rgb={'train':endpoint_hash(tp),'calibration':endpoint_hash(cp)}
    if strict: b.require(rgb==EXPECTED_RGB,'frozen RGB endpoint hash mismatch')
    out.mkdir(parents=True,exist_ok=False)
    report={'protocol':PROTOCOL,'dataset':raw.name,'seed':b.SEED,'train_count':len(ty),'calibration_count':len(cy),'test_accessed':False,'exact_rgb_endpoint_overlap':0,'source_manifest_sha256':manifests,'rgb_endpoint_set_sha256':rgb,'script_sha256':b.sha(Path(__file__).read_bytes()),'loader_sha256':b.sha(Path(b.__file__).read_bytes()),'device':str(device),'device_name':torch.cuda.get_device_name(device) if device.type=='cuda' else platform.processor(),'batch_size':batch,'versions':{k:version(k) for k in ('torch','torchvision','numpy','scikit-learn','Pillow','joblib')},'python':platform.python_version(),'requested_models':list(names),'all_four_requested':set(names)==set(NAMES),'preprocessing':'224x224 black letterbox bicubic, model normalization, no crop','pair_representation':'concat L2 embeddings pre, post, signed delta, abs delta','models':{}}
    if any(n in HF for n in names): report['versions']['transformers']=version('transformers')
    for name in names:
        print('SF_DEEP_ENCODER '+name,flush=True)
        m,source=builder(name); m.eval().requires_grad_(False); digest=state_hash(m); m.to(device)
        tr,tm=embeddings(m,name,tp,device,batch); ca,cm=embeddings(m,name,cp,device,batch)
        x=pair_features(tk,tr); v=pair_features(ck,ca)
        del m,tr,ca; gc.collect()
        if device.type=='cuda': torch.cuda.empty_cache()
        model=make_pipeline(StandardScaler(),LogisticRegression(C=1.,solver='liblinear',max_iter=5000,random_state=b.SEED))
        start=time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always',ConvergenceWarning); model.fit(x,ty)
        fit=time.perf_counter()-start
        conv=[str(w.message) for w in caught if issubclass(w.category,ConvergenceWarning)]
        b.require(not conv,'LR failed to converge: '+name+' '+str(conv))
        metrics,pred,score=b.evaluate(model,v,cy,ck)
        metrics.update(feature_dimension=x.shape[1],fit_seconds=fit,encoder_source=source,encoder_state_sha256=digest,encoder_dimension=DIM[name],head_iterations=int(model[-1].n_iter_.max()),train_encoding=tm,calibration_encoding=cm)
        report['models'][name]=metrics
        joblib.dump({'model':model,'encoder':name,'encoder_source':source,'encoder_state_sha256':digest,'protocol':PROTOCOL},out/f'{name}.joblib')
        (out/f'{name}_calibration_predictions.jsonl').write_text(''.join(json.dumps({'sample_id':sid,'prediction':int(p),'score':float(s)})+'\n' for sid,p,s in zip(ci,pred,score)),encoding='utf-8')
        print('SF_DEEP_DEV '+name+' '+json.dumps(metrics,sort_keys=True),flush=True)
    fields=['model','accuracy','balanced_accuracy','f1_positive','auroc','brier_uncalibrated','feature_dimension','fit_seconds','batch_predict_ms_per_unique_observation','unique_observations','head_iterations']
    with (out/'metrics.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for name,m in report['models'].items(): w.writerow({'model':name,**{k:m[k] for k in fields[1:]}})
    (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8'); (out/'COMPLETE').write_text(PROTOCOL+'\n',encoding='utf-8')
    return report


def main():
    p=argparse.ArgumentParser(); p.add_argument('--research-root',type=Path,default=Path('data/research')); p.add_argument('--out-root',type=Path,default=Path('data/research/deep_runs')); p.add_argument('--device',choices=['cpu','cuda'],default='cuda'); p.add_argument('--batch-size',type=int,default=8); p.add_argument('--models',nargs='+',choices=NAMES,default=list(NAMES)); a=p.parse_args()
    b.require(a.device!='cuda' or torch.cuda.is_available(),'CUDA unavailable; verify PyTorch install or explicitly use --device cpu')
    torch.manual_seed(b.SEED); torch.set_num_threads(4); torch.backends.cudnn.benchmark=False
    device=torch.device(a.device); raw=a.research_root/b.RUN; split=a.research_root/('split_'+b.RUN); out=a.out_root/('dev_'+uuid.uuid4().hex)
    report=run(raw,split,out,tuple(a.models),device,a.batch_size)
    print(f'SF_DEEP: PASS models={len(report["models"])} train={report["train_count"]} calibration={report["calibration_count"]} test_accessed=false path={out.resolve()}')

if __name__=='__main__': main()
