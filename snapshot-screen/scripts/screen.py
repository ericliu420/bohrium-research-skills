"""Offline corpus pass and evidence-bound screening. Python >=3.9, standard library."""
import argparse
import hashlib
import itertools
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(obj):
    data = {}
    for key, value in obj:
        check(key not in data, f"重复 JSON 键 {key}")
        data[key] = value
    return data


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode("utf-8")).hexdigest()


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", norm(value))


def by_key(rows, key):
    index = defaultdict(list)
    for row in rows:
        value = row.get(key)
        if key == "doi":
            value = doi(value)
            if not re.fullmatch(r"10\.\d{4,9}/\S+", value):
                continue
        elif key == "title":
            value = re.sub(r"[\W_]+", "", norm(value))
        else:
            value = norm(value)
        if value:
            index[value].append(row["id"])
    return index


def literal(term, value):
    token = re.escape(norm(term))
    # Avoid matching "rat" inside "rate" while permitting unsegmented Chinese.
    if re.match(r"[a-z0-9]", norm(term)):
        token = r"(?<![a-z0-9])" + token
    if re.search(r"[a-z0-9]$", norm(term)):
        token += r"(?![a-z0-9])"
    return bool(re.search(token, norm(value)))


def query_pass(records, queries):
    report = {}
    for qid, q in queries.items():
        groups = q["groups"]
        fields = q.get("fields", ["title", "abstract", "keywords"])
        check(nonempty(q["raw"]) and isinstance(groups, list) and groups and
              all(isinstance(g, list) and g and all(map(nonempty, g)) for g in groups)
              and isinstance(fields, list) and fields and all(map(nonempty, fields)),
              f"{qid} 需要原始检索式、非空同义词组与检索字段")
        matches, partial = {}, {}
        for rid, rec in records.items():
            trace = [[[term, field] for term in group for field in fields
                      if literal(term, rec.get(field))] for group in groups]
            if all(trace):
                matches[rid] = trace
            else:
                partial[rid] = [i + 1 for i, hits in enumerate(trace) if not hits]
        report[qid] = dict(plan=q, hits=matches, misses_group_numbers=partial,
                           hit_count=len(matches), status="hits" if matches else "empty")
    return report


def inspect(data):
    source = data["records"]
    criteria = data["criteria"]
    check(nonempty(data["question"]) and nonempty(data["scope"]), "缺少问题或范围")
    check(isinstance(source, list) and isinstance(criteria, dict) and criteria, "检查 records / criteria")
    check(type(data["k"]) is int and data["k"] >= 1, "k 必须为正整数")
    check(isinstance(data["queries"], dict), "queries 应为对象")
    for name, criterion in criteria.items():
        weight = criterion["weight"]
        check(criterion["role"] in ("must", "core", "prefer") and
              nonempty(criterion["rule"]) and type(weight) in (int, float)
              and math.isfinite(weight) and weight > 0, f"检查判据 {name}")
    check(any(c["role"] == "must" for c in criteria.values()), "至少声明一个必要条件")
    records = {}
    for row in source:
        rid = row["id"]
        check(nonempty(rid) and rid not in records and nonempty(row["source"]),
              f"{rid} 需要唯一字符串 id 和原始位置 source")
        records[rid] = row
    queries = query_pass(records, data["queries"])
    pairs = defaultdict(list)
    for field in ("doi", "pmid", "title"):
        for ids in by_key(source, field).values():
            for pair in itertools.combinations(sorted(ids), 2):
                pairs[pair].append(field)
    missing = {rid: [f for f in ("title", "abstract", "year", "doi") if not norm(r.get(f))]
               for rid, r in records.items()}
    result = dict(snapshot_sha256=digest(data), case_id=data["case_id"], question=data["question"],
                  scope=data["scope"], k=data["k"], criteria=criteria, retrieval=queries,
                  n_records=len(records), missing=missing,
                  collisions=[dict(ids=list(pair), keys=keys) for pair, keys in sorted(pairs.items())],
                  status="indexed" if records else "empty_snapshot")
    return records, result


def evaluate(row, note, criteria):
    rid = row["id"]
    cells = note["cells"]
    check(nonempty(note["why"]) and set(cells) == set(criteria), f"{rid} 需逐项判断并解释")
    weight = sum(c["weight"] for c in criteria.values())
    points = unknown = 0
    veto, gaps, unresolved, detail = [], [], [], {}
    for key, c in criteria.items():
        cell = cells[key]
        msg = f"{rid}/{key}"
        check(isinstance(cell, list) and cell and cell[0] in ("+", "-", "?"), msg + " 无效判断")
        sign = cell[0]
        if sign == "?":
            check(len(cell) == 2 and nonempty(cell[1]), msg + " 需说明缺什么")
            detail[key] = dict(sign=sign, missing=cell[1])
            unknown += c["weight"]
            if c["role"] != "prefer":
                unresolved.append(key)
            continue
        check(len(cell) in (3, 4) and nonempty(cell[2]), msg + " 需要字段和原句")
        field, quote = cell[1:3]
        check(field in row and isinstance(row[field], (str, int, float)) and
              field not in ("id", "source"), msg + " 证据字段不合法")
        original = str(row[field])
        offset = original.find(quote) if len(cell) == 3 else cell[3]
        check(type(offset) is int and offset >= 0 and original.startswith(quote, offset),
              msg + " 原文无法定位")
        detail[key] = dict(sign=sign, field=field, quote=quote, span=[offset, offset + len(quote)])
        if sign == "+":
            points += c["weight"]
        elif c["role"] == "must":
            veto.append(key)
        elif c["role"] == "core":
            gaps.append(key)
    conflicts = note.get("conflicts", [])
    check(isinstance(conflicts, list) and all(map(nonempty, conflicts)), f"{rid} 冲突格式")
    decision = ("review" if conflicts else "exclude" if veto else "review" if unresolved
                else "indirect" if gaps else "direct")
    score = round(100 * points / weight, 6)
    upper = round(100 * (points + unknown) / weight, 6)
    confidence = ("low" if decision == "review" else "medium" if unknown else "high")
    return dict(id=rid, source=row["source"], metadata={k: v for k, v in row.items()
                if k not in ("abstract", "id", "source")}, evidence=detail,
                decision=decision, score=score, possible_score=upper, confidence=confidence,
                veto=veto, core_gaps=gaps, unresolved=unresolved, conflicts=list(conflicts),
                why=note["why"], duplicate_of=None, rank=None, unique_order=None)


