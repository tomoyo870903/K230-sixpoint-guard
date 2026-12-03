"""Run the shipped worker on CPython. Event deadlines are only deadlock guards."""

import sys
from threading import Event, Thread
from types import ModuleType

import pytest

from sixpoint import board as product
from sixpoint.board import Clock, Mailbox, worker
from sixpoint.contracts import Box, Frame
from sixpoint.controller import Controller
from sixpoint.mapping import PreviewMap
from sixpoint.panel import Board
from sixpoint.recognition import Reading


class ManualClock(Clock):
    def __init__(self) -> None:
        self.ms = 0

    def now(self) -> int:
        return self.ms


class Picture:
    def width(self) -> int:
        return 640

    def height(self) -> int:
        return 480

    def to_numpy_ref(self) -> object:
        return self


class Rig:
    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        self.app = Controller(PreviewMap(640, 480, Box(0, 0, 640, 480)), 1000)
        self.bus, self.clock = Mailbox(), ManualClock()
        self.parked, self.wake, self.hung, self.release = (Event() for _ in range(4))
        self.timeout = Event()
        self.closed = Event()
        self.captures = 0
        self.fail_capture = 0
        self.fail_load = self.block = False
        self.reads: list[tuple[int, int, int]] = []
        self.load_paths: list[str] = []
        self.started = False

        def camera_start() -> None:
            self.started = True

        def capture() -> Picture:
            assert self.started
            self.captures += 1
            if self.captures == self.fail_capture:
                raise OSError("snapshot failed")
            return Picture()

        def read(frame: Frame, box: Box) -> Reading:
            self.reads.append((frame.seq, frame.at, box.x0))
            if self.block and box.x0 == 60:
                self.hung.set()
                if not self.release.wait(5):
                    self.timeout.set()
                    raise RuntimeError("test failed to release recognizer")
            return Reading("10.00", "10.00", None)

        class Recognizer:
            def __init__(inner, path: str) -> None:
                self.load_paths.append(path)
                if self.fail_load:
                    raise OSError("model failed")

            def read(inner, frame: Frame, box: Box) -> Reading:
                return read(frame, box)

            def close(inner) -> None:
                self.closed.set()

        # No native constructors, firmware imports or device I/O on the host.
        board = object.__new__(Board)
        mp.setattr(board, "start_camera", camera_start)
        mp.setattr(board, "capture", capture)
        mp.setattr(product, "BoardRecognizer", Recognizer)
        utime = ModuleType("utime")
        mp.setattr(utime, "sleep_ms", self.park, raising=False)
        mp.setitem(sys.modules, "utime", utime)
        self.thread = Thread(
            target=worker,
            args=(board, "test-assets", self.bus, self.clock),
            daemon=True,
        )

    def park(self, _ms: int) -> None:
        self.parked.set()
        if not self.wake.wait(5):
            self.timeout.set()
            raise RuntimeError("test failed to release idle worker")
        self.wake.clear()

    def drain_parked(self) -> None:
        assert self.parked.wait(5), "worker did not reach its idle boundary"
        self.parked.clear()
        self.bus.drain(self.app, self.clock)

    def publish(self) -> None:
        with self.bus.lock:
            self.bus.request = self.app.work
        self.wake.set()

    def stop(self) -> None:
        with self.bus.lock:
            self.bus.stop = True
        self.release.set()
        self.wake.set()
        self.thread.join(5)
        assert not self.thread.is_alive() and self.bus.done
        assert self.closed.is_set() and not self.timeout.is_set()


@pytest.mark.parametrize(
    ("no_frame", "no_model"), [(True, False), (False, True), (True, True)]
)
def test_worker_publishes_failed_boot_and_releases_model(
    monkeypatch: pytest.MonkeyPatch, no_frame: bool, no_model: bool
) -> None:
    rig = Rig(monkeypatch)
    rig.fail_capture = 1 if no_frame else 0
    rig.fail_load = no_model
    rig.thread.start()
    rig.thread.join(5)
    assert rig.bus.done and not rig.thread.is_alive()
    assert rig.started and rig.captures == 1 and rig.load_paths == ["test-assets"]
    assert rig.closed.is_set() == (not no_model)
    rig.bus.drain(rig.app, rig.clock)
    reason = rig.app.session.reason
    assert reason is not None and not rig.app.session.monitoring
    assert ("snapshot failed" in reason) == no_frame
    assert ("model failed" in reason) == no_model


def test_trial_capture_failure_is_not_a_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = Rig(monkeypatch)
    rig.fail_capture = 2
    rig.thread.start()
    try:
        rig.drain_parked()
        rig.app.action("box", "", Box(0, 0, 20, 16), 0)
        rig.publish()
        rig.drain_parked()
        assert rig.app.settings.trial_text == "不可读" and rig.app.work is None
        assert not rig.reads and not rig.app.sounding
    finally:
        rig.stop()


def test_suspended_native_call_does_not_hold_control_or_ack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = Rig(monkeypatch)
    app = rig.app
    rig.thread.start()
    try:
        rig.drain_parked()
        assert app.session.reason is None
        for i in range(6):
            app.action("box", "", Box(30 * i, 0, 30 * i + 20, 16), 0)
            rig.publish()
            rig.drain_parked()
            assert app.settings.trial_text == "10.00" and app.work is None
            for key in ("OK", "0", "OK", "1", "0", "0", "OK"):
                app.action("key", key, None, 0)
            assert not app.session.monitoring and not app.sounding
        assert rig.reads == [(i + 1, 0, 30 * i) for i in range(6)]
        app.action("start", "", None, 0)
        assert app.session.monitoring
        rig.block = True
        rig.publish()
        assert rig.hung.wait(5), "worker never entered point 3 read"
        rig.bus.drain(app, rig.clock)
        assert app.timing is not None and app.timing.statuses[:2] == [
            "normal",
            "normal",
        ]
        assert rig.reads[-3:] == [(7, 0, 0), (7, 0, 30), (7, 0, 60)]
        rig.clock.ms = 2999
        rig.bus.drain(app, rig.clock)
        assert not app.sounding
        rig.clock.ms = 3000
        rig.bus.drain(app, rig.clock)
        assert app.sounding and "① 识别故障" in app.alarm()
        app.action("ack", "", None, rig.clock.ms)
        assert not app.sounding and "已确认" in app.alarm()
        assert (
            rig.thread.is_alive()
            and not rig.timeout.is_set()
            and not rig.release.is_set()
        )
        app.action("settings", "", None, rig.clock.ms)
        assert not app.session.monitoring and app.work is None
        with rig.bus.lock:
            rig.bus.request = None
        rig.release.set()
        assert rig.parked.wait(5)
        with rig.bus.lock:
            # Inspect BEFORE drain: the just-returned point 3 must not be queued.
            assert rig.bus.results == [] and rig.bus.trial is None
        rig.drain_parked()
        assert (
            rig.bus.max_scan_ms == 0
        )  # revoked before all six results; not a full scan
        assert len(rig.reads) == 9 and not app.sounding
    finally:
        rig.stop()
