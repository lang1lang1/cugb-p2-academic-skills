# 最小图稿

以下虚构的测量仅说明接口。将 JSON 保存为 `brief.json`，真实任务替换材料、关系、数值、图名和尺寸。

```json
{
  "size_mm": [210, 110],
  "title": {"id":"title", "text":"Two observations of one sample", "sources":["e"]},
  "panels": [
    {"id":"setup", "heading":"Sample readout", "sources":["e"], "marks":[
      {"id":"sample", "kind":"ellipse", "box":[0.05,0.35,0.22,0.3], "fill":"#D9EBED"},
      {"id":"read", "kind":"arrow", "points":[[0.33,0.5],[0.68,0.5]]},
      {"id":"detector", "kind":"box", "box":[0.72,0.35,0.21,0.3]},
      {"id":"read-label", "kind":"text", "at":[0.5,0.15], "text":"Sample to readout"}]},
    {"id":"result", "heading":"Measured length", "sources":["e"], "chart":{
      "axis":{"domain":[0,5], "label":"Length (mm)", "ticks":[0,2,4]},
      "rows":[{"id":"state-a", "label":"A: 2 mm", "value":2},{"id":"state-b", "label":"B: 4 mm", "value":4}]}}
  ],
  "takeaway":{"id":"conclusion", "text":"The measured length doubles in condition B.", "sources":["e"]},
  "citation":{"id":"citation", "text":"Example measurement table, rows 2 and 3.", "sources":["e"]},
  "evidence":{"e":{"material":"example.csv", "locator":"rows 2–3", "claim":"The same sample measures 2 and 4 mm in the two conditions."}}
}
```

```sh
python -B -X utf8 /skills/weekly-skill/scripts/compose.py brief.json --out out
```

示例输出为 `figure.svg`、`figure.pdf`、`figure.png`、`figure-source.json` 和 `evidence-map.json`。传 `--case /input/case.json` 后同时按原始契约生成结果清单。独立原稿局部改字的 `patch.json` 可写为 `[{"id":"read-label","before_text":"Sample to readout","set":{"text":"Signal to readout"}}]`。给路径改色时使用 `descendants:"path"` 选择目标组中实际绘制的路径。
