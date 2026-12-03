"""Check calls into native interfaces, not their physical effects."""

import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

from sixpoint.contracts import Box
from sixpoint.panel import Action, Board, BoardConfig
from tools.hil_probe import Timings, screen, short_tone


def config() -> BoardConfig:
    # Deliberately arbitrary fixtures; no production preset.
    return BoardConfig(
        "ST7701",
        320,
        240,
        Box(0, 40, 320, 200),
        640,
        320,
        0,
        320,
        240,
        False,
        False,
        False,
        5,
        1200,
        35,
        53,
    )


class Rig:
    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        def mod(name: str, **members: object) -> None:
            module = ModuleType(name)
            vars(module).update(members)
            mp.setitem(sys.modules, name, module)

        self.image = Mock()
        self.image.width.return_value = 640
        self.image.height.return_value = 320
        self.sensor = Mock()
        self.sensor.return_value.bind_info.return_value = {
            "src": (0, 0, 0),
            "rect": (0, 40, 320, 160),
            "pix_format": 1,
        }
        self.sensor.return_value.snapshot.return_value = self.image
        self.display = Mock()
        self.display.width.return_value = 320
        self.display.height.return_value = 240
        self.touch = Mock()
        self.touch.EVENT_DOWN = 11
        self.touch.EVENT_MOVE = 12
        self.touch.EVENT_UP = 13
        self.pwm = Mock()
        self.fpioa = Mock()
        self.fpioa_cls = Mock(return_value=self.fpioa)
        self.fpioa_cls.PWM0 = 40
        self.canvas = Mock()
        self.media = Mock()
        self.clock = Mock()
        self.clock.ticks_diff.side_effect = lambda a, b: a - b
        mod(
            "utime",
            ticks_ms=self.clock.ticks_ms,
            ticks_diff=self.clock.ticks_diff,
            sleep_ms=self.clock.sleep_ms,
        )
        mod("machine", TOUCH=self.touch, PWM=self.pwm, FPIOA=self.fpioa_cls)
        mod("image", Image=self.canvas, ARGB8888=10)
        mod("media")
        mod("media.sensor", Sensor=self.sensor, CAM_CHN_ID_0=0, CAM_CHN_ID_2=2)
        mod("media.display", Display=self.display)
        mod("media.media", MediaManager=self.media)
        self.board = Board(config())

    def gesture(self, x: int, y: int, xx: int, yy: int) -> Action | None:
        assert self.event(11, x, y) is None
        return self.event(13, xx, yy)

    def event(self, e: int, x: int, y: int) -> Action | None:
        self.touch.return_value.read.return_value = [SimpleNamespace(event=e, x=x, y=y)]
        return self.board.poll()

    def draw(self, stage: str, alarm: str = "", sound: bool = False) -> None:
        self.board.render(stage, 1, "-88.70", "-8.0", "", alarm, sound)


@pytest.fixture
def rig(monkeypatch: pytest.MonkeyPatch) -> Rig:
    return Rig(monkeypatch)


def test_native_two_channels_no_hidden_capture_or_gui_output(rig: Rig) -> None:
    b = rig.board
    with pytest.raises(RuntimeError):
        b.capture()
    b.open()
    s = rig.sensor.return_value
    s.set_pixformat.assert_any_call(rig.sensor.YUV420SP)
    s.set_pixformat.assert_any_call(rig.sensor.RGBP888, chn=2)
    rig.display.bind_layer.assert_called_once_with(
        src=(0, 0, 0),
        rect=(0, 40, 320, 160),
        pix_format=1,
        layer=rig.display.LAYER_VIDEO1,
    )
    rig.display.init.assert_called_once_with(
        rig.display.ST7701, width=320, height=240, to_ide=False, osd_num=1
    )
    rig.fpioa.set_function.assert_called_once_with(53, 45)
    rig.pwm.assert_called_once_with(5, freq=1200, duty=0)
    b.start_camera()
    rig.draw("box")
    rig.draw("box")
    s.snapshot.assert_not_called()
    rig.display.show_image.assert_called_once_with(rig.canvas.return_value)
    assert b.capture() is rig.image
    s.snapshot.assert_called_once_with(chn=2)
    rig.image.width.return_value = 639
    with pytest.raises(ValueError, match="OCR"):
        b.capture()
    b.close()
    b.close()
    s.stop.assert_called_once()
    rig.touch.return_value.deinit.assert_called_once()
    rig.media.deinit.assert_called_once()


