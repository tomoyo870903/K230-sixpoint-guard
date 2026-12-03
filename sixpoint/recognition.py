"""Manual-ROI recognition. Synchronous calls belong to the capture/inference worker."""

import json

from sixpoint.contracts import Box, Frame, parts


class Reading:
    def __init__(
        self,
        raw: str | None,
        text: str | None,
        reason: str | None,
        value: tuple[int, str, str] | None = None,
    ) -> None:
        self.raw, self.text, self.reason, self.value = raw, text, reason, value


def parse(raw: str, quality_reason: str | None) -> Reading:
    if quality_reason is not None:
        return Reading(raw, None, quality_reason)
    suffix = 2 if raw.endswith("mm") else 1 if raw.endswith("m") else 0
    numeric = raw[: len(raw) - suffix]
    try:
        value = parts(numeric)
    except ValueError:
        return Reading(raw, None, "invalid numeric text")
    return Reading(raw, numeric, None, value)


def quality(rows: list[list[int]]) -> str | None:
    """Reject low contrast and absence of repeated horizontal stroke transitions.

    Applied only to current ROI luminance samples. Not an OCR confidence score.
    """
    if len(rows) < 3 or min(len(row) for row in rows) < 3:
        return "ROI too small"
    if max(max(row) for row in rows) - min(min(row) for row in rows) < 24:
        return "low ROI contrast"
    for row in rows:
        # Two opposite transitions exclude a simple illumination ramp or single edge.
        steps = [row[i] - row[i - 1] for i in range(1, len(row))]
        if min(steps) <= -12 and max(steps) >= 12:
            return None
    return "no resolved strokes"


def assets(root: str) -> tuple[str, dict[int, str], list[int]]:
    """Read the deployment package. Model input size comes from its own config.

    Requiring one fixed 416x64 would mean a retrained model with another input
    size could not be swapped in without editing code, so only the parts that
    the adapter genuinely depends on are enforced.
    """
    root = root.rstrip("/") + "/"
    with open(root + "deploy_config.json") as f:
        cfg = json.load(f)
    size = cfg.get("img_size")
    if (
        cfg.get("chip_type") != "k230"
        or cfg.get("model_type") != "OCR_RLNet"
        or cfg.get("fixed_length") is not False
        or cfg.get("nncase_version") not in ("2.9.0", "2.11.0")
        or not isinstance(size, list)
        or len(size) != 2
        or not all(isinstance(n, int) and n > 0 for n in size)
    ):
        raise ValueError("unsupported recognition configuration")
    name = cfg.get("kmodel_path")
    if (
        not isinstance(name, str)
        or not name.endswith(".kmodel")
        or any(c in name for c in "/\\:")
    ):
        raise ValueError("invalid kmodel path")
    with open(root + "dict.txt", "rb") as f:
        entries = f.read().decode("utf-8").replace("\r\n", "\n").split("\n")
    if not all(c in entries[:-1] for c in "0123456789-."):
        raise ValueError("incomplete recognition dictionary")
    return root + name, dict(enumerate(entries)), [int(size[0]), int(size[1])]


class BoardRecognizer:
    def __init__(self, asset_root: str) -> None:
        from libs.PlatTasks import OCRRecognitionApp, nn, np

        # Both runtimes were observed to load this kmodel: 2.11.0 in the PC
        # simulator, 2.9.0 on the Yahboom board (evidence/deploy). Unknown
        # versions still fail closed instead of being assumed compatible.
        if nn.version() not in ("2.9.0", "2.11.0"):
            raise ValueError("nncase runtime mismatch")
        path, chars, size = assets(asset_root)
        self._np = np
        self._buf = np.zeros(1, dtype=np.uint8)
        self._capacity = 1
        self._shape = (0, 0)
        self._app = OCRRecognitionApp(
            "image", path, size, chars, size, size, debug_mode=0
        )
        self._closed = False

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._app.deinit()

    def read(self, frame: Frame, box: Box) -> Reading:
        if self._closed:
            return Reading(None, None, "recognizer closed")
        try:
            src = frame.pixels
            if (
                not isinstance(src, self._np.ndarray)
                or src.shape != (3, frame.height, frame.width)
                or src.dtype != self._np.uint8
            ):
                return Reading(None, None, "expected planar RGB uint8")
            if box.x1 > frame.width or box.y1 > frame.height:
                return Reading(None, None, "ROI outside frame")
            w, h = box.x1 - box.x0, box.y1 - box.y0
            size = 3 * w * h
            if size > self._capacity:
                self._buf = self._np.zeros(size, dtype=self._np.uint8)
                self._capacity = size
            roi = self._buf[:size].reshape((3, h, w))
            roi[:, :, :] = src[:, box.y0 : box.y1, box.x0 : box.x1]
            rows: list[list[int]] = []
            for y in range(0, h, max(1, (h + 15) // 16)):
                row = []
                for x in range(0, w, max(1, (w + 63) // 64)):
                    # ulab uint8 scalars wrap on 77*v; convert before arithmetic.
                    row.append(
                        (
                            77 * int(roi[0, y, x])
                            + 150 * int(roi[1, y, x])
                            + 29 * int(roi[2, y, x])
                        )
                        // 256
                    )
                rows.append(row)
            reason = quality(rows)
            if reason is not None:
                return Reading(None, None, reason)
            if self._shape != (w, h):
                # A native rebuild may fail after it has mutated the previous builder.
                self._shape = (0, 0)
                self._app.config_preprocess(input_image_size=[w, h])
                self._shape = (w, h)
            result = self._app.run(roi)
            raw = result["text"]
            if not isinstance(raw, str):
                return Reading(None, None, "non-text model output")
            return parse(raw, None)
        except (
            ValueError,
            RuntimeError,
            OSError,
            MemoryError,
            TypeError,
            KeyError,
            IndexError,
        ) as exc:
            # TEMP diagnostics: MicroPython exposes print_exception, host CPython does not.
            import sys

            printer = getattr(sys, "print_exception", None)
            if printer is not None:
                printer(exc)
            else:
                print("read failed:", repr(exc))
            return Reading(None, None, "recognition failed: " + str(exc))
