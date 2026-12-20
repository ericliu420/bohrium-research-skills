# 配置、账本与复跑说明

版本 1.0.0。脚本与教学小表随包提供。阅读 example/rules.json 后再填写本例配置。编码使用 UTF-8 JSON，重复键会报错。输入表字段名精确匹配，标识符按文本读取，前导零保留。

## 配置字典

|设置|含义|
|---|---|
|source、basis|原始材料定位和主键、去重依据。另保存实际来源文件与工作单的摘要和版本|
|encoding、sep|默认 utf-8-sig 和逗号。制表符写成 JSON 的 \t。使用 Python 编码名称|
|key|有序列名数组，须唯一识别记录语义。不得使用输出保留名或原值、原单位列|
|metric、value、unit|指标列、数值列、单位列。metric 若存在须加入 key。仅单指标时可省略 metric 并把规则键设为 *。省略 unit 需要显式处理空单位或采用已授权的数值后缀|
|fields|键列名到规范化选项的映射。允许 missing 数组、allowed 白名单、date 日期格式。例如 %Y-%m-%d，或 %Y-%m-%dT%H:%M%z。带偏移量的时间转 UTC，无偏移量不猜时区|
|duplicates|默认 review，全组隔离。first_equal 仅当全组有效且目标数值精确相等才保留首条。valid_only 可在同组还存在无效行时保留首个有效值，前提是全部有效值一致且工单明确允许。冲突永不自动选优|
|rules|规范化指标名到规则的映射。逐指标独立匹配，未知指标隔离。无默认物理阈值|

### 单指标规则

|设置|语义|
|---|---|
|ref|规则依据及定位。包括单位、缺失、阈值和来源|
|target、units|目标单位及允许换算表。每个规范化原单位映射为 ["倍率","偏移"]，结果为原值 × 倍率 + 偏移。倍率不能为零，无单位仅在有依据时使用空字符串键|
|number、unit_text|数值文本及单位文本的规范化选项。默认仅去首尾空白。键列也使用相同选项|
|missing|处理后文本到自定义原因码的映射，原因不得含竖线。空白默认 blank。明确列出的检出限标记先匹配，其余以比较符开头的值隔离为 qualified_value|
|decimal、pattern|小数分隔符默认点，可改为逗号。pattern 为数值词法的附加整串正则，不能用于放宽默认语法。允许十进制正负号和科学计数。禁止直接掐掉非数字字符|
|suffix|默认 false。启用时从值尾按最长匹配已知单位，前面必须是数值。与单位列不符时隔离。只在明确允许混写的字段使用|
|min、max、integer|换算后闭区间硬约束和整数约束。违例保留换算候选、隔离成品值。省略表示不限制|
|warn_min、warn_max|越界只标记 check_range。不要把组间真实差异当作测量错误。软硬上下限和因子使用字符串或整数|

规范化按下列顺序执行。nfkc 为 true 才作 Unicode 兼容规范化，strip 默认 true，spaces 为 true 才折叠空白，casefold 为 true 才折叠大小写，最后 aliases 按字面查表一次。未列别名原样保留。留意 NFKC 会改变上标和某些符号。若字典要求保留外部空格，显式关闭 strip。日期字段采用 Python strptime 语法，未提供时区的本地时间与有时区时间不得自动合并。

## 输出与计数

- source.dat 是逐字节输入副本。rules.json、clean.py 保留实际执行版本。manifest.json 记录输入名、版本、UTC 时间、各文件 SHA-256。另存适配前原件定位、适配脚本及日志。重复运行仅比较业务表与报告，运行时间会改变。
- audit.csv 每条输入对应一条记录。_record 是表头后从 1 开始的逻辑序号，多行引号字段不能按物理行号定位。raw_record 保存所有解码后的原字段，key_changes 保存规范化前后值。raw_value、raw_unit、token、unit_token、factor、offset、candidate、rule_ref 分别给出源值、源单位、标准词形、换算参数、候选和依据。候选可能未通过检查，不得当作成品值。
- clean.csv 仅含可用记录及键、汇总值 _value、目标单位 _unit、状态与链接。exceptions.csv 含 held 及 duplicate 的完整原始证据。严格文本或 Decimal 导入，避免表格软件自动变更编号或执行公式。缺失占位行的成品表可由 audit.csv 按工单投影，保持值空缺并随附原因。
- _duplicate 中 exact 表示整行原字段相同，equivalent 为键和有效数值等价，incomplete 存在无效项，conflict 至少两个不同有效值。_linked 指向保留者，若无保留者指向本组首条供索引。无效键不参与去重。
- quality.json 中 records = kept + exceptions，exceptions = held + duplicate。未出现的计数类别按 0 解释。fields 记录每个原字段纯空白数、原始基数和键修改数。metrics 以每个规范指标的全部输入为分母，missing 仅计 missing/ 开头的原因。reasons 可含多项键错误及一个主要数值原因，不能相加当作行数。warnings、parses、rescaled 分别按输入行计软警告、取得候选、非恒等数值换算，可能含后续隔离或重复。unit_relabels 仅计保留行原单位文本与目标不同。duplicate_rows 计行，duplicate_groups 计组。
- verify 校验文件摘要，从快照与配置回放整个账本，再从落盘结果核对主键唯一性、记录覆盖、重复指向、分区与报告。可用保存的副本在新目录重跑。它无法判定配置是否符合文献，也不能保证人为改写清单后的来源真实性。

## 维护边界

面向能装入内存的汇总表。十进制运算精度 96 位，输入有效数字上限 96，调整指数绝对值上限 500，超界或不精确操作不发布为有效数。脚本不推断置信区间、近似匹配、非线性转换或分层优先级。需要扩展时在工作区保留版本、依据和对应边界测试，核验前后表头、所影响的键和行数，再写交付结论。
