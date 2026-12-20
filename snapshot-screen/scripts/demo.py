"""Illustrative synthetic examples and executable regression checks only."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from screen import inspect, rank

DATA = {
    "case_id": "toy", "question": "哪些原始研究直接测量了薄膜在盐雾下的失效？",
    "scope": "虚构材料摘要，只测试流程", "k": 1,
    "criteria": {
        "sample": {"role": "must", "weight": 3, "rule": "研究对象为薄膜"},
        "test": {"role": "core", "weight": 2, "rule": "直接测量盐雾下失效"},
        "primary": {"role": "must", "weight": 1, "rule": "原始实验"}
    },
    "queries": {
        "literal": {"raw": "薄膜 AND 盐雾", "groups": [["薄膜"], ["盐雾"]]},
        "expanded": {"raw": "(薄膜 OR 膜层) AND 盐雾", "groups": [["薄膜", "膜层"], ["盐雾"]]}
    },
    "records": [
        {"id": "a", "source": "toy#1", "title": "薄膜盐雾", "abstract": "仅综述薄膜的盐雾失效试验。"},
        {"id": "b", "source": "toy#2", "title": "界面破坏", "abstract": "实测膜层盐雾失效时间。"},
        {"id": "c", "source": "toy#3", "title": "薄膜盐雾", "abstract": "薄膜实验，只有干热数据。"},
        {"id": "d", "source": "toy#4", "title": "薄膜耐久性"},
    ]
}


def hit(s):
    return ["+", "abstract", s]


NOTES = {
    "snapshot_sha256": inspect(DATA)[1]["snapshot_sha256"],
    "links": [["a", "c", "distinct", "同题名，但摘要分别对应综述与干热实验。"]],
    "annotations": {
        "a": {"cells": {"sample": hit("薄膜"), "test": ["-", "abstract", "仅综述"],
                        "primary": ["-", "abstract", "仅综述"]}, "why": "综述不符合原始实验要求。"},
        "b": {"cells": {"sample": hit("膜层"), "test": hit("实测膜层盐雾失效时间"),
                        "primary": hit("实测")}, "why": "膜层按题意等同薄膜，实测目标终点。"},
        "c": {"cells": {"sample": hit("薄膜"), "test": ["-", "abstract", "只有干热数据"],
                        "primary": hit("实验")}, "why": "可参考实验对象，暴露条件不匹配。"},
        "d": {"cells": {"sample": ["+", "title", "薄膜"], "test": ["?", "无摘要，暴露未知"],
                        "primary": ["?", "缺研究类型"]}, "why": "仅题名可确认研究对象。"}
    }
}


def run(data, notes):
    notes["snapshot_sha256"] = inspect(data)[1]["snapshot_sha256"]
    return rank(data, notes)


def check_suite():
    r = rank(DATA, NOTES)
    assert r["top_k"] == ["b"] and r["missed_by"]["b"] == ["literal"]
    assert r["counts"] == dict(direct=1, indirect=1, review=1, exclude=1)
    assert r["review_queue"] == ["d"]
    assert r == rank(DATA, NOTES)
    assert run(dict(DATA, records=DATA["records"][::-1]), deepcopy(NOTES))["top_k"] == ["b"]
    assert run(dict(DATA, records=[]), {"annotations": {}})["status"] == "empty_snapshot"
    c, n = deepcopy(DATA), deepcopy(NOTES)
    c["records"][1]["doi"] = "doi:10.1234/toy"
    c["records"].append(dict(c["records"][1], id="e", source="toy#5", doi="https://doi.org/10.1234/TOY"))
    n["annotations"]["e"] = deepcopy(n["annotations"]["b"])
    assert set(run(c, n)["review_queue"]) == {"b", "d", "e"}
    n["links"].append(["e", "b", "copy", "同 DOI、题名和摘要"])
    merged = run(c, n)
    assert merged["n_representatives"] == 4 and merged["records"][-1]["representative_rank"] == 1
    n["links"].pop()
    c["records"][-1].update(title="第二种膜层", doi="10.1234/other", abstract="另一实验实测膜层盐雾失效时间。")
    assert run(c, n)["boundary_tie"] == ["b", "e"]
    n["annotations"]["b"]["conflicts"] = ["来源声称仅有模型模拟，待核"]
    assert "b" in run(c, n)["review_queue"]
    q = {"none": {"raw": "无关词", "groups": [["无关词"]]}}
    assert run(dict(DATA, queries=q), deepcopy(NOTES))["retrieval"]["none"]["status"] == "empty"
    assert run(dict(DATA, queries=q), deepcopy(NOTES))["top_k"] == ["b"]
    for damage in ("missing", "quote", "stale", "cycle"):
        notes = deepcopy(NOTES)
        if damage == "missing":
            del notes["annotations"]["a"]
        elif damage == "quote":
            notes["annotations"]["b"]["cells"]["sample"][2] = "不存在的证据"
        elif damage == "stale":
            notes["snapshot_sha256"] = "old"
        else:
            notes["links"] = [["a", "b", "version", "x"], ["b", "c", "copy", "y"]]
        try:
            rank(DATA, notes)
        except ValueError:
            continue
        raise AssertionError(damage)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("请去掉 -O 以运行断言")
    check_suite()
    print("synthetic checks passed")
    if len(sys.argv) == 2:
        root = Path(sys.argv[1])
        root.mkdir(parents=True, exist_ok=True)
        for name, data in (("toy.json", DATA), ("notes.json", NOTES)):
            with (root / name).open("x", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
