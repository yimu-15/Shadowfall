"""SF-P6-006-D: real idle TTL and controlled Linux container SIGKILL/restart."""
import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from contextlib import ExitStack
import httpx
import replay_parity as parity

stress = parity.stress
ROOT = parity.ROOT
ENDPOINTS = parity.ENDPOINTS
C_RUN = "parity_fbdeabd89bed4ac4829407480ab50a12"
C_SHA = "7555f8b41e94127c73264657deafef4d15a53cd013a284ba2b19c974b09a6b50"
C_SOURCE_SHA = "499b3327b27e3e7f9a861626ca43a58e1de13d7ab13aff6ab022af281e0151ed"
IMAGE = "shadowfall-semantic-runtime:0.9.0-b2"
IMAGE_SHA = "sha256:9e736fd3c5fadc8ba59a9177be57b1638de6060ea3fb39ee1650d78826e0959a"
NAME = "shadowfall-v090-semantic-1"
DOCKER = ["wsl.exe", "-d", "Ubuntu", "-u", "root", "--exec", "docker",
          "--config", "/home/shadowfall/shadowfall_deploy/docker-cli"]
TTL = 300
TRIALS = 3

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def utc():
    return datetime.now(timezone.utc).isoformat()

def docker(*args):
    p = subprocess.run(DOCKER+list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    need(p.returncode == 0, f"Docker command {args} failed: {p.stderr} {p.stdout}")
    return p.stdout.strip()

def inspect():
    raw = json.loads(docker("inspect", "--type", "container", NAME))[0]
    labels = raw["Config"]["Labels"]
    need(raw["Name"] == "/"+NAME and raw["Config"]["Image"] == IMAGE
         and labels.get("com.docker.compose.project") == "shadowfall-v090"
         and labels.get("com.docker.compose.service") == "semantic", "Unexpected target container")
    tag = json.loads(docker("image", "inspect", IMAGE))[0]
    need(tag["Id"] == IMAGE_SHA, "Unexpected runtime image tag")
    # A container's image reference can be a config digest rather than the index ID.
    # Verify that the image resolved by that reference has the same actual rootfs.
    used = json.loads(docker("image", "inspect", raw["Image"]))[0]
    need(used["RootFS"]["Layers"] == tag["RootFS"]["Layers"], "Container image layers differ")
    state = raw["State"]
    return dict(id=raw["Id"], image_ref=raw["Image"], image_tag_id=tag["Id"],
                running=state["Running"], status=state["Status"], exit_code=state["ExitCode"],
                oom_killed=state["OOMKilled"], started_at=state["StartedAt"],
                finished_at=state["FinishedAt"], restart_count=raw["RestartCount"],
                restart_policy=raw["HostConfig"]["RestartPolicy"]["Name"])

def create(c, case):
    t0=time.monotonic()
    st=stress.checked(c.post("/v1/sessions",json=stress.payload(case["action"])),201)
    t1=time.monotonic()
    need(st["state"]=="waiting" and st["next_frame"]=="pre_bag" and st["frames"]==[], "Unexpected initial state")
    return st,t0,t1

def ep(st):
    return "/v1/sessions/"+st["session_id"]

def health(c, expected, count):
    h=stress.checked(c.get("/health"))
    need(h == {**expected, "sessions":count}, "Health/provenance/session count mismatch")
    return h

def wait_until(target):
    while True:
        remaining=target-time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 15))

