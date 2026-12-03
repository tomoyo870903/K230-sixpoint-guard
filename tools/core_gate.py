"""Fail closed on missing/empty/incomplete branch data; never average modules."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ("sixpoint/timing.py", "sixpoint/arbiter.py", "sixpoint/contracts.py")


def check(report: Path) -> list[str]:
    data = json.loads(report.read_bytes())
    if data["meta"].get("branch_coverage") is not True:
        raise ValueError("branch measurement disabled")
    files = {str(k).replace("\\", "/"): v for k, v in data["files"].items()}
    lines = []
    for path in CORE:
        record = files[path]
        summary = record["summary"]
        total, covered = summary["num_branches"], summary["covered_branches"]
        if (
            total <= 0
            or covered != total
            or summary["missing_branches"] != 0
            or record["missing_branches"]
            or not record["executed_branches"]
        ):
            raise ValueError(
                f"{path}: {covered}/{total} missing={record['missing_branches']}"
            )
        lines.append(f"{path}: {covered}/{total} branches (100%)")
    return lines


if __name__ == "__main__":
    print(
        "\n".join(
            check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "coverage.json")
        )
    )
