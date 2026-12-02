#!/usr/bin/env python3
"""Measure an actual PPTX and compare scoped edits to its source deck."""
import argparse
import json
import re
import shutil
import subprocess
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image
from pptx import Presentation

from deck import box, notes_text, read, save


DURATION = re.compile(r"^Duration:\s*([\d.]+)\s+seconds\b", re.I)
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")


def shape_map(slide):
    return {shape.shape_id: shape.element.xml for shape in slide.shapes}


def parts(path, prefixes):
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in package.namelist() if name.startswith(prefixes)}


def compare(before, after):
    first, second = Presentation(before), Presentation(after)
    changed = []
    notes = []
    for number, (old, new) in enumerate(zip(first.slides, second.slides), 1):
        initial, final = shape_map(old), shape_map(new)
        old_notes, new_notes = notes_text(old), notes_text(new)
        ids = sorted(set(initial) | set(final))
        edits = [{"shape": key, "kind": "added" if key not in initial else "removed" if key not in final else "updated"}
                 for key in ids if initial.get(key) != final.get(key)]
        if old_notes != new_notes:
            notes.append(number)
        if edits or old.part.blob != new.part.blob or old_notes != new_notes:
            changed.append({"slide": number, "shapes": edits})
    theme_parts = ("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/")
    same_theme = parts(before, theme_parts) == parts(after, theme_parts)
    return {"source_slide_count": len(first.slides), "target_slide_count": len(second.slides),
            "same_masters_layouts_themes": same_theme, "changed_notes_slides": notes, "changed_slides": changed}


def normal_text(text):
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def audit_pdf(pdf, deck, tool):
    report = {"renderer_text_check": "pdftotext"}
    run = subprocess.run([tool, "-bbox-layout", "-enc", "UTF-8", str(pdf), "-"], capture_output=True)
    if run.returncode:
        report["error"] = run.stderr.decode("utf-8", errors="replace").strip()
        return report
    pages = ET.fromstring(run.stdout).findall(".//{*}page")
    report.update(pdf_pages=len(pages), pages=[])
    for number, (page, slide) in enumerate(zip(pages, deck.slides), 1):
        bounds = float(page.get("width")), float(page.get("height"))
        words = page.findall(".//{*}word")
        possible_clipping = [word.text for word in words
                             if min(float(word.get("xMin")), float(word.get("yMin"))) < -1
                             or float(word.get("xMax")) > bounds[0] + 1 or float(word.get("yMax")) > bounds[1] + 1]
        title = slide.shapes.title
        text = normal_text(title.text if title is not None else "")
        rendered = normal_text(" ".join(word.text or "" for word in words))
        report["pages"].append({"slide": number, "rendered_words": len(words), "possible_clipping": possible_clipping,
                                "native_title_found": text in rendered if len(text) >= 4 else None})
    return report


