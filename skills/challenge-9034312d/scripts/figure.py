#!/usr/bin/env python3
"""Render source-linked scientific drawings and CSV plots into editable SVG, PDF, and PNG."""
import argparse
import collections
import copy
import csv
import json
import math
import shutil
from pathlib import Path
from layout_diagram import layout

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import is_color_like
from matplotlib.font_manager import FontProperties, fontManager
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch, PathPatch, Polygon
from matplotlib.path import Path as MplPath
from matplotlib.transforms import Bbox


_installed_fonts = {item.name for item in fontManager.ttflist}
_figure_fonts = [name for name in ("DejaVu Sans", "Noto Sans CJK SC", "Noto Sans CJK JP", "Microsoft YaHei", "Arial")
                 if name in _installed_fonts]
matplotlib.rcParams.update({
    "font.family": _figure_fonts,
    "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
    "axes.labelcolor": "#20364B", "text.color": "#20364B", "svg.fonttype": "none",
    "pdf.fonttype": 42, "axes.linewidth": 0.8, "image.composite_image": False,
})
INK = "#20364B"
ACCENT = "#0F4D92"
PALETTE = ["#3775BA", "#19796D", "#B64342", "#7A56A4", "#66778B", "#C48027"]
EDGE_STYLES = {
    "flow": ("-|>", INK, "-"),
    "material": ("-|>", "#16735F", "-"),
    "energy": ("-|>", "#B34D1B", "-."),
    "dependency": ("-|>", "#263C55", "-"),
    "return": ("-|>", "#6F4C91", "--"),
    "activation": ("-|>", "#19796D", "-"),
    "inhibition": ("-", "#B64342", "-"),
    "association": ("-", "#66778B", "-"),
    "binding": ("-", "#66778B", "-"),
    "phosphorylation": ("-|>", "#704497", "-"),
    "transport": ("-|>", "#165D9B", "-"),
    "optical": ("-|>", "#AB530D", "-"),
    "optical-outbound": ("-|>", "#126B91", "-"),
    "optical-return": ("-|>", "#A04E28", "--"),
    "optical-output": ("-|>", "#715295", "-"),
    "signal": ("-|>", "#1A5293", "--"),
    "control": ("-|>", "#704497", ":"),
    "uncertain": ("-|>", "#66778B", "--"),
}
EDGE_LABELS = {"flow": "Flow", "activation": "Activation", "inhibition": "Inhibition",
               "material": "Material flow", "energy": "Energy flow", "dependency": "Prerequisite", "return": "Return / repeat",
               "association": "Association", "binding": "Binding", "phosphorylation": "Phosphorylation",
               "transport": "Transport", "optical": "Optical path", "optical-outbound": "Incident or outbound light",
               "optical-return": "Returning light", "optical-output": "Recombined light", "signal": "Readout signal",
               "control": "Control path", "uncertain": "Uncertain direction or mechanism"}
