# homepanel

See `README.md` for what this project is, the stack, and local dev setup. This file is only about conventions for working in this repo.

## Versioning

- App version lives in `app/__init__.py` (`__version__`), semver, exposed via `/healthz` and the footer (`app_version` template context).
- Currently `1.0.0`. Bump it when a meaningful block of work lands (a new integration, a UI milestone), not on every commit.

## Commits

- Commit each closed logical block separately (one connector, one UI section, one cleanup) rather than batching everything at the end of a session.
- Commit message explains *why*, not just what changed.
- Never put real credentials or API keys in `.env.example` — it's tracked in git and this repo is public. Real values only go in `.env` (gitignored).

## Design reference

- Órbita uses a fixed-order icon grid, a compact summary above the apps, a nine-dot external launcher and a search overlay on both pages. Keep the 17-item sample visible at desktop sizes without scrolling. Use synthetic data for previews.
- Default to dark Grafito. Define palettes in `app/static/theme.js` (loaded before paint), use the shared CSS variables and keep Manrope and all icons local. The sprite combines Lucide, Simple Icons and the marks of Logbook and lionApp; Hermes uses its own logo (`hermes.png`, MIT). Their licenses and Manrope's are in `app/static/`.
- Use native links. Selecting a host type affects just the next app. Preserve the only available address and show a label if it differs from the selection. Keep the keyboard shortcuts and never move tiles during search.
- Preserve the live source's unknown, stale and error states. Never supply placeholder readings in production.

## Local dev server

- `.venv\Scripts\python -m uvicorn app.main:app --reload` (see README for full setup).
- `--reload` occasionally fails to pick up changes on Windows/WatchFiles (stale worker). If a change doesn't seem to apply after a save, fully stop and restart the process instead of trusting the auto-reload.
