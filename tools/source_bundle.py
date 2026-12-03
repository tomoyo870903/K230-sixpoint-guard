"""Assemble the separate host development kit, never an SD-card artifact."""

import json
import zipfile
from pathlib import Path

from tools.package import ROOT, SOURCE, assets


def build(output: Path) -> int:
    assets(SOURCE, ROOT / "assets.lock.json")
    listed = [
        p
        for d in (
            "sixpoint",
            "stubs",
            "tests",
            "tools",
            "docs",
            "fixtures",
            "field",
            "evidence",
        )
        for p in (ROOT / d).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    ]
    listed += [
        p
        for p in ROOT.iterdir()
        if p.is_file()
        and (
            p.suffix in (".py", ".md", ".toml")
            or p.name in ("assets.lock.json", "requirements-lock.txt", "coverage.json")
        )
    ]
    entries = {"k230-sixpoint/" + p.relative_to(ROOT).as_posix(): p for p in listed}
    for row in json.loads((ROOT / "assets.lock.json").read_bytes())["files"]:
        name = row["path"]
        entries["_model_inspect_train/" + name] = SOURCE / name
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w") as z:
        for name, path in sorted(entries.items()):
            z.writestr(
                zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)),
                path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    with zipfile.ZipFile(output) as z:
        if z.testzip() is not None or set(z.namelist()) != set(entries):
            raise ValueError("development archive verification failed")
    return len(entries)


if __name__ == "__main__":
    print("verified files:", build(ROOT / "dist" / "sixpoint-development.zip"))
