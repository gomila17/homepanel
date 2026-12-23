"""The start page's links: read from apps.json and externos.json, with the .env
lists as fallback, and never losing the links because of a typo."""

import json
import os

import pytest
from fastapi.testclient import TestClient

from app import config, links
from app.integrations import apps
from app.main import app

client = TestClient(app)

APP = {
    "id": "uno",
    "name": "Servicio uno",
    "description": "para probar",
    "group": "Diario",
    "url": "https://uno.example.test",
    "accesses": [{"label": "IP", "url": "http://192.0.2.10:8080"}],
}


@pytest.fixture(autouse=True)
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(config, "APPS", [])
    monkeypatch.setattr(config, "LAN_APPS", [])
    monkeypatch.setattr(config, "EXTERNAL_LINKS", [])
    monkeypatch.setattr(apps, "_results", {})
    links._cache.clear()
    return tmp_path


def write(directory, name, content, mtime=None):
    path = directory / name
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    if mtime:
        os.utime(path, (mtime, mtime))


def test_reads_the_logbook_export_format(config_dir):
    write(config_dir, "apps.json", [APP, {**APP, "id": "dos", "group": "Homelab", "accesses": []}])
    catalog = links.load()
    assert [group["name"] for group in catalog["groups"]] == ["Diario", "Homelab"]
    assert catalog["apps"][0]["alt_url"] == "http://192.0.2.10:8080"
    assert catalog["apps"][1]["alt_url"] == ""
    assert catalog["errors"] == []


def test_without_files_merges_the_env_lists_by_name(monkeypatch):
    monkeypatch.setattr(config, "APPS", [{"name": "Uno", "kind": "K", "url": "https://uno.example.test"}])
    monkeypatch.setattr(
        config,
        "LAN_APPS",
        [{"name": "uno", "url": "http://192.0.2.1"}, {"name": "Solo LAN", "url": "http://192.0.2.2"}],
    )
    catalog = links.load()
    assert [(a["name"], a["url"], a["alt_url"]) for a in catalog["apps"]] == [
        ("Uno", "https://uno.example.test", "http://192.0.2.1"),
        ("Solo LAN", "http://192.0.2.2", ""),
    ]
    assert catalog["source"] == ".env"


@pytest.mark.parametrize(
    "bad",
    [
        "{not json",
        [{**APP, "url": "javascript:alert(1)"}],
        [{**APP, "url": "https://user:secretword@uno.example.test"}],
        [APP, APP],
        [{**APP, "name": ""}],
        [{**APP, "accesses": ["texto"]}],
    ],
)
def test_a_bad_file_keeps_the_last_good_one(config_dir, bad):
    write(config_dir, "apps.json", [APP], mtime=1_000_000)
    links.load()
    write(config_dir, "apps.json", bad, mtime=2_000_000)
    catalog = links.load()
    assert [a["name"] for a in catalog["apps"]] == ["Servicio uno"]
    assert len(catalog["errors"]) == 1
    assert "secretword" not in catalog["errors"][0]


def test_changes_are_picked_up_without_restarting(config_dir):
    write(config_dir, "externos.json", [{"name": "A", "url": "https://a.example.test"}], mtime=1_000_000)
    assert links.load()["external"][0]["name"] == "A"
    write(config_dir, "externos.json", [{"name": "B", "url": "https://b.example.test"}], mtime=2_000_000)
    assert links.load()["external"][0]["name"] == "B"


def test_start_page_has_every_link_in_the_html(config_dir):
    write(config_dir, "apps.json", [APP])
    write(config_dir, "externos.json", [{"name": "Externo", "url": "https://ext.example.test"}])
    html = client.get("/").text
    for url in (APP["url"], APP["accesses"][0]["url"], "https://ext.example.test"):
        assert f'href="{url}"' in html


def test_app_states(config_dir, monkeypatch):
    write(config_dir, "apps.json", [APP])
    assert client.get("/api/apps").json()["badge"]["text"] == "SIN COMPROBAR"
    monkeypatch.setattr(apps, "_results", {APP["url"]: False})
    data = client.get("/api/apps").json()
    assert data["apps"] == [{"url": APP["url"], "state": "down"}]
    assert data["badge"] == {"css": "error", "text": "1 SIN RESPUESTA"}
    monkeypatch.setattr(apps, "_results", {APP["url"]: True})
    assert client.get("/api/apps").json()["badge"]["css"] == "ok"


@pytest.mark.parametrize("path", ["/", "/estado"])
def test_orbita_search_catalog_and_local_assets(config_dir, path):
    alternative = APP["accesses"][0]["url"]
    write(config_dir, "apps.json", [{**APP, "url": alternative, "accesses": [{"url": APP["url"]}]}])
    write(config_dir, "externos.json", [{"name": "Externo", "url": APP["url"]}])
    html = client.get(path).text
    assert f'data-url="{alternative}" data-alt="{APP["url"]}"' in html
    assert 'id="menu" hidden' in html and 'data-name="Externo"' in html
    assert 'href="/static/icons.svg#layout-grid"' in html
    assert html.index("/static/theme.js") < html.index("/static/style.css")
    assert "fonts.googleapis" not in html


def test_down_app_remains_a_native_link(config_dir, monkeypatch):
    write(config_dir, "apps.json", [{**APP, "accesses": []}])
    monkeypatch.setattr(apps, "_results", {APP["url"]: False})
    html = client.get("/").text
    assert f'<a class="tile down" href="{APP["url"]}"' in html
    assert "Sin respuesta" in html
    assert 'id="dots"' not in html
