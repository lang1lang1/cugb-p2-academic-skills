"""Build a case presentation from an authored plan. Attach observations after viewing its renders."""
import argparse
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from audit_deck import audit
from case_result import finish
from deck import edit_deck, export_talk, make_deck, read, save
from render_deck import render


def review_pages(review, count):
    items = review.get("pages", [])
    if sorted(p.get("slide", 0) for p in items) != list(range(1, count + 1)):
        raise ValueError("visual review must cover each final slide exactly once")
    return [{"slide": p["slide"], "issue": p.get("observation") or "missing visual observation"}
            for p in items if p.get("verdict") != "pass" or not (p.get("observation") or "").strip()]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--input", type=Path, default=Path("/input"))
    cli.add_argument("--out", type=Path, default=Path("/app/output"))
    cli.add_argument("--review", type=Path, help="attach the visual review to existing artifacts")
    a = cli.parse_args()
    plan, root, out = read(a.plan), a.input.resolve(), a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    name = plan.get("filename", "deck.pptx")
    if Path(name).name != name or Path(name).suffix.lower() != ".pptx":
        cli.error("filename must be a PPTX basename")
    native, evidence, audit_file = out / name, out / "page-evidence.json", out / "deck-audit.json"
    template = root / plan["template"] if plan.get("template") else None
    source = root / plan["source_deck"] if plan.get("source_deck") else None
    register = SimpleNamespace(case=root / "case.json", out=out, source=None, export=[], evidence=None,
                               record=[], audit=[], fields=None)
    fields = dict(plan.get("result_fields", {}))
    field_file = a.plan.with_name(a.plan.stem + ".result-fields.json")

    def write_result(issues):
        sidecar = {**fields, "exceptions": [*fields.get("exceptions", []), *issues]}
        if issues:
            sidecar["status"] = "partial"
        save(field_file, sidecar)
        register.fields = field_file
        if evidence.is_file():
            register.evidence = evidence.name
        if native.is_file():
            register.source = name
        register.export = [p.name for p in [native.with_suffix(".pdf"), *sorted(out.glob("slide-*.png"))] if p.is_file()]
        register.record = [n for n in ["changes.json", "render-record.json"] if (out / n).is_file()]
        register.audit = [n for n in ["deck-audit.json", "visual-review.json"] if (out / n).is_file()]
        return finish(register)

    try:
        if a.review:
            report = read(audit_file)
            observations = read(a.review)
            issues = review_pages(observations, report["slide_count"])
            save(out / "visual-review.json", observations)
            return int(bool(write_result(issues) or issues))
        start = time.monotonic()
        (out / "visual-review.json").unlink(missing_ok=True)
        if "edits" in plan:
            deck, mapping, changes = edit_deck(plan, source, a.plan.parent)
        else:
            deck, mapping, changes = make_deck(plan, template, source, a.plan.parent, root)
        deck.save(native)
        for old in [native.with_suffix(".pdf"), *out.glob("slide-*.png"), audit_file,
                    out / "render-record.json", out / "visual-review.json"]:
            old.unlink(missing_ok=True)
        save(evidence, {"pages": mapping})
        save(out / "presentation-plan.json", plan)
        save(out / "changes.json", changes)
        export_talk(deck, plan, out)
        write_result([{"issue": "native deck saved; current build awaits render and review"}])
        render(native, out)
        report = audit(SimpleNamespace(deck=native, template=template, before=source if "edits" in plan else None,
                       preserve_native=None, expect_changed=plan.get("expect_changed"),
                       expect_slides=plan.get("expected_slides"), expect_seconds=plan.get("duration_seconds"),
                       renders=out, evidence=evidence, material_dir=root))
        report.update(template=plan.get("template"), build_render_audit_seconds=round(time.monotonic() - start, 2))
        save(audit_file, report)
        write_result([{"issue": "inspect the final PNGs and attach the per-page visual review"}])
        print(f"Inspect {len(deck.slides)} final slide PNGs in {out}. Then rerun with --review FILE.")
        return int(bool(report["issues"]))
    except Exception as error:
        write_result([{"issue": f"{type(error).__name__}: {error}"}])
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
