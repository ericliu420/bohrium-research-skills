"""Replay a prospective search and audit bounded novelty claims. Python 3.9+."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import unicodedata


def must(ok, msg):
    if not ok:
        raise ValueError(msg)


def txt(s):
    return isinstance(s, str) and bool(s.strip())


def ident(x):
    return txt(x) or type(x) is int


def index(rows, key):
    d = {}
    for r in rows:
        k = r[key]
        must(ident(k) and k not in d, "duplicate or invalid " + key)
        d[k] = r
    return d


def norm(x):
    return " ".join(unicodedata.normalize("NFKC", x).casefold().split())


def validate(p):
    must(ident(p["case_id"]), "case_id missing")
    for k in ("question", "scope", "include", "exclude", "falsifier", "baseline"):
        must(txt(p[k]), "supply " + k)
    must(p["queries"] and p["features"] and p["claims"], "empty protocol")
    for q in index(p["queries"], "query_id").values():
        must(q["groups"] and all(isinstance(g, list) and g and all(txt(t) for t in g)
                                  for g in q["groups"]), "empty search terms")
    must(all(txt(k) and txt(v) for k, v in p["features"].items()), "feature definitions")
    for c in index(p["claims"], "claim_id").values():
        f = c["needs"]
        must(txt(c["statement"]) and txt(c["kind"]) and isinstance(f, list) and f
             and len(set(f)) == len(f) and set(f) <= p["features"].keys(), "bad claim")


def lookup(p, corpus):
    must(corpus["case_id"] == p["case_id"], "wrong corpus")
    docs = index(corpus["sources"], "source_document_id")
    records = index(corpus["records"], "record_id")
    bydoc = {k: [] for k in docs}
    for k, r in records.items():
        must(r["source_document_id"] in docs and isinstance(r["search_text"], str),
             "record mapping " + repr(k))
        bydoc[r["source_document_id"]].append(k)
    searches = []
    for q in p["queries"]:
        matches = []
        for rid, r in records.items():
            s = norm(r["search_text"])
            found = [[x for x in g if norm(x) in s] for g in q["groups"]]
            if all(found):
                matches.append({"record_id": rid, "matched": found})
        searches.append({"query_id":q["query_id"], "matches":matches, "count":len(matches)})
    return docs, records, bydoc, searches


def cite(ref, docs, expected=None):
    sid, pid, q = ref[:3]
    must(len(ref) in (3,4) and txt(q) and sid in docs
         and (expected is None or expected == sid), "wrong document or citation")
    item = index(docs[sid]["passages"], "paragraph_id")[pid]
    s = item["text"]
    start = ref[3] if len(ref) == 4 else s.find(q)
    must(type(start) is int and start >= 0 and s.startswith(q, start), "quotation mismatch")
    must(len(ref) == 4 or s.find(q, start+1) < 0, "repeated quote needs zero-based start")
    return {"source_document_id":sid, "paragraph_id":pid, "quote":q, "start":start,
            "locator":item.get("locator")}


def assess(c, matrix):
    needs = set(c["needs"])
    overlap, unknowns, shared, full, tensions = {}, [], [], [], []
    for doc, r in matrix.items():
        if r["decision"] == "exclude":
            continue
        marks = r["marks"]
        found = {f for f in needs if marks[f]["state"] == "exists"}
        overlap[doc] = found
        if r["decision"] == "uncertain" or any(marks[f]["state"] == "unknown" for f in needs):
            unknowns.append(doc)
        if any(marks[f]["state"] == "counter" for f in needs):
            tensions.append(doc)
        if found == needs:
            if r["decision"] == "include" and c["claim_id"] in r["joint"]:
                full.append(doc)
            else:
                shared.append(doc)
    front = [{"id":d,"overlap":sorted(f),"check_remaining":sorted(needs-f)}
             for d,f in overlap.items() if f and not any(f < other for other in overlap.values())]
    union = set().union(*overlap.values())
    if full:
        tag = "prior_joint_evidence"
    elif shared:
        tag = "verify_joint_context"
    elif unknowns or not overlap:
        tag = "unresolved"
    elif union == needs:
        tag = "components_found_separately"
    else:
        tag = "not_demonstrated_in_scope"
    return dict(c, screening_flag=tag, joint_precedents=full, co_mentions_to_verify=shared,
                maximal_overlaps=front, counter_sources=tensions,
                uncertain_sources=unknowns, features_without_positive_match=sorted(needs-union))


def feasibility(rows, docs):
    checks = []
    for r in index(rows,"constraint_id").values():
        must(txt(r["basis"]) and txt(r["fallback"]), "state basis and fallback")
        refs = [cite(e, docs) for e in r.get("refs", [])]
        basis = r["basis_type"]
        must(basis in ("scenario", "source", "assumption", "unknown"), "bad basis type")
        must(basis not in ("source","scenario") or refs, "unanchored condition")
        status = "verify"
        if r.get("terms") is not None:
            must(txt(r["unit"]) and isinstance(r["terms"], list) and r["terms"], "need unit and terms")
            costs = [Decimal(str(x)) for x in r["terms"]]
            cap = Decimal(str(r["cap"]))
            must(all(t.is_finite() and t >= 0 for t in costs+[cap]), "invalid quantity")
            margin = cap-sum(costs)
            status = "over_cap" if margin < 0 else "within_cap"
            r = dict(r, margin=str(margin))
        checks.append(dict(r, references=refs, arithmetic=status,
                           conditional=basis in ("assumption","unknown")))
    return checks


def review(p, corpus, note):
    docs, records, groups, searches = lookup(p, corpus)
    scenarios = index(corpus.get("scenarios", []), "source_document_id")
    must(not set(docs).intersection(scenarios), "scenario and paper IDs must differ")
    must(note["case_id"] == p["case_id"], "wrong case_id")
    log = index(note["screening"], "record_id")
    must(log.keys()==records.keys(), "record-level screening incomplete")
    for row in log.values():
        must(txt(row["reason"]) and row["decision"] in ("include","exclude","uncertain","duplicate"),
             "screening needs reason")
        if row["decision"] == "duplicate":
            other = row["duplicate_of"]
            must(log[other]["decision"] != "duplicate" and
                 records[other]["source_document_id"] == records[row["record_id"]]["source_document_id"],
                 "invalid duplicate link")
    matrix = index(note["reviews"], "source_document_id")
    must(matrix.keys()==docs.keys(), "missing document review")
    claims = index(p["claims"], "claim_id")
    for sid, r in matrix.items():
        must(txt(r["reason"]) and r["decision"] in ("include","exclude","uncertain"), "document disposition")
        r["record_ids"] = groups[sid]
        if r["decision"] == "exclude":
            continue
        must(r["marks"].keys()==p["features"].keys(), "incomplete feature audit for " + str(sid))
        for f, m in r["marks"].items():
            state = m["state"]
            must(state in ("exists","different","counter","silent","unknown")
                 and txt(m["reason"]), "unexplained mark " + f)
            m["anchors"] = [cite(e, docs, sid) for e in m.get("refs", [])]
            must(m["anchors"] or state in ("silent","unknown"), "missing support: " + f)
            must(state!="silent" or docs[sid]["passages"], "cannot check unavailable text")
        joined = {}
        for item in r.get("joint_claims", []):
            cid = item["claim_id"]
            must(cid in claims and cid not in joined and txt(item["binding"]) and item["refs"]
                 and all(r["marks"][f]["state"]=="exists" for f in claims[cid]["needs"]),
                 "invalid joint assertion")
            joined[cid] = [cite(e,docs,sid) for e in item["refs"]]
        r["joint"] = list(joined)
    return {"case_id":p["case_id"], "protocol":p, "search_replay":searches,
            "record_count":len(records), "source_count":len(docs), "screening":list(log.values()),
            "matrix": list(matrix.values()), "claim_checks":[assess(c,matrix) for c in claims.values()],
            "resource_checks":feasibility(note.get("constraints",[]), {**docs, **scenarios}),
            "changes":note.get("changes",[]), "global_novelty_established":False}


def decode(path):
    raw = path.read_bytes()
    return json.loads(raw.decode("utf-8-sig")), hashlib.sha256(raw).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmds=ap.add_subparsers(dest="mode", required=True)
    a=cmds.add_parser("freeze")
    a.add_argument("plan",type=Path)
    a.add_argument("lock",type=Path)
    for mode in ("search","audit"):
        a=cmds.add_parser(mode)
        a.add_argument("lock",type=Path)
        a.add_argument("corpus",type=Path)
        if mode=="audit":
            a.add_argument("notes",type=Path)
        a.add_argument("output",type=Path)
    args=ap.parse_args()
    try:
        if args.mode=="freeze":
            p, original_hash=decode(args.plan)
            validate(p)
            with args.lock.open("x", encoding="utf-8") as f:
                json.dump({"protocol":p, "original_sha256":original_hash}, f, ensure_ascii=False, indent=2)
            return
        lock, digest=decode(args.lock)
        p=lock["protocol"]
        validate(p)
        corpus, source_digest=decode(args.corpus)
        if args.mode=="search":
            docs, records, groups, runs=lookup(p, corpus)
            report={"case_id":p["case_id"], "search_replay":runs,
                    "groups":[{"source_document_id":k, "record_ids":v} for k,v in groups.items()]}
        else:
            notes, note_digest=decode(args.notes)
            report=review(p,corpus,notes)
            report["notes_sha256"]=note_digest
        report.update(lock_sha256=digest, corpus_sha256=source_digest)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
    except (OSError, ValueError, ArithmeticError, AttributeError, KeyError, IndexError, TypeError) as exc:
        ap.error(str(exc))


if __name__=="__main__":
    main()
