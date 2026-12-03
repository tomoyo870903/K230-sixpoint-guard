"""CanMV composition root. No simulator fallback; I/O lives behind explicit launch."""

import json

from sixpoint.contracts import Box, Frame, Observation
from sixpoint.controller import Controller, Request
from sixpoint.mapping import FrameGate, PreviewMap
from sixpoint.panel import Board, BoardConfig
from sixpoint.recognition import BoardRecognizer

# Recoverable failures exposed by Python/CanMV adapters. Never catch system exit.
IO_FAILURES = (
    OSError,
    RuntimeError,
    ValueError,
    MemoryError,
    ImportError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    AssertionError,
)


class Mailbox:
    """Never hold a mutex during vendor I/O; no unbounded frame backlog."""

    def __init__(self) -> None:
        import _thread

        self.lock = _thread.allocate_lock()
        self.request: Request | None = None
        self.results: list[Observation] = []
        self.trial: tuple[int, str | None] | None = None
        self.health: tuple[str | None, str | None] | None = None
        self.stop = False
        self.done = False
        self.last_scan_ms = 0
        self.max_scan_ms = 0
        self.max_tick_ms = 0

    def drain(self, app: Controller, clock: "Clock") -> int:
        with self.lock:
            obs, self.results = self.results, []
            trial, self.trial = self.trial, None
            health, self.health = self.health, None
        now = (
            clock.now()
        )  # after snapshot: a real queued capture cannot be in the future
        if health is not None:
            app.check(*health)
        app.tick(now, obs)
        if trial is not None:
            app.trial(*trial)
        return now


class Clock:
    def __init__(self) -> None:
        import _thread

        from utime import ticks_ms

        self.lock = _thread.allocate_lock()
        self.last = ticks_ms()
        self.elapsed = 0

    def now(self) -> int:
        from utime import ticks_diff, ticks_ms

        with self.lock:
            curr = ticks_ms()
            self.elapsed += ticks_diff(curr, self.last)
            self.last = curr
            return self.elapsed


def worker(board: Board, assets: str, bus: Mailbox, clock: Clock) -> None:
    from utime import sleep_ms

    recognizer: BoardRecognizer | None = None
    try:
        camera_error = model_error = None
        try:
            board.start_camera()
            board.capture()  # actual first snapshot, not merely successful import
        except IO_FAILURES as exc:
            camera_error = str(exc) or "无法取图"
        try:
            recognizer = BoardRecognizer(assets)
        except IO_FAILURES as exc:
            model_error = str(exc) or "加载失败"
        with bus.lock:
            bus.health = camera_error, model_error
        if camera_error is not None or recognizer is None:
            return
        seq = 0
        gate = FrameGate()
        last_trial = -1
        while True:
            with bus.lock:
                if bus.stop:
                    break
                req = bus.request
                waiting = bool(bus.results) or bus.trial is not None
            if (
                req is None
                or waiting
                or (req.box is not None and req.token == last_trial)
            ):
                sleep_ms(5)
                continue
            seq += 1
            at = clock.now()
            try:
                owner = board.capture()
                frame = Frame(
                    seq, at, owner.width(), owner.height(), owner.to_numpy_ref()
                )
            except IO_FAILURES:
                # Absence advances the per-point watchdog. Never reuse an old frame.
                if req.box is not None:
                    with bus.lock:
                        bus.trial = req.token, None
                    last_trial = req.token
                sleep_ms(10)
                continue
            if req.box is None and not gate.accept(frame, clock.now()):
                sleep_ms(5)
                continue
            boxes = (
                (req.box,) if req.box is not None else tuple(c.box for c in req.configs)
            )
            completed = 0
            for point, box in enumerate(boxes, 1):
                reason = "capture/read failure"
                try:
                    reading = recognizer.read(frame, box)
                    text, reason = reading.text, reading.reason or ""
                except IO_FAILURES:
                    text = None
                if req.box is not None:
                    # Trial reads are operator-initiated and rare: show why a read failed.
                    print(
                        "trial box=",
                        box.x1 - box.x0,
                        "x",
                        box.y1 - box.y0,
                        "raw=",
                        repr(text),
                        "reason=",
                        reason,
                    )
                with bus.lock:
                    if bus.stop or req is not bus.request:
                        break
                    if req.box is None:
                        bus.results.append(Observation(req.epoch, point, seq, at, text))
                        completed += 1
                    else:
                        bus.trial = req.token, text
                        last_trial = req.token
            if completed == 6:
                duration = clock.now() - at
                with bus.lock:
                    bus.last_scan_ms = duration
                    bus.max_scan_ms = max(bus.max_scan_ms, duration)
    finally:
        try:
            if recognizer is not None:
                recognizer.close()
        finally:
            with bus.lock:
                bus.done = True


