# homepanel: plan técnico del rediseño

Acompaña a [propuesta.md](propuesta.md). Nada de esto está programado.

## Stack

**El actual sirve**: FastAPI, Jinja2, SQLite y systemd en la LXC. Son dos pantallas de lectura para una persona; una SPA o un paso de compilación no aportan nada. No entra ninguna dependencia nueva (`tomllib` no hace falta: la configuración es JSON).

## Arquitectura

```
navegador ──► homepanel (LXC propia, :8000)
                ├─ /            HTML completo: apps y externos ya incluidos
                ├─ /estado      HTML con la última foto en memoria
                ├─ /partials/…  fragmentos, cada 30–60 s
                │
                ├─ configuración   /etc/homepanel/apps.json, externos.json
                ├─ sondeo de apps  cada 30 s (propio, sin Pulse)
                ├─ cliente Pulse   cada 60 s ──► https://pulse.gomila.dev/api/v1
                └─ red             cada 60 s ──► Cloudflare, AdGuard, NPM
                   tiempo          cada 10 min ► OpenWeather
```

Cambio principal: **las peticiones del navegador no salen a consultar nada**. Unas tareas en segundo plano guardan en memoria la última respuesta de cada fuente con su hora, y las páginas solo la pintan. Hoy cada refresco repite las llamadas (n8n, AdGuard y Cloudflare, dos veces por ciclo) y una fuente lenta retrasa el panel.

Cada fuente entrega lo mismo: `datos`, `hora del último éxito`, `error`. De ahí salen todos los estados de la propuesta, en un solo sitio.

## Qué se reutiliza y qué se reescribe

| Fichero | Qué pasa |
|---|---|
| `style.css` | Se reutiliza la base (colores, rejilla de fondo, paneles, medidores, barras). Se reescriben la distribución y las reglas de móvil; fuera las alturas fijas. |
| `base.html`, `index.html` | Se reescriben. Nuevo `estado.html`. El JS de reloj y buscador pasa a `static/app.js` y el buscador se amplía. |
| `integrations/apps.py` | Se reutiliza el sondeo; pasa a tarea de fondo. |
| `integrations/adguard.py`, `cloudflare.py`, `npm.py`, `weather.py` | Se quedan. En `npm.py`, arreglar la comparación de fechas con y sin zona (causa del 500) y quitar el recuento de hosts. |
| `integrations/shelly.py` | Se quita en la fase 3, tras comparar con Pulse. |
| `integrations/proxmox.py`, `n8n.py`, `vikunja.py` | Se quitan, con sus plantillas y variables. |
| Nuevos | `links.py` (leer y validar los JSON), `pulse.py` (cliente), `snapshot.py` (tareas de fondo y memoria), `health.py` (estado global). |

## Fuentes de datos

| Dato | Fuente | homepanel deja de consultar |
|---|---|---|
| Máquinas y guests de `homelab` y `minipc` | Pulse `GET /machines`; CPU 24 h con `/machines/{id}/history` solo al abrir «Estado» | Proxmox (`homepage@pam!homepage`) |
| Almacenamiento | Pulse `GET /storage` | — |
| Consumo | Pulse `GET /devices/{id}` y `/devices/{id}/energy?period=month` (mes actual y anterior para 30 días; hoy sale de `days`) | El Shelly |
| Incidencias y monitores | Pulse `GET /incidents`, `/monitors` | — |
| Copias y procesos | Pulse `GET /processes`, cuando haya fuentes | — |
| ¿Responde cada app? | **Propio** (petición HTTP desde la LXC) | — |
| Túnel, certificado, DNS | Propio (Cloudflare, NPM, AdGuard) | — |
| Tiempo | OpenWeather | — |

El sondeo de apps se queda propio a propósito: Pulse corre en `docker-host`, y si cae, homepanel tiene que seguir diciendo qué responde y qué no.

**Cliente de Pulse.** Cumple `pulse/docs/api-consumidores-v1.md`:

