import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import __version__, config, links
from app.integrations import adguard, apps, cloudflare, npm, pulse, weather

@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(apps.probe_forever())]
    if config.PULSE_BASE_URL:
        tasks.append(asyncio.create_task(pulse.refresh_forever()))
    yield
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="homepanel", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

@app.get("/healthz")
async def healthz():
    return {"status": "ok", "version": __version__}


def _state() -> dict:
    """Links, app states, header badge and, if it is set up, what Pulse knows."""
    catalog = links.load()
    states = apps.states(catalog["apps"])
    badge = apps.summary(states)
    status = None
    if pulse.configured():
        status = pulse.view([app["name"] for app, state in zip(catalog["apps"], states) if state == "down"])
        badge = status["badge"]
    return {"catalog": catalog, "states": states, "badge": badge, "pulse": status}


def _page(request: Request, template: str, **context):
    return templates.TemplateResponse(
        request,
        template,
        {
            **_state(),
            "location_label": weather.location_label(),
            "app_version": __version__,
            **context,
        },
    )


@app.get("/")
async def index(request: Request):
    return _page(request, "index.html", page="home")


@app.get("/estado")
async def status_page(request: Request):
    return _page(request, "estado.html", page="status")


@app.get("/api/apps")
async def app_states():
    state = _state()
    return {
        "apps": [{"url": app["url"], "state": s} for app, s in zip(state["catalog"]["apps"], state["states"])],
        "badge": state["badge"],
    }


@app.get("/partials/status")
async def pulse_status(request: Request):
    return templates.TemplateResponse(request, "partials/status.html", {"pulse": _state()["pulse"]})


@app.get("/partials/strip")
async def pulse_strip(request: Request):
    return templates.TemplateResponse(request, "partials/strip.html", {"pulse": _state()["pulse"]})


@app.get("/partials/network-security")
async def network_security(request: Request):
    tunnel, npm_summary, dns_stats = await asyncio.gather(
        cloudflare.get_tunnel_status(), npm.get_summary(), adguard.get_stats()
    )
    return templates.TemplateResponse(
        request,
        "partials/network_security.html",
        {"tunnel": tunnel, "npm": npm_summary, "dns": dns_stats},
    )


@app.get("/partials/weather")
async def weather_status(request: Request):
    current = await weather.get_current()
    return templates.TemplateResponse(
        request,
        "partials/weather.html",
        {"weather": current, "location": weather.location_label()},
    )
