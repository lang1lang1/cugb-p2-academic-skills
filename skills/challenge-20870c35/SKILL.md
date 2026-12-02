---
name: academic-talk-narrative
description: 把给定论文、研究记录或已有稿件组织成适合指定听众和时长的学术汇报，按原生模板交付可编辑 PPTX、页级证据、演讲者备注与问答。
---

# 学术汇报内容组织

从研究材料中挑出听众需要理解的一条结论，并交付能直接讲、能回到原文核对的页面。输入是任务说明、论文或数据、现场要求及提供的模板或原稿。适用于组会、答辩和评审汇报。研究数据、科研图像和实验结论以提供的材料为准。

## 先定现场任务

读 `/input/task.md`、`case.json`、实际工作单及附件。运行 `python /skills/weekly-skill/scripts/case_result.py inspect /input` 可一次看到文件名、输出契约和工作单内容。提取语言、听众、报告目的、正文页数、是否另计封面或问答、现场时长、指定图表、必交文件与原稿可改范围。已有 PPTX 用 `deck.py inspect` 读出母版、版式、占位符、图元 ID 和原备注。工作区用 `/app/work`，交付目录用 `/app/output`。

在 `plan.json` 的 `brief` 写下 `audience`（已知什么、最可能卡在哪里）、`goal`（离场能回答的具体问题）、`selection`（选哪条证据进正文，哪项留给哪类追问，以及原因）。用听众要解决的事安排顺序，例如：

| 场合 | 正文顺序 | 常见的问答材料 |
|---|---|---|
| 跨学科或新生组会 | 从可理解的判断入手，用一个原文例子建立术语，再读一个结果与适用条件 | 公式推导、额外数据集、个别反例 |
| 同领域进展组会 | 决策卡在哪里，到底改了什么，哪组对照解决了疑问，下一步需验证什么 | 参数选择、失败分析、替代解释 |
| 答辩 | 既有方法留下的具体缺口，作者贡献，同条件比较，创新边界 | 对照公平性、消融、能否推广 |
| 证据评审 | 先给可成立的结论及限定，紧接最有区分力的比较，再谈影响判断的局限 | 样本选择、测量口径、替代解释 |

任务指定的顺序优先。短讲把开场问题放在封面，给最难读的图表留讲解时间。缺少对照或重复测量时，把结论写到观察本身，相关性、因果性、显著性分别按原文表述。

## 让主张找到证据，让证据找到页面

1. 通读摘要、方法、结果与讨论，回到记录数字和适用条件的原页。用 `source_pages.py read /input/paper.pdf --out /app/work/paper-pages.txt` 按物理页提取全文；`--pages 2 4` 可读指定页。从图表标题、单位、图例、脚注和相邻方法段追到样本数、对照、分母、单位及不确定性。不要把不同实验、参照集、统计量或子组的值拼成一次比较。
2. 每个将上屏、口述、回答追问的实质主张，在 `evidence` 字典录一次。键自取。值写 `material`、PDF 物理页 `page`（自 1 起）、`locator`（印刷页、节、图表号与具体行/列或面板）、`claim` 和影响解释的 `scope`。实验设置与结果跨页时分别建条目。可检索证据给 `anchors` 写原页的短词组、数值行或标签。扫描图用肉眼核对位置、轴和图注。图中只能辨出方向时只报方向；用估读值须注明估读。对附表或文本用文件名及单元格/小节定位。
3. 每个 `slides` 项写 `role`、`title`、`choice`（听众为什么此时需要这页）及 `sources`（证据键列表）。一页回答一个问题。标题给出可成立的判断，结果页把可核对的数字、比较对象和实验条件留在可见区域。对表格、图表或关键文本在 `elements[].sources` 或 `slot_sources` 绑定对应证据，导出映射会记录实际 shape ID 及表格值。看不到图表的听众只听标题仍应能复述结论。
4. 每页 `notes` 写讲者真正会说的话。给第一次出现的概念一个例子，指明观众该先看哪一行或哪条轴，解释为何这个差别支持标题。用 `transition` 单写自然的承接句，提出下一页要解答的问题，末页回到开场的判断。把朗读正文的时间写入 `duration_seconds`。需要逐字讲稿时在计划根设 `notes_mode: "script"`，独立讲稿加 `speaker_script: true`。原生备注自动包含时长、讲稿、转场和出处。
5. `qa` 为工作单要求的问答条目，每项用 `question`、`answer`、`slide` 和 `sources`。从一页最易遭到质疑的推断反推问题，先给能当场说出的短答案，再给支持材料或剩余不确定性。问题可以覆盖机制、对照、样本外推广，按材料取舍。只在要求备用页时加入 `track: "backup"`，正文计时单独累计。QA 文档与页级映射会保留追问对应的页号和证据。结论若依赖某一限制，应当在正文可见。

