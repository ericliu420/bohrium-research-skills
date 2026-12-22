# 玻尔科研工具集

这里有十个可独立使用的科研工具和一份[固定床吸附验题清单](column-audit/SKILL.md)。下表中每个工具的目录都包含使用入口 `SKILL.md`、实现脚本及验证说明 `SUBMISSION.md`。下载仓库后进入相应目录运行。建议使用 Python 3.11。学术 PPT 工具需要额外的演示文稿处理和渲染软件，详见该目录说明。

| 任务 | 输入与输出 | 使用指南 |
| --- | --- | --- |
| 科研写作中的边界识别与任务切换 | 论文版本、审稿意见和本轮要求 → 逐字摘录、局部修订、翻译或评估 | [turnwise-editor](turnwise-editor/SKILL.md) |
| 电池充放电与循环性能作图 | CSV 测试记录和 JSON 配置 → SVG 矢量图、逐圈指标和缺测警告 | [battery-cycle-plot](battery-cycle-plot/SKILL.md) |
| 科研数据清洗与处理 | 转录的汇总表和指标规则 → 清洗表、例外清单、变更记录和质控报告 | [clean-aggregate-tables](clean-aggregate-tables/SKILL.md) |
| 文献筛选与智能排序 | 有限候选集和证据判读 → 查询命中、重复与分歧记录、可复核的排序 | [snapshot-screen](snapshot-screen/SKILL.md) |
| 多文档比较与整合 | 实验臂和原文证据 → 逐对比较、不可比原因、冲突与信息缺口 | [cross-paper-comparison](cross-paper-comparison/SKILL.md) |
| 文献与资料自动分类 | 本地文件和元数据 → 版本索引、可检索归档和原路径恢复 | [research-library-curator](research-library-curator/SKILL.md) |
| 论文逻辑与论证审查 | 稿本、审查要求和逐项判断 → 原句定位、跨节核对、修订与复核清单 | [manuscript-logic-audit](manuscript-logic-audit/SKILL.md) |
| 实验结果解释与异常分析 | 测量、分组和分析口径 → 单位核对、异常标记和敏感性分析 | [experiment-result-audit](experiment-result-audit/SKILL.md) |
| 科研选题与创新性评估 | 研究问题、检索协议和材料 → 已有先例、证据缺口与可行性核对 | [research-novelty-audit](research-novelty-audit/SKILL.md) |
| 论文转学术 PPT | 原文证据、汇报提纲和模板 → 可编辑幻灯片、来源映射和预览检查 | [paper-slide-workshop](paper-slide-workshop/SKILL.md) |

## 固定床吸附验题清单

[Column audit](column-audit/SKILL.md) 是为玻尔科学领航大师赛第二期整理的出题与验证流程。适用于用合成数据研究固定床吸附、传感器响应和分段收集的计算题。

- 出题时，写清各单元的物料存量、流量单位、进样边界和检测器位置，区分模拟数据与实测数据。
- 验证时，用独立实现复算两种溶质的物料衡算，检查检测器读数与柱出口浓度的差异是否影响收集决策。
- 发布前，分别测试参考解、空提交、部分正确的解和非法输入，记录版本和校验值。

## 固定床吸附实测题包

[第四版题包与复现步骤](column-audit/README.md)使用公开的单溶质实验数据。给定一种进料量下的穿透曲线，如何预测其他进料量下的出口浓度，并根据两次有延迟的检测决定何时切换收集阀？

先读[题面与评分规则](column-audit/instruction.md)。如果想独立作答，请先只看公开输入目录，完成后再查看[参考解说明](column-audit/baseline_explanation.md)和含留出观测的评分目录。原参赛配置和云端验题记录未公开。

## 实验结果解释

在 `experiment-result-audit` 下跑教学样例。先检查测量和独立样本的对应关系，再检查排除单个样本后结论是否变化。程序保留可疑读数供复核。

```sh
python -B scripts/audit.py example.json result.json
```

## 科研选题

在 `research-novelty-audit` 下用教学材料重放一次检索和评估。真实工作中先确定检索范围、判断条件和预算，再查逐条证据。未在给定材料中找到先例，只能说明这批材料的覆盖情况。

```sh
python -B demo.py demo
python -B novelty.py freeze demo/plan.json protocol.json
python -B novelty.py search protocol.json demo/corpus.json search.json
python -B novelty.py audit protocol.json demo/corpus.json demo/notes.json audit.json
```

## 论文转学术 PPT

在 `paper-slide-workshop` 下按说明准备依赖后，运行下列命令生成教学样例。核查 `out/talk.pptx` 中的文本是否可编辑，并对照 `out/map.json` 检查每页来源、时间和限制条件。实际使用时还需把演示文稿渲染成页面，逐页检查。

```sh
python -B scripts/example.py demo
python -B scripts/workshop.py build demo/plan.json out
```

## 多文档比较

在 `cross-paper-comparison` 下生成教学示例，比较五篇文献中的十组配对。先看条件差异和缺失项，再判断哪些数字能放在一起解释。字段和示例见[比较指南](cross-paper-comparison/usage.md)。

```sh
python -B example.py toy.json
python -B compare.py toy.json audit.json
```

## 科研资料分类

进入 `research-library-curator`，按[操作示例](research-library-curator/guide.md)建一个临时资料库。从原件盘点开始，分别核对同一内容的多个文件名与同一研究的不同版本。在新目录恢复资料，按原路径和内容校验恢复结果。

```sh
python -B scripts/library.py -h
```

## 论文论证审查

在 `manuscript-logic-audit` 中运行示例。脚本根据原件核对预填引文与审阅记录。审阅人负责判断论据是否支持结论，尤其要检查处理条件和批次是否同时变化。见[审查指南](manuscript-logic-audit/guide.md)。

```sh
python -B scripts/example.py demo
python -B scripts/audit.py index demo/spec.json demo/index.json
python -B scripts/audit.py verify demo/spec.json demo/report.json --notes demo/notes.json
```

## 科研写作

在 `turnwise-editor` 下运行自测。引用原句时，用 `quote` 核对摘录是否逐字匹配来源。局部改写时，用 `edit` 核对指定片段以外的文字是否完整保留。请另行核对科学含义、适用条件和稿本选择。

```sh
python -B scripts/check_span.py self-test
python -B scripts/check_span.py quote original.txt quotation.txt
python -B scripts/check_span.py edit original.txt revised.txt --anchor selected.txt
```

## 电池测试

在 `battery-cycle-plot` 下准备数据与绘图配置。运行前确认容量是否逐工步清零、质量单位、保持率基准圈和库仑效率公式。请将下列示意文件名换成实际路径。

```sh
python -B plot_cycles.py data.csv requirements.json plots
```

## 汇总表清洗

在 `clean-aggregate-tables` 下运行教学样例。程序会保留输入快照和规则，方便用同一口径复查每一条记录。

```sh
python -B scripts/clean.py run example/illustration.csv example/rules.json demo
python -B scripts/clean.py verify demo
```

## 文献筛选

在 `snapshot-screen` 下运行四条虚构记录的示例。审阅人或研究助手负责解释证据，脚本负责定位原文、检查记录覆盖和复算排名。

```sh
python -B scripts/demo.py toy-run
python -B scripts/screen.py scan toy-run/toy.json toy-run/pass.json
python -B scripts/screen.py rank toy-run/toy.json toy-run/audit.json --notes toy-run/notes.json
```

真实分析需使用当次数据、规则和证据。示例只验证程序行为。各目录的提交说明列出了测试范围和局限。
