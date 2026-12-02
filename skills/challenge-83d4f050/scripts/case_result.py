#!/usr/bin/env python3
"""Read a public case interface and assemble a result from real, opened deliverables."""
import argparse
import json
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from check_result import check, read, references


def inspect(root):
    order_paths = ("material.json", "artifacts/figure-workorder.json", "artifacts/slide-workorder.json")
    return {"case": read(root / "case.json"),
            "workorders": {name: read(root / name) for name in order_paths if (root / name).is_file()},
            "files": [{"path": file.relative_to(root).as_posix(), "bytes": file.stat().st_size}
                      for file in sorted(root.rglob("*")) if file.is_file()]}


def xml_counts(root):
    return Counter(element.tag.rsplit("}", 1)[-1] for element in root.iter())


def open_asset(path):
    fmt = path.suffix.lower()
    with path.open("rb") as stream:
        sig = stream.read(24)
    if fmt == ".png":
        if not sig.startswith(b"\x89PNG\r\n\x1a\n") or sig[12:16] != b"IHDR":
            raise ValueError("invalid PNG header")
        width, height = struct.unpack(">II", sig[16:24])
        return {"width_px": width, "height_px": height}
    if fmt == ".pdf":
        if not sig.startswith(b"%PDF-"):
            raise ValueError("invalid PDF header")
        return {"pdf_header": sig.splitlines()[0].decode("ascii")}
    if fmt == ".svg":
        root = ET.parse(path).getroot()
        if root.tag.rsplit("}", 1)[-1] != "svg":
            raise ValueError("SVG root missing")
        objects = xml_counts(root)
        return {"viewBox": root.get("viewBox"), "text_elements": objects["text"], "image_elements": objects["image"],
                "vector_elements": sum(objects[name] for name in ("path", "rect", "line", "ellipse", "circle", "polygon", "polyline"))}
    if fmt == ".pptx":
        with zipfile.ZipFile(path) as archive:
            slides = [name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
            counts = Counter()
            for name in slides:
                counts.update(xml_counts(ET.fromstring(archive.read(name))))
            return {"slides": len(slides), "native_text_shapes": counts["txBody"], "native_tables": counts["tbl"],
                    "native_charts": counts["chart"], "pictures": counts["pic"],
                    "notes_parts": sum(name.startswith("ppt/notesSlides/notesSlide") and name.endswith(".xml")
                                       for name in archive.namelist())}
    if fmt == ".json":
        read(path)
    return {"bytes": path.stat().st_size}


def load_relative(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
        raise ValueError(f"output file missing or empty: {name}")
    return path


def observation_coverage(ledger, svg):
    requirements = [(key, condition) for key, source in ledger.get("evidence", {}).items()
                    for condition in source.get("show_conditions", [])]
    if not requirements:
        return []
    elements = {e.get("id"): e for e in ET.parse(svg).iter() if e.get("id")} if svg else {}
    covered = {pair: [] for pair in requirements}
    for row in ledger.get("element_evidence", []):
        element = elements.get(row["id"])
        if element is None:
            continue
        for mark in element.iter():
            tag = mark.tag.rsplit("}", 1)[-1]
            if tag == "image":
                href = mark.get("href") or mark.get("{http://www.w3.org/1999/xlink}href", "")
                if href.startswith("data:image/") or (href and (svg.parent / href).is_file()):
                    break
            if row.get("data_rows") and tag in {"path", "use", "circle", "rect", "line", "polyline", "polygon"}:
                break
        else:
            continue
        for condition in row.get("conditions", []):
            pair = (row.get("visual_source"), condition)
            if pair in covered:
                covered[pair].append(row["id"])
    return [{"source": key, "condition": condition, "elements": ids} for (key, condition), ids in covered.items()]


def finish(args):
    case = read(args.case)
    output = args.out.resolve()
    payload = read(args.fields) if args.fields else {}
    exports = payload.get("export_artifact", {Path(name).name: name for name in args.export})
    source = payload.get("editable_source", args.source)
    evidence = args.evidence or next((name for name in ("evidence-map.json", "page-evidence.json")
                                     if (output / name).is_file()), None)
    ledger = read(load_relative(output, evidence)) if evidence else payload.get("content_map")
    source_map = payload.get("content_map")
    if source_map is None:
        source_map = ledger
    exceptions = list(payload.get("exceptions") or [])
    issues = []
    measurements = {}
    names = list(dict.fromkeys([*references(source), *references(exports)]))
    for name in names:
        try:
            measurements[name] = open_asset(load_relative(output, name))
        except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile) as error:
            issues.append({"artifact": name, "issue": str(error)})
    if not source_map:
        issues.append({"issue": "source evidence is missing"})
    if not any(name in measurements for name in references(source)):
        issues.append({"issue": "editable source could not be opened"})
    if not any(name in measurements for name in references(exports)):
        issues.append({"issue": "no export could be opened"})
    audit = {"opened_artifacts": measurements}
    observation_issues = []
    if isinstance(ledger, dict) and isinstance(ledger.get("evidence"), dict):
        svg = next((output / name for name in references(source)
                    if name in measurements and name.lower().endswith(".svg")), None)
        coverage = observation_coverage(ledger, svg)
        if coverage:
            audit["observation_coverage"] = coverage
            observation_issues.extend({**row, "issue": "no matching observation graphic in final SVG"}
                                      for row in coverage if not row["elements"])
        observation_issues.extend({"element": key, "issue": message} for key, message in ledger.get("unavailable_insets", {}).items())
        issues.extend(observation_issues)
    for name in args.audit:
        audit[name] = read(load_relative(output, name))
    if "compliance_checks" in payload:
        audit["observations"] = payload["compliance_checks"]
    result = {**payload, "case_id": case["case_id"], "output_contract": case["output_contract"],
              "editable_source": source, "export_artifact": exports, "content_map": source_map,
              "compliance_checks": audit, "exceptions": [*exceptions, *issues]}
    result.setdefault("status", "partial" if issues else "complete")
    if issues and result["status"] == "complete":
        result["status"] = "partial"
    for name in args.record:
        result[Path(name).stem.replace("-", "_")] = read(load_relative(output, name))
    if isinstance(source_map, dict):
        result.setdefault("sources", source_map.get("evidence", source_map.get("pages", source_map)))
    elif source_map:
        result.setdefault("sources", source_map)
    result.setdefault("uncertainty", [*exceptions, *observation_issues])
    result.setdefault("changes", [])
    destination = output / "result.json"
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = check(case, result, output)
    result["compliance_checks"]["output_contract"] = report
    if report["issues"]:
        result["exceptions"].extend({"issue": item} for item in report["issues"])
        if result["status"] == "complete":
            result["status"] = "partial"
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"case": result["case_id"], "status": result["status"], "checked_files": list(measurements),
                      "contract_issues": report["issues"]}, ensure_ascii=False))
    return int(bool(issues or report["issues"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    view = sub.add_parser("inspect")
    view.add_argument("input", type=Path)
    write = sub.add_parser("finish")
    write.add_argument("--case", required=True, type=Path)
    write.add_argument("--out", required=True, type=Path)
    write.add_argument("--source")
    write.add_argument("--export", nargs="+", default=[])
    write.add_argument("--evidence")
    write.add_argument("--audit", nargs="*", default=[])
    write.add_argument("--record", nargs="*", default=[])
    write.add_argument("--fields", type=Path)
    args = parser.parse_args()
    if args.command == "inspect":
        print(json.dumps(inspect(args.input), ensure_ascii=False, indent=2))
        return 0
    return finish(args)


if __name__ == "__main__":
    raise SystemExit(main())
