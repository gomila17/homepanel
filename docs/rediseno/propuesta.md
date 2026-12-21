# homepanel: propuesta de rediseño

Fecha: 22 dic 2026. Cuelga de la iniciativa 3, «Datos del homelab» (ver en un sitio fiable cómo está el homelab). Es solo diseño: la aplicación no se ha tocado.

Bocetos: [bocetos.html](bocetos.html) · Plan: [plan-tecnico.md](plan-tecnico.md)

## Objetivo

homepanel es **la puerta del homelab**: la página de inicio desde la que se llega a cualquier app en un gesto, y que de paso dice si hay algo que mirar. El detalle del estado está a un clic.

Orden de prioridades: 1) enlaces a las apps propias, 2) barra de enlaces externos, 3) quitar lo que no aplica, 4) misma estética, 5) plan técnico.

## Lo que pasa hoy

Comprobado levantando `main` (0.8.0) en local con datos inventados:

- **Las apps están al final de la página.** El panel «Applications» empieza a 940 px de alto en una pantalla de 1440×900, así que no se ve sin bajar. En móvil (375 px) empieza a 2525 px y la columna mide 74 px de ancho.
- La misma app sale dos o tres veces («Applications», «LAN Access» e «Infrastructure»).
- Los enlaces externos están escondidos tras un botón de rejilla.
- `NOMINAL`, `HOMELAB-01` y `8 / 8 CONFIGURED` son textos fijos o sin valor: «nominal» sale aunque todo esté caído.
- «Proxy hosts online» cuenta los *habilitados*, no los que responden.
- Fallos conocidos (runbook `referencia/homepanel.md`): *Network / Security* e *Infrastructure* dan 500 por la fecha de los certificados de NPM; el panel de n8n no tiene datos.
- htmx, la fuente y los iconos se cargan de internet: sin conexión, la página de inicio de la LAN se queda a medias.

## Paneles actuales y su destino

| Hoy | Destino | Qué cambia y por qué |
|---|---|---|
| Cabecera: marca, reloj, tiempo | **Se queda** | Más baja. El tiempo desaparece si falla, en vez de «SIN DATOS». |
| Cabecera: `SYSTEM STATUS NOMINAL` | **Cambia** | Calculado de verdad: `NOMINAL`, `ATENCIÓN`, `PROBLEMA` o `SIN DATOS`. |
| Cabecera: `NODE`, `SERVICES` | **Se va** | No informan de nada. |
| Rejilla de accesos rápidos | **Cambia** | Barra siempre visible bajo el buscador. |
| Buscador | **Cambia** | Filtra las apps mientras se escribe, con flechas e Intro. |
| Applications + LAN Access | **Se fusionan** | Una ficha por app, con su dirección principal y la de IP dentro. Pasan a ser lo primero de la página. |
| Infrastructure | **Se va** | Repite las apps. Sus enlaces pasan a las fichas; los guests, a «Máquinas». |
| System Telemetry | **Cambia** | Pasa a «Estado › Máquinas», con datos de Pulse y con **los dos hosts** (hoy no se ve `minipc`). Se pierden carga media y red RX/TX, que Pulse no da. |
| Node Status (guests) | **Cambia** | Dentro de la tarjeta de cada host. |
| Consumo eléctrico | **Cambia** | Datos de Pulse. Se quedan: ahora, hoy, mes y barras de 30 días. Se van: gráfica de potencia de 24 h y «estimado 30 días» (la API de Pulse no da serie de potencia y pide no calcular consumo a partir de ella); la gráfica se ve en Pulse. |
| Network / Security | **Cambia** (reducido) | Tres líneas: túnel de Cloudflare, caducidad del certificado y AdGuard. Se van las barras DNS de 24 h y los contadores de NPM. |
| N8N Workflow Executions | **Se va** | Quedan 3 flujos activos, los errores ya llegan por Telegram y el panel no funciona. n8n sigue como enlace y vigilado por Kuma. |
| Vikunja | **Se va** | Parado desde el 21 dic 2026. Las tareas viven en Logbook y no se sustituye por una lista de tareas (eso es de Logbook). |
| — | **Nuevo: Incidencias** | De Pulse (que las lee de Kuma). Es lo que más acerca a «un sitio fiable». |
| — | **Nuevo: Copias y procesos** | Solo cuando Pulse tenga esas fuentes (hoy tiene Shelly, dos Proxmox y Kuma). Mientras, no se dibuja. |

