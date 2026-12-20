"""Create a tiny synthetic reading ledger for the comparison tutorial."""
import json
from pathlib import Path
import sys


def fixture():
    data = {"case_id":"demo", "question":"相同测试条件下染料去除率方向是否一致？",
            "documents":[], "rows":[]}
    for doc, study, dye, value, sign, budget in [
        ("A","1","甲","42","上升","1 h"), ("B","2","甲","38","下降","1 h"),
        ("C","3","乙","92","上升","1 h"), ("D","4","甲","45","上升",None),
        ("E","1","甲","42","上升","1 h")]:
        context = "吸附，材料 K，染料" + dye + "，模拟水样 Z，室温，空白对照，分光法。"
        if budget:
            context += "接触 " + budget + "。"
        result = "去除率 " + value + "%，相对空白" + sign + "。只测一次。"
        data["documents"].append({"source_document_id":doc, "paragraphs":[
            {"paragraph_id":"P1","text":context}, {"paragraph_id":"P2","text":result}]})
        cells = {"task":["吸附","P1"], "metric":["去除率","P2"], "units":["%","P2"],
                 "material":["材料 K","P1"], "pollutant":["染料"+dye,"P1"],
                 "dataset":["模拟水样 Z","P1"], "condition":["室温","P1"],
                 "baseline":["空白对照","P1"], "method":["分光法","P1"],
                 "value":[value,"P2"], "conclusion":["相对空白"+sign,"P2"],
                 "limitation":["只测一次","P2"],
                 "budget":[budget,"P1"] if budget else
                 {"status":"not_reported","reason":"P1 与 P2 均未说明接触时长"}}
        data["rows"].append({"row_id":doc+"1", "source_document_id":doc,
            "study_id":study, "cells":cells, "binding":"P1 定义本次唯一测试，P2 对应其结果",
            "direction":"increase" if sign=="上升" else "decrease",
            "direction_basis":"P2 明示相对空白的方向"})
    return data


if __name__ == "__main__":
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        json.dump(fixture(), f, ensure_ascii=False, indent=2)
