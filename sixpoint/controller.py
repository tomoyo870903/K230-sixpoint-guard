"""Single-owner UI/control tick. No blocking capture or inference is called here."""

from sixpoint.arbiter import Arbiter
from sixpoint.contracts import Box, Config, Observation
from sixpoint.mapping import PreviewMap
from sixpoint.session import Session
from sixpoint.settings import Settings
from sixpoint.timing import Timing


class Request:
    """A detached work order, valid only for this epoch or single trial token."""

    def __init__(
        self,
        epoch: int,
        configs: tuple[Config, ...],
        token: int,
        point: int,
        box: Box | None,
    ) -> None:
        self.epoch, self.configs, self.token, self.point, self.box = (
            epoch,
            configs,
            token,
            point,
            box,
        )


class Controller:
    def __init__(self, mapping: PreviewMap, fresh_ms: int) -> None:
        self.mapping, self.fresh_ms = mapping, fresh_ms
        self.session, self.settings = Session(), Settings()
        self.timing: Timing | None = None
        self.arbiter: Arbiter | None = None
        self.work: Request | None = None
        self.notice = ""

    def check(self, camera_error: str | None, model_error: str | None) -> None:
        self.session.check(camera_error, model_error)

    def tick(self, now: int, observations: list[Observation]) -> None:
        if self.timing is not None and self.arbiter is not None:
            events = self.timing.step(now, observations)
            self.arbiter.update(events, self.timing.statuses, self.timing.active_at)

    @property
    def sounding(self) -> bool:
        return self.arbiter is not None and self.arbiter.sounding

    def alarm(self) -> str:
        arb = self.arbiter
        if arb is None or arb.shown is None:
            return ""
        e = arb.shown
        kind = {"high": "上越限", "low": "下越限", "fault": "识别故障"}[e.kind]
        suffix = (
            ("已恢复，待确认" if arb.recovered else "待确认")
            if arb.sounding
            else "已确认，仍异常"
        )
        return (
            "①②③④⑤⑥"[e.point - 1]
            + " "
            + kind
            + ("：" + e.text if e.text is not None else "")
            + "｜"
            + suffix
        )

    def trial(self, token: int, text: str | None) -> None:
        if self.settings.trial(token, text):
            self.work = None

    def action(self, name: str, arg: str, box: Box | None, now: int) -> None:
        self.notice = ""
        try:
            self._action(name, arg, box, now)
        except ValueError as exc:
            self.notice = str(exc)

    def _action(self, name: str, arg: str, box: Box | None, now: int) -> None:
        if name == "ack":
            if (
                self.arbiter is not None
                and self.timing is not None
                and self.arbiter.sounding
            ):
                self.arbiter.update(
                    self.timing.take_qualified(),
                    self.timing.statuses,
                    self.timing.active_at,
                )
                self.arbiter.confirm()
            return
        if name == "settings":
            if not self.session.reselect(self.sounding):
                raise ValueError("请先确认报警")
            self.timing = self.arbiter = self.work = None
            self.settings.select(self.settings.point)
            return
        if self.session.monitoring:
            raise ValueError("请先进入设置")
        if name == "start":
            configs = self.settings.configs()
            epoch = self.session.start(configs)
            self.timing = Timing(epoch, self.session.configs, now, self.fresh_ms)
            self.arbiter = Arbiter(epoch)
            self.work = Request(epoch, self.session.configs, 0, 0, None)
        elif name == "box" and box is not None:
            roi = self.mapping.to_source(box)
            token = self.settings.set_box(roi)
            self.work = Request(0, (), token, self.settings.point, roi)
        elif name == "select":
            # Optional field suffix lets operators edit only the lower/upper bound.
            fields = arg.split(":")
            self.settings.select(
                int(fields[0]), fields[1] if len(fields) == 2 else "box"
            )
            self.work = None
        elif name in ("low", "high"):
            self.settings.select(self.settings.point, name)
            self.work = None
        elif name == "key":
            self.settings.key(arg)
        else:
            raise ValueError("无效操作")
