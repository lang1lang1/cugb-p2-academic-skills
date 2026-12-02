---
name: paper-to-evidence-deck
description: 把论文 PDF 或研究材料制作成符合指定模板、听众、页数和时长的可编辑学术 PPT，含原图分面、数据出处、逐页讲稿和放映预览。也支持按工作单编辑已有 PPTX。
---

# 论文转学术 PPT

从论文原文找到听众需要判断的一项贡献，把它组织成可讲述的页面。交付实际 PPTX、由最终稿生成的 PDF 和逐页 PNG、页级证据表，以及按原案例字段组织的 `result.json`。给定文件名、页数、保存范围、备注要求和论文引用范围以工作单为准。

## 打开材料

```sh
S=/skills/weekly-skill/scripts
mkdir -p /app/work /app/output
python "$S/case_result.py" inspect /input
python "$S/paper.py" read /input/paper.pdf --out /app/work/paper.txt
python "$S/deck.py" inspect /input/template.pptx --out /app/work/template.json
```

按列出的实际文件名替换路径。读 task.md、case.json、工作单、材料版本和补充文件。标出听众、时长是否含问答、固定页序、页数是否含封面、语言、模板及目标软件。读带 `[[PDF page N]]` 标记的全文，从结果图注回到方法的对象、条件和限制。两栏文字、上标或公式有歧义时直接看原页。用 `paper.py page PAPER --page N --out /app/work/source-N.png` 查看页面和分面边界。已有稿也用 `deck.py inspect` 看其页、图元 ID、表格与原生备注。无模板时省略模板检查。

## 写出一次能讲完的论证

- 先写一句贡献，并选一个最能检验它的图、表、实例或推导。实验论文交代样本、对照、指标和误差；方法或软件论文讲清输入、关键操作、可观察输出和对照条件；综述区分作者综合出的判断和引用研究各自的结果；理论论文保留假设、结论与适用域。以原论文的证据强度确定动词。
- 每页先定一个问题及答案，再挑图元。短报告可把开场与研究问题合为一页，把限制纳入末页。把能帮助本次听众判断贡献的定义和限制留在台面上，细节放入备注。对已有稿只修改工作单指定对象。
- 核对每个数值 **谁、在哪种设置下、与谁比、测什么、单位及分母是什么**。两种样本、两套基线或不同实验步骤分行写。原文使用范围、约数、区间时原样保留；若自己换算，写出算式与原值。摘要与结果图数值有差异时并列标明各自口径；条件不能统一时不合并。区分论文实测、作者转述、自绘方法示意和汇报者建议。
- 为标题、结果、图注和讲稿中新引入的每个事实写 `sources`。一条主张配一个原始定位；同页不同来源、不同实验拆条。包括 `claim, material, page, locator, targets`。PDF 的 `page` 为从 1 起的物理页；`locator` 给印刷页、节标题及段首、图号和分面、表号及行列或公式号。正文可再填 `anchor` 为原页一小段可搜索的原文。图内读数可写坐标、系列、轴名和读数精度，不能提取的图中文字无需造引句。数值条目加 `condition, units, location`，指明对应表行或标签。
- 备注写实际要说的话。开场交代动机；方法页用一个输入走完流程；结果页引导听众看坐标、基线和读数；收尾解释对实践的含义和证据边界。每页用一句有内容的过渡。按给定时长为解释图表和停顿留出时间，用自己的语速试读。时长属于估算或试讲记录，真实测量单独注明。写入 `duration_seconds` 后程序将逐页备注标时并核对总和。

## 用原图或原生对象承载证据

在 `/app/work/plan.json` 中写入 `template`（/input 下的相对路径）、`filename`、`expected_slides`、`duration_seconds` 和 `slides`。每页写 `layout, role, title, claim, slots, elements, citation, notes, sources` 以及真实的 `uncertainty`。无正文槽或无需额外图元时相应字段可省略。版式名称和槽索引从模板检查结果取，重名时以 `[母版索引, 版式索引]` 选择。优先使用模板标题和内容槽，保留主题和母版。内容超出时先缩短，再换合适版式；单独调整槽位用 `slot_boxes` 完整指定左、上、宽、高（英寸）。页脚冲突时用 `citation_box` 安置可编辑的页上定位。

