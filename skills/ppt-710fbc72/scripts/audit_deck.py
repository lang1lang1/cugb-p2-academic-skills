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
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn

from deck import box, notes_text, read, save
from fidelity import check_scope, content_difference, workorder_text


DURATION = re.compile(r"^Duration:\s*([\d.]+)\s+seconds\b", re.I)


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


def slide_payload(slide):
    paragraphs = []
    images = []
    for shape in slide.shapes:
        for paragraph in shape.element.iter(qn("a:p")):
            text = "".join(node.text or "" for node in paragraph.iter()
                           if node.tag in {qn("a:t"), "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"})
            if text:
                paragraphs.append(text)
        for blip in shape.element.iter(qn("a:blip")):
            rid = blip.get(qn("r:embed"))
            if rid:
                images.append(slide.part.related_part(rid).blob)
    return Counter(paragraphs), Counter(images)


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
    for number, slide in enumerate(deck.slides, 1):
        note = notes_text(slide)
        match = DURATION.match(note)
        seconds = float(match.group(1)) if match else None
        slide_report = {"slide": number, "layout": slide.slide_layout.name, "duration_seconds": seconds,
                        "notes_present": bool(note.strip()), "native_charts": sum(s.has_chart for s in slide.shapes),
                        "native_tables": sum(s.has_table for s in slide.shapes), "text_geometry": []}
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
    if args.expect_slides is not None and len(slides) != args.expect_slides:
        issues.append({"issue": "slide count differs from workorder"})
    if args.expect_seconds is not None:
        durations = [slide["duration_seconds"] for slide in slides]
        if any(n is None or n <= 0 for n in durations) or abs(sum(n or 0 for n in durations) - args.expect_seconds) > .01:
            issues.append({"issue": "native notes durations do not match workorder"})
    if args.before:
        report["edit"] = compare(args.before, args.deck)
        if args.expect_changed is not None and set(args.expect_changed) != {s["slide"] for s in report["edit"]["changed_slides"]}:
            issues.append({"issue": "changed slides differ from requested edit scope"})
    if args.template:
        master_parts = ("ppt/slideMasters/", "ppt/slideLayouts/")
        expected = parts(args.template, master_parts)
        actual = parts(args.deck, master_parts)
        report["target_layouts_and_masters_preserved"] = bool(expected) and all(actual.get(name) == content for name, content in expected.items())
        if not report["target_layouts_and_masters_preserved"]:
            issues.append({"issue": "slide masters or layouts differ from the supplied target template"})
        original_template = Presentation(args.template)
        report["target_size_match"] = (original_template.slide_width, original_template.slide_height) == (deck.slide_width, deck.slide_height)
        if not report["target_size_match"]:
            issues.append({"issue": "slide canvas differs from target template"})
        master_themes = {str(m.part.partname): m.part.part_related_by(RT.THEME).blob for m in original_template.slide_masters}
        for row, slide in zip(slides, deck.slides):
            master = slide.slide_layout.slide_master
            path = str(master.part.partname)
            layout_path = str(slide.slide_layout.part.partname).lstrip("/")
            theme = master.part.part_related_by(RT.THEME)
            row.update(active_master=path, active_layout=layout_path, active_theme=str(theme.partname),
                       supplied_template_active=layout_path in expected and master_themes.get(path) == theme.blob)
            if not row["supplied_template_active"]:
                issues.append({"slide": row["slide"], "issue": "active layout/master/theme differs from supplied template"})
    if args.preserve_native:
        original = Presentation(args.preserve_native)
        plan_file = getattr(args, "plan", None)
        scope = read(plan_file)["slides"] if plan_file else [{} for _ in original.slides]
        if len(scope) != len(original.slides):
            raise ValueError("plan must have one entry for each source slide")
        workorder = workorder_text(getattr(args, "workorder", None))
        for row, old, new, plan in zip(slides, original.slides, deck.slides, scope):
            check_scope(plan, workorder)
            old_text, old_images = slide_payload(old)
            new_text, new_images = slide_payload(new)
            missing = list((old_text - new_text).elements())
            image_count = sum((old_images - new_images).values())
            row.update(missing_source_paragraphs=missing, missing_embedded_images=image_count)
            delta = content_difference(old, new, plan, plan_file.parent if plan_file else Path("."))
            row["native_objects"] = delta
            for direction in ("missing", "unexpected"):
                items = delta[direction]
                if items:
                    issues.append({"slide": row["slide"], "issue": f"{direction} native content",
                                   "objects": items})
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
        for page in notes_changed:
            issues.append({"slide": page, "issue": "source speaker notes changed"})
        if not retained["same_slide_count"]:
            issues.append({"issue": "slide count differs from source"})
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
    parser.add_argument("--plan", type=Path, help="Page-specific additions and omissions in the adaptation plan")
    parser.add_argument("--workorder", type=Path, help="Original task text or work-order JSON authorizing those changes")
    parser.add_argument("--expect-changed", nargs="+", type=int)
    parser.add_argument("--expect-slides", type=int)
    parser.add_argument("--expect-seconds", type=float)
    parser.add_argument("--renders", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = audit(args)
    if args.out:
        save(args.out, report)
    print(json.dumps({"slides": report["slide_count"], "issues": report["issues"]}, ensure_ascii=False))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
