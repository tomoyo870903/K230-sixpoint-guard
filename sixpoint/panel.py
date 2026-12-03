"""CanMV panel. No board imports, device I/O or guessed wiring at import time."""

from sixpoint.contracts import Box

# Host checks need names for annotations; firmware doesn't need typing.
if False:
    from image import Image
    from machine import PWM, TOUCH
    from media.sensor import Sensor


_DRIVER_ERRORS = (
    OSError,
    RuntimeError,
    ValueError,
    AssertionError,
    ImportError,
    TypeError,
    AttributeError,
    MemoryError,
)


class BoardConfig:
    def __init__(
        self,
        panel: str,
        width: int,
        height: int,
        viewport: Box,
        frame_width: int,
        frame_height: int,
        touch_id: int,
        raw_width: int,
        raw_height: int,
        swap_xy: bool,
        flip_x: bool,
        flip_y: bool,
        pwm_channel: int,
        pwm_hz: int,
        pwm_duty: int,
        fpioa_pin: int,
    ) -> None:
        # Preview may fill the whole canvas; controls overlay it instead of
        # shrinking the field of view. Only the two-channel aspect must agree.
        w, h = viewport.x1 - viewport.x0, viewport.y1 - viewport.y0
        if panel != "ST7701" or width < 240 or height < 160 or width % 16:
            raise ValueError("未验证的LCD驱动或画布尺寸")
        if (
            viewport.x0 < 0
            or viewport.y0 < 0
            or viewport.x1 > width
            or viewport.y1 > height
            or w % 16
            or frame_width % 16
            or frame_height <= 0
            or frame_width <= 0
            or frame_width * h != frame_height * w
        ):
            raise ValueError("预览有效区、对齐或两通道宽高比不符")
        if min(raw_width, raw_height) < 2 or touch_id != 0:
            raise ValueError("需要已校验的触摸坐标范围")
        # 0..5 are PWM *channels* in this driver; the GPIO is routed via FPIOA.
        if not 0 <= pwm_channel <= 5 or fpioa_pin < 0:
            raise ValueError("需核验 PWM 通道及经 FPIOA 复用的实际 GPIO")
        if pwm_hz <= 0 or not 0 < pwm_duty < 100:
            raise ValueError("需核验蜂鸣器频率及非零占空比")
        self.width, self.height, self.viewport = width, height, viewport
        self.frame_width, self.frame_height = frame_width, frame_height
        self.touch_id, self.raw_width, self.raw_height = touch_id, raw_width, raw_height
        self.swap_xy, self.flip_x, self.flip_y = swap_xy, flip_x, flip_y
        self.pwm_channel, self.fpioa_pin = pwm_channel, fpioa_pin
        self.pwm_hz, self.pwm_duty = pwm_hz, pwm_duty

    def touch_xy(self, x: int, y: int) -> tuple[int, int] | None:
        w, h = self.raw_width, self.raw_height
        if not (0 <= x < w and 0 <= y < h):
            return None
        if self.swap_xy:
            x, y, w, h = y, x, h, w
        if self.flip_x:
            x = w - 1 - x
        if self.flip_y:
            y = h - 1 - y
        return x * (self.width - 1) // (w - 1), y * (self.height - 1) // (h - 1)


class Action:
    def __init__(self, name: str, arg: str = "", box: Box | None = None) -> None:
        self.name, self.arg, self.box = name, arg, box


def _inside(box: Box, x: int, y: int) -> bool:
    return box.x0 <= x < box.x1 and box.y0 <= y < box.y1


