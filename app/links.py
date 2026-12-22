"""What the start page links to: own apps and external sites.

Read from two JSON files outside the repository (this repo is public, and the
auto-update does `git reset --hard`):

- apps.json: the format Logbook's launcher exports.
- externos.json: [{"name", "url"}].

While a file doesn't exist, the matching .env lists are used instead. A file
that exists but is wrong keeps the last good version and reports the error.
"""

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from app import config

APPS_FILE = "apps.json"
EXTERNAL_FILE = "externos.json"

# path -> (mtime_ns, size) of the last read, its result and its error
_cache: dict[Path, dict] = {}


def _url(value) -> str:
    """The URL if it is a plain http(s) one, else ValueError."""
    if not isinstance(value, str):
        raise ValueError("url")
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
        raise ValueError("url")
    return value


def _text(entry: dict, field: str, required: bool = False) -> str:
    value = entry.get(field) or ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValueError(field)
    return value.strip()


def _app(name: str, url: str, description: str = "", alt_url: str = "", group: str = "Apps") -> dict:
    return {
        "name": name,
        "url": url,
        "description": description,
        "alt_url": alt_url,
        "group": group,
    }


def _parse_apps(raw) -> list[dict]:
    if not isinstance(raw, list):
        raise ValueError("no es una lista")
    apps, seen = [], set()
    for number, entry in enumerate(raw, 1):
        try:
            if not isinstance(entry, dict):
                raise ValueError("entrada")
            app_id = _text(entry, "id", required=True)
            if app_id in seen:
                raise ValueError("id repetido")
            seen.add(app_id)
            accesses = entry.get("accesses") or []
            apps.append(
                _app(
                    _text(entry, "name", required=True),
                    _url(entry.get("url")),
                    _text(entry, "description"),
                    _url(accesses[0].get("url")) if accesses else "",
                    _text(entry, "group", required=True),
                )
            )
        except (ValueError, AttributeError, TypeError, KeyError) as error:
            # Only the position and the field: never the file's contents.
            field = str(error) if isinstance(error, ValueError) else "formato"
            raise ValueError(f"app {number}: {field}") from None
    return apps


def _parse_external(raw) -> list[dict]:
    if not isinstance(raw, list):
        raise ValueError("no es una lista")
    links = []
    for number, entry in enumerate(raw, 1):
        try:
            if not isinstance(entry, dict):
                raise ValueError("entrada")
            links.append({"name": _text(entry, "name", required=True), "url": _url(entry.get("url"))})
        except ValueError as error:
            raise ValueError(f"enlace {number}: {error}") from None
    return links


def _env_apps() -> list[dict]:
    """APPS_JSON (by domain) and LAN_APPS_JSON (by IP) merged into one entry per name."""
    apps: dict[str, dict] = {}
    for entry in config.APPS:
        name = str(entry.get("name", "")).strip()
        if name and entry.get("url"):
            apps[name.lower()] = _app(name, entry["url"], entry.get("kind", ""))
    for entry in config.LAN_APPS:
        name = str(entry.get("name", "")).strip()
        if not name or not entry.get("url"):
            continue
        if name.lower() in apps:
            apps[name.lower()]["alt_url"] = entry["url"]
        else:
            apps[name.lower()] = _app(name, entry["url"], entry.get("kind", ""))
    return list(apps.values())


def _env_external() -> list[dict]:
    return [
        {"name": str(entry["name"]), "url": entry["url"]}
        for entry in config.EXTERNAL_LINKS
        if entry.get("name") and entry.get("url")
    ]


def _read(name: str, parse) -> tuple[list[dict] | None, str, float | None]:
    """(items, error, mtime). items is None when there is no usable file."""
    path = Path(config.CONFIG_DIR) / name
    try:
        stat = path.stat()
    except FileNotFoundError:
        _cache.pop(path, None)
        return None, "", None
    except OSError:
        cached = _cache.get(path, {})
        return cached.get("items"), f"{name}: no se puede leer", cached.get("mtime")

    key = (stat.st_mtime_ns, stat.st_size)
    cached = _cache.get(path)
    if not cached or cached["key"] != key:
        items = cached["items"] if cached else None
        mtime = cached["mtime"] if cached else None
        try:
            # utf-8-sig: Windows editors like to add a BOM.
            items = parse(json.loads(path.read_text(encoding="utf-8-sig")))
            mtime, error = stat.st_mtime, ""
        except json.JSONDecodeError as problem:
            error = f"{name}: JSON mal escrito en la línea {problem.lineno}"
        except ValueError as problem:
            error = f"{name}: {problem}"
        except OSError:
            error = f"{name}: no se puede leer"
        cached = _cache[path] = {"key": key, "items": items, "error": error, "mtime": mtime}
    return cached["items"], cached["error"], cached["mtime"]


def load() -> dict:
    apps, apps_error, apps_mtime = _read(APPS_FILE, _parse_apps)
    external, external_error, _ = _read(EXTERNAL_FILE, _parse_external)

    source = ".env"
    if apps is None:
        apps = _env_apps()
    else:
        source = f"{APPS_FILE} del {datetime.fromtimestamp(apps_mtime):%d/%m}"
    if external is None:
        external = _env_external()

    groups: dict[str, list] = {}
    for number, app in enumerate(apps):
        groups.setdefault(app["group"], []).append({**app, "number": number})

    return {
        "apps": apps,
        "groups": [{"name": name, "apps": items} for name, items in groups.items()],
        "external": external,
        "errors": [error for error in (apps_error, external_error) if error],
        "source": source,
    }
