import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from sixpoint.contracts import Box, Frame
from sixpoint.recognition import BoardRecognizer, assets, parse, quality
from tools.field_ocr import ctc, prepare, probe, sha

ROOT = Path(__file__).resolve().parents[2] / "_model_inspect_train/mp_deployment_source"


@pytest.mark.parametrize(
    ("raw", "numeric"),
    [
        ("5.11mm", "5.11"),
        ("0.42mm", "0.42"),
        ("-18.57mm", "-18.57"),
        ("-88.70mm", "-88.70"),
        ("3.84", "3.84"),
        ("4.44m", "4.44"),
        ("-0.00", "-0.00"),
        ("+001.00", "+001.00"),
    ],
)
def test_numeric(raw: str, numeric: str) -> None:
    r = parse(raw, None)
    assert (r.raw, r.text, r.reason) == (raw, numeric, None)
    assert r.value is not None
    if raw == "-88.70mm":
        assert r.value == (-1, "88", "7") and r.text == "-88.70"


@pytest.mark.parametrize(
    "raw",
    [
        "4O.4mm",
        "1m2",
        "一",
        "NaN",
        "1.2.3",
        "1e4",
        "٣",
        " 42",
        "42 ",
        "−7",
        "42mmm",
        "",
        "mm",
        "--9",
        ".1",
        "2.",
    ],
)
def test_no_repair(raw: str) -> None:
    r = parse(raw, None)
    assert (r.raw, r.text, r.reason) == (raw, None, "invalid numeric text")


def test_pixels_independent_of_text() -> None:
    for rows in (
        [],
        [[0]],
        [[12] * 9] * 5,
        [[255] * 9] * 5,
        [[i * 8 for i in range(9)]] * 5,
        [[0] * 4 + [255] * 5] * 5,
    ):
        why = quality(rows)
        assert why is not None
        assert parse("105", why).text is None
    assert quality([[220, 200, 40, 185, 220]] * 4) is None
    assert parse("105", None).text == "105"


def test_asset_order_and_rejection(tmp_path: Path) -> None:
    for name in ("deploy_config.json", "dict.txt"):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    model, d, size = assets(str(tmp_path))
    assert size == [416, 64]
    assert (
        Path(model).name
        == json.loads((ROOT / "deploy_config.json").read_text())["kmodel_path"]
    )
    assert list(d.values()) == (ROOT / "dict.txt").read_bytes().decode().split("\n")
    cfg = json.loads((tmp_path / "deploy_config.json").read_text())
    # A retrained model may use another input size; that alone must be accepted.
    (tmp_path / "deploy_config.json").write_text(
        json.dumps({**cfg, "img_size": [320, 48]})
    )
    assert assets(str(tmp_path))[2] == [320, 48]
    (tmp_path / "deploy_config.json").write_text(json.dumps(cfg))
    for k, v in [
        ("img_size", [0, 64]),
        ("img_size", "416x64"),
        ("nncase_version", "8.0.0"),
        ("fixed_length", True),
        ("kmodel_path", "../bad.kmodel"),
    ]:
        (tmp_path / "deploy_config.json").write_text(json.dumps({**cfg, k: v}))
        with pytest.raises(ValueError):
            assets(str(tmp_path))


class Array:
    dtype = 66

    def __init__(self, shape: tuple[int, ...], flat: bool = False) -> None:
        self.shape = shape
        self.flat = flat
        self.last_get: object = None
        self.last_set: object = None

    def __getitem__(self, key: object) -> object:
        self.last_get = key
        if isinstance(key, tuple) and all(isinstance(i, int) for i in key):
            return 200 if not self.flat and key[2] % 2 else 20
        return self

    def __setitem__(self, key: object, src: object) -> None:
        assert isinstance(src, Array)
        self.last_set = key
        self.flat = src.flat

    def reshape(self, shape: tuple[int, ...]) -> "Array":
        self.shape = shape
        return self


