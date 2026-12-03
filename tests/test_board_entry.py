import _thread
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from sixpoint import board
from sixpoint.contracts import Box
from sixpoint.panel import BoardConfig


def settings() -> dict[str, object]:
    # Synthetic lab profile. Never copied to a deployed site.
    return {
        "profile_version": 1,
        "bench_verified": True,
        "panel": "ST7701",
        "width": 480,
        "height": 320,
        "viewport": [0, 64, 480, 256],
        "frame_width": 480,
        "frame_height": 192,
        "touch_id": 0,
        "raw_width": 480,
        "raw_height": 320,
        "swap_xy": False,
        "flip_x": False,
        "flip_y": False,
        "pwm_channel": 5,
        "pwm_hz": 1234,
        "pwm_duty": 25,
        "fpioa_pin": 53,
        "fresh_ms": 900,
    }


def test_board_never_guesses_missing_or_invalid_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoked: list[tuple[BoardConfig, int, str]] = []

    def record(c: BoardConfig, fresh: int, assets: str) -> None:
        invoked.append((c, fresh, assets))

    monkeypatch.setattr(board, "run", record)
    with pytest.raises(FileNotFoundError):
        board.launch(str(tmp_path))
    profile = tmp_path / "site.json"
    for overrides in (
        {"bench_verified": False},
        {"fresh_ms": True},
        {"flip_x": 1},
        {"viewport": [0, 1]},
        {"pwm_channel": 9},
    ):
        profile.write_text(json.dumps(settings() | overrides))
        with pytest.raises(ValueError):
            board.launch(str(tmp_path))
    assert not invoked
    profile.write_text(json.dumps(settings()))
    board.launch(str(tmp_path))
    assert (
        len(invoked) == 1
        and invoked[0][0].frame_height == 192
        and invoked[0][1:] == (900, str(tmp_path) + "/mp_deployment_source")
    )


def test_wraparound_with_real_clock_wrapper(monkeypatch: pytest.MonkeyPatch) -> None:
    utime = ModuleType("utime")
    values = iter([1000, 1023, 1, 7])
    monkeypatch.setattr(utime, "ticks_ms", lambda: next(values), raising=False)

    def diff(a: int, b: int) -> int:
        return (a - b + 512) % 1024 - 512

    monkeypatch.setattr(utime, "ticks_diff", diff, raising=False)
    monkeypatch.setitem(sys.modules, "utime", utime)
    clock = board.Clock()
    assert [clock.now(), clock.now(), clock.now()] == [23, 25, 31]


@pytest.mark.parametrize("no_lock", [False, True])
def test_run_keeps_unmonitored_page_on_thread_failure(
    monkeypatch: pytest.MonkeyPatch,
    no_lock: bool,
) -> None:
    seen: list[str] = []

    class Stop(Exception):
        pass

    class Device:
        def __init__(self, config: BoardConfig) -> None:
            self.config = config

        def open(self) -> None:
            seen.append("open")

        def close(self) -> None:
            seen.append("close")

        def poll(self) -> None:
            return None

        def render(
            self,
            stage: str,
            point: int,
            trial: str,
            entry: str,
            status: str,
            alarm: str,
            sounding: bool,
        ) -> None:
            assert stage == "box" and point == 1 and not alarm and not sounding
            seen.append(status)
            raise Stop

    u = ModuleType("utime")
    monkeypatch.setattr(u, "ticks_ms", lambda: 0, raising=False)
    monkeypatch.setattr(u, "ticks_diff", lambda a, b: a - b, raising=False)
    monkeypatch.setattr(u, "sleep_ms", lambda n: None, raising=False)
    monkeypatch.setitem(sys.modules, "utime", u)

    def broken(fn: object, args: object) -> int:
        raise OSError("worker disabled")

    if no_lock:
        monkeypatch.delattr(_thread, "allocate_lock")
    monkeypatch.setattr(_thread, "start_new_thread", broken)
    monkeypatch.setattr(board, "Board", Device)
    cfg = BoardConfig(
        "ST7701",
        480,
        320,
        Box(0, 64, 480, 256),
        480,
        192,
        0,
        480,
        320,
        False,
        False,
        False,
        5,
        1234,
        25,
        53,
    )
    with pytest.raises(Stop):
        board.run(cfg, 900, "assets")
    assert (
        seen[0] == "open"
        and "未监测" in seen[1]
        and ("allocate_lock" if no_lock else "worker disabled") in seen[1]
        and seen[-1] == "close"
    )
