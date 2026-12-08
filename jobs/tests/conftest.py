from datetime import datetime, timedelta, timezone

import pytest

from jobs.models import Item

NOW = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)


@pytest.fixture
def now():
    return NOW


def mk(source, ext, title, body=None, hours_ago=2, **kw):
    return Item(source=source, external_id=ext, url=kw.pop("url", f"https://example.com/{source}/{ext}"),
                title=title, body=body, posted_at=NOW - timedelta(hours=hours_ago), **kw)