Radicale (parado) tampoco aparece entre las apps.

## Pantallas

Solo dos.

### 1. Inicio (`/`)

1. Cabecera baja: marca, estado global, reloj y tiempo.
2. Buscador.
3. **Barra de enlaces externos**, una fila.
4. **Apps propias**, por grupos, en fichas enteras pulsables: nombre, para qué es, punto de estado y botón `IP`.
5. **Tira de estado** de una línea: máquinas, incidencias y consumo. Cada bloque lleva a «Estado».

A 1440×900 todo cabe sin bajar.

**Disposición: dos variantes** (conmutables en los bocetos).

- **A (recomendada): apps a todo el ancho**, estado en una tira debajo. Fichas grandes, se lee de arriba abajo y el móvil sale solo.
- B: apps a la izquierda y columna de estado a la derecha. Se ve más estado sin cambiar de pantalla, pero las apps quedan más estrechas y el ojo se reparte. Contradice la prioridad 1.

### 2. Estado (`/estado`)

En este orden: **Atención** (solo lo que va mal, o una línea «nada que mirar»), Máquinas, Consumo, Incidencias, Red y, cuando existan, Copias. Cada bloque enlaza con su origen (Pulse, Proxmox, Kuma).

## Lista inicial de apps

Sacada del inventario del 22 dic 2026. Las direcciones no van en el repositorio (es público): están en `apps.json`, fuera de Git. «IP» indica si la ficha lleva un segundo botón.

| Grupo | App | Botón IP |
|---|---|---|
| Diario | Logbook | sí |
| Diario | Hermes | sí |
| Diario | Vaultwarden | no |
| Diario | Finanzas (Wealthfolio) | sí |
| Diario | TV (Dispatcharr) | sí |
| Diario | openGym | sí |
| Diario | n8n | no |
| Homelab | Pulse | sí |
| Homelab | Uptime Kuma | no |
| Homelab | Portainer | sí |
| Homelab | Nginx Proxy Manager | no |
| Homelab | AdGuard | no |
| Homelab | Proxmox `homelab` | no |
| Homelab | Proxmox `minipc` | no |
| Red y web | Router Vodafone | no |
| Red y web | Punto de acceso | no |
| Red y web | Web CV | sí |

Samba no es una web: queda fuera. Pulsar en `openGym` por IP no sirve para entrar con passkey (exige su nombre), así que se puede quitar ese botón.

## Barra de enlaces externos

Propuesta inicial, en este orden: **GitHub · Gmail · Drive · Claude · ChatGPT · Cloudflare · Tailscale · Discord · Telegram · LinkedIn**. No he podido ver la lista que haya hoy en el `.env` del servidor; si existe, manda la tuya.

Se configura en un fichero `externos.json` en el servidor, sin tocar código ni reiniciar:

```json
[
  {"name": "GitHub", "url": "https://github.com/gomila17"},
  {"name": "Gmail",  "url": "https://mail.google.com"}
]
```

Sin comprobación de estado. Iconos: iniciales dibujadas por la propia página, sin pedir nada a terceros.

## Comportamiento

**Buscador y teclado**