- Solo `GET`, `Authorization: Bearer`, sin seguir redirecciones, timeout de 5 s, TLS verificado.
- Ciclo de 60 s: unas 7 peticiones (límite, 120 por minuto). Con `429`, respetar `Retry-After`; con `401`/`403`, parar y avisar «token caducado o sin permiso», sin reintentar en bucle.
- `null` es desconocido: nunca `or 0`. La antigüedad se recalcula con `observedAt + staleAfterSeconds`, no con la hora de la respuesta.
- UUID como identidad. El enchufe se elige por UUID en la configuración, no «el primero».
- Listas paginadas: seguir `hasNext`.
- La forma exacta de `uptime`, disco y CPU por máquina se toma de respuestas reales en la fase 0.

## Configuración de enlaces

Dos ficheros **fuera del repositorio**, en `/etc/homepanel/`. El despliegue automático hace `git reset --hard`, y el repositorio es público.

- `apps.json`: el formato de exportación del lanzador de Logbook (`id`, `name`, `description`, `group`, `url`, `lanOnly`, `accesses`…). El primer acceso es el botón `IP`. Los grupos salen en orden de aparición. Los campos que no usa homepanel se ignoran.
- `externos.json`: `[{"name", "url"}]`.

Reglas:

- Se releen al cambiar la fecha del fichero; no hay que reiniciar.
- Se valida entero: `url` solo `http`/`https`, sin usuario ni contraseña; `id` sin repetir. Si falla, se conserva lo último bueno y se muestra el error (app y campo, sin volcar el contenido).
- **Si los ficheros no existen**, se construyen a partir de `APPS_JSON`, `LAN_APPS_JSON` y `EXTERNAL_LINKS_JSON` del `.env`. Así el primer despliegue no rompe nada.

Actualizar desde el PC, tras «Descargar JSON» en Logbook:

```powershell
scp apps.json root@<ip-de-homepanel>:/etc/homepanel/apps.json
```

No hay editor web: homepanel no tiene login.

## Secretos (dónde viven, nunca valores)

| Secreto | Dónde | Cambio |
|---|---|---|
| Token de lectura de Pulse | `/etc/homepanel/pulse.token` (`root:homepanel`, `640`) | **Nuevo**. Registrado en Pulse → «Consumidores» como `home-panel`, permisos `energy`, `machines`, `operations`, 365 días. Sin copia: se regenera. |
| Cloudflare, AdGuard, NPM, OpenWeather | `/opt/homepanel/.env` (`600`) | Igual |
| Proxmox, Vikunja, n8n, Shelly | `/opt/homepanel/.env` | Se borran en la fase 3. Toni revoca en Proxmox el token que ya no use nadie. |

El token no llega nunca al navegador, a la URL ni a los logs. Caduca: crear en Logbook una tarea de renovación al registrarlo.

`AdGuard` y `NPM` usan la contraseña de administrador (NPM no da tokens de solo lectura). Con la decisión 5 de la propuesta se pueden quitar las dos.

Sigue valiendo: solo LAN y Tailscale, sin Proxy Host ni túnel.

## Sin dependencias de internet

htmx se ha sustituido en la fase 1 por unas líneas en `static/app.js`. IBM Plex Mono se servirá desde `static/` (su licencia permite redistribuirla; incluirla); **pendiente**: hoy sigue viniendo de Google Fonts. Los iconos de DuckDuckGo se cambian por iniciales.

## Pruebas

Con `pytest`, sin red, como ahora:

- `links.py`: fichero válido, roto, ausente (vuelta al `.env`), URL con credenciales, ids repetidos, recarga al cambiar.
- `pulse.py` con respuestas de ejemplo escritas según el contrato: datos frescos, antiguos, `null`, estado desconocido, 401, 403, 429, 503, timeout, JSON roto, paginación.
- Páginas con **todas** las fuentes caídas: `/` responde 200 y contiene todos los enlaces.
- Ni el HTML ni los logs contienen el token.
- El HTML no referencia ningún dominio externo como recurso (scripts, CSS, imágenes).
- `npm.py`: certificado con fecha sin zona (regresión del 500).
- Estado global: una prueba por nivel.

A mano antes de cada fase: navegador a 1440×900 y 375 px, teclado, y apagar Pulse de mentira.

## Despliegue

Igual que hoy: **mergear a `main` despliega en la LXC en menos de 5 minutos**. Por eso cada fase debe funcionar sin pasos previos en el servidor.

Dos añadidos en la fase 1:

