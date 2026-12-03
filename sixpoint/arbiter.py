"""M6: bounded acknowledgement state; do not rotate through old alarms."""

from sixpoint.contracts import Event


def _copy(e: Event) -> Event:
    return Event(e.epoch, e.point, e.kind, e.at, e.text)


class Arbiter:
    def __init__(self, epoch: int) -> None:
        self.epoch = epoch
        self.sounding = self.recovered = False
        self._shown: Event | None = None
        self._seen: list[int | None] = [None] * 6
        self._pending: list[Event | None] = [None] * 6

    @property
    def shown(self) -> Event | None:
        return None if self._shown is None else _copy(self._shown)

    def update(
        self, events: list[Event], statuses: list[str], active_at: list[int | None]
    ) -> None:
        if len(statuses) != 6 or len(active_at) != 6:
            raise ValueError("expected six point states and generations")
        for e in sorted(events, key=lambda x: (x.at, x.point)):
            if e.epoch != self.epoch:
                continue
            if not 1 <= e.point <= 6:
                raise ValueError("point not in 1..6")
            i = e.point - 1
            seen = self._seen[i]
            if seen is not None and e.at <= seen:
                continue
            self._seen[i] = e.at
            snapshot = _copy(e)
            self._pending[i] = snapshot
            if not self.sounding:
                self._shown = snapshot
                self.sounding = True
        shown = self._shown
        if shown is not None:
            i = shown.point - 1
            self.recovered = statuses[i] != shown.kind or active_at[i] != shown.at
            if self.recovered and not self.sounding:
                self._clear_display()

    def _clear_display(self) -> None:
        self._shown = None
        self.recovered = False

    def confirm(self) -> None:
        self._pending = [None] * 6
        self.sounding = False
        if self.recovered:
            self._clear_display()
