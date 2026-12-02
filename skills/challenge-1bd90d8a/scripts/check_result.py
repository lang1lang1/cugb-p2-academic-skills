#!/usr/bin/env python3
"""Check the original case contract and output file references before delivery."""
import argparse
import json
from pathlib import Path


ARTIFACT_FIELDS = ("editable_source", "export_artifact")
FORMATS = {".svg", ".png", ".jpg", ".jpeg", ".pdf", ".pptx", ".drawio", ".json", ".csv", ".md"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def references(value):
    if isinstance(value, str) and Path(value).suffix.lower() in FORMATS and "://" not in value:
        yield value
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from references(child)


def check(case, result, root):
    contract = case["output_contract"]
    required = contract if isinstance(contract, list) else contract.get("required", contract.get("fields", []))
    issues = [f"missing root field: {key}" for key in required if isinstance(key, str) and key not in result]
    for key in ("case_id", "output_contract"):
        if result.get(key) != case[key]:
            issues.append(f"preserve original {key}")
    names = list(case.get("expected_artifacts", []))
    if isinstance(contract, dict):
        names += contract.get("artifacts", [])
    for key in ARTIFACT_FIELDS:
        names.extend(references(result.get(key)))
    for name in dict.fromkeys(names):
        file = (root / name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or not file.stat().st_size:
            issues.append(f"missing or invalid output artifact: {name}")
    return {"case_id": case["case_id"], "output_references_checked": len(set(names)), "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    report = check(read(args.case), read(args.result), args.result.resolve().parent)
    print(json.dumps(report, ensure_ascii=False))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