def test_shared_model_roi_and_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[Array] = []

    def zeros(n: int, dtype: int) -> Array:
        assert dtype == 66
        made.append(Array((n,)))
        return made[-1]

    nn = Mock()
    nn.version.return_value = "2.11.0"
    app = Mock()
    ctor = Mock(return_value=app)
    monkeypatch.setitem(
        sys.modules,
        "libs.PlatTasks",
        SimpleNamespace(
            np=SimpleNamespace(zeros=zeros, ndarray=Array, uint8=66),
            nn=nn,
            OCRRecognitionApp=ctor,
        ),
    )
    board = BoardRecognizer(str(ROOT))
    a = Array((3, 20, 35))
    frame = Frame(42, 111, 35, 20, a)
    roi = Box(7, 9, 17, 15)
    app.run.return_value = {"text": "-8.00m"}
    assert board.read(frame, roi).text == "-8.00"
    assert a.last_get == (slice(None), slice(9, 15), slice(7, 17))
    assert made[-1].shape == (3, 6, 10)
    app.run.assert_called_once_with(made[-1])
    app.config_preprocess.assert_called_once_with(input_image_size=[10, 6])
    assert board.read(frame, Box(2, 2, 12, 8)).text == "-8.00"
    a.flat = True
    bad = board.read(frame, roi)
    assert bad.raw is None and bad.text is None and bad.reason == "low ROI contrast"
    assert app.run.call_count == 2
    a.flat = False
    app.run.side_effect = OSError("KPU stopped")
    r = board.read(frame, roi)
    assert r.text is None and r.reason and "KPU stopped" in r.reason
    app.run.side_effect = None
    app.run.return_value = {"text": "9"}
    assert board.read(frame, Box(1, 1, 6, 5)).text == "9"
    assert (
        app.config_preprocess.call_count == 2
        and len(made) == 2
        and ctor.call_count == 1
    )
    assert board.read(frame, Box(0, 0, 36, 20)).reason == "ROI outside frame"
    assert board.read(Frame(2, 2, 20, 35, a), roi).reason == "expected planar RGB uint8"
    board.close()
    board.close()
    app.deinit.assert_called_once_with()
    assert board.read(frame, roi).reason == "recognizer closed"
    nn.version.return_value = "2.9.0"
    second = BoardRecognizer(str(ROOT))
    second.close()
    nn.version.return_value = "9.9.9"
    with pytest.raises(ValueError, match="runtime mismatch"):
        BoardRecognizer(str(ROOT))


def test_field_network_input_and_ctc() -> None:
    crop = Image.new("RGB", (8, 8), (11, 53, 197))
    raw, reason = prepare(crop)
    plane = 416 * 64
    assert len(raw) == 3 * plane and reason == "low ROI contrast"
    assert [raw[i * plane] for i in range(3)] == [11, 53, 197]
    assert raw[63] == 11 and raw[64] == 0
    assert ctc([[1, 0], [1, 0], [0, 1], [1, 0]], {0: "7", 1: "blank"}) == "77"
    with pytest.raises(ValueError, match="output classes"):
        ctc([[0]], {0: "x", 1: "blank"})


def test_field_freeze_gate(tmp_path: Path) -> None:
    frozen = tmp_path / "frozen.json"
    image = tmp_path / "frame.png"
    Image.new("RGB", (2, 2)).save(image)
    frozen.write_text("{}")
    with pytest.raises(ValueError, match="freeze hash"):
        probe(image, frozen, "wrong", tmp_path, tmp_path / "out")
    for status, img_hash in [
        ("pending", sha(image.read_bytes())),
        ("frozen", "changed"),
    ]:
        frozen.write_text(
            json.dumps(
                {
                    "schema": "qa.field-roi.v1",
                    "status": status,
                    "source_sha256": img_hash,
                }
            )
        )
        with pytest.raises(ValueError, match="unreviewed or wrong input"):
            probe(image, frozen, sha(frozen.read_bytes()), tmp_path, tmp_path / "out")
