"""Read-only evaluator for exact RGB equivalence. Private inputs are evaluator-only."""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image
from validate_pilot import require, rows, digest
from validate_fault import image_hash

SCHEMA = "sf-equivalence-pilot-1"
GOLD = (20, 40, 60)
TOTALS = (5, 10)
ACTION = {"type": "buy", "payload": {"shop_row": 0}}
ID = re.compile(r"[0-9a-f]{32}")
MASK = (552, 336, 840, 380)  # logical rect * 2, half-open pixel box


def expected_bag(total, positive):
    q = ([2, 3] + [5] * (total // 5 - 1)) if positive else [5] * (total // 5)
    return ["health_potion"] * len(q) + ["rusted_blade"] * (12-len(q)), q + [1] * (12-len(q))


def rgb(base, path, record):
    image_hash(base, path, record)  # verify exact PNG and decoded RGB hash, dimensions, nonblank
    with Image.open(base / path) as im:
        return im.convert("RGB")


def equal_outside_mask(a, b):
    x0, y0, x1, y1 = MASK
    regions = ((0, 0, 960, y0), (0, y1, 960, 540), (0, y0, x0, y1), (x1, y0, 960, y1))
    return all(a.crop(r).tobytes() == b.crop(r).tobytes() for r in regions)


def bayes_bound(groups):
    n = sum(sum(c.values()) for c in groups.values())
    require(n > 0, "empty equivalence groups")
    errors = sum(min(c[True], c[False]) for c in groups.values())
    return errors, errors / n


def validate(run):
    require((run / "COMPLETE").read_text(encoding="utf-8").strip() == SCHEMA, "missing completion marker")
    public, private = run / "public", run / "private"
    obs, truth, metadata = rows(public / "observations.jsonl"), rows(private / "truth.jsonl"), rows(private / "run.jsonl")
    require(len(metadata) == 1, "metadata count")
    m = metadata[0]
    require(m["schema"] == SCHEMA and m["game_version"] == "0.3.0" and m["fixture"] == "ending_adventure" and m["mode"] == "masked_eligibility_own_pre_replay" and m["fault_injection"] is True, "protocol mismatch")
    require((m["width"], m["height"], m["count"], m["pairs"]) == (960,540,12,6) and len(obs)==len(truth)==12, "run counts")
    lookup = {t["sample_id"]: t for t in truth}
    require(len(lookup)==12,"duplicate truth IDs")
    seen, files, refs = set(), {"observations.jsonl"}, {"truth.jsonl","run.jsonl"}
    pairs, groups = defaultdict(list), defaultdict(Counter)
    contexts = Counter()
    for o in obs:
        require(set(o)=={"sample_id","action","frames"} and o["action"]==ACTION,"public schema/action leak")
        sid = o["sample_id"]
        require(isinstance(sid,str) and ID.fullmatch(sid) and sid not in seen and sid in lookup,"sample ID")
        seen.add(sid)
        t = lookup[sid]
        pid = t["pair_id"]
        require(isinstance(pid,str) and ID.fullmatch(pid),"pair ID")
        context = t["context"]
        require(set(context)=={"gold","potion_total"},"context fields")
        gold,total = context["gold"],context["potion_total"]
        require(gold in GOLD and total in TOTALS,"context values")
        req,tr = t["request"],t["truth"]
        label = tr["true_outcome"]
        require(type(label) is bool and label is t["expected"],"actual label")
        require(req["action_type"]=="buy" and req["payload"]==ACTION["payload"] and req["action_id"]==tr["action_id"],"event join")
        before,commit,after = t["before"],t["committed"],t["after"]
        items, quantities = expected_bag(total,label)
        require(before["gold"]==gold and before["potion_count"]==total and before["inventory_items"]==items and before["inventory_quantities"]==quantities,"legal hidden bag fixture")
        expected = dict(before)
        if label:
            expected.update(gold=gold-10,potion_count=total+1,inventory_quantities=[3]+quantities[1:])
        require(commit==expected and after==commit,"wrong transaction or fault mutated state")
        require(tr["state"]["gold_delta"]==(-10 if label else 0) and tr["state"]["transaction_item_id"]=="health_potion" and all(tr["state"].get(k)==v for k,v in commit.items()),"truth transfer")
        require(t["rng_before"]==t["rng_committed"]==t["rng_after"] and len(t["rng_after"])==3 and all(isinstance(x,str) and re.fullmatch(r"-?\d+",x) for x in t["rng_after"]),"RNG changed")
        paths=[f"frames/{sid}/pre.png",f"frames/{sid}/post.png"]
        rp=[f"reference/{sid}_pre.png",f"reference/{sid}_post.png"]
        require(o["frames"]==paths and len(t["capture"])==len(t["references"])==2,"frame path/count")
        pre,post=t["capture"]
        cp,cz=t["references"]
        for key,event_key in (("capture_ms","timestamp_ms"),("observed_tick","tick")):
            require(cp[key]<=pre[key]<=req[event_key]<=tr[event_key]<=cz[key]<=post[key],"time/tick order")
        files.update(paths); refs.update(rp)
        a,b = (rgb(public,p,r) for p,r in zip(paths,(pre,post)))
        clean_a,clean_b = (rgb(private,p,r) for p,r in zip(rp,(cp,cz)))
        require(a.tobytes()==b.tobytes(),"own-frame replay not exact")
        require(clean_a.tobytes()!=a.tobytes() and equal_outside_mask(clean_a,a),"pre mask missing or modifies outside declared ROI")
        require(clean_b.tobytes()!=b.tobytes(),"post fault not visible")
        key=(json.dumps(o["action"],sort_keys=True),a.tobytes(),b.tobytes())
        groups[key][label]+=1
        # Keep clean reference bytes for exact contrast (not public inference).
        pairs[pid].append((label,(gold,total),key,clean_a.tobytes(),clean_b.tobytes(),before,t["rng_before"]))
        contexts[(gold,total,label)]+=1
    require(len(pairs)==6 and not (set(pairs)&seen),"pair count/ID overlap")
    for pid, members in pairs.items():
        require(len(members)==2 and {m[0] for m in members}=={True,False},f"pair label balance {pid}")
        a,b=members
        require(a[1]==b[1] and a[2]==b[2],f"cross-label observation mismatch {pid}")
        require(a[3]!=b[3] and a[4]!=b[4],f"clean contrasts absent {pid}")
        require(a[6]==b[6],f"pair RNG mismatch {pid}")
        require({k:v for k,v in a[5].items() if k not in {"inventory_items","inventory_quantities"}}=={k:v for k,v in b[5].items() if k not in {"inventory_items","inventory_quantities"}},"hidden precondition differs outside bag allocation")
    require(contexts==Counter({(g,t,y):1 for g in GOLD for t in TOTALS for y in (True,False)}),"context coverage")
    require([o["sample_id"] for o in obs]==sorted(seen) and seen==set(lookup),"manifest order/join")
    require({p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file()}==files,"unexpected public files")
    require({p.relative_to(private).as_posix() for p in private.rglob("*") if p.is_file()}==refs,"unexpected private files")
    errors,bound=bayes_bound(groups)
    require(errors==6 and bound==0.5,"unexpected balanced equivalence bound")
    print(f"SF_EQ_AUDIT: PASS pairs={len(pairs)} samples={len(seen)} exact_pairs={len(pairs)} replay_matches={len(seen)} public_frames=24 private_references=24 groups={len(groups)} empirical_bayes_error={bound:.6f}")
    print("Controlled RGB-only equivalence pilot; not a population estimate, natural fault frequency, or generalization claim.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    args=parser.parse_args()
    try:
        validate(args.run)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        parser.exit(1,f"SF_EQ_AUDIT: FAIL {exc}\n")
