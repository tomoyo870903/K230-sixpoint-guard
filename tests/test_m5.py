from collections.abc import Mapping

import pytest

from sixpoint.contracts import Box, Config, Event, Observation
from sixpoint.timing import Timing
from tests.fakes import Clock


def limits() -> tuple[Config, ...]:
    return tuple(Config(Box(i, 0, i + 1, 1), "0", "100") for i in range(6))


def batch(at: int, changes: Mapping[int, str | None]) -> list[Observation]:
    return [Observation(7, i, at, at, changes.get(i, "50")) for i in range(1, 7)]


def summary(events: list[Event]) -> list[tuple[int, str, int, str | None]]:
    return [(e.point, e.kind, e.at, e.text) for e in events]


def test_invalid_inputs() -> None:
    for fresh in (0, 3000, 3001):
        with pytest.raises(ValueError):
            Timing(7, limits(), 0, fresh)
    with pytest.raises(ValueError):
        Timing(7, (), 0, 50)
    c = limits()
    c[2].low = "101"
    with pytest.raises(ValueError):
        Timing(7, c, 0, 50)
    t = Timing(7, limits(), 5, 50)
    with pytest.raises(ValueError):
        t.step(4, [])


def test_same_value_different_limits_exact_boundary_tail_zeros_and_snapshot() -> None:
    c = limits()
    c[0].low = c[0].high = "-0.00"
    c[1].low, c[1].high = "-01.10", "-1.10000"
    c[2].low = c[2].high = "1.00000000000000000000001"
    t = Timing(7, c, 0, 1000)
    c[0].low = "-100"
    base: dict[int, str | None] = {
        1: "-1.1000",
        2: "-1.1000",
        3: "1.00000000000000000000002",
        4: "+100.00",
        5: "-0",
    }
    clock = Clock()
    for dt in (0, 1000, 1000, 999):
        clock.advance(dt)
        assert t.step(clock.now, batch(clock.now, base)) == []
    clock.advance(1)
    ev = t.step(clock.now, batch(clock.now, base))
    assert [e.epoch for e in ev] == [7, 7]
    assert summary(ev) == [(1, "low", 3000, base[1]), (3, "high", 3000, base[3])]
    assert t.active_at == [3000, None, 3000, None, None, None]
    assert t.step(3100, batch(3100, {1: "0", 3: "1.000000000000000000000010"})) == []
    assert t.statuses[0] == t.statuses[2] == "normal"
    assert t.active_at == [None] * 6


def test_1b_shift_direction_and_snapshot_from_qualifying_frame() -> None:
    t = Timing(7, limits(), 0, 1000)
    for at, value in [
        (0, "105"),
        (1000, "109"),
        (2000, "-5"),
        (3000, "-6"),
        (4000, "-7"),
        (4999, "-8"),
    ]:
        assert t.step(at, batch(at, {4: value})) == []
    assert (
        t.step(5000, []) == []
    )  # a numeric trigger requires another trusted observation
    assert summary(t.step(5100, batch(5100, {4: "-6.00"}))) == [
        (4, "low", 5000, "-6.00")
    ]
    assert t.step(5200, batch(5200, {4: "-200"})) == []


def test_interrupted_high_never_accumulates_and_2b_rearms() -> None:
    t = Timing(7, limits(), 0, 1000)
    events: list[Event] = []
    for at in range(0, 12001, 1000):
        text = None if at in (2000, 7000) else "105"
        events += t.step(at, batch(at, {1: text}))
        if at == 8000:
            assert t.active_at[0] is None and t.statuses[0] == "high"
    assert summary(events) == [(1, "high", 6000, "105"), (1, "high", 11000, "105")]


def test_continuous_fault_then_readable_overlimit_rearms_no_repeat() -> None:
    t = Timing(7, limits(), 0, 1000)
    events: list[Event] = []
    for at in range(0, 13001, 1000):
        text = "105" if at < 4000 else ("not a number" if at < 9000 else "-5.0")
        events.extend(t.step(at, batch(at, {1: text})))
    assert summary(events) == [
        (1, "high", 3000, "105"),
        (1, "fault", 7000, None),
        (1, "low", 12000, "-5.0"),
    ]


