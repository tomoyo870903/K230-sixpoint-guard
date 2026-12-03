"""Independent black-box acceptance probes. Time values are virtual milliseconds."""

import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from unittest.mock import Mock

import pytest

from sixpoint.board import Clock, Mailbox
from sixpoint.contracts import Box, Frame, Observation
from sixpoint.controller import Controller
from sixpoint.mapping import FrameGate, PreviewMap


def configured() -> Controller:
    c = Controller(PreviewMap(240, 160, Box(0, 0, 240, 160)), fresh_ms=800)
    c.check(None, None)
    for i in range(6):
        c.action("box", "", Box(10 + 30 * i, 30, 25 + 30 * i, 40), 0)
        assert c.work and c.work.point == i + 1
        c.trial(c.work.token, "-0.00")
        for key in ("OK", "-", "0", ".", "0", "0", "OK", "+", "1", "0", "0", "OK"):
            c.action("key", key, None, 0)
            assert not c.notice
    assert not c.sounding and not c.session.monitoring
    return c


def begin(c: Controller, at: int) -> int:
    c.action("start", "", None, at)
    assert c.session.monitoring and not c.notice
    return c.session.epoch


def batch(
    epoch: int,
    at: int,
    exceptions: dict[int, str | None],
    points: Iterable[int] = range(6, 0, -1),
) -> list[Observation]:
    return [
        Observation(epoch, p, at + 1, at, exceptions.get(p, "+100.000")) for p in points
    ]


@pytest.mark.parametrize("first", [2, 5], ids=["smaller-first", "larger-first"])
def test_same_capture_split_polls_confirm_cut(first: int) -> None:
    c = configured()
    epoch = begin(c, 0)
    highs: dict[int, str | None] = {2: "101.00", 5: "102.000"}
    for at in (0, 550, 1150, 1700, 2400, 2999):
        c.tick(at, batch(epoch, at, highs))
        assert not c.sounding
    # First callback alone does not close a same-frame tie. Confirmation before
    # delivery cannot consume a still-future visible event.
    c.tick(3000, batch(epoch, 3000, highs, [first]))
    assert not c.sounding
    c.action("ack", "", None, 3000)
    c.tick(3047, batch(epoch, 3000, highs, [7 - first]))
    assert c.sounding and "②" in c.alarm() and "101.00" in c.alarm()
    c.action("ack", "", None, 3047)
    for at in (3450, 4000, 4550, 5100, 5750, 6300, 6450):
        c.tick(at, batch(epoch, at, {2: "100", 5: "102", 3: "-0.000000000000000001"}))
        if at < 6450:
            assert not c.sounding and c.alarm() == ""
    assert c.sounding and "③" in c.alarm() and "-0.000000000000000001" in c.alarm()


def test_single_point_replay_does_not_feed_watchdog() -> None:
    c = configured()
    epoch = begin(c, 0)
    c.tick(0, batch(epoch, 0, {}))
    c.tick(117, batch(epoch, 117, {3: "105.00"}))
    # Five independent points keep progressing. Old epoch, future timestamp,
    # replayed sequence with refreshed timestamp, and old capture stay useless.
    preview = FrameGate(4, 2)
    for at in (817, 917, 918, 1500, 2200, 2800, 3116, 3117):
        frame = Frame(at + 1, at, 4, 2, bytes((at % 251,)) * 8)
        assert preview.accept(frame, at) and preview.healthy(at, 800)
        five = batch(epoch, frame.at, {}, [6, 5, 4, 2, 1])
        assert all(o.seq == preview.last_seq for o in five)
        junk = [
            Observation(epoch - 1, 3, at + 2, at, "0"),
            Observation(epoch, 3, at + 2, at + 1, "0"),
            Observation(epoch, 3, 118, at, "0"),
            Observation(epoch, 3, at + 1, 116, "0"),
        ]
        c.tick(at, junk + five)
        if at < 3117:
            assert not c.sounding
    assert (
        c.sounding
        and "③" in c.alarm()
        and "识别故障" in c.alarm()
        and "105" not in c.alarm()
    )
    c.tick(3118, batch(epoch, 3118, {}))
    assert c.sounding and "已恢复" in c.alarm()
    c.action("ack", "", None, 3118)
    assert not c.sounding and c.alarm() == ""


