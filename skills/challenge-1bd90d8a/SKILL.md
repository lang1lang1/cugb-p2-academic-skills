---
name: source-bound-data-charts
description: 从科研原表、论文或现有 SVG 生成和返修可编辑图稿。支持分组柱、折线、散点、多面板、误差区间和单位换算，可将导出 SVG 的实测坐标逐一核回原表单元格。
---

# 科研数据图表生成与编辑

读 `/input/task.md` 和 `case.json`。以实际工作单的图型、改动、尺寸、文件名和结果契约为准。运行 `python /skills/weekly-skill/scripts/case_result.py inspect /input` 可一次列出工作单和数据文件。中间规格放 `/app/work`，成品放 `/app/output`。

## 确定源表和比较口径

在原论文中打开目标表、表注和描述实验条件的段落。用 `pdftotext -layout` 找页，用 `pdftoppm -f N -l N -singlefile -png` 核对跨栏、负号、小数和上下限。按工作单指定的原始数据文件核对列名、单位、类别顺序与精度。论文、补充表和现有图若有冲突，记录两个具体位置并遵循工作单的来源优先级。

用 `evidence` 在规格中记录实际文件名/版本、PDF 页和表号、列或行键、分母与实验条件；面板的 `sources` 引用相应键。工作单给的是 JSON、XLSX 或 PDF 表时，将目标记录转为 UTF-8 CSV/TSV，加上工作表与原始单元格地址、JSON 路径或论文表行列作为定位列；将这些列名放进 `source_fields`。留存转换脚本和用于复算的表。组级汇总、差值和比值要写清参与行、分子分母和公式；相邻表格里的误差或样本量要先确认对应同一观测单位。

比较图要让读者从图上读出每个点或柱代表谁、指标按什么单位汇总、哪些条件让各组可比。对读表头、表注后仍需查正文的内容，在对应证据条目里填 `figure_note`、`material`、`locator`。把来源实际给出的样本数连同计数对象写在一起；有多层取样时保留与解释有关的两层数量。用一句话写明各组共用的参考、对照或分母；仅适用于一组或一个面板时，在短句中点名。轴名、图例已经解释的内容无需重复。材料未给出的条件留空，影响解读的缺项记入结果的 `uncertainty`。

例如 `"site":{"material":"measures.csv","locator":"A2:B4, North","figure_note":"North station observed at 0, 4 and 8 h."}`。脚本把证据短句排在图下注释区，并把来源键连到 SVG 的 `chart-footer`。使用自定义布局时也要保留从短句到证据的对应。按规定尺寸阅读最终 PNG/PDF：来源中的总体、统计单位、样本规模及参考条件应能在轴名、图例或图注找到。文字过长时精简或在语义边界用 `\n` 断行。

## 写图表规格

| 需要表达的内容 | 规格中的写法 |
|---|---|
| 单系列或长表分组 | `kind` 为 `bar`、`line`、`scatter`；填源字段 `x`、`y` 和轴名 `xlabel`、`ylabel`。组别在一列时用 `series`。类别比较用柱或 `x_axis: categorical` 的点图。 |
| 宽表、单位换算 | 同一单位的多列可用 `"y":{"Measured":"measured_column","Predicted":"predicted_column"}`。每列的点仍指向原单元格。比例要显示成百分数时设 `"y_multiplier":100` 并在轴名写 %；原值已经是百分数时系数取 1。 |
| 选择行、排列类别 | `"where":{"condition":"control","site":["A","B"]}` 按原列筛选，保留原行号。类别默认按首次出现排序，指定次序用 `category_order`。连续折线按 x 连接，同一类别、同一系列有多个柱值时先确认重复测量的处理口径。 |
| 多面板 | 用 `panels` 数组逐项指定各面板的标题、图型、列、筛选、单位和样式。顶层字段由各面板继承；`columns` 指定排布列数。要用同尺度比较时给相应面板相同的 `style.ylim`。 |
| 不确定性 | `interval` 接受 `{"lower":"lo","upper":"hi","kind":"95% CI"}`。对称幅度用 `error` 指定原列、`error_kind` 写来源定义。上下限和误差幅度随数值同步换算，在 `caption` 写出误差线含义。 |
| 发表样式 | `size_inches` 设置物理尺寸；mm 除以 25.4。`style` 接受真实系列名到色值的 `colors`、`show_legend`、`legend` 位置、`show_values`、`value_format`、`xlim`、`ylim`、`yticks`、`tick_rotation`。四位小数用 `".4f"`。设置 `caption` 和 `source_credit` 可把实验条件和短引文直接放入图稿。 |

