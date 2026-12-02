"""Turn delimited source cells into editable, individually identified chart marks."""
import csv
import math
from collections import Counter, defaultdict

from matplotlib import pyplot as plt
from matplotlib.colors import to_hex

PALETTE = ["#3775BA", "#19796D", "#B64342", "#7A56A4", "#66778B", "#C48027"]


def wrap_words(value, renderer, font, max_width):
    if "$" in value or " " not in value:
        return [value]
    lines, line = [], ""
    for word in value.split():
        candidate = f"{line} {word}".lstrip()
        width, _, _ = renderer.get_text_width_height_descent(candidate, font, ismath=False)
        if line and width > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    return [*lines, line]


def column_letter(index):
    text = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        text = chr(65 + remainder) + text
    return text


def number(row, field, row_number):
    try:
        value = float(row[field])
        if math.isfinite(value):
            return value
    except (ValueError, TypeError):
        pass
    raise ValueError(f"expected a finite number in column {field!r}, source row {row_number}: {row.get(field)!r}")


def panel_rows(panel, table, letters, prefix):
    y, x, series_field = panel["y"], panel["x"], panel.get("series")
    wide = isinstance(y, dict)
    if wide and series_field:
        raise ValueError("use named wide measurement columns or a long-form series field")
    measures = y if wide else {panel.get("series_label", ""): y}
    filt, error, interval = panel.get("where", {}), panel.get("error"), panel.get("interval")
    if interval and error:
        raise ValueError("choose a symmetric error column or two interval endpoints")
    if (interval or error) and not (interval or {}).get("kind", panel.get("error_kind")):
        raise ValueError("supply the source definition in interval.kind or error_kind")
    factor = float(panel.get("y_multiplier", 1))
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("y_multiplier must be positive and finite")
    fields = [x, *measures.values(), *filt, *panel.get("source_fields", [])]
    fields += [v for v in [series_field, error, (interval or {}).get("lower"), (interval or {}).get("upper")] if v]
    missing = set(fields).difference(letters)
    if missing:
        raise ValueError(f"missing source columns {sorted(missing)}; available: {list(letters)}")
    categorical = panel.get("kind", "bar") == "bar" or panel.get("x_axis") == "categorical"
    result = []
    for n, row in enumerate(table, 2):
        if any(row[key] not in (allowed if isinstance(allowed, list) else [allowed]) for key, allowed in filt.items()):
            continue
        if not row[x] or (series_field and not row[series_field]):
            raise ValueError(f"empty category or series in source row {n}")
        for label, field in measures.items():
            group = row[series_field] if series_field else label
            value = number(row, field, n) * factor
            reported = None
            if interval:
                lo = number(row, interval["lower"], n) * factor
                hi = number(row, interval["upper"], n) * factor
                if not lo <= value <= hi:
                    raise ValueError(f"interval does not contain {field} at row {n}")
                reported = {"lower": lo, "upper": hi, "kind": interval["kind"]}
            elif error:
                magnitude = number(row, error, n) * factor
                if magnitude < 0:
                    raise ValueError(f"negative error magnitude at row {n}")
                reported = {"lower": value - magnitude, "upper": value + magnitude, "kind": panel["error_kind"]}
            used = [key for key in fields if key == field or key not in measures.values()]
            result.append({"id": f"{prefix}row-{n}" + ("-" + letters[field] if wide else ""),
                           "csv_row": n, "series": group, "x": row[x] if categorical else number(row, x, n),
                           "y": value, "value_in_source": row[field], "y_column": field, "y_multiplier": factor,
                           "error": reported, "cells": {key: {"cell": f"{letters[key]}{n}", "raw": row[key]}
                                                      for key in used},
                           "sources": panel.get("sources", [])})
    if not result:
        raise ValueError(f"no data for panel {panel.get('title', '')!r} after selection {filt}")
    return result, categorical