@pytest.mark.parametrize("before", ["101.0100", None], ids=["over-limit", "unreadable"])
def test_reselect_revokes_epoch_and_partial_timer(before: str | None) -> None:
    c = configured()
    old = begin(c, 120)
    for at in (120, 720, 1320, 2120):
        c.tick(at, batch(old, at, {1: before}))
    assert not c.sounding
    c.action("settings", "", None, 2120)
    c.tick(7110, batch(old, 7110, {1: before, 4: before}))
    assert not c.sounding and not c.session.monitoring
    c.action("select", "1", None, 7110)
    c.action("box", "", Box(0, 50, 20, 60), 7110)
    assert c.work and c.work.point == 1
    c.trial(c.work.token, "-0.000")
    c.action("key", "OK", None, 7110)
    new = begin(c, 7150)
    assert (
        new != old
        and c.work
        and c.work.configs[0].box.y0 == 50
        and c.work.configs[1].box.y0 == 30
    )
    for at in (7150, 7800, 8440, 9100, 9780, 10149, 10150):
        # Interleave plausible old, now-dated data; it must not revive, clear,
        # or poison the new timer even with a higher sequence number.
        noise = [Observation(old, p, at + 20000, at, "-99.99") for p in range(1, 7)]
        c.tick(at, noise + batch(new, at, {1: before}))
        if at < 10150:
            assert not c.sounding
    assert (
        c.sounding
        and "①" in c.alarm()
        and ("识别故障" if before is None else before) in c.alarm()
    )
    c.action("settings", "", None, 10150)
    assert c.session.monitoring and c.sounding and c.notice


def test_capture_before_deadline_arrives_after_deadline() -> None:
    """A late but fresh result can prove that the unreadable run lasted only 2999ms."""
    c = configured()
    epoch = begin(c, 0)
    for at in (0, 600, 1200, 1800, 2400, 2800):
        c.tick(at, batch(epoch, at, {3: None}))
    # Let the UI advance before the worker has returned the 2999 frame.
    c.tick(3000, [])
    assert not c.sounding
    c.tick(3010, batch(epoch, 2999, {}))
    assert not c.sounding and not c.alarm()
    c.tick(3011, batch(epoch, 3011, {3: None}))
    for at in (3600, 4200, 4800, 5400, 6010):
        c.tick(at, batch(epoch, at, {3: None}))
        assert not c.sounding
    c.tick(6011, batch(epoch, 6011, {3: None}))
    assert c.sounding and "③" in c.alarm() and "识别故障" in c.alarm()


def test_worker_publication_after_clock_sample_survives_mailbox() -> None:
    c = configured()
    epoch = begin(c, 0)
    bus = Mailbox()

    class InterleavedClock(Clock):
        def __init__(self) -> None:
            self.reads = 0

        def now(self) -> int:
            self.reads += 1
            if self.reads == 1:
                # Control clock sampled 100; emulate preemption by the worker at
                # 101 before control resumes. Already-detached queue stays fixed.
                bus.results.extend(batch(epoch, 101, {}))
                return 100
            return 102

    clock = InterleavedClock()
    assert bus.drain(c, clock) == 100
    assert len(bus.results) == 6
    assert bus.drain(c, clock) == 102
    assert not bus.results and c.timing and c.timing.statuses == ["normal"] * 6


def test_frozen_field_geometry_is_bound_to_unmodified_inputs() -> None:
    root = Path(__file__).resolve().parents[1]
    if not (root / "fixtures/field/frame_141.png").exists():
        pytest.skip("field photographs are kept out of the repository")

    def digest(name: str) -> str:
        return hashlib.sha256((root / name).read_bytes()).hexdigest()

    frozen_path = "evidence/qa/frame_141.frozen.json"
    assert (
        digest(frozen_path)
        == "b7c7c33d98e197b1ea8615e417c66092cae5fe8a8e4b5b2cf848aa33447bbd14"
    )
    frozen = json.loads((root / frozen_path).read_text(encoding="utf8"))
    for name, field in [
        (frozen["source"], "source_sha256"),
        ("fixtures/field/six_points_reference.jpg", "reference_sha256"),
        (frozen["candidate_path"], "candidate_sha256"),
        ("field/frame_141.overlay.png", "overlay_sha256"),
        ("evidence/qa/independent_geometry.json", "qa_geometry_sha256"),
    ]:
        assert digest(name) == frozen[field]
    original = json.loads(
        (root / "fixtures/field/frame_141.labels.json").read_text(encoding="utf8")
    )
    candidate = json.loads((root / frozen["candidate_path"]).read_text(encoding="utf8"))
    assert all(p["roi"] is None for p in original["points"])
    assert [(p["point"], p["roi"]) for p in frozen["points"]] == [
        (i, p["roi"]) for i, p in enumerate(candidate["points"], 1)
    ]
    assert len(frozen["points"]) == 6 and all(
        p["review_status"] == "frozen" and "expected_text" not in p
        for p in frozen["points"]
    )


