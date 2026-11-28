"""Controlled pilot: template OCR from rendered public RGB, no hidden data.
Old scripts/data immutable. Scores 0/.5/1 are evidence states, not calibrated probabilities.
"""
from __future__ import annotations
import argparse,csv,json,uuid
from collections import defaultdict
from pathlib import Path
import numpy as np
import cv2
import active_policy as a

MIXED=("1234","9876","9081","2468","1357","5602","1023","8765","4321","7098")
PRICE=10 # public price for buy row 0, from game Shop stock
PREFIX_IOU=.85
MAX_DISTANCE=.18
MIN_MARGIN=.025
EXTRA=('value_guarded','train_fixed_best')
POLICIES=a.POLICIES+EXTRA
FIXED=('reject','confidence_bag','confidence_shop','confidence_bag_then_shop')
EXPECTED_PUBLIC='f52408ac2121be581a154b6f3ecdce46a137217725afe5d06d309ffac840e698'
EXPECTED_SUP='60a038717ce98869fa7af3499cb7c3aec3fc9225ebe7225f752b0f310fa7d4c6'

def mask(rgb):
    r,g,b=rgb.astype(np.int16).transpose(2,0,1)
    return (r>=105)&(r-g>=15)&(g-b>=28)

def crop(im,baseline):
    a.req(im.shape==(540,960,3),'invalid atlas/frame dimensions')
    return mask(im[2*(baseline-13):2*(baseline+5),124:824])

def segments(m):
    cols=np.flatnonzero(m.any(axis=0)); out=[]
    if not len(cols): return out
    for run in np.split(cols,np.where(np.diff(cols)>1)[0]+1):
        z=m[:,run[0]:run[-1]+1]; rows=np.flatnonzero(z.any(axis=1))
        out.append(z[rows[0]:rows[-1]+1])
    return out

def normalized(z):
    return cv2.resize(z.astype(np.float32),(16,24),interpolation=cv2.INTER_AREA)

def iou(x,y):
    return float(np.count_nonzero(x&y)/max(1,np.count_nonzero(x|y)))

class PanelOCR:
    """Whole-string matching using isolated glyphs and measured advances.
    Touching glyphs are combined by binary union, not column segmentation.
    """
    BEAM=48
    def __init__(self,atlas,single):
        self.prefix=crop(single,15+22*10)
        nonempty=np.flatnonzero(self.prefix.any(axis=0)); a.req(len(nonempty)>0,'atlas prefix empty')
        self.cut=int(nonempty[-1])+1
        self.templates=[]; self.advances=[]
        for d in range(10):
            m=crop(single,15+22*d); rep=crop(atlas,15+22*d)
            for page in (m,rep):
                a.req(iou(page[:,:self.cut],self.prefix[:,:self.cut])>=PREFIX_IOU,'atlas prefix mismatch')
            z=m[:,self.cut:]; r=rep[:,self.cut:]
            last=np.flatnonzero(z.any(axis=0)); last_rep=np.flatnonzero(r.any(axis=0))
            a.req(len(last)>=2 and len(last_rep)>len(last),'missing isolated/repeated digit '+str(d))
            pitch=(int(last_rep[-1])-int(last[-1]))/3
            a.req(3<=pitch<=40,'unsupported character advance '+str(d))
            self.templates.append(z[:,:int(last[-1])+1].copy())
            self.advances.append(tuple(range(max(1,int(np.floor(pitch))-1),int(np.ceil(pitch))+2)))
        self.min_left=min(int(np.flatnonzero(z.any(axis=0))[0]) for z in self.templates)
        self.max_width=max(z.shape[1] for z in self.templates)
        for d in range(10):
            for page,text in ((single,str(d)),(atlas,str(d)*4)):
                result=self.decode_mask(crop(page,15+22*d))
                a.req(result['text']==text,f'atlas self-check {text}: {result}')
    def decode_mask(self,m):
        overlap=iou(m[:,:self.cut],self.prefix[:,:self.cut]); out=dict(text=None,prefix_iou=overlap,max_distance=None,min_margin=None,reason='prefix')
        if overlap<PREFIX_IOU: return out
        target=m[:,self.cut:]; cols=np.flatnonzero(target.any(axis=0)); out['reason']='glyph_count'
        if not len(cols): return out
        width=int(cols[-1])+1
        if width>5*max(max(v) for v in self.advances)+self.max_width+2: return out
        canvas_width=width+self.max_width+2
        target=np.pad(target[:,:width],((0,0),(0,canvas_width-width)))
        empty=np.zeros_like(target); beam=[('',0,empty)]; finals={}
        for depth in range(1,7):
            next_beam={}
            for text,shift,canvas in beam:
                for digit,z in enumerate(self.templates):
                    end=shift+z.shape[1]
                    if end>canvas_width: continue
                    new=canvas.copy(); new[:,shift:end]|=z
                    label=text+str(digit)
                    distance=1-iou(target,new)
                    finals[label]=min(distance,finals.get(label,1.0))
                    if depth==6: continue
                    for step in self.advances[digit]:
                        pos=shift+step
                        if pos+self.min_left>=width: continue
                        boundary=min(pos+self.min_left,canvas_width)
                        mismatches=int(np.count_nonzero(target[:,:boundary]^new[:,:boundary]))
                        key=(label,pos); old=next_beam.get(key)
                        if old is None or mismatches<old[0]: next_beam[key]=(mismatches,new)
            best=sorted(next_beam.items(),key=lambda kv:(kv[1][0],kv[0]))[:self.BEAM]
            beam=[(text,pos,v[1]) for (text,pos),v in best]
            if not beam: break
        if not finals: return out
        ranked=sorted(finals.items(),key=lambda kv:(kv[1],kv[0])); text,distance=ranked[0]
        margin=ranked[1][1]-distance if len(ranked)>1 else 1.0
        out.update(max_distance=float(distance),min_margin=float(margin),reason='distance_or_margin')
        if distance>MAX_DISTANCE or margin<MIN_MARGIN:return out
        out.update(text=text,reason='ok'); return out
    def decode(self,im): return self.decode_mask(crop(im,61))
    def check(self,atlas):
        for i,text in enumerate(MIXED):
            r=self.decode_mask(crop(atlas,15+22*i)); a.req(r["text"]==text,f"mixed digit check {text}: {r}")

