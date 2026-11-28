"""P6-005: bounded localhost closed-loop load; public engineering replay only."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter_ns
import uuid
import httpx
import numpy as np
import live_semantic as live
import replay_live_semantic as old
import replay_semantic_api as api_replay
import frozen_semantic as f

PROTOCOL = 'sf-p6-005-load-v1'
HTTP_RUN = 'replay_6cf81ee3ab7a4a32b25aeb22b9f3bb22'
HTTP_SHA = '3c5eb674cf204231f684b7fe52872570e75f4e9477ca4d888157a2e989fe6248'
FIELDS = ('action','bag_queries','shop_queries','prebag_reads')
LEVELS = (1,2,4,8)
HEAD = {'content-type':'image/png'}


def require(ok, msg):
    if not ok: raise RuntimeError(msg)


def checked(resp, code=200):
    return api_replay.checked(resp, code)


def client(base, workers):
    return httpx.Client(base_url=base, timeout=30, trust_env=False,
                        limits=httpx.Limits(max_connections=workers, max_keepalive_connections=workers))


def payload(action):
    return dict(action=action, rep=old.MAIN[0],policy=old.MAIN[1],prior=old.MAIN[2],cost_id=old.MAIN[3])


def health(c):
    h=checked(c.get('/health'))
    require(h['protocol']==api_replay.VERSION and h['freeze_sha256']==live.FREEZE_SHA,'server provenance')
    require(h['source_sha256']=={'semantic_api.py':'325c6c4154722f0f9c04e3ca2dea6c56f9d42ebe35821927a0bd9b06ebd483ed','live_semantic.py':'046f7d78008520b5fd11a343d4aae2bfaf277d66e6046d470c12babe8bcbbad7'},'server source')
    require(h['sessions']==0 and h['capacity']==64 and h['ttl_seconds']==300,'registry must be empty/default')
    return h


def workload(limit):
    root=Path('data/research'); public=(root/old.RUN/'public').resolve()
    manifest=public/'observations.jsonl'; require(f.p.sha(manifest)==old.MANIFEST_SHA,'manifest hash')
    previous=root/'semantic_api_runs'/HTTP_RUN
    rp=previous/'report.json'; require(f.p.sha(rp)==HTTP_SHA,'HTTP reference report')
    d=f.read_json(rp); require((previous/'COMPLETE').read_text().strip()==d['protocol'],'HTTP completion')
    require(f.p.sha(previous/'sessions.csv')==d['sessions_sha256'],'HTTP reference rows')
    with (previous/'sessions.csv').open(encoding='utf-8',newline='') as fp:
        rows=list(csv.DictReader(fp))
    prior={z['sample_id']:z for z in rows}; require(len(rows)==len(prior)==4800,'HTTP reference count')
    ref,ledger=old.reference(root/'frozen_semantic_runs'/old.PRED)
    obs=f.b.e.a.rows(manifest); require(len(obs)==4800 and {o['sample_id'] for o in obs}==set(ref)==set(prior),'manifest IDs')
    cases=[]
    # Fixed opaque-ID order, no selection by labels or predictions. Preload only reference-required
    # frames outside timed region; session still submits only the server-requested frame.
    for o in sorted(obs,key=lambda o:o['sample_id'])[:limit]:
        sid=o['sample_id']; row=prior[sid]; result=tuple(int(row[k]) for k in FIELDS)
        require(result==ref[sid],'reference mismatch')
        frames=row['frames'].split(';'); require(frames==['pre_bag','pre_shop','post_shop','inspect_bag'],'unexpected main path')
        paths=f.public_paths(public,o); data={}
        for j,name in live.FRAME_NAMES.items():
            if name in frames:
                path=paths[j]; buf=path.read_bytes()
                require(hashlib.sha256(buf).hexdigest()==ledger[sid].get(path.relative_to(public).as_posix()),'image hash')
                data[name]=buf
        cases.append(dict(sample_id=sid,action=o['action'],frames=frames,data=data,result=result,cost=float(row['observation_cost'])))
    return cases


def one(c,case):
    start=perf_counter_ns(); remote=None; frames=[]; requests=0
    try:
        st=checked(c.post('/v1/sessions',json=payload(case['action'])),201); requests+=1
        remote=st['session_id']; ep='/v1/sessions/'+remote
        while st['state']=='waiting':
            name=st['next_frame']
            require(len(frames)<len(case['frames']) and name==case['frames'][len(frames)],'unexpected requested frame')
            st=checked(c.put(ep+'/frames/'+name,headers=HEAD,content=case['data'][name])); requests+=1; frames.append(name)
            require(st['session_id']==remote and st['frames']==frames,'cross-session/path mismatch')
        require(st['state']=='done' and tuple(st[k] for k in FIELDS)==case['result'] and frames==case['frames'] and abs(st['observation_cost']-case['cost'])<1e-12,'terminal parity mismatch')
        decision_ns=perf_counter_ns()-start
    finally:
        if remote is not None:
            deleted=checked(c.delete('/v1/sessions/'+remote)); require(deleted['session_id']==remote,'delete session mismatch')
    return dict(sample_id=case['sample_id'],session_id=remote,action=st['action'],frames=len(frames),requests=requests,engine_ns=st['processing_ns'],decision_ns=decision_ns,complete_ns=perf_counter_ns()-start)


def probes(base,case):
    records=[]
    def check(name,got,expected):
        require(got==expected,name+' failed: '+str(got)); records.append(dict(test=name,actual=got,expected=expected))
    with client(base,2) as c:
        h=health(c); opened=[]
        def create(action=case['action'],**kw):
            st=checked(c.post('/v1/sessions',json={**payload(action),**kw}),201); opened.append(st['session_id']); return st
        def release(sid):
            result=checked(c.delete('/v1/sessions/'+sid)); opened.remove(sid); return result
        try:
            a=create(); b=create(); ea='/v1/sessions/'+a['session_id']; eb='/v1/sessions/'+b['session_id']
            check('wrong_order',c.put(ea+'/frames/pre_shop',headers=HEAD,content=case['data']['pre_shop']).status_code,409)
            check('invalid_png',c.put(ea+'/frames/pre_bag',headers=HEAD,content=b'bad').status_code,422)
            check('invalid_media',c.put(ea+'/frames/pre_bag',headers={'content-type':'text/plain'},content=b'bad').status_code,415)
            check('oversize',c.put(ea+'/frames/pre_bag',headers=HEAD,content=b'x'*(live.FRAME_LIMIT+1)).status_code,413)
            check('unchanged_after_errors',checked(c.get(ea))==a,True)
            def submit(_): return c.put(ea+'/frames/pre_bag',headers=HEAD,content=case['data']['pre_bag']).status_code
            with ThreadPoolExecutor(max_workers=2) as pool: codes=sorted(pool.map(submit,range(2)))
            check('duplicate_parallel',codes,[200,409]); check('one_frame_accepted',checked(c.get(ea))['frames'],['pre_bag'])
            check('isolation',checked(c.get(eb))==b,True)
            check('cancel',release(a['session_id'])['state'],'cancelled'); check('deleted_404',c.get(ea).status_code,404)
            release(b['session_id'])
            for _ in range(h['capacity']): create(rep='constant',policy='reject')
            check('capacity_count',checked(c.get('/health'))['sessions'],64)
            check('capacity_overflow',c.post('/v1/sessions',json={**payload(case['action']),'rep':'constant','policy':'reject'}).status_code,503)
            release(opened[0]); create(rep='constant',policy='reject'); check('capacity_recovered',checked(c.get('/health'))['sessions'],64)
        finally:
            for sid in list(opened): release(sid)
        check('post_probe_no_leak',checked(c.get('/health'))['sessions'],0)
        check('recovered_session',one(c,case)['action'],case['result'][0])
        check('post_recovery_no_leak',checked(c.get('/health'))['sessions'],0)
    return records


def load(base,cases,workers):
    with client(base,workers) as c:
        health(c); start=perf_counter_ns()
        with ThreadPoolExecutor(max_workers=workers) as pool: rows=list(pool.map(lambda x:one(c,x),cases))
        wall=perf_counter_ns()-start; health(c)
    require(len({x['session_id'] for x in rows})==len(cases),'duplicate remote id')
    return rows,wall


def summarize(rows,wall):
    return dict(sessions=len(rows),frames=sum(x['frames'] for x in rows),requests=sum(x['requests'] for x in rows),
                actions=dict(Counter(str(x['action']) for x in rows)),wall_ns=wall,sessions_per_second=len(rows)*1e9/wall,
                engine_ms=api_replay.quantiles([x['engine_ns']/1e6 for x in rows]),
                decision_ms=api_replay.quantiles([x['decision_ns']/1e6 for x in rows]),
                complete_ms=api_replay.quantiles([x['complete_ns']/1e6 for x in rows]))


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--smoke',action='store_true'); args=ap.parse_args()
    base='http://127.0.0.1:8765'; cases=workload(8 if args.smoke else 64); rounds=1 if args.smoke else 3; levels=(1,2) if args.smoke else LEVELS
    out=Path('data/research/semantic_load_runs')/('load_'+uuid.uuid4().hex); out.mkdir(parents=True,exist_ok=False)
    with client(base,1) as c: h=health(c)
    fault=probes(base,cases[0]); f.write_json(out/'probes.json',fault); print(f'SF_API_LOAD_PROBES: PASS checks={len(fault)}',flush=True)
    summaries=[]; total=0
    with (out/'sessions.csv').open('x',encoding='utf-8',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=['round','workers','sample_id','session_id','action','frames','requests','engine_ns','decision_ns','complete_ns']); writer.writeheader()
        for i in range(rounds):
            order=levels[i%len(levels):]+levels[:i%len(levels)]
            for w in order:
                rows,wall=load(base,cases,w)
                writer.writerows(dict(round=i,workers=w,**r) for r in rows); fp.flush()
                summary=dict(round=i,workers=w,**summarize(rows,wall)); summaries.append(summary);total+=len(rows)
                print('SF_API_LOAD_ROUND '+json.dumps(summary),flush=True)
    report=dict(protocol=PROTOCOL,smoke=args.smoke,reference_report_sha256=HTTP_SHA,freeze_sha256=live.FREEZE_SHA,public_manifest_sha256=old.MANIFEST_SHA,selected_ids=[x['sample_id'] for x in cases],rounds=rounds,levels=levels,rows=total,probes=len(fault),groups=summaries,server=h,client_source_sha256=f.p.sha(Path(__file__)),file_sha256={name:f.p.sha(out/name) for name in ('sessions.csv','probes.json')},note='Closed-loop localhost, shared thread-safe client per group; PNG bytes preloaded; timings include HTTP/lock wait, complete includes DELETE. No retries, no private labels, no real gameplay, no peak-capacity guarantee. Failed runs remain incomplete.')
    f.write_json(out/'report.json',report);(out/'COMPLETE').write_text(f.p.sha(out/'report.json')+'\n'); print(f'SF_API_LOAD: PASS rows={total} path={out}',flush=True)

if __name__=='__main__':main()
