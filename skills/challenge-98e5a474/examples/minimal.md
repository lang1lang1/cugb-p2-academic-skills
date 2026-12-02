# 最小调用示例

以下占位名称展示接口。实际任务用材料中的实体、关系、类型和精确定位替换。

```json
{
  "canvas":[900,520], "width_mm":165,
  "evidence":{"r":{"material":"material.json","locator":"records[0].dependency","claim":"A is an input to B"}},
  "relation_types":{"input":{"label":"Required input","symbol":"flow","color":"#1B6586"}},
  "nodes":[
    {"id":"a","label":"A","box":[80,160,180,65],"sources":["r"]},
    {"id":"b","label":"B","box":[640,160,180,65],"sources":["r"]}
  ],
  "edges":[{"id":"a-to-b","from":"a","to":"b","relation":"input","sources":["r"]}],
  "legend":"auto"
}
```

```sh
S=/skills/weekly-skill/scripts
python "$S/figure.py" diagram /app/work/plan.json --out /app/output
```

示意输出为 `figure.svg`、`figure.pdf`、`figure.png`、`figure-source.json`、`evidence-map.json` 和 `changes.json`。面板使用 `panels:[{"id":"p","label":"Panel","box":[x,y,w,h],"sources":["r"]}]`，其成员节点写 `"panel":"p"`。分支端口使用方框内 0–1 坐标，`[1,0.5]` 为右边中点。自定义关系的 `symbol` 可使用 `flow`、`association`、`inhibition` 或 `uncertain`。图面由实际材料决定。

## 局部编辑

```sh
python "$S/edit_svg.py" original.svg --inspect
python "$S/edit_svg.py" original.svg edits.json --out /app/output --render --dpi 300
```

示例补丁 `edits.json`。这里的三个选择器分别改指定组的旧文字、组中绘有旧颜色的路径描边、以及相同颜色的箭头填充。

```json
[
  {"id":"caption","before_text":"Draft name","set":{"text":"Revised name"}},
  {"id":"arrow","descendants":"path","from":"#333333","set":{"stroke":"#147D75"}},
  {"id":"arrow","descendants":"path","from":"#333333","set":{"fill":"#147D75"}}
]
```

无 ID 的文本可用唯一匹配的 `before_text` 定位。脚本直接修改实际绘制对象的内联样式。导出后用目标大小打开 `figure.pdf` 并核对 `svg-audit.json`，已有作品的实际证据映射沿用源稿 ID 更新到新标签。修改来源必须回溯至工作单或原始科学材料。
