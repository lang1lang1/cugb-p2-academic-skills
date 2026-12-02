---
name: native-academic-template-adaptation
description: 把真实学术演示稿迁移到给定 PowerPoint 模板的母版和版式，保留可编辑图文表、讲稿与逐页证据，导出并核验实际 PDF 与 PNG。
---

# 学术 PPT 模板与格式适配

读取 `/input/task.md`、`case.json`、`material.json` 与附带的 `artifacts/slide-workorder.json`，确定起始稿、模板、实际材料、交付文件名、语言、听众、页数和时长。用论文页码、图表号或原始数据列核实科学条件、读数精度、单位与符号。

## 有起始演示稿

```sh
S=/skills/weekly-skill/scripts
python -B -X utf8 "$S/adapt_deck.py" --source START.pptx --template TARGET.pptx --inspect --out /app/work/inventory.json
python -B -X utf8 "$S/deliver.py" --source START.pptx --template TARGET.pptx --plan /app/work/plan.json --case /input/case.json --out /app/output --filename presentation.pptx
```

把路径和成品名换成工作单的要求。清单给出源页文字、备注、表格值、图元 ID 和可用版式。只要求套模板、改比例或统一格式时，逐页搬移已有对象和讲稿。论文用于核实原稿，把核查依据、公式条件和结果解读写进页级证据。页面留白可以保留。计划的 `slides` 按源稿顺序每页一项，填写 `claim`、页作用 `role`、证据数组 `sources` 和已知的 `uncertainty`。每条证据给出实际文件、页码／图号／数据位置及其支持的具体陈述。

- **目标版式与真实占位符。** `layout` 指定 `[母版索引, 版式索引]`，索引从 0 开始。相同名称、类型或唯一角色组合可自动匹配。封面、方法、结果与结论选择各自合适的实际版式。标题、正文用 `slots` 将源图元 ID 映射到目标占位符索引，获得目标主题字体与色彩。尺寸缺失时读取同一母版的几何属性；必要时用 `slot_boxes` 指定完整的英寸坐标。
- **表格、图片和图表。** `graphic_slots` 可把源原生表格、图表或图片绑定到目标内容占位符。表格保留行列，图表保留数据和工作簿，图片按源稿的显示比例居中。没有合适占位符时用 `boxes` 指定目标矩形。组合图及连接线按原关系迁移。把宽屏新增的空间优先给长标题、轴标和数据列。从目标版式继承字号，调整容器和列宽解决断行。需要统一表值字体时，`table_style` 支持表头与数据字号、按列对齐。
- **工作单明确要求增删时。** 新图注用 `captions`。从补充材料 PPTX 新增原生图、表或组合图用 `add_from`。每项的 `request` 摘录要求该项改动的原句，`sources` 定位其证据。删除源图元用 `omit` 列出本页源 ID，同时在 `omit_request` 摘录对应指令。直接采用现有工作单。交付脚本默认读取 case 指定的工作单，也可用 `--workorder /input/task.md` 指向含具体指令的文件。独立迁移或复核有增删的计划时传同一个参数。
- **备注和页面证据。** 迁移保留原讲稿及其文字层级。在 `page-evidence.json` 查每页的版式、主张与出处，在 `changes.json` 查源／目标图元、实际占位符和位置。示例计划、参数和输出见[最小迁移示例](examples/minimal.md)。

## 只有论文与目标模板

从原论文提取问题、方法、关键结果和适用边界，按工作单的篇幅、场合与时长定页纲。先用 `deck.py inspect TARGET.pptx --out layouts.json`，再用 `deck.py build PLAN.json --template TARGET.pptx --filename presentation.pptx --out /app/output`。页面计划的 `layout`、`title`、`slots`、`elements`、`sources`、`notes` 和 `duration_seconds` 对应实际版式、原生图文、证据与讲稿。单位和数据可核对时使用原生图表，只有图像时使用带完整坐标轴、图号和来源的原图。运行 `render_deck.py presentation.pptx --out OUTPUT` 后用 `audit_deck.py presentation.pptx --template TARGET.pptx --renders OUTPUT --out OUTPUT/deck-audit.json`；交付契约用 `case_result.py finish --help` 中的源文件、导出件、页级证据和审计参数完成。

## 交付与异常

依赖 Python 3.9+、python-pptx 1.0.2 和 Pillow，安装命令为 `python -m pip install python-pptx==1.0.2 Pillow`。实际导出使用 Windows PowerPoint 或 Linux LibreOffice，以及 Poppler 的 `pdftoppm` 或已装的 pypdfium2。环境提供 Poppler 的明确路径时使用 `--pdftoppm PATH`。

在最终尺寸逐页打开实际 PDF／PNG，核对字号、断行、图例、图片比例和表头。打开原生稿核对讲稿。`deck-audit.json` 记录实际占用的母版、版式与主题，并从保存后的文件逐页比较原稿与成品。每页的 `native_objects.missing` 和 `unexpected` 分别列出未找到的预期对象及额外对象，可定位到图元。段落换行和位置可以随模板调整，组合图成员、原生表格、内嵌图像、图表数据和关联工作簿均参加对照。复核单个成品可运行 `audit_deck.py OUT.pptx --template TARGET.pptx --preserve-native START.pptx --renders OUTPUT`，有增删时同时传 `--plan PLAN.json --workorder WORKORDER`。工作单摘录的语义、图表读数及渲染可读性由执行者核对。

渲染失败会保留实际 PPTX、变更记录与页级证据，并在结果中写明原因。模板缺失、来源矛盾或排版无法满足时标明受影响的页与内容。工作单另有根字段时将它们写入 JSON 并传 `--fields FILE`。
