"""Compile an evidence-bound pathway plan and preserve a requested edit in native form."""
import argparse
import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from case_result import finish
from figure import apply_changes, draw_figure, matplotlib, plt, read, save
from layout_diagram import layout
from source_panel import source_panel


def resolve_sources(spec, input_dir):
    """Resolve optional JSON pointers against actual material or workorder files."""
    for key, entry in spec["evidence"].items():
        if not entry.get("material") or not (entry.get("locator") or entry.get("pointer")):
            raise ValueError(f"{key} needs material and a page, figure, section or JSON pointer")
        if "pointer" in entry:
            path = input_dir / entry["material"]
            value = read(path)
            pointer = entry["pointer"]
            if not (pointer == "" or pointer.startswith("/")):
                raise ValueError(f"{key} needs an RFC 6901 pointer")
            for token in pointer[1:].split("/") if pointer else []:
                token = token.replace("~1", "/").replace("~0", "~")
                value = value[int(token)] if isinstance(value, list) else value[token]
            entry["source_value"] = value


def add_evidence(svg, spec, mapping):
    # Store source anchors with the editable objects so they travel with the standalone SVG.
    for _, pair in ET.iterparse(svg, events=("start-ns",)):
        prefix, uri = pair
        if not (prefix.startswith("ns") and prefix[2:].isdigit()):
            ET.register_namespace(prefix, uri)
    tree = ET.parse(svg)
    elements = {e.get("id"): e for e in tree.iter() if e.get("id")}
    for row in mapping:
        el = elements[row["id"]]
        el.set("data-source-ids", " ".join(row["sources"]))
        details = ET.Element("{http://www.w3.org/2000/svg}desc")
        details.text = json.dumps({"element": row, "evidence": {k: spec["evidence"][k] for k in row["sources"]}},
                                  ensure_ascii=False)
        el.insert(0, details)
    tree.write(svg, encoding="utf-8", xml_declaration=True)


def render(spec, origin, svg, dpi, previews, missing=()):
    matplotlib.rcParams["svg.hashsalt"] = "source-linked-pathway"
    drawing, mapped = draw_figure({**spec, "insets": [i for i in spec.get("insets", []) if i["id"] not in missing]}, origin)
    try:
        for ext in (["svg", "png", "pdf"] if previews else ["svg"]):
            metadata = {"Date": None} if ext == "svg" else None
            drawing.savefig(svg.with_suffix("." + ext), dpi=dpi, facecolor="white", metadata=metadata)
    finally:
        plt.close(drawing)
    add_evidence(svg, spec, mapped["element_evidence"])
    return mapped


def run(args):
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    spec = read(args.plan)
    resolve_sources(spec, args.case.parent)
    spec = layout(spec)
    spec.setdefault("legend", "auto")
    missing = {}
    for idx, item in enumerate(spec.get("insets", []), 1):
        item["visual_source"] = item["sources"][0]
        try:
            asset = output / "assets"
            asset.mkdir(exist_ok=True)
            if "path" in item:
                src = (args.plan.parent / item["path"]).resolve()
                if not src.is_file():
                    raise FileNotFoundError(f"missing crop: {item['path']}")
                dst = asset / f"panel-{idx}{src.suffix.lower()}"
                if src != dst.resolve():
                    shutil.copyfile(src, dst)
            else:
                src = args.case.parent / spec["evidence"][item["visual_source"]]["material"]
                if "xyxy" not in item.get("crop", {}):
                    raise ValueError("supply a source rectangle (crop.xyxy) or an existing crop (path)")
                dst = asset / f"panel-{idx}.png"
                source_panel(src, **item["crop"]).save(dst)
            item["path"] = dst.relative_to(output).as_posix()
        except (OSError, ValueError) as error:
            missing[item["id"]] = str(error)
    source = output / f"{args.stem}.svg"
    records = []
    if args.edit:
        patch = read(args.edit)
        render(spec, output, output / "before.svg", args.dpi, False, missing)
        save(output / "before-source.json", spec)
        spec, records = apply_changes(spec, patch)
        for change in records:
            change["reason"] = patch.get("reason", "")
    mapped = render(spec, output, source, args.dpi, True, missing)
    save(output / "figure-source.json", spec)
    save(output / "changes.json", records)
    save(output / "evidence-map.json", {"evidence": spec["evidence"], "findings": spec.get("findings", []),
                                         "unavailable_insets": missing, **mapped})
    return finish(SimpleNamespace(case=args.case, out=output, fields=args.fields, source=source.name,
                                  export=[source.with_suffix(ext).name for ext in (".pdf", ".png")],
                                  evidence="evidence-map.json", audit=[], record=["changes.json"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--case", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--edit", type=Path)
    cli.add_argument("--fields", type=Path)
    cli.add_argument("--dpi", type=int, default=300)
    cli.add_argument("--stem", default="figure")
    raise SystemExit(run(cli.parse_args()))
