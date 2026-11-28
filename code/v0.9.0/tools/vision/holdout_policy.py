"""Frozen v0.5.6 structured policy on new RGB only; stress is offline, not live.
No private truth, audit metadata or new labels are read here. Fit value tables
on the accepted 120-row development set only. Never open historical test.
"""
from __future__ import annotations
import argparse,json,uuid
from pathlib import Path
from collections import Counter
import numpy as np
import active_policy as a
import structured_policy as s

SCHEMA='sf-active-holdout-1'
PROTOCOL='sf-p5-005d-frozen-v1'
NAMES=('pre','post','inspect_bag','refresh_shop')
SCENARIOS=('original','near_replay','stale_initial_header','bag_header_occluded','combined_header_fault')
POLICIES=('forced','reject','always_both','confidence_bag','confidence_shop','confidence_bag_then_shop','value_sequential','value_guarded','train_fixed_best')
# Same physical header ROI as frozen OCR (logical baseline 61).
ROI=(slice(96,132),slice(124,824))
ATLAS={'shop':'6053de72dab9a2f2229c5e558b3f6882f9f25e4d5ef9345725c1e0e6211c394f','bag':'915c24404f1787520dad08f2867649c341459f413e0d3a89d1f47463c3b4fb81','shop_check':'ce0a2d352ed49f27b0cb93fdf4cf43d161ecfcdc9498fac0d02b33b89081ea29','bag_check':'6e2cff2e6097d8314f96d05dc096fb089c8fc3905edd98645fc379e5f51786b9','shop_single':'fb6df3c2e1b70aa8e8034c1d5761aac980c509d87b834a73432c5aff990ef1f3','bag_single':'7b3bec409132c8c00edef353f4e35148301681f0e2f2c762e04f554f19b07068'}
SCRIPTS={'structured_policy':'ba11072d169bd982a484890e54c68d68da8f8fad7753c817825e7e950b1c3226','active_policy':'8788a8b537a6af9c7ac9b2d914420442aa07a5dbb781997fff90c9981ebe2e1c'}

def public_rows(run,n=240):
    a.req((run/'COMPLETE').read_text(encoding='utf-8').strip()==SCHEMA,'not complete holdout')
    base=(run/'public').resolve(); manifest=base/'observations.jsonl'; result=[]; seen=set()
    for row in a.rows(manifest):
        a.req(set(row)=={'sample_id','action','frames','queries'} and row['action']==a.ACTION and set(row['queries'])==set(NAMES[2:]),'public schema')
        sid=row['sample_id']; a.req(isinstance(sid,str) and len(sid)==32 and all(c in '0123456789abcdef' for c in sid) and sid not in seen,'sample ID')
        rel=[f'frames/{sid}/{name}.png' for name in NAMES]
        a.req(row['frames']==rel[:2] and [row['queries'][k] for k in NAMES[2:]]==rel[2:],'frame path')
        paths=tuple(base/p for p in rel)
        a.req(all(p.resolve().is_relative_to(base/'frames') and p.is_file() and not p.is_symlink() for p in paths),'unsafe path')
        seen.add(sid); result.append((sid,paths))
    a.req(len(result)==n and [sid for sid,_ in result]==sorted(seen),'public count/order')
    return result,a.sha(manifest.read_bytes())

def perturb(im,pre,i,scenario):
    a.req(scenario in SCENARIOS and i in range(4),'bad perturbation')
    if i==0 or scenario=='original': return im
    if scenario=='near_replay' and i in (1,2,3):
        # Change one pixel outside every OCR ROI, ONLY for exact RGB replays.
        # This is observable equality, not a private regime/label condition.
        if np.array_equal(im,pre):
            out=im.copy(); out[0,0,0]^=np.uint8(1); return out
    if (scenario=='stale_initial_header' and i==1) or (scenario=='combined_header_fault' and i in (1,3)):
        out=im.copy(); out[ROI]=pre[ROI]; return out
    if scenario in ('bag_header_occluded','combined_header_fault') and i==2:
        out=im.copy(); out[ROI]=[29,41,53]; return out
    return im

class SampleReader:
    """One sample only, raw and transformed cache. No unselected read in execute."""
    def __init__(self,paths,reader=a.rgb): self.paths=paths; self.reader=reader; self.raw={}; self.changed={}; self.scenario='original'
    def source(self,i):
        if i not in self.raw: self.raw[i]=self.reader(self.paths[i])
        return self.raw[i]
    def __call__(self,path):
        i=self.paths.index(path); key=(self.scenario,i)
        if key not in self.changed: self.changed[key]=perturb(self.source(i),self.source(0),i,self.scenario)
        return self.changed[key]

