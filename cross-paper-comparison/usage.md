# 矩阵字典与复查

版本 1.0。自编 Python 3.9+ 标准库工具，无联网或安装步骤。读取 UTF-8 JSON。由执行任务的 Agent 读语料、按工单填写 ledger，脚本核对归属并枚举行对。为降低录入负担，值可以用短数组表示。

## 最小调用示例

在解压目录中执行，使用一个全新可写目录存放示例文件。example.py 包含完整的五份虚构短文和填表方法。所有数值仅演示接口。

```sh
python -B example.py toy.json
python -B compare.py toy.json audit.json
```

**示例输出**　十组行对中，aligned_candidate 为 2，different_scope 为 4，incomplete 为 3，review_only 为 1。A 和 B 对空白的方向相反，需回 P2 复核，不能从两个百分数本身推断相对变化。C 的染料不同。D 没报告接触时长。E 与 A 共用研究编号，汇总前去重。示例简化了水样条件，不支持真实定量合并。

## 输入

- 顶层 case_id、question、documents、rows。文档含 source_document_id 和 paragraphs 列表，每段有 paragraph_id、text。ID 用原始字符串或整数。无权限的文档仍列出，段落用空数组。按工单另保留原文件与版本路径。
- 行含唯一 row_id、所属 source_document_id、研究组 study_id、行内绑定理由 binding 和 cells。可选 direction 用 increase 或 decrease，附 direction_basis。仅在同一参照和方向定义下填。有歧义则省略。不擅自判断独立性，疑似同一研究先隔离待核。
- cells 使用以下全部列，每列填一个原词或短句。多指标分行。额外需要逐对核对的维度在顶层 extra_gates 数组列名，所有行同时补列。把额外说明放在行级 notes。

| 列 | 记录口径 |
| --- | --- |
| task、metric、units | 科学目标，指标全称与统计口径，原单位 |
| material、pollutant | 材料身份及形态，污染物或染料的实际名称 |
| budget、dataset | 同基准下的资源限制，数据源、版本与子集 |
| condition、baseline、method | 关键环境和样本设置，参照，方法和评估协议 |
| value、conclusion、limitation | 完整读数含限定，原结论，原文局限 |

拆分如浓度、样本量、误差、时点为 extra_gates 可避免把多个条件挤进一个单元。没有独立数据集的实验，不要把样本凭空命名为同一数据集。必要时按有依据的不适用记录。

## 单元格

- 简式 `["42","P2"]` 默引 P2 全段，或 `["42","P2","去除率 42%"]`。raw 一律为字符串。引文重复时指定零基字符 start。输出 end 为右开位置。
- 详式 `{"raw":"吸附","key":"adsorption","basis":"按工单术语表对应","evidence":[{"paragraph_id":"P1","quote":"吸附，材料 K"}]}`。可以提供多段，raw 必须在至少一条引文里完整出现。key 只用于有证据的等价术语，所有相关行保持同一规则。禁用别名抹去真实条件差异。value 和 units 不改写。
- 缺项用 `{"status":"not_reported","reason":"已查方法、图表及补充材料，未列时长"}`，不填 raw。无法读取用 unavailable，无法判断用 unclear，主题无关用 irrelevant，原文内部矛盾用 source_conflict 并提供至少两条 evidence。比较维度确实不适用用 not_applicable，需 reason 和来源 evidence。若两篇都不适用，仍复核理由是否相容。

## 输出检查

读取 matrix 中完整来源、段号与引文。pairs 通过 rows 指向矩阵，列出匹配、不同、未知及共同不适用的维度。已知差异优先归 different_scope，仍保留未知项；只有缺口归 incomplete。已对齐但同研究、读数不足或结论自相矛盾归 review_only，余者为 aligned_candidate。direction_check 仅标记方向关系。两两对比包含同篇内行对，正式报告须另按跨文档范围筛选。

输入错误退出码 2，按行列提示修复后写新文件，不沿用旧结果。重跑核对 ledger_sha256、文献行数及 n 行的 n(n−1)/2 个行对。新增材料时固定旧行号与口径，比较新旧差异。纯文本核查无法保证读数属于正确列、同词同义、预算换算正确或覆盖全部源文件。脚本不解析扫描件。大矩阵按预设问题分批，并保留跨批需要核对的行对。
