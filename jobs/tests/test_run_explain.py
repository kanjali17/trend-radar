"""run_explain marks the job failed when every picked topic failed."""
import pytest

from jobs import explain, run_explain
from jobs.llm import ChatLLM


class FakeStore:
    last = None
    recent = False

    def __init__(self, dsn):
        self.conn = None

    def started_within(self, job, now, window):
        return FakeStore.recent

    def start_job(self, job, now):
        return 1

    def month_to_date_cost(self, since):
        return 0.0

    def finish_job(self, run_id, ok, items_fetched, error, cost_usd=0.0):
        FakeStore.last = (ok, items_fetched, error)


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://unused")
    monkeypatch.setattr(run_explain, "PostgresStore", FakeStore)
    monkeypatch.setattr(FakeStore, "recent", False)
    monkeypatch.setattr(FakeStore, "last", None)
    monkeypatch.setattr(run_explain, "pick_llm", lambda: ChatLLM(api_key="k"))

    def fake_run(result):
        monkeypatch.setattr(explain, "run", lambda *a, **k: {"cost_usd": 0, **result})
    return fake_run


@pytest.mark.parametrize("result, ok, code", [
    ({"explained": [], "failed": ["a: LLM 400", "b: LLM 400"]}, False, 1),
    ({"explained": ["a"], "failed": ["b: LLM 400"]}, True, 0),
    ({"explained": [], "failed": []}, True, 0),
    ({"explained": [], "failed": ["a: LLM rate-limited after retries"]}, True, 0),
])
def test_job_ok_only_when_something_worked_or_nothing_failed(setup, result, ok, code):
    setup(result)
    assert run_explain.main() == code
    assert FakeStore.last[0] is ok


def test_skips_when_explain_ran_within_the_hour(setup, monkeypatch):
    """The trends job runs every 10 minutes; a failing topic must not be retried on each run."""
    setup({"explained": [], "failed": ["a: LLM 400"]})
    monkeypatch.setattr(FakeStore, "recent", True)
    assert run_explain.main() == 0
    assert FakeStore.last is None
