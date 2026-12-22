"""Does each own app answer? Probed from homepanel itself, in the background,
so pages never wait for a slow app and the answer doesn't depend on any other
service being up."""

import asyncio
import ipaddress
import logging
from urllib.parse import urlsplit

import httpx

from app import links

log = logging.getLogger(__name__)

PROBE_SECONDS = 30

# url -> whether it answered last time. A url not here hasn't been checked yet.
_results: dict[str, bool] = {}


def _is_ip(url: str) -> bool:
    try:
        ipaddress.ip_address(urlsplit(url).hostname or "")
    except ValueError:
        return False
    return True


async def _probe(client: httpx.AsyncClient, url: str) -> bool:
    try:
        response = await client.get(url, timeout=5, follow_redirects=True)
    except (httpx.HTTPError, httpx.InvalidURL):
        return False
    return response.status_code < 500


async def check(urls: list[str]) -> dict[str, bool]:
    # Services reached by IP usually present a self-signed certificate, which
    # would otherwise show as down. Names are verified.
    async with httpx.AsyncClient() as by_name, httpx.AsyncClient(verify=False) as by_ip:
        answers = await asyncio.gather(
            *(_probe(by_ip if _is_ip(url) else by_name, url) for url in urls)
        )
    return dict(zip(urls, answers))


async def probe_forever() -> None:
    global _results
    while True:
        try:
            _results = await check([app["url"] for app in links.load()["apps"]])
        except Exception:
            # One bad round must not stop the checks for good.
            log.exception("could not check the apps")
        await asyncio.sleep(PROBE_SECONDS)


def states(apps: list[dict]) -> list[str]:
    """"ok", "down" or "unknown", in the order of the apps."""
    return [
        "unknown" if app["url"] not in _results else "ok" if _results[app["url"]] else "down"
        for app in apps
    ]


def summary(app_states: list[str]) -> dict:
    """The header badge. It only speaks about what was checked: the apps."""
    down = app_states.count("down")
    if down:
        return {"css": "error", "text": f"{down} SIN RESPUESTA"}
    if not app_states or "unknown" in app_states:
        return {"css": "dim", "text": "SIN COMPROBAR"}
    return {"css": "ok", "text": "APPS OK"}