def test_sound_sustained_until_ack_does_not_block_touch_or_refresh(rig: Rig) -> None:
    b = rig.board
    b.open()
    tone = rig.pwm.return_value
    rig.draw("monitor", "④ 上越限: -88.70", True)
    tone.duty.assert_called_once_with(35)
    rig.draw("monitor", "④ 上越限: -88.70 已恢复，待确认", True)
    assert tone.duty.call_count == 1 and rig.display.show_image.call_count == 2
    act = rig.gesture(10, 220, 10, 220)
    assert (
        act and act.name == "ack" and tone.duty.call_count == 1
    )  # touch only issues a command
    rig.draw("monitor", "", False)
    tone.duty.assert_called_with(0)
    rig.draw("monitor", "③ 识别故障", True)
    tone.duty.assert_called_with(35)
    b.silence()
    tone.duty.assert_called_with(0)
    rig.sensor.return_value.snapshot.assert_not_called()
    rig.clock.sleep_ms.assert_not_called()


def test_failures_visible_retries_and_cleanup(rig: Rig) -> None:
    b = rig.board
    rig.sensor.return_value.reset.side_effect = RuntimeError("no camera")
    b.open()
    with pytest.raises(RuntimeError, match="no camera"):
        b.start_camera()
    b.render("box", 1, "", "", "摄像头未连接", "", False)
    assert "摄像头未连接" in str(
        rig.canvas.return_value.draw_string_advanced.call_args_list
    )
    rig.pwm.return_value.duty.side_effect = OSError("PWM write")
    with pytest.raises(OSError, match="PWM write"):
        rig.draw("monitor", "A", True)
    rig.pwm.return_value.duty.side_effect = None
    rig.display.show_image.side_effect = OSError("LCD")
    with pytest.raises(OSError, match="LCD"):
        rig.draw("monitor", "A", True)
    rig.display.show_image.side_effect = None
    rig.draw("monitor", "A", True)
    rig.pwm.return_value.deinit.side_effect = RuntimeError("PWM release")
    with pytest.raises(RuntimeError, match="PWM release"):
        b.close()
    rig.sensor.return_value.stop.assert_called_once()
    rig.media.deinit.assert_called_once()


def test_open_rejects_wrong_lcd_without_arming_pwm(rig: Rig) -> None:
    rig.display.width.return_value = 640
    with pytest.raises(ValueError, match="LCD"):
        rig.board.open()
    rig.display.deinit.assert_called_once()
    rig.pwm.assert_not_called()


def test_roi_drag_half_open_and_no_cross_gesture(rig: Rig) -> None:
    rig.board.open()
    rig.draw("box")
    assert rig.gesture(1, 39, 12, 55) is None
    assert rig.gesture(1, 50, 1, 60) is None
    assert rig.gesture(-1, 50, 10, 60) is None
    assert rig.event(11, 101, 100) is None
    assert rig.event(12, 80, 90) is None
    rig.draw("box")
    assert rig.canvas.return_value.draw_rectangle.call_args.kwargs["fill"] is False
    rig.touch.return_value.read.return_value = []
    assert rig.board.poll() is None
    a = rig.event(13, 81, 82)
    assert (
        a
        and a.name == "box"
        and a.box
        and (a.box.x0, a.box.y0, a.box.x1, a.box.y1) == (81, 82, 102, 101)
    )
    rig.draw("trial")
    assert rig.canvas.return_value.draw_rectangle.call_args.kwargs["fill"] is False
    assert rig.event(11, 300, 220) is None
    rig.draw("monitor", "报警", True)
    assert (
        rig.event(13, 300, 220) is None
    )  # release of earlier touch cannot acknowledge


