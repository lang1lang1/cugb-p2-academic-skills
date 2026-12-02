#!/usr/bin/env python3
"""Move editable slide content into the actual target PPTX masters and placeholders."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.package import Part, _Relationship
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.util import Pt

from deck import box, choose_layout, describe, fit_placeholder, inches, notes_text, place, read, save
from fidelity import check_scope, donor_shape, workorder_text


REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
CONTENT_SLOTS = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.VERTICAL_BODY,
                 PP_PLACEHOLDER.PICTURE, PP_PLACEHOLDER.CHART, PP_PLACEHOLDER.TABLE}
TITLE_SLOTS = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE}
DECORATION_SLOTS = {PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER}
RETAINED_TEXT_ATTRS = {"b", "i", "u", "strike", "baseline", "lang", "altLang", "cap"}
RETAINED_RUN_CHILDREN = {qn("a:hlinkClick"), qn("a:hlinkMouseOver")}


class Parts:
    """Copy only relationships used by moved content, retaining native chart data."""

    def __init__(self, target, mapped):
        self.target = target
        self.mapped = mapped
        self.used = {part.partname for part in target.iter_parts()}

    def part(self, old):
        if old in self.mapped:
            return self.mapped[old]
        name = old.partname
        directory, _, leaf = str(name).rpartition("/")
        if name in self.used:
            n = 1
            while PackURI(f"{directory}/adapt{n}-{leaf}") in self.used:
                n += 1
            name = PackURI(f"{directory}/adapt{n}-{leaf}")
        self.used.add(name)
        copied = Part.load(name, old.content_type, self.target, old.blob)
        self.mapped[old] = copied
        for rel in old.rels.values():
            destination = rel.target_ref if rel.is_external else self.part(rel.target_part)
            copied.rels._rels[rel.rId] = _Relationship(name.baseURI, rel.rId, rel.reltype,
                                                      "External" if rel.is_external else "Internal", destination)
        return copied

    def rebind(self, root, source_part, target_part):
        for element in root.iter():
            for key, rid in list(element.attrib.items()):
                if key.startswith(REL_NS) and rid in source_part.rels:
                    rel = source_part.rels[rid]
                    destination = rel.target_ref if rel.is_external else self.part(rel.target_part)
                    element.attrib[key] = target_part.relate_to(destination, rel.reltype, rel.is_external)


def layout_matches(layouts, old):
    name = old.slide_layout.name.strip().casefold()
    matches = [layout for layout in layouts if layout.name.strip().casefold() == name]
    if len(matches) == 1:
        return matches
    kind = old.slide_layout._element.get("type")
    compatible = [layout for layout in (matches or layouts) if kind and layout._element.get("type") == kind]
    if len(compatible) == 1:
        return compatible
    wanted = layout_roles(old.slide_layout)
    return [layout for layout in (compatible or matches or layouts) if layout_roles(layout) == wanted]


def layout_roles(layout):
    return Counter(slot_role(shape) for shape in layout.placeholders
                   if shape.placeholder_format.type not in DECORATION_SLOTS)


def layout_for(deck, old, desired=None):
    if desired is not None:
        return choose_layout(deck, desired)
    layouts = [layout for master in deck.slide_masters for layout in master.slide_layouts]
    matches = layout_matches(layouts, old)
    if len(matches) != 1:
        raise ValueError(f"Select a target master and layout for the source layout {old.slide_layout.name!r}")
    return matches[0]


def inventory(source, target):
    layouts = [(layout, [m, l]) for m, master in enumerate(target.slide_masters)
               for l, layout in enumerate(master.slide_layouts)]
    layout_indices = {layout.part.partname: index for layout, index in layouts}
    choices = [layout for layout, _ in layouts]
    return {"target_layouts": [{"index": index, "name": layout.name, "roles": dict(layout_roles(layout)),
                                "slots": [{"index": s.placeholder_format.idx, "role": slot_role(s), "box_inches": box(s)}
                                          for s in layout.placeholders if s.placeholder_format.type not in DECORATION_SLOTS]}
                               for layout, index in layouts],
            "source_slides": [{"slide": page, "layout": slide.slide_layout.name,
                               "candidate_layouts": [layout_indices[layout.part.partname] for layout in layout_matches(choices, slide)],
                               "notes": notes_text(slide), "shapes": [describe(s) for s in slide.shapes]}
                              for page, slide in enumerate(source.slides, 1)]}


def slot_role(shape):
    kind = shape.placeholder_format.type
    if kind in TITLE_SLOTS:
        return "title"
    if kind in CONTENT_SLOTS:
        return "content"
    return kind


def copy_paragraphs(old, new, parts, from_part, to_part, use_target_style):
    dest = new._txBody
    for paragraph in list(dest.p_lst):
        dest.remove(paragraph)
    for paragraph in old._txBody.p_lst:
        moved = deepcopy(paragraph)
        if use_target_style:
            properties = moved.find(qn("a:pPr"))
            if properties is not None:
                level = properties.get("lvl")
                properties.clear()
                if level is not None:
                    properties.set("lvl", level)
            for run in moved.iter(qn("a:rPr"), qn("a:endParaRPr"), qn("a:defRPr")):
                for field in set(run.attrib) - RETAINED_TEXT_ATTRS:
                    del run.attrib[field]
                for node in list(run):
                    if node.tag not in RETAINED_RUN_CHILDREN:
                        run.remove(node)
        parts.rebind(moved, from_part, to_part)
        dest.append(moved)


def automatic_slot(shape, slide, taken):
    if not shape.is_placeholder or not shape.has_text_frame or not shape.text.strip():
        return None
    available = [item for item in slide.placeholders if item.has_text_frame and item.placeholder_format.idx not in taken]
    role = slot_role(shape)
    same_role = [item for item in available if slot_role(item) == role]
    old_idx = shape.placeholder_format.idx
    return next((item for item in same_role if item.placeholder_format.idx == old_idx),
                same_role[0] if len(same_role) == 1 else None)


def map_box(old, source, target):
    scale = min(target.slide_width / source.slide_width, target.slide_height / source.slide_height)
    x = (target.slide_width - source.slide_width * scale) / 2
    y = (target.slide_height - source.slide_height * scale) / 2
    return [(offset + value * scale) / 914400 for offset, value in zip((x, y, 0, 0),
                                                                        (old.left, old.top, old.width, old.height))]


def bind_graphic(slide, deck, moved, slot, options):
    """Give transplanted chart, table or picture a real target placeholder identity."""
    fit_placeholder(slide, deck, slot, options)
    x, y, w, h = box(slot)
    ph = slot.element.find(".//" + qn("p:ph"))
    properties = moved.element.find(".//" + qn("p:nvPr"))
    properties.append(deepcopy(ph))
    slot.element.getparent().remove(slot.element)
    return [x, y, w, h]


def caption(slide, deck, entry):
    from deck import position
    shape = slide.shapes.add_textbox(*position(deck, entry["box"]))
    shape.name = entry.get("name", "Source caption")
    shape.text_frame.word_wrap = True
    shape.text_frame.margin_left = shape.text_frame.margin_right = Pt(0)
    paragraph = shape.text_frame.paragraphs[0]
    paragraph.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                           "right": PP_ALIGN.RIGHT}[entry.get("align", "left")]
    run = paragraph.add_run()
    run.text = entry["text"]
    run.font.size = Pt(entry.get("pt", 14))
    run.font.color.theme_color = MSO_THEME_COLOR.TEXT_1
    return shape


def format_table(table, rules):
    alignments = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
    for r, row in enumerate(table.rows):
        for column, cell in enumerate(row.cells):
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            for p in cell.text_frame.paragraphs:
                alignment = rules.get("column_align", {}).get(str(column), rules.get("align"))
                if alignment:
                    p.alignment = alignments[alignment]
                for run in p.runs:
                    size = rules.get("header_pt" if r == 0 else "body_pt")
                    if size:
                        run.font.size = Pt(size)
                    if rules.get("inherit_theme_font"):
                        for tag in ("a:latin", "a:ea", "a:cs"):
                            font = run._r.get_or_add_rPr().find(qn(tag))
                            if font is not None:
                                font.getparent().remove(font)


def movable_shape(source_shape, slide, parts, from_part, ids):
    element = deepcopy(source_shape.element)
    placeholder = element.find(".//" + qn("p:ph"))
    if placeholder is not None:
        placeholder.getparent().remove(placeholder)
    next_id = slide.shapes._next_shape_id
    for nonvisual in element.iter(qn("p:cNvPr")):
        ids[nonvisual.get("id")] = next_id
        nonvisual.set("id", str(next_id))
        next_id += 1
    parts.rebind(element, from_part, slide.part)
    slide.shapes._spTree.insert_element_before(element, "p:extLst")
    return slide.shapes._shape_factory(element)


def reconnect(shapes, ids):
    for shape in shapes:
        for connector in shape.element.iter(qn("a:stCxn"), qn("a:endCxn")):
            partner = ids.get(connector.get("id"))
            if partner is None:
                connector.getparent().remove(connector)
            else:
                connector.set("id", str(partner))


def place_native(deck, moved, original, bounds):
    x, y, w, h = bounds
    if moved.element.tag == qn("p:pic"):
        scale = min(w / inches(original.width), h / inches(original.height))
        iw, ih = inches(original.width) * scale, inches(original.height) * scale
        bounds = [x + (w - iw) / 2, y + (h - ih) / 2, iw, ih]
    if moved.has_table:
        for col in moved.table.columns:
            col.width = round(col.width * w * 914400 / original.width)
        for row in moved.table.rows:
            row.height = round(row.height * h * 914400 / original.height)
    place(deck, moved, bounds)


def adapt(source, target, page_spec, workorder="", origin=Path(".")):
    for slide_id in list(target.slides._sldIdLst):
        target.part.drop_rel(slide_id.rId)
        target.slides._sldIdLst.remove(slide_id)
    slides = [target.slides.add_slide(layout_for(target, old, plan.get("layout")))
              for old, plan in zip(source.slides, page_spec)]
    parts = Parts(target.part.package, {a.part: b.part for a, b in zip(source.slides, slides)})
    pages, changes = [], []
    for page, (old, slide, plan) in enumerate(zip(source.slides, slides, page_spec), 1):
        check_scope(plan, workorder)
        reserved = {int(slot) for slot in plan.get("slots", {}).values()}
        omitted = {int(identifier) for identifier in plan.get("omit", [])}
        unknown = omitted - {shape.shape_id for shape in old.shapes}
        if unknown:
            raise ValueError(f"Slide {page} has no source shapes {sorted(unknown)}")
        graphic_slots = plan.get("graphic_slots", {})
        reserved.update(int(slot) for slot in graphic_slots.values())
        taken, ids, transplanted, report = set(), {}, [], []
        for shape in old.shapes:
            key = str(shape.shape_id)
            if shape.shape_id in omitted:
                report.append({"source_shape": shape.shape_id, "operation": "omitted by request",
                               "request": plan["omit_request"]})
                continue
            slot = int(plan["slots"][key]) if key in plan.get("slots", {}) else None
            placeholder = slide.placeholders[slot] if slot is not None else automatic_slot(shape, slide, taken | reserved)
            if placeholder is not None:
                idx = placeholder.placeholder_format.idx
                if idx in taken or not shape.has_text_frame or not placeholder.has_text_frame:
                    raise ValueError(f"Invalid text slot on slide {page}: source shape {key}, target slot {idx}")
                position_source = fit_placeholder(slide, target, placeholder, plan.get("slot_boxes", {}).get(str(idx)))
                copy_paragraphs(shape.text_frame, placeholder.text_frame, parts, old.part, slide.part, True)
                taken.add(idx)
                ids[key] = placeholder.shape_id
                report.append({"source_shape": shape.shape_id, "target_shape": placeholder.shape_id,
                               "target_slot": idx, "geometry_source": position_source})
                continue
            if shape.is_placeholder and shape.has_text_frame and not shape.text.strip() and key not in graphic_slots:
                continue
            moved = movable_shape(shape, slide, parts, old.part, ids)
            if key in graphic_slots:
                idx = int(graphic_slots[key])
                if idx in taken or not (shape.has_table or shape.has_chart or shape.element.tag == qn("p:pic")):
                    raise ValueError(f"Invalid graphic slot on slide {page}: source {key}, target {idx}")
                placeholder = slide.placeholders[idx]
                if slot_role(placeholder) != "content":
                    raise ValueError(f"Graphic slot {idx} must be a content placeholder")
                dst_box = bind_graphic(slide, target, moved, placeholder, plan.get("slot_boxes", {}).get(str(idx)))
                taken.add(idx)
            else:
                dst_box = plan.get("boxes", {}).get(key) or map_box(shape, source, target)
            if moved.has_table and key in plan.get("table_style", {}):
                format_table(moved.table, plan["table_style"][key])
            place_native(target, moved, shape, dst_box)
            transplanted.append(moved)
            report.append({"source_shape": shape.shape_id, "target_shape": moved.shape_id,
                           "type": str(moved.shape_type), "source_box_inches": box(shape), "box_inches": box(moved),
                           "target_slot": graphic_slots.get(key)})
        for entry in plan.get("captions", []):
            shape = caption(slide, target, entry)
            report.append({"target_shape": shape.shape_id, "operation": "add verified caption",
                           "request": entry["request"], "text": entry["text"],
                           "sources": entry["sources"], "box_inches": box(shape)})
        reconnect(transplanted, ids)
        for entry in plan.get("add_from", []):
            original = donor_shape(entry, origin)
            donor_ids = {}
            moved = movable_shape(original, slide, parts, original.part, donor_ids)
            place_native(target, moved, original, entry["box"])
            reconnect([moved], donor_ids)
            report.append({"operation": "add requested source object", "target_shape": moved.shape_id,
                           "donor_file": entry["file"], "donor_slide": entry["slide"],
                           "donor_shape": original.shape_id, "request": entry["request"],
                           "sources": entry["sources"], "box_inches": box(moved)})
        if notes_text(old):
            copy_paragraphs(old.notes_slide.notes_text_frame, slide.notes_slide.notes_text_frame, parts,
                            old.notes_slide.part, slide.notes_slide.part, False)
        zeros = [shape.shape_id for shape in slide.shapes if shape.has_text_frame and shape.text.strip()
                 and (not shape.width or not shape.height)]
        pages.append({"slide": page, "source_slide": page, "layout": slide.slide_layout.name,
                      "title": slide.shapes.title.text if slide.shapes.title is not None else "",
                      "role": plan.get("role"), "claim": plan.get("claim"),
                      "captions": plan.get("captions", []), "added_objects": plan.get("add_from", []),
                      "sources": plan.get("sources", []), "uncertainty": plan.get("uncertainty", []),
                      "geometry_issues": [{"shape": identifier, "issue": "zero-sized text"} for identifier in zeros]})
        changes.append({"slide": page, "source_layout": old.slide_layout.name, "target_layout": slide.slide_layout.name,
                        "target_master": str(slide.slide_layout.slide_master.part.partname),
                        "notes_preserved": notes_text(old) == notes_text(slide), "shapes": report})
    return pages, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--plan", type=Path, help="Optional JSON with one layout and slot mapping per source slide")
    parser.add_argument("--workorder", type=Path, help="Original task text or work-order JSON for requested content changes")
    parser.add_argument("--inspect", action="store_true", help="Write source objects and candidate target layouts to JSON")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--filename", default="deck.pptx")
    args = parser.parse_args()
    source, target = Presentation(args.source), Presentation(args.template)
    if args.inspect:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        save(args.out, inventory(source, target))
        return
    page_spec = read(args.plan)["slides"] if args.plan else [{} for _ in source.slides]
    if not page_spec or len(page_spec) != len(source.slides):
        parser.error("plan must have one entry for each source slide")
    name = Path(args.filename)
    if name.name != args.filename or name.suffix.lower() != ".pptx":
        parser.error("--filename must be a single PPTX filename")
    pages, changes = adapt(source, target, page_spec, workorder_text(args.workorder),
                           args.plan.parent if args.plan else Path("."))
    args.out.mkdir(parents=True, exist_ok=True)
    target.save(args.out / name)
    save(args.out / "page-evidence.json", {"source_size_inches": [inches(source.slide_width), inches(source.slide_height)],
                                           "target_size_inches": [inches(target.slide_width), inches(target.slide_height)],
                                           "pages": pages})
    save(args.out / "changes.json", changes)
    print(f"Adapted {len(pages)} slides using the target layouts")


if __name__ == "__main__":
    main()
