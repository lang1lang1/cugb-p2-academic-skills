#!/usr/bin/env python3
"""Apply targeted SVG text/style changes to stable IDs and optionally export the new SVG."""
import argparse
import json
import shutil
import subprocess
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


def render(source, out, dpi):
    inkscape = shutil.which("inkscape")
    rsvg = shutil.which("rsvg-convert")
    if inkscape:
        for suffix in ("pdf", "png"):
            target = out / ("figure." + suffix)
            subprocess.run([inkscape, str(source), "--export-area-page", f"--export-dpi={dpi}",
                            f"--export-filename={target}"], check=True)
    elif rsvg:
        for suffix in ("pdf", "png"):
            density = ["-z", str(dpi / 96)] if suffix == "png" else []
            subprocess.run([rsvg, "-f", suffix, *density, "-o", str(out / ("figure." + suffix)), str(source)], check=True)
    else:
        try:
            import cairosvg
        except ImportError as error:
            raise RuntimeError("no SVG renderer found; render the saved SVG with the case tool") from error
        cairosvg.svg2pdf(url=str(source), write_to=str(out / "figure.pdf"))
        cairosvg.svg2png(url=str(source), write_to=str(out / "figure.png"), scale=dpi / 96)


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
        element = by_id[change["id"]]
        for field, after in change["set"].items():
            if field == "text":
                text = text_leaf(element, change.get("before_text"))
                before, text.text = text.text, after
            elif field in {"style", "fill", "stroke", "stroke-width", "stroke-dasharray", "font-size", "class"}:
                before = element.get(field)
                element.set(field, after)
            else:
                raise ValueError("select a supported text or style attribute: " + field)
            applied.append({"id": change["id"], "field": field, "before": before, "after": after})
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "figure.svg"
    tree.write(target, encoding="utf-8", xml_declaration=True)
    (args.out / "changes.json").write_text(json.dumps(applied, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.render:
        render(target.resolve(), args.out.resolve(), args.dpi)


if __name__ == "__main__":
    main()