def ttl_test(clients, expected, case, record):
    sessions={}
    for k,c in clients.items():
        idle,lo,hi=create(c,case)
        ctrl,clo,chi=create(c,case)
        sessions[k]=(idle,lo,hi,ctrl,clo,chi)
        record("ttl_created", platform=k, idle_id=idle["session_id"], control_id=ctrl["session_id"])
    # Both idle sessions remain untouched; the health endpoint does not refresh them.
    wait_until(max(v[5] for v in sessions.values())+280)
    refreshed={}
    for k,c in clients.items():
        idle,lo,hi,ctrl,clo,chi=sessions[k]
        before=time.monotonic()
        health(c,expected[k],2)
        st=stress.checked(c.get(ep(ctrl)))
        after=time.monotonic()
        need(st==ctrl, "Control state changed")
        need(before-hi >= 270 and after-lo < 295, "Pre-expiry observation outside bound")
        refreshed[k]=(before,after)
        record("ttl_before_expiry",platform=k, idle_age_lower_s=before-hi,
               idle_age_upper_s=after-lo, sessions=2, control_refreshed=True)
    wait_until(max(v[2] for v in sessions.values())+305)
    for k,c in clients.items():
        idle,lo,hi,ctrl,clo,chi=sessions[k]
        before=time.monotonic()
        expired=c.get(ep(idle))
        after=time.monotonic()
        need(before-hi >= 305 and expired.status_code==404, "Idle session did not expire")
        ctrl_state=stress.checked(c.get(ep(ctrl)))
        need(ctrl_state==ctrl, "Refreshed control not preserved")
        health(c,expected[k],1)
        stress.checked(c.delete(ep(ctrl)))
        health(c,expected[k],0)
        record("ttl_after_expiry",platform=k,idle_status=expired.status_code,
               idle_age_lower_s=before-hi,idle_age_upper_s=after-lo,
               control_status=200, control_refresh_age_upper_s=time.monotonic()-refreshed[k][0],
               sessions_after_release=0)
        row=parity.one(c,case,k)
        health(c,expected[k],0)
        record("ttl_recovery",platform=k,reference_replay=row)
        print(f"SF_DEPLOY_TTL: PASS {k}",flush=True)

def crash_trial(clients, expected, case, trial, record, container_id):
    w,l=clients["windows"],clients["linux"]
    health(w,expected["windows"],0); health(l,expected["linux"],0)
    before=inspect()
    need(before["id"]==container_id and before["running"] and before["restart_policy"] in ("","no"),
         "Expected original running container with no automatic restart")
    win,_,_=create(w,case)
    old,_,_=create(l,case)
    old_after=stress.checked(l.put(ep(old)+"/frames/pre_bag",headers=stress.HEAD,content=case["data"]["pre_bag"]))
    need(old_after["session_id"]==old["session_id"] and old_after["frames"]==["pre_bag"]
         and old_after["state"]=="waiting", "Expected partially observed session")
    health(w,expected["windows"],1); health(l,expected["linux"],1)
    record("crash_pre",trial=trial,container=before,old_linux_session=old_after,windows_sentinel=win)
    # Only the validated experimental Linux container; Windows stays running.
    kill_start=time.monotonic()
    docker("kill","--signal=SIGKILL",container_id)
    stopped=inspect()
    need(stopped["id"]==container_id and not stopped["running"] and stopped["exit_code"]==137
         and not stopped["oom_killed"], "SIGKILL exit evidence mismatch")
    record("crash_killed",trial=trial,container=stopped)
    with httpx.Client(base_url=ENDPOINTS["linux"],trust_env=False,timeout=3) as probe:
        try:
            response=probe.get("/health")
        except httpx.TransportError as exc:
            outage=type(exc).__name__
        else:
            raise RuntimeError(f"Expected transport outage, got HTTP {response.status_code}")
    need(stress.checked(w.get(ep(win)))==win, "Windows sentinel disrupted")
    record("crash_outage",trial=trial,linux_transport_error=outage,windows_sentinel_preserved=True)
    start=time.monotonic()
    docker("start",container_id)
    # Bounded readiness polling only, never retry data submissions or reissue sessions.
    attempts=0
    deadline=start+60
    with httpx.Client(base_url=ENDPOINTS["linux"],trust_env=False,timeout=2) as probe:
        while True:
            need(time.monotonic()<deadline,"Recovery readiness timeout")
            attempts+=1
            try:
                resp=probe.get("/health")
            except httpx.TransportError as exc:
                record("readiness_poll",trial=trial,attempt=attempts,error=type(exc).__name__)
            else:
                record("readiness_poll",trial=trial,attempt=attempts,http_status=resp.status_code)
                if resp.status_code==200:
                    need(resp.json()==expected["linux"],"Recovered health differs")
                    ready=time.monotonic()
                    need(ready<=deadline,"Recovery exceeded readiness deadline")
                    break
            time.sleep(0.25)
    restarted=inspect()
    need(restarted["id"]==container_id and restarted["running"]
         and restarted["started_at"]!=before["started_at"],"Restart evidence mismatch")
    # Fresh client avoids stale pre-crash keep-alive connections.
    with stress.client(ENDPOINTS["linux"],1) as recovered:
        need(recovered.get(ep(old)).status_code==404,"Old session survived process restart")
        row=parity.one(recovered,case,"linux")
        need(row["session_id"]!=old["session_id"],"Unexpected reused session ID")
        health(recovered,expected["linux"],0)
    need(stress.checked(w.get(ep(win)))==win,"Windows sentinel changed after restart")
    stress.checked(w.delete(ep(win)))
    health(w,expected["windows"],0)
    record("crash_recovery",trial=trial,container=restarted,old_session_status=404,
           new_reference_replay=row,windows_sentinel_preserved=True,
           start_to_ready_s=ready-start,kill_to_ready_s=ready-kill_start,
           readiness_attempts=attempts)
    print(f"SF_DEPLOY_CRASH: PASS trial={trial} manual_start_to_ready_s={ready-start:.3f}",flush=True)

