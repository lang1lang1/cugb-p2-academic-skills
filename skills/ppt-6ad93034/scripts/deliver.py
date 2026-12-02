"""Apply a plan to a source or template and return the actual rendered, audited case result."""
import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from pptx import Presentation
from pptx.exc import PackageNotFoundError
from audit_deck import audit
from case_result import finish
from deck import read, save, write_deck
from render_deck import render
from verify_sources import verify


def check_edits(diff, changes, issues):
    expected, expected_notes = set(), set()
    for item in changes:
        if item["kind"] == "notes":
            if item["before"] != item["after"]:
                expected_notes.add(item["slide"])
        else:
            expected.add((item["slide"], item["shape_id"]))
    actual = {(s["slide"], shape["shape"]) for s in diff["changed_slides"] for shape in s["shapes"]}
    if expected != actual:
        issues.append({"issue": "saved object diff differs from edit plan", "expected": sorted(expected), "observed": sorted(actual)})
    if set(diff["changed_notes_slides"]) != expected_notes:
        issues.append({"issue": "saved notes diff differs from edit plan"})
    if not diff["same_masters_layouts_themes"] or diff["package"]["removed"] or diff["source_slide_count"] != diff["target_slide_count"]:
        issues.append({"issue": "local edit altered a master, layout, theme, original package member or slide count"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["edit", "build"])
    for key in ("case", "plan", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    for key in ("source", "template", "fields", "pdftoppm"):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--filename")
    args = parser.parse_args()
    if args.mode == "edit" and (not args.source or args.template):
        parser.error("edit takes --source pointing to the original deck; build accepts --template")
    case = read(args.case)
    workorder = case.get("workorder", "artifacts/slide-workorder.json")
    if isinstance(workorder, str):
        workorder_path = args.case.parent / workorder
        workorder = read(workorder_path) if workorder_path.is_file() and workorder_path.suffix == ".json" else {}
    names = list(dict.fromkeys(n for n in [*case.get("expected_artifacts", []), *workorder.get("required_outputs", [])]
                               if isinstance(n, str) and n.lower().endswith(".pptx")))
    filename = args.filename or (names[0] if len(names) == 1 else "presentation.pptx")
    out = args.out
    output = out / filename
    try:
        plan = read(args.plan)
        pages, changes = write_deck(args.mode, args.plan, out, filename, args.source, args.template)
    except (OSError, ValueError, KeyError, IndexError, TypeError, PackageNotFoundError) as error:
        out.mkdir(parents=True, exist_ok=True)
        fields = read(args.fields) if args.fields else {}
        fields.update(status="failed", editable_source=None, export_artifact={}, content_map=[],
                      exceptions=[*fields.get("exceptions", []), {"stage": args.mode, "issue": str(error)}])
        with TemporaryDirectory() as temporary:
            data = Path(temporary) / "fields.json"
            save(data, fields)
            finish(SimpleNamespace(case=args.case, out=out, source=None, export=[], evidence=None,
                                   record=[], audit=[], fields=data))
        return 1
    exports, render_issues = [], []
    try:
        count = render(output, out, args.pdftoppm)
        exports = [output.with_suffix(".pdf").name] + [f"slide-{n:02}.png" for n in range(1, count + 1)]
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        render_issues.append({"stage": "render", "issue": str(error)})
    report = audit(SimpleNamespace(deck=output, before=args.source if args.mode == "edit" else None,
                                   template=args.template, expect_changed=None, preserve_native=None,
                                   expect_slides=plan.get("expected_slides"), expect_seconds=plan.get("duration_seconds"),
                                   renders=out if exports else None))
    issues = report["issues"]
    issues.extend(render_issues)
    if args.mode == "edit":
        check_edits(report["edit"], changes, issues)
    saved = Presentation(output)
    report["source_checks"], source_issues = verify(saved, pages, args.case.parent)
    issues.extend(source_issues)
    if not report["slide_count"] or set(range(1, len(saved.slides) + 1)) != {p["slide"] for p in pages}:
        issues.append({"issue": "evidence map omits one or more saved slides"})
    pdf_pages = report.get("pdf_text", {}).get("pages", [])
    if pdf_pages:
        for change in changes:
            if change["kind"] in ("caption", "text", "replace", "rewrite"):
                if change["slide"] > len(pdf_pages):
                    continue
                visible = pdf_pages[change["slide"] - 1]["native_text_found_in_shape_box"].get(str(change["shape_id"]))
                if visible is False:
                    issues.append({"slide": change["slide"], "shape_id": change["shape_id"],
                                   "issue": "edited text not recovered inside its shape in the exported PDF; inspect this page"})
    save(out / "deck-audit.json", report)
    if args.plan.resolve() != (out / "applied-plan.json").resolve():
        shutil.copyfile(args.plan, out / "applied-plan.json")
    version = {"mode": args.mode, "base": str(args.source) if args.source else None,
               "template": str(args.template) if args.template else None, "plan": "applied-plan.json",
               "plan_asset_directory": str(args.plan.resolve().parent), "editable_output": filename, "exports": exports,
               "page_diff": "deck-audit.json", "changes": "changes.json"}
    save(out / "version.json", version)
    fields = read(args.fields) if args.fields else {}
    fields["exceptions"] = list(fields.get("exceptions", [])) + issues
    if issues:
        fields["status"] = "partial"
    with TemporaryDirectory() as temporary:
        data = Path(temporary) / "fields.json"
        save(data, fields)
        result = finish(SimpleNamespace(case=args.case, out=out, source=filename, export=exports,
                                        evidence="page-evidence.json", record=["changes.json", "version.json"],
                                        audit=["deck-audit.json"], fields=data))
    return result or int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
