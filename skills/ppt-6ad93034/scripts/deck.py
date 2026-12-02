#!/usr/bin/env python3
"""Inspect, compose, and edit editable, evidence-linked academic PowerPoint decks."""
import argparse
import io
import json
from copy import deepcopy
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Inches, Pt
from native_patch import chart_info, save_edit, serialized, update_chart_value


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inches(value):
    return round(value / 914400, 4) if value is not None else None


def box(shape):
    return [inches(v) for v in (shape.left, shape.top, shape.width, shape.height)]


def describe(shape):
    result = {"id": shape.shape_id, "name": shape.name, "type": str(shape.shape_type), "box": box(shape)}
    if shape.is_placeholder:
        result.update(idx=shape.placeholder_format.idx, placeholder=str(shape.placeholder_format.type))
    if shape.has_text_frame:
        result["text"] = shape.text
    if shape.has_table:
        result["table"] = [[cell.text for cell in row.cells] for row in shape.table.rows]
    if shape.has_chart:
        result["chart"] = chart_info(shape.chart)
    return result


def notes_text(slide):
    if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
        return slide.notes_slide.notes_text_frame.text
    return ""


def inspect(path):
    deck = Presentation(path)
    return {"canvas_inches": [inches(deck.slide_width), inches(deck.slide_height)],
            "masters": [{"index": m, "layouts": [{"index": n, "name": layout.name,
                         "placeholders": [describe(shape) for shape in layout.placeholders]}
                        for n, layout in enumerate(master.slide_layouts)]}
                        for m, master in enumerate(deck.slide_masters)],
            "slides": [{"number": n, "layout": slide.slide_layout.name, "notes": notes_text(slide),
                        "shapes": [describe(shape) for shape in slide.shapes]}
                       for n, slide in enumerate(deck.slides, 1)]}


def choose_layout(deck, selector):
    if isinstance(selector, list):
        master, layout = selector
        return deck.slide_masters[master].slide_layouts[layout]
    if isinstance(selector, int):
        return deck.slide_layouts[selector]
    matches = [lay for master in deck.slide_masters for lay in master.slide_layouts if lay.name == selector]
    if len(matches) != 1:
        raise ValueError(f"layout {selector!r} matches {len(matches)} layouts; use [master index, layout index]")
    return matches[0]


def fill(frame, content):
    paragraphs = content if isinstance(content, list) else str(content).split("\n")
    frame.clear()
    for index, item in enumerate(paragraphs):
        item = {"text": item} if isinstance(item, str) else item
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.level = item.get("level", 0)
        run = p.add_run()
        run.text = item["text"]
        if "bold" in item:
            run.font.bold = item["bold"]


def position(deck, coords):
    x, y, w, h = [Inches(float(v)) for v in coords]
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > deck.slide_width + 10 or y + h > deck.slide_height + 10:
        raise ValueError(f"element box outside slide: {coords}")
    return x, y, w, h


def place(deck, shape, coords):
    shape.left, shape.top, shape.width, shape.height = position(deck, coords)


def fit_placeholder(slide, deck, slot, requested=None):
    if requested is not None:
        place(deck, slot, requested)
        return "specified position"

    def usable(shape):
        if shape is None:
            return False
        x, y, w, h = shape.left, shape.top, shape.width, shape.height
        return (None not in (x, y, w, h) and min(x, y) >= 0 and min(w, h) > 0
                and x + w <= deck.slide_width + 10 and y + h <= deck.slide_height + 10)

    if usable(slot):
        return "target layout"
    idx = slot.placeholder_format.idx
    inherited = slide.slide_layout.placeholders.get(idx=idx)
    master = inherited._base_placeholder if inherited is not None else None
    if not usable(master):
        raise ValueError(f"Unusable slot {idx} in layout {slide.slide_layout.name!r}; specify slot_boxes")
    slot.left, slot.top, slot.width, slot.height = master.left, master.top, master.width, master.height
    return "target master"


def textbox(deck, slide, coords, content, size=None):
    shape = slide.shapes.add_textbox(*position(deck, coords))
    shape.text_frame.word_wrap = True
    fill(shape.text_frame, content)
    if size:
        for paragraph in shape.text_frame.paragraphs:
            paragraph.font.size = Pt(size)
    return shape


