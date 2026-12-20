# 玻尔科研工具集

四个可独立使用的科研 Skill，分别用于科研写作、电池测试、数据清洗和文献筛选。每个目录包含入口 `SKILL.md`、实现脚本及验证说明 `SUBMISSION.md`。下载仓库后进入相应目录运行。建议使用 Python 3.11，脚本只依赖标准库。

| 任务 | 输入与输出 | 使用指南 |
| --- | --- | --- |
| 科研写作中的边界识别与任务切换 | 论文版本、审稿意见和本轮要求 → 逐字摘录、局部修订、翻译或评估 | [turnwise-editor](turnwise-editor/SKILL.md) |
| 电池充放电与循环性能作图 | CSV 测试记录和 JSON 配置 → SVG 矢量图、逐圈指标和缺测警告 | [battery-cycle-plot](battery-cycle-plot/SKILL.md) |
| 科研数据清洗与处理 | 转录的汇总表和指标规则 → 清洗表、例外清单、变更记录和质控报告 | [clean-aggregate-tables](clean-aggregate-tables/SKILL.md) |
| 文献筛选与智能排序 | 有限候选集和证据判读 → 查询命中、重复与分歧记录、可复核的排序 | [snapshot-screen](snapshot-screen/SKILL.md) |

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