def main():
    need(sys.argv[1:]==["--confirm-linux-sigkill"],"Explicit --confirm-linux-sigkill required")
    need(Path.cwd().resolve()==ROOT,"Run from repository root")
    need(sha(ROOT/"tools/research/stress_semantic_api.py")==parity.STRESS_SHA,"Stress source changed")
    need(sha(Path(parity.__file__))==C_SOURCE_SHA,"Parity source changed")
    root=ROOT/"data/research/deployment_runs"
    cdir=root/C_RUN
    prev=parity.sealed_report(cdir,C_SHA)
    need(sha(cdir/"sessions.csv")==prev["sessions_sha256"],"C CSV changed")
    need(prev["pair_matches"]=={k:64 for k in parity.FIELDS},"C parity incomplete")
    cases=stress.workload(64)
    need([x["sample_id"] for x in cases]==prev["selected_ids"],"Public cohort mismatch")
    initial=inspect()
    need(initial["running"] and initial["restart_policy"] in ("","no"),"Original container not ready")
    out=root/("recovery_"+uuid.uuid4().hex)
    out.mkdir(parents=True,exist_ok=False)
    print(f"SF_DEPLOY_RECOVERY_RUN: {out}",flush=True)
    events=[]
    with (out/"events.jsonl").open("x",encoding="utf-8",newline="\n") as fp:
        def record(event,**values):
            item=dict(event=event,utc=utc(),**values)
            events.append(item); fp.write(json.dumps(item)+"\n"); fp.flush()
        with ExitStack() as stack:
            clients={k:stack.enter_context(stress.client(v,1)) for k,v in ENDPOINTS.items()}
            expected={k:stress.health(c) for k,c in clients.items()}
            need(expected==prev["post_health"],"C server health/provenance changed")
            record("preflight",health=expected,container=initial)
            print("SF_DEPLOY_TTL: started; 300-second real idle test on both platforms",flush=True)
            ttl_test(clients,expected,cases[0],record)
            for trial in range(1,TRIALS+1):
                # New client for each trial, including after previous crash.
                with stress.client(ENDPOINTS["linux"],1) as linux:
                    crash_trial({**clients,"linux":linux},expected,cases[trial-1],trial,record,initial["id"])
            post={k:health(c,expected[k],0) for k,c in clients.items()}
            record("postflight",health=post)
    report=dict(protocol="sf-p6-006-d-recovery-v1",parity_report_sha256=C_SHA,
                stress_source_sha256=parity.STRESS_SHA,client_source_sha256=sha(Path(__file__)),
                image_id=IMAGE_SHA,ttl_seconds=TTL,ttl_platforms=list(ENDPOINTS),
                ttl_results=[x for x in events if x["event"].startswith("ttl_")],
                crash_trials=[x for x in events if x["event"]=="crash_recovery"],
                post_health=post,events_sha256=sha(out/"events.jsonl"),
                note="Real idle TTL, health probes may trigger lazy purge; refreshed control. Three intentional SIGKILLs and explicit manual Docker starts. Polls are readiness probes, not inference retries. No automatic failover, production availability or accuracy claim.")
    rp=out/"report.json"
    with rp.open("x",encoding="utf-8",newline="\n") as fp:
        fp.write(json.dumps(report,indent=2)+"\n")
    with (out/"COMPLETE").open("x",encoding="ascii",newline="\n") as fp:
        fp.write(sha(rp)+"\n")
    print(f"SF_DEPLOY_RECOVERY: PASS ttl_platforms=2 crash_trials=3 path={out}",flush=True)
    print(f"SF_DEPLOY_RECOVERY_REPORT: {sha(rp)}",flush=True)

if __name__=="__main__":
    main()
