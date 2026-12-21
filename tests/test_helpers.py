"""Unit tests for the small pure-logic helpers that get touched most often
while iterating on panels: label formatting and service rows. These don't need a running server or any configured integration.
"""

from datetime import datetime, timedelta, timezone

from app.integrations import n8n, npm
from app.main import _infra_service


# --- n8n._when_label / _duration_label -------------------------------------


def test_when_label_no_timestamp():
    assert n8n._when_label(None) == "—"


def test_when_label_minutes():
    started = datetime.now(timezone.utc) - timedelta(minutes=8)
    assert n8n._when_label(started) == "-8M"


def test_when_label_hours():
    started = datetime.now(timezone.utc) - timedelta(hours=3)
    assert n8n._when_label(started) == "-3H"


def test_when_label_days():
    started = datetime.now(timezone.utc) - timedelta(days=2, hours=1)
    assert n8n._when_label(started) == "-2D"


def test_duration_label_missing_timestamps():
    assert n8n._duration_label(None, None) == "—"


def test_duration_label_seconds():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stop = start + timedelta(seconds=1.2)
    assert n8n._duration_label(start, stop) == "1.2s"


def test_duration_label_minutes():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stop = start + timedelta(minutes=2, seconds=30)
    assert n8n._duration_label(start, stop) == "2.5m"


# --- main._infra_service -----------------------------------------------------


def test_infra_service_not_configured():
    service = _infra_service("N8N", "", configured=False, reachable=False, meta=None)
    assert service["state"] == "SIN CONFIGURAR"
    assert service["css"] == "dim"
    assert service["url"] == "#"
    assert service["meta"] == "—"


def test_infra_service_configured_and_reachable():
    service = _infra_service(
        "PORTAINER", "https://portainer.example.com", configured=True, reachable=True, meta="3 STACKS"
    )
    assert service["state"] == "ONLINE"
    assert service["css"] == "ok"
    assert service["meta"] == "3 STACKS"


def test_infra_service_configured_but_unreachable():
    service = _infra_service(
        "PROXMOX VE", "https://pve.example.com", configured=True, reachable=False, meta=None
    )
    assert service["state"] == "SIN RESPUESTA"
    assert service["css"] == "error"


# --- npm._summarize ----------------------------------------------------------


def test_npm_expiry_without_time_zone():
    # Regression: NPM's dates have no zone and made two panels answer 500.
    expires = (datetime.now(timezone.utc) + timedelta(days=10, hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    assert npm._summarize([], [{"expires_on": expires}])["next_expiry_days"] == 10
