#!/usr/bin/env python3
"""Read the saved SVG in plot coordinates and compare its actual marks with source cells."""
import argparse
import csv
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "{http://www.w3.org/2000/svg}"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def points(element):
    path = element.find(".//" + SVG + "path")
    if path is None:
        return []
    return [(float(x), float(y)) for x, y in re.findall(r"[ML]\s*("+NUMBER+r")[,\s]+("+NUMBER+")", path.get("d", ""))]


def labels(element):
    return ["".join(t.itertext()) for t in element.iter(SVG+"text")] if element is not None else []


def ink(element, channel):
    if element is not None:
        for item in element.iter():
            if item.tag not in {SVG+"use", SVG+"path", SVG+"rect"}:
                continue
            found = re.search(r"(?:^|;)\s*"+channel+r":\s*(#[0-9a-fA-F]{6})", item.get("style", ""))
            if found:
                return found.group(1).lower()
    return None


def inspect_chart(directory, spec, fields, svg="figure.svg"):
    root = ET.parse(directory / svg).getroot()
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    with (directory / spec["data_file"]).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t" if spec["data_file"].lower().endswith(".tsv") else ",")
        source = list(reader)
    issues, measured, panels = [], [], {}
    footer = " ".join(" ".join(labels(ids.get("chart-footer"))).split())
    for key, source_entry in spec.get("evidence", {}).items():
        if isinstance(source_entry, dict) and source_entry.get("figure_note"):
            phrase = " ".join(source_entry["figure_note"].split())
            if phrase not in footer or key not in fields.get("figure_note_sources", {}).get("chart-footer", []):
                issues.append(f"chart-footer: missing figure note or source link for {key!r}")
    for panel, ax in fields["axes"].items():
        box = points(ids[panel+"-plot-area"])
        left, right = min(x for x,y in box), max(x for x,y in box)
        top, bottom = min(y for x,y in box), max(y for x,y in box)
        xmin, xmax = ax["xlim"]
        ymin, ymax = ax["ylim"]
        def plot_x(screen):
            return xmin + (screen-left) / (right-left) * (xmax-xmin)
        def plot_y(screen):
            return ymin + (bottom-screen) / (bottom-top) * (ymax-ymin)
        def same(a, b, span):
            return math.isclose(a, b, abs_tol=max(abs(span) * 1e-7, 1e-13), rel_tol=1e-9)
        for axis in ["xlabel", "ylabel"]:
            if ax[axis] and labels(ids.get(panel+"-"+axis)) != [ax[axis]]:
                issues.append(f"{panel}: {axis} differs from specification")
        if any(labels(ids.get(f"{panel}-category-{n}")) != [str(cat)] for n, cat in enumerate(ax["categories"], 1)):
            issues.append(f"{panel}: category tick labels differ from source order")
        legend = labels(ids.get(panel+"-legend"))
        if legend != ax["legend"]:
            issues.append(f"{panel}: legend labels differ from expected series")
        for n, label in enumerate(legend, 1):
            key = ids.get(f"{panel}-legend-key-{n}")
            if ax["colors"].get(label) not in (ink(key,"fill"), ink(key,"stroke")):
                issues.append(f"{panel}: legend key differs from series {label!r}")
        panels[panel] = {"svg_axes_pt": [left, top, right, bottom], "xlim": [xmin,xmax], "ylim": [ymin,ymax],
                         "legend_text": legend, "series_colors": ax["colors"]}
        selected = [r for r in fields["row_mapping"] if r["panel"] == panel]
        if ax["kind"] == "line":
            for index, label in enumerate(dict.fromkeys(r["series"] for r in selected), 1):
                trace = ids.get(f"{panel}-line-{index}")
                vertices = points(trace) if trace is not None else []
                expected = sorted((r for r in selected if r["series"] == label), key=lambda r:r["plot_x"])
                if len(vertices) != len(expected) or any(
                    not same(plot_x(x), r["plot_x"], xmax-xmin) or not same(plot_y(y), r["y"], ymax-ymin)
                    for (x,y),r in zip(vertices, expected)):
                    issues.append(f"{panel}: line {label!r} does not join the source points in x order")
        for row in selected:
            key, n = row["id"], row["csv_row"]
            raw = source[n-2]
            val = float(raw[row["y_column"]]) * row["y_multiplier"]
            mark = ids.get(key)
            if mark is None:
                issues.append(key+": editable SVG mark missing")
                continue
            if any(raw[col] != cell["raw"] for col,cell in row["cells"].items()):
                issues.append(key+": recorded cells differ from source CSV")
            if ax["series_column"] and raw[ax["series_column"]] != row["series"]:
                issues.append(key+": series differs from source")
            if ax["categories"]:
                if raw[ax["x_column"]] != row["x"]:
                    issues.append(key+": category differs from source")
            elif float(raw[ax["x_column"]]) != row["x"]:
                issues.append(key+": x differs from source")
            if ax["kind"] == "bar":
                corners = points(mark)
                if len(corners) != 4:
                    issues.append(key+": expected editable rectangular bar")
                    continue
                actual_x = plot_x((corners[0][0] + corners[1][0])/2)
                actual_y = plot_y(corners[2][1])
                if not same(plot_y(corners[0][1]), 0, ymax-ymin):
                    issues.append(key+": bar baseline differs from zero")
            else:
                marker = mark.find(".//"+SVG+"use")
                if marker is None:
                    issues.append(key+": editable point missing")
                    continue
                actual_x, actual_y = plot_x(float(marker.get("x"))), plot_y(float(marker.get("y")))
            if not same(actual_y, val, ymax-ymin) or not same(actual_x, row["plot_x"], xmax-xmin):
                issues.append(key+": SVG geometry differs from source coordinates")
            if not (min(xmin,xmax) <= row["plot_x"] <= max(xmin,xmax) and min(ymin,ymax) <= val <= max(ymin,ymax)):
                issues.append(key+": mark outside displayed axis limits")
            if ink(mark, "fill") != ax["colors"][row["series"]]:
                issues.append(key+": mark color differs from series")
            if row.get("display_label") is not None and labels(ids.get(key+"-value")) != [row["display_label"]]:
                issues.append(key+": displayed value label differs")
            if row["error"]:
                lo, hi = row["error"]["lower"], row["error"]["upper"]
                factor = row["y_multiplier"]
                if ax["interval"]:
                    lo = float(raw[ax["interval"]["lower"]]) * factor
                    hi = float(raw[ax["interval"]["upper"]]) * factor
                elif ax["error"]:
                    magnitude = float(raw[ax["error"]]) * factor
                    lo, hi = val - magnitude, val + magnitude
                segment = ids.get(key+"-interval")
                ends = sorted(plot_y(y) for _,y in points(segment)) if segment is not None else []
                if len(ends) != 2 or not same(ends[0], lo, ymax-ymin) or not same(ends[1], hi, ymax-ymin):
                    issues.append(key+": SVG interval endpoints differ")
                if lo < min(ymin,ymax) or hi > max(ymin,ymax):
                    issues.append(key+": interval clipped by axis limits")
            measured.append({"id": key, "cell": row["cells"][row["y_column"]]["cell"], "source_value": raw[row["y_column"]],
                             "expected_y": val, "svg_y": round(actual_y, 10), "svg_x": round(actual_x, 10),
                             "absolute_y_error": abs(actual_y - val)})
    return {"svg": svg, "panels": panels, "checked_marks": len(measured), "marks": measured,
            "max_absolute_y_error": max((r["absolute_y_error"] for r in measured), default=None), "issues": issues}