def freeze(root):
    scripts={m:a.sha(Path(mod.__file__).read_bytes()) for m,mod in [('structured_policy',s),('active_policy',a)]}
    a.req(scripts==SCRIPTS,'frozen source changed (do not normalize or bypass)')
    atlas=root/'gold_atlas_v056_hotfix01'; a.req((atlas/'COMPLETE').read_text(encoding='utf-8').strip()=='sf-gold-atlas-2','atlas incomplete')
    actual={k:a.sha((atlas/(k+'.png')).read_bytes()) for k in ATLAS}; a.req(actual==ATLAS,'frozen atlas changed')
    ocr={p:s.PanelOCR(a.rgb(atlas/(p+'.png')),a.rgb(atlas/(p+'_single.png'))) for p in ('shop','bag')}
    for p in ocr: ocr[p].check(a.rgb(atlas/(p+'_check.png')))
    train,prov=a.load(root/a.RUN,root/('supervision_'+a.RUN+'.json'))
    a.req(prov['public_manifest_sha256']==s.EXPECTED_PUBLIC and prov['supervision_sha256']==s.EXPECTED_SUP,'frozen development input changed')
    train_hashes=set()
    def training_reader(p):
        im=a.rgb(p); train_hashes.add(a.sha(im.tobytes())); return im
    factory=lambda:s.GoldEvidence(ocr)
    tr=s.revealed_training(train,factory(),training_reader); oof=[(y,p,st) for _,y,p,st in tr]
    values=[]; serialized=[]
    for ci,cost in enumerate(a.COSTS):
        vals={'value_sequential':a.ValuePolicy(oof,cost,True),'value_guarded':s.GuardedValue(tr,cost)}
        fixed,means=s.fixed_choice(tr,cost); values.append((vals,fixed))
        serialized.append(dict(cost_id=ci,fixed=fixed,train_fixed_costs=means,values={k:{stage:[dict(replay=list(key[0]),bin=key[1],costs=v.tolist()) for key,v in table.items()] for stage,table in obj.tables.items()} for k,obj in vals.items()}))
    return factory,values,serialized,dict(**prov,atlas_sha256=actual,source_sha256=scripts,train_samples=len(train),train_groups=6),train_hashes

def predict(data,out,factory,values,serialized,provenance,train_hashes,reader=a.rgb):
    out.mkdir(parents=True,exist_ok=False)
    (out/'frozen_values.json').write_text(json.dumps(serialized,indent=2)+'\n',encoding='utf-8')
    model=factory(); n=0; same={}; final_same={}; raw_hashes=set()
    with (out/'predictions.jsonl').open('x',encoding='utf-8') as f:
        for j,(sid,paths) in enumerate(data):
            rd=SampleReader(paths,reader)
            for scenario in SCENARIOS:
                rd.scenario=scenario
                for ci,cost in enumerate(a.COSTS):
                    vals,fixed=values[ci]
                    for policy in POLICIES:
                        actual='value_sequential' if policy=='value_guarded' else fixed if policy=='train_fixed_best' else policy
                        r=a.execute(paths,model,actual,cost,vals.get(policy),reader=rd)
                        a.req(r['reads']==[0,1]+[2 if q=='bag' else 3 for q in r['queries']],'unselected read')
                        key=(ci,policy,r['initial_key']); initial=(r['initial_p'],r['queries'][0] if r['queries'] else None)
                        a.req(same.setdefault(key,initial)==initial,'inconsistent initial decision')
                        fk=(ci,policy,tuple(r['queries']),r['final_key']); final=(r['p'],r['action'])
                        a.req(final_same.setdefault(fk,final)==final,'inconsistent final decision')
                        row=dict(sample_id=sid,scenario=scenario,cost_id=ci,policy=policy,executed_policy=actual,evidence=model.last,**r)
                        f.write(json.dumps(row,allow_nan=False)+'\n'); n+=1
            # Diagnostic source fingerprint: only after decisions for this sample.
            raw_hashes.update(a.sha(rd.source(i).tobytes()) for i in range(4))
            if (j+1)%20==0: print(f'SF_HOLDOUT_PREDICT samples={j+1}/{len(data)}',flush=True)
    a.req(not(raw_hashes & train_hashes),'exact RGB overlap with development set')
    report=dict(protocol=PROTOCOL,samples=len(data),rows=n,policies=list(POLICIES),scenarios=list(SCENARIOS),costs=a.COSTS,provenance=provenance,train_endpoint_overlap=0,holdout_endpoint_set_sha256=a.sha("\n".join(sorted(raw_hashes)).encode()),holdout_label_accessed=False,historical_test_accessed=False,predictions_sha256=a.sha((out/'predictions.jsonl').read_bytes()),values_sha256=a.sha((out/'frozen_values.json').read_bytes()),note='Frozen development fit; new contexts, same action and fixed order. Stress variants are offline deterministic image transformations, not additional independent trials. Query costs assumed. No label reads by predictor.')
    (out/'prediction_report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8'); (out/'PREDICTIONS_FROZEN').write_text(PROTOCOL+'\n',encoding='utf-8');return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args()
    factory,vals,tables,prov,hashes=freeze(args.research_root)
    data,h=public_rows(args.run); prov.update(holdout_run=args.run.name,holdout_public_sha256=h,predictor_sha256=a.sha(Path(__file__).read_bytes()))
    out=args.research_root/'holdout_runs'/('eval_'+uuid.uuid4().hex)
    r=predict(data,out,factory,vals,tables,prov,hashes)
    print(f'SF_HOLDOUT_PREDICTIONS: PASS samples={r["samples"]} rows={r["rows"]} holdout_label_accessed=false path={out}')
