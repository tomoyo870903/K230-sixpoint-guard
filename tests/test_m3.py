import pytest

from sixpoint.contracts import Box, Config
from sixpoint.settings import Settings


def roi(point: int) -> Box:
    return Box(10 * point, 3, 10 * point + 7, 12)


def enter(s: Settings, text: str) -> None:
    for ch in text:
        s.key(ch)
    s.key("OK")


def reviewed(s: Settings, point: int) -> None:
    assert (s.point, s.stage) == (point, "box")
    token = s.set_box(roi(point))
    assert s.stage == "trial" and s.trial_text == "待试读"
    assert s.trial(token, "-88.70") and s.trial_text == "-88.70"
    with pytest.raises(ValueError):
        s.configs()
    s.key("OK")
    assert s.stage == "low" and s.entry == ""


def complete() -> Settings:
    s = Settings()
    for point in range(1, 7):
        reviewed(s, point)
        enter(s, "-" + str(point))
        assert s.stage == "high" and not s.entry
        enter(s, "+" + str(point) + ".00")
    return s


def flatten(items: tuple[Config, ...]) -> list[tuple[int, int, int, int, str, str]]:
    return [(c.box.x0, c.box.y0, c.box.x1, c.box.y1, c.low, c.high) for c in items]


def test_six_by_hand_in_order_then_wait_for_manual_start() -> None:
    s = complete()
    assert s.stage == "ready"
    assert flatten(s.configs()) == [
        (10 * i, 3, 10 * i + 7, 12, "-" + str(i), "+" + str(i) + ".00")
        for i in range(1, 7)
    ]
    # A snapshot's nested mutable data is not the live setup or another snapshot.
    untrusted = s.configs()
    untrusted[1].box.x0, untrusted[1].low = 0, "100"
    assert s.configs()[1].box.x0 == 20 and s.configs()[1].low == "-2"
    assert s.stage == "ready"


def test_new_power_cycle_has_no_config() -> None:
    old = complete()
    fresh = Settings()
    assert (fresh.point, fresh.stage, fresh.trial_text) == (1, "box", "待试读")
    with pytest.raises(ValueError):
        fresh.configs()
    assert len(old.configs()) == 6


def test_missing_last_high_cannot_start_zero_is_not_missing() -> None:
    s = Settings()
    for point in range(1, 7):
        reviewed(s, point)
        enter(s, "-0.00")
        if point != 6:
            enter(s, "+0")
    with pytest.raises(ValueError, match="完整"):
        s.key("OK")
    with pytest.raises(ValueError):
        s.configs()
    enter(s, "0")
    assert s.configs()[5].low == "-0.00" and s.configs()[5].high == "0"


def test_precision_equal_or_reverse_repair_without_losing_other_rows() -> None:
    s = complete()
    before = flatten(s.configs())
    s.select(3, "low")
    assert s.entry == "-3"
    s.key("CLEAR")
    with pytest.raises(ValueError, match="下限不能大于上限"):
        enter(s, "3.000000000000000000001")
    assert s.entry.endswith("1") and s.stage == "low"
    with pytest.raises(ValueError):
        s.configs()
    s.key("DEL")
    s.key("OK")
    after = flatten(s.configs())
    assert after[:2] + after[3:] == before[:2] + before[3:]
    assert after[2] == (*before[2][:4], "3.00000000000000000000", "+3.00")
    s.select(3, "high")
    s.key("CLEAR")
    with pytest.raises(ValueError, match="下限不能大于上限"):
        enter(s, "-1")
    s.key("CLEAR")
    enter(s, "4.1")
    assert s.configs()[2].high == "4.1"


def test_rebox_keeps_limits_and_rejects_old_trial_results() -> None:
    s = complete()
    before = flatten(s.configs())
    s.select(4)
    stale = s.set_box(roi(9))
    chosen = roi(10)
    current = s.set_box(chosen)
    chosen.x0 = 0
    assert not s.trial(stale, "123") and s.trial_text == "待试读"
    assert s.trial(current, None) and s.trial_text == "不可读"
    with pytest.raises(ValueError):
        s.key("OK")
    assert s.trial(current, "-4.00")
    s.key("OK")
    assert not s.trial(current, "99")
    expected = list(before)
    expected[3] = (100, 3, 107, 12, "-4", "+4.00")
    assert flatten(s.configs()) == expected


@pytest.mark.parametrize("text", [None, "", "1..2", "1e3", "５", "12mm"])
def test_failed_trial_is_not_zero_or_a_previous_value(text: str | None) -> None:
    s = Settings()
    token = s.set_box(roi(1))
    assert s.trial(token, "2.0")
    assert s.trial(token, text) and s.trial_text == "不可读"
    with pytest.raises(ValueError):
        s.key("OK")
    with pytest.raises(ValueError):
        s.select(1, "low")
    assert s.trial(token, "0") and s.trial_text == "0"
    s.key("OK")
    assert s.stage == "low"


def test_invalid_key_edit_and_correction() -> None:
    s = Settings()
    reviewed(s, 1)
    for label in ("", "NaN", "１", "1e4", " 2"):
        with pytest.raises(ValueError):
            s.key(label)
    s.key("-")
    with pytest.raises(ValueError):
        s.key("+")
    with pytest.raises(ValueError):
        s.key("OK")
    s.key("1")
    s.key(".")
    with pytest.raises(ValueError):
        s.key(".")
    with pytest.raises(ValueError):
        s.key("OK")
    enter(s, "40")
    assert s.stage == "high"
    enter(s, "-1.400")
    assert s.point == 2


def test_sequencing_cannot_skip_trial_or_missing_config() -> None:
    s = Settings()
    for point, field in ((0, "box"), (7, "box"), (1, "foo"), (1, "low"), (2, "box")):
        with pytest.raises(ValueError):
            s.select(point, field)
    with pytest.raises(ValueError):
        s.key("1")
    token = s.set_box(roi(1))
    with pytest.raises(ValueError):
        s.key("OK")
    assert s.trial(token, "1")
    s.key("OK")
    with pytest.raises(ValueError):
        s.set_box(roi(1))
    with pytest.raises(ValueError):
        s.select(1, "high")
    with pytest.raises(ValueError):
        s.select(2)
    assert (s.point, s.stage) == (1, "low")
