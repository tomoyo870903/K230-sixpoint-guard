"""Build a reproducible source archive from git-tracked files.

Tracked files are exactly what the repository publishes, so photographs,
virtual environments, caches and build outputs never enter the archive.
"""

import hashlib
import io
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "sixpoint-source.zip"


def tracked_files() -> list[Path]:
    try:
        raw = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit("not a git checkout or git unavailable") from exc
    names = [n for n in raw.decode("utf-8").split("\0") if n]
    if not names:
        raise SystemExit("no tracked files; commit something first")
    return [ROOT / n for n in sorted(names)]


def build() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for path in tracked_files():
            data = path.read_bytes()
            info = zipfile.ZipInfo(
                "k230-sixpoint/" + path.relative_to(ROOT).as_posix(),
                (2026, 1, 1, 0, 0, 0),
            )
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


def main() -> int:
    blob = build()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(blob)
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        if archive.testzip() is not None:
            raise SystemExit("archive verification failed")
        count = len(archive.namelist())
    print(
        f"{OUT.name} {count} files {len(blob)} bytes {hashlib.sha256(blob).hexdigest()}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