## 生成、排练、交付

从 [可运行的最小示例](examples/minimal.md) 取计划字段和命令。可编辑页选择现场模板内的实际 `layout`（同名用从 0 起算的 `[母版索引, 版式索引]`），用 `slots` 填占位符，用 `elements` 填原生表、图、文本或按原比例保留的图片。`box` 和 `slot_boxes` 以英寸给左上宽高。页数计入工作单要求的全部页。需局部编辑时用示例中的 `edit`，保留其余页面及备注。

```sh
S=/skills/weekly-skill/scripts
W=/app/work
O=/app/output
mkdir -p "$W" "$O"
python "$S/source_pages.py" verify "$W/plan.json" --input /input --out "$O/source-check.json"
python "$S/deck.py" build "$W/plan.json" --template /input/template.pptx --out "$O"
python "$S/render_deck.py" "$O/deck.pptx" --out "$O"
```

工作单另定文件名时给 `build` 加 `--filename 名称.pptx`，后续使用该名称。直接从任务时长和页数设定下列 `SECONDS_REQUESTED` 与 `SLIDES_REQUESTED`，并按是否提供模板使用 `--template`：

```sh
python "$S/audit_deck.py" "$O/deck.pptx" --plan "$W/plan.json" --template /input/template.pptx --expect-slides "$SLIDES_REQUESTED" --expect-seconds "$SECONDS_REQUESTED" --renders "$O" --out "$O/deck-audit.json"
```

审计重新打开 PPTX，对照演讲顺序、原生备注、转场和正文累计时间。逐字讲稿按 `--words-per-minute`（默认 130）与 `--cjk-per-minute`（默认 240）分别估算实际讲词和读图余量；这是一项排练估算。对负余量先删重复说明、将次要比较移入问答，再分配秒数；有较长余量时试讲图表、补讲必要推理。提词式备注只核对节拍与承接。逐页打开最终 PNG，比对原图，查看引用、公式、表头、图例及嵌入的中文或专业符号，修正后重导该版本。抽查 PPT 中的表格、图表及备注可编辑。

用 `case_result.py finish --case /input/case.json --out "$O" --source deck.pptx --export deck.pdf ... --evidence page-evidence.json --record changes.json --audit source-check.json deck-audit.json render-record.json` 收束结果；用实际 PNG 和其他指定的真实文件替换省略号。将逐页目视结论、实际变更、未决证据按契约写入 `--fields "$W/fields.json"`。最后 `check_result.py /input/case.json "$O/result.json"` 核对原始字段及文件。材料缺失记文件名和受影响的页，证据不足记不能判断的结论，工具失败记失败步骤并保留可编辑稿与已产生的预览。

依赖 Python 3.9+、python-pptx 0.6.23+、Pillow（可用 `python -m pip install python-pptx Pillow`）。读 PDF 用 Poppler 的 pdftotext 或 pypdf。渲染用 LibreOffice 或 Windows PowerPoint，转 PNG 用 pdftoppm 或 pypdfium2。优先用环境清单中的已有工具。无文字层时查看原 PDF 页图；字体缺失时用可用的同文字体重导并说明变化。
