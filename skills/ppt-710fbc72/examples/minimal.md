# 最小迁移示例

示例假设源页图元 2 是标题，图元 3 是原生结果表；目标母版 0 的版式 1 有标题占位符 0、内容占位符 1。实际 ID、版式、原文定位由输入决定。

```json
{
  "slides": [{
    "layout": [0, 1],
    "role": "结果",
    "claim": "原文表格支持的比较与限定条件",
    "slots": {"2": 0},
    "graphic_slots": {"3": 1},
    "slot_boxes": {"1": [1, 2.3, 9.2, 2.5]},
    "table_style": {"3": {"header_pt": 24, "body_pt": 24, "column_align": {"1": "right"}}},
    "sources": [{"material": "paper.pdf", "locator": "PDF p. 4, Table 1", "supports": "比较条件和指标单位"}]
  }]
}
```

```sh
S=/skills/weekly-skill/scripts
python -B -X utf8 "$S/adapt_deck.py" --source START.pptx --template TARGET.pptx --inspect --out /app/work/inventory.json
python -B -X utf8 "$S/deliver.py" --source START.pptx --template TARGET.pptx --plan /app/work/plan.json --case /input/case.json --out /app/output --filename presentation.pptx
```

示例输出含 `presentation.pptx`、`presentation.pdf`、`slide-01.png`、`page-evidence.json`、`changes.json`、`deck-audit.json` 与 `result.json`。坐标使用英寸，顺序为左、上、宽、高。同一目标占位符分配给一个源图元。目标版式没有内容占位符时可用 `"boxes":{"3":[1,2.3,9.2,2.5]}` 给图元指定区域。

如果工作单另外写明“在本页表下增加指标及单位”，在该页加上如下字段。正文替换为实际材料中的指标和单位。

```json
"captions": [{
  "request": "在本页表下增加指标及单位",
  "text": "准确率（%）",
  "box": [1, 5, 9.2, 0.45],
  "pt": 18,
  "sources": [{"material": "paper.pdf", "locator": "PDF p. 4, Table 1 caption"}]
}]
```

如工作单要求“加上补充材料第二页的实验流程图”，`add_from` 中的一项可写为下例。文件路径相对计划文件。先查看补充稿的真实图元 ID，把需要整体保留的图选为一个原生对象或组合图。

```json
{"request":"加上补充材料第二页的实验流程图","file":"../input/supplement.pptx","slide":2,"shape_id":4,"box":[1,2,8,3],"sources":[{"material":"supplement.pptx","locator":"第 2 页，图元 4"}]}
```