- El script de actualización comprueba `/healthz` tras reiniciar; si falla, vuelve al commit anterior. El timer volvería a avanzar en el siguiente ciclo, así que además debe apuntar el commit malo y saltárselo.
- `homepanel-update.sh` y las unidades de systemd instaladas no cambian solas: si se toca una unidad, hay que copiarla a mano.

Antes de la fase 1: snapshot de la LXC en Proxmox (lo hace Toni). Volver atrás: revertir el commit en `main`.

`/etc/homepanel` entra en el backup de Proxmox. La copia externa no cambia: las LXC no entran en ella. Al dejar de registrar el Shelly, `data/shelly.db` se conserva (tiene desde el 8 dic; Pulse, desde el 12 dic).

## Migración y fases

### Fase 0: comprobaciones (sin código)

- Registrar el consumidor en Pulse y, desde la LXC, pedir `/status`, `/machines`, `/devices` e `/incidents` por `https://pulse.gomila.dev`.
- Guardar respuestas de ejemplo, **sin datos sensibles**, como base de las pruebas.

**Hecho:** las cuatro peticiones responden 200 desde la LXC. Si `/api/v1` no está disponible en la versión desplegada (`d6dfd63`), primero se actualiza Pulse.

### Fase 1: la puerta (0.9.0)

Pantalla de inicio nueva, `links.py`, barra externa, buscador, móvil, recursos locales. Fuera el panel de Vikunja. Los paneles restantes pasan tal cual a `/estado`, con el 500 de NPM arreglado.

**Hecho:** a 1440×900 se ven todas las apps y externos sin bajar; en 375 px no hay desplazamiento horizontal de la página; con los ficheros ausentes salen las apps del `.env`; con la red de la LXC sin internet los enlaces funcionan; desplegado y usado una semana como página de inicio. No depende de la fase 0.

### Fase 2: Pulse (0.10.0)

`pulse.py`, `snapshot.py`, `health.py`; «Estado» con máquinas, consumo e incidencias; tira de estado real. El registrador del Shelly sigue funcionando por detrás.

**Hecho:** los dos hosts y sus guests coinciden con Proxmox; el consumo de 7 días completos difiere menos de un 2 % del de homepanel; parar Pulse un momento (con permiso de Toni) deja el aviso correcto sin ceros ni errores 500; una caída real o de prueba en Kuma aparece en «Incidencias».

Programada (0.10.0) sin la fase 0: las respuestas de ejemplo de las pruebas salen del código de Pulse, no de la instancia real. Queda fuera el aviso por certificado a menos de 15 días en el estado global, y los paneles de Red y del lector propio del Shelly siguen como estaban.

### Fase 3: limpieza (1.0.0)

Fuera Proxmox, n8n, Vikunja y Shelly (código, variables, `.env.example`, pruebas). README, `DEPLOYMENT.md` y el runbook e inventario del homelab al día.

**Hecho:** ninguna variable ni petición a los servicios retirados; token de Proxmox revocado; monitor de homepanel en Kuma si Toni quiere cambiar su decisión de no tenerlo; documentación actualizada.

Comprobado el 22 dic 2026 antes de retirar: consumo del 13 al 21 dic, 12,746 kWh en el lector propio y 12,744 kWh en Pulse (diferencia diaria máxima del 0,5 %); CPU, RAM y disco de `homelab` coincidentes con Proxmox y las 8 máquinas presentes; con Pulse parado, aviso correcto sin ceros ni errores 500, y la caída apareció en «Incidencias». `minipc` no se comparó contra su Proxmox. La semana de uso de la fase 1 no se esperó.

### Fase 4: opcional

Copias y procesos (depende de fuentes nuevas en Pulse) y después el inventario de versiones. Sincronizar la lista de apps desde Logbook.

## Sin comprobar

- Que la API de consumidores responda en el Pulse desplegado, a través de NPM. El contrato dice «local por defecto» y que HTTPS y conectividad eran un bloque aparte.
- La forma real de las respuestas: solo he leído el contrato.
- El `.env` y los enlaces que hay hoy en el servidor.
- El lanzador real de Logbook (qué apps y direcciones tiene).
- Que los nombres `.gomila.dev` resuelvan y tengan TLS válido desde la LXC.
