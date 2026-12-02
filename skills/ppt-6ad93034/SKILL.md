---
name: scoped-academic-deck-edits
description: 从论文和模板生成原生学术 PPTX，或按页与对象修改现有汇报，核对原文、编辑范围、讲稿和真实导出件。
---

# 学术 PPT 生成与编辑

把工作单、论文、起始稿和目标模板作为四种独立输入。交付可编辑 PPTX、实际 PDF 与逐页 PNG、页级证据、变更记录和案例 `result.json`。局部编辑从起始稿出发；新稿按目标模板的真实母版与占位符排版。

## 调用

```sh
S=/skills/weekly-skill/scripts
mkdir -p /app/work /app/output
python -B -X utf8 "$S/case_result.py" inspect /input
cat /input/task.md
# 使用工作单实际列出的路径
pdftotext -layout -enc UTF-8 /input/paper.pdf /app/work/paper.txt
python -B -X utf8 "$S/deck.py" inspect /input/starter.pptx --out /app/work/starter.json
```

1. 读任务中的模式、目标受众、时间、总页数、语言、模板和要求原样保留的内容。对工作单点名的每份材料，打开实际文件。PDF 物理页从 1 起算，正文印刷页另记在 `locator`。双栏论文用原页图核对上下标、单位、图注与列归属。
2. 编辑任务用 `starter.json` 的 `slides` 定位原页、备注、对象 ID、英寸坐标、表行列或图表的系列/数据点。一个编辑对应一条指令，记录原因。原稿上的其他科学主张也填页级证据，保留原稿为上一版。新建任务先确定问题、方法、主要结果、适用范围的讲解次序，压缩到要求的页数。每页写不同的讲解动作和材料定位，时间按页分配。
3. 把实际计划写入 `/app/work/plan.json`。运行所选命令。`deliver.py` 一次完成制作、渲染、源文件重开、差异比对、原文定位和案例契约核验。用 `--filename` 覆盖自动从工作单选出的 PPTX 名称，`--fields` 补充案例专用的结果字段。

```sh
python -B -X utf8 "$S/deliver.py" edit --case /input/case.json --source /input/starter.pptx --plan /app/work/plan.json --out /app/output
# 从已提供的模板新建时
python -B -X utf8 "$S/deliver.py" build --case /input/case.json --template /input/template.pptx --plan /app/work/plan.json --out /app/output
```

4. 打开成品 PDF 或每张 PNG。在真实页面上读标题、脚注、坐标轴、图例、上下标、单位和图注，核对重叠与裁切。编辑稿重点对照编辑前后同一位置。记录实际发现，必要时改计划重跑。多轮编辑用不同的版本目录，下一版的 `--source` 指向上一版 PPTX；回退时直接打开对应的源稿。正式交付放工作单指定的最终文件。

## 编辑计划

`edits` 中的 `slide`、`paragraph`、`row`、`column`、`series`、`point` 均从 1 起算。`shape_id` 使用检查结果中的真实 ID。`reason` 记录此次修改解决的具体问题。

| kind | 输入与实际行为 |
|---|---|
| `replace` | 指定 `shape_id`、`before` 和 `after`，替换一个连续文本片段，可跨文字运行。目标在多个段落重名时指定 `paragraph`。保留片段外的文字样式。 |
| `rewrite` | 指定整个原文字框的 `before`，`after` 是段落字符串数组，或带 `text` 和 `level` 的数组。可压缩、扩写、换语言。保留文本框和段落样式。改写段落采用首个文字运行的字体属性；需精确保留混合样式时使用 `replace`。 |
| `replace_cell` | 指定原生表的 `shape_id`、`row`、`column`、`before` 和 `after`。 |
| `chart_value` | 修改单个原生分类图的 `shape_id`、`series`、`point`，提供数值 `before`、`after`。同步修改图表缓存和内嵌工作表的源单元格，记录实际工作表地址。只支持纵向数值区域的常量单元格。外链、公式数据、组合或特殊图表需检查源数据和工作簿后再编辑。 |
| `caption` | `anchor_id` 指定图或表，`text` 写精确图注与编号。默认选择其下方或上方空白，长图注用 `height`、`font_size`。也可给 `side` 或完整 `box`。 |
| `move`、`notes` | 前者指定 `shape_id` 与 `box` 调整几何，后者用 `text` 写入原生演讲备注，可提供原文 `before`。 |

编辑计划还可用 `text`、`table`、`chart`、`picture` 插入原生内容。编辑器把实际发生变化的包成员叠加回原始 Office 包，记录修改前后的对象 ID、文本、坐标或单元格。已有形状、备注、主题和原包附件由差异审计复核。

## 新建与证据

`slides` 中每页用 `layout` 选择已有布局，用 `title`、`slots` 填真实占位符。重名布局可写 `[母版索引,版式索引]`，两者从 0 起。`slot_boxes` 可改指定占位符的完整四个坐标，`elements` 放图、表、短文字。所有 `box` 单位为英寸 `[左,上,宽,高]`。数值对比用 `chart` 的 `categories`、`series: [{name,values}]` 和 `ylabel`，可用 `label_format` 显示原始小数精度。用 `table` 的 `rows` 展示精确数值；`picture.path` 为计划文件相对路径，保留原比例。只有位图且没有精确数值时引用原图，并注明图号与读值限制。`sources` 可挂在页与图元上。`duration_seconds` 既可按页写也可约束总时长；`speaker_script: true` 另存原生备注为 `speaker-notes.md`。

编辑的 `pages` 与新建的 `slides` 都应覆盖全部页。写 `role`、`claim`、`sources`，需要时写 `uncertainty` 区分材料缺失、无法判断和外推限制。每个科学出处写 `material` 和 `locator`。`material` 是相对于 case.json 所在目录的真实文件。用 `pdf_page` 和 `anchors` 核对原页可提取的短句；对图像读数在 `locator` 写明图号、面板和观察条件，并在原页目检。普通文本材料可直接核对 `anchors`。对关键数字可以再绑定原生表格行或图表点，见[示例](examples/minimal.md)。

## 输出和异常

- `page-evidence.json` 给出每页的来源、布局与目标对象，`changes.json` 给出实际编辑记录。`deck-audit.json` 给出逐页对象差异、原包成员变化、主题/母版、备注、实际 PDF 页数、已提取文字和字体，以及页码、原句和数值核验。文字包含关系只能帮助定位，科学结论仍按原论文的研究对象、比较条件和指标解释。
- `applied-plan.json` 保存复跑计划，`version.json` 记录它的素材目录、上一版、模板和实际导出件。`result.json` 沿用原 `case_id` 与 `output_contract`。补交工作单指定的其他产物后，可用 `case_result.py finish` 组装结果，并运行 `check_result.py /input/case.json /app/output/result.json` 核对。
- 要求一处替换但原文歧义、源值不符、槽位不可用或图注无空间时，按报错检查实际 PPTX，缩小目标或给出测得的坐标。输入不可用时记录失败阶段与原因。原文引句、数据格或导出不完整时结果为 `partial`，保留已制作的 PPTX 和实际能够打开的文件。无需为填满模板补造结果或曲线。

运行环境为 Python 3.9+、python-pptx 1.0.x（带 lxml 与 XlsxWriter）和 Pillow。可用 `python -m pip install 'python-pptx>=1.0,<2' Pillow`。渲染使用 Linux LibreOffice 或 Windows PowerPoint，Poppler 提供 `pdftotext`、`pdftoppm`、`pdffonts`。PNG 也可经 pypdfium2 与 Pillow 生成。优先使用案例环境已有工具。交付必须来自最终 PPTX 的实际导出。