class GoldEvidence:
    def __init__(self,ocr): self.ocr=ocr; self.cache={}; self.last=[]
    def decode(self,v,i,panel):
        key=(v.hashes[i],panel)
        if key not in self.cache: self.cache[key]=self.ocr[panel].decode(v.images[i])
        return self.cache[key]
    def prob(self,v):
        before=self.decode(v,0,'shop'); evidence=[]; votes=[]
        for i in sorted(v.images):
            if i==0: continue
            panel='bag' if i==2 else 'shop'
            e=dict(view=i,panel=panel,pre=before,observed=None,delta=None,vote=None,reason='exact_replay')
            if not v.replay(i):
                after=self.decode(v,i,panel); e['observed']=after; e['reason']='ocr_unresolved'
                if before['text'] is not None and after['text'] is not None:
                    delta=int(before['text'])-int(after['text']); e['delta']=delta; e['reason']='unexpected_delta'
                    if delta in (0,PRICE): e['vote']=int(delta==PRICE); votes.append(e['vote']); e['reason']='consistent_price_delta'
            evidence.append(e)
        self.last=evidence
        # Any disagreement among usable observed channels => abstain. Replay is
        # not a negative result. 0 and 1 are discrete evidence decisions, not certainty guarantees.
        return float(votes[0]) if votes and len(set(votes))==1 and not any(e["reason"]=="unexpected_delta" for e in evidence) else .5

def revealed_training(data,model,reader):
    rows=[]
    for r in data:
        v=a.full_views(r,reader); ps={}; st={}
        for name,indices in zip(a.VIEWS,((0,1),(0,1,2),(0,1,3),(0,1,2,3))):
            w=object.__new__(a.Revealed); w.images={i:v.images[i] for i in indices}; w.hashes={i:v.hashes[i] for i in indices}
            ps[name]=model.prob(w); st[name]=a.bin_state(ps[name],w.state())
        rows.append((r[2],r[1],ps,st))
    return rows