def test_only_three_stops_preview_and_other_five_keep_advancing() -> None:
    t = Timing(7, limits(), 0, 1000)
    assert t.step(0, batch(0, {3: "105"})) == []
    for at in (1000, 2000, 2999, 3000, 4000):
        live = [o for o in batch(at, {2: "105"}) if o.point != 3]
        events = t.step(at, live)
        if at < 3000:
            assert not events
        elif at == 3000:
            assert summary(events) == [(3, "fault", 3000, None)]
        else:
            assert summary(events) == [(2, "high", 4000, "105")]
    assert t.statuses == ["normal", "high", "fault", "normal", "normal", "normal"]
    assert not t.step(4001, batch(4001, {}))
    assert t.statuses == ["normal"] * 6


def test_full_outage_no_new_data_and_recovery_that_straddles_outage() -> None:
    t = Timing(7, limits(), 50, 500)
    assert t.step(3049, []) == []
    # First post-gap sample can end a fault but must not erase its trigger.
    events = t.step(3050, batch(3050, {}))
    assert summary(events) == [(i, "fault", 3050, None) for i in range(1, 7)]
    assert t.active_at == [None] * 6 and t.statuses == ["normal"] * 6
    events = t.step(7050, [])
    assert summary(events) == [(i, "fault", 6050, None) for i in range(1, 7)]
    assert not t.step(7500, [])


def test_fault_matures_at_recovery_and_same_kind_gets_new_generation() -> None:
    t = Timing(7, limits(), 0, 1000)
    for at in (0, 1000, 2000, 2999):
        assert not t.step(at, batch(at, {2: None, 6: "-1"}))
    # First reliable recovery arrives exactly at the unreadable interval's deadline.
    assert summary(t.step(3000, batch(3000, {6: "-1.0"}))) == [
        (2, "fault", 3000, None),
        (6, "low", 3000, "-1.0"),
    ]
    assert t.active_at[1] is None and t.active_at[5] == 3000
    # Two out-of-arrival-order observations during one poll: boundary then low again.
    assert not t.step(
        3010, [Observation(7, 6, 3008, 3008, "-2"), Observation(7, 6, 3002, 3002, "0")]
    )
    assert t.statuses[5] == "low" and t.active_at[5] is None
    for at in (4000, 5000, 6000):
        assert not t.step(at, batch(at, {6: "-2"}))
    assert summary(t.step(6010, batch(6010, {6: "-2.00"}))) == [
        (6, "low", 6008, "-2.00")
    ]
    assert t.active_at[5] == 6008


def test_short_outage_or_single_second_numeric_does_not_trigger() -> None:
    t = Timing(7, limits(), 0, 600)
    for at in (0, 500, 1000, 1500):
        assert not t.step(at, batch(at, {3: "101" if at < 1000 else "100"}))
    assert not t.step(3100, batch(3100, {3: "101"}))  # outage shorter than 3000
    for at in (3600, 4100, 4600, 5100, 5600):
        assert not t.step(at, batch(at, {3: "102"}))
    assert summary(t.step(6100, batch(6100, {3: "103"}))) == [(3, "high", 6100, "103")]


def test_epoch_age_seq_order_and_future_packets_do_not_refresh() -> None:
    t = Timing(7, limits(), 100, 500)
    assert (
        t.step(200, [Observation(7, 1, 3, 151, "105"), Observation(7, 1, 2, 150, "0")])
        == []
    )
    assert t.statuses[0] == "high"
    bad = [
        (6, 1, 99, 160),
        (7, 0, 99, 160),
        (7, 7, 99, 160),
        (7, 1, 3, 161),
        (7, 1, 4, 150),
        (7, 1, 4, 151),
        (7, 1, 4, 500),
        (7, 2, 1, 99),
    ]
    assert not t.step(210, [Observation(e, p, s, a, "0") for e, p, s, a in bad])
    assert t.statuses[0] == "high"
    assert not t.step(660, [Observation(7, 1, 5, 159, "0")])  # expired before return
    assert t.statuses[0] == "fault"
    assert summary(t.step(3151, [])) == [
        *((p, "fault", 3100, None) for p in range(2, 7)),
        (1, "fault", 3151, None),
    ]
    # A later sequence can provide current recovery without revoking the
    # previously published watchdog event, even if captured just before it.
    assert not t.step(3200, [Observation(7, 1, 8, 3150, "50")])
    assert t.statuses[0] == "normal" and t.active_at[0] is None


