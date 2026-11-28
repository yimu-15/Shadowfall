"""Offline audit for the fault pilot; never expose private reference images to inference."""
from __future__ import annotations
import argparse
import re
from collections import Counter
from pathlib import Path
from PIL import Image
from validate_pilot import require, rows, digest

SCHEMA = "sf-fault-pilot-1"
MODES = ("clean", "receipt_missing", "false_success", "false_failure", "stale_balance", "stale_occupancy", "panel_occlusion", "dim_display", "stale_frame")


def image_hash(base, rel, entry):
    p = base / rel
    require(p.resolve().is_relative_to(base.resolve()) and not p.is_symlink(), "unsafe image path")
    require(entry["path"] == rel and digest(p.read_bytes()) == entry["png_sha256"], "PNG hash")
    with Image.open(p) as im:
        require(im.format == "PNG" and im.size == (960, 540) and im.size == (entry["width"], entry["height"]), "image format/size")
        rgb = im.convert("RGB")
        require(any(a != b for a,b in rgb.getextrema()), "blank image")
        h = digest(rgb.tobytes())
        require(h == entry["rgb_sha256"], "RGB hash")
    return h


def validate(run):
    require((run / "COMPLETE").read_text(encoding="utf-8").strip() == SCHEMA, "missing completion marker")
    public, private = run / "public", run / "private"
    obs, truth, metadata = rows(public / "observations.jsonl"), rows(private / "truth.jsonl"), rows(private / "run.jsonl")
    require(len(metadata) == 1, "metadata count")
    m = metadata[0]
    require(m["schema"] == SCHEMA and m["game_version"] == "0.3.0" and m["fault_injection"] is True and m["fixture"] == "ending_adventure" and m["mode"] == "paused_post_commit_render_fault", "protocol mismatch")
    require((m["width"],m["height"]) == (960,540) and m["count"] == len(obs) == len(truth) == 18, "sample count/config")
    lookup = {t["sample_id"]:t for t in truth}
    require(len(lookup)==18,"duplicate private IDs")
    seen, files, references = set(), {"observations.jsonl"}, set()
    counts, changed, replay_matches = Counter(), Counter(), 0
    for o in obs:
        require(set(o)=={"sample_id","action","frames"},"public leak")
        sid=o["sample_id"]
        require(isinstance(sid,str) and re.fullmatch(r"[0-9a-f]{32}",sid) and sid not in seen and sid in lookup,"bad sample ID")
        seen.add(sid)
        require(o["action"] == {"type":"buy","payload":{"shop_row":0}}, "public action")
        t=lookup[sid]
        mode=t["fault_id"]
        require(mode in MODES,"unknown fault")
        req, tr = t["request"], t["truth"]
        label=tr["true_outcome"]
        require(type(label) is bool and label is t["expected"],"label")
        require(req["action_type"]=="buy" and req["payload"]=={"shop_row":0} and req["action_id"]==tr["action_id"],"event join")
        before, commit, after=t["before"],t["committed"],t["after"]
        require(before["gold"]==(40 if label else 0),"fixture gold")
        require(commit==after,"fault changed committed state")
        require(tr["state"]["gold_delta"]==(-10 if label else 0) and tr["state"]["transaction_item_id"]=="health_potion", "truth transaction")
        require(all(tr["state"].get(k)==v for k,v in commit.items()),"truth vs committed state")
        require(commit["gold"]-before["gold"]==(-10 if label else 0) and commit["potion_count"]-before["potion_count"]==int(label),"actual gold/potion transfer")
        require(t["rng_before"]==t["rng_committed"]==t["rng_after"] and len(t["rng_after"])==3 and all(isinstance(x,str) and re.fullmatch(r"-?\d+",x) for x in t["rng_after"]),"RNG changed")
        paths=[f"frames/{sid}/pre.png",f"frames/{sid}/post.png"]
        require(o["frames"]==paths and len(t["capture"])==2,"frame paths")
        pre,post=t["capture"]
        ref=t["reference"]
        require(pre["capture_ms"]<=req["timestamp_ms"]<=tr["timestamp_ms"]<=ref["capture_ms"]<=post["capture_ms"],"time order")
        require(pre["observed_tick"]<=req["tick"]<=tr["tick"]<=ref["observed_tick"]<=post["observed_tick"],"tick order")
        files.update(paths)
        rp=f"reference/{sid}.png"
        references.add(rp)
        prehash=image_hash(public,paths[0],pre)
        posthash=image_hash(public,paths[1],post)
        refhash=image_hash(private,rp,ref)
        require((posthash==refhash)==(mode=="clean"),f"visual effect check: {mode}")
        changed[mode]+=int(posthash!=refhash)
        counts[(mode,label)]+=1
        replay_matches+=int(mode=="stale_frame" and prehash==posthash)
    require(counts==Counter({(mode,label):1 for mode in MODES for label in (True,False)}),"fault/outcome balance")
    require([o["sample_id"] for o in obs]==sorted(seen) and seen==set(lookup),"manifest order/join")
    require({p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file()}==files,"unexpected public files")
    require({p.relative_to(private).as_posix() for p in (private/"reference").glob("*") if p.is_file()}==references,"unexpected reference files")
    print(f"SF_FAULT_AUDIT: PASS samples={len(seen)} public_frames=36 private_references=18 changed={sum(changed.values())} replay_rgb_matches={replay_matches}/2")
    print("Pilot only; single action, fixed fixtures. No cross-label equivalence or generalization claim.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    args=parser.parse_args()
    try:
        validate(args.run)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        parser.exit(1,f"SF_FAULT_AUDIT: FAIL {exc}\n")
