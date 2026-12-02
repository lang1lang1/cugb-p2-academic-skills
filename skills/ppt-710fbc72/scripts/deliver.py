"""Adapt a source deck, render its final file, audit the active template and emit the case result."""
import argparse
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from audit_deck import audit
from case_result import finish
from deck import read, save
from render_deck import render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "template", "plan", "case", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--filename")
    parser.add_argument("--fields", type=Path)
    parser.add_argument("--workorder", type=Path, help="Original instruction file, defaults to case workorder or task.md")
    parser.add_argument("--pdftoppm", type=Path)
    args = parser.parse_args()
    case = read(args.case)
    names = [name for name in case.get("expected_artifacts", []) if isinstance(name, str) and name.endswith(".pptx")]
    filename = args.filename or (names[0] if len(names) == 1 else "presentation.pptx")
    root = args.out
    root.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).with_name("adapt_deck.py")
    order_ref = case.get("workorder")
    default_order = (args.case if isinstance(order_ref, dict) else
                     args.case.parent / (order_ref or "artifacts/slide-workorder.json"))
    workorder = args.workorder or (default_order if default_order.is_file() else args.case.parent / "task.md")
    scope_args = ["--workorder", str(workorder)] if workorder.is_file() else []
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), "--source", str(args.source),
                    "--template", str(args.template), "--plan", str(args.plan), "--out", str(root),
                    "--filename", filename, *scope_args], check=True)
    output = root / filename
    fields = read(args.fields) if args.fields else {}
    limits = list(fields.get("exceptions", []))
    try:
        count = render(output, root, poppler=args.pdftoppm)
        exports = [output.with_suffix(".pdf").name] + [f"slide-{i:02}.png" for i in range(1, count + 1)]
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        limits.append({"stage": "render", "issue": str(error)})
        exports = []
    report = audit(SimpleNamespace(deck=output, template=args.template, preserve_native=args.source, plan=args.plan,
                                   workorder=workorder if scope_args else None,
                                   renders=root if exports else None, before=None, expect_changed=None,
                                   expect_slides=None, expect_seconds=None))
    pages = read(root / "page-evidence.json")["pages"]
    for page in pages:
        if not page["sources"]:
            report["issues"].append({"slide": page["slide"], "issue": "page has no original source locator"})
    save(root / "deck-audit.json", report)
    limits.extend(report["issues"])
    if len(limits) > len(fields.get("exceptions", [])):
        fields["status"] = "partial"
    fields["exceptions"] = limits
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as scratch:
        field_path = Path(scratch) / "result-fields.json"
        save(field_path, fields)
        result = finish(SimpleNamespace(case=args.case, out=root, source=filename, export=exports,
                                        evidence="page-evidence.json", record=["changes.json"],
                                        audit=["deck-audit.json"], fields=field_path))
    return result or int(bool(report["issues"]) or not exports)


if __name__ == "__main__":
    raise SystemExit(main())