def test_capture_time_tie_across_returns_and_peer_never_returns() -> None:
    t = Timing(7, limits(), 0, 1000)
    for at in (0, 1000, 2000, 2999):
        assert not t.step(at, batch(at, {2: "105", 5: "110"}))
    assert not t.step(3000, [Observation(7, 5, 3000, 3000, "112")])
    assert summary(t.step(3050, [Observation(7, 2, 3000, 3000, "106")])) == [
        (2, "high", 3000, "106"),
        (5, "high", 3000, "112"),
    ]
    # Another run: the slow tied contender stalls; don't wait indefinitely.
    t = Timing(7, limits(), 0, 1000)
    for at in (0, 1000, 2000, 2999):
        assert not t.step(at, batch(at, {2: "105", 5: "110"}))
    assert not t.step(3000, [Observation(7, 5, 3000, 3000, "112")])
    assert summary(t.step(4000, [])) == [(5, "high", 3000, "112")]


def test_confirm_drains_only_already_qualified_fenced_events() -> None:
    t = Timing(7, limits(), 0, 1000)
    for at in (0, 1000, 2000, 2999):
        changes = {4: "101"} if at == 0 else {4: "101", 5: "102", 2: "103", 1: "104"}
        assert not t.step(at, batch(at, changes))
    assert summary(t.step(3000, batch(3000, changes))) == [(4, "high", 3000, "101")]
    # ④ is sounding. At the next poll ⑤ and ② have already qualified but
    # cannot publish normally because same-time ① has not returned yet.
    assert not t.step(
        4000,
        [Observation(7, 5, 4000, 4000, "102"), Observation(7, 2, 4000, 4000, "103")],
    )
    assert summary(t.take_qualified()) == [
        (2, "high", 4000, "103"),
        (5, "high", 4000, "102"),
    ]
    assert not t.take_qualified()
    # ① was not yet qualified at confirmation and is not suppressed. ②⑤ never replay.
    assert summary(t.step(4000, [Observation(7, 1, 4000, 4000, "104")])) == [
        (1, "high", 4000, "104")
    ]
    assert not t.step(4001, batch(4001, changes))


def test_first_unreadable_starts_on_capture_not_arrival_and_all_occluded() -> None:
    t = Timing(7, limits(), 100, 750)
    for at in (200, 850, 1500, 2200, 2900):
        assert not t.step(at + 20, batch(at, dict.fromkeys(range(1, 7))))
    assert not t.step(3199, [])
    assert summary(t.step(3200, batch(3200, dict.fromkeys(range(1, 7))))) == [
        (i, "fault", 3200, None) for i in range(1, 7)
    ]


def test_q2_on_time_recovery_in_flight_at_unreadable_deadline() -> None:
    t = Timing(7, limits(), 0, 800)
    for at in (0, 600, 1200, 1800, 2400, 2800):
        assert not t.step(at, batch(at, {3: None}))
    assert not t.step(3000, [])  # no evidence yet for 3000, stream still fresh
    assert not t.step(3010, batch(2999, {}))
    assert t.statuses[2] == "normal" and t.active_at[2] is None


def test_unreadable_stream_stops_just_before_deadline() -> None:
    t = Timing(7, limits(), 0, 800)
    for at in (0, 600, 1200, 1800, 2400, 2800):
        assert not t.step(at, batch(at, {3: None}))
    assert not t.step(3000, [])
    assert not t.step(
        3600, []
    )  # at exactly freshness limit one valid result could still arrive
    assert summary(t.step(3601, [])) == [(3, "fault", 3000, None)]
