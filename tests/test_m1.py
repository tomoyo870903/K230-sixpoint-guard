import pytest

from sixpoint.contracts import Box, Config
from sixpoint.session import Session


def draft() -> tuple[Config, ...]:
    return tuple(Config(Box(i, 0, i + 1, 1), "-1.0", "-1.00") for i in range(6))


def test_cold_boot_checked_but_requires_manual_start() -> None:
    session = Session()
    assert not session.monitoring and session.configs == ()
    with pytest.raises(ValueError, match="等待"):
        session.start(draft())
    session.check(None, None)
    assert session.reason is None and not session.monitoring and session.epoch == 0
    assert session.start(draft()) == session.epoch > 0
    assert session.monitoring
    reboot = Session()
    assert reboot.configs == () and not reboot.monitoring and reboot.reason is not None


@pytest.mark.parametrize(
    ("camera", "model", "expected"),
    [
        ("no frame", None, "no frame"),
        (None, "load error", "load error"),
        ("", "", "无法取图；模型：加载失败"),
    ],
)
def test_self_check_failure_and_recovery(
    camera: str | None, model: str | None, expected: str
) -> None:
    session = Session()
    session.check(camera, model)
    assert session.reason is not None and expected in session.reason
    with pytest.raises(ValueError, match=expected):
        session.start(draft())
    assert not session.monitoring and session.epoch == 0
    session.check(None, None)
    assert session.reason is None and not session.monitoring
    session.start(draft())
    assert session.monitoring


@pytest.mark.parametrize("invalid", ["five", "seven", "empty", "inverted", "roi"])
def test_rejected_draft_does_not_replace_last_snapshot(invalid: str) -> None:
    session = Session()
    session.check(None, None)
    session.start(draft())
    assert session.reselect(False)
    paused = session.epoch
    edited = draft()
    if invalid == "five":
        edited = edited[:-1]
    elif invalid == "seven":
        edited += (edited[0],)
    elif invalid == "empty":
        edited[5].low = ""
    elif invalid == "inverted":
        edited[5].low = "-0.999999999999999999999"
    else:
        edited[5].box.x1 = edited[5].box.x0
    with pytest.raises(ValueError):
        session.start(edited)
    assert not session.monitoring and session.epoch == paused
    assert session.configs[5].low == "-1.0" and session.configs[5].box.x1 == 6


def test_locked_during_alarm_and_revoke_on_reselect() -> None:
    session = Session()
    session.check(None, None)
    editable = draft()
    first = session.start(editable)
    editable[0].box.x1 = 10
    editable[0].low = "-100"
    published = session.configs
    published[5].high = "100"
    published[5].box.y1 = 20
    assert not session.reselect(True)
    with pytest.raises(ValueError):
        session.start(editable)
    with pytest.raises(ValueError):
        session.check("no frame", None)
    assert session.monitoring and session.epoch == first
    assert session.configs[0].box.x1 == 1 and session.configs[0].low == "-1.0"
    assert session.configs[5].box.y1 == 1 and session.configs[5].high == "-1.00"
    assert session.reselect(False)
    paused = session.epoch
    assert not session.monitoring and paused != first
    assert session.reselect(False) and session.epoch == paused
    assert session.start(editable) > paused
    assert session.configs[0].box.x1 == 10 and session.configs[0].low == "-100"
    assert session.configs[5].high == "-1.00"
