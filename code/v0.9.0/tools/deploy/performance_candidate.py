"""SF-P6-006-E: paired bounded HTTP load, read-only resource sampling."""
import argparse
import collections
import csv
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import queue
import subprocess
import threading
import time
import uuid

import recovery_candidate as recovery
import replay_parity as parity
stress = parity.stress
ROOT = parity.ROOT
ENDPOINTS = parity.ENDPOINTS
D_RUN = "recovery_04716c8e95c344daae4532d51305117f"
D_SHA = "ac401c048925ad3cee49a76f58b3007d8318a1b66227fc9f1778a73cf1e8885c"
D_SOURCE_SHA = "c0a97d13c9609ab2b3146e5a4354ba5cacf61058f964fc22d7a4c0ea30bc8e4e"
INTERVAL = 0.2
COLS = ("platform","round","workers","sample_id","session_id","action","frames",
        "requests","engine_ns","decision_ns","complete_ns")

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def utc():
    return datetime.now(timezone.utc).isoformat()

def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

class WindowsSampler:
    def __init__(self, pid):
        self.pid = pid
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.ps = ctypes.WinDLL("psapi", use_last_error=True)
        class PMC(ctypes.Structure):
            _fields_ = [("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)] + [
                (name,ctypes.c_size_t) for name in
                ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage",
                 "QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage",
                 "QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
        self.PMC = PMC
        self.k.OpenProcess.argtypes = [wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        self.k.OpenProcess.restype = wintypes.HANDLE
        self.k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)]*4
        self.k.GetProcessTimes.restype = wintypes.BOOL
        self.k.GetExitCodeProcess.argtypes = [wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        self.k.GetExitCodeProcess.restype = wintypes.BOOL
        self.k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k.CloseHandle.restype = wintypes.BOOL
        self.ps.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,ctypes.POINTER(PMC),wintypes.DWORD]
        self.ps.GetProcessMemoryInfo.restype = wintypes.BOOL
        self.handle = self.k.OpenProcess(0x0400|0x0010,False,pid)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
    def sample(self):
        code = wintypes.DWORD()
        if not self.k.GetExitCodeProcess(self.handle,ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        need(code.value == 259,"Windows server process exited")
        ts = [wintypes.FILETIME() for _ in range(4)]
        if not self.k.GetProcessTimes(self.handle,*map(ctypes.byref,ts)):
            raise ctypes.WinError(ctypes.get_last_error())
        m = self.PMC()
        m.cb = ctypes.sizeof(m)
        if not self.ps.GetProcessMemoryInfo(self.handle,ctypes.byref(m),m.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        ticks = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime
        return dict(source_time_ns=time.perf_counter_ns(),
                    cpu_ns=(ticks(ts[2])+ticks(ts[3]))*100,
                    memory_bytes=m.WorkingSetSize,pid=self.pid,
                    process_birth_filetime=ticks(ts[0]))
    def close(self):
        self.k.CloseHandle(self.handle)

class LinuxSampler:
    def __init__(self, pid, out):
        self.err = (out/"linux-sampler.stderr.log").open("x",encoding="utf-8")
        cmd = ["wsl.exe","-d","Ubuntu","-u","root","--exec","python3","-u",
               "/mnt/d/Shadowfall/tools/deploy/sample_linux_resources.py",str(pid)]
        try:
            self.proc = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                         stderr=self.err,text=True,encoding="utf-8",bufsize=1)
        except BaseException:
            self.err.close()
            raise
        self.q = queue.Queue()
        self.reader = threading.Thread(target=self._read,daemon=True)
        self.reader.start()
    def _read(self):
        try:
            for line in self.proc.stdout:
                self.q.put(json.loads(line))
        except BaseException as exc:
            self.q.put(exc)
        finally:
            self.q.put(RuntimeError("Linux sampler output closed"))
    def sample(self):
        need(self.proc.poll() is None,"Linux sampler exited")
        self.proc.stdin.write("sample\n")
        self.proc.stdin.flush()
        try:
            item = self.q.get(timeout=10)
        except queue.Empty:
            raise RuntimeError("Linux resource sampler timeout")
        if isinstance(item,BaseException):
            raise item
        return item
    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write("quit\n")
                self.proc.stdin.flush()
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=5)
        finally:
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.reader.join(timeout=2)
            self.err.close()

def capture(sampler, phase):
    begin = time.perf_counter_ns()
    rec = sampler.sample()
    end = time.perf_counter_ns()
    return dict(phase=phase,capture_begin_ns=begin,capture_end_ns=end,**rec)

def resource_summary(samples, start, end, formal):
    need(len(samples)>=2 and samples[0]["phase"]=="before" and
         samples[-1]["phase"]=="after","Missing resource brackets")
    need(samples[0]["capture_end_ns"] <= start <= end <= samples[-1]["capture_begin_ns"],
         "Resource samples do not bracket group")
    need(all(a["source_time_ns"]<b["source_time_ns"] and a["cpu_ns"]<=b["cpu_ns"]
             for a,b in zip(samples,samples[1:])),"Nonmonotone resource counters")
    need(len({x["pid"] for x in samples})==1 and all(x["memory_bytes"]>0 for x in samples),
         "Resource identity/counters invalid")
    for key in ("cgroup","process_birth_filetime"):
        need(len({x.get(key) for x in samples})==1,"Resource scope changed")
    inside=[x for x in samples if x["capture_begin_ns"]>=start and x["capture_end_ns"]<=end]
    if formal:
        need(len(inside)>=1,"No resource sample wholly inside formal group")
    dt=samples[-1]["source_time_ns"]-samples[0]["source_time_ns"]
    dc=samples[-1]["cpu_ns"]-samples[0]["cpu_ns"]
    return dict(samples=len(samples),inside_samples=len(inside),cpu_time_ns=dc,
                resource_interval_ns=dt,cpu_one_core_percent=100*dc/dt,
                baseline_memory_bytes=samples[0]["memory_bytes"],
                sampled_max_memory_bytes=max(x["memory_bytes"] for x in samples),
                inside_sampled_max_memory_bytes=max((x["memory_bytes"] for x in inside),default=None),
                max_sample_gap_ns=max(b["source_time_ns"]-a["source_time_ns"] for a,b in zip(samples,samples[1:])),
                last_memory_bytes=samples[-1]["memory_bytes"],
                group_capture_start_ns=start,group_capture_end_ns=end)

def measured_group(base,cases,workers,sampler,formal):
    samples=[capture(sampler,"before")]
    errors=[]
    stop=threading.Event()
    def loop():
        try:
            while not stop.wait(INTERVAL):
                samples.append(capture(sampler,"during"))
        except BaseException as exc:
            errors.append(exc)
    th=threading.Thread(target=loop,daemon=True)
    th.start()
    start=time.perf_counter_ns()
    try:
        rows,wall=stress.load(base,cases,workers)
    finally:
        end=time.perf_counter_ns()
        stop.set()
        th.join(timeout=15)
    need(not th.is_alive(),"Resource sampler did not stop")
    if errors:
        raise RuntimeError("Resource collection failed") from errors[0]
    samples.append(capture(sampler,"after"))
    return rows,wall,samples,resource_summary(samples,start,end,formal)

def verify_windows_pid(pid):
    # Read-only OS query: exact listening process, not a client or arbitrary Python.
    cmd = ("$ErrorActionPreference='Stop'; "
           "$l=@(Get-NetTCPConnection -State Listen -LocalPort 8765 -LocalAddress 127.0.0.1); "
           "if ($l.Count -ne 1) { throw 'Expected one Windows listener' }; "
           "$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$l[0].OwningProcess); "
           "[pscustomobject]@{pid=$p.ProcessId;name=$p.Name;semantic=($p.CommandLine -match 'semantic_api:app')} | ConvertTo-Json -Compress")
    q=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],
                     capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30)
    need(q.returncode==0,"Windows listener query failed: "+q.stderr)
    meta=json.loads(q.stdout)
    need(meta["pid"]==pid and meta["semantic"] and meta["name"].lower().startswith("python"),
         "Windows PID is not the expected semantic API listener")
    return meta

