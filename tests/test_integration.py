import pytest

from sixpoint.contracts import Observation, compare
from tools.sim import Simulator


def setup_six(sim: Simulator) -> None:
    for x in range(6):
        sim.execute(f"box {x * 30} 0 {x * 30 + 20} 16")
        sim.execute("trial 10.00")
        for k in ("OK", "0", "OK", "1", "0", "0", "OK"):
            sim.execute("key " + k)
    assert sim.app.settings.stage == "ready"
    assert not sim.app.session.monitoring


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("-88.70", "-88.7", 0),
        ("-1", "+2", -1),
        ("0.009", "0.09", -1),
        ("-10", "-9", -1),
        ("+000.0", "-0", 0),
        ("2", "1", 1),
    ],
)
def test_decimal(a: str, b: str, expected: int) -> None:
    assert compare(a, b) == expected


def test_setup_trial_no_alarm_start_ack_reselect_late_old_round() -> None:
    sim = Simulator()
    setup_six(sim)
    sim.execute("tick 4000")
    assert not sim.app.sounding
    sim.execute("start")
    old = sim.app.session.epoch
    for dt in (0, 1000, 1000, 999):
        sim.execute(f"tick {dt} 10 10 105.00 10 10 10")
        assert not sim.app.sounding
    sim.execute("tick 1 10 10 105.00 10 10 10")
    assert sim.app.sounding and "③ 上越限：105.00" in sim.app.alarm()
    sim.execute("settings")
    assert sim.app.session.monitoring and "确认" in sim.app.notice
    sim.execute("tick 1 10 10 100 10 10 10")
    assert sim.app.sounding and "已恢复" in sim.app.alarm()
    sim.execute("ack")
    assert sim.app.alarm() == "" and not sim.app.sounding
    sim.execute("settings")
    sim.execute("select 3")
    sim.execute("box 300 2 340 22")
    sim.execute("trial 10")
    sim.execute("key OK")
    sim.execute("tick 20000")
    assert not sim.app.session.monitoring
    sim.execute("start")
    assert sim.app.session.configs[2].box.x0 == 300
    assert sim.app.session.configs[1].box.x0 == 30
    assert old != sim.app.session.epoch
    for dt in (0, 1000, 1000, 999):
        sim.execute(f"tick {dt} 10 10 _ 10 10 10")
        sim.app.tick(sim.now, [Observation(old, 3, 1000 + sim.seq, sim.now, "7")])
        assert not sim.app.sounding
    sim.execute("tick 1 10 10 _ 10 10 10")
    assert sim.app.sounding and "③ 识别故障" in sim.app.alarm()
    assert sim.app.timing is not None and sim.app.timing.statuses.count("normal") == 5


@pytest.mark.parametrize("missing", [False, True])
def test_reselect_resets_both_timers_and_confirmation(missing: bool) -> None:
    sim = Simulator()
    setup_six(sim)
    values = "? 0 0 0 0 0" if missing else "101 0 0 0 0 0"
    sim.execute("start")
    for dt in (0, 1000, 1000):
        sim.execute(f"tick {dt} " + values)
    sim.execute("settings")
    sim.execute("low")
    sim.execute("key OK")
    sim.execute("tick 5000")
    sim.execute("start")
    for dt in (0, 1000, 1000, 999):
        sim.execute(f"tick {dt} " + values)
        assert not sim.app.sounding
    sim.execute("tick 1 " + values)
    assert sim.app.sounding
    sim.execute("ack")
    sim.execute("settings")
    sim.execute("high")
    sim.execute("key OK")
    sim.execute("start")
    for dt in (0, 1000, 1000, 1000):
        sim.execute(f"tick {dt} " + values)
    assert sim.app.sounding
