---
name: apparatus-and-workflow-drawing
description: 从论文方法、装置原图或工艺工作单制作可编辑装置与技术路线图，核对接口、物料或信号方向、阶段依赖，支持原 SVG 的局部修改和 PDF/PNG 实际导出。
---

# 实验装置与技术路线图

从 `/input/task.md`、`case.json` 及所附材料开始。运行 `python -X utf8 /skills/weekly-skill/scripts/case_result.py inspect /input` 可查看案例、工作单和文件目录。打开原图、正文和附件，确认要交哪种图、原始文件、指定改动、语言、文件名、物理尺寸和分辨率。按工作单命名最终文件。模型负责读图和科学判断，脚本负责布图、文件生成和契约核验。

## 把原始材料变成图元

- **装置图**。给每个独立部件及重复出现的同型部件分配 ID。覆盖物料或能量的入口、并行支路、汇合、测量端和出口。物理相邻只有在来源说明连接时才画边。写明箭头表示物料、能量、信号、控制或返回，保留来源所给单位和运行条件。需要表现空间关系时按原图相对位置给出 `box`，端口方向用 `ports` 命名。在边上填写 `from_interface`、`to_interface`。重绘按实际连线确定端口；交叉线若相通，明确画出汇合节点。
- **流程或路线图**。先从方法段抽取每阶段的输入、操作、输出和下一步真正需要的产物。把这些内容及原文步骤号写到相应节点，关键数字和里程碑上图。用 `dependency` 边表示前置关系。并行步骤共用前置，合并阶段可有多个前置。来源明确的返工／循环用 `return` 和终止条件；材料交付与控制反馈分别编码。用 `lanes` 分工作流或职责，省略 `step` 时脚本按前置关系计算列。未给出的关系和参数写入不确定性。
- **证据**。用 `evidence` 记录文件名、页号及图号／方法小节、实际支持的事实。每个部件、连接和尺寸标注都用 `sources` 关联该条事实；正文与图注标称值不同要保留条件。内联工作单材料可定位到实际 JSON 文件、字段和条目。保留原图的来源、比例说明以及本次省略的范围。

## 出图与修改

令 `S=/skills/weekly-skill/scripts`，在 `/app/work` 中保存图稿规格和修改要求，输出到 `/app/output`。装置和路线的最小 JSON 与补丁见 [调用示例](examples/minimal.md)。

1. 新制或按材料重画，运行 `python "$S/figure.py" diagram /app/work/plan.json --out /app/output --dpi 300`。要求“先画、再改”时加 `--edit /app/work/change.json`。同一次调用保存 `before.svg`、最终 SVG/PDF/PNG、可复跑规格、逐图元来源和真实变更。选定图例符号应在图面与图例中一致。
2. 已有 SVG 的局部编辑直接运行 `python "$S/edit_svg.py" original.svg patch.json --out /app/output --render`。目标以原 ID 或唯一原标签定位。编辑前保留原文件和实际使用的相对路径资源；若 SVG 引用外部图片或字体，按其相对位置复制配套资源。核对图面、变更字段、未指定部件、端口和其余连线。
3. 打开最终 PNG 或 PDF，在交付尺寸检查中文、数字、方向、汇合处和图例。看 `evidence-map.json` 中的标签及路径碰撞提示，调整对应 `box`、`via`、`label_xy` 后重导；核对 SVG 的可选文字和连接 ID、PNG 像素、PDF 实际页面。在 `fields.json` 写入本案实测结果、具体限制和工作单额外字段。
4. 运行 `python "$S/case_result.py" finish --case /input/case.json --out /app/output --source figure.svg --export figure.pdf figure.png --evidence evidence-map.json --record changes.json --fields /app/work/fields.json`。传入实际文件名；已有 SVG 分支的证据表由读图者按原图元另存。保留原始 case_id、output_contract 及规定类型。再运行 `python "$S/check_result.py" /input/case.json /app/output/result.json`。

## 运行环境

Python 3.9+，图稿生成使用 Matplotlib 3.6+ 和具有所需字形的字体；依赖由案例环境提供或用 `python -m pip install matplotlib` 安装。原 SVG 编辑只需标准库。渲染可选 Inkscape、rsvg-convert、CairoSVG，或 Chromium 与 Poppler pdftoppm。同一份 SVG 可独立运行 `python "$S/svg_preview.py" figure.svg --out /app/output --dpi 300`。环境缺少 Matplotlib 时可用标准库按证据绘制原生 SVG，再用此命令导出。依赖或证据不足时先保存已完成产物、记录失败操作和受影响部分，按案例规则填写部分完成状态。
