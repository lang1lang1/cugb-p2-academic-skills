---
name: scientific-diagram-editor
description: 从论文、表格或草图提取科研实体、关系与层级，绘制可编辑矢量示意图，按工作单局部修改原始 SVG 并导出目标尺寸的 PDF 和 PNG。
---

# 科研示意图生成与编辑

从实际工作单确定读者需要看懂的关系、必须保留的图元、目标尺寸及文件名。输入可以是原始文件，也可以是材料 JSON 中带字段定位的文字、表格或关系记录。执行入口是 `/skills/weekly-skill/scripts`。

```sh
S=/skills/weekly-skill/scripts
python -X utf8 "$S/case_result.py" inspect /input
```

读取 `case.json`、`task.md`、`material.json` 和实际附带的工作单、图稿及数据。对每项关键关系确定起点、终点、方向、成立条件与来源位置。原图中箭头、端点或上下标不清时打开原页；数据表保留列、行与单位；内联材料保留文件、字段路径及所支持的具体结论。对相互冲突的陈述记录差异，将尚未确定的关系留作注释。按任务语言书写图面与图例。

## 已给可编辑源稿

从原件副本修改。先查看原稿渲染，再用 `edit_svg.py --inspect` 查看实际 ID 和文本。把请求翻译成针对既有 ID、子图元或唯一旧标签的 JSON 补丁，保留原稿和补丁。脚本比较前后 SVG 的真实层次、几何、ID 及改动范围，保存 `changes.json` 和 `svg-audit.json`。局部改字、改色的完整调用见[补丁示例](examples/minimal.md)。源图引用外部图片或字体时，在导出位置保留相同的相对引用和素材。对重连、移动或增删图元，从源 DOM 精确修改目标对象，同时记录变更的端点或位置及原文依据。

## 从材料绘制新图

1. 将证据写入 `plan.json` 的 `evidence`。每个节点与连线使用稳定 ID 和 `sources` 引用。过程步骤按时间排序，包含关系用命名面板和节点 `panel`，并列实体并排，共同起点或终点通过显式分支/汇合表现。只有来源支持方向时才使用单向箭头。图中出现的操作、测量值、时间、单位和边界条件都须能在材料中定位。
2. 用 `box`、`from_port`、`to_port`、`via` 放置关键端点。分区较多时可用 `layout_diagram.py structure.json --out plan.json` 将 `lanes:[{id,label,sources}]` 和节点的 `lane`、从 0 开始的 `step` 转为坐标。可在 `relation_types` 统一定义材料中的关系类型和符号，边通过 `relation` 引用。`legend: "auto"` 根据本图实际使用的类型、线型和颜色生成同一图例。检查图例能否可靠区分各类关系。
3. 按真实栏宽设置 `width_mm`，用 `canvas` 控制比例，从同一源规格导出真实矢量和位图。需要来源保留型编辑时先保存原版，再应用指定修改。规格补丁可用 `--edit patch.json` 重新生成所有输出。

```sh
python "$S/figure.py" diagram /app/work/plan.json --out /app/output --dpi 300
```

## 核对交付

按交付尺寸打开最终 PDF 或 PNG，逐条顺着箭头走一遍，检查文字、层级边界、暂定线型和图例。检查输出的 `labels_to_review`、`labels_over_nodes`、`edges_through_nodes`，对真实遮挡调整位置后重新导出。用 `pdfinfo` 核尺寸、`pdffonts` 核字体嵌入，PNG 用图像尺寸与工作单 DPI 核对。按案例命名文件，将源图元、证据定位与真实检查结果填入输出 JSON。示例命令按实际文件取舍参数。

```sh
python -X utf8 "$S/case_result.py" finish --case /input/case.json --out /app/output --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --record changes.json
```

已有 SVG 的实测审计可通过 `--audit svg-audit.json` 挂入结果。额外的原始契约字段用 `--fields /app/work/fields.json` 补入。材料缺失、字体不支持或导出失败时，保留成功生成的源文件，写明受影响的内容和实际错误。

依赖为 Python 3.9+。新绘图使用 Matplotlib 3.6+ 与目标语言字体，环境允许安装时用 `python -m pip install matplotlib pillow`。现有 SVG 的解析和修改仅用标准库。导出按环境使用 Inkscape、librsvg、CairoSVG，或 Chromium 与 Poppler 的 `pdftoppm`。Windows 中文终端读取 JSON 可使用 `python -X utf8`。
