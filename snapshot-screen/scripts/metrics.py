"""Optional, strictly paired evaluation on an explicitly judged snapshot."""
import argparse
from math import log2
from pathlib import Path
import json
import sys
from screen import check, unique, digest, nonempty


def score(grades, order, k):
    selected = order[:k]
    npos = sum(g > 0 for g in grades.values())
    tp = sum(grades[i] > 0 for i in selected)
    dcg = lambda seq: sum((2 ** g - 1) / log2(i + 2) for i, g in enumerate(seq))
    ideal = dcg(sorted(grades.values(), reverse=True)[:k])
    cum, ap = 0, 0.0
    for index, item in enumerate(order, 1):
        if grades[item]:
            cum += 1
            ap += cum / index
    return {
        "returned_at_k": len(selected), "relevant_at_k": tp, "precision_at_k": tp / k,
        "snapshot_recall_at_k": tp / npos if npos else None,
        "ndcg_at_k": dcg([grades[i] for i in selected]) / ideal if ideal else None,
        "ap_returned": ap / npos if npos else None,
        "missed_positive_ids_at_k": sorted(i for i, g in grades.items() if g and i not in selected)
    }


def compare(data):
    ids = data["ids"]
    check(isinstance(ids, list) and ids and len(set(ids)) == len(ids) and all(map(nonempty, ids)),
          "ids 应为评价单元的完整非空清单")
    grades = data["grades"]
    check(set(grades) == set(ids) and all(type(x) is int and x in [0, 1, 2] for x in grades.values()),
          "需对每个评价单元提供独立的 0/1/2 级标注，不能将未评项并入零级")
    k = data["k"]
    check(type(k) is int and k > 0 and nonempty(data["source"]), "需固定 k 和标注来源")
    results = {}
    check(data["orders"], "缺排名")
    for name, order in data["orders"].items():
        check(isinstance(order, list) and len(order) == len(set(order)) and set(order) <= set(ids),
              f"{name} 排名中有重复 ID 或越界")
        results[name] = score(grades, order, k)
    return dict(input_sha256=digest(data), k=k, n=len(ids), source=data["source"], results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ratings", type=Path)
    try:
        data = json.loads(parser.parse_args().ratings.read_text(encoding="utf-8-sig"),
                          object_pairs_hook=unique)
        print(json.dumps(compare(data), indent=2, ensure_ascii=False))
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        sys.exit("无法评价 " + str(exc))
