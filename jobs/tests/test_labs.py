from jobs import labs
from jobs.fetchers import x_search


def test_lab_query_fits_and_names_every_account():
    q = labs.build_lab_query()
    assert len(q) <= x_search.QUERY_MAX
    assert all(f"from:{h}" in q for h in labs.LAB_ACCOUNTS)
    assert q.endswith(x_search.FILTERS)


def test_keep_drops_empty_posts():
    assert not labs.keep("🎉 https://t.co/abc @someone")
    assert labs.keep("We're releasing an open-weights model today, with evals and a tech report.")


def test_worst_case_is_small():
    assert labs.worst_case() < 0.5          # stays well inside the $50 a month X cap