class Board:
    def __init__(self, config: BoardConfig) -> None:
        self.config, self.viewport = config, config.viewport
        self._sensor: Sensor | None = None
        self._pwm: PWM | None = None
        self._touch: TOUCH | None = None
        self._canvas: Image | None = None
        self._media = self._display = self._running = False
        self.camera_error = ""
        self._sounding: bool | None = None
        self._buttons: list[tuple[Box, Action, str]] = []
        self._state: tuple[str, int, str, str, str, str, bool] | None = None
        self._down: tuple[int, int] | None = None
        self._last: tuple[int, int] | None = None
        self._drag_dirty = False
        self._selected: tuple[int, Box] | None = None

    def open(self) -> None:
        from image import ARGB8888, Image
        from machine import FPIOA, PWM, TOUCH
        from media.display import Display
        from media.media import MediaManager

        if self._display:
            raise RuntimeError("面板已开启")
        c, v = self.config, self.viewport
        self.camera_error = ""
        try:
            # Bind before media init. Sensor failure must not hide unmonitored UI.
            try:
                from media.sensor import CAM_CHN_ID_0, CAM_CHN_ID_2, Sensor

                self._sensor = Sensor()
                self._sensor.reset()
                self._sensor.set_framesize(width=v.x1 - v.x0, height=v.y1 - v.y0)
                self._sensor.set_pixformat(Sensor.YUV420SP)
                self._sensor.set_framesize(
                    width=c.frame_width, height=c.frame_height, chn=CAM_CHN_ID_2
                )
                self._sensor.set_pixformat(Sensor.RGBP888, chn=CAM_CHN_ID_2)
                binding = self._sensor.bind_info(x=v.x0, y=v.y0, chn=CAM_CHN_ID_0)
                if binding["rect"] != (v.x0, v.y0, v.x1 - v.x0, v.y1 - v.y0):
                    raise ValueError("预览通道实际尺寸不匹配")
                # Firmware differs: Yahboom 2.9 exposes LAYER_VIDEO1 for channel 0,
                # the V3P0 build exposes LAYER_VIDEO0. Prefer whichever exists.
                layer = getattr(Display, "LAYER_VIDEO1", None)
                if layer is None:
                    layer = Display.LAYER_VIDEO0
                Display.bind_layer(**binding, layer=layer)
            except _DRIVER_ERRORS as exc:
                self.camera_error = "摄像头: " + str(exc)
            self._display = True
            Display.init(
                Display.ST7701, width=c.width, height=c.height, to_ide=False, osd_num=1
            )
            if (Display.width(), Display.height()) != (c.width, c.height):
                raise ValueError("LCD实际宽高与标定不符")
            self._media = True
            MediaManager.init()
            self._canvas = Image(c.width, c.height, ARGB8888)
            self._touch = TOUCH(c.touch_id)
            FPIOA().set_function(c.fpioa_pin, FPIOA.PWM0 + c.pwm_channel)
            self._pwm = PWM(c.pwm_channel, freq=c.pwm_hz, duty=0)
            self._sounding = False
        except BaseException:
            self.close()
            raise

    def start_camera(self) -> None:
        if self.camera_error or self._sensor is None:
            raise RuntimeError(self.camera_error or "摄像头未打开")
        self._sensor.run()
        self._running = True

    def capture(self) -> "Image":
        """Worker-only: keep returned owner alive until last ndarray use, before next capture."""
        from media.sensor import CAM_CHN_ID_2

        if not self._running or self._sensor is None:
            raise RuntimeError("摄像头未开始")
        img = self._sensor.snapshot(chn=CAM_CHN_ID_2)
        if (img.width(), img.height()) != (
            self.config.frame_width,
            self.config.frame_height,
        ):
            raise ValueError("OCR通道实际尺寸不匹配")
        return img

    def _sound(self, on: bool) -> None:
        if self._pwm is None:
            raise RuntimeError("蜂鸣器未就绪")
        if on != self._sounding:
            self._pwm.duty(self.config.pwm_duty if on else 0)
            self._sounding = on

    def silence(self) -> None:
        """Emergency *shutdown* of PWM only; never a substitute for acknowledging."""
        if self._pwm is not None:
            self._pwm.duty(0)
            self._sounding = False

    def render(
        self,
        stage: str,
        point: int,
        trial_text: str,
        entry: str,
        status: str,
        alarm: str,
        sounding: bool,
    ) -> None:
        """Apply arbiter's command first; never wait for touch, snapshot or a tone duration."""
        from media.display import Display

        self._sound(sounding)
        img = self._canvas
        if img is None:
            raise RuntimeError("LCD未就绪")
        state = (stage, point, trial_text, entry, status, alarm, sounding)
        if self._state == state and not self._drag_dirty:
            return
        if (
            self._state is None
            or self._state[:2] != state[:2]
            or self._state[5:] != state[5:]
        ):
            self._down = self._last = (
                None  # releases cannot activate a different page or alarm
            )
        self._drag_dirty = False
        self._state = None
        self._buttons = []
        img.clear()  # Transparent ARGB OSD over independent video layer.
        w, h = self.config.width, self.config.height
        bar = h // 6
        font = max(12, min(w // 18, bar // 2 - 1))

        def row(y: int, bottom: int, items: list[tuple[str, str, str]]) -> None:
            n = len(items)
            for i, (caption, name, arg) in enumerate(items):
                b = Box(i * w // n, y, (i + 1) * w // n, bottom)
                img.draw_rectangle(
                    b.x0,
                    b.y0,
                    b.x1 - b.x0 - 1,
                    b.y1 - b.y0 - 1,
                    color=(19, 62, 84),
                    fill=True,
                )
                img.draw_string_advanced(
                    b.x0 + 2,
                    b.y0 + 1,
                    min(font, (b.x1 - b.x0 - 4) // max(1, len(caption))),
                    caption,
                    color=(255, 255, 255),
                )
                self._buttons.append((b, Action(name, arg), caption))

        def line(y: int, text: str, danger: bool = False) -> None:
            img.draw_rectangle(
                0,
                y,
                w,
                font + 2,
                color=(145, 21, 21) if danger else (18, 30, 36),
                fill=True,
            )
            img.draw_string_advanced(1, y, font, text, color=(255, 255, 255))

        if stage == "monitor":
            if alarm:
                # Don't discard the trigger value or recovery/ack suffix on small screens.
                chunk = max(1, w // font)
                for i in range(0, len(alarm), chunk):
                    line(i // chunk * (font + 2), alarm[i : i + chunk], sounding)
            else:
                line(0, status or "监测中")
            row(
                h - bar,
                h,
                [("确认消音", "ack", "")]
                if sounding
                else [("重新设置", "settings", "")],
            )
        else:
            labels = {
                "box": "拖框",
                "trial": "核对试读",
                "low": "下限",
                "high": "上限",
                "ready": "等待手动开始",
            }
            if stage not in labels:
                raise ValueError("未知设置页")
            line(
                0,
                "未监测 "
                + str(point)
                + " "
                + labels[stage]
                + " "
                + (trial_text if stage == "trial" else entry),
            )
            if status:
                line(font + 2, status)
            if stage in ("low", "high"):
                keys = [
                    ("7", "8", "9", "DEL"),
                    ("4", "5", "6", "CLEAR"),
                    ("1", "2", "3", "+"),
                    ("0", ".", "-", "OK"),
                ]
                for i, keys_row in enumerate(keys):
                    row(
                        bar + i * (h - bar) // 4,
                        bar + (i + 1) * (h - bar) // 4,
                        [(k, "key", k) for k in keys_row],
                    )
            elif stage == "trial":
                row(
                    h - bar,
                    h,
                    [("重新框选", "select", str(point)), ("核对", "key", "OK")],
                )
            else:
                row(
                    h - bar,
                    h - bar // 2,
                    [(str(i), "select", str(i)) for i in range(1, 7)],
                )
                options = [("改下限", "low", ""), ("改上限", "high", "")]
                if stage == "ready":
                    options.append(("开始监测", "start", ""))
                row(h - bar // 2, h, options)
        if (
            stage == "box"
            and self._down
            and self._last
            and _inside(self.viewport, *self._down)
            and _inside(self.viewport, *self._last)
        ):
            x, y = self._down
            xx, yy = self._last
            img.draw_rectangle(
                min(x, xx),
                min(y, yy),
                abs(xx - x) + 1,
                abs(yy - y) + 1,
                color=(255, 240, 0),
                fill=False,
            )
        elif stage == "trial" and self._selected and self._selected[0] == point:
            b = self._selected[1]
            img.draw_rectangle(
                b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0, color=(255, 240, 0), fill=False
            )
        Display.show_image(img)
        self._state = state

    def poll(self) -> Action | None:
        from machine import TOUCH

        if self._touch is None:
            raise RuntimeError("触摸未就绪")
        points = self._touch.read(1)
        if not points:
            return None  # no new event, not a release
        pt = points[0]
        xy = self.config.touch_xy(pt.x, pt.y)
        self._drag_dirty = bool(self._state and self._state[0] == "box")
        if xy is None:
            self._down = self._last = None
            return None
        if pt.event == TOUCH.EVENT_DOWN:
            self._down = self._last = xy
        elif pt.event == TOUCH.EVENT_MOVE and self._down is not None:
            self._last = xy
        elif pt.event == TOUCH.EVENT_UP:
            down = self._down
            self._down = self._last = None
            if down is not None and self._state is not None:
                for b, act, _ in self._buttons:
                    if _inside(b, *down) and _inside(b, *xy):
                        return act
                if (
                    self._state[0] == "box"
                    and _inside(self.viewport, *down)
                    and _inside(self.viewport, *xy)
                ):
                    x, y = down
                    xx, yy = xy
                    if x != xx and y != yy:
                        selected = Box(
                            min(x, xx), min(y, yy), max(x, xx) + 1, max(y, yy) + 1
                        )
                        self._selected = self._state[1], selected
                        return Action("box", box=selected)
        return None

    def close(self) -> None:
        """Attempt every release even if a vendor cleanup fails."""
        problems = []
        if self._pwm is not None:
            try:
                self._pwm.duty(0)
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
            try:
                self._pwm.deinit()
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
        self._pwm = None
        if self._touch is not None:
            try:
                self._touch.deinit()
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
        self._selected = None
        if self._sensor is not None:
            try:
                self._sensor.stop()
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
        self._sensor = None
        if self._display:
            from media.display import Display

            try:
                Display.deinit()
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
        if self._media:
            from media.media import MediaManager

            try:
                MediaManager.deinit()
            except _DRIVER_ERRORS as exc:
                problems.append(str(exc))
        self._media = self._display = self._running = False
        self._canvas = self._touch = self._sounding = self._state = self._down = (
            self._last
        ) = None
        self._buttons = []
        if problems:
            raise RuntimeError("; ".join(problems))