def compare(first, last, before, after, changes=()):
    def data_rows(fields):
        return [{k: v for k,v in r.items() if k != "display_label"} for r in fields["row_mapping"]]
    def encodings(fields):
        return {name: {k:v for k,v in a.items() if k not in {"colors", "legend"}} for name,a in fields["axes"].items()}
    preserved = data_rows(before) == data_rows(after)
    original, edited = encodings(before), encodings(after)
    altered = []
    requested = {entry["field"] for entry in changes}
    for panel in original.keys() & edited.keys():
        for field in original[panel]:
            if original[panel][field] != edited[panel].get(field):
                explicit = field in {"xlim", "ylim"} and (
                    f"style.{field}" in requested or f"{panel}.style.{field}" in requested)
                altered.append({"panel": panel, "field": field, "before": original[panel][field],
                                "after": edited[panel].get(field), "requested_axis_edit": explicit})
    scales = original == edited
    issues = ["before: "+p for p in first["issues"]] + ["after: "+p for p in last["issues"]]
    if not preserved:
        issues.append("data mapping or uncertainty changed between versions")
    if original.keys() != edited.keys() or any(not item["requested_axis_edit"] for item in altered):
        issues.append("axis scale, category order, unit or data encoding changed between versions")
    return {"before": first, "final": last, "rows_before": first["checked_marks"], "rows_after": last["checked_marks"],
            "same_source_rows": preserved, "same_axes_and_encoding": scales, "encoding_changes": altered, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="final directory, or first directory for a two-directory edit")
    parser.add_argument("after", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    dest = args.after or args.directory
    fields = read(dest/"evidence-map.json")
    final = inspect_chart(dest, read(dest/"figure-source.json"), fields)
    if args.after or fields.get("edit_before"):
        path, stem, svg = (args.directory,"figure-source.json","figure.svg") if args.after else (dest,"before-source.json","before.svg")
        before = read(path/("evidence-map.json" if args.after else "before-map.json"))
        changes = read(dest/"changes.json") if (dest/"changes.json").is_file() else []
        report = compare(inspect_chart(path, read(path/stem), before, svg), final, before, fields, changes)
    else:
        report = {"final":final,"issues":final["issues"]}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"marks": final["checked_marks"], "issues": report["issues"]},ensure_ascii=False))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
