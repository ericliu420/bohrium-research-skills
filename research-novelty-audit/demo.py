"""Generate artificial examples only, in a fresh directory."""
import json
import sys
from pathlib import Path


def demo():
    protocol = {
        "case_id":"toy", "question":"在低照度下加入时序校正能否减少星图配准误差？",
        "scope":"给定的演示记录，检索题名", "baseline":"相同数据划分下的未校正配准",
        "falsifier":"独立序列的配准误差未降低", "include":"评估星图配准",
        "exclude":"未研究配准或仅重复录入",
        "queries":[{"query_id":"q1","groups":[["星图","星场"],["配准"]]},
                   {"query_id":"q2","groups":[["失效","未改善"]]}],
        "features":{"m":"时序校正用于星图配准","s":"低照度场景的星图配准"},
        "claims":[{"claim_id":"method","kind":"方法","statement":"时序校正用于星图配准","needs":["m"]},
                  {"claim_id":"joint","kind":"组合","statement":"低照度使用时序校正配准","needs":["m","s"]}]}
    corpus={"case_id":"toy","records":[],"sources":[],"scenarios":[
        {"source_document_id":"budget","passages":[{"paragraph_id":"b","text":"可用 4 小时。"}]}]}
    notes={"case_id":"toy","reviews":[],"screening":[],"constraints":[
        {"constraint_id":"time","terms":["1.5","3"],"unit":"h","cap":"4","basis_type":"assumption",
         "basis":"上限来自工单，耗时是估计","refs":[["budget","b","可用 4 小时。"]],
         "fallback":"先计时再重估，无法完成时缩小范围并重订问题"}]}
    for i,phrase in enumerate(["强光星图配准采用时序校正","低照度星场配准只用静态方法"]):
        corpus["sources"].append({"source_document_id":i,"passages":[{"paragraph_id":"p","text":phrase}]})
        corpus["records"].append({"record_id":i,"source_document_id":i,"search_text":phrase})
        notes["screening"].append({"record_id":i,"decision":"include","reason":"涉及星图配准"})
        row={"source_document_id":i,"decision":"include","reason":"独立方法研究","marks":{}}
        for j,f in enumerate(["m","s"]):
            row["marks"][f]={"state":"exists" if i==j else "different",
                             "reason":phrase,"refs":[[i,"p",phrase]]}
        if i==0:
            row["joint_claims"]=[{"claim_id":"method","binding":"强光条件下已用该方法","refs":[[0,"p",phrase]]}]
        notes["reviews"].append(row)
    corpus["records"].append(dict(corpus["records"][0],record_id=2))
    notes["screening"].append({"record_id":2,"decision":"duplicate","duplicate_of":0,"reason":"重复导入"})
    return protocol, corpus, notes


if __name__=="__main__":
    folder=Path(sys.argv[1])
    folder.mkdir(parents=True)
    for name, obj in zip(("plan","corpus","notes"),demo()):
        (folder/(name+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
