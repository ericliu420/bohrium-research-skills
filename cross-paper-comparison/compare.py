"""Audit an evidence matrix; never pool, infer missing values or invent equivalences."""
import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path
import hashlib
import json
import re

GATES = ["task", "metric", "units", "material", "pollutant", "budget", "dataset",
         "condition", "baseline", "method"]
COLUMNS = GATES + ["value", "conclusion", "limitation"]
MISSING = ["not_reported", "unavailable", "unclear", "source_conflict", "irrelevant"]


def require(test, msg):
    if not test:
        raise ValueError(msg)


def text(x):
    return isinstance(x, str) and bool(x.strip())


def ident(x):
    return text(x) or type(x) is int


def unique(items):
    result = {}
    for k, v in items:
        require(k not in result, "duplicate JSON key " + k)
        result[k] = v
    return result


def cite(ref, doc, src):
    pid = ref["paragraph_id"]
    require(ident(pid) and pid in src, "unknown paragraph " + repr((doc, pid)))
    full, q = src[pid], ref.get("quote", src[pid])
    require(text(q), "empty quotation")
    i = ref.get("start", full.find(q))
    require(type(i) is int and i >= 0 and full.startswith(q, i), "quote mismatch")
    if "start" not in ref:
        require(full.find(q, i + 1) < 0, "repeated quote requires start")
    return {"source_document_id": doc, "paragraph_id": pid, "quote": q,
            "start": i, "end": i + len(q)}


def cell(x, field, doc, src):
    if isinstance(x, list):
        require(len(x) in (2, 3), "use [raw, paragraph_id, optional quote]")
        x = {"raw": x[0], "evidence": [{"paragraph_id": x[1],
             **({"quote": x[2]} if len(x) == 3 else {})}]}
    status = x.get("status", "reported")
    refs = [cite(r, doc, src) for r in x.get("evidence", [])]
    result = {"status": status, "evidence": refs}
    if status in MISSING:
        require(text(x.get("reason")) and x.get("raw") is None and x.get("key") is None,
                "explain unresolved cell without imputing data")
        if status == "source_conflict":
            require(len(refs) >= 2, "cite each incompatible report")
        if status == "not_reported":
            require(src, "unavailable document cannot establish absence")
        return dict(result, reason=x["reason"])
    if status == "not_applicable":
        require(text(x.get("reason")) and x.get("raw") is None and refs and field in GATES,
                "justify inapplicability from the study design")
        return dict(result, reason=x["reason"])
    require(status == "reported" and text(x.get("raw")), "invalid status or raw text")
    raw = x["raw"]
    require(any(raw in ref["quote"] for ref in refs), "raw text absent from quoted evidence")
    if field == "value" and re.fullmatch(r"\d+(?:\.\d+)?", raw):
        # Check against the original paragraph, even when the quote was clipped.
        matches = []
        for ref in refs:
            s = src[ref["paragraph_id"]]
            for m in re.compile(re.escape(raw)).finditer(s, ref["start"], ref["end"]):
                if not re.search(r"[\d+−\-]$", s[:m.start()]) \
                        and not re.search(r"\d[.,]$", s[:m.start()]) \
                        and not re.match(r"\d|[.,]\d|[Ee][+\-]?\d", s[m.end():]):
                    matches.append(True)
        require(matches, "number appears to be a fragment")
    key = x.get("key", raw)
    require(text(key), "invalid normalized key")
    if key != raw:
        require(text(x.get("basis")) and field not in ("value", "units"),
                "justify alias; keep values and units literal")
    return dict(result, raw=raw, key=key, basis=x.get("basis"))


def compare(a, b, gates):
    blocked, gaps, matched, excluded = [], [], [], []
    for field in gates:
        left, right = a["cells"][field], b["cells"][field]
        if left["status"] in MISSING or right["status"] in MISSING:
            gaps.append(field)
        elif left["status"] == right["status"] == "not_applicable":
            excluded.append(field)
        elif left["status"] == right["status"] and left.get("key") == right.get("key"):
            matched.append(field)
        else:
            blocked.append(field)
    flags = []
    if a["source_document_id"] == b["source_document_id"] or a["study_id"] == b["study_id"]:
        flags.append("shared_study")
    if any(r["cells"]["value"]["status"] != "reported" for r in (a,b)):
        flags.append("unresolved_value")
    if any(r["cells"]["conclusion"]["status"] == "source_conflict" for r in (a,b)):
        flags.append("disputed_claim")
    status = ("different_scope" if blocked else "incomplete" if gaps
              else "review_only" if flags else "aligned_candidate")
    pair = {"rows": [a["row_id"], b["row_id"]], "status": status, "mismatch": blocked,
            "unknown": gaps, "matched": matched, "both_inapplicable": excluded, "flags": flags}
    da, db = a.get("direction"), b.get("direction")
    if da and db and da != db:
        pair["direction_check"] = ("review_opposite_signs" if status == "aligned_candidate"
                                   else "different_signs_do_not_imply_conflict")
    elif da and db:
        pair["direction_check"] = "same_sign_only"
    return pair


def audit(data):
    require(ident(data.get("case_id")) and text(data.get("question")), "missing case or question")
    extra = data.get("extra_gates", [])
    require(isinstance(extra, list) and all(text(x) for x in extra)
            and len(set(COLUMNS + extra)) == len(COLUMNS + extra), "bad extra_gates")
    gates = GATES + extra
    docs, counts = {}, Counter()
    for d in data["documents"]:
        did = d["source_document_id"]
        require(ident(did) and did not in docs, "invalid or duplicate document")
        docs[did] = {}
        for p in d["paragraphs"]:
            pid = p["paragraph_id"]
            require(ident(pid) and pid not in docs[did] and text(p["text"]), "bad paragraph")
            docs[did][pid] = p["text"]
    require(docs, "empty corpus inventory")
    matrix, ids = [], set()
    for row in data["rows"]:
        rid, did = row["row_id"], row["source_document_id"]
        require(ident(rid) and rid not in ids and did in docs and ident(row["study_id"]),
                "invalid row or study " + repr(rid))
        ids.add(rid)
        require(set(row["cells"]) == set(COLUMNS + extra), "columns mismatch in " + str(rid))
        require(text(row.get("binding")), "explain within-row alignment")
        cells = {}
        for name, x in row["cells"].items():
            try:
                cells[name] = cell(x, name, did, docs[did])
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                raise ValueError(f"{rid}.{name}: {exc}") from exc
        if "direction" in row:
            require(row["direction"] in ["increase","decrease"] and text(row.get("direction_basis"))
                    and cells["conclusion"]["status"] == "reported", "unsupported direction")
        counts[did] += 1
        matrix.append(dict(row, cells=cells))
    require(set(counts) == set(docs), "document omitted from matrix")
    pairs = [compare(a, b, gates) for a,b in combinations(matrix, 2)]
    return {"case_id": data["case_id"], "question": data["question"], "gates": gates,
            "columns": COLUMNS + extra, "matrix": matrix, "pairs": pairs,
            "pair_counts": dict(Counter(p["status"] for p in pairs)),
            "document_counts": [{"source_document_id": k, "rows": v} for k,v in counts.items()],
            "single_document": len(docs) < 2, "automatic_pooling": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    try:
        require(args.ledger.resolve() != args.output.resolve(), "output must differ from input")
        raw = args.ledger.read_bytes()
        result = audit(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique))
        result["ledger_sha256"] = hashlib.sha256(raw).hexdigest()
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
                               + "\n", encoding="utf-8")
        print(result["pair_counts"])
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
