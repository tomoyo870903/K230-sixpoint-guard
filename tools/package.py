"""Offline, deterministic candidate builder. Never opens a serial or SD device."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / "_model_inspect_train"
MODEL = "best_OCR_RLNet_can2_5.0s_20261124194845.kmodel"
ASSETS = {
    "mp_deployment_source/" + n for n in ("deploy_config.json", "dict.txt", MODEL)
}
EXAMPLES = {"ocrrec_image.py", "ocr_video.py"}
MODULES = (
    "__init__",
    "contracts",
    "session",
    "mapping",
    "settings",
    "recognition",
    "timing",
    "arbiter",
    "panel",
    "controller",
    "board",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def assets(source: Path, lock: Path) -> dict[str, bytes]:
    manifest = json.loads(lock.read_text(encoding="utf-8-sig"))
    if manifest["source"] != "../_model_inspect_train":
        raise ValueError("incorrect asset source")
    expected = ASSETS | EXAMPLES
    result: dict[str, bytes] = {}
    seen: set[str] = set()
    for row in manifest["files"]:
        name = row["path"]
        if name not in expected or name in seen or row["deploy"] != (name in ASSETS):
            raise ValueError("unexpected or duplicate asset")
        seen.add(name)
        data = (source / name).read_bytes()
        if len(data) != row["size"] or sha(data) != row["sha256"]:
            raise ValueError("asset mismatch: " + name)
        if name in ASSETS:
            result[name] = data
    if seen != expected:
        raise ValueError("missing asset")
    cfg = json.loads(result["mp_deployment_source/deploy_config.json"])
    if (
        cfg["kmodel_path"],
        cfg["chip_type"],
        cfg["model_type"],
        cfg["nncase_version"],
        cfg["img_size"],
        cfg["inference_width"],
        cfg["inference_height"],
        cfg["fixed_length"],
    ) != (MODEL, "k230", "OCR_RLNet", "2.11.0", [416, 64], 416, 64, False):
        raise ValueError("unexpected deployment config")
    return result


def build() -> bytes:
    files = assets(SOURCE, ROOT / "assets.lock.json")
    for name in MODULES:
        relative = "sixpoint/" + name + ".py"
        files[relative] = (ROOT / relative).read_bytes()
    for name in ("launch.py", "DEPLOY.md", "assets.lock.json"):
        files[name] = (ROOT / name).read_bytes()
    files["SHA256SUMS"] = "".join(
        sha(data) + "  " + name + "\n" for name, data in sorted(files.items())
    ).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo("sixpoint_app/" + name, (2026, 1, 1, 0, 0, 0))
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


def verify(blob: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        prefix = "sixpoint_app/"
        expected = (
            ASSETS
            | {"sixpoint/" + m + ".py" for m in MODULES}
            | {"launch.py", "DEPLOY.md", "assets.lock.json", "SHA256SUMS"}
        )
        if sorted(archive.namelist()) != sorted(prefix + n for n in expected):
            raise ValueError("unexpected package members")
        checks = "".join(
            sha(archive.read(prefix + n)) + "  " + n + "\n"
            for n in sorted(expected - {"SHA256SUMS"})
        )
        if checks.encode() != archive.read(prefix + "SHA256SUMS"):
            raise ValueError("invalid package checksums")
        for n, data in assets(SOURCE, ROOT / "assets.lock.json").items():
            if archive.read(prefix + n) != data:
                raise ValueError("archived asset differs from source")


def main() -> None:
    blob = build()
    verify(blob)
    path = ROOT / "dist" / "sixpoint-candidate.zip"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(blob)
    print(path.name, len(blob), sha(blob))


if __name__ == "__main__":
    main()
