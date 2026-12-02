---
name: source-grounded-graphical-abstract
description: 从论文、原始数据和图稿工作单提取一个主要科学结论，制作或编辑单页矢量图形摘要，并导出证据映射、PDF 和 PNG。
---

# Graphical Abstract（图形摘要）

先执行 `python -X utf8 /skills/weekly-skill/scripts/case_result.py inspect /input`。读取 `task.md`、原始 `case.json`、工作单、`material.json` 和实际附件。记录受众、版心、语言、指定文件名与改稿范围。输入只有字段、表格或图片时直接据其作图；引用 PDF 时打开对应页和图注，核对面板、单位和条件。中间文件放 `/app/work`，交付物放 `/app/output`。

## 从原文到主图

选出最能回答研究问题的一项发现。写清比较对象、样本和条件，再回查论文是否支持效应方向、量级和适用范围。一张图沿阅读方向安排研究对象、关键变换、实测结果。标题或收束句给出有限定的结论。选择能传达实际结构的图元：矩阵表示变量与观测，网络节点与边表示实体关系，配对点表示测量，范围线表示原文报告的两端。图注写明箭头代表流程、转化还是有实验证据的调控。仅有定性结论时给出具体观察或配对原图。

在 `/app/work/brief.json` 写明每个面板的作用。`evidence` 字典的每项含原文件名、PDF 页码/图表号或工作单字段、支撑的科学陈述。`title`、`takeaway`、`citation` 各含 `id`、`text`、`sources`；可加 `subtitle`。用 `size_mm` 和 `dpi` 设置终稿尺寸与分辨率。`panels` 含 2–4 项，各设 `id`、`heading`、`sources`，可用 `weight` 分配宽度、`caption` 概括实验条件。相同来源可由子图元继承，独立的观察另给 `sources`。

- 绘图面板用 `marks`。坐标以面板左下为原点，范围 0–1。`box`、`ellipse`、`matrix`、`image` 使用 `box:[x,y,w,h]`；矩阵有 `rows`、`columns`，图像有相对 `brief.json` 的 `path`。`path` 和 `arrow` 给定 `points`；`network` 给定 `points` 和下标对 `links`，可用 `colors` 区分类别；`text` 使用 `at`、`text`。每项均有独立 `id`。示意性点位和数量在图中标记为示意。实际原图裁切保留单位、比例尺和图号。
- 数据面板用 `chart`。`axis` 给出含单位的 `label` 和数值 `domain`；`rows` 每项含 `id`、`label` 和实际 `value`，或 `range:[lo,hi]` 及解释两端含义的 `meaning`。分类、置信区间和跨条件范围各自按原文标注。原图读数写明约值。`axis.reference` 可按材料加入有名称的比较基准。优先直接标记数据组；颜色表达不同类别时，在标签或图例中说明对应关系。

## 新图与原稿编辑

```sh
S=/skills/weekly-skill/scripts
python -B -X utf8 "$S/compose.py" /app/work/brief.json --out /app/output --case /input/case.json
```

输入示意见 [最小图稿](examples/minimal.md)。一次生成可选图元与文字的 SVG、同图 PDF、PNG、完整图稿 JSON、图元到来源的证据映射及 `result.json`。SVG 图层的 `id`、`data-evidence` 与证据表一致，复制的图像保存在输出目录 `assets/`。把 `files` 中的 `svg`、`pdf`、`png`、`source`、`evidence` 改为工作单所需的相对文件名。其他结果字段、审图观察与实际局限可写入 JSON 并传 `--fields`。保留输出内的图稿和其 `assets` 可再次运行该命令。

编辑已有 SVG 时保留原稿，运行 `python -X utf8 "$S/edit_svg.py" ORIGINAL.svg --inspect` 获取原图元 ID、文字与嵌套类型。仅对要求的对象执行补丁，用 `python -X utf8 "$S/edit_svg.py" ORIGINAL.svg patch.json --out /app/output --render` 从终稿真实导出 PDF、PNG，记录实际改变的字段并以 XML 对比检查其他元素与几何。补丁示意见最小图稿。用原稿的真实证据表补齐改动后的来源与版本，再执行 `case_result.py finish --case /input/case.json --out /app/output --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --audit svg-audit.json --record changes.json`，文件名按工作单调整。

已提供节点图稿时可用 `figure.py diagram PLAN.json --out OUTPUT` 并用 `--edit PATCH` 修改已命名节点或边。旧式 `panels/items` 分镜可由 `abstract.py BRIEF --out PLAN.json` 生成该图稿。需要自由摆放的实验通路、空间剖面或带图注的裁图，可直接用实际图元的坐标、尺寸和来源形成图稿。

## 导出与限制

新图使用 Python 3.9+ 和 Matplotlib 3.6+（可用 `python -m pip install matplotlib` 安装），并使用支持目标语言的字体。SVG 局部改稿使用标准库，导出选 Inkscape、librsvg、CairoSVG 或 Chromium 与 Poppler。优先使用环境清单中的渲染器。打开最终 PDF 和 PNG，在实际栏宽看关联方向、标签、线型、坐标单位、交叠与裁切；检查证据表的 `labels_outside_page`，发现问题后从源稿重导。执行 `python -X utf8 "$S/check_result.py" /input/case.json /app/output/result.json` 逐项核对。材料不足时记录影响到的具体陈述和图元，工具失效时保留有效文件并在结果中写明部分完成。