def reconcile(report, rows, links):
    # Explicitly approved version merges only. A -> B means B represents A.
    pairmap, parent, uncertain = {}, {}, defaultdict(set)
    for link in links:
        a, b, kind, why = link
        pair = tuple(sorted([a, b]))
        check(a in rows and b in rows and a != b and nonempty(why) and pair not in pairmap
              and kind in ("copy", "version", "same_study", "distinct", "unclear"),
              f"核对关系 {link}")
        pairmap[pair] = kind
        if kind in ("copy", "version"):
            check(a not in parent, f"{a} 重复指定代表")
            parent[a] = b
        elif kind == "unclear":
            uncertain[a].add(b)
            uncertain[b].add(a)
    check(not (set(parent) & set(parent.values())), "版本关系有链或环，请全部指向最终代表")
    for a, b in parent.items():
        rows[a]["duplicate_of"] = b
        if rows[a]["decision"] != rows[b]["decision"]:
            rows[b]["conflicts"].append(f"版本 {a} 的结论不同，核对差异")
    for (a, b), kind in pairmap.items():
        if kind not in ("copy", "version"):
            check(parent.get(a, a) != parent.get(b, b), f"{a}/{b} 组内裁定矛盾")
    for item in report["collisions"]:
        a, b = item["ids"]
        if (a, b) not in pairmap and parent.get(a, a) != parent.get(b, b):
            uncertain[a].add(b)
            uncertain[b].add(a)
    for a, others in uncertain.items():
        for target in {a, parent.get(a, a)}:
            rows[target]["conflicts"].append(f"{a} 与 {sorted(others)} 身份待核")
    for row in rows.values():
        if row["conflicts"]:
            row.update(decision="review", confidence="low")
    report["relations"] = links


def rank(data, notes):
    records, report = inspect(data)
    check(notes["snapshot_sha256"] == report["snapshot_sha256"], "快照已变，重新 scan 并确认判断")
    annotations = notes["annotations"]
    check(set(records) == set(annotations), f"条目不齐或多出 {sorted(set(records)^set(annotations))}")
    rows = {k: evaluate(r, annotations[k], data["criteria"]) for k, r in records.items()}
    reconcile(report, rows, notes.get("links", []))
    tier = {"direct": 0, "indirect": 1, "review": 2, "exclude": 3}
    ordered = sorted((r for r in rows.values() if not r["duplicate_of"]),
                     key=lambda r: (tier[r["decision"]], -r["score"], r["id"]))
    retained = [r for r in ordered if tier[r["decision"]] < 2]
    for i, row in enumerate(ordered):
        row["unique_order"] = i + 1
        if i < len(retained):
            row["rank"] = i + 1
    for row in rows.values():
        if row["duplicate_of"]:
            row["representative_rank"] = rows[row["duplicate_of"]]["rank"]
    k = data["k"]
    top = [r["id"] for r in retained[:k]]
    ties = []
    if 0 < k < len(retained):
        def group(r):
            return r["decision"], r["score"]
        if group(retained[k - 1]) == group(retained[k]):
            ties = [r["id"] for r in retained if group(r) == group(retained[k])]
    queue = sorted([r for r in ordered if r["decision"] == "review"],
                   key=lambda r: (-r["possible_score"], -r["score"], r["id"]))
    misses = {r["id"]: [q for q, log in report["retrieval"].items() if r["id"] not in log["hits"]]
              for r in retained}
    report.update(status=("empty_snapshot" if not records else "review_needed" if queue
                          else "no_retained" if not top else "screened"),
                  n_representatives=len(ordered), counts=dict(Counter(r["decision"] for r in ordered)),
                  top_k=top, k_effective=len(top), boundary_tie=ties,
                  review_queue=[r["id"] for r in queue], missed_by=misses,
                  representative_order=[r["id"] for r in ordered], records=list(rows.values()))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("scan", "rank"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args()

    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)

    check(args.output.resolve() not in {p.resolve() for p in (args.snapshot, args.notes) if p},
          "输出路径不可覆盖输入")
    data = read(args.snapshot)
    if args.mode == "scan":
        records, report = inspect(data)
        report["template"] = dict(snapshot_sha256=report["snapshot_sha256"], links=[],
                                  annotations={rid: dict(cells=dict.fromkeys(data["criteria"]),
                                                        why="", conflicts=[]) for rid in records})
    else:
        check(args.notes, "rank 需要 --notes 文件")
        report = rank(data, read(args.notes))
    content = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    args.output.write_text(content + "\n", encoding="utf-8")
    print(report["status"], report["n_records"], report.get("top_k", []))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError) as exc:
        sys.exit(f"筛选未完成，勿使用旧输出。{type(exc).__name__} {exc}")
