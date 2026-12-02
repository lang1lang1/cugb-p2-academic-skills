# 使用一个本地小样走通流程

本例的数据是为说明接口编写的示意材料。假定工作单要求一页英文幻灯片、45 秒讲解，展示原生表格，未指定模板。命令在一个空的测试目录内运行；`SKILL` 指向安装包目录。

```sh
SKILL=/skills/weekly-skill
mkdir -p input work output
cat > input/pilot.txt <<'EOF'
Illustrative pilot report
Results. One machine, eight runs per procedure.
Table 1. Median setup time (minutes).
Original procedure: 18. Revised procedure: 12.
EOF
cat > input/case.json <<'EOF'
{"case_id":"illustrative-pilot","output_contract":["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"],"expected_artifacts":["deck.pptx","deck.pdf","slide-01.png","page-evidence.json"]}
EOF
cp "$SKILL/examples/plan.json" work/plan.json
python "$SKILL/scripts/run.py" work/plan.json --input input --out output
```

打开 `output/slide-01.png`。看投影中的列标题、两组样本数、中位数、单位和页脚；在 PowerPoint 中点入表格、查看演讲者备注。按实际发现填写 `work/review.json`，形式为 `{"pages":[{"slide":1,"verdict":"pass","observation":"实际观察"}]}`。例中每个事实都连到对应单元格所在的表格或备注，差值写明算法。示意期望是一个原生表格、一页 PDF 和一张由它栅格化的 PNG。

```sh
python "$SKILL/scripts/run.py" work/plan.json --input input --out output --review work/review.json
python "$SKILL/scripts/check_result.py" input/case.json output/result.json
```

## 更换模板和图表

有模板时将 `"template":"template.pptx"` 加入计划，先运行 `deck.py inspect input/template.pptx`。把例中的版式和位置替换为目标模板的版式名、槽索引和画布尺寸。幻灯片中的 `slots:{"1":["第一段","第二段"]}` 填充原生占位符；每页 `citation` 使用听众可读的短定位。与模板原页脚冲突时用 `citation_box:[左,上,宽,高]` 调整。若要复用论文的原始曲线，查看源 PDF 整页，测出分面边界，用下列结构替换表格，改写相应的主张和证据目标。坐标、页码和标签均为示意。

```json
{"kind":"panel","id":"measured-curve","material":"article.pdf","page":4,"crop":[0.11,0.22,0.64,0.56],"box":[0.8,1.7,5.6,3.7],"provenance":"Original Fig. 2b cropped from the supplied paper; retain axes and legend."}
```

## 既有稿的定点修改与模板适配

先运行 `deck.py inspect input/original.pptx --out work/original-layout.json`。编辑计划可用 `{"source_deck":"original.pptx","edits":[{"slide":2,"kind":"replace","shape_id":5,"before":"old term","after":"correct term","reason":"workorder correction"}],"expect_changed":[2],"pages":[...]}`。目标页、图元 ID、原句和来源只能来自实际原稿；`pages` 给每一页原有或修正后的证据条目。改表格用 `kind:"replace_cell"` 和从 1 开始的 `row,column`。用 `kind:"notes"`、`text` 编辑指定备注。执行同一条 `run.py` 命令。审计列出被改的页和对象，与工作单允许范围对照。

换母版时用 `template` 和 `source_deck` 指向不同输入。在每个目标页写 `source_slide`（从 1 开始）和 `from_slots`（目标占位符索引映射至来源图元 ID），`elements` 的 `kind:"copy"` 按 `shape_id` 和新 `box` 放置原正文、表格或图片。复杂图表须从实际工作簿保留数据点、分组及缺失值，使用原生图表编排；带有必须保留的动画、音视频或复杂组合图时直接在源文件上用支持其特性的原生编辑器处理。原稿仅要求局部编辑时沿用原页内容和备注。需要验证图表、嵌入工作簿及备注完整保留时，使用 `audit_deck.py 新稿 --template 模板 --preserve-native 原稿`。
