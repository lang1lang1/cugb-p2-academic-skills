"""Preserve source package members and edit one linked numeric chart value in place."""
import io
import posixpath
import re
import zipfile
from decimal import Decimal

from lxml import etree


def serialized(deck):
    stream = io.BytesIO()
    deck.save(stream)
    stream.seek(0)
    return stream


def save_edit(source, baseline, deck, target):
    # PowerPoint may include parts that the editing library never opens.
    # Compare its two serializations, then overlay only its edits on the original.
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(baseline) as old, \
            zipfile.ZipFile(serialized(deck)) as new, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        original_names = set(original.namelist())
        changed = {name for name in new.namelist()
                   if name not in old.NameToInfo or old.read(name) != new.read(name)}
        for name in original.namelist():
            data = original.read(name)
            if name in changed:
                data = new.read(name)
                if name in old.NameToInfo and (name.endswith(".rels") or name == "[Content_Types].xml"):
                    root = etree.fromstring(original.read(name))
                    def key(node):
                        return node.get("Id") or node.get("PartName") or node.get("Extension")
                    old_keys = {key(node) for node in etree.fromstring(old.read(name))}
                    for node in etree.fromstring(data):
                        if key(node) not in old_keys:
                            root.append(node)
                    data = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
            out.writestr(original.getinfo(name), data)
        for name in sorted(changed - original_names):
            out.writestr(name, new.read(name))


def chart_info(chart):
    plots = []
    for plot in chart.plots:
        plots.append({"type": str(plot.__class__.__name__), "categories": [str(c.label) for c in plot.categories]
                      if hasattr(plot, "categories") else [],
                      "series": [{"name": s.name, "values": list(s.values)} for s in plot.series]})
    return plots


def update_chart_value(chart, edit):
    series_no, point_no = edit["series"], edit["point"]
    if not (1 <= series_no <= len(chart.series)) or point_no < 1:
        raise ValueError("series and point are 1-based")
    series = chart.series[series_no - 1]
    formulas = series._element.xpath("./c:val/c:numRef/c:f/text()")
    if not formulas:
        raise ValueError("chart value must use a numeric category series with an embedded range")
    formula = formulas[0]
    match = re.fullmatch(r"(.+)!\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?", formula)
    if not match:
        raise ValueError(f"unsupported chart range: {formula}")
    sheet, col, first, last_col, last = match.groups()
    sheet = sheet.strip("'").replace("''", "'")
    if (last_col and last_col != col) or point_no > int(last or first) - int(first) + 1:
        raise ValueError(f"point is outside a vertical series: {formula}")
    addr = f"{col}{int(first) + point_no - 1}"
    cached = series._element.xpath(f"./c:val/c:numRef/c:numCache/c:pt[@idx='{point_no - 1}']/c:v")
    if not cached or Decimal(cached[0].text) != Decimal(str(edit["before"])):
        raise ValueError("chart cache differs from before")
    value = Decimal(str(edit["after"]))
    if not value.is_finite():
        raise ValueError("chart value must be finite")
    external = chart.part._element.xpath("./c:externalData")
    if not external or chart.part.rels[external[0].rId].is_external:
        raise ValueError("chart has no embedded workbook")
    book = chart.part.chart_workbook.xlsx_part
    stream = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(book.blob)) as src, zipfile.ZipFile(stream, "w") as out:
        workbook = etree.fromstring(src.read("xl/workbook.xml"))
        matches = workbook.xpath("//*[local-name()='sheet' and @name=$sheet]", sheet=sheet)
        if not matches:
            raise ValueError(f"worksheet not found: {sheet}")
        rid = matches[0].xpath("./@*[local-name()='id']")[0]
        rels = etree.fromstring(src.read("xl/_rels/workbook.xml.rels"))
        path = rels.xpath("./*[@Id=$rid]/@Target", rid=rid)[0]
        path = path.lstrip("/") if path.startswith("/") else posixpath.normpath(posixpath.join("xl", path))
        ws = etree.fromstring(src.read(path))
        cell = ws.xpath("//*[local-name()='c' and @r=$addr]", addr=addr)
        if not cell or cell[0].find("{*}f") is not None:
            raise ValueError(f"{sheet}!{addr} must be a literal numeric cell")
        node = cell[0].find("{*}v")
        if node is None or cell[0].get("t", "n") != "n" or Decimal(node.text) != Decimal(cached[0].text):
            raise ValueError(f"{sheet}!{addr} differs from chart cache")
        node.text = str(value)
        for member in src.infolist():
            out.writestr(member, etree.tostring(ws, encoding="UTF-8") if member.filename == path else src.read(member))
    book.blob = stream.getvalue()
    cached[0].text = str(value)
    return {"series": series_no, "point": point_no, "series_name": series.name, "workbook_cell": f"{sheet}!{addr}",
            "before": edit["before"], "after": edit["after"]}
