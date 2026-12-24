"""Offline, advisory handoff checker. No credentials, network or execution."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA = "ov-handoff/1"
HEX = re.compile(r"[0-9a-f]{64}")
MODES = {"observed", "synthetic"}
DECISIONS = {"confirm", "object", "blocked"}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def nonempty(x):
    return isinstance(x, str) and bool(x.strip())

def exact_keys(obj, names, label):
    require(isinstance(obj, dict) and set(obj) == set(names.split()), f"invalid {label} fields")

def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result

def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)

def digest(path):
    h = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            size += len(chunk)
            h.update(chunk)
    return {"bytes": size, "sha256": h.hexdigest()}

def valid_ref(ref):
    exact_keys(ref, "bytes sha256", "artifact")
    require(type(ref["bytes"]) is int and ref["bytes"] >= 0, "invalid byte length")
    require(isinstance(ref["sha256"], str) and HEX.fullmatch(ref["sha256"]), "invalid SHA-256")

def make_record(path, task, version, scope, reviewers, next_step, mode):
    record = dict(schema=SCHEMA, task=task, version=version, scope=scope,
                  mode=mode, artifact=digest(path), reviewers=reviewers,
                  next_step=next_step, reviews=[])
    validate(record)
    return record

def validate(r):
    exact_keys(r, "schema task version scope mode artifact reviewers next_step reviews", "record")
    require(r["schema"] == SCHEMA, "unsupported schema")
    require(all(nonempty(r[k]) for k in ("task", "version", "scope", "next_step")), "empty required field")
    require(isinstance(r["mode"], str) and r["mode"] in MODES, "invalid mode")
    valid_ref(r["artifact"])
    require(isinstance(r["reviewers"], list) and r["reviewers"] and
            all(nonempty(x) for x in r["reviewers"]), "invalid reviewer list")
    require(len(set(r["reviewers"])) == len(r["reviewers"]), "duplicate reviewer")
    require(isinstance(r["reviews"], list), "invalid reviews")
    for v in r["reviews"]:
        exact_keys(v, "id reviewer task version scope mode artifact decision reason", "review")
        require(all(nonempty(v[k]) for k in ("id", "reviewer", "task", "version", "scope", "reason")), "empty review field")
        require(isinstance(v["mode"], str) and v["mode"] in MODES, "invalid review mode")
        require(isinstance(v["decision"], str) and v["decision"] in DECISIONS, "invalid decision")
        if v["decision"] == "confirm":
            valid_ref(v["artifact"])
        elif v["artifact"] is not None:
            valid_ref(v["artifact"])
    return r

def check(record, artifact_path):
    r = validate(record)
    result = {"task": r["task"], "version": r["version"], "scope": r["scope"],
              "mode": r["mode"], "identity_verified": False, "execution_allowed": False,
              "next_step": r["next_step"]}
    try:
        actual = digest(artifact_path)
    except OSError:
        return dict(result, status="BLOCKED", reason="artifact unavailable", confirmed=[])
    if actual != r["artifact"]:
        return dict(result, status="MISMATCH", reason="artifact bytes differ", confirmed=[])
    seen, claims, problems = {}, {}, []
    for v in r["reviews"]:
        if v["id"] in seen:
            if v != seen[v["id"]]:
                problems.append("review ID collision")
            continue
        seen[v["id"]] = v
        if any(v[k] != r[k] for k in ("task", "version", "scope", "mode")):
            problems.append("review outside exact context")
            continue
        if v["reviewer"] not in r["reviewers"]:
            problems.append("unexpected reviewer")
            continue
        if v["decision"] == "confirm" and v["artifact"] != actual:
            problems.append("confirmation refers to different bytes")
            continue
        # Repeated identical decisions (different event IDs) count once.
        key = v["reviewer"]
        claim = (v["decision"], v["artifact"], v["reason"])
        if key in claims and claims[key] != claim:
            problems.append("inconsistent records for one reviewer")
        else:
            claims[key] = claim
    confirmed = sorted(k for k, v in claims.items() if v[0] == "confirm")
    missing = sorted(set(r["reviewers"]) - set(confirmed))
    if problems:
        status = "CONFLICT"
    elif any(v[0] == "object" for v in claims.values()):
        status = "OBJECTED"
    elif missing:
        status = "PENDING"
    else:
        status = "SYNTHETIC_REVIEW_COMPLETE" if r["mode"] == "synthetic" else "REVIEW_RECORDS_COMPLETE"
    return dict(result, status=status, confirmed=confirmed, missing=missing,
                problems=sorted(set(problems)), actual=actual)

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    p = sub.add_parser("freeze", help="print a new manifest with an exact byte digest")
    p.add_argument("artifact")
    for name in ("task", "version", "scope", "next-step"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--reviewer", action="append", required=True)
    p.add_argument("--mode", choices=sorted(MODES), default="synthetic")
    p = sub.add_parser("check", help="check the manifest against actual local bytes")
    p.add_argument("record")
    p.add_argument("artifact")
    args = cli.parse_args(argv)
    try:
        if args.command == "freeze":
            out = make_record(args.artifact, args.task, args.version, args.scope,
                              args.reviewer, args.next_step, args.mode)
            rc = 0
        else:
            out = check(load_json(args.record), args.artifact)
            rc = 0 if out["status"] in {"REVIEW_RECORDS_COMPLETE", "SYNTHETIC_REVIEW_COMPLETE"} else 1
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return rc
    except (OSError, ValueError, TypeError) as e:
        print(json.dumps({"status": "INVALID", "reason": str(e), "execution_allowed": False}))
        return 2

if __name__ == "__main__":
    sys.exit(main())
