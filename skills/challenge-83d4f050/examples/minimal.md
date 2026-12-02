# 两个节点的接口示例

把这份示意图稿存为 `plan.json`，在实际任务中替换实体及来源。坐标和版式由区室与阶段推导。

```json
{
  "title":"Reported association",
  "evidence":{"e1":{"material":"material.json","locator":"observations, item 1","pointer":"/observations/0","claim":"The two species were observed together."}},
  "lanes":[{"id":"region","label":"Observed compartment","sources":["e1"]}],
  "nodes":[{"id":"a","lane":"region","step":0,"entity_type":"protein","label":"A","sources":["e1"]},{"id":"b","lane":"region","step":1,"entity_type":"protein","label":"B","sources":["e1"]}],
  "edges":[{"id":"co","from":"a","to":"b","kind":"association","sources":["e1"]}]
}
```

示例 `input/material.json` 为 `{"observations":["A and B co-localized in the same region."]}`，`input/case.json` 为 `{"case_id":"example","output_contract":["case_id","status","editable_source","export_artifact","content_map","compliance_checks","exceptions"]}`。在 Skill 根目录执行：

```sh
python -X utf8 scripts/pathway.py plan.json --case input/case.json --out output
```

示例产物包括可分别选择的 A、B 图元、无向关联、实际 PDF/PNG，以及保留 `/observations/0` 值的证据映射和 `result.json`。当原材料确实给出了名称修改时，将 `{"reason":"Use the requested display name","elements":[{"id":"a","set":{"label":"Species A"}}]}` 存为 `patch.json`，加入 `--edit patch.json` 导出原版和修改版。直接修改原始 SVG 时，使用 `[{"id":"id-from-original-svg","before_text":"A","set":{"text":"Species A"}}]` 表示一次指定文本替换。
