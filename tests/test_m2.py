import pytest

from sixpoint.contracts import Box, Frame
from sixpoint.mapping import FrameGate, PreviewMap


def coords(b: Box) -> tuple[int, int, int, int]:
    return b.x0, b.y0, b.x1, b.y1


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [(0, (1, 2, 4, 4)), (90, (2, 1, 4, 4)), (180, (4, 2, 7, 4)), (270, (2, 4, 4, 7))],
)
@pytest.mark.parametrize("mirror", [False, True])
def test_oriented_asymmetric_channel(
    rotation: int, expected: tuple[int, int, int, int], mirror: bool
) -> None:
    # Explicit cropped source 8x6. Preview resolution is 2x with an offset.
    w, h = (6, 8) if rotation % 180 else (8, 6)
    m = PreviewMap(
        12, 10, Box(5, 7, 5 + 2 * w, 7 + 2 * h), Box(3, 1, 11, 7), rotation, mirror
    )
    x, y, u, v = expected
    if mirror:
        x, u = w - u, w - x
    display = Box(5 + 2 * x, 7 + 2 * y, 5 + 2 * u, 7 + 2 * v)
    raw = Box(4, 3, 7, 5)
    assert coords(m.to_display(raw)) == coords(display)
    assert coords(m.to_source(display)) == coords(raw)


def test_black_bands_clip_partial_reject_empty() -> None:
    m = PreviewMap(640, 360, Box(10, 9, 330, 249))
    assert coords(m.active) == (10, 39, 330, 219)
    assert coords(m.to_source(Box(0, 20, 110, 79))) == (0, 0, 200, 80)
    assert coords(m.to_source(Box(320, 200, 480, 400))) == (620, 322, 640, 360)
    for box in [Box(10, 9, 330, 39), Box(0, 39, 10, 45), Box(10, 219, 330, 249)]:
        with pytest.raises(ValueError):
            m.to_source(box)


def test_cover_is_viewport_cut_not_anisotropic_stretch() -> None:
    m = PreviewMap(400, 200, Box(0, 0, 200, 200), mode="cover")
    assert coords(m.to_source(m.active)) == (100, 0, 300, 200)
    assert coords(m.to_display(Box(0, 10, 112, 20))) == (0, 10, 12, 20)
    with pytest.raises(ValueError):
        m.to_display(Box(0, 0, 100, 30))
    m = PreviewMap(200, 400, Box(20, 40, 220, 240), mode="cover")
    assert coords(m.to_source(m.active)) == (0, 100, 200, 300)
    assert coords(m.to_display(Box(2, 280, 8, 320))) == (22, 220, 28, 240)


def test_distinct_neighbor_patches_different_channels() -> None:
    # Preview and crop channels have the same optical FOV, not the same raster.
    m = PreviewMap(160, 80, Box(12, 8, 92, 48))
    one, two = Box(31, 20, 39, 25), Box(40, 20, 48, 25)
    a, b = m.to_source(one), m.to_source(two)
    assert coords(a) == (38, 24, 54, 34) and coords(b) == (56, 24, 72, 34)
    row = bytearray(160)
    for x in range(a.x0, a.x1):
        row[x] = 31
    for x in range(b.x0, b.x1):
        row[x] = 86
    assert set(row[a.x0 : a.x1]) == {31} and set(row[b.x0 : b.x1]) == {86}


def test_fractional_edges_round_outward_and_tiny_fit_survives() -> None:
    m = PreviewMap(7, 3, Box(1, 1, 6, 6))
    assert coords(m.active) == (1, 2, 6, 4)
    assert coords(m.to_source(Box(2, 2, 3, 3))) == (1, 0, 3, 2)
    assert coords(m.to_display(Box(1, 0, 3, 2))) == (1, 2, 4, 4)
    m = PreviewMap(1, 800, Box(7, 4, 10, 5))
    assert coords(m.active) == (8, 4, 9, 5)
    assert coords(m.to_source(m.active)) == (0, 0, 1, 800)


def test_invalid_and_outside_crop_geometry() -> None:
    v = Box(3, 2, 10, 12)
    with pytest.raises(ValueError):
        PreviewMap(0, 10, v)
    with pytest.raises(ValueError):
        PreviewMap(10, 10, v, rotation=45)
    with pytest.raises(ValueError):
        PreviewMap(10, 10, v, mode="stretch")
    with pytest.raises(ValueError):
        PreviewMap(10, 10, v, crop=Box(3, 2, 12, 8))
    m = PreviewMap(100, 80, v, crop=Box(20, 20, 50, 50))
    with pytest.raises(ValueError):
        m.to_display(Box(0, 0, 10, 10))
    with pytest.raises(ValueError):
        Box(1, 3, 1, 4)


def test_disconnect_replay_and_recovery_dont_refresh_health() -> None:
    gate = FrameGate(8, 6)

    def frame(seq: int, at: int) -> Frame:
        return Frame(seq, at, 8, 6, b"same bytes even when scene is stationary")

    assert not gate.healthy(5, 10)
    assert gate.accept(frame(0, 5), 5)
    assert gate.healthy(15, 10)
    for bad in [
        None,
        frame(0, 6),
        frame(3, 4),
        frame(2, 5),
        frame(7, 30),
        Frame(3, 9, 0, 6, b"x"),
        Frame(3, 9, 8, 7, b"x"),
        Frame(3, 9, 8, 6, None),
    ]:
        assert not gate.accept(bad, 16)
        assert (gate.last_seq, gate.last_at) == (0, 5)
        assert not gate.healthy(16, 10)
    assert gate.accept(frame(2, 18), 20)
    assert (gate.last_seq, gate.last_at) == (2, 18) and gate.healthy(20, 10)
    assert not gate.healthy(17, 10)


def test_first_frame_binds_geometry_and_capture_time_not_arrival_time() -> None:
    gate = FrameGate()
    assert not gate.accept(Frame(-1, 0, 1, 2, b"x"), 0)
    assert gate.accept(Frame(2, 0, 4, 2, b"x"), 100)
    assert not gate.healthy(100, 10)
    assert not gate.accept(Frame(3, 100, 8, 2, b"x"), 100)
    with pytest.raises(ValueError):
        gate.healthy(100, -1)
    for wh in [(None, 4), (4, None), (0, 1), (1, 0)]:
        with pytest.raises(ValueError):
            FrameGate(*wh)
