#!/usr/bin/env python3
"""Lay out source-defined diagram components by compartment and process step."""
import argparse
import copy
import json
import math
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from pathlib import Path


def box_center(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


def intersects(a, b, box):
    x, y, w, h = box
    x0, y0 = a
    x1, y1 = b
    if x0 == x1:
        return x < x0 < x + w and min(y0, y1) < y + h and max(y0, y1) > y
    if y0 == y1:
        return y < y0 < y + h and min(x0, x1) < x + w and max(x0, x1) > x
    return False


def route(edge, boxes):
    if edge.get("via") or "from_port" in edge or "to_port" in edge:
        return
    start, end = edge["from"], edge["to"]
    if start == end:
        x, y, w, h = boxes[start]
        edge.update(from_port=[1, .35], to_port=[1, .70], via=[[x + w + 24, y + h * .35], [x + w + 24, y + h * .70]])
        return
    x, y, w, h = boxes[start]
    u, v, p, q = boxes[end]
    sx, sy = box_center(boxes[start])
    tx, ty = box_center(boxes[end])
    others = [box for key, box in boxes.items() if key not in {start, end}]
    candidates = []
    sx_port, tx_port = ([1, .38], [0, .38]) if sx <= tx else ([0, .62], [1, .62])
    sy_port, ty_port = ([.62, 1], [.62, 0]) if sy <= ty else ([.38, 0], [.38, 1])
    ax, ay = x + sx_port[0] * w, y + sx_port[1] * h
    bx, by = u + tx_port[0] * p, v + tx_port[1] * q
    if (bx - ax) * (tx - sx) > 0:
        bases = [(ax + bx) / 2, *[value for cx, cy, cw, ch in others for value in (cx - 15, cx + cw + 15)]]
        for mid in dict.fromkeys(bases):
            if min(ax, bx) <= mid <= max(ax, bx):
                candidates.append((sx_port, tx_port, [(ax, ay), (mid, ay), (mid, by), (bx, by)]))
    ax, ay = x + sy_port[0] * w, y + sy_port[1] * h
    bx, by = u + ty_port[0] * p, v + ty_port[1] * q
    if (by - ay) * (ty - sy) > 0:
        bases = [(ay + by) / 2, *[value for cx, cy, cw, ch in others for value in (cy - 15, cy + ch + 15)]]
        for mid in dict.fromkeys(bases):
            if min(ay, by) <= mid <= max(ay, by):
                candidates.append((sy_port, ty_port, [(ax, ay), (ax, mid), (bx, mid), (bx, by)]))
    if candidates:
        def order(candidate):
            pairs = list(zip(candidate[2], candidate[2][1:]))
            return (sum(intersects(a, b, box) for a, b in pairs for box in others),
                    sum(math.dist(a, b) for a, b in pairs))
        first, last, points = min(candidates, key=order)
        internal = [point for index, point in enumerate(points[1:-1], 1)
                    if point != points[index - 1] and point != points[index + 1]]
        edge.update(from_port=first, to_port=last, via=[list(point) for point in internal])


def layout(source):
    spec = copy.deepcopy(source)
    nodes = spec["nodes"]
    index = {node["id"]: node for node in nodes}
    for edge in spec.get("edges", []):
        for end in ("from", "to"):
            component = index[edge[end]]
            name = edge.get(end + "_interface")
            if name is not None:
                if name not in component.get("ports", {}):
                    raise ValueError(f"{edge['id']}: unknown interface {component['id']}.{name}")
                edge[end + "_port"] = component["ports"][name]
    lanes = spec.pop("lanes", None)
    if not lanes:
        return spec
    if any("step" not in node for node in nodes):
        predecessors = {node["id"]: set() for node in nodes}
        for edge in spec.get("edges", []):
            if edge.get("kind") == "dependency":
                predecessors[edge["to"]].add(edge["from"])
        try:
            order = list(TopologicalSorter(predecessors).static_order())
        except CycleError as error:
            raise ValueError(f"cyclic prerequisites {error.args[1]}; identify the documented return or loop separately") from error
        for name in order:
            earliest = max((index[key]["step"] + 1 for key in predecessors[name]), default=0)
            rank = index[name].setdefault("step", earliest)
            if rank < earliest:
                raise ValueError(f"step for {name} precedes its source-defined prerequisite")
    end = max(node["step"] for node in nodes)
    columns = end + 1
    counts = Counter((node["lane"], node["step"]) for node in nodes)
    known = {lane["id"] for lane in lanes}
    if any(lane not in known or step < 0 for lane, step in counts):
        raise ValueError("each node needs a declared lane and a non-negative process step")
    width = max(950, 78 + columns * 230)
    step_width = (width - 74) / columns
    y, panels = 142, []
    for lane in lanes:
        occupancy = max((counts[(lane["id"], step)] for step in range(columns)), default=0)
        height = 57 + 107 * max(1, occupancy)
        panels.append({"id": "lane-" + lane["id"], "label": lane["label"], "box": [36, y, width - 72, height],
                       "sources": lane.get("sources", []), "fill": lane.get("fill", "#F5F8FC")})
        offsets = Counter()
        for node in nodes:
            if node["lane"] != lane["id"]:
                continue
            column = node["step"]
            row = offsets[column]
            offsets[column] += 1
            node.setdefault("compartment", lane["label"])
            node["box"] = [62 + step_width * column, y + 47 + row * 105, step_width - 52, 68]
        y += height + 16
    spec["canvas"] = [width, y + 108]
    spec["panels"] = [*panels, *spec.get("panels", [])]
    spec.setdefault("width_mm", 200 if columns <= 4 else 260)
    spec.setdefault("legend_origin", [42, y + 10])
    boxes = {node["id"]: node["box"] for node in nodes}
    for edge in spec.get("edges", []):
        route(edge, boxes)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = layout(json.loads(args.plan.read_text(encoding="utf-8-sig")))
    for inset in result.get("insets", []):
        inset["path"] = str((args.plan.parent / inset["path"]).resolve())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
