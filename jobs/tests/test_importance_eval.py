"""Golden-set eval on real stored days (jobs/eval_golden.py): importance must find the stories a
builder would be worse off missing at least as often as heat does, every day, and 90%+ of the visible
ones overall. Stories that never became visible (one source only) are reported, not scored."""
from jobs import eval_golden


def test_importance_beats_heat_on_stored_days():
    rows = eval_golden.evaluate(*eval_golden.load())
    print("\n" + eval_golden.table(rows))
    assert len(rows) >= 5
    for r in rows:
        assert r["importance"] >= r["heat"], r
    assert sum(r["heat_live"] for r in rows) >= 4        # the comparison isn't won on days heat had nothing
    visible = sum(r["visible"] for r in rows)
    assert sum(r["importance"] for r in rows) >= 0.9 * visible
    assert sum(r["importance"] for r in rows) > sum(r["heat"] for r in rows)
