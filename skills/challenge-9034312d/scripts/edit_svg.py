#!/usr/bin/env python3
"""Apply targeted SVG text/style changes to stable IDs and optionally export the new SVG."""
import argparse
import json
import shutil
import re
from svg_preview import render
import xml.etree.ElementTree as ET
from pathlib import Path


def text_leaf(element, old):
    candidates = [node for node in element.iter()
                  if isinstance(node.tag, str) and node.tag.rsplit("}", 1)[-1] in {"text", "tspan"}
                  and node.text is not None and not any(isinstance(child.tag, str) for child in node)
                  and (old is None or node.text == old)]
    if len(candidates) != 1:
        raise ValueError("select one editable text or tspan, or provide its previous text")
    return candidates[0]


def set_presentation(element, key, value, old=None):
    """Edit inline declarations that override a group-level presentation attribute."""
    pattern = re.compile(r"(^|;)(\s*" + re.escape(key) + r"\s*:\s*)([^;]+)")
    touched = []
    for node in element.iter():
        inline = node.get("style", "")
        match = pattern.search(inline)
        before = match[3].strip() if match else node.get(key)
        if node is not element and (before is None or before == "none"):
            continue
        if old is not None and before != old:
            continue
        if match:
            node.set("style", inline[:match.start(3)] + value + inline[match.end(3):])
        else:
            node.set(key, value)
        touched.append({"element": node.get("id", node.tag.rsplit("}", 1)[-1]), "before": before, "after": value})
    if not touched:
        raise ValueError(f"No matching {key} inside target element")
    return touched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    for _, (prefix, uri) in ET.iterparse(args.source, events=("start-ns",)):
        if not (prefix.startswith("ns") and prefix[2:].isdigit()):
            ET.register_namespace(prefix, uri)
    tree = ET.parse(args.source, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    by_id = {e.get("id"): e for e in tree.iter() if e.get("id") is not None}
    edits = json.loads(args.patch.read_text(encoding="utf-8-sig"))
    applied = []
    for change in edits:
        if "id" in change:
            element = by_id[change["id"]]
        else:
            if set(change["set"]) != {"text"} or not change.get("before_text"):
                raise ValueError("supply a stable ID or a unique previous text for a label edit")
            element = text_leaf(tree.getroot(), change["before_text"])
        identifier = change.get("id", change.get("before_text"))
        for field, after in change["set"].items():
            if field == "text":
                text = text_leaf(element, change.get("before_text"))
                before, text.text = text.text, after
            elif field in {"fill", "stroke", "stroke-width", "stroke-dasharray", "font-size"}:
                differences = set_presentation(element, field, str(after), change.get("before_value"))
                applied.append({"id": identifier, "field": field, "objects": differences})
                continue
            elif field in {"style", "class"}:
                before = element.get(field)
                element.set(field, after)
            else:
                raise ValueError("select a supported text or style attribute: " + field)
            applied.append({"id": identifier, "field": field, "before": before, "after": after})
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "figure.svg"
    if args.source.resolve() == target.resolve():
        raise ValueError("use a separate output directory to preserve the original")
    before = args.out / "before.svg"
    if args.source.resolve() != before.resolve():
        shutil.copyfile(args.source, before)
    tree.write(target, encoding="utf-8", xml_declaration=True)
    (args.out / "changes.json").write_text(json.dumps(applied, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.render:
        render(target.resolve(), args.out.resolve(), args.dpi)


if __name__ == "__main__":
    main()
