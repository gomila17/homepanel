"""Pulse consumer: what it shows as current, what it shows as old, and that no
failure turns into a zero, a 500 or a leaked token."""

import asyncio
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.integrations import apps, pulse
from app.main import app

client = TestClient(app)
TOKEN = "pulse_read_v1_" + "x" * 43


def iso(seconds_ago=0):
    # Java's Instant can carry nanoseconds.
    at = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    return at.strftime("%Y-%m-%dT%H:%M:%S.%f") + "123Z"


def freshness(age=10):
    return {"status": "fresh" if age < 180 else "stale", "observedAt": iso(age), "ageSeconds": age, "staleAfterSeconds": 180}


def machine(id, name, kind, *, age=10, observed="running", used=50, fs=None):
    return {
        "id": id, "sourceId": "s1", "name": name, "kind": kind, "state": "active",
        "observedStatus": observed, "availability": "available" if age < 180 and observed == "running" else "unavailable",
        "freshness": freshness(age),
        "latest": {"cpuFraction": 0.14, "memUsedBytes": used, "memCapacityBytes": 100,
                   "fsUsedBytes": fs, "fsTotalBytes": 100 if fs is not None else None},
    }


def page(items):
    return {"items": items, "page": 0, "size": 100, "hasNext": False}


def fake_pulse(machines=None, incidents=(), devices=None, status=200, seen=None):
    machines = machines or [machine("h", "homelab", "host", fs=40), machine("g", "docker-host", "vm", used=71)]
    devices = devices if devices is not None else [
        {"id": "d", "state": "active", "availability": "available", "freshness": freshness(), "lastPowerW": 58.4}
    ]
    today = datetime.now().date()

    def handle(request):
        if seen is not None:
            seen.append(request)
        if status != 200:
            return httpx.Response(status, json={"error": {}}, headers={"Retry-After": "90"})
        path = request.url.path.removeprefix("/api/v1/")
        if path == "machines":
            data = page(machines)
        elif path.endswith("/history"):
            data = {"series": [{"unit": "fraction", "buckets": [{"avg": 0.2}, None, {"avg": 0.3}]}]}
        elif path == "devices":
            data = page(devices)
        elif path.endswith("/energy"):
            start = request.url.params["date"][:7]
            days = [{"date": today.isoformat(), "totalWh": 710, "includesEstimate": True}]
            data = {"start": f"{start}-01T00:00:00+01:00", "totalWh": 28400, "days": days}
        else:
            data = page([i for i in incidents if not (request.url.params.get("open") and i["recoveredAt"])])
        return httpx.Response(200, json={"apiVersion": "1", "data": data})

    return httpx.AsyncClient(transport=httpx.MockTransport(handle), base_url="https://pulse.example.test")


def incident(id, name, recovered=None):
    return {"id": id, "monitorName": name, "detectedAt": iso(600), "recoveredAt": recovered}


