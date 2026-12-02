# 最小调用示例

示例材料是一份教学用的实验室记录。将下面两行保存为 `input/pilot.txt`。任务是给实验室同学做 30 秒单页英文汇报，说明这一次观察及其边界，并准备一个追问。可使用 PowerPoint 默认母版。

```text
Bench pilot. Same lamp and distance; one run per setting.
At 10 minutes the sensor read 18 lx with the filter and 30 lx without it.
```

将计划保存为 `plan.json`：

```json
{
  "brief": {
    "audience": "Lab members choosing a follow-up measurement",
    "goal": "Distinguish the observed contrast from a repeatability claim.",
    "selection": "Show the matched readings together. Reserve how to test repeatability for discussion."
  },
  "duration_seconds": 30, "expected_slides": 1, "notes_mode": "script",
  "evidence": {
    "readings": {
      "material": "pilot.txt", "lines": [1, 2], "locator": "lines 1–2, ten-minute readings",
      "claim": "The filtered reading was lower under the matched settings.",
      "scope": "One run per setting.", "anchors": ["one run per setting", "18 lx with the filter and 30 lx without it"]
    }
  },
  "slides": [{
    "layout": "Title and Content", "title": "The filtered reading was lower in this pilot",
    "role": "Observed comparison", "choice": "Start at the matched time point so the team can choose the next measurement.",
    "slots": {"1": ["10 min under the same lamp: 18 lx with the filter, 30 lx without it.", "One run per setting."]},
    "sources": ["readings"], "slot_sources": {"1": ["readings"]},
    "duration_seconds": 30,
    "notes": "Compare the two readings at ten minutes. Both used the same lamp and distance. The separation is twelve lux in this run. Before using the filter in the next experiment, I would repeat both conditions and see how much the readings vary. That would tell us whether the observed gap is larger than run to run variation."
  }],
  "qa": [{
    "slide": 1, "question": "Can we estimate run to run variability?",
    "answer": "We have one run per setting. Repeated runs would let us estimate the spread.", "sources": ["readings"]
  }]
}
```

在示例目录运行，下列 `S` 指向本 Skill 自带脚本。使用给定模板时先 `python "$S/deck.py" inspect input/template.pptx`，在 `build` 加 `--template input/template.pptx` 并用其真实版式和占位符。

```sh
S=/skills/weekly-skill/scripts
mkdir -p output
python "$S/source_pages.py" verify plan.json --input input --out output/source-check.json
python "$S/deck.py" build plan.json --out output
python "$S/render_deck.py" output/deck.pptx --out output
python "$S/audit_deck.py" output/deck.pptx --renders output --plan plan.json --expect-slides 1 --expect-seconds 30 --out output/deck-audit.json
```

示例输出为 `deck.pptx`、`deck.pdf`、`slide-01.png`、`qa.md`、`page-evidence.json`、`changes.json` 与三个检查/渲染记录。页级映射包含表述、证据条目和页内对象编号；同一个来源在问答中指回第 1 页。若需独立讲稿，计划根加 `"speaker_script": true`，文件为 `speaker-notes.md`。正式案例用其原始 `case.json` 运行 `case_result.py finish`，详见入口文档。

## 图表、模板和定点编辑

- `elements` 的 `kind` 支持 `text` (`text`)、`table` (二维 `rows`)、`chart` (`categories` 和 `series: [{"name":"…","values":[…]}]`)、`picture` (`path` 相对计划文件)。各项均用 `box`，需要时添加 `sources`。字号可在文本框和表格设 `font_size`。对有来源的原图检查最小字和图例；无精确值时保留完整原图。用 `citation` 放简短出处，`citation_box` 可避开已有页脚。
- `slots` 的键是占位符真实索引。需要局部调整时，`slot_boxes` 填完整几何值，如 `{"1":[0.7,2.0,8.5,3.5]}`。输出名用 `--filename 名称.pptx`。
- 修改现有稿使用 `deck.py edit PLAN --source ORIGINAL.pptx --out OUTPUT`。例如 `{"edits":[{"slide":2,"kind":"replace","shape_id":2,"before":"Pilot","after":"Bench pilot","reason":"Name the experiment"}],"pages":[{"slide":2,"sources":[{"material":"pilot.txt","locator":"line 1"}]}]}`。按 `inspect` 的实际形状 ID 和原文编辑。表单元格用 `replace_cell` 加从 1 起算的 `row,column`；备注用 `notes` 和 `text`。
- 迁移到目标模板时用 `deck.py build PLAN --source ORIGINAL.pptx --template TARGET.pptx --out OUTPUT`。每页 `source_slide` 从 1 起算，`from_slots` 将目标占位符索引映射到原图元 ID；`elements` 的 `kind: "copy"` 可用 `shape_id` 和 `box` 放置源表格、图片和文本。复杂图表及其工作簿须通过支持保留原生对象的编辑器处理。