class GuardedValue:
    """Require support in >=3 training contexts and strict gain in every supported context.
    A heuristic robustness guard, not a calibrated confidence bound.
    """
    def __init__(self,rows,cost):
        b,s=cost
        bag=[(g,st['bag'],[a.loss(a.terminal(p['bag']),y),s+a.loss(a.terminal(p['both']),y)]) for g,y,p,st in rows]
        self.tables={'bag':self.table(bag)}
        initial=[]
        for g,y,p,st in rows:
            second=self.choose('bag',st['bag'],(0,1))==1
            bc=b+(s+a.loss(a.terminal(p['both']),y) if second else a.loss(a.terminal(p['bag']),y))
            initial.append((g,st['initial'],[a.loss(a.terminal(p['initial']),y),bc,s+a.loss(a.terminal(p['shop']),y)]))
        self.tables['initial']=self.table(initial)
    @staticmethod
    def table(entries):
        d=defaultdict(lambda:defaultdict(list))
        for g,k,v in entries:
            for key in (k,(k[0],None)): d[key][g].append(v)
        return {k:np.stack([np.mean(v,axis=0) for g,v in sorted(gs.items())]) for k,gs in d.items()}
    def choose(self,stage,key,allowed):
        d=self.tables[stage]; v=d.get(key)
        if v is None or len(v)<3: v=d.get((key[0],None))
        if v is None or len(v)<3:return 0
        eligible=[0]+[i for i in allowed if i and np.all(v[:,0]-v[:,i]>1e-9)]
        return min(eligible,key=lambda i:(v[:,i].mean(),i))

def fixed_choice(rows,cost):
    b,s=cost; risks={k:[] for k in FIXED}
    for _,y,p,_ in rows:
        stop=a.terminal(p['initial']); bag=a.terminal(p['bag']); shop=a.terminal(p['shop']); both=a.terminal(p['both'])
        risks['reject'].append(a.loss(stop,y))
        risks['confidence_bag'].append(a.loss(stop,y) if stop!=2 else b+a.loss(bag,y))
        risks['confidence_shop'].append(a.loss(stop,y) if stop!=2 else s+a.loss(shop,y))
        risks['confidence_bag_then_shop'].append(a.loss(stop,y) if stop!=2 else b+(s+a.loss(both,y) if bag==2 else a.loss(bag,y)))
    means={k:float(np.mean(v)) for k,v in risks.items()}; return min(FIXED,key=lambda k:means[k]),means

