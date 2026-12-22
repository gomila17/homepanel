import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import __version__, config, links
from app.integrations import adguard, apps, cloudflare, n8n, npm, proxmox, pulse, shelly, weather

@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(apps.probe_forever())]
    if config.PULSE_BASE_URL:
        tasks.append(asyncio.create_task(pulse.refresh_forever()))
    if shelly._configured():
        tasks.append(asyncio.create_task(shelly.sample_forever()))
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


@app.get("/partials/n8n-executions")
async def n8n_executions(request: Request):
    executions = await n8n.get_recent_executions()
    return templates.TemplateResponse(
        request, "partials/n8n_executions.html", {"executions": executions}
    )


# Plain def: FastAPI runs it in a thread, so reading SQLite doesn't block the loop.
@app.get("/partials/power")
def power(request: Request):
    return templates.TemplateResponse(
        request,
        "partials/power.html",
        {"power": shelly.get_history(), "configured": shelly._configured()},
    )


@app.get("/partials/system-telemetry")
async def system_telemetry(request: Request):
    telemetry = await proxmox.get_telemetry()
    return templates.TemplateResponse(
        request, "partials/system_telemetry.html", {"telemetry": telemetry}
    )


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


@app.get("/partials/infrastructure")
async def infrastructure(request: Request):
    executions, proxmox_status, dns_stats, tunnel, npm_summary = await asyncio.gather(
        n8n.get_recent_executions(),
        proxmox.get_status(),
        adguard.get_stats(),
        cloudflare.get_tunnel_status(),
        npm.get_summary(),
    )

    nodes = proxmox_status.get("nodes", [])
    guests = proxmox_status.get("guests", [])
    tunnel_url = (
        f"https://one.dash.cloudflare.com/{config.CLOUDFLARE_ACCOUNT_ID}/networks/tunnels"
        if config.CLOUDFLARE_ACCOUNT_ID
        else ""
    )

    services = [
        _infra_service(
            "N8N",
            config.N8N_BASE_URL,
            configured=bool(config.N8N_BASE_URL and config.N8N_API_KEY),
            reachable=bool(executions),
            meta=f"{len(executions)} EJECUCIONES" if executions else None,
        ),
        _infra_service(
            "PROXMOX VE",
            config.PROXMOX_BASE_URL,
            configured=proxmox._configured(),
            reachable=any(n["online"] for n in nodes),
            meta=f"{len(guests)} GUESTS" if nodes else None,
        ),
        _infra_service(
            "ADGUARD HOME",
            config.ADGUARD_BASE_URL,
            configured=adguard._configured(),
            reachable=bool(dns_stats),
            meta=f"{dns_stats['avg_latency_ms']} MS" if dns_stats else None,
        ),
        _infra_service(
            "CLOUDFLARE TUNNEL",
            tunnel_url,
            configured=cloudflare._configured(),
            reachable=bool(tunnel),
            meta=f"{tunnel['routes']} ROUTES" if tunnel else None,
        ),
        _infra_service(
            "NGINX PROXY MANAGER",
            config.NPM_BASE_URL,
            configured=npm._configured(),
            reachable=bool(npm_summary),
            meta=f"{npm_summary['hosts_total']} HOSTS" if npm_summary else None,
        ),
    ]

    return templates.TemplateResponse(
        request,
        "partials/infrastructure.html",
        {"services": services, "guests": guests},
    )


def _infra_service(name: str, url: str, *, configured: bool, reachable: bool, meta: str | None) -> dict:
    if not configured:
        state, css = "SIN CONFIGURAR", "dim"
    elif reachable:
        state, css = "ONLINE", "ok"
    else:
        state, css = "SIN RESPUESTA", "error"
    return {"name": name, "url": url or "#", "state": state, "css": css, "meta": meta or "—"}


@app.get("/partials/weather")
async def weather_status(request: Request):
    current = await weather.get_current()
    return templates.TemplateResponse(
        request,
        "partials/weather.html",
        {"weather": current, "location": weather.location_label()},
    )