def audit(args):
    deck = Presentation(args.deck)
    slides, issues = [], []
    plan = read(args.plan) if args.plan else {}
    planned = plan.get("slides", [])
    mapping = args.deck.parent / "page-evidence.json"
    page_map = {p["slide"]: p for p in read(mapping)["pages"]} if args.plan and mapping.is_file() else {}
    if args.plan and len(planned) != len(deck.slides):
        issues.append({"issue": "slide sequence length differs from plan"})
    elapsed = 0
    for number, slide in enumerate(deck.slides, 1):
        note = notes_text(slide)
        backup = note.startswith("Backup / Q&A\n")
        content = note.removeprefix("Backup / Q&A\n")
        match = DURATION.match(content)
        seconds = float(match.group(1)) if match else None
        spoken = DURATION.sub("", content).split("\n\nSources:\n", 1)[0].strip()
        slide_report = {"slide": number, "layout": slide.slide_layout.name, "duration_seconds": seconds,
                        "track": "backup" if backup else "main", "notes_present": bool(spoken),
                        "native_charts": sum(s.has_chart for s in slide.shapes),
                        "native_tables": sum(s.has_table for s in slide.shapes), "text_geometry": []}
        if not backup and seconds is not None:
            slide_report["start_seconds"] = elapsed
            elapsed += seconds
            slide_report["end_seconds"] = elapsed
        if number <= len(planned):
            entry = planned[number - 1]
            title = slide.shapes.title
            if isinstance(entry.get("title"), str) and (title is None or title.text != entry["title"]):
                issues.append({"slide": number, "issue": "native title differs from planned sequence"})
            if seconds != entry.get("duration_seconds") or slide_report["track"] != entry.get("track", "main"):
                issues.append({"slide": number, "issue": "native timing or track differs from plan"})
            fragments = [entry.get("notes", ""), entry.get("transition", "")]
            if (not backup and not spoken) or any(s and s not in spoken for s in fragments):
                issues.append({"slide": number, "issue": "spoken explanation or transition missing from native notes"})
            if plan.get("notes_mode") == "script" and not backup and seconds:
                cjk = len(EAST_ASIAN.findall(spoken))
                words = len(re.findall(r"\b\w+(?:['’.\-]\w+)*\b", EAST_ASIAN.sub(" ", spoken)))
                estimated = 60 * (words / args.words_per_minute + cjk / args.cjk_per_minute)
                slide_report["rehearsal"] = {"words": words, "cjk_characters": cjk,
                                             "estimated_speaking_seconds": round(estimated, 1),
                                             "seconds_left_for_reading_or_pauses": round(seconds - estimated, 1)}
        objects = page_map.get(number, {}).get("objects", [])
        if objects:
            by_id = {shape.shape_id: shape for shape in slide.shapes}
            slide_report["evidence_bound_shapes"] = [obj["shape_id"] for obj in objects]
            for obj in objects:
                shape = by_id.get(obj["shape_id"])
                matched = shape is not None
                if matched and "rows" in obj:
                    matched = shape.has_table and obj["rows"] == [[c.text for c in row.cells] for row in shape.table.rows]
                elif matched and "series" in obj:
                    matched = (shape.has_chart
                               and obj["categories"] == [c.label for c in shape.chart.plots[0].categories]
                               and obj["series"] == [{"name": s.name, "values": list(s.values)} for s in shape.chart.series])
                elif matched and "text" in obj:
                    matched = shape.has_text_frame and obj["text"] == shape.text
                if not matched:
                    issues.append({"slide": number, "shape": obj["shape_id"], "sources": obj["sources"],
                                   "issue": "editable object differs from its page evidence record"})
        for shape in slide.shapes:
            if not shape.has_text_frame or not shape.text.strip():
                continue
            x, y, w, h = shape.left, shape.top, shape.width, shape.height
            if None in (x, y, w, h) or min(w, h) <= 0 or min(x, y) < 0 or x + w > deck.slide_width + 10 or y + h > deck.slide_height + 10:
                item = {"slide": number, "shape": shape.shape_id, "box_inches": box(shape), "issue": "text box outside page or empty"}
                slide_report["text_geometry"].append(item)
                issues.append(item)
        slides.append(slide_report)
    report = {"slide_count": len(slides), "slides": slides, "issues": issues}
    if plan.get("notes_mode") == "script":
        report["rehearsal_basis"] = {"words_per_minute": args.words_per_minute,
                                     "cjk_characters_per_minute": args.cjk_per_minute,
                                     "method": "estimate from spoken text in saved notes; excludes sources and timing labels"}
    if args.expect_slides is not None and len(slides) != args.expect_slides:
        issues.append({"issue": "slide count differs from workorder"})
    if args.expect_seconds is not None:
        durations = [slide["duration_seconds"] for slide in slides if slide["track"] == "main"]
        report["main_timing"] = {"requested_seconds": args.expect_seconds, "native_allocation_seconds": elapsed}
        if any(n is None or n <= 0 for n in durations) or abs(sum(n or 0 for n in durations) - args.expect_seconds) > .01:
            issues.append({"issue": "native notes durations do not match workorder"})
    if args.before:
        report["edit"] = compare(args.before, args.deck)
        if args.expect_changed is not None and set(args.expect_changed) != {s["slide"] for s in report["edit"]["changed_slides"]}:
            issues.append({"issue": "changed slides differ from requested edit scope"})
    if args.template:
        master_parts = ("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/")
        expected = parts(args.template, master_parts)
        actual = parts(args.deck, master_parts)
        report["target_layouts_and_masters_preserved"] = bool(expected) and all(actual.get(name) == content for name, content in expected.items())
        if not report["target_layouts_and_masters_preserved"]:
            issues.append({"issue": "slide masters or layouts differ from the supplied target template"})
        report["template"] = args.template.name
        report["theme_typefaces"] = {}
        for name, data in expected.items():
            if re.fullmatch(r"ppt/theme/theme\d+\.xml", name):
                root = ET.fromstring(data)
                faces = {}
                for family in ("majorFont", "minorFont"):
                    font = root.find(f".//{{*}}{family}/{{*}}latin")
                    if font is not None:
                        faces[family] = font.get("typeface")
                report["theme_typefaces"][name] = faces
    if args.preserve_native:
        original = Presentation(args.preserve_native)
        notes_changed = [page for page, (a, b) in enumerate(zip(original.slides, deck.slides), 1) if notes_text(a) != notes_text(b)]
        def chart_parts(file):
            return Counter(content for name, content in parts(file, ("ppt/charts/", "ppt/embeddings/")).items()
                           if not name.endswith(".rels"))
        def tables(presentation):
            return [[[[cell.text for cell in row.cells] for row in shape.table.rows] for shape in slide.shapes if shape.has_table]
                    for slide in presentation.slides]
        retained = {"same_slide_count": len(original.slides) == len(deck.slides), "notes_changed": notes_changed,
                    "same_chart_and_workbook_payloads": chart_parts(args.preserve_native) == chart_parts(args.deck),
                    "same_native_table_text": tables(original) == tables(deck)}
        report["native_retention"] = retained
        if notes_changed or not all(value for key, value in retained.items() if key != "notes_changed"):
            issues.append({"issue": "requested native source content changed during adaptation"})
    if args.renders:
        pngs = sorted(args.renders.glob("slide-*.png"))
        for path in pngs:
            with Image.open(path) as image:
                image.verify()
        report["rendered_png_count"] = len(pngs)
        pdf = args.renders / f"{args.deck.stem}.pdf"
        if len(pngs) != len(slides) or not pdf.is_file() or not pdf.stat().st_size:
            issues.append({"issue": "native PDF and PNG renders are incomplete"})
        elif tool := shutil.which("pdftotext"):
            report["pdf_text"] = audit_pdf(pdf, deck, tool)
            if report["pdf_text"].get("pdf_pages") != len(slides):
                issues.append({"issue": "PDF rendered page count could not be matched to the presentation"})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--template", type=Path, help="Verify the actual target master and layouts after adaptation")
    parser.add_argument("--preserve-native", type=Path, help="Check source notes, tables and workbook/chart content after adaptation")
    parser.add_argument("--expect-changed", nargs="+", type=int)
    parser.add_argument("--expect-slides", type=int)
    parser.add_argument("--expect-seconds", type=float)
    parser.add_argument("--plan", type=Path, help="Compare saved slide order, spoken notes and transitions to this plan")
    parser.add_argument("--words-per-minute", type=float, default=130)
    parser.add_argument("--cjk-per-minute", type=float, default=240)
    parser.add_argument("--renders", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.words_per_minute <= 0 or args.cjk_per_minute <= 0:
        parser.error("speaking rates must be positive")
    report = audit(args)
    if args.out:
        save(args.out, report)
    print(json.dumps({"slides": report["slide_count"], "issues": report["issues"]}, ensure_ascii=False))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