def caption_box(deck, slide, item):
    anchor_id = item["anchor_id"]
    anchor = find_shape(slide, anchor_id)
    if "box" in item:
        return item["box"]
    x, y, w, h = box(anchor)
    gap, height = item.get("gap", .10), item.get("height", .42)
    sides = {"below": y + h + gap, "above": y - gap - height}
    order = [item["side"]] if "side" in item else ["below", "above"]
    for side in order:
        top = sides[side]
        if top < 0 or top + height > inches(deck.slide_height):
            continue
        for shape in slide.shapes:
            if shape.is_placeholder and shape.has_text_frame and not shape.text.strip():
                continue
            left, upper, width, depth = box(shape)
            if None not in (left, upper, width, depth) and x < left + width and left < x + w and top < upper + depth and upper < top + height:
                break
        else:
            return [x, top, w, height]
    raise ValueError(f"no free caption strip at shape {anchor_id}; specify a measured box")


def insert_picture(deck, slide, source, coords):
    x, y, w, h = position(deck, coords)
    with Image.open(source) as image:
        width, height = image.size
    if hasattr(source, "seek"):
        source.seek(0)
    scale = min(w / width, h / height)
    nw, nh = round(width * scale), round(height * scale)
    return slide.shapes.add_picture(source, x + (w - nw) // 2, y + (h - nh) // 2, width=nw, height=nh)


def insert_table(deck, slide, rows, coords, font_size=None):
    if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("table rows must be rectangular")
    shape = slide.shapes.add_table(len(rows), len(rows[0]), *position(deck, coords))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = shape.table.cell(r, c)
            cell.text = str(value)
            if font_size:
                cell.text_frame.paragraphs[0].font.size = Pt(font_size)
    return shape


def insert_chart(deck, slide, item):
    chart_data = CategoryChartData()
    chart_data.categories = item["categories"]
    for series in item["series"]:
        if len(series["values"]) != len(chart_data.categories):
            raise ValueError("chart category and data counts differ")
        chart_data.add_series(series["name"], series["values"])
    chart = slide.shapes.add_chart(getattr(XL_CHART_TYPE, item.get("chart_type", "COLUMN_CLUSTERED")),
                                   *position(deck, item["box"]), chart_data)
    chart.chart.has_legend = len(item["series"]) > 1
    if chart.chart.has_legend:
        chart.chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.chart.legend.include_in_layout = False
    if "label_format" in item:
        plot = chart.chart.plots[0]
        plot.has_data_labels = True
        plot.data_labels.show_value = True
        plot.data_labels.number_format = item["label_format"]
    if "ylabel" in item:
        chart.chart.value_axis.has_title = True
        chart.chart.value_axis.axis_title.text_frame.text = item["ylabel"]
    if "ymin" in item:
        chart.chart.value_axis.minimum_scale = item["ymin"]
    return chart


def find_shape(slide, shape_id):
    for shape in slide.shapes:
        if shape.shape_id == shape_id:
            return shape
    raise ValueError(f"shape ID {shape_id} was not found on the requested slide")


def copy_to_slot(slide, slot, source_shape):
    target = slide.placeholders[int(slot)]
    content = [{"text": p.text, "level": p.level} for p in source_shape.text_frame.paragraphs]
    fill(target.text_frame, content)
    return target


def insert(deck, slide, item, origin, source_slide):
    kind = item["kind"]
    if kind == "caption":
        shape = textbox(deck, slide, caption_box(deck, slide, item), item["text"], item.get("font_size", 14))
        shape.text_frame.margin_top = shape.text_frame.margin_bottom = Pt(0)
        shape.text_frame.margin_left = Pt(0)
        return shape
    if kind == "text":
        return textbox(deck, slide, item["box"], item["text"], item.get("font_size"))
    if kind == "table":
        return insert_table(deck, slide, item["rows"], item["box"], item.get("font_size"))
    if kind == "chart":
        return insert_chart(deck, slide, item)
    if kind == "picture":
        return insert_picture(deck, slide, origin / item["path"], item["box"])
    if kind == "copy" and source_slide is not None:
        shape = find_shape(source_slide, item["shape_id"])
        if shape.has_table:
            rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
            return insert_table(deck, slide, rows, item["box"], item.get("font_size"))
        if shape.shape_type.name == "PICTURE":
            return insert_picture(deck, slide, io.BytesIO(shape.image.blob), item["box"])
        if shape.has_text_frame:
            return textbox(deck, slide, item["box"], shape.text, item.get("font_size"))
        raise ValueError(f"place source {shape.name!r} with a native equivalent or explicit chart data")
    raise ValueError(f"unsupported element kind: {kind}")


def make_deck(spec, template, source, origin):
    deck = Presentation(template) if template else Presentation()
    for slide_id in list(deck.slides._sldIdLst):
        deck.part.drop_rel(slide_id.rId)
        deck.slides._sldIdLst.remove(slide_id)
    source = Presentation(source) if source else None
    pages, changes = [], []
    for page, entry in enumerate(spec["slides"], 1):
        layout = choose_layout(deck, entry["layout"])
        slide = deck.slides.add_slide(layout)
        old = source.slides[entry["source_slide"] - 1] if "source_slide" in entry else None
        for slot, shape_id in entry.get("from_slots", {}).items():
            target = copy_to_slot(slide, slot, find_shape(old, shape_id))
            changes.append({"slide": page, "kind": "copy-slot", "source_shape": shape_id, "target_shape": target.shape_id})
        if "title" in entry:
            if slide.shapes.title is None:
                raise ValueError(f"layout {layout.name} needs an actual title slot or a planned text box")
            fill(slide.shapes.title.text_frame, entry["title"])
        for slot, content in entry.get("slots", {}).items():
            fill(slide.placeholders[int(slot)].text_frame, content)
        geometry = []
        slot_boxes = entry.get("slot_boxes", {})
        for slot in slide.placeholders:
            idx = str(slot.placeholder_format.idx)
            if idx in slot_boxes or (slot.has_text_frame and slot.text.strip()):
                origin_name = fit_placeholder(slide, deck, slot, slot_boxes.get(idx))
                if origin_name != "target layout":
                    geometry.append({"slot": int(idx), "positions_from": origin_name, "box_inches": box(slot)})
        objects = []
        for item in entry.get("elements", []):
            shape = insert(deck, slide, item, origin, old)
            objects.append({"shape_id": shape.shape_id, "kind": item["kind"], "box": box(shape),
                            "sources": item.get("sources", entry.get("sources", []))})
            if item["kind"] == "copy":
                changes.append({"slide": page, "kind": "copy-shape", "source_shape": item["shape_id"], "target_shape": shape.shape_id})
        if entry.get("citation"):
            coords = entry.get("citation_box", [.45, inches(deck.slide_height) - .40, inches(deck.slide_width) - .9, .26])
            caption = textbox(deck, slide, coords, entry["citation"], 10)
            caption.text_frame.margin_top = Pt(0)
            caption.text_frame.margin_bottom = Pt(0)
        note = entry.get("notes", notes_text(old) if old else "")
        seconds = entry.get("duration_seconds")
        if seconds is not None:
            if not isinstance(seconds, (int, float)) or seconds <= 0:
                raise ValueError(f"Slide {page} needs a positive duration in seconds")
            note = f"Duration: {seconds} seconds\n" + note
        if note:
            slide.notes_slide.notes_text_frame.text = note
        pages.append({"slide": page, "title": slide.shapes.title.text if slide.shapes.title is not None else "",
                      "layout": layout.name, "duration_seconds": seconds, "role": entry.get("role"),
                      "claim": entry.get("claim"), "objects": objects,
                      "citation": entry.get("citation"), "sources": entry.get("sources", []),
                      "uncertainty": entry.get("uncertainty", []), "placement_adjustments": geometry})
        changes.append({"slide": page, "kind": "create-slide", "layout": layout.name,
                        "shapes": [shape.shape_id for shape in slide.shapes], "role": entry.get("role")})
        if old is not None:
            changes.append({"slide": page, "kind": "apply-layout", "source_slide": entry["source_slide"],
                            "before": old.slide_layout.name, "after": layout.name, "notes_preserved": note == notes_text(old)})
    if not pages or len(pages) != spec.get("expected_slides", len(pages)):
        raise ValueError("planned slide count does not match the requested deck")
    if "duration_seconds" in spec and (any(p["duration_seconds"] is None for p in pages) or
                                       abs(sum(p["duration_seconds"] for p in pages) - spec["duration_seconds"]) > .01):
        raise ValueError("per-slide durations do not add up to the requested length")
    return deck, pages, changes


def replace_run_span(frame, before, after, paragraph_no=None):
    occurrences = []
    for n, paragraph in enumerate(frame.paragraphs, 1):
        if paragraph_no is not None and n != paragraph_no:
            continue
        text = "".join(run.text for run in paragraph.runs)
        if before and text.count(before) == 1:
            occurrences.append((paragraph, text.index(before)))
        elif before and text.count(before) > 1:
            raise ValueError("old text occurs multiple times in the same paragraph")
    if len(occurrences) != 1:
        raise ValueError("old text does not identify one exact run span")
    paragraph, start = occurrences[0]
    end, cursor = start + len(before), 0
    for run in paragraph.runs:
        text = run.text
        tail = cursor + len(text)
        if cursor < end and tail > start:
            left = text[: max(0, start - cursor)]
            right = text[max(0, end - cursor):]
            run.text = left + (after if cursor <= start else "") + right
        cursor = tail


def rewrite_frame(frame, before, after):
    if frame.text != before:
        raise ValueError("rewrite requires the exact original text of the whole shape")
    items = after if isinstance(after, list) else after.split("\n")
    if not items:
        items = [""]
    original = list(frame.paragraphs)
    for i, item in enumerate(items):
        if i >= len(original):
            frame._txBody.append(deepcopy(frame.paragraphs[-1]._p))
        p = frame.paragraphs[i]
        item = {"text": item} if isinstance(item, str) else item
        if p.text != item["text"]:
            style = deepcopy(p.runs[0]._r.rPr) if p.runs else None
            p.clear()
            run = p.add_run()
            run.text = item["text"]
            if style is not None:
                for link in style.xpath("./a:hlinkClick|./a:hlinkMouseOver"):
                    style.remove(link)
                run._r.insert(0, style)
        if "level" in item:
            p.level = item["level"]
    for p in original[len(items):]:
        frame._txBody.remove(p._p)


def edit_deck(spec, deck, origin):
    changes = []
    for edit in spec["edits"]:
        if not 1 <= edit["slide"] <= len(deck.slides):
            raise ValueError(f"slide number outside source: {edit['slide']}")
        slide = deck.slides[edit["slide"] - 1]
        kind = edit["kind"]
        record = {"slide": edit["slide"], "kind": kind, "reason": edit.get("reason", "")}
        if kind in {"replace", "replace_cell"}:
            shape = find_shape(slide, edit["shape_id"])
            if kind == "replace_cell":
                row, column = edit["row"], edit["column"]
                if not shape.has_table or not (1 <= row <= len(shape.table.rows) and 1 <= column <= len(shape.table.columns)):
                    raise ValueError("edit must identify one existing native table cell")
                frame = shape.table.cell(row - 1, column - 1).text_frame
                record.update(row=row, column=column)
            else:
                frame = shape.text_frame
            replace_run_span(frame, edit["before"], edit["after"], edit.get("paragraph"))
            record.update(shape_id=shape.shape_id, before=edit["before"], after=edit["after"])
            if "paragraph" in edit:
                record["paragraph"] = edit["paragraph"]
        elif kind == "rewrite":
            shape = find_shape(slide, edit["shape_id"])
            rewrite_frame(shape.text_frame, edit["before"], edit["after"])
            record.update(shape_id=shape.shape_id, before=edit["before"], after=shape.text)
        elif kind == "chart_value":
            shape = find_shape(slide, edit["shape_id"])
            record.update(shape_id=shape.shape_id, **update_chart_value(shape.chart, edit))
        elif kind == "move":
            shape = find_shape(slide, edit["shape_id"])
            record.update(shape_id=shape.shape_id, before=box(shape))
            place(deck, shape, edit["box"])
            record["after"] = box(shape)
        elif kind == "notes":
            before = notes_text(slide)
            if "before" in edit and before != edit["before"]:
                raise ValueError("native speaker notes differ from before")
            slide.notes_slide.notes_text_frame.text = edit["text"]
            record.update(before=before, after=edit["text"])
        else:
            shape = insert(deck, slide, edit, origin, None)
            record.update(shape_id=shape.shape_id, box=box(shape), added=shape.text if shape.has_text_frame else shape.name)
            if "anchor_id" in edit:
                record["anchor_id"] = edit["anchor_id"]
        if edit.get("sources"):
            record["sources"] = edit["sources"]
        changes.append(record)
    entries = {p["slide"]: p for p in spec.get("pages", [])}
    pages = []
    for number, slide in enumerate(deck.slides, 1):
        entry = entries.get(number, {})
        edits = [item for item in changes if item["slide"] == number]
        sources = list(entry.get("sources", []))
        for edit in edits:
            for source in edit.get("sources", []):
                if source not in sources:
                    sources.append(source)
        pages.append({**entry, "slide": number, "layout": slide.slide_layout.name, "sources": sources,
                      "title": slide.shapes.title.text if slide.shapes.title is not None else "",
                      "edited_shapes": [item["shape_id"] for item in edits if "shape_id" in item]})
    return deck, pages, changes


def export_talk(deck, spec, out):
    if spec.get("speaker_script"):
        sections = []
        for number, slide in enumerate(deck.slides, 1):
            title = slide.shapes.title.text if slide.shapes.title is not None else ""
            sections.append(f"## {number}. {title}\n\n{notes_text(slide)}")
        (out / "speaker-notes.md").write_text("# Speaker notes\n\n" + "\n\n".join(sections) + "\n", encoding="utf-8")
    if spec.get("qa"):
        entries = []
        for item in spec["qa"]:
            entries.append(f"## {item['question']}\n\n{item['answer']}\n\nSources · " + ", ".join(item["sources"]))
        (out / "qa.md").write_text("# Questions and answers\n\n" + "\n\n".join(entries) + "\n", encoding="utf-8")


def write_deck(mode, plan, out, filename, source=None, template=None):
    spec = read(plan)
    if Path(filename).name != filename or Path(filename).suffix.lower() != ".pptx":
        raise ValueError("--filename must be a single PPTX filename")
    out.mkdir(parents=True, exist_ok=True)
    destination = out / filename
    if any(path and destination.resolve() == path.resolve() for path in (source, template)):
        raise ValueError("choose an output copy distinct from the source and template")
    if mode == "build":
        deck, pages, changes = make_deck(spec, template, source, plan.parent)
        deck.save(destination)
    else:
        deck = Presentation(source)
        baseline = serialized(deck)
        deck, pages, changes = edit_deck(spec, deck, plan.parent)
        save_edit(source, baseline, deck, destination)
    save(out / "page-evidence.json", {"pages": pages})
    save(out / "changes.json", changes)
    export_talk(deck, spec, out)
    print(f"Saved {len(deck.slides)} editable slides with {len(pages)} evidence entries")
    return pages, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    probe = commands.add_parser("inspect")
    probe.add_argument("deck", type=Path)
    probe.add_argument("--out", type=Path)
    for action in ("build", "edit"):
        cmd = commands.add_parser(action)
        cmd.add_argument("spec", type=Path)
        cmd.add_argument("--out", type=Path, required=True)
        cmd.add_argument("--filename", default="deck.pptx", help="editable output filename, relative to --out")
        cmd.add_argument("--source", type=Path, required=action == "edit")
        if action == "build":
            cmd.add_argument("--template", type=Path)
    args = parser.parse_args()
    if args.mode == "inspect":
        result = inspect(args.deck)
        if args.out:
            save(args.out, result)
        else:
            print(json.dumps(result, indent=2))
        return
    write_deck(args.mode, args.spec, args.out, args.filename, args.source, getattr(args, "template", None))


if __name__ == "__main__":
    main()
