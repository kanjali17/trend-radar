from datetime import datetime, timezone

from jobs import run_breakouts


def at(h):
    return datetime(2026, 12, 12, h, 5, tzinfo=timezone.utc)


def test_x_breakouts_run_once_a_day_by_default(monkeypatch):
    monkeypatch.delenv("X_BREAKOUTS", raising=False)
    monkeypatch.delenv("X_BREAKOUT_HOURS", raising=False)
    assert [h for h in range(24) if run_breakouts.x_due(at(h))] == [14]


def test_x_breakouts_modes(monkeypatch):
    monkeypatch.setenv("X_BREAKOUTS", "1")
    assert run_breakouts.x_due(at(3))
    monkeypatch.setenv("X_BREAKOUTS", "0")
    assert not run_breakouts.x_due(at(14))
    monkeypatch.setenv("X_BREAKOUTS", "daily")
    monkeypatch.setenv("X_BREAKOUT_HOURS", "9, 21")
    assert [h for h in range(24) if run_breakouts.x_due(at(h))] == [9, 21]
