---
name: source-linked-pathway-drawing
description: 阅读论文、实测数据和工作单，绘制或局部修改具有区室、证据定位和可编辑图元的生物机制图，导出 SVG、PDF、PNG 和结果清单。
---

# 生物机制图与通路图

在 `/input` 阅读 `task.md`、`case.json`、`material.json`、`artifacts/figure-workorder.json` 及实际附件。以工作单给出的科学问题、图面尺寸、格式、命名、必画关系与改稿范围为准。用 Python 3.9+、Matplotlib 3.6+；依赖可用 `python -m pip install matplotlib` 安装，Harbor 内用环境清单中已装工具。下文的输出路径、图稿名称可以替换为工作单要求的值。

## 准备图稿

先阅读原图与图注，记录物种、实验条件和被测对象。沿输入、分支、汇合、反馈和终点追踪箭头。工作单内嵌科学材料时，引用原字段或记录行；论文随附时，使用 PDF 页码和面板号。只有来源链接时，按环境许可读取原文，记录实际可核对的定位。资料不能支持方向的关系，使用无箭头关联并在 `exceptions` 中解释。

将科学判断写在 `/app/work/plan.json`。可直接从[最小图稿与编辑示例](examples/minimal.md)开始。

- `evidence` 是来源字典。每项含 `material`、`locator` 和能支持图中陈述的简短 `claim`。JSON 材料可加 `pointer` 定位原字段，脚本会读取并保留该值。将背景通路与本文实验观测用不同证据 ID 表达。
- `nodes` 保留稳定 `id`、`label`、`sources`。让标签区分基因、蛋白、复合物及修饰态，来源中实际出现的同义名可用 `aliases`。区室和实体类型分别记为 `compartment` 与 `entity_type`。同一物质转位时在两处各给一个节点，用 `transport` 相连。
- `edges` 每项含 `id`、`from`、`to`、`kind`、`sources`。激活、抑制、结合、磷酸化、转位、关联分别用 `activation`、`inhibition`、`binding`、`phosphorylation`、`transport`、`association`。边的 `direction_basis` 说明原图、干预或观察能支持的方向。用 `claim_type: proposed` 保留作者提出的作用，并以虚线表示。方向缺失用 `uncertain` 无向虚线。图例从实际边生成。
- 采用已知区室时给 `lanes` 各项填 `id`、`label`、`sources`，节点用 `lane`、整数 `step` 定位。需要忠实复现原图时指定 `canvas`、节点 `box: [左,上,宽,高]` 和 `panels`。长路由可指定 `via` 折点与 `label_xy`。
- 将实验观测与背景通路分区，`findings` 记录陈述、来源、样本与比较条件。排版前逐一列出工作单点名的观测面板，每个面板单设 `evidence` 项，把需要对照的组名逐项写入 `show_conditions`。单组也写一项。把每项对应到能看到原始观测的图元，按原图核读分布、单位、时间点和已有比例尺。精确数值另引相应的表、坐标或正文。

## 选取原文观测

用 `python scripts/source_panel.py /input/paper.pdf --page 2 --out /app/work/page.png` 打开指定页的选区底图。PDF 页码从 1 起，预览为 144 dpi，图片附件直接用原像素。按底图左上角为原点读取 `[左,上,右,下]` 像素坐标，保留条件标签、轴刻度、单位与比例尺。单独导出裁片时加 `--crop 左 上 右 下`。PDF 裁图依赖 Poppler 的 `pdftoppm`（Debian 包 `poppler-utils`），图片读写用 Pillow（随 Matplotlib 安装）。

例如某个原图面板的 `show_conditions` 为 `["control","treated"]`。若两组都在同一选区，将以下示意项加入 `insets`，换成实际来源、选区和画布位置。若两组分散，分别给选区命名并只填各自可见的条件。

```json
{"id":"paired-images","sources":["micrographs"],"conditions":["control","treated"],"crop":{"page":2,"xyxy":[80,120,640,420]},"box":[40,180,460,255]}
```

`sources[0]` 的 `material` 指向相对 `case.json` 的原文件。`pathway.py` 会按选区裁图，保存像素、页码和坐标，等比例嵌入。已有裁片可用相对 `plan.json` 的 `path`。自定义排版同样在 `element_evidence` 写入可选中的 SVG `id`、`visual_source` 和实际可见的 `conditions`。有原始数值时可直接绘制数据点或区间，把原始行定位写入该图元的 `data_rows`。

## 绘制与编辑

```sh
S=/skills/weekly-skill/scripts
python -X utf8 "$S/pathway.py" /app/work/plan.json --case /input/case.json --out /app/output
```

脚本从同一图稿排版并生成 `figure.svg`、`figure.pdf`、`figure.png`、可复跑的 `figure-source.json`、`evidence-map.json`、`changes.json` 及 `result.json`。SVG 的命名图元带来源 ID 和可查看的证据说明，原图裁片随源稿保存。用 `--stem NAME` 修改图件名，`--dpi` 设置导出分辨率。将额外契约字段、具体局限和人工审图结论写入 `--fields /app/work/fields.json`。

工作单要求源稿改动时，按原图元从实际起始稿生成两个版本。对于已有图稿 JSON 或刚画好的草图，给上述命令加 `--edit /app/work/patch.json`，保留编辑前的 `before.svg` 和 `before-source.json`。对于给定的原始 SVG，先复制到 `before.svg`，再运行 `python -X utf8 "$S/edit_svg.py" ORIGINAL.svg patch.json --out /app/output --render`。SVG 补丁格式见示例。SVG 编辑导出使用 Inkscape、rsvg-convert 或 CairoSVG。已有 SVG 的图元来源表按实际原文补齐，然后调用 `case_result.py finish --case /input/case.json --out /app/output --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --record changes.json --fields /app/work/fields.json`。

打开最终 PDF 或 PNG，按实际交付宽度查看箭头末端、T 形抑制线、标签间距、区室边界和图例。逐项对照工作单与 `result.json → compliance_checks → observation_coverage`，放大每个命名图元，比对原页上的组别、时间和尺度。程序核对已声明条件是否有对应 SVG 图像或来源行绑定的数据图元，缺项时返回 `partial` 并保留其余图稿。条件归属、裁切内容和标签可读性以实际成图为准。用证据表的 `labels_to_review`、`edges_through_nodes`、`labels_over_nodes` 定位需要调整的图元。来源不足时在 `uncertainty` 写明受影响的观察。运行 `python -X utf8 "$S/check_result.py" /input/case.json /app/output/result.json` 检查实际根字段和文件。
