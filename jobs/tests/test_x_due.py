from datetime import datetime, timezone

from jobs import run_breakouts


def at(h, m=5):
    return datetime(2026, 12, 12, h, m, tzinfo=timezone.utc)


def test_daily_by_default_and_once_per_day(monkeypatch):
    monkeypatch.delenv("X_BREAKOUTS", raising=False)
    monkeypatch.delenv("X_BREAKOUT_HOURS", raising=False)
    yesterday = datetime(2026, 12, 11, 14, 10, tzinfo=timezone.utc)
    assert [h for h in range(24) if run_breakouts.x_due(at(h), yesterday)] == list(range(14, 24))
    assert not run_breakouts.x_due(at(14, 50), at(14, 10))       # second dispatch in the same hour: no double pay
    assert not run_breakouts.x_due(at(20), at(14, 10))
    assert run_breakouts.x_due(at(16), yesterday)                 # a late run still fetches
    assert run_breakouts.x_due(at(14), None)


def test_modes_and_several_hours(monkeypatch):
    monkeypatch.setenv("X_BREAKOUTS", "1")
    assert run_breakouts.x_due(at(3), at(2))
    monkeypatch.setenv("X_BREAKOUTS", "0")
    assert not run_breakouts.x_due(at(14), None)
    monkeypatch.setenv("X_BREAKOUTS", "daily")
    monkeypatch.setenv("X_BREAKOUT_HOURS", "21, 9")
    assert not run_breakouts.x_due(at(8), None)
    assert run_breakouts.x_due(at(10), at(8))
    assert not run_breakouts.x_due(at(12), at(9, 30))
    assert run_breakouts.x_due(at(21), at(9, 30))
