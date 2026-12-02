#!/usr/bin/env python3
"""Read a public case interface and assemble a result from real, opened deliverables."""
import argparse
import json
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from check_result import check, read, references


def inspect(root):
    order_paths = sorted({p.relative_to(root).as_posix() for p in root.rglob("*workorder*.json")} | {"material.json"})
    return {"case": read(root / "case.json"),
            "task": (root / "task.md").read_text(encoding="utf-8-sig") if (root / "task.md").is_file() else None,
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
        info = {"width_px": width, "height_px": height}
        try:
            from PIL import Image
        except ImportError:
            return info
        with Image.open(path) as img:
            img.load()
            info.update(color_mode=img.mode, dpi=img.info.get("dpi"))
        return info
    if fmt == ".pdf":
        if not sig.startswith(b"%PDF-"):
            raise ValueError("invalid PDF header")
        info = {"pdf_header": sig.splitlines()[0].decode("ascii")}
        if shutil.which("pdfinfo"):
            process = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, errors="replace")
            if process.returncode:
                raise ValueError("pdfinfo could not read PDF pages")
            info.update({key.strip().lower().replace(" ", "_"): value.strip()
                         for line in process.stdout.splitlines() for key, sep, value in [line.partition(":")]
                         if sep and key in {"Pages", "Page size", "PDF version"}})
        if shutil.which("pdffonts"):
            rows = subprocess.run(["pdffonts",str(path)], capture_output=True, text=True, errors="replace")
            if rows.returncode == 0:
                info["pdffonts"] = rows.stdout.splitlines()
        return info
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


def finish(args):
    case = read(args.case)
    output = args.out.resolve()
    payload = read(args.fields) if args.fields else {}
    exports = payload.get("export_artifact", {Path(name).name: name for name in args.export})
    source = payload.get("editable_source", args.source)
    evidence = args.evidence or next((name for name in ("evidence-map.json", "page-evidence.json")
                                     if (output / name).is_file()), None)
    source_map = payload.get("content_map")
    if source_map is None and evidence:
        source_map = read(load_relative(output, evidence))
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
    for name in args.audit:
        audit[name] = read(load_relative(output, name))
        for issue in audit[name].get("issues", []):
            issues.append({"artifact": name, "issue": issue})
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
        result.setdefault("sources", source_map.get("evidence") or source_map.get("pages") or source_map.get("source_csv") or source_map)
    elif source_map:
        result.setdefault("sources", source_map)
    result.setdefault("uncertainty", exceptions + issues)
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
