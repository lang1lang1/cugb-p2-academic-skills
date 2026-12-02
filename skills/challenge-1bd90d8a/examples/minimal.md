# 示例：监测站两种测量的同页展示

`measures.csv` 是教学数据。North 站有三个观测时间，observed 和 expected 是两组比例。temperature 是温度，lower 和 upper 是传感器校准界限。South 站的一行用于演示源行选择。`panels.json` 在面板 A 原位读取宽表的两列，将比例乘以 100；面板 B 保留温度的摄氏单位及原始上下限。`style.json` 给面板 A 的两个系列赋色并加入图例。

```sh
K=/skills/weekly-skill
python "$K/scripts/figure.py" chart "$K/examples/panels.json" --data "$K/examples/measures.csv" --edit "$K/examples/style.json" --out /app/work/example
```

示例输出有 9 个数据标记。SVG 的 `panel-1-row-2-C` 表示 C2 的 0.14，在面板 A 的纵轴上读作 14%。`panel-2-row-2` 指向 E2 的 18 °C，误差线的下、上端分别来自 F2 和 G2。用 `evidence-map.json` 可以从单元格反查图元，用 `chart-audit.json` 可看到 SVG 几何反算值。打开 `before.svg` 和 `figure.svg` 核对颜色、图例变化，另有 PDF 和 PNG 可供排版。在输出目录以 `figure-source.json` 和 `source-data.csv` 重绘即可得到编辑后版本。

只画一组分类柱时，最小规格为 `{"kind":"bar","x":"station","y":"temperature","xlabel":"Station","ylabel":"Temperature (°C)","where":{"hour":"0"}}`，使用同一份 CSV，无需样式补丁。
