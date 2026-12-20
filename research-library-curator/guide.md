# 接口、边界和示例

运行环境为 Python 3.9+，只需标准库。用 `python -B scripts/library.py -h` 查看入口。catalog.py 处理盘点、规则和路径，library.py 处理执行与查验。两者同目录。所有计划和索引均为 UTF-8 JSON，文件路径相对各自根目录。脚本和教学词表均随本作品提供。

## 可复现的最小示例

从含 SKILL.md 的目录运行，需有空闲的可写临时目录。保存以下内容为外部示例脚本运行，或在 Python 解释器执行。仅创建临时教学资料，退出后由临时目录管理器清理。

```python
import json, sys, subprocess, tempfile
from pathlib import Path
cli = Path('scripts/library.py').resolve()
def run(*args):
    return json.loads(subprocess.check_output([sys.executable, '-X', 'utf8', '-B', str(cli), *args]))

with tempfile.TemporaryDirectory() as work:
    w = Path(work)
    src, archive = w/'in', w/'archive'
    src.mkdir()
    (src/'draft.txt').write_text('光谱测试采用拉曼法。', encoding='utf8')
    p, q = w/'draft.json', w/'reviewed.json'
    run('scan', src, p)
    plan = json.loads(p.read_bytes())
    plan.update(case_id='illustration', rules=[
        dict(terms=['光谱','拉曼'], tag='Raman', folder=['测试','光谱'])],
        synonyms={'Raman':'拉曼光谱'})
    plan['notes']['draft.txt'].update(id='M1', stem='拉曼测试记录')
    p.write_text(json.dumps(plan), encoding='utf8')
    run('suggest', src, p, q)
    proposed = json.loads(q.read_bytes())['notes']['draft.txt']
    assert proposed['folder']==['测试','光谱'] and proposed['tags']==['Raman']
    print(run('apply', src, q, archive)['stored'])
    print(run('verify', archive)['indexed'])
    print(run('search', archive, '拉曼光谱')['hits'][0]['destination'])
    print(run('restore', archive, w/'recovery')['restored'])
```

示例输出依次为 1、1、测试/光谱/拉曼测试记录.txt、1。示例文件没有学术元数据，不补造作者或出版年。真实计划需检查每一条建议和未命中。

## 计划格式

- 保留 scan 写出的 schema、snapshot 和所有 notes 路径键。case_id 必填。可增加 case 级 policy 记录映射、权限、目录规范和规则版本。只用可信工作计划。目录和计划由同一操作者独占，避免并发、设备文件和网络挂载。先在隔离工作区确认可用容量。
- rules 按示例用数组，terms 必须在同一行全部出现，匹配基于 Unicode NFKC、折叠大小写、合并空格后的子串。每个规则记录第一处原文行。多个命中目录冲突时只建议标签。只有尚未处置且原因仍为 awaiting review 的空白项会自动分配。synonyms 把归一化标签映射到规范名，未映射项默认取规范化形式。提交前核对最终拼写。术语缩写、同形异义和跨行用法需补查。
- notes 每项可填 id（唯一行键，留空则按路径派生并写入 catalog）、aliases（别名列表）、metadata（含 title、author、year、doi 等，可加期刊、文档标识、原始值等）、version（本地版本标记）、relations。关系格式为 `[{"target":"另一行ID","type":"revision_of","source":"登记第3行"}]`，target 必须引用同一计划的其他行。保留当次工单要求的关系语义。可加 uncertainty、conflicts、rights、source_id 或 decisions。所有自增字段都会进入计划，注意保密范围。
- 每个非空元数据字段及 tags、folder、version、aliases、relations 占 evidence 的同名键，例如 `{"title":{"path":"doc.txt","line":1,"quote":"原题名"},"folder":"工单规则 2，doc.txt 第 3 行"}`。脚本检查证据是否填入，原文是否支持该判断由阅读者核对。缺证据的 file 行会转入 hold。管理员签注、作者声明和脚本提取分开写。
- action 取 file（归入 folder 字符串数组）、hold（仍复制到 _review）或 skip（不复制，只留盘点和原因）。reason 必填。跳过项也会出现在计划和清单，若不能留痕须在扫描前排除。hold 不能用作权限隔离。规则生成的 suggestions 可含原文。
- 可指定 stem 为无扩展名的目标名。缺省用 author-year-title，缺值以 unknown 占位。各级去除非法字符并截至 60 字符，名称碰撞追加 --2 等。扩展名取最后一段。按原相对路径排序。主记录用 primary 布尔标注。默认主记录取首个 file，其他完全相同副本保留原路径。顶层 collapse_exact=true 时只对 file 与 file 间的非空相同字节合并目标。不同权限数据须分开运行或禁用此选项。跨平台保留名、过长路径或含特殊字节的输入应在适配层提供可逆映射。

## 操作和故障

- apply 在输出的同级临时目录建立并核验档案；成功再发布。输入、计划、输出分离。选择不存在的目标。目标存在且文件集和哈希相同则返回 unchanged；不一致会退出，不会覆盖。失败后查看标准错误，排除原因并从同一计划整体重跑，输入变化要重新 scan。不会断点续传。输出摘要和操作表描述已验证的结果，故障过程应另存标准错误和阶段说明。
- files 是物理资料。plan.json 是盘点和决策快照。catalog.json 的 rows 含 original、destination（相对 files）、id、input、duplicate_of、review_candidates、warnings 等。operations.json 的 copy/alias/skip 分别表示独立副本、指向已存副本、跳过，按路径可反查。index.json 保存可检索元数据、别名和文本行，可能包含完整原文。仅在获准范围内交付。
- verify 重新计算文件摘要和索引，检查映射与日志的一致性。独立保留原始清单用于交叉核验。该检查不能识别全套证据一同被改写的情况。restore 在全新位置回放并核对已归档文件及相对路径，不复原空目录、时间戳、权限、链接或被跳过项。归档树内部不使用链接。扫描发现链接、不可读目录等记入 issues，根路径含链接拒绝执行。
- search 在字段与正文按参数做字面 AND 检索，输出各词首处证据，先按正文“词与行”命中数降序，再按 ID 排序。仅为定位线索。大于 8 MiB 的单文件、疑似二进制、PDF 或无法解码的文本不建正文索引。非空字段仍可检索。仅凭文件头无法诊断 PDF 有效性或加密状态。索引及日志全部读入内存，限规模可控的库。敏感全文、超大集合、OCR 和外部文献管理系统应另按授权适配。
