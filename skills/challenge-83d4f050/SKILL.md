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
- 将本研究直接观察到的结果放入 `findings`，每项含具体陈述、来源、样本与比较条件。观察的时序、大小或显著性须有原表、坐标或正文支持。用另一块面板呈现观察、比较和出处。嵌回原图用 `insets`，每项含 `id`、实际裁图的 `path`、`box`、`sources` 和可选 `caption`。引用时保留轴、单位、时间点和来源。发生歧义的名称或缺少的数据写入输出的 `uncertainty`。

## 绘制与编辑

```sh
S=/skills/weekly-skill/scripts
python -X utf8 "$S/pathway.py" /app/work/plan.json --case /input/case.json --out /app/output
```

脚本从同一图稿排版并生成 `figure.svg`、`figure.pdf`、`figure.png`、可复跑的 `figure-source.json`、`evidence-map.json`、`changes.json` 及 `result.json`。SVG 的命名图元带来源 ID 和可查看的证据说明，原图裁片随源稿保存。用 `--stem NAME` 修改图件名，`--dpi` 设置导出分辨率。将额外契约字段、具体局限和人工审图结论写入 `--fields /app/work/fields.json`。

工作单要求源稿改动时，按原图元从实际起始稿生成两个版本。对于已有图稿 JSON 或刚画好的草图，给上述命令加 `--edit /app/work/patch.json`，保留编辑前的 `before.svg` 和 `before-source.json`。对于给定的原始 SVG，先复制到 `before.svg`，再运行 `python -X utf8 "$S/edit_svg.py" ORIGINAL.svg patch.json --out /app/output --render`。SVG 补丁格式见示例。SVG 编辑导出使用 Inkscape、rsvg-convert 或 CairoSVG。已有 SVG 的图元来源表按实际原文补齐，然后调用 `case_result.py finish --case /input/case.json --out /app/output --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --record changes.json --fields /app/work/fields.json`。

打开最终 PDF 或 PNG，按实际交付宽度查看箭头末端、T 形抑制线、标签间距、区室边界和图例。用证据表的 `labels_to_review`、`edges_through_nodes`、`labels_over_nodes` 定位需要调整的图元。来源不足或工具失败时保留已生成文件，记录受影响的图元、失败步骤和状态。运行 `python -X utf8 "$S/check_result.py" /input/case.json /app/output/result.json` 检查实际根字段和文件。
