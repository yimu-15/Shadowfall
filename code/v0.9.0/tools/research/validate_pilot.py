"""Offline evaluator. Never import this module into inference. Requires Pillow."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from PIL import Image

SCHEMA = "sf-pilot-1"
ALLOWED = {"buy": {"shop_row"}, "equip": {"slot"}, "attack": {"aim_x", "aim_y"}}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(run):
    require((run / "COMPLETE").read_text(encoding="utf-8").strip() == SCHEMA, "incomplete run")
    public = run / "public"
    observations = rows(public / "observations.jsonl")
    truths = rows(run / "private/truth.jsonl")
    metadata = rows(run / "private/run.jsonl")
    require(len(metadata) == 1 and metadata[0]["schema"] == SCHEMA, "metadata schema")
    meta = metadata[0]
    require(meta["count"] == len(observations) == len(truths) == 6, "six completed samples required")
    require(meta["fault_injection"] is False and meta["game_version"] == "0.3.0", "baseline/config mismatch")
    require((meta["width"], meta["height"]) == (960, 540), "capture size")
    by_id = {t["sample_id"]: t for t in truths}
    require(len(by_id) == 6, "duplicate truth IDs")
    seen, expected_files = set(), {"observations.jsonl"}
    counts = Counter()
    distinct = 0
    for o in observations:
        require(set(o) == {"sample_id", "action", "frames"}, "public field leak")
        sid = o["sample_id"]
        require(isinstance(sid, str) and re.fullmatch(r"[0-9a-f]{32}", sid) and sid not in seen and sid in by_id, "invalid/duplicate sample ID")
        seen.add(sid)
        action = o["action"]
        require(set(action) == {"type", "payload"}, "public action field leak")
        kind = action["type"]
        require(kind in ALLOWED and set(action["payload"]) == ALLOWED[kind], "action allowlist")
        target = {"buy": {"shop_row": 0}, "equip": {"slot": 0}, "attack": {"aim_x": 1, "aim_y": 0}}[kind]
        require(action["payload"] == target, "unexpected requested action")
        t = by_id[sid]
        request, truth = t["request"], t["truth"]
        label = truth["true_outcome"]
        require(type(label) is bool and label is t["expected"], "expected vs actual label")
        require(t["fixture"] == request["action_type"] == kind and request["payload"] == action["payload"], "request join")
        require(request["action_id"] == truth["action_id"], "action ID join")
        require(isinstance(truth["state"], dict), "missing authoritative state")
        before, after = t["before"], t["after"]
        if kind == "buy":
            require(after["gold"] - before["gold"] == (-10 if label else 0), "gold delta")
            require(after["potion_count"] - before["potion_count"] == int(label), "potion delta")
        elif kind == "equip":
            require(after["equipped_weapon"] == ("rusted_blade" if label else before["equipped_weapon"]), "equipment state")
            require(after["attack_damage"] - before["attack_damage"] == (3 if label else 0), "attack bonus")
        else:
            delta = sum(e["hp"] for e in t["enemies_before"]) - sum(e["hp"] for e in t["enemies_after"])
            require((delta > 0) == label and (truth["state"]["hit_count"] > 0) == label and t["manual_steps"] == 6, "actual damage/attack label")
        expected_paths = [f"frames/{sid}/pre.png", f"frames/{sid}/post.png"]
        require(o["frames"] == expected_paths and len(t["capture"]) == 2, "frame paths")
        pre, post = t["capture"]
        require(pre["capture_ms"] <= request["timestamp_ms"] <= truth["timestamp_ms"] <= post["capture_ms"], "monotonic timestamp order")
        require(pre["observed_tick"] <= request["tick"] <= truth["tick"] <= post["observed_tick"], "observed tick order")
        for rel, c in zip(expected_paths, t["capture"]):
            expected_files.add(rel)
            path = public / rel
            require(path.resolve().is_relative_to(public.resolve()) and not path.is_symlink(), "unsafe path")
            require(c["path"] == rel and digest(path.read_bytes()) == c["png_sha256"], "PNG hash mismatch")
            with Image.open(path) as img:
                require(img.format == "PNG" and img.size == (960,540) and img.size == (c["width"],c["height"]), "image size/format")
                rgb = img.convert("RGB")
                require(any(lo != hi for lo,hi in rgb.getextrema()), "blank frame")
                require(digest(rgb.tobytes()) == c["rgb_sha256"], "decoded RGB hash mismatch")
        distinct += int(pre["rgb_sha256"] != post["rgb_sha256"])
        counts[(kind,label)] += 1
    require([o["sample_id"] for o in observations] == sorted(seen), "public manifest order")
    require(seen == set(by_id), "unmatched truth")
    require(counts == Counter({(kind,label):1 for kind in ALLOWED for label in (True,False)}), "class balance")
    require({p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file()} == expected_files, "unexpected public files")
    require(distinct == 6, "pre/post visual change missing; inspect real frames")
    print(f"SF_PILOT_AUDIT: PASS samples={len(seen)} frames={len(expected_files)-1} changed={distinct}")
    print("Infrastructure only; not a formal dataset, not an equivalence proof.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        validate(args.run)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"SF_PILOT_AUDIT: FAIL {exc}\n")
