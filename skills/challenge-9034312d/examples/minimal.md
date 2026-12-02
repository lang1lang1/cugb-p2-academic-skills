# 最小调用示例

本页用两份资料流转来演示接口。将每处示意值更换成工作单及原始材料中的事实。

```json
{
  "title":"Two-stage measurement",
  "width_mm":180,
  "legend":"auto",
  "evidence":{"m":{"material":"example-method.md","locator":"Methods, steps A–B","fact":"Prepared sample is measured and produces a reading."}},
  "lanes":[{"id":"method","label":"Measurement","sources":["m"]}],
  "nodes":[
    {"id":"prepare","lane":"method","label":"A · Prepare sample","input":"specimen","output":"prepared sample","step_number":"A","sources":["m"]},
    {"id":"read","lane":"method","label":"B · Measure response","input":"prepared sample","output":"reading","step_number":"B","sources":["m"]}
  ],
  "edges":[{"id":"handoff","from":"prepare","to":"read","kind":"dependency","sources":["m"]}]
}
```

保存为 `plan.json`，执行 `python scripts/figure.py diagram plan.json --out result`。示意输出为 figure.svg、figure.pdf、figure.png、figure-source.json、evidence-map.json 和 changes.json。

**装置图**沿用相同的节点、边和证据表。将 lanes 和 lane 换成每个节点的 box [左、上、宽、高] 和顶层 canvas [宽、高]，坐标从左上起。部件的 ports 如 `{"out":[1,0.5],"return":[1,0.75]}`，边上用 from_interface 和 to_interface 指向两端端口名。可用 material、energy、signal、control、return、optical-outbound、optical-return、optical-output 区分各类连线。via 是取自布局的折点序列，legend 也可用列出 kind、label 和 color 的数组。尺寸线 dimensions 含 id、水平或垂直的 start 和 end、关联部件 between、sources。尺寸文字写成单独的 shape 为 text 的节点。

**生成稿的补丁**形如 `{"elements":[{"id":"read","set":{"label":"B · Read response"}}]}`。运行 `python scripts/figure.py diagram plan.json --edit change.json --out result`。重绘可传最终 figure-source.json。

**已有 SVG 的补丁**形如 `[{"id":"component-name","before_text":"Old label","set":{"text":"New label"}}]`。没有 ID 时可省略 id 并提供唯一的 before_text。改箭头组颜色时按实际样式指定 stroke 和 fill，含多色图元的组可用 before_value 限定原色。`python scripts/edit_svg.py existing.svg patch.json --out result --render` 保存原件、修改稿、预览和记录。
