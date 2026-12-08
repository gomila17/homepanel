from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import config
from app.integrations import shelly
from app.main import app

TZ = ZoneInfo("Europe/Madrid")


def _ts(day: int, hour: int, minute: int = 0) -> int:
    return int(datetime(2026, 12, day, hour, minute, tzinfo=TZ).timestamp())


@pytest.fixture(autouse=True)
def plug(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SHELLY_BASE_URL", "http://plug.invalid")
    monkeypatch.setattr(config, "SHELLY_DB_PATH", str(tmp_path / "shelly.db"))
    monkeypatch.setattr(config, "TIMEZONE", "Europe/Madrid")
    monkeypatch.setattr(config, "ELECTRICITY_EUR_PER_KWH", None)


def test_no_samples_means_no_data():
    assert shelly.get_history(now=_ts(8, 12)) == {}


def test_energy_is_split_by_local_day():
    shelly.store_sample(_ts(7, 23, 58), 70, 1000)
    shelly.store_sample(_ts(7, 23, 59), 70, 1100)
    shelly.store_sample(_ts(8, 0, 0), 80, 1400)

    history = shelly.get_history(now=_ts(8, 0, 1))

    assert history["today_kwh"] == 0.3
    assert history["month_kwh"] == 0.4
    assert history["current_w"] == 80


def test_counter_reset_does_not_subtract():
    shelly.store_sample(_ts(8, 10, 0), 70, 5000)
    shelly.store_sample(_ts(8, 10, 1), 70, 200)

    assert shelly.get_history(now=_ts(8, 10, 2))["today_kwh"] == 0.2


def test_old_reading_is_not_shown_as_current_and_gaps_split_the_line():
    shelly.store_sample(_ts(8, 1), 70, 0)
    shelly.store_sample(_ts(8, 5), 90, 300)

    history = shelly.get_history(now=_ts(8, 12))

    assert history["current_w"] is None
    assert len(history["chart"]["segments"]) == 2
    assert history["chart"]["ticks"] == [120, 90, 60, 30, 0]


def test_cost_only_with_a_price(monkeypatch):
    shelly.store_sample(_ts(8, 10, 0), 100, 0)
    shelly.store_sample(_ts(8, 10, 1), 100, 1000)
    assert shelly.get_history(now=_ts(8, 10, 2))["today_eur"] is None

    monkeypatch.setattr(config, "ELECTRICITY_EUR_PER_KWH", 0.2)
    assert shelly.get_history(now=_ts(8, 10, 2))["today_eur"] == 0.2


def test_panel_renders_with_data():
    shelly.store_sample(int(datetime.now(TZ).timestamp()), 73, 10)

    response = TestClient(app).get("/partials/power")

    assert response.status_code == 200
    assert "AHORA" in response.text