def container_info():
    info=recovery.inspect()
    raw=json.loads(recovery.docker("inspect","--type","container",recovery.NAME))[0]
    need(info["running"] and raw["State"]["Pid"]>0,"Expected running container")
    hc=raw["HostConfig"]
    return dict(**info,pid=raw["State"]["Pid"],memory_limit=hc["Memory"],
                nano_cpus=hc["NanoCpus"],cpu_quota=hc["CpuQuota"],
                cpuset=hc["CpusetCpus"],readonly_rootfs=hc["ReadonlyRootfs"])

def validate_rows(rows,cases):
    need([x["sample_id"] for x in rows]==[x["sample_id"] for x in cases],"Wrong group sample order")
    need(len({x["session_id"] for x in rows})==len(cases),"Duplicate session")
    for x,case in zip(rows,cases):
        need(x["action"]==case["result"][0] and x["frames"]==4 and x["requests"]==5,
             "Reference decision/frames/request mismatch")
        need(0<=x["engine_ns"]<=x["decision_ns"]<=x["complete_ns"],"Timing invariant failed")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--windows-pid",type=int,required=True)
    ap.add_argument("--smoke",action="store_true")
    args=ap.parse_args()
    need(os.name=="nt" and Path.cwd().resolve()==ROOT,"Run from Windows project root")
    need(sha(ROOT/"tools/research/stress_semantic_api.py")==parity.STRESS_SHA,"Stress source changed")
    need(sha(ROOT/"tools/deploy/replay_parity.py")==recovery.C_SOURCE_SHA,"Parity source changed")
    need(sha(ROOT/"tools/deploy/recovery_candidate.py")==D_SOURCE_SHA,"Recovery source changed")
    root=ROOT/"data/research"
    prev=parity.sealed_report(root/"semantic_load_runs"/parity.LOAD_RUN,parity.LOAD_SHA)
    cdir=root/"deployment_runs"/recovery.C_RUN
    c=parity.sealed_report(cdir,recovery.C_SHA)
    need(sha(cdir/"sessions.csv")==c["sessions_sha256"],"C CSV changed")
    ddir=root/"deployment_runs"/D_RUN
    d=parity.sealed_report(ddir,D_SHA)
    need(sha(ddir/"events.jsonl")==d["events_sha256"] and d["parity_report_sha256"]==recovery.C_SHA,"D event chain changed")
    need(d["image_id"]==recovery.IMAGE_SHA,"D image mismatch")
    cases=stress.workload(64)
    ids=[x["sample_id"] for x in cases]
    need(len(ids)==len(set(ids))==64 and ids==prev["selected_ids"]==c["selected_ids"],"Cohort mismatch")
    levels=(1,2) if args.smoke else stress.LEVELS
    rounds=1 if args.smoke else 3
    if args.smoke:
        cases=cases[:8]
    out=root/"deployment_runs"/(("perf_smoke_" if args.smoke else "perf_")+uuid.uuid4().hex)
    out.mkdir(parents=True,exist_ok=False)
    print("SF_DEPLOY_PERF_RUN:",out,flush=True)
    winmeta=verify_windows_pid(args.windows_pid)
    container=container_info()
    need(container["id"]==d["crash_trials"][-1]["container"]["id"],"Unexpected container identity")
    pre={}
    for k,base in ENDPOINTS.items():
        with stress.client(base,1) as cl:
            pre[k]=stress.health(cl)
        need(pre[k]==d["post_health"][k],"Unexpected service provenance")
    write_json(out/"preflight.json",dict(utc=utc(),smoke=args.smoke,windows=winmeta,
                    windows_platform=platform.platform(),windows_logical_cpus=os.cpu_count(),
                    container=container,health=pre,levels=levels,rounds=rounds,ids=[x["sample_id"] for x in cases]))
    ws=WindowsSampler(args.windows_pid)
    ls=None
    groups=[]; allrows=[]; seen=set(); warmup={}; post={}
    try:
        ls=LinuxSampler(container["pid"],out)
        samplers={"windows":ws,"linux":ls}
        for k in ENDPOINTS:
            _=samplers[k].sample()
            rows,wall=stress.load(ENDPOINTS[k],cases[:8],1)
            validate_rows(rows,cases[:8])
            warmup[k]=dict(rows=len(rows),wall_ns=wall)
        with (out/"sessions.csv").open("x",encoding="utf-8",newline="") as fp, \
             (out/"resources.jsonl").open("x",encoding="utf-8") as rf, \
             (out/"groups.jsonl").open("x",encoding="utf-8") as gf:
            wr=csv.DictWriter(fp,fieldnames=COLS); wr.writeheader(); fp.flush()
            for i in range(rounds):
                order=levels[i%len(levels):]+levels[:i%len(levels)]
                for index,w in enumerate(order):
                    platforms=("windows","linux") if (i+index)%2==0 else ("linux","windows")
                    for k in platforms:
                        print(f"SF_DEPLOY_PERF_GROUP_START round={i} workers={w} platform={k}",flush=True)
                        rows,wall,samples,res=measured_group(ENDPOINTS[k],cases,w,samplers[k],not args.smoke)
                        validate_rows(rows,cases)
                        new={x["session_id"] for x in rows}
                        need(not seen.intersection(new),"Session ID reused across groups")
                        seen.update(new)
                        enriched=[dict(platform=k,round=i,workers=w,**x) for x in rows]
                        wr.writerows(enriched); fp.flush(); allrows.extend(enriched)
                        for s in samples:
                            rf.write(json.dumps(dict(platform=k,round=i,workers=w,**s))+"\n")
                        rf.flush()
                        g=dict(platform=k,round=i,workers=w,**stress.summarize(rows,wall),resources=res)
                        groups.append(g); gf.write(json.dumps(g)+"\n"); gf.flush()
                        print("SF_DEPLOY_PERF_GROUP: "+json.dumps(g),flush=True)
        for k,base in ENDPOINTS.items():
            with stress.client(base,1) as cl:
                post[k]=stress.health(cl)
            need(post[k]==pre[k],"Service provenance changed")
        need(verify_windows_pid(args.windows_pid)==winmeta,"Windows listener identity changed")
        after=container_info()
        need(all(after[x]==container[x] for x in ("id","pid","started_at","image_tag_id","restart_count")),"Container restarted or changed")
        need(len(allrows)==2*rounds*len(levels)*len(cases),"Wrong formal row count")
        pooled=[]
        for k in ENDPOINTS:
            for w in levels:
                rr=[x for x in allrows if x["platform"]==k and x["workers"]==w]
                gg=[g for g in groups if g["platform"]==k and g["workers"]==w]
                pooled.append(dict(platform=k,workers=w,**stress.summarize(rr,sum(g["wall_ns"] for g in gg))))
    finally:
        if ls is not None:
            ls.close()
        ws.close()
    files=("sessions.csv","resources.jsonl","groups.jsonl","preflight.json","linux-sampler.stderr.log")
    report=dict(protocol="sf-p6-006-e-performance-v1",smoke=args.smoke,completed_utc=utc(),
                selected_ids=[x["sample_id"] for x in cases],rows=len(allrows),rounds=rounds,levels=levels,
                warmup=warmup,groups=groups,pooled=pooled,pre_health=pre,post_health=post,
                container_after=after,reference_http_sha256=stress.HTTP_SHA,parity_report_sha256=recovery.C_SHA,
                recovery_report_sha256=D_SHA,stress_source_sha256=parity.STRESS_SHA,
                client_source_sha256=sha(Path(__file__)),
                sampler_source_sha256=sha(ROOT/"tools/deploy/sample_linux_resources.py"),
                file_sha256={n:sha(out/n) for n in files},
                resource_interval_target_s=INTERVAL,
                note="Closed-loop fixed public RGB; preloaded PNGs; separate sequential platform groups; alternating order; no inference retries. Timing includes HTTP and lock waits; complete includes DELETE. Resource bracket includes health checks, sampler and boundary overhead; CPU is one-core equivalents. Windows process working set and Linux container cgroup memory.current are distinct accounting scopes; sampled maximum is not exact peak. No real gameplay, production capacity or causal OS speed claim.")
    write_json(out/"report.json",report)
    (out/"COMPLETE").write_text(sha(out/"report.json")+"\n",encoding="ascii")
    print(f"SF_DEPLOY_PERF: PASS rows={len(allrows)} groups={len(groups)} path={out}",flush=True)
    print("SF_DEPLOY_PERF_REPORT:",sha(out/"report.json"),flush=True)

if __name__=="__main__":
    main()
