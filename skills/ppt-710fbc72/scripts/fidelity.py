"""Compare the native content on each slide independently of its template geometry."""
import json
from pathlib import Path

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn

from deck import find_shape


def workorder_text(path):
    if not path:
        return ""
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() != ".json":
        return text
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (list, dict)):
            for child in (value.values() if isinstance(value, dict) else value):
                yield from strings(child)
    return "\n".join(strings(json.loads(text)))


def require_request(quote, workorder):
    if not quote or not quote.strip() or quote.strip() not in workorder:
        raise ValueError("Content changes need the applicable instruction quoted from the supplied work order")


def check_scope(plan, workorder):
    for entry in [*plan.get("captions", []), *plan.get("add_from", [])]:
        require_request(entry.get("request"), workorder)
        if not any(isinstance(s, dict) and s.get("material") and s.get("locator") for s in entry.get("sources", [])):
            raise ValueError("New content needs a material and a source locator")
    if plan.get("omit"):
        require_request(plan.get("omit_request"), workorder)


def donor_shape(entry, origin):
    deck = Presentation(origin / entry["file"])
    page = entry["slide"]
    if not 1 <= page <= len(deck.slides):
        raise ValueError(f"Source slide {page} is outside {entry['file']}")
    slide = deck.slides[page - 1]
    return find_shape(slide, entry["shape_id"])


def xml_value(element):
    return (element.tag, tuple(sorted(element.attrib.items())), element.text or "",
            tuple(xml_value(child) for child in element))


def paragraphs(shape):
    math_text = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
    values = []
    for paragraph in shape.element.iter(qn("a:p")):
        text = "".join(" " if node.tag == qn("a:br") else (node.text or "")
                       for node in paragraph.iter() if node.tag in (qn("a:t"), math_text, qn("a:br")))
        if text.strip():
            values.append(" ".join(text.split()))
    return tuple(values)


def native_content(shape):
    node = shape.element
    tag = node.tag
    if tag == qn("p:grpSp"):
        return ("group", tuple(native_content(child) for child in shape.shapes))
    if shape.has_chart:
        chart = shape.chart.part
        embedded = tuple((rel.reltype, rel.target_ref if rel.is_external else rel.target_part.blob)
                         for rel in chart.rels.values() if rel.reltype == RT.PACKAGE or rel.is_external)
        return ("chart", chart.blob, embedded)
    if shape.has_table:
        rows = tuple(tuple((cell.text, cell.is_spanned, cell.span_width, cell.span_height) for cell in row.cells)
                     for row in shape.table.rows)
        return ("table", rows)
    texts = paragraphs(shape)
    if shape.is_placeholder and shape.has_text_frame and not texts and tag == qn("p:sp"):
        return None
    if tag == qn("p:sp") and (shape.is_placeholder or node.xpath("./p:nvSpPr/p:cNvSpPr[@txBox='1']")
                               or not node.xpath("./p:spPr/a:prstGeom | ./p:spPr/a:custGeom")):
        kind = "text"
    else:
        kind = tag.split("}")[-1]
    geometry = tuple(xml_value(e) for e in node.iter(qn("a:prstGeom"), qn("a:custGeom"),
                                                     qn("a:headEnd"), qn("a:tailEnd"), qn("a:srcRect")))
    refs = []
    for element in node.iter():
        for attr, rid in element.attrib.items():
            if attr in (qn("r:embed"), qn("r:link"), qn("r:id")):
                rel = shape.part.rels[rid]
                if rel.is_external:
                    refs.append((rel.reltype, rel.target_ref))
                elif rel.reltype != RT.SLIDE:
                    refs.append((rel.reltype, rel.target_part.blob))
    return (kind, texts, () if kind == "text" else geometry, tuple(refs))


def content_difference(old, new, plan, origin):
    omitted = {int(n) for n in plan.get("omit", [])}
    expected = [(s, native_content(s)) for s in old.shapes if s.shape_id not in omitted]
    for entry in plan.get("captions", []):
        expected.append((None, ("text", (" ".join(entry["text"].split()),), (), ())))
    for entry in plan.get("add_from", []):
        shape = donor_shape(entry, origin)
        expected.append((shape, native_content(shape)))
    remaining = [(s, native_content(s)) for s in new.shapes]
    remaining = [(s, value) for s, value in remaining if value is not None]
    target_count = len(remaining)
    missing = []
    def describe(shape, value):
        return {"id": shape.shape_id if shape is not None else None,
                "name": shape.name if shape is not None else "requested caption",
                "kind": value[0], "text": list(value[1]) if value[0] == "text" else None}
    for shape, value in expected:
        if value is None:
            continue
        index = next((i for i, (_, actual) in enumerate(remaining) if actual == value), None)
        if index is None:
            missing.append(describe(shape, value))
        else:
            remaining.pop(index)
    return {"expected_count": sum(value is not None for _, value in expected), "target_count": target_count,
            "missing": missing, "unexpected": [describe(s, value) for s, value in remaining]}