def plot_panel(ax, spec, rows, categorical, panel_id, color_index):
    style = spec.get("style", {})
    kind = spec.get("kind", "bar")
    if kind not in {"bar", "line", "scatter"}:
        raise ValueError("kind must be bar, line or scatter")
    groups = defaultdict(list)
    for row in rows:
        groups[row["series"]].append(row)
    categories = list(dict.fromkeys(r["x"] for r in rows))
    if "category_order" in spec:
        ordered = spec["category_order"]
        if not categorical or len(ordered) != len(categories) or set(ordered) != set(categories):
            raise ValueError("category_order must name each plotted category once")
        categories = ordered
    positions = {name: n for n, name in enumerate(categories)}
    counts = Counter(r["x"] for r in rows)
    grouped = kind == "bar" and max(counts.values()) > 1
    width = .76 / len(groups) if grouped else .68
    colors = {}
    for i, (label, values) in enumerate(groups.items()):
        palette_index = color_index.setdefault(label, len(color_index)) % len(PALETTE)
        color = to_hex(style.get("colors", {}).get(label, PALETTE[palette_index]))
        colors[label] = color
        for row in values:
            row["plot_x"] = positions[row["x"]] if categorical else row["x"]
            if grouped:
                row["plot_x"] += (i - (len(groups) - 1) / 2) * width
        if kind == "line":
            values.sort(key=lambda r: r["plot_x"])
            ax.plot([r["plot_x"] for r in values], [r["y"] for r in values],
                    color=color, label=label, linewidth=1.6, gid=f"{panel_id}-line-{i+1}")
        if kind == "bar" and len({r["x"] for r in values}) != len(values):
            raise ValueError(f"duplicate category within series {label!r}; resolve replicates using the source definition")
        for j, row in enumerate(values):
            x, y, key, err = row["plot_x"], row["y"], row["id"], row["error"]
            series_label = label if j == 0 else "_nolegend_"
            if kind == "bar":
                bars = ax.bar(x, y, width=width, color=color, edgecolor="#20364B", linewidth=.6, label=series_label)
                bars[0].set_gid(key)
            else:
                ax.plot(x, y, "o", color=color, ms=5, gid=key,
                        label=series_label if kind == "scatter" else "_nolegend_")
            if err:
                variation = ax.errorbar(x, y, yerr=[[y - err["lower"]], [err["upper"] - y]],
                                        fmt="none", color=color, lw=1, capsize=3)
                variation.lines[2][0].set_gid(key + "-interval")
            if style.get("show_values"):
                label_text = format(y, style["value_format"]) if "value_format" in style else (
                    row["value_in_source"] if row["y_multiplier"] == 1 else format(y, ".6g"))
                label_y = (err["upper"] if y >= 0 else err["lower"]) if err else y
                ax.annotate(label_text, (x, label_y), xytext=(0, 4 if y >= 0 else -4), textcoords="offset points",
                            ha="center", va="bottom" if y >= 0 else "top", fontsize=9, gid=key+"-value")
                row["display_label"] = label_text
    if categorical:
        ax.set_xticks(range(len(categories)), categories, rotation=style.get("tick_rotation", 0))
        for i, tick in enumerate(ax.get_xticklabels(), 1):
            tick.set_gid(f"{panel_id}-category-{i}")
    if kind == "bar":
        ax.set_ylim(bottom=min(0, ax.get_ylim()[0]), top=max(0, ax.get_ylim()[1]))
    for option, setter in [("xlim", ax.set_xlim), ("ylim", ax.set_ylim)]:
        if style.get(option):
            setter(*style[option])
    if style.get("yticks"):
        ax.set_yticks(style["yticks"])
    ax.set(xlabel=spec["xlabel"], ylabel=spec["ylabel"])
    ax.xaxis.label.set_gid(panel_id + "-xlabel")
    ax.yaxis.label.set_gid(panel_id + "-ylabel")
    ax.patch.set_gid(panel_id + "-plot-area")
    ax.set_title(spec.get("title", ""), loc="left", fontsize=13, fontweight="bold", pad=10)
    ax.grid(axis="y", linewidth=.6, color="#DCE5EE")
    ax.set_axisbelow(True)
    legend = None
    if style.get("show_legend", True) and any(groups):
        legend = ax.legend(frameon=False, loc=style.get("legend", "best"), fontsize=9)
        legend.set_gid(panel_id + "-legend")
        handles = getattr(legend, "legend_handles", None)
        if handles is None:
            handles = legend.legendHandles
        for n, handle in enumerate(handles, 1):
            handle.set_gid(f"{panel_id}-legend-key-{n}")
    return {"kind": kind, "xlim": list(ax.get_xlim()), "ylim": list(ax.get_ylim()),
            "xlabel": spec["xlabel"], "ylabel": spec["ylabel"], "x_column": spec["x"], "series_column": spec.get("series"),
            "categories": categories if categorical else [], "colors": colors, "legend": [t.get_text() for t in legend.get_texts()] if legend else [],
            "where": spec.get("where", {}), "error": spec.get("error"), "interval": spec.get("interval"),
            "error_kind": spec.get("error_kind")}