def run(config: BoardConfig, fresh_ms: int, assets: str) -> None:
    from utime import sleep_ms

    if not 0 < fresh_ms < 3000:
        raise ValueError("请提供经台架测量的新鲜度窗口（0～3000ms，不含端点）")
    board = Board(config)
    app = Controller(
        PreviewMap(config.frame_width, config.frame_height, config.viewport), fresh_ms
    )
    board.open()
    try:
        import _thread

        clock, bus = Clock(), Mailbox()
    except IO_FAILURES as exc:
        # No single-threaded inference fallback: a blocked call would silence the watchdog.
        try:
            app.check("后台采集不可用：" + str(exc), "未加载")
            board.render("box", 1, "", "", app.session.reason or "未监测", "", False)
            while True:
                sleep_ms(100)
        finally:
            board.close()
    started = False
    try:
        try:
            _thread.start_new_thread(worker, (board, assets, bus, clock))
            started = True
        except IO_FAILURES as exc:
            app.check("后台采集不可用：" + str(exc), "未加载")
        previous = clock.now()
        while True:
            now = bus.drain(app, clock)
            bus.max_tick_ms = max(bus.max_tick_ms, now - previous)
            previous = now
            touch = board.poll()
            if touch is not None:
                app.action(touch.name, touch.arg, touch.box, now)
            with bus.lock:
                bus.request = app.work
            board.render(
                "monitor" if app.session.monitoring else app.settings.stage,
                app.settings.point,
                app.settings.trial_text,
                app.settings.entry,
                app.session.reason or app.notice or "",
                app.alarm(),
                app.sounding,
            )
            sleep_ms(5)
    finally:
        with bus.lock:
            bus.stop = True
        # Never release camera/AI memory while a native call may still own it.
        deadline = clock.now() + 500
        while started and not bus.done and clock.now() < deadline:
            sleep_ms(5)
        print(
            "six-point max scan / control gap (ms):", bus.max_scan_ms, bus.max_tick_ms
        )
        if not started or bus.done:
            board.close()
        else:
            board.silence()
            raise RuntimeError(
                "采集未退出，禁止热重启或释放仍使用的内存，请遵循现场停机规程"
            )


def launch(root: str) -> None:
    """This candidate ships WITHOUT a physical profile. No guessed pin writes."""
    with open(root + "/site.json") as source:
        p = json.load(source)
    if p.get("profile_version") != 1 or p.get("bench_verified") is not True:
        raise ValueError("没有已核验的现场配置，禁止启用外设")
    int_keys = (
        "width",
        "height",
        "frame_width",
        "frame_height",
        "touch_id",
        "raw_width",
        "raw_height",
        "pwm_channel",
        "pwm_hz",
        "pwm_duty",
        "fpioa_pin",
        "fresh_ms",
    )
    if any(type(p[k]) is not int for k in int_keys) or any(
        type(p[k]) is not bool for k in ("swap_xy", "flip_x", "flip_y")
    ):
        raise ValueError("标定配置字段类型错误")
    roi = p["viewport"]
    if (
        not isinstance(roi, list)
        or len(roi) != 4
        or any(type(n) is not int for n in roi)
    ):
        raise ValueError("预览有效区须为四个实测整数")
    cfg = BoardConfig(
        p["panel"],
        p["width"],
        p["height"],
        Box(*roi),
        p["frame_width"],
        p["frame_height"],
        p["touch_id"],
        p["raw_width"],
        p["raw_height"],
        p["swap_xy"],
        p["flip_x"],
        p["flip_y"],
        p["pwm_channel"],
        p["pwm_hz"],
        p["pwm_duty"],
        p["fpioa_pin"],
    )
    run(cfg, p["fresh_ms"], root + "/mp_deployment_source")
