import json
import os

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _env_bool(name: str, default: bool = True) -> bool:
    return _env(name, str(default)).strip().lower() not in ("false", "0", "no")


def _env_json_list(name: str) -> list[dict]:
    raw = _env(name)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


N8N_BASE_URL = _env("N8N_BASE_URL")
N8N_API_KEY = _env("N8N_API_KEY")

PROXMOX_BASE_URL = _env("PROXMOX_BASE_URL")
PROXMOX_TOKEN_ID = _env("PROXMOX_TOKEN_ID")
PROXMOX_TOKEN_SECRET = _env("PROXMOX_TOKEN_SECRET")
PROXMOX_VERIFY_SSL = _env_bool("PROXMOX_VERIFY_SSL", True)

ADGUARD_BASE_URL = _env("ADGUARD_BASE_URL")
ADGUARD_USERNAME = _env("ADGUARD_USERNAME")
ADGUARD_PASSWORD = _env("ADGUARD_PASSWORD")

CLOUDFLARE_API_TOKEN = _env("CLOUDFLARE_API_TOKEN")
CLOUDFLARE_ACCOUNT_ID = _env("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_TUNNEL_ID = _env("CLOUDFLARE_TUNNEL_ID")

NPM_BASE_URL = _env("NPM_BASE_URL")
NPM_EMAIL = _env("NPM_EMAIL")
NPM_PASSWORD = _env("NPM_PASSWORD")

OPENWEATHER_API_KEY = _env("OPENWEATHER_API_KEY")
OPENWEATHER_LOCATION = _env("OPENWEATHER_LOCATION")

def _env_float(name: str) -> float | None:
    try:
        return float(_env(name).replace(",", "."))
    except ValueError:
        return None


SHELLY_BASE_URL = _env("SHELLY_BASE_URL")
SHELLY_PASSWORD = _env("SHELLY_PASSWORD")
SHELLY_DB_PATH = _env("SHELLY_DB_PATH", "data/shelly.db")
ELECTRICITY_EUR_PER_KWH = _env_float("ELECTRICITY_EUR_PER_KWH")
TIMEZONE = _env("TIMEZONE", "Europe/Madrid")

# Pulse's read-only API. Without both, the status screen keeps its old panels.
PULSE_BASE_URL = _env("PULSE_BASE_URL")
PULSE_TOKEN_FILE = _env("PULSE_TOKEN_FILE", "/etc/homepanel/pulse.token")
PULSE_DEVICE_ID = _env("PULSE_DEVICE_ID")
PULSE_CA_FILE = _env("PULSE_CA_FILE")

# Where apps.json and externos.json live (see app/links.py).
CONFIG_DIR = _env("HOMEPANEL_CONFIG_DIR", "/etc/homepanel")

APPS = _env_json_list("APPS_JSON")
LAN_APPS = _env_json_list("LAN_APPS_JSON")
EXTERNAL_LINKS = _env_json_list("EXTERNAL_LINKS_JSON")