数值缺失或非有限时，脚本给出原始行列。按来源确认缺失原因和可用范围后再作图。箱线、热图、对数轴等工作单可按实际映射用 Matplotlib 自定绘制；在每个可编辑图元设置稳定 ID 并注明原始单元格、变换和色标/统计量。脚本自带的几何反算适用于它生成的线性坐标图。绘图仅需 Python 3.9+、Matplotlib 3.6+；按图面语言选用已安装的 DejaVu Sans、Noto Sans CJK 或 Microsoft YaHei。

## 生成、编辑和复核

```sh
S=/skills/weekly-skill/scripts
W=/app/work
O=/app/output
python "$S/figure.py" chart "$W/chart.json" --data /input/DATA.csv --edit "$W/style.json" --out "$O" --dpi 300
```

将 DATA.csv 换为实际源表路径。样式返修时，`chart.json` 写**修改前**的规格，补丁只写工作单指定的改动，例如 `{"style":{"show_legend":true,"show_values":true,"value_format":".2f"}}`。单独改一个面板用 `{"panel_styles":{"panel-2":{"show_legend":false}}}`。同一次调用先保存真实 `before.svg`、原规格及原映射，再对同一份数据应用补丁，导出最终 `figure.svg/pdf/png`、`changes.json` 和 `chart-audit.json`。新制单图可省略 `--edit`。将契约指定的文件名指向相应实际版本。

`evidence-map.json` 中每个 ID 都能在 SVG 找到。每行包含原表单元格和原始字符串、系列、换算系数、绘图坐标、区间和面板。审计脚本回读原始 CSV 副本，利用 SVG 绘图区的四个边界和轴限反算实际柱高、点位和区间端点，并检查折线连点、图例色键、数值标签和零基线。报告保留每个实测值及最大绝对误差。样式返修另比较前后类别、坐标、单位和区间。修正审计项后，可独立运行：

```sh
python "$S/audit_chart.py" "$O" --out "$O/chart-audit.json"
python "$S/figure.py" chart "$O/figure-source.json" --out "$W/replay"
```

工作单提供了**现有 SVG 原稿**时，直接编辑该文件。先读原稿的 ID 和子元素，写定点补丁，例如 `[{"id":"series-key","set":{"fill":"#236e86"}},{"id":"x-title","before_text":"Time","set":{"text":"Time (h)"}}]`。运行 `python "$S/edit_svg.py" /input/ORIGINAL.svg "$W/patch.json" --out "$O" --render`。脚本留存原件、实际字段变化和 XML 路径/坐标对照，再用 Inkscape、librsvg、CairoSVG 或 PyMuPDF 导出。原稿由软件项目生成时，优先保留其原生数据、项目和修改步骤。

打开最终 PNG 并将 PDF 渲染为图片，核对标签、图例、边界和中文字符。核对导出的 SVG 保留可选文本和独立图元。将观察到的遮挡、字体或来源缺口写入案例结果；已定位的裁切可通过调整版面、轴限或标签方向解决。

## 填写案例结果

```sh
python "$S/case_result.py" finish --case /input/case.json --out "$O" --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --audit chart-audit.json --record changes.json --fields "$W/fields.json"
python "$S/check_result.py" /input/case.json "$O/result.json"
```

`fields.json` 填本工作单特有字段、核对原文后对图的解读、实际不确定性与目视复核结果。解释可比的条件和差异，区分观测值、来源披露的统计量与推论。按工作单列明所有版本，带 `--record` 的文件会作为实际修改记录读入。已有 SVG 用对应的证据映射、`svg-edit-audit.json` 和工作单文件名。源表缺失、证据未能判定、工具失败分别记录原因与受影响部分，`status` 填 `partial`。审计及契约错误会把结果标为部分完成。

[可直接运行的双面板示例](examples/minimal.md) 使用教学数据，覆盖宽表、单位换算、校准区间与样式返修。
