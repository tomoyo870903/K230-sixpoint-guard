import pytest

from sixpoint.arbiter import Arbiter
from sixpoint.contracts import Event
from tests.fakes import Clock


def state(a: Arbiter, events: list[Event], active: list[Event]) -> None:
    statuses = ["normal"] * 6
    times: list[int | None] = [None] * 6
    for e in active:
        statuses[e.point - 1], times[e.point - 1] = e.kind, e.at
    a.update(events, statuses, times)


def expect(a: Arbiter, e: Event, sounds: bool, recovered: bool = False) -> None:
    view = a.shown
    assert view is not None
    assert (view.epoch, view.point, view.kind, view.at, view.text) == (
        e.epoch,
        e.point,
        e.kind,
        e.at,
        e.text,
    )
    assert a.sounding is sounds and a.recovered is recovered


def preview(a: Arbiter) -> None:
    assert a.shown is None and not a.sounding and not a.recovered


def test_logical_time_not_return_order() -> None:
    a = Arbiter(1)
    early = Event(1, 4, "low", 3000, "-88.70")
    late = Event(1, 1, "high", 3001, "105")
    state(a, [late, early], [early, late])
    expect(a, early, True)


@pytest.mark.parametrize(("points", "winner"), [([5, 2], 2), ([6, 5, 4, 3, 2, 1], 1)])
def test_same_instant_smallest_point(points: list[int], winner: int) -> None:
    a = Arbiter(1)
    kind = "fault" if len(points) == 6 else "high"
    text = None if kind == "fault" else "105"
    events = [Event(1, p, kind, 3000, text) for p in points]
    state(a, events, events)
    expect(a, Event(1, winner, kind, 3000, text), True)


def test_3b_one_ack_no_rotation_new_trigger() -> None:
    clock = Clock()
    a = Arbiter(1)
    clock.advance(3000)
    four = Event(1, 4, "high", clock.now, "105")
    state(a, [four], [four])
    clock.advance(1)
    one = Event(1, 1, "low", clock.now, "-5")
    state(a, [one], [one, four])
    expect(a, four, True)
    a.confirm()
    expect(a, four, False)
    state(a, [], [one])
    preview(a)
    state(a, [one, four], [one])
    preview(a)
    clock.advance(3000)
    three = Event(1, 3, "fault", clock.now, None)
    state(a, [three], [one, three])
    expect(a, three, True)


def test_snapshot_survives_recovery_and_same_direction_generation() -> None:
    a = Arbiter(1)
    locked = Event(1, 3, "high", 3000, "105.00")
    incoming = Event(1, 3, "high", 3000, "105.00")
    state(a, [incoming], [incoming])
    incoming.text = "106"
    external = a.shown
    assert external is not None
    external.point, external.text = 1, "107"
    expect(a, locked, True)
    state(a, [], [])
    expect(a, locked, True, True)
    later = Event(1, 3, "high", 7000, "109")
    state(a, [later], [later])
    expect(a, locked, True, True)
    a.confirm()
    preview(a)
    state(a, [later], [later])
    preview(a)


def test_2b_and_fault_acknowledgement() -> None:
    a = Arbiter(4)
    first = Event(4, 2, "high", 3000, "105")
    state(a, [first], [first])
    a.confirm()
    a.update([], ["normal", "fault"] + ["normal"] * 4, [None] * 6)
    preview(a)
    a.update([], ["normal", "high"] + ["normal"] * 4, [None] * 6)
    preview(a)
    second = Event(4, 2, "high", 7000, "105")
    state(a, [second], [second])
    expect(a, second, True)
    a.confirm()
    fault = Event(4, 2, "fault", 10001, None)
    state(a, [fault], [fault])
    expect(a, fault, True)
    a.confirm()
    state(a, [fault], [fault])
    expect(a, fault, False)
    state(a, [], [])
    preview(a)


def test_epoch_replay_and_invalid_state() -> None:
    a = Arbiter(2)
    a.confirm()
    stale = Event(1, 1, "high", 3000, "105")
    state(a, [stale], [])
    preview(a)
    for point in (0, 7):
        with pytest.raises(ValueError, match="point"):
            state(a, [Event(2, point, "fault", 4000, None)], [])
    for n, m in ((5, 6), (6, 7)):
        with pytest.raises(ValueError, match="six"):
            a.update([], ["normal"] * n, [None] * m)
    ok = Event(2, 1, "high", 3000, "105")
    state(a, [ok], [ok])
    expect(a, ok, True)
