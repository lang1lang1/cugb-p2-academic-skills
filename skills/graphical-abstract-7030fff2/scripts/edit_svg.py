#!/usr/bin/env python3
"""Inspect and edit the actual SVG, and export directly from the saved drawing."""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

STYLES = {"fill", "stroke", "stroke-width", "stroke-dasharray", "font-size", "font-family", "font-weight", "opacity"}
DRAWING = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse", "text", "tspan", "use"}


def tag(node):
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else "#comment"


def read_svg(path):
    for _, (prefix, uri) in ET.iterparse(path, events=("start-ns",)):
        if not re.fullmatch(r"ns\d+", prefix):
            ET.register_namespace(prefix, uri)
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.parse(path, parser=parser)


def inventory(root):
    return [{"id": n.get("id"), "tag": tag(n), "text": "".join(n.itertext()).strip()[:120],
             "children": [tag(c) for c in n if tag(c) in DRAWING]}
            for n in root.iter() if n.get("id") or tag(n) == "text"]


def text_leaf(element, old):
    found = [n for n in element.iter() if tag(n) in {"text", "tspan"} and n.text
             and (n.text == old if old is not None else not len(n))]
    if len(found) != 1:
        raise ValueError("provide a unique before_text within the selected object")
    return found[0]


def styles(node):
    return dict((k.strip(), v.strip()) for declaration in node.get("style", "").split(";") if ":" in declaration
                for k, v in [declaration.split(":", 1)])


def edit(root, edits):
    by_id = {n.get("id"): n for n in root.iter() if n.get("id")}
    numbers = {node: i for i, node in enumerate(root.iter())}
    changed, records = set(), []
    for change in edits:
        key = change.get("id")
        base = by_id[key] if key else text_leaf(root, change["before_text"])
        nodes = [base]
        if "descendants" in change:
            nodes = [n for n in base.iter() if tag(n) == change["descendants"]]
            if not nodes:
                raise ValueError(f"no matching descendants of {key}")
        for node in nodes:
            for field, after in change["set"].items():
                target = node
                if field == "text":
                    target = text_leaf(node, change.get("before_text"))
                    before, target.text = target.text, after
                elif field in STYLES:
                    props = styles(node)
                    before = props.get(field, node.get(field))
                    if "from" in change and before != change["from"]:
                        continue
                    if tag(node) == "g" and any(field in styles(n) or field in n.attrib for n in list(node.iter())[1:]):
                        raise ValueError(f"{key} has explicit child {field} values; select the actual child or specify descendants")
                    # Inline declarations take precedence over presentation attributes and ordinary CSS rules.
                    props[field] = str(after)
                    node.set("style", "; ".join(f"{k}: {v}" for k, v in props.items()))
                elif field in {"style", "class"}:
                    before = node.get(field)
                    node.set(field, after)
                else:
                    raise ValueError(f"unsupported SVG edit: {field}")
                if before != after:
                    changed.add(numbers[target])
                    records.append({"id": key, "element_index": numbers[target], "tag": tag(target),
                                    "field": field, "before": before, "after": after})
    if edits and not records:
        raise ValueError("patch changed no object; check original values and selector")
    return changed, records


def compare(before, after, targeted):
    left, right = list(before.iter()), list(after.iter())
    geometry = {"d", "points", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
                "width", "height", "viewBox", "transform", "marker-start", "marker-end"}
    if len(left) != len(right):
        raise ValueError("unexpected object count after edit")
    actual = []
    for i, (a, b) in enumerate(zip(left, right)):
        if (tag(a), len(a), a.get("id"), a.tail) != (tag(b), len(b), b.get("id"), b.tail):
            raise ValueError(f"SVG group structure or identity changed at element {i}")
        if any(a.get(k) != b.get(k) for k in geometry):
            raise ValueError(f"unexpected geometry change at element {i}")
        if a.attrib != b.attrib or a.text != b.text:
            actual.append(i)
    if set(actual) - targeted:
        raise ValueError("objects outside the requested edit changed")
    return {"source_elements": len(left), "same_hierarchy_and_ids": True, "same_geometry": True,
            "changed_element_indices": actual, "off_target_elements": []}