COMPONENT_GLYPHS = {
    "mirror": [[(-1, 1), (1, -1)], [(-.7, 1.35), (1.3, -.65)]],
    "beam_splitter": [[(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)], [(-1, 1), (1, -1)]],
    "lens": [[(0, -1.25), (-.6, -.55), (-.75, 0), (-.6, .55), (0, 1.25),
              (.6, .55), (.75, 0), (.6, -.55), (0, -1.25)]],
    "detector": [[(-1, .7), (-1, -.7), (1, -.7), (1, .7), (-1, .7)],
                 [(-.65, 0), (-.3, 0), (0, -.35), (.3, .35), (.65, 0)]],
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def graph_index(spec):
    result = {}
    for layer in ("panels", "nodes", "edges", "insets", "dimensions"):
        for item in spec.get(layer, []):
            identifier = item["id"]
            if identifier in result:
                raise ValueError("duplicate element ID: " + identifier)
            result[identifier] = item
    return result


def apply_changes(spec, edit):
    updated = copy.deepcopy(spec)
    by_id = graph_index(updated)
    applied = []
    for change in edit.get("elements", []):
        item = by_id[change["id"]]
        for field, after in change["set"].items():
            if field not in {"label", "label_xy", "box", "via", "from_port", "to_port", "fill", "color", "fontsize",
                             "from", "to", "from_interface", "to_interface", "ports", "kind", "sources"}:
                raise ValueError("unsupported edit field: " + field)
            before = item.get(field)
            item[field] = after
            if field in {"from_port", "to_port"}:
                item.pop(field.replace("_port", "_interface"), None)
            applied.append({"id": item["id"], "field": field, "before": before, "after": after})
    if "style" in edit:
        for key, value in edit["style"].items():
            style = updated.setdefault("style", {})
            applied.append({"field": "style." + key, "before": style.get(key), "after": value})
            style[key] = value
    return updated, applied


def bbox(item, width, height):
    x, y, w, h = map(float, item["box"])
    if not (0 <= x < x + w <= width and 0 <= y < y + h <= height):
        raise ValueError("box outside figure: " + item["id"])
    return x, y, w, h


def center(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


def border(box, target):
    x, y = center(box)
    dx, dy = target[0] - x, target[1] - y
    distance = max(abs(dx) / (box[2] / 2), abs(dy) / (box[3] / 2))
    if distance == 0:
        raise ValueError("coincident edge endpoints; route via a bend")
    return x + dx / distance, y + dy / distance


def endpoint(box, target, port):
    if port is None:
        return border(box, target)
    x, y, width, height = box
    px, py = map(float, port)
    if not (0 <= px <= 1 and 0 <= py <= 1):
        raise ValueError("port coordinates must be between zero and one")
    return x + px * width, y + py * height


def evidence_links(spec, items):
    ledger = spec.get("evidence", {})
    for item in items:
        refs = item.get("sources", [])
        if not refs or any(ref not in ledger for ref in refs):
            raise ValueError("missing or unknown evidence ID: " + item["id"])
    fields = ("id", "label", "from", "to", "from_port", "to_port", "via", "kind", "claim_type", "compartment",
              "entity_type", "direction_basis", "port_basis", "parameters", "between", "start", "end", "sources",
              "ports", "from_interface", "to_interface", "lane", "step", "step_number", "input", "output", "condition")
    return [{key: item[key] for key in fields if key in item} for item in items]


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


def fit_label(label, renderer, max_width, max_height, minimum):
    """Fit word wrapping to the printed box without shrinking below the stated minimum."""
    original = label.get_text().split("\n")
    size = label.get_fontsize()
    minimum = min(size, minimum)
    while True:
        label.set_fontsize(size)
        lines = [line for row in original for line in wrap_words(row, renderer, label.get_fontproperties(), max_width)]
        label.set_text("\n".join(lines))
        ink = label.get_window_extent(renderer)
        if (ink.width <= max_width and ink.height <= max_height) or size <= minimum:
            return
        size = max(size - .5, minimum)


def draw_inset(ax, inset, origin, width, height):
    x, y, w, h = bbox(inset, width, height)
    image = plt.imread(origin / inset["path"])
    rows, columns = image.shape[:2]
    caption = inset.get("caption")
    usable = h - 30 if caption else h
    if usable <= 0:
        raise ValueError("space needed for inset caption: " + inset["id"])
    scale = min(w / columns, usable / rows)
    iw, ih = columns * scale, rows * scale
    left, top = x + (w - iw) / 2, y + (usable - ih) / 2
    ax.imshow(image, extent=(left, left + iw, top + ih, top), aspect="auto", zorder=1).set_gid(inset["id"])
    if caption:
        label = ax.text(x + w / 2, y + h - 12, caption, va="center", ha="center", fontsize=inset.get("fontsize", 8.5))
        label.set_gid(inset["id"] + "-label")
        return label
    return None


def stroke_edge(ax, points, kind, color, identifier, scale=14):
    arrow, _, linestyle = EDGE_STYLES[kind]
    path = MplPath(points, [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1))
    patch = FancyArrowPatch(path=path, arrowstyle=arrow, mutation_scale=scale, lw=1.5,
                            color=color, linestyle=linestyle, zorder=2)
    ax.add_patch(patch).set_gid(identifier)
    if kind == "inhibition":
        (x, y), (a, b) = points[-1], points[-2]
        length = math.hypot(x - a, y - b)
        dx, dy = (y - b) * 7 / length, (x - a) * 7 / length
        stop, = ax.plot([x - dx, x + dx], [y + dy, y - dy], color=color, lw=1.6, zorder=4)
        stop.set_gid(identifier + "-stop")


def draw_legend(ax, spec, entries, width, height):
    x0, y = spec.get("legend_origin", [width * .04, height * .87])
    right = x0 + spec.get("legend_width", width * .96 - x0)
    renderer = ax.figure.canvas.get_renderer()
    transform = ax.transData.get_matrix()
    pixels_x, pixels_y = transform[0][0], abs(transform[1][1])
    glyph = renderer.points_to_pixels(20) / pixels_x
    gap = renderer.points_to_pixels(7) / pixels_x
    row_height = renderer.points_to_pixels(14) / pixels_y
    font = FontProperties(family=_figure_fonts, size=9)
    labels = []
    x = x0
    for number, item in enumerate(entries, 1):
        text_width, _, _ = renderer.get_text_width_height_descent(item["label"], font, ismath=False)
        size = glyph + gap + text_width / pixels_x
        if x > x0 and x + size > right:
            x, y = x0, y + row_height
        kind = item["kind"]
        name = f"legend-{number}"
        stroke_edge(ax, [(x, y), (x + glyph, y)], kind, item.get("color", EDGE_STYLES[kind][1]), name, scale=11)
        label = ax.text(x + glyph + gap, y, item["label"], va="center", fontproperties=font, zorder=4)
        label.set_gid(name + "-label")
        labels.append((name, label))
        x += size + 2 * gap
    return labels


def draw_figure(spec, origin=Path(".")):
    width, height = map(float, spec.get("canvas", [1200, 680]))
    if not (240 <= width <= 4000 and 180 <= height <= 4000):
        raise ValueError("canvas must have usable figure dimensions")
    nodes = spec["nodes"]
    panels = spec.get("panels", [])
    edges = spec.get("edges", [])
    insets = spec.get("insets", [])
    dimensions = spec.get("dimensions", [])
    graph_index(spec)
    evidence = evidence_links(spec, nodes + edges + insets + dimensions + [p for p in panels if p.get("sources")])
    boxes = {node["id"]: bbox(node, width, height) for node in nodes}
    printed_width = float(spec.get("width_mm", width / 100 * 25.4))
    if printed_width <= 0 or not math.isfinite(printed_width):
        raise ValueError("width_mm must be a positive physical width")
    w_inches = printed_width / 25.4
    fig = plt.figure(figsize=(w_inches, w_inches * height / width), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()
    text_artists = []
    if spec.get("title"):
        text_artists.append(("title", ax.text(width * .04, height * .065, spec["title"], color=INK, va="center", fontsize=22, weight="bold")))
    if spec.get("subtitle"):
        text_artists.append(("subtitle", ax.text(width * .04, height * .117, spec["subtitle"], color="#52677A", va="center", fontsize=11)))
    for panel in panels:
        x, y, w, h = bbox(panel, width, height)
        patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=9",
                               facecolor=panel.get("fill", "#F4F8FC"), edgecolor="#CBD9E4", lw=0.9, zorder=0)
        ax.add_patch(patch).set_gid(panel["id"])
        panel_title = ax.text(x + 13, y + 12, panel["label"], va="top", fontsize=11, weight="bold", color=ACCENT)
        panel_title.set_gid(panel["id"] + "-label")
        text_artists.append((panel["id"], panel_title))
    for inset in insets:
        label = draw_inset(ax, inset, origin, width, height)
        if label is not None:
            text_artists.append((inset["id"], label))
    for item in dimensions:
        x0, y0 = item["start"]
        x1, y1 = item["end"]
        half = item.get("tick_half_length", 7)
        if x0 == x1:
            xx, yy = [x0 - half, x0 + half, x0, x1, x1 - half, x1 + half], [y0, y0, y0, y1, y1, y1]
        elif y0 == y1:
            xx, yy = [x0, x0, x0, x1, x1, x1], [y0 - half, y0 + half, y0, y1, y1 - half, y1 + half]
        else:
            raise ValueError("use an aligned horizontal or vertical dimension: " + item["id"])
        ax.plot(xx, yy, color="#657A8D", lw=.85, zorder=2)[0].set_gid(item["id"])
    obstructed = []
    for edge in edges:
        source, target = boxes[edge["from"]], boxes[edge["to"]]
        bends = [tuple(map(float, p)) for p in edge.get("via", [])]
        if any(not (0 <= x <= width and 0 <= y <= height) for x, y in bends):
            raise ValueError("edge bend outside figure: " + edge["id"])
        points = [endpoint(source, bends[0] if bends else center(target), edge.get("from_port")),
                  *bends, endpoint(target, bends[-1] if bends else center(source), edge.get("to_port"))]
        kind = edge.get("kind", "flow")
        color = edge.get("color", EDGE_STYLES[kind][1])
        path = MplPath(points, [MplPath.MOVETO] + [MplPath.LINETO] * (len(points) - 1))
        collisions = [key for key, (x, y, w, h) in boxes.items()
                      if key not in {edge["from"], edge["to"]} and w > 8 and h > 8
                      and path.intersects_bbox(Bbox.from_bounds(x + 4, y + 4, w - 8, h - 8), filled=False)]
        if collisions:
            obstructed.append({"edge": edge["id"], "nodes": collisions})
        stroke_edge(ax, points, kind, color, edge["id"])
        if edge.get("label"):
            lx, ly = edge.get("label_xy", [(points[0][0] + points[-1][0]) / 2,
                                            (points[0][1] + points[-1][1]) / 2 - 10])
            label = ax.text(lx, ly, edge["label"], ha="center", va="center", color=color,
                            fontsize=edge.get("fontsize", 10), zorder=5,
                            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
            label.set_gid(edge["id"] + "-label")
            text_artists.append((edge["id"], label))
    labels = []
    for node in nodes:
        x, y, w, h = boxes[node["id"]]
        colors = {"facecolor": node.get("fill", "#E8F0F8"), "edgecolor": node.get("color", ACCENT),
                  "linewidth": 1.1, "zorder": 3}
        shape = node.get("shape")
        if shape == "splitter":
            artist = Polygon([(x, y + h * .92), (x + w * .92, y), (x + w, y + .08 * h),
                              (x + .08 * w, y + h)], closed=True, **colors)
        elif shape == "photodetector":
            path = MplPath([(x, y), (x + w, y), (x + w, y + h * 1.33), (x, y + h * 1.33), (x, y), (x, y)],
                           [MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4, MplPath.CLOSEPOLY])
            artist = PathPatch(path, **colors)
        elif shape == "decision":
            artist = Polygon([(x + w/2, y), (x + w, y + h/2), (x + w/2, y + h), (x, y + h/2)], closed=True, **colors)
        elif shape == "ellipse":
            artist = Ellipse(center(boxes[node["id"]]), w, h, **colors)
        else:
            box_style = "square,pad=0" if shape == "rect" else "round,pad=0,rounding_size=9"
            artist = FancyBboxPatch((x, y), w, h, boxstyle=box_style, **colors)
        if shape != "text":
            ax.add_patch(artist).set_gid(node["id"])
        weight = node.get("weight", "normal")
        glyph = COMPONENT_GLYPHS.get(node.get("glyph"))
        text_offset = 0
        if glyph:
            scale = min(h * .16, w * .065)
            cx, cy = x + 2.0 * scale, y + h / 2
            for index, segment in enumerate(glyph, 1):
                gx, gy = zip(*((cx + px * scale, cy + py * scale) for px, py in segment))
                ax.plot(gx, gy, color=colors["edgecolor"], linewidth=1.1, zorder=4)[0].set_gid(f"{node['id']}-glyph-{index}")
            text_offset = 4 * scale
        if not node.get("label"):
            continue
        label = ax.text(x + (w + text_offset) / 2, y + h / 2, node["label"], ha="center", va="center",
                        fontsize=node.get("fontsize", 12), weight="bold" if weight == "semibold" else weight, zorder=4)
        label.set_gid(node["id"] if shape == "text" else node["id"] + "-label")
        labels.append((node["id"], label, x + text_offset, y, w - text_offset, h))
    legend_items = spec.get("legend")
    if legend_items == "auto":
        styles = dict.fromkeys((e.get("kind", "flow"), e.get("color")) for e in edges)
        legend_items = [{"kind": k, "label": EDGE_LABELS[k], **({"color": c} if c else {})} for k, c in styles]
    if legend_items:
        text_artists.extend(draw_legend(ax, spec, legend_items, width, height))
    if spec.get("caption"):
        at = spec.get("caption_xy", [width * .04, height * .953])
        text_artists.append(("caption", ax.text(*at, spec["caption"], color="#52677A", va="center",
                                                fontsize=spec.get("caption_fontsize", 10))))
    renderer = fig.canvas.get_renderer()
    for _id, label, x, y, w, h in labels:
        left, top = ax.transData.transform((x + 5, y + 4))
        right, bottom = ax.transData.transform((x + w - 5, y + h - 4))
        fit_label(label, renderer, right - left, top - bottom, spec.get("min_label_pt", 8.5))
    fig.canvas.draw()
    overflow = []
    for identifier, label, x, y, w, h in labels:
        text_bounds = label.get_window_extent(renderer)
        left, top = ax.transData.transform((x + 5, y + 4))
        right, bottom = ax.transData.transform((x + w - 5, y + h - 4))
        if (text_bounds.x0 < left or text_bounds.x1 > right or
                text_bounds.y0 < bottom or text_bounds.y1 > top):
            overflow.append(identifier)
    collisions = []
    label_ids = {edge["id"] for edge in edges} | {panel["id"] for panel in panels}
    for identifier, artist in text_artists:
        bounds = artist.get_window_extent(renderer)
        if bounds.x0 < 0 or bounds.y0 < 0 or bounds.x1 > fig.bbox.width or bounds.y1 > fig.bbox.height:
            overflow.append(identifier)
        if identifier in label_ids:
            for node_id, (x, y, w, h) in boxes.items():
                left, top = ax.transData.transform((x + 2, y + 2))
                right, bottom = ax.transData.transform((x + w - 2, y + h - 2))
                if bounds.overlaps(Bbox.from_extents(left, bottom, right, top)):
                    collisions.append({"label": identifier, "node": node_id})
    return fig, {"element_evidence": evidence, "labels_to_review": overflow,
                 "edges_through_nodes": obstructed, "labels_over_nodes": collisions,
                 "render_width_mm": round(printed_width, 2)}


def error_values(value, row, error_column, bounds, number):
    if bounds:
        lo, hi = float(row[bounds["lower"]]), float(row[bounds["upper"]])
        if not (math.isfinite(lo) and math.isfinite(hi) and lo <= value <= hi):
            raise ValueError(f"invalid interval containing the estimate in CSV row {number}")
        return (value - lo, hi - value), {"lower": lo, "upper": hi, "kind": bounds.get("kind")}
    if error_column:
        magnitude = float(row[error_column])
        if magnitude < 0 or not math.isfinite(magnitude):
            raise ValueError(f"invalid error magnitude in CSV row {number}")
        return (magnitude, magnitude), magnitude
    return None, None


def draw_chart(spec, data_file):
    with data_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t" if data_file.suffix.lower() == ".tsv" else ",")
        table = list(reader)
    style = spec.get("style", {})
    xcol, ycol, seriescol = spec["x"], spec["y"], spec.get("series")
    errcol = spec.get("error")
    interval = spec.get("interval")
    if errcol and interval:
        raise ValueError("choose symmetric error magnitudes or lower/upper interval columns")
    kind = spec.get("kind", "bar")
    if kind not in {"line", "scatter", "bar"}:
        raise ValueError("supported chart types: bar, line, scatter")
    categorical = kind == "bar" or spec.get("x_axis") == "categorical"
    groups = collections.defaultdict(list)
    mapping = []
    for row_number, row in enumerate(table, 2):
        series = row[seriescol] if seriescol else spec.get("series_label", "")
        value = float(row[ycol])
        x = row[xcol] if categorical else float(row[xcol])
        if not math.isfinite(value) or (not isinstance(x, str) and not math.isfinite(x)):
            raise ValueError(f"non-finite value in CSV row {row_number}")
        error, reported = error_values(value, row, errcol, interval, row_number)
        symbol = f"row-{row_number}"
        groups[series].append((symbol, x, value, error))
        mapping.append({"id": symbol, "csv_row": row_number, "series": series,
                        "x": x, "y": value, "value_in_source": row[ycol], "error": reported})
    if not groups:
        raise ValueError("no CSV data rows")
    size = spec.get("size_inches", [8, 4.9])
    fig, ax = plt.subplots(figsize=size, layout="constrained")
    x_levels = list(dict.fromkeys(row["x"] for row in mapping))
    if categorical and "category_order" in spec:
        requested = spec["category_order"]
        if len(requested) != len(x_levels) or set(requested) != set(x_levels):
            raise ValueError("category_order must name each source category once")
        x_levels = requested
    positions = {x: n for n, x in enumerate(x_levels)}
    category_counts = collections.Counter(x for values in groups.values() for _, x, _, _ in values)
    grouped = any(n > 1 for n in category_counts.values())
    bar_width = .76 / len(groups) if grouped else .68
    for group_index, (label, values) in enumerate(groups.items()):
        color = style.get("colors", {}).get(label, PALETTE[group_index % len(PALETTE)])
        if not is_color_like(color):
            raise ValueError("invalid series color: " + color)
        ids, x, y, errors = zip(*values)
        if kind == "bar":
            if len(x) != len(set(x)):
                raise ValueError("duplicate bar category within one series: " + label)
            offset = (group_index - (len(groups) - 1) / 2) * bar_width if grouped else 0
            error = list(zip(*errors)) if errcol or interval else None
            bars = ax.bar([positions[v] + offset for v in x], y, width=bar_width, yerr=error,
                          color=color, edgecolor=INK, linewidth=.6, capsize=2, label=label)
            for identifier, patch in zip(ids, bars):
                patch.set_gid(identifier)
            if style.get("show_values"):
                ax.bar_label(bars, [format(v, style.get("value_format", ".4g")) for v in y], padding=3, fontsize=10)
        else:
            if kind == "line":
                trace, = ax.plot([positions[value] for value in x] if categorical else x, y, "-", color=color,
                                 linewidth=1.7, label=label)
                trace.set_gid(f"series-{group_index + 1}")
            for index, (identifier, x_value, y_value, error) in enumerate(values):
                points = ax.errorbar([positions[x_value] if categorical else x_value], [y_value],
                                     yerr=[[error[0]], [error[1]]] if error else None,
                                     fmt="o", color=color, linewidth=1, markersize=4.5, capsize=2,
                                     label=label if kind == "scatter" and index == 0 else "_nolegend_")
                marker, caps, bars = points.lines
                marker.set_gid(identifier)
                for number, element in enumerate([*caps, *bars], 1):
                    element.set_gid(f"{identifier}-error-{number}")
    if categorical:
        ax.set_xticks(range(len(x_levels)), x_levels)
    if kind == "bar":
        ax.set_ylim(bottom=min(0, ax.get_ylim()[0]))
    ax.set(xlabel=spec["xlabel"], ylabel=spec["ylabel"])
    ax.set_title(spec.get("title", ""), loc="left", fontsize=15, fontweight="bold", pad=13)
    ax.grid(axis="y", linewidth=.6, color="#DCE5EE")
    ax.set_axisbelow(True)
    if seriescol or spec.get("series_label"):
        ax.legend(frameon=False, loc=style.get("legend", "best"))
    if style.get("ylim"):
        ax.set_ylim(*style["ylim"])
    return fig, {"source_csv": str(data_file), "row_mapping": mapping}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["diagram", "chart"])
    parser.add_argument("spec", type=Path)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--edit", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    spec = read(args.spec)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.mode == "diagram":
        spec = layout(spec)
    changes = []
    if args.edit:
        if args.mode == "diagram":
            initial, _ = draw_figure(spec, args.spec.parent)
            initial.savefig(args.out / "before.svg", dpi=args.dpi, facecolor="white")
            plt.close(initial)
        spec, changes = apply_changes(spec, read(args.edit))
        if args.mode == "diagram":
            spec = layout(spec)
    if args.mode == "chart":
        if not args.data:
            parser.error("chart requires --data")
        fig, fields = draw_chart(spec, args.data)
    else:
        fig, fields = draw_figure(spec, args.spec.parent)
    for suffix in ("svg", "pdf", "png"):
        fig.savefig(args.out / ("figure." + suffix), dpi=args.dpi, facecolor="white")
    plt.close(fig)
    for number, inset in enumerate(spec.get("insets", []), 1):
        source = (args.spec.parent / inset["path"]).resolve()
        relative = Path("assets") / f"inset-{number:02}{source.suffix.lower()}"
        destination = args.out / relative
        destination.parent.mkdir(exist_ok=True)
        if source != destination.resolve():
            shutil.copyfile(source, destination)
        inset["path"] = relative.as_posix()
    save(args.out / "figure-source.json", spec)
    save(args.out / "evidence-map.json", {"evidence": spec.get("evidence", {}), **fields})
    save(args.out / "changes.json", changes)
    print(json.dumps({"output": str(args.out), "changes": len(changes),
                      "labels_to_review": fields.get("labels_to_review", []), "labels_over_nodes": fields.get("labels_over_nodes", []),
                      "edges_through_nodes": fields.get("edges_through_nodes", [])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
