"""Manual HIL only. No boot hook, discovery, file writes or automatic hardware operations."""


def capabilities() -> None:
    """Run on the specified board only when authorized. Imports are not physical proof."""
    import os
    import sys

    uname = getattr(os, "uname", None)
    print(
        "firmware",
        uname() if callable(uname) else "uname unavailable",
        sys.implementation,
    )
    for module, names in (
        ("media.display", ("Display",)),
        ("media.sensor", ("Sensor",)),
        ("machine", ("TOUCH", "PWM")),
        ("image", ("Image",)),
        ("ybUtils.YbBuzzer", ("YbBuzzer",)),
        ("nncase_runtime", ("version",)),
    ):
        try:
            obj = __import__(module, None, None, names)
            for name in names:
                item = getattr(obj, name)
                print(
                    module,
                    name,
                    item() if module == "nncase_runtime" else "import only",
                )
        except (ImportError, AttributeError, OSError, RuntimeError, ValueError) as exc:
            print(module, "unavailable:", str(exc))


def screen(
    panel: str, width: int, height: int, touch_id: int, duration_ms: int
) -> None:
    """Observe four *physical* colored corner targets and log raw taps. Never starts PWM."""
    if (
        panel != "ST7701"
        or width < 240
        or width % 16
        or height < 160
        or touch_id != 0
        or not 1000 <= duration_ms <= 120000
    ):
        raise ValueError("需要经核对的 LCD 参数、内置触摸及有界观测时间")
    from image import ARGB8888, Image
    from machine import TOUCH
    from media.display import Display
    from media.media import MediaManager
    from utime import sleep_ms, ticks_diff, ticks_ms

    touch = None
    media = False
    try:
        Display.init(
            Display.ST7701, width=width, height=height, osd_num=1, to_ide=False
        )
        media = True
        MediaManager.init()
        actual = (Display.width(), Display.height())
        print("requested", width, height, "actual", actual)
        if actual != (width, height):
            raise ValueError("有效尺寸不符，停止")
        img = Image(width, height, ARGB8888)
        img.clear()
        s = min(width, height) // 6
        for text, x, y, color in [
            ("1", 0, 0, (130, 0, 0)),
            ("2", width - s, 0, (0, 100, 0)),
            ("3", width - s, height - s, (0, 0, 130)),
            ("4", 0, height - s, (100, 0, 100)),
        ]:
            img.draw_rectangle(x, y, s, s, color=color, fill=True)
            img.draw_string_advanced(x + 2, y + 2, s // 2, text, color=(255, 255, 255))
            print("target", text, "LCD center", x + s // 2, y + s // 2)
        Display.show_image(img)
        touch = TOUCH(touch_id)
        start = ticks_ms()
        while ticks_diff(ticks_ms(), start) < duration_ms:
            for p in touch.read(1):
                print("touch raw", p.event, p.x, p.y)
            sleep_ms(15)
    finally:
        try:
            if touch is not None:
                touch.deinit()
        finally:
            try:
                Display.deinit()
            finally:
                if media:
                    MediaManager.deinit()


def short_tone(channel: int, fpioa_pin: int, freq: int, duty: int) -> None:
    """One bounded diagnostic pulse; separately test sustained sound during real operation."""
    if not 0 <= channel <= 5 or fpioa_pin < 0 or freq <= 0 or not 0 < duty < 100:
        raise ValueError("核对 PWM 通道、FPIOA 复用引脚及电气参数")
    from machine import FPIOA, PWM
    from utime import sleep_ms

    FPIOA().set_function(fpioa_pin, FPIOA.PWM0 + channel)
    pwm = PWM(channel, freq=freq, duty=0)
    try:
        pwm.duty(duty)
        sleep_ms(150)
    finally:
        try:
            pwm.duty(0)
        finally:
            pwm.deinit()


class Timings:
    """Test-bench only, use unwrapped monotonic timestamps; no product persistence."""

    def __init__(self) -> None:
        self.last_tick: int | None = None
        self.max_control_gap = 0
        self.rounds = 0
        self.sum_round_ms = 0
        self.max_round_ms = 0

    def control(self, now: int) -> None:
        if self.last_tick is not None:
            if now < self.last_tick:
                raise ValueError("clock went backwards")
            self.max_control_gap = max(self.max_control_gap, now - self.last_tick)
        self.last_tick = now

    def complete_six(self, start: int, end: int) -> None:
        if end < start:
            raise ValueError("invalid round")
        self.rounds += 1
        self.sum_round_ms += end - start
        self.max_round_ms = max(self.max_round_ms, end - start)


if __name__ == "__main__":
    print(
        "HIL only. See docs/hil.md. No hardware probed; call each function explicitly after authorization."
    )