def test_touching_limit_after_ack_resets_exactly_once() -> None:
    c = configured()
    e = begin(c, 0)
    for at in range(0, 3001, 500):
        c.tick(at, batch(e, at, {1: "105"}))
    assert c.sounding and "①" in c.alarm()
    c.action("ack", "", None, 3000)
    c.tick(3500, batch(e, 3500, {1: "105"}))
    assert not c.sounding and "已确认" in c.alarm()
    for at in (4000, 4500):
        c.tick(at, batch(e, at, {1: "100.000"}))
        assert not c.sounding and c.alarm() == ""
    for at in (5000, 5500, 6000, 6500, 7000, 7500, 7999, 8000):
        c.tick(at, batch(e, at, {1: "105.00"}))
        assert c.sounding == (at == 8000)
    assert "①" in c.alarm() and "105.00" in c.alarm()


def test_ack_covers_hidden_limit_and_visible_new_occlusion_once() -> None:
    c = configured()
    e = begin(c, 0)
    for at in range(0, 3001, 500):
        c.tick(at, batch(e, at, {1: "105"}))
    assert c.sounding and "①" in c.alarm()
    c.action("ack", "", None, 3000)
    for at in range(3500, 7001, 500):
        c.tick(at, batch(e, at, {1: None, 2: "110" if at >= 4000 else "100"}))
        if at < 6500:
            assert not c.sounding
        else:
            assert c.sounding and "①" in c.alarm() and "识别故障" in c.alarm()
    c.action("ack", "", None, 7000)
    for at in range(7500, 11001, 500):
        c.tick(at, batch(e, at, {1: None, 2: "110"}))
        assert not c.sounding and "已确认" in c.alarm() and "识别故障" in c.alarm()
    c.tick(11001, batch(e, 11001, {1: "-0.0", 2: "110"}))
    assert not c.sounding and c.alarm() == ""


def test_worker_uses_reselected_box_not_changing_old_position(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sixpoint.board import worker
    from sixpoint.recognition import Reading

    c = configured()
    old_epoch = begin(c, 0)
    old_request = c.work
    c.action("settings", "", None, 100)
    c.action("select", "1", None, 100)
    c.action("box", "", Box(0, 50, 20, 60), 100)
    assert c.work
    c.trial(c.work.token, "0")
    c.action("key", "OK", None, 100)
    new_epoch = begin(c, 100)
    new_request = c.work
    bus = Mailbox()
    bus.request = old_request
    snapshots: list[list[tuple[int, int, str | None]]] = []
    # Synthetic pixel array only. Test ROI routing, not OCR on a field image.
    canvas = bytearray(240 * 160)
    canvas[30 * 240 + 10] = 109
    canvas[50 * 240 + 0] = 50

    def read(frame: Frame, roi: Box) -> Reading:
        assert isinstance(frame.pixels, bytearray)
        return Reading(None, str(frame.pixels[roi.y0 * frame.width + roi.x0]), None)

    recognizer = Mock()
    recognizer.read.side_effect = read
    monkeypatch.setattr("sixpoint.board.BoardRecognizer", lambda assets: recognizer)
    owner = Mock()
    owner.width.return_value = 240
    owner.height.return_value = 160
    owner.to_numpy_ref.return_value = canvas
    board = Mock()
    board.capture.return_value = owner
    clock = Mock()
    clock.now.side_effect = iter(range(101, 110))

    def boundary(ms: int) -> None:
        assert ms == 5 and len(bus.results) == 6
        snapshots.append([(o.epoch, o.point, o.text) for o in bus.results])
        bus.results.clear()
        if len(snapshots) == 1:
            bus.request = new_request
        elif len(snapshots) == 2:
            # The old location changes; the selected location remains identical.
            canvas[30 * 240 + 10] = 201
        else:
            bus.stop = True

    time_module = Mock()
    time_module.sleep_ms.side_effect = boundary
    monkeypatch.setitem(sys.modules, "utime", time_module)
    worker(board, "test-assets", bus, clock)
    assert [s[0] for s in snapshots] == [
        (old_epoch, 1, "109"),
        (new_epoch, 1, "50"),
        (new_epoch, 1, "50"),
    ]
    assert snapshots[1] == snapshots[2] and len(snapshots[1]) == 6
