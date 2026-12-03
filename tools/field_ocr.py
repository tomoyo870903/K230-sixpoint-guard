"""Blind PC probe. Run in an isolated directory; some native simulators write scratch files."""

import argparse
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import sys
import sysconfig
from pathlib import Path
from typing import Protocol, cast

from PIL import Image

from sixpoint.recognition import assets, parse, quality


class TensorArray(Protocol):
    shape: tuple[int, ...]
    dtype: object

    def copy(self) -> "TensorArray": ...
    def reshape(self, shape: tuple[int, ...]) -> "TensorArray": ...
    def tobytes(self) -> bytes: ...
    def tolist(self) -> list[list[float]]: ...


class Tensor(Protocol):
    def to_numpy(self) -> TensorArray: ...


class TensorFactory(Protocol):
    def from_numpy(self, arr: TensorArray) -> Tensor: ...


class Simulator(Protocol):
    def load_model(self, model: bytes) -> None: ...
    def set_input_tensor(self, index: int, t: Tensor) -> None: ...
    def run(self) -> None: ...
    def get_input_shape(self, index: int) -> list[int]: ...
    def get_output_tensor(self, index: int) -> Tensor: ...


class Runtime(Protocol):
    RuntimeTensor: TensorFactory

    def Simulator(self) -> Simulator: ...


class Arrays(Protocol):
    def frombuffer(self, data: bytes, dtype: str) -> TensorArray: ...


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(
    crop: Image.Image, size_in: tuple[int, int] = (416, 64)
) -> tuple[bytes, str | None]:
    w, h = crop.size
    model_w, model_h = size_in
    ratio = min(model_w / w, model_h / h)
    size = (int(w * ratio), int(h * ratio))
    if min(size) == 0:
        raise ValueError("empty scaled input")
    # Fixed half-pixel bilinear approximation to AI2D, black padding right/bottom.
    padded = Image.new("RGB", (model_w, model_h))
    padded.paste(crop.resize(size, Image.Resampling.BILINEAR), (0, 0))
    planar = b"".join(channel.tobytes() for channel in padded.split())
    data = crop.tobytes()
    rows = []
    for y in range(0, h, max(1, (h + 15) // 16)):
        row = []
        for x in range(0, w, max(1, (w + 63) // 64)):
            off = (y * w + x) * 3
            r, g, b = data[off : off + 3]
            row.append((77 * r + 150 * g + 29 * b) // 256)
        rows.append(row)
    return planar, quality(rows)


def ctc(rows: list[list[float]], chars: dict[int, str]) -> str:
    if not rows or any(len(row) != len(chars) for row in rows):
        raise ValueError("unexpected output classes")
    prev = -1
    text = ""
    for row in rows:
        idx = max(range(len(row)), key=row.__getitem__)
        if idx != len(chars) - 1 and idx != prev:
            text += chars[idx]
        prev = idx
    return text


def probe(frame: Path, frozen: Path, frozen_sha: str, root: Path, out: Path) -> None:
    freeze_bytes = frozen.read_bytes()
    if sha(freeze_bytes) != frozen_sha:
        raise ValueError("freeze hash mismatch")
    spec = json.loads(freeze_bytes)
    frame_hash = sha(frame.read_bytes())
    if (
        spec["schema"] != "qa.field-roi.v1"
        or spec["status"] != "frozen"
        or frame_hash != spec["source_sha256"]
    ):
        raise ValueError("unreviewed or wrong input")
    with Image.open(frame) as im:
        rgb = im.convert("RGB")
    if list(rgb.size) != spec["source_size"]:
        raise ValueError("invalid source size")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(
            "use an empty result directory; previous blind outputs are immutable"
        )
    model, chars, size = assets(str(root))
    model_w, model_h = size
    model_bytes = Path(model).read_bytes()
    versions = {
        pkg: importlib.metadata.version(pkg)
        for pkg in ("nncase", "nncase-kpu", "numpy", "Pillow")
    }
    if versions["nncase"] != "2.11.0" or versions["nncase-kpu"] != "2.11.0":
        raise ValueError("incompatible simulator")
    # Simulator/RuntimeTensor are the same native classes exported by nncase.__init__;
    # inference needs no compiler, .NET initialization or model conversion.
    site = sysconfig.get_path("purelib")
    os.environ["PATH"] = site + os.pathsep + os.environ.get("PATH", "")
    rt = cast(Runtime, importlib.import_module("_nncase"))
    np = cast(Arrays, importlib.import_module("numpy"))
    sim = rt.Simulator()
    sim.load_model(model_bytes)
    if list(sim.get_input_shape(0)) != [1, 3, model_h, model_w]:
        raise ValueError("unexpected simulator input")
    out.mkdir(parents=True, exist_ok=True)
    points: list[dict[str, object]] = []
    summary = {
        "environment": platform.platform(),
        "python": sys.version,
        "versions": versions,
        "backend": "_nncase.Simulator",
        "input_layout": "RGB NCHW uint8; Pillow bilinear upper-left letterbox; no external normalization",
        "model_sha256": sha(model_bytes),
        "dictionary_sha256": sha((root / "dict.txt").read_bytes()),
        "config_sha256": sha((root / "deploy_config.json").read_bytes()),
        "source_sha256": frame_hash,
        "freeze_sha256": frozen_sha,
        "points": points,
    }
    seen: set[int] = set()
    for point in spec["points"]:
        n = point["point"]
        if n not in range(1, 7) or n in seen:
            raise ValueError("invalid point ids")
        seen.add(n)
        if point["review_status"] != "frozen" or point["roi"] is None:
            points.append({"point": n, "status": "unmapped"})
            continue
        x, y, r, b = point["roi"]
        if not (0 <= x < r <= rgb.width and 0 <= y < b <= rgb.height):
            raise ValueError("invalid frozen box")
        crop = rgb.crop((x, y, r, b))
        data, reason = prepare(crop, (model_w, model_h))
        a = np.frombuffer(data, "uint8").copy().reshape((1, 3, model_h, model_w))
        sim.set_input_tensor(0, rt.RuntimeTensor.from_numpy(a))
        sim.run()
        output = sim.get_output_tensor(0).to_numpy()
        output_bytes = output.tobytes()
        filename = "point-" + str(n) + ".tensor.bin"
        (out / filename).write_bytes(output_bytes)
        if (
            len(output.shape) != 3
            or output.shape[-1] != len(chars)
            or 1 not in output.shape[:2]
        ):
            raise ValueError("invalid CTC output")
        raw = ctc(output.reshape((-1, len(chars))).tolist(), chars)
        read = parse(raw, reason)
        points.append(
            {
                "point": n,
                "roi": point["roi"],
                "status": "decoded" if read.text is not None else "unreadable",
                "crop_rgb_sha256": sha(crop.tobytes()),
                "input_sha256": sha(data),
                "output": filename,
                "output_dtype": str(output.dtype),
                "output_shape": list(output.shape),
                "output_sha256": sha(output_bytes),
                "decoded": raw,
                "text": read.text,
                "reason": read.reason,
            }
        )
        (out / "results.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if seen != set(range(1, 7)):
        raise ValueError("incomplete point inventory")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("frame", "frozen", "assets", "out"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--freeze-sha", required=True)
    args = parser.parse_args()
    probe(args.frame, args.frozen, args.freeze_sha, args.assets, args.out)


if __name__ == "__main__":
    main()
