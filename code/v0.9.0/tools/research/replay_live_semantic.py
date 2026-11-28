"""Engineering parity only. Reads public images and sealed predictions, never truth.
No new scientific estimate; per-session wall compute excludes file I/O and game rendering.
"""
import argparse,csv,gzip,json,uuid,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import frozen_semantic as f
import live_semantic as live

RUN='semantic_holdout_holdout_c796f2da0583e251c462681a8d1b7b31'
PRED='predict_b99a0c011aa24b7c9d081657cb30ac53'
PRED_SHA='6699b10460b9a2614272aff237c13bd2f265cd8300fff24577904c6a770be9a7'
MANIFEST_SHA='d53e41b6f94b93f461d6cc26d1f2346f50a6c224dc8374e6b8c2f2d934d97546'
MAIN=('constraint_vector','active_gate','uniform_p0.5',0)


def reference(pred):
    rp=pred/'prediction_report.json'
    if f.p.sha(rp)!=PRED_SHA or (pred/'COMPLETE').read_text().strip()!=f.PROTOCOL:raise ValueError('prediction report mismatch')
    d=f.read_json(rp)
    if d['freeze_sha256']!=live.FREEZE_SHA or d['source_run']!=RUN or d['public_manifest_sha256']!=MANIFEST_SHA:raise ValueError('reference provenance')
    for name,h in d['file_sha256'].items():
        if f.p.sha(pred/name)!=h:raise ValueError('reference file mismatch '+name)
    out={}
    with gzip.open(pred/'predictions.csv.gz','rt',encoding='utf-8',newline='') as fp:
        for z in csv.DictReader(fp):
            if (z['rep'],z['policy'],z['prior'],int(z['cost_id']))==MAIN:
                sid=z['sample_id']
                if sid in out:raise ValueError('duplicate reference')
                out[sid]=tuple(int(z[k]) for k in ('action','bag_queries','shop_queries','prebag_reads'))
    if len(out)!=4800:raise ValueError('reference count')
    ledger={}
    with (pred/'public_read_hashes.jsonl').open(encoding='utf-8') as fp:
        for line in fp:
            z=json.loads(line);sid=z['sample_id']
            if sid in ledger:raise ValueError('duplicate ledger')
            ledger[sid]=z['files']
    if set(ledger)!=set(out):raise ValueError('ledger sample mismatch')
    return out,ledger


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,default=4800);args=ap.parse_args()
    if not 1<=args.limit<=4800:raise ValueError('limit')
    root=Path('data/research');eng=live.load_frozen(Path.cwd());pred=root/'frozen_semantic_runs'/PRED;ref,ledger=reference(pred)
    public=(root/RUN/'public').resolve();manifest=public/'observations.jsonl'
    if f.p.sha(manifest)!=MANIFEST_SHA:raise ValueError('public manifest mismatch')
    obs=f.b.e.a.rows(manifest)
    if len(obs)!=4800 or {z['sample_id'] for z in obs}!=set(ref):raise ValueError('manifest sample mismatch')
    out=root/'live_semantic_runs'/('replay_'+uuid.uuid4().hex);out.mkdir(parents=True,exist_ok=False);times=[];counts=Counter();reads=0
    with (out/'sessions.csv').open('x',encoding='utf-8',newline='') as fp:
        w=csv.writer(fp);w.writerow(('sample_id','action','bag_queries','shop_queries','prebag_reads','frames','observation_cost','processing_ns'))
        for i,o in enumerate(obs[:args.limit],1):
            sid=o['sample_id'];paths=f.public_paths(public,o);s=eng.start(o['action'],*MAIN);st=s.status()
            while st.state=='waiting':
                j=next(j for j,n in live.FRAME_NAMES.items() if n==st.next_frame);path=paths[j];data=path.read_bytes()
                if hashlib.sha256(data).hexdigest()!=ledger[sid].get(path.relative_to(public).as_posix()):raise ValueError('public frame hash mismatch')
                st=s.submit(st.next_frame,data);reads+=1
            result=(st.action,st.bag_queries,st.shop_queries,st.prebag_reads)
            if st.state!='done' or result!=ref[sid]:raise ValueError('decision parity failed '+sid)
            times.append(st.processing_ns/1e6);counts[str(st.action)]+=1;w.writerow((sid,*result,';'.join(st.frames),st.observation_cost,st.processing_ns))
            if i%200==0:print(f'SF_LIVE_REPLAY {i}/{args.limit}',flush=True)
    if f.p.sha(manifest)!=MANIFEST_SHA:raise ValueError('manifest changed')
    report=dict(protocol='sf-p6-001-live-parity-v1',freeze_sha256=live.FREEZE_SHA,prediction_report_sha256=PRED_SHA,public_manifest_sha256=MANIFEST_SHA,config=MAIN,samples=args.limit,parity=args.limit,frames_read=reads,actions=dict(counts),processing_ms=dict(zip(('p50','p95','p99','max'),map(float,np.percentile(times,[50,95,99,100])))),runtime=f.runtime(),sessions_sha256=f.p.sha(out/'sessions.csv'),source_sha256={Path(x).name:f.p.sha(Path(x)) for x in (__file__,live.__file__)},note='Offline engineering parity, no labels. Timing includes session initialization, PNG decode and decision, excludes file reads/hash, actual game/rendering and network. Not independent scientific validation.')
    f.write_json(out/'report.json',report);(out/'COMPLETE').write_text(report['protocol']+'\n');print(f'SF_LIVE_REPLAY: PASS samples={args.limit} frames={reads} path={out}');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
