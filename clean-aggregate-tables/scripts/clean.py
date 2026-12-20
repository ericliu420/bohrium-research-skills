"""Offline, dictionary-driven aggregate table cleaning. Python 3.9+."""
import argparse
import csv
import hashlib
import io
import json
import platform
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, getcontext, Inexact, DecimalException
from pathlib import Path

VERSION = "1.0.0"
getcontext().prec = 96
getcontext().traps[Inexact] = True


def check(ok, message):
    if not ok:
        raise ValueError(message)


def once(items):
    obj = {}
    for k, v in items:
        check(k not in obj, "duplicate JSON key: " + k)
        obj[k] = v
    return obj


def read_json(p):
    return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=once,
                      parse_constant=lambda x: check(False, "invalid constant " + x))


def write_json(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def table(p, cols, rows):
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_table(p, cfg):
    s = p.read_bytes().decode(cfg.get("encoding", "utf-8-sig"), errors="strict")
    check("\0" not in s and "\ufffd" not in s, "NUL or replacement character in input")
    reader = csv.reader(io.StringIO(s, newline=""), delimiter=cfg.get("sep", ","), strict=True)
    h = next(reader, [])
    check(h and all(k.strip() for k in h) and len(h) == len(set(h)), "empty or repeated header")
    data = []
    for i, row in enumerate(reader, 1):
        check(len(row) == len(h), f"record {i}: width {len(row)}, expected {len(h)}")
        data.append(dict(zip(h, row)))
    check(data, "no data records")
    return h, data


def norm(x, spec):
    if spec.get("nfkc"):
        x = unicodedata.normalize("NFKC", x)
    if spec.get("strip", True):
        x = x.strip()
    if spec.get("spaces"):
        x = " ".join(x.split())
    if spec.get("casefold"):
        x = x.casefold()
    return spec.get("aliases", {}).get(x, x)


def keypart(x, spec):
    s = norm(x, spec)
    if s in spec.get("missing", []) or not s or (spec.get("allowed") is not None and s not in spec["allowed"]):
        return "", "invalid_key"
    if spec.get("date"):
        try:
            d = datetime.strptime(s, spec["date"])
            if "%z" in spec["date"]:
                d = d.astimezone(timezone.utc)
            s = d.isoformat() if any(f in spec["date"] for f in ("%H", "%I", "%M", "%S", "%z")) else d.date().isoformat()
        except (ValueError, OverflowError):
            return "", "invalid_date"
    return s, ""


def dec(s):
    check(isinstance(s, (str, int)) and not isinstance(s, bool), "use decimal strings in rules")
    x = Decimal(s)
    check(x.is_finite() and abs(x.adjusted()) <= 500 and len(x.as_tuple().digits) <= 96, "decimal limit")
    return x


def compile_rules(cfg, h):
    check(set(cfg) <= {"source", "basis", "encoding", "sep", "key", "fields", "value", "unit",
                       "metric", "duplicates", "rules"}, "unsupported global setting")
    keys = cfg["key"]
    check(isinstance(keys, list) and keys and len(keys) == len(set(keys)), "need unique key field names")
    check(set(cfg.get("fields", {})) <= set(keys), "fields must describe key columns")
    options = {"nfkc", "strip", "spaces", "casefold", "aliases"}
    for f, spec in cfg.get("fields", {}).items():
        check(set(spec) <= options | {"date", "missing", "allowed"}, "unsupported field setting: " + f)
    check(cfg["source"].strip() and cfg["basis"].strip(), "missing source or key evidence")
    check(cfg.get("duplicates", "review") in ("review", "first_equal", "valid_only"), "unknown duplicate rule")
    required = set(keys) | {cfg["value"]}
    for k in ("unit", "metric"):
        if k in cfg:
            required.add(cfg[k])
    check(required <= set(h), "absent columns: " + str(sorted(required - set(h))))
    check(cfg["value"] not in keys and cfg.get("unit") not in keys, "value or unit in key")
    check("metric" not in cfg or cfg["metric"] in keys, "metric must participate in key")
    check(not set(keys) & set(OUT), "rename reserved key columns in adapter")
    check(cfg["rules"] and ("metric" in cfg or set(cfg["rules"]) == {"*"}), "need metric or a single * rule")
    for name, rule in cfg["rules"].items():
        for prop in ("number", "unit_text"):
            check(set(rule.get(prop, {})) <= options, "unsupported setting " + prop)
        check(name and rule["ref"].strip() and rule["units"], "incomplete rule: " + name)
        check(set(rule) <= {"ref", "units", "target", "min", "max", "integer", "missing", "number",
                            "unit_text", "decimal", "warn_min", "warn_max", "pattern", "suffix"},
              "unsupported metric option in " + name)
        check(isinstance(rule["target"], str), "target unit must be text")
        check(rule.get("decimal", ".") in [".", ","], "bad decimal mark")
        if "pattern" in rule:
            re.compile(rule["pattern"])
        for a, b in (("min", "max"), ("warn_min", "warn_max")):
            if a in rule:
                dec(rule[a])
            if b in rule:
                dec(rule[b])
            if a in rule and b in rule:
                check(dec(rule[a]) <= dec(rule[b]), "inverted limits")
        for u, pair in rule["units"].items():
            check(len(pair) == 2 and isinstance(pair, list) and dec(pair[0]) != 0, "bad scale: " + u)
            dec(pair[1])
        check(all(isinstance(s, str) and s and "|" not in s for s in rule.get("missing", {}).values()), "bad reason")


OUT = ["_record", "_metric", "_value", "_unit", "_status", "_reason", "_warning", "_duplicate", "_linked"]
EXTRA = ["raw_value", "raw_unit", "token", "unit_token", "factor", "offset", "candidate",
         "rule_ref", "key_changes", "raw_record"]
NUM = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


def measure(row, rule):
    if rule is None:
        return "unknown_metric"
    row["rule_ref"] = rule["ref"]
    v = row["token"] = norm(row["raw_value"], rule.get("number", {}))
    u = row["unit_token"] = norm(row["raw_unit"], rule.get("unit_text", {}))
    if v in rule.get("missing", {}):
        return "missing/" + rule["missing"][v]
    if not v:
        return "missing/blank"
    if v.startswith(("<", ">", "≤", "≥")):
        return "qualified_value"
    if rule.get("suffix"):
        for tag in sorted(rule["units"], key=len, reverse=True):
            if tag and v.endswith(tag):
                stem = v[:-len(tag)].rstrip()
                if NUM.fullmatch(stem.replace(",", ".") if rule.get("decimal") == "," else stem):
                    if u and u != tag:
                        return "unit_disagreement"
                    u = row["unit_token"] = tag
                    v = row["token"] = stem
                    break
        if v in rule.get("missing", {}):
            return "missing/" + rule["missing"][v]
    if "pattern" in rule and not re.fullmatch(rule["pattern"], v):
        return "bad_format"
    if rule.get("decimal") == ",":
        if "." in v:
            return "bad_format"
        v = v.replace(",", ".")
    if not NUM.fullmatch(v):
        return "bad_number"
    if u not in rule["units"]:
        return "unknown_unit"
    f, o = rule["units"][u]
    row.update(factor=str(f), offset=str(o))
    try:
        y = dec(v) * dec(f) + dec(o)
        row["candidate"] = format(y, "f")
    except (ValueError, DecimalException, OverflowError):
        return "precision_limit"
    if "min" in rule and y < dec(rule["min"]):
        return "below_min"
    if "max" in rule and y > dec(rule["max"]):
        return "above_max"
    if rule.get("integer") and y != y.to_integral_value():
        return "non_integer"
    if (("warn_min" in rule and y < dec(rule["warn_min"])) or
            ("warn_max" in rule and y > dec(rule["warn_max"]))):
        row["_warning"] = "check_range"
    row.update(_value=row["candidate"], _unit=rule["target"])
    return ""


def transform(cfg, data):
    keys = cfg["key"]
    group = defaultdict(list)
    ledger = []
    for i, raw in enumerate(data, 1):
        row = dict.fromkeys(OUT + EXTRA, "")
        row.update(_record=str(i), raw_value=raw[cfg["value"]], raw_unit=raw[cfg["unit"]] if "unit" in cfg else "",
                   raw_record=json.dumps(raw, ensure_ascii=False))
        changes, bad = {}, []
        for k in keys:
            row[k], why = keypart(raw[k], cfg.get("fields", {}).get(k, {}))
            if why:
                bad.append(why + "/" + k)
            if row[k] != raw[k]:
                changes[k] = [raw[k], row[k]]
        row["key_changes"] = json.dumps(changes, ensure_ascii=False)
        row["_metric"] = row[cfg["metric"]] if "metric" in cfg else "*"
        issue = measure(row, cfg["rules"].get(row["_metric"]))
        if not bad:
            group[tuple(row[k] for k in keys)].append(row)
        if issue:
            bad.append(issue)
        row["_reason"] = "|".join(bad)
        row["_status"] = "held" if bad else "kept"
        if bad:
            row["_value"] = row["_unit"] = ""
        ledger.append(row)
    policy = cfg.get("duplicates", "review")
    for members in group.values():
        if len(members) == 1:
            continue
        good = [r for r in members if r["_status"] == "kept"]
        variants = {(Decimal(r["_value"]), r["_unit"]) for r in good}
        kind = ("conflict" if len(variants) > 1 else "incomplete" if len(good) < len(members)
                else "exact" if len({r["raw_record"] for r in members}) == 1 else "equivalent")
        keep_one = (len(variants) == 1 and
                    (policy == "valid_only" or (policy == "first_equal" and len(good) == len(members))))
        for r in members:
            r["_duplicate"] = kind
            r["_linked"] = good[0]["_record"] if keep_one else members[0]["_record"]
        for r in good:
            if keep_one and r is good[0]:
                continue
            if keep_one:
                r.update(_status="duplicate", _reason="same_measurement")
            else:
                r.update(_status="held", _reason="review/" + kind)
            r["_value"] = r["_unit"] = ""
    return ledger


def count(rows, key):
    return dict(sorted(Counter(r[key] for r in rows if r[key]).items()))


def report(a, kept, held, keys, headers):
    ids = {r["_record"] for r in a}
    check(ids == set(map(str, range(1, len(a) + 1))), "record numbering")
    check(len(kept) + len(held) == len(a), "row conservation")
    check(len({tuple(r[k] for k in keys) for r in kept}) == len(kept), "nonunique cleaned key")
    index = {r["_record"]: r for r in kept + held}
    check(set(index) == ids, "lost or repeated record")
    for r in a:
        q = index[r["_record"]]
        check(all(q[k] == r[k] for k in q), "audit mismatch " + r["_record"])
        check(bool(r["_value"]) == (r["_status"] == "kept"), "invalid result status")
        if r["_duplicate"]:
            anchor = index[r["_linked"]]
            check(all(anchor[k] == r[k] for k in keys), "cross-key duplicate")
        if r["_status"] == "duplicate":
            check(anchor["_status"] == "kept" and Decimal(anchor["_value"]) == Decimal(r["candidate"]),
                  "invalid collapse")
    by_metric = defaultdict(list)
    raw = [json.loads(r["raw_record"]) for r in a]
    for r in a:
        by_metric[r["_metric"]].append(r)
    stats = {}
    for m, rows in by_metric.items():
        reasons = Counter(code for r in rows for code in r["_reason"].split("|") if code)
        nmiss = sum(n for reason, n in reasons.items() if reason.startswith("missing/"))
        stats[m] = dict(n=len(rows), status=count(rows, "_status"), reasons=dict(reasons),
                        missing=nmiss, missing_rate=nmiss/len(rows), warnings=count(rows, "_warning"),
                        parses=sum(bool(r["candidate"]) for r in rows),
                        rescaled=sum(bool(r["candidate"]) and (dec(r["factor"]) != 1 or dec(r["offset"]) != 0)
                                     for r in rows),
                        unit_relabels=sum(r["_status"] == "kept" and r["raw_unit"] != r["_unit"] for r in rows),
                        duplicate_rows=count(rows, "_duplicate"))
    return dict(records=len(a), kept=len(kept), exceptions=len(held), status=count(a, "_status"),
                duplicate_groups=dict(Counter(r["_duplicate"] for r in a if r["_record"] == r["_linked"])),
                fields={k: dict(raw_blank=sum(not r[k].strip() for r in raw),
                                distinct_raw=len({r[k] for r in raw}),
                                key_changes=sum(k in json.loads(r["key_changes"]) for r in a))
                        for k in headers}, metrics=stats)


def verify(out):
    manifest = read_json(out / "manifest.json")
    for f, sha in manifest["sha256"].items():
        check(digest(out / f) == sha, "hash mismatch: " + f)
    cfg = read_json(out / "rules.json")
    h, data = load_table(out / "source.dat", cfg)
    compile_rules(cfg, h)
    tables = []
    for file, cols in (("audit", OUT + EXTRA), ("clean", OUT), ("exceptions", OUT + EXTRA)):
        with (out / (file + ".csv")).open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            check(reader.fieldnames == cfg["key"] + cols, "schema mismatch " + file)
            tables.append(list(reader))
    a, kept, held = tables
    check(a == transform(cfg, data), "replay differs")
    check(all(r["_status"] == "kept" for r in kept) and
          all(r["_status"] != "kept" for r in held), "partition mismatch")
    actual = report(a, kept, held, cfg["key"], h)
    check(actual == read_json(out / "quality.json"), "report mismatch")
    return actual


def run(source, rules, out):
    check(not out.exists(), "use a new output directory")
    cfg = read_json(rules)
    h, data = load_table(source, cfg)
    compile_rules(cfg, h)
    audit = transform(cfg, data)
    keys = cfg["key"]
    kept = [{k: r[k] for k in keys + OUT} for r in audit if r["_status"] == "kept"]
    held = [r for r in audit if r["_status"] != "kept"]
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        d = Path(tmp) / "stage"
        d.mkdir()
        for p, name in ((source, "source.dat"), (rules, "rules.json"), (Path(__file__), "clean.py")):
            shutil.copyfile(p, d / name)
        table(d / "clean.csv", keys + OUT, kept)
        table(d / "exceptions.csv", keys + OUT + EXTRA, held)
        table(d / "audit.csv", keys + OUT + EXTRA, audit)
        write_json(d / "quality.json", report(audit, kept, held, keys, h))
        write_json(d / "manifest.json", dict(version=VERSION, python=platform.python_version(),
                   source_name=source.name, source=cfg["source"], created_utc=datetime.now(timezone.utc).isoformat(),
                   sha256={p.name: digest(p) for p in sorted(d.iterdir())}))
        result = verify(d)
        d.rename(out)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("source", type=Path)
    r.add_argument("rules", type=Path)
    for p in (r, sub.add_parser("verify")):
        p.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        res = run(args.source, args.rules, args.out) if args.cmd == "run" else verify(args.out)
        print(json.dumps({"operation": args.cmd, "checks": "passed", "records": res["records"],
                          "kept": res["kept"], "exceptions": res["exceptions"]}))
    except (OSError, ValueError, KeyError, TypeError, csv.Error, DecimalException, LookupError, AttributeError,
            re.error, OverflowError) as exc:
        print(json.dumps({"operation": args.cmd, "checks": "failed", "error": type(exc).__name__,
                          "detail": str(exc)}), file=sys.stderr)
        sys.exit(2)