- En el ordenador el cursor empieza en el buscador; en el móvil no (no abre el teclado solo).
- `/` vuelve al buscador; `Esc` lo vacía.
- Escribir filtra por nombre, descripción y grupo, en apps y externos. Primero los que empiezan así.
- `↑ ↓ ← →` mueven la selección, `Intro` abre, `Mayús+Intro` abre la dirección de IP.
- Sin coincidencias, `Intro` busca en Google (como hoy).
- Escribir «estado» + `Intro` abre la pantalla de estado.
- Los enlaces abren en pestaña nueva, como hoy.

No propongo atajos de una letra: chocan con escribir en el buscador.

**Móvil** (dentro de casa o por Tailscale): fichas en dos columnas, externos en una fila que se desliza, tira de estado apilada. Todo lo pulsable mide al menos 44 px.

**Tema**: solo oscuro, como el actual. No añado tema claro.

**Cuando algo falla.** Regla: los enlaces no dependen de nada más que de homepanel.

| Falla | Qué se ve |
|---|---|
| Una app no responde | Punto rojo y «sin respuesta». El enlace sigue funcionando. |
| Pulse no responde | Apps y externos igual. «Pulse no disponible», con el último dato en gris y su hora. Nunca ceros ni «caído». |
| Un dato de Pulse está antiguo | Sin valor actual («—») y «último hace 12 min». |
| `docker-host` caído | La página carga (vive en su propia LXC). Casi todas las apps en rojo; quedan Kuma, AdGuard y Proxmox. |
| Cloudflare, AdGuard o el tiempo no responden | Solo su línea queda en «sin datos»; el tiempo se oculta. |
| `apps.json` mal escrito | Se sigue usando la última versión buena y sale un aviso arriba con el error. |
| Sin JavaScript | Las apps y los externos se ven y funcionan: vienen en el HTML. |

El estado global sale de lo que se sabe: `PROBLEMA` (una incidencia abierta o una app sin respuesta), `ATENCIÓN` (certificado a menos de 15 días, disco por encima del 85 %, dato antiguo), `SIN DATOS` (Pulse no responde y no hay problemas propios), `NOMINAL` el resto.

## Reparto con Logbook «Apps»

| | homepanel | Logbook «Apps» |
|---|---|---|
| Para qué | **Llegar** a una app | **Saber de** una app: tareas, notas, incidencias, runbook |
| Dónde corre | LXC propia: aguanta una caída de Docker | `docker-host` |
| Estado | Lo comprueba él mismo | El de Uptime Kuma |
| Edición | Fichero | «Ajustes», en la web |

Para no mantener dos listas: **homepanel lee el mismo JSON que Logbook exporta** («Ajustes» → «Apps del lanzador» → «Descargar JSON»). Se edita en Logbook, se descarga y se copia a homepanel. Cada ficha puede tener un enlace secundario «ficha» a `https://logbook.gomila.dev/apps/<id>`. homepanel no muestra tareas.

La copia puede quedarse atrasada; el pie de página enseña la fecha del fichero. Que se sincronice solo necesitaría que Logbook publicara el lanzador en su API externa, que hoy no lo hace. Sería una tarea de Logbook, para más adelante.

## Decisiones que te tocan

Para todas he elegido ya; cambia lo que quieras.

1. **Disposición**: A (elegida) o B.
2. **Enlaces externos**: revisar la lista de diez.
3. **Apps**: ¿sobran Router, punto de acceso o Web CV? ¿Falta algo?
4. **n8n**: fuera del panel (elegido) o arreglarlo apuntando a la IP de la LAN.
5. **Red**: tres líneas (elegido) o quitarlo del todo, con lo que homepanel se quedaría sin claves de Cloudflare, AdGuard y NPM.
6. **Gráfica de potencia de 24 h**: perderla (elegido), pedir a Pulse esa serie en su API, o mantener el lector propio del Shelly.
7. **Abrir enlaces**: pestaña nueva (elegido) o la misma.
8. **Lista de apps**: copiar el JSON de Logbook (elegido) o un fichero propio que se edite a mano.
9. **Caducidad del token de Pulse**: 365 días con una tarea en Logbook para renovarlo (elegido).