def run(data,out,prov,model_factory,reader=a.rgb):
    records=[]; tables=[]; view_rows=[]
    for g in sorted({r[2] for r in data}):
        train=[r for r in data if r[2]!=g]; held=[r for r in data if r[2]==g]
        tr=revealed_training(train,model_factory(),reader); model=model_factory(); oof=[(y,p,st) for _,y,p,st in tr]
        for ci,cost in enumerate(a.COSTS):
            values={p:a.ValuePolicy(oof,cost,p=='value_sequential') for p in ('value_one','value_sequential')}; values['value_guarded']=GuardedValue(tr,cost)
            fixed,means=fixed_choice(tr,cost)
            tables.append(dict(heldout_group=g,cost_id=ci,fixed=fixed,train_fixed_costs=means,values={k:{stage:[dict(replay=list(key[0]),bin=key[1],costs=v.tolist()) for key,v in t.items()] for stage,t in val.tables.items()} for k,val in values.items()}))
            for policy in POLICIES:
                same_initial={}; same_final={}; rng=(np.random.default_rng(a.SEED+g),{})
                actual='value_sequential' if policy=='value_guarded' else fixed if policy=='train_fixed_best' else policy
                for sid,y,group,paths in held:
                    r=a.execute(paths,model,actual,cost,values.get(policy),rng,reader)
                    a.req(r['reads']==[0,1]+[2 if q=='bag' else 3 for q in r['queries']],'unselected read')
                    ik=r.pop('initial_key'); fk=r.pop('final_key'); first=r['queries'][0] if r['queries'] else None
                    a.req(same_initial.setdefault(ik,(r['initial_p'],first))==(r['initial_p'],first),'initial inconsistency')
                    a.req(same_final.setdefault((tuple(r['queries']),fk),(r['p'],r['action']))==(r['p'],r['action']),'final inconsistency')
                    records.append(dict(sample_id=sid,label=y,group=group,cost_id=ci,policy=policy,executed_policy=actual,evidence=model.last,**r))
        # Separate diagnostics after all policy execution in this fold.
        model=model_factory()
        for r in held:
            v=a.full_views(r,reader)
            for name,indices in zip(a.VIEWS,((0,1),(0,1,2),(0,1,3),(0,1,2,3))):
                w=object.__new__(a.Revealed); w.images={i:v.images[i] for i in indices}; w.hashes={i:v.hashes[i] for i in indices}
                p=model.prob(w); view_rows.append(dict(sample_id=r[0],group=g,label=r[1],view=name,p=p,action=a.terminal(p),evidence=model.last))
        print(f'SF_STRUCTURED_FOLD {g} train={len(train)} heldout={len(held)}')
    metrics=[]; context=[]
    for ci,cost in enumerate(a.COSTS):
        for policy in POLICIES:
            rs=[r for r in records if r['cost_id']==ci and r['policy']==policy]; a.req(len(rs)==len(data),'incomplete')
            meta=dict(cost_id=ci,bag_cost=cost[0],shop_cost=cost[1],policy=policy)
            metrics.append(dict(**meta,**a.summarize(rs)))
            for g in sorted({r['group'] for r in rs}): context.append(dict(**meta,group=g,**a.summarize([r for r in rs if r['group']==g])))
    diagnostics={}
    for name in a.VIEWS:
        rs=[r for r in view_rows if r['view']==name]; accepted=[r for r in rs if r['action']!=2]
        diagnostics[name]=dict(samples=len(rs),accepted=len(accepted),fp=sum(r['action']==1 and r['label']==0 for r in rs),fn=sum(r['action']==0 and r['label']==1 for r in rs),rejected=len(rs)-len(accepted))
    out.mkdir(parents=True,exist_ok=False)
    for name,rs in [('metrics.csv',metrics),('primary_metrics.csv',[m for m in metrics if m['cost_id']==0]),('context_metrics.csv',context)]:
        with (out/name).open('w',newline='',encoding='utf-8') as f: w=csv.DictWriter(f,fieldnames=list(rs[0])); w.writeheader();w.writerows(rs)
    for name,rs in [('decisions.jsonl',records),('view_diagnostics.jsonl',view_rows)]:
        with (out/name).open('w',encoding='utf-8') as f:
            for row in rs: f.write(json.dumps(row)+'\n')
    (out/'value_tables.json').write_text(json.dumps(tables,indent=2)+'\n',encoding='utf-8')
    report=dict(protocol='sf-structured-pilot-v2',samples=len(data),groups=len({r[2] for r in data}),policies=list(POLICIES),costs=a.COSTS,results=metrics,view_diagnostics=diagnostics,provenance=prov,thresholds=dict(prefix_iou=PREFIX_IOU,max_distance=MAX_DISTANCE,min_margin=MIN_MARGIN,price=PRICE,decoder="whole_string_iou_beam",beam=PanelOCR.BEAM),private_accessed_by_policy=False,historical_test_accessed=False,note='Post-hoc development pilot. Discrete evidence scores, not calibrated probabilities. Exact replay heuristic; zero delta valid only for fresh readable header under controlled faults. Fixed order offline. All-view diagnostic reads all views separately; policy execution reads selected only. Guard is heuristic, not statistical guarantee. No independent generalization claim.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(report['protocol']+'\n',encoding='utf-8');return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args(); root=args.research_root
    data,prov=a.load(root/a.RUN,root/('supervision_'+a.RUN+'.json'))
    a.req(prov['public_manifest_sha256']==EXPECTED_PUBLIC and prov['supervision_sha256']==EXPECTED_SUP,'accepted pilot fingerprints changed')
    atlas=root/'gold_atlas_v056_hotfix01';a.req((atlas/'COMPLETE').read_text(encoding='utf-8').strip()=='sf-gold-atlas-2','atlas incomplete')
    ocr={panel:PanelOCR(a.rgb(atlas/(panel+'.png')),a.rgb(atlas/(panel+'_single.png'))) for panel in ('shop','bag')}
    for panel in ocr: ocr[panel].check(a.rgb(atlas/(panel+"_check.png")))
    prov['atlas_sha256']={panel:a.sha((atlas/(panel+'.png')).read_bytes()) for panel in ("shop","bag","shop_check","bag_check","shop_single","bag_single")};prov['script_sha256']=a.sha(Path(__file__).read_bytes());prov['active_policy_sha256']=a.sha(Path(a.__file__).read_bytes())
    print('SF_GOLD_ATLAS_CHECK: PASS panels=2 digits=10 mixed_headers=20 repeated_headers=20 isolated_headers=20')
    out=root/'structured_runs'/('dev_'+uuid.uuid4().hex);r=run(data,out,prov,lambda:GoldEvidence(ocr))
    print('SF_STRUCTURED_VIEWS '+json.dumps(r['view_diagnostics']))
    print(f'SF_STRUCTURED: PASS policies={len(POLICIES)} cost_settings={len(a.COSTS)} rows={len(r["results"])} groups={r["groups"]} samples={r["samples"]} historical_test_accessed=false path={out}')