@pytest.mark.parametrize(
    ("stage", "x", "y", "name", "arg"),
    [
        ("ready", 310, 230, "start", ""),
        ("ready", 75, 210, "select", "2"),
        ("ready", 120, 230, "high", ""),
        ("box", 10, 230, "low", ""),
        ("trial", 300, 230, "key", "OK"),
        ("monitor", 300, 230, "settings", ""),
        ("low", 300, 171, "key", "+"),
        ("high", 170, 228, "key", "-"),
        ("low", 100, 228, "key", "."),
        ("high", 310, 228, "key", "OK"),
        ("low", 300, 45, "key", "DEL"),
        ("low", 300, 120, "key", "CLEAR"),
    ],
)
def test_buttons_dispatch_only_the_visible_page(
    rig: Rig, stage: str, x: int, y: int, name: str, arg: str
) -> None:
    rig.board.open()
    rig.draw(stage)
    act = rig.gesture(x, y, x, y)
    assert act and (act.name, act.arg) == (name, arg)


def test_four_corner_orientation_and_refuse_virtual_modes() -> None:
    c = BoardConfig(
        "ST7701",
        320,
        240,
        Box(0, 40, 320, 200),
        640,
        320,
        0,
        480,
        640,
        True,
        True,
        False,
        5,
        1200,
        35,
        53,
    )
    assert [c.touch_xy(x, y) for x, y in [(0, 0), (479, 0), (0, 639), (479, 639)]] == [
        (319, 0),
        (319, 239),
        (0, 0),
        (0, 239),
    ]
    assert c.touch_xy(0, 640) is None
    for panel, view, fw, th, channel, duty, fpioa in [
        ("auto", c.viewport, 640, 0, 5, 35, 53),
        ("ST7701", Box(0, 200, 320, 260), 640, 0, 5, 35, 53),
        ("ST7701", c.viewport, 600, 0, 5, 35, 53),
        ("ST7701", c.viewport, 640, 1, 5, 35, 53),
        ("ST7701", c.viewport, 640, 0, 6, 35, 53),
        ("ST7701", c.viewport, 640, 0, 5, 35, -1),
        ("ST7701", c.viewport, 640, 0, 5, 0, 53),
    ]:
        with pytest.raises(ValueError):
            BoardConfig(
                panel,
                320,
                240,
                view,
                fw,
                320,
                th,
                320,
                240,
                False,
                False,
                False,
                channel,
                1200,
                duty,
                fpioa,
            )


def test_hil_probe_is_bounded_and_stage_separated(rig: Rig) -> None:
    rig.clock.ticks_ms.side_effect = [0, 0, 1010]
    rig.touch.return_value.read.return_value = []
    screen("ST7701", 320, 240, 0, 1000)
    rig.display.show_image.assert_called_once()
    rig.pwm.assert_not_called()
    short_tone(5, 53, 1200, 35)
    rig.fpioa.set_function.assert_called_once_with(53, 45)
    assert [c.args for c in rig.pwm.return_value.duty.call_args_list] == [(35,), (0,)]
    rig.pwm.return_value.deinit.assert_called_once()
    with pytest.raises(ValueError):
        short_tone(6, -1, 0, 0)
    t = Timings()
    t.control(100)
    t.control(109)
    t.control(111)
    t.complete_six(2, 31)
    t.complete_six(35, 70)
    assert (t.max_control_gap, t.rounds, t.max_round_ms, t.sum_round_ms) == (
        9,
        2,
        35,
        64,
    )
    with pytest.raises(ValueError):
        t.control(20)
    with pytest.raises(ValueError):
        t.complete_six(20, 19)
