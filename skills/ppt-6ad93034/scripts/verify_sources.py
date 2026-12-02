"""Resolve slide evidence against the supplied materials and the saved native table cells."""
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

from deck import find_shape


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@lru_cache(maxsize=64)
def source_page(path, page):
    if path.suffix.lower() != ".pdf":
        if path.suffix.lower() in (".txt", ".md", ".csv", ".tsv", ".json"):
            return path.read_text(encoding="utf-8-sig")
        raise ValueError("text lookup unavailable for this source format")
    if not isinstance(page, int) or page < 1:
        raise ValueError("provide a 1-based physical pdf_page for text / cell checks")
    tool = shutil.which("pdftotext")
    if not tool:
        raise ValueError("pdftotext unavailable for source lookup")
    run = subprocess.run([tool, "-f", str(page), "-l", str(page), "-layout", "-enc", "UTF-8",
                          str(path), "-"], capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.decode("utf-8", "replace").strip())
    return run.stdout.decode("utf-8")


def verify(deck, pages, case_root):
    checks, issues = [], []
    for page in pages:
        number = page["slide"]
        if not page.get("sources"):
            issues.append({"slide": number, "issue": "no source locator"})
        for source in page.get("sources", []):
            if not isinstance(source, dict):
                issues.append({"slide": number, "issue": "cite material and locator as separate fields"})
                continue
            material, locator = source.get("material", ""), source.get("locator", "")
            path = Path(case_root) / material
            check = {"slide": number, "material": material, "locator": locator, "file_found": path.is_file()}
            checks.append(check)
            if not check["file_found"] or not locator:
                issues.append({**check, "issue": "source file or locator missing"})
                continue
            anchors = source.get("anchors", [])
            rows = source.get("table_rows", [])
            points = source.get("chart_points", [])
            if not anchors and not rows and not points:
                check["checked"] = "file and locator supplied"
                continue
            try:
                check["pdf_page"] = source.get("pdf_page")
                text = norm(source_page(path, source.get("pdf_page")))
                check["anchors"] = []
                for anchor in anchors:
                    found = bool(norm(anchor)) and norm(anchor) in text
                    check["anchors"].append({"text": anchor, "found": found})
                    if not found:
                        issues.append({"slide": number, "material": material, "issue": f"source anchor missing: {anchor}"})
                for row in rows:
                    shape = find_shape(deck.slides[number - 1], row["shape_id"])
                    ri, ci = row["row"], row["columns"]
                    if not shape.has_table or not 1 <= ri <= len(shape.table.rows) or not ci or not all(
                            1 <= c <= len(shape.table.columns) for c in ci):
                        raise ValueError("invalid native table row/column binding")
                    values = [shape.table.cell(ri - 1, c - 1).text for c in ci]
                    excerpt = norm(row["anchor"])
                    rest = excerpt
                    found = bool(excerpt) and excerpt in text
                    for value in values:
                        token = norm(value)
                        match = re.search(r"(?<![\w.])" + re.escape(token) + r"(?![\w.])", rest)
                        if not token or not match:
                            found = False
                            break
                        rest = rest[match.end():]
                    check.setdefault("table_rows", []).append({**row, "native_values": values, "match": found})
                    if not found:
                        issues.append({"slide": number, "shape_id": shape.shape_id, "row": ri,
                                       "issue": "saved cells do not match the cited source row"})
                for binding in points:
                    shape = find_shape(deck.slides[number - 1], binding["shape_id"])
                    si, pi = binding["series"], binding["point"]
                    if not shape.has_chart or not 1 <= si <= len(shape.chart.series):
                        raise ValueError("invalid native chart series binding")
                    series = shape.chart.series[si - 1]
                    if not 1 <= pi <= len(series.values):
                        raise ValueError("invalid native chart point binding")
                    value = series.values[pi - 1]
                    quote = norm(binding["anchor"])
                    token = binding["printed"]
                    found = (value is not None and float(token) == value and quote in text and
                             bool(re.search(r"(?<![\w.])" + re.escape(token) + r"(?![\w.])", quote)))
                    check.setdefault("chart_points", []).append({**binding, "native_value": value,
                                                                  "series_name": series.name, "match": found})
                    if not found:
                        issues.append({"slide": number, "shape_id": shape.shape_id, "series": si, "point": pi,
                                       "issue": "saved chart point differs from the cited source value"})
            except (OSError, ValueError, KeyError, IndexError) as error:
                issues.append({"slide": number, "material": material, "issue": str(error)})
    return checks, issues
