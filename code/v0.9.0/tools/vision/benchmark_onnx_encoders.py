"""SF-P6-004: development-only CPU encoder benchmark, never changes frozen verifier."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import platform
import time
import uuid
from pathlib import Path
import numpy as np
import torch
import deep_baselines as d
import baselines as b

PROTOCOL="sf-p6-004-onnx-encoder-v1"
NAMES=("resnet18","mobilenet_v3_small")
WEIGHTS={
    "resnet18":"4a52ecf97d4dce995776f51d3d8f343cc2b47d00bb1deed07a09a570b7edaac1",
    "mobilenet_v3_small":"e4b2f4abc425b77ee33ac8bd6771c6e6f561cd258855bf3af4e7d0ef560b5c7d",
}
SOURCE={
    "deep_baselines.py":"5df0b388b9bf04f65d948aeee93b1bf8a093643c0b0933f94ea4a9e4792166e0",
    "baselines.py":"6b73c2674b2f981b04250929985bbefdf4f258625650979c0372d32f7ca69491",
}
REFERENCE_REPORT="2c8efc12ca08c9a05a33515492fa3b53c782a58f078104c7cdcac9354434f9ed"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def check_sources():
    for name,digest in SOURCE.items():
        b.require(sha(Path(__file__).with_name(name))==digest,"historical source mismatch: "+name)

def inventory(root):
    """Only public calibration manifest and its exact declared PNG endpoints."""
    raw=root/b.RUN
    split=root/("split_"+b.RUN)
    b.require((raw/"COMPLETE").read_text().strip()==b.SCHEMA and
              (split/"COMPLETE").read_text().strip()==b.SCHEMA,"incomplete source")
    manifest=split/"public/calibration.jsonl"
    digest=sha(manifest)
    b.require(digest==d.EXPECTED_MANIFEST["calibration"]["public"],"public calibration manifest mismatch")
    rows=b.read_rows(manifest)
    b.require(len(rows)==600,"calibration count")
    seen=set(); unique={}
    public=(raw/"public").resolve()
    for row in rows:
        sid=row["sample_id"]
        b.require(set(row)=={"sample_id","action","frames"} and
                  row["action"]==b.ACTION and isinstance(sid,str) and
                  b.ID.fullmatch(sid) and sid not in seen,"public row")
        seen.add(sid)
        names=[f"frames/{sid}/pre.png",f"frames/{sid}/post.png"]
        b.require(row["frames"]==names,"frame path")
        for name in names:
            path=(public/name).resolve()
            b.require(path.is_relative_to(public/"frames") and path.is_file(),"frame outside public")
            rgb=b.read_rgb(path)
            key=b.sha(rgb.tobytes())
            unique.setdefault(key,path)
    endpoint=d.endpoint_hash(unique)
    b.require(endpoint==d.EXPECTED_RGB["calibration"],"calibration RGB endpoint set mismatch")
    return unique,digest,endpoint

class Encoder(torch.nn.Module):
    def __init__(self,model):
        super().__init__(); self.model=model
    def forward(self,x):
        return torch.nn.functional.normalize(self.model(x).float(),p=2,dim=1)

def compare(ref,got):
    b.require(ref.shape==got.shape and ref.ndim==2 and ref.shape[0]>0,"embedding shape mismatch")
    b.require(np.isfinite(ref).all() and np.isfinite(got).all(),"nonfinite embedding")
    nr=np.linalg.norm(ref,axis=1); ng=np.linalg.norm(got,axis=1)
    b.require(np.all(nr>0) and np.all(ng>0),"zero norm embedding")
    cosine=np.sum(ref.astype(np.float64)*got.astype(np.float64),axis=1)/(np.linalg.norm(ref.astype(np.float64),axis=1)*np.linalg.norm(got.astype(np.float64),axis=1))
    result={"max_abs":float(np.max(np.abs(ref-got))),
            "mean_abs":float(np.mean(np.abs(ref-got))),
            "min_cosine":float(np.min(cosine))}
    b.require(result["max_abs"]<=1e-4 and result["min_cosine"]>=0.99999,
              "embedding parity failed: "+str(result))
    return result

def stats(values):
    a=np.asarray(values,dtype=np.float64)
    b.require(a.size>0 and np.isfinite(a).all() and np.all(a>0),"bad timings")
    return dict(zip(("p50","p95","p99","max"),map(float,np.percentile(a,[50,95,99,100]))))

def benchmark(pt,ort,x,batch,rounds=3,warmups=10):
    b.require(len(x)%batch==0 and len(x)>0 and rounds>0 and warmups>0,"invalid benchmark size")
    calls={"pytorch":pt,"onnxruntime":ort}
    batches=[np.ascontiguousarray(x[i:i+batch]) for i in range(0,len(x),batch)]
    for _ in range(warmups):
        for call in calls.values(): call(batches[0])
    # Compare on every frame for this batch size, not on a dummy only.
    ref=np.concatenate([pt(a) for a in batches])
    got=np.concatenate([ort(a) for a in batches])
    parity=compare(ref,got)
    rows=[]
    for rep in range(rounds):
        for i,a in enumerate(batches):
            order=("pytorch","onnxruntime") if (i+rep)%2==0 else ("onnxruntime","pytorch")
            for backend in order:
                start=time.perf_counter_ns()
                out=calls[backend](a)
                elapsed=time.perf_counter_ns()-start
                b.require(out.shape==(batch,ref.shape[1]),"timed output shape")
                rows.append({"batch":batch,"round":rep,"batch_index":i,"backend":backend,"elapsed_ns":elapsed})
    summary={}
    for backend in calls:
        ns=[r["elapsed_ns"] for r in rows if r["backend"]==backend]
        summary[backend]={"calls":len(ns),"images":len(ns)*batch,
                          "batch_ms":stats(np.asarray(ns)/1e6),
                          "images_per_second":float(len(ns)*batch/(sum(ns)/1e9))}
    return rows,{"parity":parity,"backends":summary,
                 "p50_speedup":summary["pytorch"]["batch_ms"]["p50"]/summary["onnxruntime"]["batch_ms"]["p50"]}

def main():
    import onnx
    import onnxruntime as ort
    from importlib.metadata import version
    p=argparse.ArgumentParser()
    p.add_argument("--research-root",type=Path,default=Path("data/research"))
    p.add_argument("--limit",type=int,choices=(8,64),default=64)
    a=p.parse_args()
    check_sources()
    torch.set_num_threads(4); torch.set_num_interop_threads(1)
    unique,manifest,endpoint=inventory(a.research_root)
    keys=sorted(unique)[:a.limit]
    b.require(len(keys)==a.limit,"insufficient unique RGB")
    out=a.research_root/"onnx_encoder_runs"/("bench_"+uuid.uuid4().hex)
    out.mkdir(parents=True,exist_ok=False)
    report={"protocol":PROTOCOL,"scope":"CPU FP32 normalized encoder only; no classifier, no frozen verifier changes",
            "historical_deep_report_sha256":REFERENCE_REPORT,
            "public_calibration_manifest_sha256":manifest,"calibration_rgb_endpoint_set_sha256":endpoint,
            "unique_calibration_frames":len(unique),"frames":len(keys),"selected_rgb_sha256":keys,
            "source_sha256":{**SOURCE,Path(__file__).name:sha(__file__)},
            "runtime":{"python":platform.python_version(),"machine":platform.machine(),"processor":platform.processor(),
                       **{n:version(n) for n in ("torch","torchvision","numpy","Pillow","onnx","onnxruntime")}},
            "threads":4,"interop_threads":1,"warmups_per_backend_per_batch":10,"rounds":3,
            "batch_sizes":[1,8],"models":{},
            "note":"Public calibration only; no supervision/test/private access. Preprocessing, disk, model loading/export and HTTP excluded from timed encoder calls. No RAM/VRAM or GPU claims."}
    timings=[]
    for name in NAMES:
        model,source=d.build_encoder(name)
        digest=d.state_hash(model)
        b.require(digest==WEIGHTS[name],"historical encoder state mismatch: "+name)
        wrapped=Encoder(model).eval().requires_grad_(False)
        x=[]
        for key in keys:
            rgb=b.read_rgb(unique[key])
            b.require(b.sha(rgb.tobytes())==key,"RGB changed after scan")
            x.append(d.preprocess(rgb,name).numpy())
        x=np.ascontiguousarray(np.stack(x),dtype=np.float32)
        graph=out/(name+".onnx")
        with torch.inference_mode():
            torch.onnx.export(wrapped,torch.from_numpy(x[:1]),str(graph),
                              input_names=["rgb"],output_names=["embedding"],
                              dynamic_axes={"rgb":{0:"batch"},"embedding":{0:"batch"}},
                              opset_version=17,dynamo=False,do_constant_folding=True)
        onnx.checker.check_model(str(graph))
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=4; opts.inter_op_num_threads=1
        opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess=ort.InferenceSession(str(graph),sess_options=opts,providers=["CPUExecutionProvider"])
        b.require(sess.get_providers()==["CPUExecutionProvider"],"unexpected provider")
        def pt(z):
            with torch.inference_mode(): return wrapped(torch.from_numpy(z)).numpy()
        def run(z): return sess.run(["embedding"],{"rgb":z})[0]
        entry={"encoder_state_sha256":digest,"encoder_source":source,"onnx_sha256":sha(graph),
               "onnx_bytes":graph.stat().st_size,"providers":sess.get_providers(),"batches":{}}
        for batch in (1,8):
            rows,summary=benchmark(pt,run,x,batch)
            timings.extend({"model":name,**r} for r in rows)
            entry["batches"][str(batch)]=summary
            print("SF_ONNX_ENCODER",name,"batch",batch,json.dumps(summary),flush=True)
        report["models"][name]=entry
        del sess,wrapped,model
    csvpath=out/"timings.csv"
    with csvpath.open("x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(timings[0])); w.writeheader(); w.writerows(timings)
    report["timings_sha256"]=sha(csvpath)
    report["timing_rows"]=len(timings)
    rp=out/"report.json"
    rp.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    (out/"COMPLETE").write_text(sha(rp)+"\n",encoding="ascii")
    print(f"SF_ONNX_BENCH: PASS models=2 frames={len(keys)} timing_rows={len(timings)} path={out.resolve()}")

if __name__=="__main__":
    main()
