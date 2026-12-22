"""Unit tests for small pure-logic helpers."""

from datetime import datetime, timedelta, timezone

from app.integrations import npm


# --- npm._summarize ----------------------------------------------------------


def test_npm_expiry_without_time_zone():
    # Regression: NPM's dates have no zone and made two panels answer 500.
    expires = (datetime.now(timezone.utc) + timedelta(days=10, hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    assert npm._summarize([], [{"expires_on": expires}])["next_expiry_days"] == 10
