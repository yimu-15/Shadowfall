"""Real localhost HTTP engineering replay. No private labels; no refitting."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns
import uuid
from collections import Counter

import httpx
import numpy as np
import frozen_semantic as f
import live_semantic as live
import replay_live_semantic as old
import semantic_api
from semantic_api import VERSION

PROTOCOL = 'sf-p6-002-http-parity-v1'
LIVE_REPORT_SHA = 'eb9555b139c18182dbfea0123753ea907e85d8384f6ee9b3ef40d13b7a14cd49'
LIVE_RUN = 'replay_8d441d3efc624fa2b573286820883227'

def checked(resp, code=200):
    if resp.status_code != code:
        raise RuntimeError(f'HTTP {resp.status_code}: {resp.text[:300]}')
    return resp.json()

def quantiles(values):
    return dict(zip(('p50','p95','p99','max'), map(float, np.percentile(values,[50,95,99,100]))))

def run(base, limit):
    root = Path('data/research')
    ref, ledger = old.reference(root/'frozen_semantic_runs'/old.PRED)
    previous = root/'live_semantic_runs'/LIVE_RUN
    if f.p.sha(previous/'report.json') != LIVE_REPORT_SHA:
        raise ValueError('live report mismatch')
    prev = f.read_json(previous/'report.json')
    if f.p.sha(previous/'sessions.csv') != prev['sessions_sha256']:
        raise ValueError('live sessions mismatch')
    with (previous/'sessions.csv').open(encoding='utf-8',newline='') as fp:
        prior_rows = {z['sample_id']:z for z in csv.DictReader(fp)}
    if set(prior_rows)!=set(ref): raise ValueError('live reference IDs')
    public = (root/old.RUN/'public').resolve()
    manifest = public/'observations.jsonl'
    if f.p.sha(manifest)!=old.MANIFEST_SHA: raise ValueError('manifest mismatch')
    obs = f.b.e.a.rows(manifest)
    if len(obs)!=4800 or {o['sample_id'] for o in obs}!=set(ref): raise ValueError('sample mismatch')
    out = root/'semantic_api_runs'/('replay_'+uuid.uuid4().hex)
    out.mkdir(parents=True,exist_ok=False)
    http_times=[]; engine_times=[]; counts=Counter(); reads=0; requests=0; e2e=[]
    start_all=perf_counter_ns()
    with httpx.Client(base_url=base, timeout=30, trust_env=False) as c, (out/'sessions.csv').open('x',encoding='utf-8',newline='') as fp:
        health=checked(c.get('/health'))
        if health['freeze_sha256']!=live.FREEZE_SHA or health['protocol']!=VERSION or health['sessions']!=0:
            raise ValueError('server mismatch or nonempty registry')
        if health['source_sha256'] != {Path(x).name:f.p.sha(Path(x)) for x in (semantic_api.__file__,live.__file__)}:raise ValueError('server source mismatch')
        w=csv.writer(fp);w.writerow(('sample_id','action','bag_queries','shop_queries','prebag_reads','frames','observation_cost','engine_ns','http_ns','session_wall_ns','requests'))
        for i,o in enumerate(obs[:limit],1):
            sid=o['sample_id'];paths=f.public_paths(public,o);wall=perf_counter_ns();net=0;nr=0;accepted=[];remote=None
            def call(method,path,code=200,**kwargs):
                nonlocal net,nr
                t=perf_counter_ns();resp=c.request(method,path,**kwargs);st=checked(resp,code);net+=perf_counter_ns()-t;nr+=1;return st
            try:
                st=call('POST','/v1/sessions',201,json={'action':o['action'],'rep':old.MAIN[0],'policy':old.MAIN[1],'prior':old.MAIN[2],'cost_id':old.MAIN[3]})
                remote=st['session_id'];endpoint='/v1/sessions/'+remote
                while st['state']=='waiting':
                    frame=st['next_frame'];j=next(j for j,n in live.FRAME_NAMES.items() if n==frame);path=paths[j];data=path.read_bytes()
                    if hashlib.sha256(data).hexdigest()!=ledger[sid].get(path.relative_to(public).as_posix()):raise ValueError('public image hash mismatch')
                    st=call('PUT',endpoint+'/frames/'+frame,content=data,headers={'content-type':'image/png'});accepted.append(frame);reads+=1
                result=tuple(st[k] for k in ('action','bag_queries','shop_queries','prebag_reads'))
                prior=prior_rows[sid]
                if st['state']!='done' or result!=ref[sid] or result!=tuple(int(prior[k]) for k in ('action','bag_queries','shop_queries','prebag_reads')) or st['frames']!=accepted or ';'.join(accepted)!=prior['frames'] or abs(st['observation_cost']-float(prior['observation_cost']))>1e-12:
                    raise ValueError('HTTP parity failed '+sid)
                elapsed=perf_counter_ns()-wall
                engine_times.append(st['processing_ns']/1e6);http_times.append(net/1e6);e2e.append(elapsed/1e6);counts[str(st['action'])]+=1;requests+=nr
                w.writerow((sid,*result,';'.join(accepted),st['observation_cost'],st['processing_ns'],net,elapsed,nr))
            finally:
                if remote is not None:checked(c.delete('/v1/sessions/'+remote))
            if i%200==0 or i==limit:print(f'SF_API_REPLAY {i}/{limit}',flush=True)
        if checked(c.get('/health'))['sessions']!=0:raise ValueError('registry leak')
    if f.p.sha(manifest)!=old.MANIFEST_SHA:raise ValueError('manifest changed')
    total=(perf_counter_ns()-start_all)/1e9
    d=dict(protocol=PROTOCOL,freeze_sha256=live.FREEZE_SHA,prediction_report_sha256=old.PRED_SHA,live_report_sha256=LIVE_REPORT_SHA,public_manifest_sha256=old.MANIFEST_SHA,config=old.MAIN,samples=limit,parity=limit,frames_read=reads,actions=dict(counts),inference_http_requests=requests,engine_ms=quantiles(engine_times),http_ms=quantiles(http_times),session_wall_ms=quantiles(e2e),replay_wall_seconds=total,sessions_sha256=f.p.sha(out/'sessions.csv'),server_runtime=health['runtime'],server_source_sha256=health['source_sha256'],client_source_sha256=f.p.sha(Path(__file__)),client_runtime={'httpx':httpx.__version__,**f.runtime()},note='Sequential localhost replay. HTTP sum includes create and frame requests, not delete/health; session wall adds local disk read/hash. Engine time as P6-001. No game rendering, real query waits, private labels, or concurrent-load claims.')
    f.write_json(out/'report.json',d);(out/'COMPLETE').write_text(PROTOCOL+'\n');print(f'SF_API_REPLAY: PASS samples={limit} frames={reads} requests={requests} path={out}');print(json.dumps(d,indent=2))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,default=4800);ap.add_argument('--port',type=int,default=8765);a=ap.parse_args()
    if not 1<=a.limit<=4800 or not 1<=a.port<=65535:raise ValueError('limit/port')
    run(f'http://127.0.0.1:{a.port}',a.limit)
if __name__=='__main__':main()
