# 运行和复查

版本 1.0。原创脚本与虚构教学示例。仅用 Python 3.9+ 标准库，UTF-8，无需安装依赖、联网或账号。所有 Python 命令加 `-B` 便于在只读安装目录使用。原始输入与各轮输出分开保存，每次选择新文件名。脚本拒绝覆盖。

## 真实调用

平台工作区下执行，普通本地调用把 S 设置为本技能目录，进入可写工作区。

```sh
S=/skills/weekly-skill
cd /app/work
python3 -B "$S/scripts/audit.py" index spec.json index.json
python3 -B -c "import json; j=json.load(open('index.json',encoding='utf8')); print(json.dumps(j['template'],ensure_ascii=False,indent=2))" > notes-v1.json
# 阅稿并填写 notes-v1.json 后再执行下一步
python3 -B "$S/scripts/audit.py" verify spec.json audit-v1.json --notes notes-v1.json
```

### 建立 spec.json

以下仅为接口示例。根据实际材料重建，禁止用示例顶替缺失输入。

```json
{
  "case_id": "example",
  "facets": ["方法", "推理链"],
  "chunk_chars": 6000,
  "sources": [
    {"id":"m","path":"paper.json","pointer":"/paragraphs/0/text","location":"正文方法 P1"},
    {"id":"r","path":"page-7.txt","location":"图 2 所在页，第 7 页"}
  ]
}
```

- `case_id` 使用原标识的字符串形式作为内部索引，正式输出还原原类型。facets 是唯一的检查项字符串列表。用原工单的名称或编号，可附加六类常规复查项。多篇同名稿、多个表格单元分配不同 id，保留与原标识的映射。
- path 基于配置文件目录，只填获准的材料路径。文本按 UTF-8 读取，去开头 BOM，保留原有空格、换行和标点。可指定 sha256 锁定整个源文件。JSON 子串可用 pointer 指向真实字符串，数组下标从 0 起，键内 `/` 写成 `~1`，`~` 写成 `~0`。同一文件不同段落分别登记。索引不会自动发现未列出的段落，须与原件清点核对。
- 非文本资料按实际工具先转写为工作副本，以页、段、图或表为单位登记。location 填原始来源号与真实页码等信息。另存原件哈希、转换命令、页号对应及缺页清单。脚本只核验输入文本。转写错误、图例、复杂公式和表头须回原件比对。无法打开时登记限制，不要补造段号或引句。
- index.json 保存 sources 摘要、version、chunks 和 template。按 200–30000 的 chunk_chars 分块，默认 6000。按需读取单块或相邻块，不把整个长稿塞进一个回答。状态 missing、unreadable 和 version_mismatch 分别表示文件不存在、解析或读取失败、与提供的摘要值不符。修复后重新索引。清点每个文件或指针的状态和字符数。

### 填写 notes

由 template 开始。version 沿用索引值，read_chunks 逐项追加已实际读完的块编号。anchors 以自定唯一编号为键，每个值给 source、逐字 quote 和 role（作者、转述、结果、假设、限制等）。短引须连续，不自行统一空格、大小写或补省略号。多次出现时指定完整源文本或指针字符串内从 0 起算的字符偏移 start，等于块起点加块内偏移。先核上下文，再选位置。跨两处的证据用两个锚。缺失内容不能伪造成引句。

每个 checks 元素是一条判断，可对应多个检查项。同一项可有多条独立判定。建议把主张表、证据路径、确定性、检索范围和变更记录作为附加字段放进各行，脚本原样保留。下例只展示一个 issue 的写法，素材为虚构。

```json
{
  "id":"C1","facets":["方法","推理链"],"status":"issue",
  "claim":"时间有独立因果效应","refs":["a","m","r"],"target":"a","cross_section":true,
  "kind":"insufficient","severity":"major",
  "reason":"批次随时间一起变化，没有独立比较。",
  "alternative":"批次差异也可解释结果。",
  "impact":"因果解释不成立，批次比较仍可报告。",
  "revision":"把摘要因果句改为观察。",
  "replacement":"晚期乙批样本的断裂伸长率低于早期甲批，无法分离批次与时间的影响。",
  "test":"确认方向、对象和限定一致，且不再断言因果。"
}
```

pass、review、unchecked 只需 id、facets、status、claim、refs、reason，不给缺陷等级。后两类还需 next，确无可引材料时仅这两类允许 refs 为空数组。issue 的 target 必须属于 refs，指向需修改处。调整内容写 revision，能给出具体替换句时填 replacement。cross_section 为真时校验两个不同起点，实际所属章节与可比性由审阅者核实。类型和级别见 SKILL.md。

### 复跑与判断

verify 再读源文件，检查版本、原文匹配、已读区间、编号、检查项、类型及必填修订信息。输出 anchors 给原引句、源路径、位置、哈希、左闭右开字符区间及从 1 起算的行列号。表中的 location 仍以提供的原件说明为准。facet_checks 映射至各条判断，priority 按影响排序，pending 收录待核和未查条目。counts.issue 包含建议，正式汇总应另按 kind 区分。无缺陷时 priority 可以为空。

有缺项、缺源、未读块或 unchecked，coverage 为 partial；其余为 declared_checked，仅说明登记范围已检查，即使还有 review 也不保证可作肯定结论。各项另查 pending。脚本不验证语义、是否真的通读或原任务完整字段。报错时按异常定位，逐项回到原件修正，不可静默更改引文凑匹配。稿本变更需要重新索引，核对旧判断后才能迁移。如 Python 不可用，按相同字段手工核对并注明未自动验证。

## 最小示例

从技能目录执行，用新路径保存教学材料。脚本由内置的三句虚构薄膜研究叙述生成示范记录，严禁将教学程序用于真实工单或用其代替审阅。

```sh
python -B scripts/example.py demo
python -B scripts/audit.py index demo/spec.json demo/index.json
python -B scripts/audit.py verify demo/spec.json demo/report.json --notes demo/notes.json
```

示例方法段写有「早期样本均为甲批，晚期样本均为乙批。」。示例输出节选为 `{"counts":{"issue":1,"review":1},"priority":["C1"],"pending":["C2"]}`。打开 demo/report.json 查看定位和拟改句，方法引文位于 /procedure 的 [10, 28)。C1 限制因果推断，C2 因缺少原始表而待核。可在 notes 的副本中把方法引句的“甲”改为“丙”，换新输出名复跑，确认错误引文被拒绝。修改代码后建议再检验重复引文、换版、图表缺失、只有通过项及未读片段等情形。
