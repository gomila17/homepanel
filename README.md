# homepanel

Dashboard propio para el homelab, pensado para sustituir a [Homepage](https://github.com/gethomepage/homepage) a medio plazo y como proyecto de portfolio.

## Por qué

Homepage cubre bien los enlaces, pero no dice de un vistazo cómo está el homelab. homepanel junta las apps propias con un estado real: qué responde, cómo van las máquinas, cuánto consumen y qué incidencias hay.

## Stack

- **Backend**: Python + [FastAPI](https://fastapi.tiangolo.com/)
- **Frontend**: server-rendered con Jinja2 y un único fichero de JavaScript (sin SPA ni build)

Elegido para minimizar dependencias y footprint, manteniendo el código legible.

## De dónde salen los datos

- **[Pulse](DEPLOYMENT.md#conectar-pulse)** (API de solo lectura): hosts Proxmox y sus máquinas, consumo eléctrico e incidencias de Uptime Kuma. homepanel no consulta Proxmox ni el enchufe.
- **Propio**: si cada app responde, para que se sepa aunque Pulse esté caído.
- **Cloudflare, Nginx Proxy Manager y AdGuard**: túnel, certificados y DNS.
- **OpenWeather**: el tiempo de la cabecera.

## Pantallas

- **Inicio** (`/`): buscador, enlaces externos y las apps propias, cada una con un punto que dice si responde.
- **Estado** (`/estado`): lo que va mal, los dos hosts Proxmox y sus máquinas, consumo, incidencias y red. Sin Pulse configurado, solo la red.

Pulse se configura con `PULSE_BASE_URL` y un token de solo lectura ([DEPLOYMENT.md](DEPLOYMENT.md#conectar-pulse)).

El rediseño completo y lo que queda por hacer está en [docs/rediseno/](docs/rediseno/propuesta.md).

## Enlaces

Dos ficheros en `/etc/homepanel/` (o en `HOMEPANEL_CONFIG_DIR`), fuera del repositorio. Se releen solos al cambiar.

`apps.json`, en el formato que exporta el lanzador de Logbook (el primer elemento de `accesses` es el botón `IP`):

```json
[
  {"id": "servicio", "name": "Servicio", "description": "para qué es", "group": "Diario",
   "url": "https://servicio.example.test",
   "accesses": [{"label": "IP", "url": "http://192.0.2.10:8080"}]}
]
```

`externos.json`:

```json
[{"name": "GitHub", "url": "https://github.com"}]
```

Si un fichero está mal, se sigue usando la última versión buena y la página dice qué falla. Mientras un fichero no exista, se usan `APPS_JSON`, `LAN_APPS_JSON` y `EXTERNAL_LINKS_JSON` del `.env`.

## Despliegue

Pensado para un LXC dedicado en Proxmox (no como stack de Portainer en `docker-host`), para que el dashboard no dependa de la misma infraestructura que está monitorizando.

Guía paso a paso y automatización de despliegue: [DEPLOYMENT.md](DEPLOYMENT.md).

## Desarrollo local

```bash
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # y rellenar credenciales
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Abrir http://127.0.0.1:8000

## Tests

```bash
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Corren sin `.env` ni servicios externos: cada integración ya cae a un estado
"sin configurar" en vez de fallar, así que los tests solo comprueban que ese
camino no rompe nada. Se ejecutan en CI en cada PR contra `main`.
