#!/usr/bin/env python3
"""Lay out a source-linked storyboard as a single editable graphical abstract."""
import argparse
from pathlib import Path

from figure import read, save


COLORS = (("#F0F5FA", "#316394"), ("#EDF6F4", "#27766D"), ("#F7F3EA", "#916517"))


def storyboard(brief, origin):
    cards = brief["panels"]
    if not 2 <= len(cards) <= 4:
        raise ValueError("use two to four panels in reading order")
    width, height = 1320, 700 if any(card.get("inset") for card in cards) else 620
    margin, gutter = 44, 26
    panel_width = (width - 2 * margin - (len(cards) - 1) * gutter) / len(cards)
    spec = {"canvas": [width, height], "width_mm": brief.get("width_mm", 180), "title": brief["title"],
            "subtitle": brief.get("subtitle", ""), "caption": brief.get("caption", ""),
            "evidence": brief["evidence"], "panels": [], "nodes": [], "insets": [], "edges": brief.get("edges", [])}
    for index, card in enumerate(cards):
        x = margin + index * (panel_width + gutter)
        fill, color = COLORS[index % len(COLORS)]
        spec["panels"].append({"id": card["id"], "label": card["heading"], "sources": card["sources"],
                               "box": [x, 126, panel_width, height - 208], "fill": fill})
        items = card.get("items", [])
        inset = card.get("inset")
        metric = card.get("metric")
        if not items and not inset and not metric:
            raise ValueError("empty scientific panel: " + card["id"])
        start = 191
        if metric:
            for key in ("value", "condition", "comparator"):
                if not metric.get(key):
                    raise ValueError(f"metric {metric['id']} needs its reported {key}")
            spec["nodes"].append({"id": metric["id"], "label": metric["value"], "sources": metric["sources"],
                                  "box": [x + 22, start, panel_width - 44, 72], "color": color,
                                  "fill": "#FFFFFF", "fontsize": 21, "weight": "bold", "claim_type": "observed"})
            spec["nodes"].append({"id": metric["id"] + "-scope", "label": f"{metric['comparator']}\n{metric['condition']}",
                                  "sources": metric["sources"], "box": [x + 22, start + 83, panel_width - 44, 101],
                                  "color": color, "fill": "#FFFFFF", "fontsize": 11, "claim_type": "observed"})
            start += 200
        inset_top = max(431, start + (82 if items else 0)) if items or metric else 191
        available = (inset_top - 12 if inset else height - 110) - start
        step = min(available / max(1, len(items)), 113)
        for row, item in enumerate(items):
            headline = item.get("emphasis", False)
            spec["nodes"].append({"id": item["id"], "label": item["label"], "sources": item["sources"],
                                  "box": [x + 22, start + row * step, panel_width - 44, step - 20],
                                  "fill": "#FFFFFF", "color": color,
                                  "fontsize": item.get("fontsize", 14 if headline else 11),
                                  "weight": "bold" if headline else "normal"})
        if inset:
            visual = dict(inset, box=[x + 24, inset_top, panel_width - 48, 596 - inset_top])
            visual["path"] = str((origin / inset["path"]).resolve())
            spec["insets"].append(visual)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save(args.out, storyboard(read(args.brief), args.brief.parent))


if __name__ == "__main__":
    main()
