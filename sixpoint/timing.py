"""M5: capture-time continuity and per-point inference progress, in unwrapped ms."""

from sixpoint.contracts import Config, Event, Observation, compare

HOLD_MS = 3000


class Timing:
    def __init__(
        self, epoch: int, configs: tuple[Config, ...], start: int, fresh_ms: int
    ) -> None:
        if len(configs) != 6 or not 0 < fresh_ms < HOLD_MS:
            raise ValueError(
                "need six points and freshness strictly between 0 and 3000 ms"
            )
        self._limits = [(c.low, c.high) for c in configs]
        if any(compare(low, high) > 0 for low, high in self._limits):
            raise ValueError("inverted limits")
        self._epoch, self._now, self._fresh = epoch, start, fresh_ms
        self._seq = [-1] * 6
        self._last = [start] * 6
        self._since = [start] * 6
        self.statuses = ["fault"] * 6  # no reliable value yet
        self.active_at: list[int | None] = [None] * 6
        self._pending: list[Event] = []

    def _change(self, i: int, kind: str, at: int) -> None:
        if self.statuses[i] != kind:
            self.statuses[i], self._since[i], self.active_at[i] = kind, at, None

    def _qualify(self, i: int, through: int, text: str | None) -> None:
        deadline = self._since[i] + HOLD_MS
        if through >= deadline and self.active_at[i] is None:
            self.active_at[i] = deadline
            self._pending.append(
                Event(self._epoch, i + 1, self.statuses[i], deadline, text)
            )

    def _gap(self, i: int, through: int) -> None:
        # Charge a detected outage to its last evidence, not detection/poll time.
        if through - self._last[i] > self._fresh:
            self._change(i, "fault", self._last[i])
            self._qualify(i, through, None)

    def _kind(self, i: int, text: str | None) -> str:
        low, high = self._limits[i]
        if text is not None:
            try:
                if compare(text, low) < 0:
                    return "low"
                if compare(text, high) > 0:
                    return "high"
                return "normal"
            except ValueError:
                pass  # Defensive: malformed trusted-number payload is unreadable.
        return "fault"

    def take_qualified(self) -> list[Event]:
        """Drain already-qualified but group-fenced triggers at a sounding confirmation."""
        qualified = sorted(self._pending, key=lambda e: (e.at, e.point))
        self._pending = []
        return qualified

    def step(self, now: int, observations: list[Observation]) -> list[Event]:
        if now < self._now:
            raise ValueError("control clock moved backwards")
        self._now = now
        for o in sorted(observations, key=lambda v: (v.at, v.seq, v.point)):
            if (
                o.epoch != self._epoch
                or not 1 <= o.point <= 6
                or not 0 <= now - o.at <= self._fresh
            ):
                continue
            i = o.point - 1
            if o.seq <= self._seq[i] or o.at < self._last[i]:
                continue
            if self._seq[i] >= 0 and o.at == self._last[i]:
                continue  # no independent evidence of time progression
            if self._seq[i] == -1 and o.at - self._last[i] <= self._fresh:
                self._since[i] = o.at  # first timely unreadable starts at capture
            self._gap(i, o.at)  # recovery delivery may straddle a complete outage
            # Fresh frames still in flight may have captured recovery before the
            # deadline. Only settle a live unreadable segment up to capture time.
            if self.statuses[i] == "fault":
                self._qualify(i, o.at, None)
            self._seq[i], self._last[i] = o.seq, o.at
            kind = self._kind(i, o.text)
            self._change(i, kind, o.at)
            if kind in ("high", "low"):
                self._qualify(i, o.at, o.text)

        unresolved: list[int] = []
        for i in range(6):
            self._gap(i, now)
            if self.statuses[i] != "normal" and self.active_at[i] is None:
                # In-flight evidence could still qualify this point. Hold tied or
                # later triggers until that evidence arrives or the point expires.
                unresolved.append(self._since[i] + HOLD_MS)
        fence = min(unresolved) if unresolved else now + 1
        ready = [e for e in self._pending if e.at < fence]
        self._pending = [e for e in self._pending if e.at >= fence]
        return sorted(ready, key=lambda e: (e.at, e.point))
