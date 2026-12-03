"""M2: exact pixel-edge geometry and a no-replay gate for capture metadata."""

from sixpoint.contracts import Box, Frame


def _ceil(n: int, d: int) -> int:
    return -(-n // d)


def _intersect(a: Box, b: Box) -> Box:
    return Box(max(a.x0, b.x0), max(a.y0, b.y0), min(a.x1, b.x1), min(a.y1, b.y1))


def _rotate(b: Box, w: int, h: int, turns: int) -> Box:
    # Pixel *edges*, not pixel centers: [0,w] x [0,h]. Clockwise first.
    if turns == 1:
        return Box(h - b.y1, b.x0, h - b.y0, b.x1)
    if turns == 2:
        return Box(w - b.x1, h - b.y1, w - b.x0, h - b.y0)
    if turns == 3:
        return Box(b.y0, w - b.x1, b.y1, w - b.x0)
    return b


def _flip(b: Box, w: int) -> Box:
    return Box(w - b.x1, b.y0, w - b.x0, b.y1)


class PreviewMap:
    """Build from the actual source frame and the geometry used by the renderer."""

    def __init__(
        self,
        width: int,
        height: int,
        viewport: Box,
        crop: Box | None = None,
        rotation: int = 0,
        mirror: bool = False,
        mode: str = "fit",
    ) -> None:
        if (
            min(width, height) <= 0
            or rotation not in (0, 90, 180, 270)
            or mode not in ("fit", "cover")
        ):
            raise ValueError("invalid preview geometry")
        c = crop if crop is not None else Box(0, 0, width, height)
        if c.x1 > width or c.y1 > height:
            raise ValueError("crop exceeds source frame")
        self.width, self.height = width, height
        self.crop = Box(c.x0, c.y0, c.x1, c.y1)
        self._cw, self._ch = c.x1 - c.x0, c.y1 - c.y0
        self._turns, self._mirror = rotation // 90, mirror
        self._w, self._h = (
            (self._ch, self._cw) if self._turns % 2 else (self._cw, self._ch)
        )
        vw, vh = viewport.x1 - viewport.x0, viewport.y1 - viewport.y0
        w, h = self._w, self._h
        # Integer raster dimensions: fit rounds inward, cover outward. When a
        # single pixel survives a very small fit, retain that pixel rather than 0.
        if mode == "fit":
            dw, dh = (
                (vw, max(1, vw * h // w))
                if vw * h <= vh * w
                else (max(1, vh * w // h), vh)
            )
        else:
            dw, dh = (
                (vw, _ceil(vw * h, w)) if vw * h >= vh * w else (_ceil(vh * w, h), vh)
            )
        self._dw, self._dh = dw, dh
        self._ox, self._oy = viewport.x0 + (vw - dw) // 2, viewport.y0 + (vh - dh) // 2
        self.active = Box(
            max(viewport.x0, self._ox),
            max(viewport.y0, self._oy),
            min(viewport.x1, self._ox + dw),
            min(viewport.y1, self._oy + dh),
        )

    def to_display(self, source_box: Box) -> Box:
        """Project visible portion; a wholly cropped/off-screen box is rejected."""
        c = self.crop
        b = _intersect(source_box, c)
        b = Box(b.x0 - c.x0, b.y0 - c.y0, b.x1 - c.x0, b.y1 - c.y0)
        b = _rotate(b, self._cw, self._ch, self._turns)
        if self._mirror:
            b = _flip(b, self._w)
        a = self.active
        return Box(
            max(a.x0, self._ox + b.x0 * self._dw // self._w),
            max(a.y0, self._oy + b.y0 * self._dh // self._h),
            min(a.x1, self._ox + _ceil(b.x1 * self._dw, self._w)),
            min(a.y1, self._oy + _ceil(b.y1 * self._dh, self._h)),
        )

    def to_source(self, display_box: Box) -> Box:
        """Clip to active preview first; round outward to keep small glyphs."""
        b = _intersect(display_box, self.active)
        b = Box(
            (b.x0 - self._ox) * self._w // self._dw,
            (b.y0 - self._oy) * self._h // self._dh,
            _ceil((b.x1 - self._ox) * self._w, self._dw),
            _ceil((b.y1 - self._oy) * self._h, self._dh),
        )
        if self._mirror:
            b = _flip(b, self._w)
        b = _rotate(b, self._w, self._h, (-self._turns) % 4)
        c = self.crop
        return Box(b.x0 + c.x0, b.y0 + c.y0, b.x1 + c.x0, b.y1 + c.y0)


class FrameGate:
    """Reject non-evidence without refreshing health. One gate per capture stream."""

    def __init__(self, width: int | None = None, height: int | None = None) -> None:
        if (
            (width is None) != (height is None)
            or (width is not None and width <= 0)
            or (height is not None and height <= 0)
        ):
            raise ValueError("expected both positive frame dimensions or neither")
        self.width, self.height = width, height
        self.last_seq, self.last_at = -1, -1

    def accept(self, frame: Frame | None, now: int) -> bool:
        if (
            frame is None
            or frame.pixels is None
            or frame.seq <= self.last_seq
            or not self.last_at < frame.at <= now
            or min(frame.width, frame.height) <= 0
            or (
                self.width is not None
                and (frame.width != self.width or frame.height != self.height)
            )
        ):
            return False
        self.width, self.height = frame.width, frame.height
        self.last_seq, self.last_at = frame.seq, frame.at
        return True

    def healthy(self, now: int, fresh_ms: int) -> bool:
        """Call even while capture is stalled; no frame retention or value replay."""
        if fresh_ms < 0:
            raise ValueError("negative freshness interval")
        return self.last_at >= 0 and 0 <= now - self.last_at <= fresh_ms
