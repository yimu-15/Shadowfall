"""SF-P6-006-C: fixed 64-case paired public replay; no accuracy or speed claim."""
import csv
import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/research"))
import stress_semantic_api as stress

PROTOCOL = "sf-p6-006-c-parity-v1"
ENDPOINTS = {"windows": "http://127.0.0.1:8765", "linux": "http://127.0.0.1:8766"}
LOAD_RUN = "load_93603941e05e408aa0106b9b09a268f1"
LOAD_SHA = "c82bb54dfbc6af09cd92763654c7834461f1d8b4997e00530b9bc75291f3b0b7"
SMOKE_RUN = "smoke_33d45c54fec54ae3a2006fc24e1e7296"
SMOKE_SHA = "65039eda938ae83a7396adc1b648e66e5aa0732e3b8f285d4a716bde59592727"
STRESS_SHA = "3df08213a67e01ecf859ed67cc3d062b4ae22137e0908332e40d3a7de5d99a6c"
FIELDS = (*stress.FIELDS, "frames", "observation_cost")
COLUMNS = ("platform", "sample_id", "session_id", *FIELDS, "processing_ns")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def sealed_report(folder, digest):
    path = folder / "report.json"
    require(sha(path) == digest, f"Historical report mismatch: {folder}")
    require((folder / "COMPLETE").read_text().strip() == digest, "Completion marker mismatch")
    return json.loads(path.read_bytes())

def one(client, case, platform):
    state = stress.checked(client.post("/v1/sessions", json=stress.payload(case["action"])), 201)
    sid = state["session_id"]
    ep = "/v1/sessions/" + sid
    frames = []
    try:
        while state["state"] == "waiting":
            name = state["next_frame"]
            require(len(frames) < len(case["frames"]) and name == case["frames"][len(frames)],
                    f"{platform}: unexpected query {case['sample_id']}")
            state = stress.checked(client.put(ep + "/frames/" + name, headers=stress.HEAD, content=case["data"][name]))
            frames.append(name)
            require(state["session_id"] == sid and state["frames"] == frames, "Session/path mismatch")
        require(state["state"] == "done" and state["session_id"] == sid, "Wrong terminal state")
        require(tuple(state[k] for k in stress.FIELDS) == case["result"], "Frozen decision/counter mismatch")
        require(frames == case["frames"], "Frozen path mismatch")
        require(abs(state["observation_cost"] - case["cost"]) < 1e-12, "Frozen cost mismatch")
        require(type(state["processing_ns"]) is int and state["processing_ns"] >= 0, "Invalid processing counter")
        return dict(platform=platform, sample_id=case["sample_id"], session_id=sid,
                    frames=";".join(frames), **{k: state[k] for k in (*stress.FIELDS, "observation_cost", "processing_ns")})
    finally:
        deleted = stress.checked(client.delete(ep))
        require(deleted["session_id"] == sid, "Delete mismatch")

def pair_checks(a, b):
    require(a["sample_id"] == b["sample_id"], "Pair ID mismatch")
    return {key: (abs(a[key]-b[key]) < 1e-12 if key == "observation_cost" else a[key] == b[key])
            for key in FIELDS}

def main():
    require(Path.cwd().resolve() == ROOT, "Run from repository root")
    require(sha(ROOT/"tools/research/stress_semantic_api.py") == STRESS_SHA, "Reference client source changed")
    root = ROOT/"data/research"
    load = sealed_report(root/"semantic_load_runs"/LOAD_RUN, LOAD_SHA)
    smoke_dir = root/"deployment_runs"/SMOKE_RUN
    smoke = sealed_report(smoke_dir, SMOKE_SHA)
    require(sha(smoke_dir/"sessions.csv") == smoke["sessions_sha256"], "B2 CSV changed")
    cases = stress.workload(64)
    ids = [case["sample_id"] for case in cases]
    require(len(ids) == len(set(ids)) == 64 and ids == load["selected_ids"], "Fixed cohort mismatch")
    require(ids[:8] == smoke["selected_ids"], "B2 subset mismatch")
    require(load["reference_report_sha256"] == smoke["reference_http_sha256"] == stress.HTTP_SHA, "Reference report mismatch")
    out = root/"deployment_runs"/("parity_"+uuid.uuid4().hex)
    out.mkdir(parents=True, exist_ok=False)
    print(f"SF_DEPLOY_PARITY_RUN: {out}", flush=True)
    pre, post, rows, checks = {}, {}, [], Counter()
    start = datetime.now(timezone.utc).isoformat()
    with ExitStack() as stack:
        clients = {k: stack.enter_context(stress.client(v, 1)) for k,v in ENDPOINTS.items()}
        for k,c in clients.items():
            pre[k] = stress.health(c)
            require(pre[k] == smoke["servers"][k] and pre[k]["status"] == "ok", "B2 server provenance mismatch")
        with (out/"sessions.csv").open("x", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=COLUMNS)
            writer.writeheader()
            for i,case in enumerate(cases):
                pair = {}
                order = ("windows","linux") if i%2 == 0 else ("linux","windows")
                for k in order:
                    row = one(clients[k], case, k)
                    writer.writerow(row)
                    fp.flush()
                    rows.append(row)
                    pair[k] = row
                result = pair_checks(pair["windows"], pair["linux"])
                checks.update({k:int(v) for k,v in result.items()})
                require(all(result.values()), f"Cross-platform disagreement: {case['sample_id']} {result}")
                if (i+1)%8 == 0:
                    print(f"SF_DEPLOY_PARITY_PROGRESS: {i+1}/64 pairs", flush=True)
        for k,c in clients.items():
            post[k] = stress.health(c)
            require(post[k] == pre[k], "Server provenance or registry changed")
    require(len(rows) == len({r["session_id"] for r in rows}) == 128, "Session count or uniqueness")
    require(all(checks[k] == 64 for k in FIELDS), "Pair check count")
    report = dict(protocol=PROTOCOL, started_utc=start, completed_utc=datetime.now(timezone.utc).isoformat(),
                  endpoints=ENDPOINTS, selected_ids=ids, samples_per_platform=64, rows=len(rows),
                  pair_matches=dict(checks), reference_matches_per_platform={"windows":64,"linux":64},
                  actions={k:dict(Counter(str(r["action"]) for r in rows if r["platform"]==k)) for k in ENDPOINTS},
                  pre_health=pre, post_health=post, reference_http_sha256=stress.HTTP_SHA,
                  public_manifest_sha256=load["public_manifest_sha256"], previous_load_report_sha256=LOAD_SHA,
                  smoke_report_sha256=SMOKE_SHA, stress_source_sha256=STRESS_SHA,
                  client_source_sha256=sha(Path(__file__)), sessions_sha256=sha(out/"sessions.csv"),
                  note="Fixed public cohort, paired sequential replay with alternating platform order. No retries, no private labels, no accuracy or speed claim. Failed runs remain incomplete.")
    rp=out/"report.json"
    with rp.open("x",encoding="utf-8",newline="\n") as fp:
        fp.write(json.dumps(report,indent=2)+"\n")
    with (out/"COMPLETE").open("x",encoding="ascii",newline="\n") as fp:
        fp.write(sha(rp)+"\n")
    print("SF_DEPLOY_PARITY: PASS pairs=64 rows=128", flush=True)
    print(f"SF_DEPLOY_PARITY_REPORT: {sha(rp)}", flush=True)

if __name__ == "__main__":
    main()
