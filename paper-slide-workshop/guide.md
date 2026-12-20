# 使用指南

版本 1.0。原创 Python 3.10+ 工具。构建需 python-pptx 1.0.2 与其依赖 Pillow、lxml。check 使用 PyMuPDF 的 pymupdf 模块。render 调用 PATH 内已安装的 LibreOffice。优先使用环境已有工具，仅在获准安装的本地环境使用 `python -m pip install python-pptx==1.0.2 PyMuPDF`。仅处理已授权的可信无宏模板副本。所需字体、许可和软件版本以实际环境为准。

## 运行

```sh
S=/skills/weekly-skill/scripts
cd /app/work
python3 -B "$S/workshop.py" inspect template.pptx > slots.json
# 阅读实际材料，编写 plan.json
python3 -B "$S/workshop.py" build plan.json v1
python3 -B "$S/workshop.py" render v1
python3 -B "$S/workshop.py" check v1
```

每次构建用新目录，输出 talk.pptx 和 map.json。render 以独立用户目录调用无界面 LibreOffice 生成 talk.pdf。若已有指定渲染器，改用其导出同一路径的 PDF，再运行 check。check 输出逐页 PNG 和 render.json，列出 PDF 字体、抽取时找不到或顺序不符的文本位置及 PDF 摘要。需用目视复查消除抽取器带来的假警告。最终另记真实查看过哪些页面、软件版本与通过情况。不要把 map 中待渲染标记误当成最终验收结果。

## 输入字段

plan.json 用 UTF-8。路径相对本配置文件。inspect 中 master 和 layout 均从零计，占位符 idx 直接采用真实编号。

- case_id、audience、budget_seconds、min_pages、max_pages 来自任务，用同一上下界表达精确页数。template 为 PPTX 路径，template_sha256 从 inspect 取。mode 为 new 时丢弃示例页并按原生版式建页，edit 按页原位修改实际起始稿，每个既有页都须对应同一布局，允许尾部加页。两个文件同时存在时先核对模板归属，不兼容时另做迁移适配。new 使用 python-pptx 内部关系操作，升级须重测。两种模式都沿用原主题与布局，文本框内的局部强调样式可能被清除。脚本不自动迁移自定义页脚、放映分节、动画或链接。
- evidence 是以自定义唯一编号为键的对象。每条含 file（UTF-8 原文或可靠转写）、quote（连续原句）、locator（文件标识、页码、段落、表行列或图号）。重复引文须填 start，按去 BOM 后原始字符串从 0 计字符，保留原换行。可填 sha256 锁定文本版本。原始 PDF 的摘要、抽取工具、页对应与改写依据可增设字段保存。脚本核对字面定位，不判断逻辑蕴含。
- pages 按讲解顺序排列。每页含 claim、refs（证据键数组）、uncertainty、整数秒 seconds、口头讲解 notes、过渡 transition、master（默认为 0）、layout、items。附加字段如方法条件、推算和变化理由会在 map 原样保留。notes 与 transition 写进真正讲者备注，原始备注需要保留的内容先合并。每页至少一项原生文字。页面本身只呈现 items，请将标题、必要限定与可见引文明确放入其中。
- 每个 item 指定 idx 和 refs（本页引用子集）。文字项 text 用换行分段，遵循占位符层级。图片项 figure 需独占可用的空内容框，按其区域等比放入独立图对象。已占用的图片占位符不可直接覆盖。不要让遗留原对象压住新图。
- 图片配置示意为 `{"idx":2,"refs":["c"],"figure":{"source":"c","number":"Fig. 3b","file":"panel.png","sha256":"填图像文件真实摘要","kind":"measured","provenance":"原文页码、裁取边界和处理记录"}}`。kind 取 measured、schematic、model、external 或 illustration。原图注引用与本页文字均需出现编号，程序只检测包含关系，特别检查 1 和 10、主图与子图、前缀相同的情况。摘要只确认被置入文件的字节一致，仍须核对原图与标注。
- 构建后回读每页文本、版式、图片字节、备注。map 保存原始与导出母版、主题、布局文件摘要，按秒计的页序与开始时间，以及布局警告。尺寸和密度为粗筛，无法预测实际换行。母版差异可能来自序列化，须复核。若插件对特殊版式支持不足，保留来源和计划，改用宿主原生工具并重新生成证据对应表。

## 最小调用示例

仅用于本地教学。在可写空目录执行，S 指向实际脚本目录。

```sh
python3 -B "$S/example.py" toy
python3 -B "$S/workshop.py" inspect toy/theme.pptx
python3 -B "$S/workshop.py" build toy/plan.json toy/out
```

示例程序写入自拟英文清点记录，甲批 8 件、乙批 10 件，未测强度，同时生成示例模板和可直接查阅的完整配置。第一张提问，第二张报告乙批多两件并限定不可推断强度。示例构建输出为 `2 pages, 40 seconds, 0 warnings, 0 template changes`，每页规划 20 秒。检查文件时可将预算改成 39 秒，另选输出目录重试，应得到 time budget 错误。真实评测禁止用该虚构材料替代实际输入。