@pytest.fixture(autouse=True)
def setup(tmp_path, monkeypatch):
    token = tmp_path / "pulse.token"
    token.write_text(TOKEN + "\n")
    monkeypatch.setattr(config, "PULSE_BASE_URL", "https://pulse.example.test")
    monkeypatch.setattr(config, "PULSE_TOKEN_FILE", str(token))
    monkeypatch.setattr(config, "PULSE_DEVICE_ID", "")
    monkeypatch.setattr(config, "CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(apps, "_results", {})
    monkeypatch.setattr(pulse, "_snapshot", {})


def refresh(**kwargs):
    async def run():
        async with fake_pulse(**kwargs) as http:
            return await pulse.refresh(http)

    return asyncio.run(run())


def test_fresh_data():
    refresh()
    view = pulse.view([])
    host = view["hosts"][0]
    assert (host["cpu_pct"], host["ram_pct"], host["disk_pct"]) == (14, 50, 40)
    assert host["guests"][0]["state"] == "en marcha"
    assert len(host["cpu_lines"]) == 2  # the gap stays a gap
    assert view["energy"]["power_w"] == 58
    assert view["energy"]["today"] == "≈ 0,71"
    assert view["badge"]["text"] == "NOMINAL"


def test_old_data_is_not_shown_as_current():
    refresh()
    view = pulse.view([], now=time.time() + 3600)
    assert view["hosts"][0]["cpu_pct"] is None
    assert view["energy"]["power_w"] is None
    assert view["badge"]["text"] == "SIN DATOS"


def test_unknown_is_never_zero():
    unknown = machine("h", "homelab", "host")
    unknown["latest"] = None
    refresh(machines=[unknown])
    host = pulse.view([])["hosts"][0]
    assert host["cpu_pct"] is None and host["ram_pct"] is None and host["disk_pct"] is None


def test_problems_and_warnings():
    refresh(incidents=[incident("i", "Finanzas"), incident("j", "n8n", iso(60))])
    view = pulse.view([])
    assert view["badge"]["text"] == "PROBLEMA"
    assert [i["name"] for i in view["incidents"]["items"]] == ["Finanzas", "n8n"]
    refresh(machines=[machine("h", "homelab", "host", fs=90), machine("g", "web", "container", observed="stopped")])
    view = pulse.view([])
    assert view["badge"]["text"] == "ATENCIÓN"
    assert [a["title"] for a in view["attention"]] == ["Disco de homelab al 90 %", "web parado"]
    assert pulse.view(["TV"])["badge"]["text"] == "PROBLEMA"


@pytest.mark.parametrize("status,wait", [(401, 900), (403, 60), (429, 90), (503, 60)])
def test_errors_keep_the_last_data_and_slow_down(status, wait):
    refresh()
    assert refresh(status=status) == wait
    view = pulse.view([])
    assert view["hosts"][0]["name"] == "homelab"
    assert view["hosts"][0]["cpu_pct"] is None
    # A 429 ends the round at once: what wasn't asked again is still recent.
    assert view["incidents"]["ok"] is (status == 429)


def test_rejected_token_is_tried_once_and_nothing_counts_as_data():
    seen = []
    assert refresh(status=401, seen=seen) == 900
    assert len(seen) == 1
    view = pulse.view([])
    assert view["all_failed"] and view["last"] == ""
    assert view["badge"]["text"] == "SIN DATOS"
    assert [a["title"] for a in view["attention"]] == ["token caducado o revocado"]


def test_a_new_token_ends_the_wait():
    async def run():
        waiting = asyncio.create_task(pulse._pause(900))
        await asyncio.sleep(0)
        with open(config.PULSE_TOKEN_FILE, "w") as file:
            file.write("another")
        await asyncio.wait_for(waiting, timeout=20)

    asyncio.run(run())


def test_never_guesses_the_plug():
    plug = {"state": "active", "availability": "unknown", "freshness": freshness()}
    refresh(devices=[{**plug, "id": "a"}, {**plug, "id": "b"}])
    assert "PULSE_DEVICE_ID" in pulse.view([])["energy"]["error"]


def test_token_never_goes_over_plain_http(monkeypatch):
    monkeypatch.setattr(config, "PULSE_BASE_URL", "http://192.0.2.1:8443")
    seen = []
    refresh(seen=seen)
    assert seen == []


@pytest.mark.parametrize("status", [200, 503])
def test_pages(status):
    refresh(incidents=[incident("i", "Finanzas")])
    if status != 200:
        refresh(status=status)
    for path in ("/", "/estado", "/partials/status", "/partials/strip", "/api/apps"):
        response = client.get(path)
        assert response.status_code == 200
        assert TOKEN not in response.text
    assert "homelab" in client.get("/estado").text.lower()


def test_without_token_only_the_network_panel_stays(monkeypatch):
    monkeypatch.setattr(config, "PULSE_TOKEN_FILE", "/nonexistent")
    html = client.get("/estado").text
    assert "Pulse sin configurar" in html and "network-security" in html and "ATENCI" not in html


def test_summary_distinguishes_outage_from_recovery():
    refresh(incidents=[incident("i", "Servicio")])
    summary = client.get("/partials/strip").text
    assert "1 incidencia" in summary and "Servicio" in summary
    refresh(status=503)
    summary = client.get("/partials/strip").text
    assert "Pulse" in summary and "Último dato" in summary
    assert "Sin incidencias" not in summary
