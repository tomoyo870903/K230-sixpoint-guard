"""One command on the host. Preserve every gate's log, versions and exit code."""

import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone

from tools.package import ROOT


def main() -> int:
    out = ROOT / "evidence" / "gates"
    out.mkdir(parents=True, exist_ok=True)
    gates = {
        "pytest": [
            "pytest",
            "-q",
            "--strict-markers",
            "--cov=sixpoint",
            "--cov-branch",
            "--cov-report=term-missing",
            "--cov-report=json:coverage.json",
        ],
        "mypy": ["mypy", "--strict", "."],
        "ruff": ["ruff", "check", "."],
        "format": ["ruff", "format", "--check", "."],
        "core": ["tools.core_gate"],
        "package": ["tools.package"],
    }
    rows: list[dict[str, object]] = []
    for name, args in gates.items():
        if name in ("core", "package") and any(r["exit"] != 0 for r in rows):
            rows.append({"gate": name, "exit": None, "reason": "upstream gate failed"})
            continue
        command = [sys.executable, "-m", *args]
        r = subprocess.run(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        (out / (name + ".log")).write_bytes(r.stdout)
        print(name, r.returncode, flush=True)
        rows.append(
            {
                "gate": name,
                "command": ["python", "-m", *args],
                "exit": r.returncode,
                "log": name + ".log",
            }
        )
    versions = {
        n: importlib.metadata.version(n)
        for n in ("pytest", "coverage", "pytest-cov", "mypy", "ruff", "Pillow")
    }
    report = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "os": platform.platform(),
        "versions": versions,
        "gates": rows,
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return int(any(r["exit"] != 0 for r in rows))


if __name__ == "__main__":
    sys.exit(main())
