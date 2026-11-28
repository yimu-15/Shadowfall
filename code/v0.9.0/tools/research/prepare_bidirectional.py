"""Evaluator-side symmetric matched-pair image interventions, not new gameplay.
Private pair information is used to construct BOTH directions, not to predict.
All 5 variants of every raw trial retained, including no-effect substitutions.
"""
from __future__ import annotations
import argparse,json,uuid,sys,re
from collections import defaultdict
from pathlib import Path
from PIL import Image
import numpy as np
import validate_active_bidirectional as audit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
import bidirectional_policy as b
import active_policy as a
import holdout_policy as h
import freshness_policy as f

OLD_HOLDOUT=f.RUN
OLD_MANIFEST=f.MANIFEST
OLD_ENDPOINTS='a5acbccbe5cdffc75046adce9a006c6e8f579e7e5e4cfdb8a059cb81dec1209d'

def transform(own,donor,i,scenario):
    a.req(scenario in b.SCENARIOS and i in range(4),'bad intervention')
    if i==0 or scenario=='original':return own
    if scenario=='full_post_swap':return donor
    z=own.copy()
    if scenario in ('header_swap','joint_swap'):z[h.ROI]=donor[h.ROI]
    if i==1 and scenario in ('receipt_swap','joint_swap'):z[f.FOOTER]=donor[f.FOOTER]
    return z

def pairs(truth):
    groups=defaultdict(list)
    for t in truth:groups[t['pair_id']].append(t)
    for ts in groups.values():
        a.req(len(ts)==2 and {t['truth']['true_outcome'] for t in ts}=={True,False} and ts[0]['context']==ts[1]['context'] and ts[0]['regime']==ts[1]['regime'],'bad symmetric pair')
    return groups

def write_rows(p,rows):
    with p.open('x',encoding='utf-8') as stream:
        for r in rows:stream.write(json.dumps(r,allow_nan=False)+'\n')

def materialize(raw,out,ar,truth,paths):
    out.mkdir(parents=True,exist_ok=False);(out/'public/frames').mkdir(parents=True);(out/'private').mkdir()
    public=[];private=[]
    for j,ts in enumerate(pairs(truth).values()):
        ids=[t['sample_id'] for t in ts]; imgs=[[a.rgb(p) for p in paths[sid]] for sid in ids]
        for k,t in enumerate(ts):
            for sc in b.SCENARIOS:
                sid=uuid.uuid4().hex;dest=out/'public/frames'/sid;dest.mkdir();digests=[];changes=[]
                for i,name in enumerate(b.NAMES):
                    z=transform(imgs[k][i],imgs[1-k][i],i,sc);destfile=dest/(name+'.png');Image.fromarray(z).save(destfile,compress_level=3)
                    digests.append(a.sha(z.tobytes()));changes.append(int(np.count_nonzero(np.any(z!=imgs[k][i],axis=2))))
                rel=[f'frames/{sid}/{name}.png' for name in b.NAMES]
                public.append(dict(sample_id=sid,action=a.ACTION,frames=rel[:2],queries=dict(zip(b.NAMES[2:],rel[2:]))))
                private.append(dict(sample_id=sid,source_id=ids[k],donor_id=ids[1-k],scenario=sc,rgb_sha256=digests,changed_pixels=changes))
        if (j+1)%20==0:print(f'SF_BIDIR_PREPARE pairs={j+1}/{len(truth)//2}',flush=True)
    public.sort(key=lambda r:r['sample_id']);private.sort(key=lambda r:r['sample_id'])
    write_rows(out/'public/observations.jsonl',public);write_rows(out/'private/mapping.jsonl',private)
    meta=dict(protocol=b.PROTOCOL,raw_run=raw.name,raw_audit=ar,rows=len(public),public_sha256=a.sha((out/'public/observations.jsonl').read_bytes()),mapping_sha256=a.sha((out/'private/mapping.jsonl').read_bytes()),generator_sha256=a.sha(Path(__file__).read_bytes()),note='Symmetric opposite-outcome paired substitution, intentionally constructed; same original pre, no latent state changed. Private pairing used by generator, not predictor. All cases retained.')
    (out/'private/meta.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8');(out/'COMPLETE').write_text(b.STRESS_SCHEMA+'\n',encoding='utf-8');return meta

def main(root,raw):
    a.req(re.fullmatch('active_bidirectional_[0-9a-f]{32}',raw.name) and raw.resolve().parent==root.resolve(),'wrong raw run')
    ar=audit.validate(raw);data,m=b.public_rows(raw,b.RAW_SCHEMA,240);truth=audit.rows(raw/'private/truth.jsonl')
    old,m0=h.public_rows(root/OLD_HOLDOUT);a.req(m0==OLD_MANIFEST,'old public manifest changed')
    old_hashes={a.sha(a.rgb(p).tobytes()) for _,ps in old for p in ps}
    a.req(a.sha('\n'.join(sorted(old_hashes)).encode())==OLD_ENDPOINTS,'old endpoint digest mismatch')
    new_hashes={e['rgb_sha256'] for t in truth for e in [*t['capture'],*[q['frame'] for q in t['queries'].values()]]}
    a.req(not new_hashes&old_hashes,'raw exact overlap with previous holdout')
    ar.update(previous_holdout_endpoint_overlap=0,previous_holdout_endpoint_sha256=OLD_ENDPOINTS)
    out=root/('bidir_stress_'+uuid.uuid4().hex);r=materialize(raw,out,ar,truth,dict(data))
    print(f'SF_BIDIR_DATA: PASS sources=240 pairs=120 scenarios=5 samples={r["rows"]} frames={r["rows"]*4} path={out}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('--research-root',type=Path,default=Path('data/research'));args=p.parse_args();main(args.research_root,args.raw)