def draw_chart(spec, data_file):
    with data_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t" if data_file.suffix.lower() == ".tsv" else ",")
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers):
            raise ValueError("duplicate source column heading; disambiguate it against the original table")
        table = list(reader)
    letters = {name: column_letter(n) for n, name in enumerate(headers, 1)}
    multi = bool(spec.get("panels"))
    panels = spec["panels"] if multi else [{}]
    cols = min(len(panels), int(spec.get("columns", 2)))
    nr = math.ceil(len(panels) / cols)
    figsize = spec.get("size_inches", ([4.5 * cols, 3.5 * nr + .65] if multi else [7, 4.4]))
    fig, axes = plt.subplots(nr, cols, squeeze=False, figsize=figsize, layout="constrained")
    mapping, metadata, color_index = [], {}, {}
    for i, (ax, override) in enumerate(zip(axes.flat, panels), 1):
        panel = {**spec, **override, "style": {**spec.get("style", {}), **override.get("style", {})}}
        if multi:
            panel["title"] = override.get("title", "")
        panel_id = f"panel-{i}"
        rows, categorical = panel_rows(panel, table, letters, panel_id+"-" if multi else "")
        metadata[panel_id] = plot_panel(ax, panel, rows, categorical, panel_id, color_index)
        for row in rows:
            row["panel"] = panel_id
        mapping.extend(rows)
    for ax in list(axes.flat)[len(panels):]:
        ax.remove()
    if multi and spec.get("title"):
        fig.suptitle(spec["title"], fontsize=15, fontweight="bold")
    notes = {}
    for key, source in spec.get("evidence", {}).items():
        if isinstance(source, dict) and source.get("figure_note"):
            if not source.get("material") or not source.get("locator"):
                raise ValueError(f"figure_note {key!r} requires the source material and locator")
            notes[key] = source["figure_note"]
    footer = "\n".join(v for v in [*notes.values(), spec.get("caption"), spec.get("source_credit")] if v)
    if footer:
        label = fig.supxlabel(footer, x=.025, ha="left", fontsize=9, color="#425466", gid="chart-footer")
        if notes:
            renderer = fig.canvas.get_renderer()
            width = fig.bbox.width * .95
            lines = [line for paragraph in footer.split("\n")
                     for line in wrap_words(paragraph, renderer, label.get_fontproperties(), width)]
            label.set_text("\n".join(lines))
            fig.canvas.draw()
            bounds = label.get_window_extent(renderer)
            if bounds.width > width or bounds.y1 >= min(ax.get_tightbbox(renderer).y0 for ax in fig.axes):
                raise ValueError("chart footer exceeds the available space; shorten the notes or add a line break")
    return fig, {"source_csv": spec.get("source_name", data_file.name), "axes": metadata, "row_mapping": mapping,
                 "figure_note_sources": {"chart-footer": list(notes)} if notes else {}}

