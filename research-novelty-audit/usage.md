# 运行与复核

版本 1.0，自编脚本使用 Python 3.9+ 标准库，离线运行。以 UTF-8 JSON 交换。由 Agent 负责真实判读和最终写作。脚本复算检索、证据与主张关系、约束余量。

## 最小可运行演示

在可写目录运行，S 指向安装目录。普通下载可改用绝对路径。demo.py 给出完整的虚构星图题示例输入和注释结构。真实使用时按本次问题重新编写输入，先 freeze，后检索再填 notes。

```sh
S=/skills/weekly-skill
cd /app/work
python3 -B "$S/demo.py" toy
cd toy
python3 -B "$S/novelty.py" freeze plan.json lock.json
python3 -B "$S/novelty.py" search lock.json corpus.json hits.json
python3 -B "$S/novelty.py" audit lock.json corpus.json notes.json report.json
```

**示例输入与结果**　研究问题是低照度下时序校正能否改善星图配准。三条演示记录映射到两篇文章。原式 q1 命中三条，q2 没有命中。强光情景已使用该方法，另一项低照度研究使用静态方法。方法主张返回 prior_joint_evidence，组合主张返回 components_found_separately。假定耗时 1.5 加 3 小时，相对四小时上限，margin 为 −0.5，需重新评估。演示不是已实施研究。

## 字段字典

三份输入沿用同一 case_id。字符串或整数 ID 保留原类型，不能重名。工单与原合同另存。

- plan 提供 question、scope、baseline、falsifier、include、exclude。queries 每项有 query_id 及 groups，例如 `[["星图","星场"],["配准"]]`，组内任一词、组间全部满足。features 把短键映射到非空判据文字。claims 各项有 claim_id、kind、statement 和必需判据键数组 needs。保存原始检索表达式、查询字段、日期等作为补充键。
- corpus.records 含 record_id、source_document_id 和从允许字段逐字拼成的 search_text。sources 每项含 source_document_id 与 passages，各段有 paragraph_id、原始 text、可选 locator。另用同结构 scenarios 承载方案原文和资源合同。原始 ID 冲突时内部键分域，随附映射。缺件保留 ID 与空段落列表。
- notes.screening 必须覆盖每个 record_id，含 decision 和 reason。决定为 include、exclude、uncertain 或 duplicate，最后一种用 duplicate_of 连接同文档的保留记录。详细版本关系另存。reviews 对每个 source_document_id 给决定与理由，文档不得标为 duplicate。文档比较字段可直接补在此行。
- 对纳入和待核文献，用 marks 覆盖全部判据，每个键对应 state、reason 和 refs。出现该要素用 exists，明确不同用 different，有直接相反证据用 counter，通读未提及用 silent，缺件或无法判断用 unknown。前三者必须引文，后两者写明查找范围或缺口。若一种方法已存在但效果受反驳，拆开判据记录。每条 refs 为 `[来源ID,段号,连续原句]`，重复引文在末尾加零基字符偏移量。
- joint_claims 只录已经核过的共同实施，逐项填 claim_id、binding 和 refs。即使单判据也明确核实。constraints 列 constraint_id、依据 basis、fallback 与 basis_type。scenario 和 source 必须带 refs；assumption、unknown 需解释待核前提。可选 terms 写非负消耗量数组，同时填同量纲 unit 和总上限 cap。用十进制字符串。补充 changes 数组记录变更。

## 解释标记

搜索仅在输入字符串中做 Unicode NFKC、忽略大小写、折叠空格后的子串回放。词边界、复杂布尔式、年份、数据库专用语法需另行按原式实现，不能把近似匹配声称为数据库实检。保留检索原始输出。

maximal_overlaps 列出没有被另一篇严格包含的非空正面判据集合，包含待核文档。它不代替科学相似度判断。verify_joint_context 提醒同篇共现未证明联合实施，unresolved 表示信息不足，not_demonstrated_in_scope 表示范围内未证明。所有标记都需复核 counter_sources、uncertain_sources 和原证据。工具只检查原句存在，不确认语义、真伪或新颖性。余量非负不代表项目可实施。

命令拒绝覆盖已有输出，错误退出码 2。检查 ID、缺行、偏移与文件名后写新版本。核对检索和审计阶段的 lock_sha256、corpus_sha256 是否一致。哈希识别版本，不能证明方案注册时间。保留修改前后记录以及判断变化。
