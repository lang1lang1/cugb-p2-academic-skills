# 最小运行示例

下例的两组数值仅为接口示意。按示例保存三个 UTF-8 文件到同一目录。`observations.txt` 的内容为

```text
Two collection runs
North 12 15
South 10 14
```

`case.json` 的内容为

```json
{"case_id":"demo","output_contract":["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"],"expected_artifacts":["deck.pptx","deck.pdf","slide-01.png"]}
```

`plan.json` 的内容为

```json
{
  "expected_slides": 1, "duration_seconds": 35, "speaker_script": true,
  "slides": [{
    "layout": "Title Only", "role": "Comparison", "claim": "Both sites recorded a higher count on their second collection run.",
    "title": "Counts by site and collection run",
    "elements": [{"kind":"table","rows":[["Site","Run 1","Run 2"],["North","12","15"],["South","10","14"]],"box":[0.8,1.9,8.4,2.4],"font_size":22}],
    "notes": "Each row represents one site. Compare the two runs within a row. These counts describe the observed runs only.",
    "duration_seconds": 35, "citation": "Source: collection notes, runs 1 and 2",
    "sources": [{"material":"observations.txt","locator":"lines 2–3, North and South","anchors":["North 12 15","South 10 14"],"table_rows":[{"shape_id":3,"row":2,"columns":[2,3],"anchor":"North 12 15"},{"shape_id":3,"row":3,"columns":[2,3],"anchor":"South 10 14"}]}]
  }]
}
```

```sh
S=/skills/weekly-skill/scripts
python -B -X utf8 "$S/deliver.py" build --case case.json --plan plan.json --out build-output
python -B -X utf8 "$S/deck.py" inspect build-output/deck.pptx --out inspected.json
```

内置 `Title Only` 版式中，新表在第 1 页的 ID 为 3。使用自己的模板时读 `inspected.json` 取得实际的 ID。示意结果包含 1 页可编辑 PPTX、1 页 PDF、1 张 PNG、35 秒讲稿、两个已匹配的数据行及案例结果。查看 `deck-audit.json` 的 `source_checks`。

在此示意稿上补充一段表注。保存 `edit.json` 并运行

```json
{
  "expected_slides":1,
  "edits":[{"slide":1,"kind":"caption","anchor_id":3,"text":"Counts per collection run","reason":"Identify the unit next to the table."}],
  "pages":[{"slide":1,"role":"Comparison","sources":[{"material":"observations.txt","locator":"lines 1–3","anchors":["Two collection runs"]}]}]
}
```

```sh
python -B -X utf8 "$S/deliver.py" edit --case case.json --source build-output/deck.pptx --plan edit.json --out edit-output
python -B -X utf8 "$S/check_result.py" case.json edit-output/result.json
```

`deck-audit.json` 的 `edit.changed_slides` 会列出增加的图注对象，`changed_notes_slides` 给出演讲备注的实际差异。`version.json` 指向本轮使用的原稿，`applied-plan.json` 可用同一份资料复跑。

## 按工作单组合计划

- 原始材料为 PDF 时，来源可写成 `{"material":"study.pdf","locator":"Table 4, south site, second run","pdf_page":6,"anchors":["South 10 14"]}`，数字为物理页号，短引句需在该页实际出现。
- 图表绑定可在同一来源中写 `"chart_points":[{"shape_id":5,"series":2,"point":2,"printed":"14","anchor":"South 10 14"}]`。`printed` 保留原文显示形式，核对时同时读取保存的 PPTX 数据点。若原文只有对应曲线，记图号、面板、变量和定性观察，不录入猜测的小数。
- 修正单个图表值时可写 `{"slide":1,"kind":"chart_value","shape_id":5,"series":2,"point":2,"before":14.5,"after":14,"reason":"Correct the second run against the source row."}`。`changes.json` 会记录真正修改的工作表地址。
- 局部术语修订可写 `{"slide":1,"kind":"replace","shape_id":2,"paragraph":1,"before":"collection run","after":"sampling run","reason":"Match the methods terminology."}`。整段压缩用 `rewrite`，以整框原文为 `before`，`after` 使用要保留的段落数组。
