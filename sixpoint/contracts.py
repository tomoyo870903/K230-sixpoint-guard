"""Contract v1. Times are unwrapped monotonic milliseconds. Points are 1..6."""


class Box:
    def __init__(self, x0: int, y0: int, x1: int, y1: int) -> None:
        if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
            raise ValueError("empty or negative ROI")
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1


class Config:
    def __init__(self, box: Box, low: str, high: str) -> None:
        self.box, self.low, self.high = box, low, high


class Frame:
    def __init__(
        self, seq: int, at: int, width: int, height: int, pixels: object
    ) -> None:
        self.seq, self.at, self.width, self.height, self.pixels = (
            seq,
            at,
            width,
            height,
            pixels,
        )


class Observation:
    def __init__(
        self, epoch: int, point: int, seq: int, at: int, text: str | None
    ) -> None:
        self.epoch, self.point, self.seq, self.at, self.text = (
            epoch,
            point,
            seq,
            at,
            text,
        )


class Event:
    def __init__(
        self, epoch: int, point: int, kind: str, at: int, text: str | None
    ) -> None:
        self.epoch, self.point, self.kind, self.at, self.text = (
            epoch,
            point,
            kind,
            at,
            text,
        )


def parts(text: str) -> tuple[int, str, str]:
    """Strict ASCII signed decimal; no float or unbounded integer conversion.

    MicroPython's str.startswith does not accept a tuple of prefixes, so the
    sign test is written as two calls.
    """
    signed = text[:1] in ("+", "-")
    sign = -1 if text.startswith("-") else 1
    bare = text[1:] if signed else text
    fields = bare.split(".")
    if len(fields) > 2 or any(
        not f or any(c < "0" or c > "9" for c in f) for f in fields
    ):
        raise ValueError("invalid decimal")
    whole = fields[0].lstrip("0") or "0"
    frac = fields[-1].rstrip("0") if len(fields) == 2 else ""
    return (1 if whole == "0" and not frac else sign, whole, frac)


def compare(a: str, b: str) -> int:
    sa, wa, fa = parts(a)
    sb, wb, fb = parts(b)
    if sa != sb:
        return sa
    left, right = (len(wa), wa, fa), (len(wb), wb, fb)
    return sa * ((left > right) - (left < right))