`elements` 每项用 `id` 命名，`box` 是英寸 `[左,上,宽,高]`。证据 `targets` 可指向 `title`、`slot:索引`、图元 `id` 和 `notes`。程序保存对应的实际 PowerPoint 图元 ID。给所有科学图表填 `provenance`，说明复用哪张原图、从何表转录，或按哪段描述自绘。

| 论文给出的证据 | 图元及字段 |
|---|---|
| 关键分面、照片、复杂公式或只有图没有精确数据的曲线 | 用 `kind:"panel", material:"paper.pdf", page:N, crop:[left,top,right,bottom]`。裁切坐标相对原页左上角，四边取 0–1 的比例。先打开整页，以图边缘和图注确定范围，保留轴、图例、单位、分面号与比例尺。程序实际渲染该页并记录裁切范围。保留署名及适用许可。 |
| 原表有准确测量值或区间 | 用 `kind:"table", rows:[[...],...]` 保留可编辑单元格。比较趋势用 `kind:"chart", categories:[...], series:[{"name":"…","values":[...]}], ylabel:"指标（单位）"`。不同分母或不同实验条件的结果可用表格并列。 |
| 顺序性方法 | 用 `kind:"flow", steps:["输入","方法","输出"]` 生成可编辑节点及连接线。按真实依赖写节点；分支、并行或循环另用原生形状与连接线或复用原图，避免把并行关系画成顺序。图注明确标示方法示意。 |
| 外部给定的图像、旁注 | `kind:"picture", path:"图像路径"` 保持原比例，路径相对计划文件；`kind:"text", text:"…", font_size:20` 写可编辑文本。 |

`speaker_script:true` 同步导出原生备注为 `speaker-notes.md`。需要问答时在计划中写 `qa:[{"question":"…","answer":"…","sources":["精确定位"]}]`。新增、定点编辑与模板适配的完整最小例子见 [调用示例](examples/minimal.md)。

## 生成、看页、交付

```sh
python "$S/run.py" /app/work/plan.json --input /input --out /app/output
```

先保存可编辑稿和证据，再由 PowerPoint 或 LibreOffice 从该 PPTX 导出，核对真实页数、模板主题、原生备注时长、图元、PDF 文字和渲染字体（工具可用时）。`deck-audit.json` 中的 `source_locations` 定位到实际 PDF 页并核对提供的原文短句。找到短句只说明位置相符，还须亲读内容及图表判断是否支持主张。按工作单在 `result_fields` 中填写额外合同字段、输入版本、特殊格式或异常。

打开**每张最终 PNG**，与原图及模板对照。按页看标题/页脚、轴标图例、范围限定、投影字号及有无挤压；另检查 PPTX 中能编辑指定对象，讲稿在正确页面。把具体的观察写成 `{"pages":[{"slide":1,"verdict":"pass","observation":"该页实际看到的细节"}]}`，每页一项。需要修正就改计划、重跑并查看新渲染。若工具只能读文本或没有渲染器，保留部分结果、实际错误和受影响的页，写明还能核实什么。

```sh
python "$S/run.py" /app/work/plan.json --input /input --out /app/output --review /app/work/review.json
```

第二条命令登记既有成品的实际审阅。结果保留原 case_id 与契约，映射、原图来源、运行版本、修改记录、异常均在输出目录。输入和 `presentation-plan.json` 可复跑版式；图像路径使用原计划路径，外置图另随复跑材料保存。初稿、缺失来源、导出失败、复核发现的问题须如实保留 partial 状态。没有对照运行时不报告节省时间或评分增益。

Python 3.9+，`python -m pip install 'python-pptx>=0.6.23' Pillow`；Linux 原生导出安装 `libreoffice-impress poppler-utils`，Windows 使用 PowerPoint。优先读环境所列的现成工具。没有 Poppler 可用 `pypdf` 读取文字、`pypdfium2` 渲染，或用 PyMuPDF 读取论文页。扫描版先查看原页，必要时对所需页 OCR 并回看原图；加密 PDF 需可读取版本。按读到的正文保留可支持的结果，对无法提取的数值或缺失附件定位受影响主张。
