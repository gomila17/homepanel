"""Read-only client of Pulse's consumer API (v1), refreshed in the background.

Contract: pulse/docs/api-consumidores-v1.md. Pages only read what is kept in
memory here; every section has its own data, time of last success and error,
so one failing query doesn't blank the others.
"""

import asyncio
import logging
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from app import config

log = logging.getLogger(__name__)

CYCLE_SECONDS = 60
# A rejected token won't fix itself: don't hammer Pulse with it.
DENIED_SECONDS = 15 * 60
# A section not refreshed for this long is old, whatever Pulse said back then.
OLD_AFTER_SECONDS = 3 * CYCLE_SECONDS
MAX_PAGES = 5
INCIDENTS_SHOWN = 6

SECTIONS = ("machines", "history", "energy", "incidents")

# name -> {"data": ..., "at": epoch of last success, "error": str}
_snapshot: dict[str, dict] = {}


class PulseError(Exception):
    def __init__(self, message: str, *, retry_after: int = 0, rejected: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.rejected = rejected


def configured() -> bool:
    return bool(config.PULSE_BASE_URL and _token())


def _token() -> str:
    # Read every time, so rotating it needs no restart.
    try:
        return Path(config.PULSE_TOKEN_FILE).read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        return ""


def _safe_url(url: str) -> bool:
    # The contract: the token never travels over plain HTTP on the network.
    parts = urlsplit(url)
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1"))


async def _get(client: httpx.AsyncClient, path: str, **params):
    try:
        response = await client.get(f"/api/v1/{path}", params=params)
    except httpx.HTTPError:
        raise PulseError("Pulse no responde") from None
    if response.status_code == 401:
        raise PulseError("token caducado o revocado", rejected=True)
    if response.status_code == 403:
        raise PulseError("el token no tiene este permiso")
    if response.status_code == 429:
        try:
            wait = int(response.headers.get("Retry-After", ""))
        except ValueError:
            wait = CYCLE_SECONDS
        raise PulseError("demasiadas consultas", retry_after=wait)
    if response.status_code != 200:
        raise PulseError(f"Pulse responde {response.status_code}")
    try:
        return response.json()["data"]
    except (ValueError, KeyError, TypeError):
        raise PulseError("respuesta no reconocida") from None


async def _all_pages(client, path: str, **params) -> list[dict]:
    items = []
    for page in range(MAX_PAGES):
        data = await _get(client, path, page=page, size=100, **params)
        items += data["items"]
        if not data.get("hasNext"):
            break
    return items


async def _fetch_machines(client) -> list[dict]:
    return await _all_pages(client, "machines")


async def _fetch_history(client) -> dict:
    """Today's CPU of each host, by machine id."""
    machines = _snapshot.get("machines", {}).get("data")
    if machines is None:
        # An empty answer here would count as data received.
        raise PulseError("sin lista de máquinas")
    return {
        m["id"]: await _get(client, f"machines/{m['id']}/history", metric="cpu", period="day")
        for m in machines
        if m.get("kind") == "host" and m.get("state") == "active"
    }


async def _fetch_energy(client) -> dict:
    devices = [d for d in await _all_pages(client, "devices") if d.get("state") != "retired"]
    if config.PULSE_DEVICE_ID:
        device = next((d for d in devices if d.get("id") == config.PULSE_DEVICE_ID), None)
        if device is None:
            raise PulseError("PULSE_DEVICE_ID no existe en Pulse")
    elif len(devices) == 1:
        device = devices[0]
    else:
        # Never guess which plug feeds the servers.
        raise PulseError("elige el enchufe con PULSE_DEVICE_ID" if devices else "Pulse no tiene enchufes")

    today = _today(time.time())
    previous = today.replace(day=1) - timedelta(days=1)
    path = f"devices/{device['id']}/energy"
    return {
        "device": device,
        "month": await _get(client, path, period="month", date=today.isoformat()),
        "previous": await _get(client, path, period="month", date=previous.isoformat()),
    }


async def _fetch_incidents(client) -> list[dict]:
    # Open ones first and all of them; then the latest, recovered or not.
    open_ones = await _all_pages(client, "incidents", open="true")
    latest = (await _get(client, "incidents", page=0, size=INCIDENTS_SHOWN))["items"]
    seen = {i["id"] for i in open_ones}
    return open_ones + [i for i in latest if i["id"] not in seen]


_FETCHERS = {
    "machines": _fetch_machines,
    "history": _fetch_history,
    "energy": _fetch_energy,
    "incidents": _fetch_incidents,
}


async def refresh(client: httpx.AsyncClient | None = None) -> int:
    """One round. Returns how many seconds to wait before the next one."""
    if not _safe_url(config.PULSE_BASE_URL):
        _fail(SECTIONS, "PULSE_BASE_URL tiene que ser https")
        return CYCLE_SECONDS

    owned = client is None
    client = client or httpx.AsyncClient(
        base_url=config.PULSE_BASE_URL.rstrip("/"),
        headers={"Authorization": f"Bearer {_token()}"},
        timeout=5,
        verify=config.PULSE_CA_FILE or True,
        trust_env=False,
    )
    try:
        for name in SECTIONS:
            try:
                data = await _FETCHERS[name](client)
            except PulseError as error:
                if error.rejected:
                    # The same token would be rejected for everything else.
                    _fail(SECTIONS, str(error))
                    return DENIED_SECONDS
                _fail([name], str(error))
                if error.retry_after:
                    return max(error.retry_after, CYCLE_SECONDS)
            except (KeyError, TypeError, ValueError, AttributeError):
                _fail([name], "respuesta no reconocida")
            else:
                _snapshot[name] = {"data": data, "at": time.time(), "error": ""}
    finally:
        if owned:
            await client.aclose()
    return CYCLE_SECONDS


def _fail(names, message: str) -> None:
    for name in names:
        previous = _snapshot.get(name, {})
        _snapshot[name] = {"data": previous.get("data"), "at": previous.get("at"), "error": message}


async def refresh_forever() -> None:
    while True:
        wait = CYCLE_SECONDS
        try:
            if configured():
                wait = await refresh()
        except Exception as error:
            # Only the type: an exception text could carry request details.
            log.error("could not refresh from Pulse: %s", type(error).__name__)
            _fail(SECTIONS, "no se puede consultar Pulse")
        await _pause(wait)


async def _pause(seconds: int) -> None:
    """Wait, but not after the token file has been replaced."""
    token, end = _token(), time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0 and _token() == token:
        await asyncio.sleep(min(left, 10))


# --- What the pages show -----------------------------------------------------


def _today(now: float) -> date:
    return datetime.fromtimestamp(now, ZoneInfo(config.TIMEZONE)).date()


def _instant(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _when(value, now: float) -> str:
    instant = _instant(value)
    if instant is None:
        return ""
    local = instant.astimezone(ZoneInfo(config.TIMEZONE))
    return f"{local:%H:%M}" if local.date() == _today(now) else f"{local:%d/%m %H:%M}"


def _current(resource: dict, section_ok: bool, now: float) -> bool:
    """Whether the resource's values may be shown as current."""
    freshness = resource.get("freshness") or {}
    observed = _instant(freshness.get("observedAt"))
    after = freshness.get("staleAfterSeconds")
    if not section_ok or resource.get("availability") != "available" or observed is None or after is None:
        return False
    return observed + timedelta(seconds=after) >= datetime.fromtimestamp(now, timezone.utc)


def _pct(part, total) -> int | None:
    # None is unknown, never zero.
    if part is None or not total:
        return None
    return round(part / total * 100)


def _section(name: str, now: float) -> tuple:
    """(data, ok, error)"""
    entry = _snapshot.get(name) or {}
    data, at, error = entry.get("data"), entry.get("at"), entry.get("error", "")
    ok = data is not None and not error and now - at <= OLD_AFTER_SECONDS
    return data, ok, error


def _guest(machine: dict, ok: bool, now: float) -> dict:
    latest = machine.get("latest") or {}
    current = _current(machine, ok, now)
    observed = machine.get("observedStatus")
    if not current:
        last = _when((machine.get("freshness") or {}).get("observedAt"), now)
        # A stopped guest is not old data: Pulse saw it stopped just now.
        if ok and observed == "stopped" and (machine.get("freshness") or {}).get("status") == "fresh":
            state, css = "parado", "error"
        else:
            state, css = (f"último {last}" if last else "sin datos"), "dim"
    elif observed in ("running", "online"):
        state, css = "en marcha", "ok"
    else:
        state, css = "estado desconocido", "dim"
    return {
        "name": machine.get("name", ""),
        "kind": {"vm": "VM", "container": "LXC"}.get(machine.get("kind"), ""),
        "state": state,
        "css": css,
        "ram_pct": _pct(latest.get("memUsedBytes"), latest.get("memCapacityBytes")) if current else None,
    }


def _cpu_lines(history: dict | None) -> list[str]:
    """SVG polylines of today's CPU, one per unbroken stretch."""
    series = next((s for s in (history or {}).get("series", []) if s.get("unit") == "fraction"), None)
    buckets = series["buckets"] if series else []
    if not buckets:
        return []
    width = 100 / len(buckets)
    lines: list[list[str]] = [[]]
    for i, bucket in enumerate(buckets):
        if bucket is None or bucket.get("avg") is None:
            lines.append([])
            continue
        y = 100 - min(bucket["avg"], 1) * 100
        lines[-1] += [f"{i * width:.2f},{y:.2f}", f"{(i + 1) * width:.2f},{y:.2f}"]
    return [" ".join(line) for line in lines if line]


def hosts(now: float) -> list[dict]:
    machines, ok, _ = _section("machines", now)
    history = _section("history", now)[0] or {}
    machines = [m for m in machines or [] if m.get("state") == "active"]
    result = []
    for host in sorted((m for m in machines if m.get("kind") == "host"), key=lambda m: m.get("name", "")):
        latest = host.get("latest") or {}
        current = _current(host, ok, now)
        guests = [m for m in machines if m.get("kind") != "host" and m.get("sourceId") == host.get("sourceId")]
        cpu = latest.get("cpuFraction")
        result.append(
            {
                "name": host.get("name", ""),
                "current": current,
                "last": _when((host.get("freshness") or {}).get("observedAt"), now),
                "cpu_pct": round(cpu * 100) if current and cpu is not None else None,
                "ram_pct": _pct(latest.get("memUsedBytes"), latest.get("memCapacityBytes")) if current else None,
                "disk_pct": _pct(latest.get("fsUsedBytes"), latest.get("fsTotalBytes")) if current else None,
                "cpu_lines": _cpu_lines(history.get(host.get("id"))),
                "guests": [_guest(g, ok, now) for g in sorted(guests, key=lambda g: g.get("name", ""))],
            }
        )
    return result


def _kwh(wh, *, estimate: bool = False, at_least: bool = False) -> str:
    if wh is None:
        return "—"
    text = f"{wh / 1000:.2f}".replace(".", ",")
    # An estimate is approximate and never a guaranteed minimum.
    return f"≈ {text}" if estimate else f"≥ {text}" if at_least else text


def energy(now: float) -> dict:
    data, ok, error = _section("energy", now)
    empty = {"available": False, "error": error, "power_w": None, "today": "—", "month": "—", "bars": [], "last": "", "month_eur": None}
    if not data:
        return empty
    device, month = data["device"], data["month"]
    today = _today(now)
    days = {d["date"]: d for d in data["previous"].get("days", []) + month.get("days", [])}
    current = _current(device, ok, now)
    power = device.get("lastPowerW")

    def day_kwh(day: dict | None) -> str:
        day = day or {}
        return _kwh(day.get("totalWh"), estimate=day.get("includesEstimate"), at_least=day.get("totalIsLowerBound"))

    wanted = [today - timedelta(days=i) for i in range(29, -1, -1)]
    peak = max((days.get(d.isoformat(), {}).get("totalWh") or 0 for d in wanted), default=0)
    bars = []
    for day in wanted:
        info = days.get(day.isoformat())
        wh = (info or {}).get("totalWh")
        bars.append(
            {
                "height_pct": round(wh / peak * 100) if wh and peak else 0,
                "label": f"{day:%d/%m}: " + (f"{day_kwh(info)} kWh" if wh is not None else "sin datos"),
            }
        )

    month_wh = month.get("totalWh")
    price = config.ELECTRICITY_EUR_PER_KWH
    return {
        "available": True,
        "error": error,
        "power_w": round(power) if current and power is not None else None,
        "last": _when((device.get("freshness") or {}).get("observedAt"), now),
        # After midnight a cached report is no longer about today.
        "today": day_kwh(days.get(today.isoformat())),
        "month": _kwh(month_wh, estimate=month.get("includesEstimate"), at_least=month.get("totalIsLowerBound"))
        if str(month.get("start", "")).startswith(f"{today:%Y-%m}")
        else "—",
        "month_eur": round(month_wh / 1000 * price, 2) if price is not None and month_wh is not None else None,
        "bars": bars,
    }


def incidents(now: float) -> dict:
    data, ok, error = _section("incidents", now)
    items = [
        {
            "name": i.get("monitorName", ""),
            "open": not i.get("recoveredAt"),
            "detected": _when(i.get("detectedAt"), now),
            "recovered": _when(i.get("recoveredAt"), now),
        }
        for i in data or []
    ]
    open_ones = [i for i in items if i["open"]]
    return {
        "ok": ok,
        "error": error,
        "known": data is not None,
        "open": open_ones,
        "items": open_ones + [i for i in items if not i["open"]][: max(INCIDENTS_SHOWN - len(open_ones), 0)],
    }


def view(down_apps: list[str], now: float | None = None) -> dict:
    """Everything the status screen and the start page strip need."""
    now = time.time() if now is None else now
    result = {
        "hosts": hosts(now),
        "energy": energy(now),
        "incidents": incidents(now),
        "url": config.PULSE_BASE_URL,
    }
    sections = [_section(name, now) for name in SECTIONS]
    failed = [(name, s) for name, s in zip(SECTIONS, sections) if not s[1]]
    ats = [e["at"] for e in _snapshot.values() if e.get("at")]
    result["all_failed"] = len(failed) == len(SECTIONS)
    result["last"] = _when(datetime.fromtimestamp(max(ats), timezone.utc).isoformat(), now) if ats else ""
    result["attention"] = _attention(result, down_apps, failed)
    levels = {item["level"] for item in result["attention"]}
    if "problem" in levels:
        result["badge"] = {"css": "error", "text": "PROBLEMA"}
    elif result["all_failed"]:
        result["badge"] = {"css": "dim", "text": "SIN DATOS"}
    elif "warning" in levels:
        result["badge"] = {"css": "warn", "text": "ATENCIÓN"}
    else:
        result["badge"] = {"css": "ok", "text": "NOMINAL"}
    return result


def _attention(result: dict, down_apps: list[str], failed: list) -> list[dict]:
    """Only what is wrong."""
    items = [
        {"level": "problem", "title": f"{i['name']}: incidencia abierta", "detail": f"detectada {i['detected']}"}
        for i in result["incidents"]["open"]
    ]
    items += [
        {"level": "problem", "title": f"{name} sin respuesta", "detail": "comprobado por homepanel"}
        for name in down_apps
    ]
    if result["all_failed"]:
        error = next((s[2] for _, s in failed if s[2]), "todavía sin datos")
        detail = f"último dato {result['last']}" if result["last"] else "sin datos todavía"
        items.append({"level": "warning", "title": error, "detail": detail})
    else:
        labels = {"machines": "Máquinas", "history": "Histórico de CPU", "energy": "Consumo", "incidents": "Incidencias"}
        items += [
            {"level": "warning", "title": f"{labels[name]}: {s[2] or 'dato antiguo'}", "detail": "Pulse"}
            for name, s in failed
            # The history depends on the machine list: one notice is enough.
            if not (name == "history" and any(n == "machines" for n, _ in failed))
        ]
    for host in result["hosts"]:
        if host["disk_pct"] is not None and host["disk_pct"] > 85:
            items.append({"level": "warning", "title": f"Disco de {host['name']} al {host['disk_pct']} %", "detail": "supera el 85 %"})
        items += [
            {"level": "warning", "title": f"{g['name']} parado", "detail": f"{g['kind']} en {host['name']}"}
            for g in host["guests"]
            if g["state"] == "parado"
        ]
    return items
