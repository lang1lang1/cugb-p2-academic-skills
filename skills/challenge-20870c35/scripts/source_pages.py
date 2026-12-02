#!/usr/bin/env python3
"""Read physical PDF pages and check specified evidence anchors on those same pages."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata


def pdf_pages(path):
    tool = shutil.which("pdftotext")
    if tool:
        raw = subprocess.run([tool, "-raw", "-enc", "UTF-8", str(path), "-"], capture_output=True, check=True)
        pages = raw.stdout.decode("utf-8-sig").replace("\r", "").split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        return pages
    from pypdf import PdfReader
    return [page.extract_text() or "" for page in PdfReader(path).pages]


def normalize(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)", "", text)
    return " ".join(text.casefold().split())


def verify(plan, root):
    materials, records, issues = {}, [], []
    for key, item in plan["evidence"].items():
        path = root / item["material"]
        record = {"id": key, "material": item["material"], "locator": item["locator"]}
        records.append(record)
        if not path.is_file():
            issues.append({"id": key, "issue": f"missing material: {path.name}"})
            continue
        if path.suffix.lower() in {".txt", ".md", ".tsv", ".csv"} and "lines" in item:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            first, last = item["lines"]
            if not 1 <= first <= last <= len(lines):
                issues.append({"id": key, "issue": "line range outside source", "lines": [first, last]})
                continue
            record["lines"] = [first, last]
            extracted = normalize("\n".join(lines[first-1:last]))
        elif path.suffix.lower() == ".pdf":
            if path not in materials:
                materials[path] = [normalize(s) for s in pdf_pages(path)]
            number = item["page"]
            record["pdf_page"] = number
            if not 1 <= number <= len(materials[path]):
                issues.append({"id": key, "issue": "PDF page out of range", "page": number})
                continue
            extracted = materials[path][number-1]
        else:
            record["verification"] = "inspect the cited source location"
            continue
        anchors = item.get("anchors", [])
        record["anchors"] = [{"text": text, "found": bool(normalize(text)) and normalize(text) in extracted}
                             for text in anchors]
        if not anchors:
            record["verification"] = "inspect the cited figure, formula, or scanned page visually"
        for anchor in record["anchors"]:
            if not anchor["found"]:
                issues.append({"id": key, "locator": item["locator"], "issue": "text absent at cited location", "anchor": anchor["text"]})
    return {"evidence": records, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    view = commands.add_parser("read")
    view.add_argument("pdf", type=Path)
    view.add_argument("--pages", type=int, nargs="+", help="Physical PDF page numbers, starting at one")
    view.add_argument("--out", type=Path)
    audit = commands.add_parser("verify")
    audit.add_argument("plan", type=Path)
    audit.add_argument("--input", required=True, type=Path, help="Directory containing the original materials")
    audit.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.action == "read":
        pages = pdf_pages(args.pdf)
        requested = args.pages or range(1, len(pages) + 1)
        if any(not 1 <= n <= len(pages) for n in requested):
            parser.error(f"PDF contains {len(pages)} pages")
        rendered = "\n".join(f"\n=== PDF p. {i} ===\n{pages[i-1].strip()}\n" for i in requested)
        status = 0
    else:
        report = verify(json.loads(args.plan.read_text(encoding="utf-8-sig")), args.input)
        rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        status = int(bool(report["issues"]))
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
