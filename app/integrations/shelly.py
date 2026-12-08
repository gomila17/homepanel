"""Power consumption of the plug that feeds the servers (Shelly Gen3).

The plug keeps no history of its own, so the app samples it once a minute into
a small SQLite file and builds the charts from that.
"""

import asyncio
import logging
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from app import config

log = logging.getLogger(__name__)

SAMPLE_SECONDS = 60
STALE_AFTER_SECONDS = 3 * SAMPLE_SECONDS
BUCKET_SECONDS = 600
BUCKETS_24H = 24 * 3600 // BUCKET_SECONDS
DAYS_SHOWN = 30
# All divisible by 4, so the five axis labels stay whole numbers.
AXIS_STEPS = [40, 80, 120, 160, 200, 240, 320, 400, 600, 800, 1200, 1600, 2000, 3200, 4000]


def _configured() -> bool:
    return bool(config.SHELLY_BASE_URL)


async def read_status() -> dict:
    """Current power and lifetime energy counter, or {} if it can't be read."""
    if not _configured():
        return {}

    base = config.SHELLY_BASE_URL.rstrip("/")
    # Gen2+ devices use digest auth with a fixed "admin" user.
    auth = httpx.DigestAuth("admin", config.SHELLY_PASSWORD) if config.SHELLY_PASSWORD else None

    try:
        async with httpx.AsyncClient(timeout=5, auth=auth) as client:
            response = await client.get(f"{base}/rpc/Switch.GetStatus", params={"id": 0})
            response.raise_for_status()
            data = response.json()
        return {"power_w": float(data["apower"]), "energy_wh": float(data["aenergy"]["total"])}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {}


def _connect() -> sqlite3.Connection:
    path = Path(config.SHELLY_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS samples "
        "(ts INTEGER PRIMARY KEY, power_w REAL NOT NULL, energy_wh REAL NOT NULL)"
    )
    return conn


def store_sample(ts: int, power_w: float, energy_wh: float) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO samples VALUES (?, ?, ?)", (ts, power_w, energy_wh))


async def sample_forever() -> None:
    while True:
        try:
            reading = await read_status()
            if reading:
                store_sample(int(time.time()), **reading)
        # A full disk or a locked file must not kill the sampler for good.
        except (OSError, sqlite3.Error):
            log.exception("could not store the Shelly sample")
        await asyncio.sleep(SAMPLE_SECONDS)


def get_history(now: int | None = None) -> dict:
    """Everything the consumption panel shows. {} when there is no data yet."""
    if not _configured():
        return {}

    now = int(time.time()) if now is None else now
    tz = ZoneInfo(config.TIMEZONE)
    today = datetime.fromtimestamp(now, tz).date()
    first_day = min(today.replace(day=1), today - timedelta(days=DAYS_SHOWN - 1))
    since = int(datetime(first_day.year, first_day.month, first_day.day, tzinfo=tz).timestamp())

    try:
        with closing(_connect()) as conn:
            # The last sample before the window is the baseline for the first delta.
            rows = conn.execute(
                "SELECT ts, power_w, energy_wh FROM samples WHERE ts >= "
                "COALESCE((SELECT MAX(ts) FROM samples WHERE ts < ?), ?) AND ts <= ? ORDER BY ts",
                (since, since, now),
            ).fetchall()
    except (OSError, sqlite3.Error):
        log.exception("could not read the Shelly history")
        return {}

    if not rows:
        return {}

    daily = _daily_kwh(rows, tz)
    today_kwh = daily.get(today, 0.0)
    month_kwh = sum(kwh for day, kwh in daily.items() if (day.year, day.month) == (today.year, today.month))

    last_ts, last_power, _ = rows[-1]
    recent = [power for ts, power, _ in rows if ts > now - 24 * 3600]
    avg_w = sum(recent) / len(recent) if recent else None
    estimate_kwh = avg_w * 24 * 30 / 1000 if avg_w is not None else None

    return {
        "current_w": round(last_power) if now - last_ts <= STALE_AFTER_SECONDS else None,
        "today_kwh": round(today_kwh, 2),
        "month_kwh": round(month_kwh, 1),
        "estimate_kwh": round(estimate_kwh, 1) if estimate_kwh is not None else None,
        "today_eur": _cost(today_kwh),
        "month_eur": _cost(month_kwh),
        "estimate_eur": _cost(estimate_kwh),
        "avg_w": round(avg_w) if avg_w is not None else None,
        "peak_w": round(max(recent)) if recent else None,
        "chart": _chart_24h(rows, now, tz),
        "days": _day_bars(daily, today),
        "since": datetime.fromtimestamp(_first_sample_ts() or rows[0][0], tz).strftime("%d/%m/%Y"),
    }


def _first_sample_ts() -> int | None:
    with closing(_connect()) as conn:
        return conn.execute("SELECT MIN(ts) FROM samples").fetchone()[0]


def _cost(kwh: float | None) -> float | None:
    if kwh is None or config.ELECTRICITY_EUR_PER_KWH is None:
        return None
    return round(kwh * config.ELECTRICITY_EUR_PER_KWH, 2)


def _daily_kwh(rows: list[tuple], tz: ZoneInfo) -> dict:
    """Energy per local day, from the plug's own counter rather than the power
    samples, so a gap in sampling doesn't lose consumption (it is credited to
    the day sampling resumes)."""
    daily: dict = {}
    for (_, _, previous), (ts, _, current) in zip(rows, rows[1:]):
        # A counter that goes backwards was reset: count what it has since.
        delta = current - previous if current >= previous else current
        day = datetime.fromtimestamp(ts, tz).date()
        daily[day] = daily.get(day, 0.0) + delta / 1000
    return daily


def _chart_24h(rows: list[tuple], now: int, tz: ZoneInfo) -> dict:
    start = now - 24 * 3600
    buckets: list[list[float]] = [[] for _ in range(BUCKETS_24H)]
    for ts, power, _ in rows:
        if start < ts <= now:
            buckets[min((ts - start) // BUCKET_SECONDS, BUCKETS_24H - 1)].append(power)

    values = [sum(b) / len(b) if b else None for b in buckets]
    peak = max((v for v in values if v is not None), default=0)
    top = next((step for step in AXIS_STEPS if step >= peak), AXIS_STEPS[-1])
    width = 100 / BUCKETS_24H

    # One polyline per unbroken stretch: a gap must look like a gap, not a slope.
    segments: list[list[str]] = [[]]
    hover = []
    for i, value in enumerate(values):
        label = datetime.fromtimestamp(start + i * BUCKET_SECONDS, tz).strftime("%H:%M")
        if value is None:
            hover.append(f"{label}: sin datos")
            segments.append([])
            continue
        hover.append(f"{label}: {round(value)} W")
        y = 100 - min(value / top, 1) * 100
        segments[-1] += [f"{i * width:.2f},{y:.2f}", f"{(i + 1) * width:.2f},{y:.2f}"]

    return {
        "ticks": [top, top * 3 // 4, top // 2, top // 4, 0],
        "segments": [" ".join(points) for points in segments if points],
        "hover": hover,
    }


def _day_bars(daily: dict, today) -> list[dict]:
    days = [today - timedelta(days=i) for i in range(DAYS_SHOWN - 1, -1, -1)]
    peak = max((daily.get(day, 0.0) for day in days), default=0)
    bars = []
    for day in days:
        kwh = daily.get(day)
        bars.append(
            {
                "height_pct": round(kwh / peak * 100) if kwh and peak else 0,
                "label": f"{day:%d/%m}: " + (f"{kwh:.2f} kWh" if kwh is not None else "sin datos"),
            }
        )
    return bars