def browser_render(source, out, dpi, browser):
    root = read_svg(source).getroot()
    view = root.get("viewBox", "").replace(",", " ").split()
    dims = []
    for i, name in enumerate(("width", "height")):
        value = root.get(name, "")
        match = re.fullmatch(r"(\d+(?:\.\d+)?)(px|pt|pc|in|cm|mm|Q)?", value)
        if match:
            dims.append(match[1] + (match[2] or "px"))
        elif len(view) == 4:
            dims.append(f"{float(view[i + 2])}px")
        else:
            raise ValueError("a physical SVG page dimension or viewBox is required")
    width, height = dims
    css = f"@page{{size:{width} {height};margin:0}}body,html{{margin:0;padding:0}}svg{{display:block;width:{width};height:{height}}}"
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    markup = ET.tostring(root, encoding="unicode")
    with tempfile.TemporaryDirectory(prefix="svg-export-") as temp:
        page = Path(temp) / "figure.html"
        base = html.escape(source.parent.as_uri() + "/", quote=True)
        page.write_text(f'<!doctype html><meta charset="utf-8"><base href="{base}"><style>{css}</style>{markup}', encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--disable-extensions", "--no-first-run",
                        "--no-pdf-header-footer", f"--user-data-dir={Path(temp) / 'profile'}",
                        f"--print-to-pdf={out / 'figure.pdf'}", page.as_uri()], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-singlefile", str(out / "figure.pdf"), str(out / "figure")], check=True)


def render(source, out, dpi):
    if inkscape := shutil.which("inkscape"):
        for suffix in ("pdf", "png"):
            subprocess.run([inkscape, str(source), "--export-area-page", f"--export-dpi={dpi}",
                            f"--export-filename={out / ('figure.' + suffix)}"], check=True)
        return "Inkscape"
    if rsvg := shutil.which("rsvg-convert"):
        for suffix in ("pdf", "png"):
            density = ["-z", str(dpi / 96)] if suffix == "png" else []
            subprocess.run([rsvg, "-f", suffix, *density, "-o", str(out / ("figure." + suffix)), str(source)], check=True)
        return "librsvg"
    try:
        import cairosvg
    except (ImportError, OSError):
        options = ["chromium", "chromium-browser", "google-chrome", "chrome", "msedge"]
        options.extend(str(Path(os.environ.get(env, "")) / name) for env, name in (
            ("ProgramFiles", "Google/Chrome/Application/chrome.exe"), ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe")))
        browser = next((path for tool in options if (path := shutil.which(tool))), None)
        if not browser or not shutil.which("pdftoppm"):
            raise RuntimeError("SVG export requires Inkscape, librsvg, CairoSVG, or Chromium with pdftoppm")
        browser_render(source, out, dpi, browser)
        return "Chromium / Poppler"
    cairosvg.svg2pdf(url=str(source), write_to=str(out / "figure.pdf"))
    cairosvg.svg2png(url=str(source), write_to=str(out / "figure.png"), scale=dpi / 96)
    return "CairoSVG"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("patch", type=Path, nargs="?")
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args()
    tree = read_svg(args.source)
    if args.inspect:
        print(json.dumps(inventory(tree.getroot()), indent=2))
        return
    if not args.patch or not args.out:
        parser.error("provide patch.json and --out, or use --inspect")
    edits = json.loads(args.patch.read_text(encoding="utf-8-sig"))
    target = args.out / "figure.svg"
    if target.resolve() == args.source.resolve():
        parser.error("choose an output directory separate from the original SVG")
    args.out.mkdir(parents=True, exist_ok=True)
    changed, records = edit(tree.getroot(), edits)
    tree.write(target, encoding="utf-8", xml_declaration=True)
    audit = compare(read_svg(args.source).getroot(), read_svg(target).getroot(), changed)
    for name, payload in (("changes.json", records), ("svg-audit.json", audit)):
        (args.out / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.render:
        print(render(target.resolve(), args.out.resolve(), args.dpi))


if __name__ == "__main__":
    main()
