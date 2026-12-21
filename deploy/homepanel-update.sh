#!/bin/bash
# Polled by homepanel-update.timer (every 5 min). Pulls main if it moved,
# reinstalls dependencies in case requirements.txt changed, and restarts
# the service. Runs as root (see homepanel-update.service) purely so it can
# call systemctl; the app itself still runs unprivileged as "homepanel".
set -euo pipefail

cd /opt/homepanel

# /opt/homepanel is owned by "homepanel", not root, so git's ownership check
# (safe.directory, CVE-2022-24765) refuses to touch it otherwise. Scoped to
# this invocation rather than `git config --global`, so it doesn't depend on
# a one-off manual step on the box.
git() { command git -c safe.directory=/opt/homepanel "$@"; }

git fetch origin main --quiet

LOCAL=$(git rev-parse HEAD)
REMOTE=$(git rev-parse origin/main)
# A commit that didn't come up healthy, so the timer doesn't retry it forever.
# Inside .git: it survives `reset --hard`.
BAD=.git/homepanel-bad-commit

if [ "$LOCAL" = "$REMOTE" ]; then
  echo "$(date -Iseconds) up to date ($LOCAL)"
  exit 0
fi

if [ -f "$BAD" ] && [ "$(cat "$BAD")" = "$REMOTE" ]; then
  echo "$(date -Iseconds) skipping $REMOTE: it failed its health check, staying at $LOCAL"
  exit 0
fi

deploy() {
  # reset --hard, not merge --ff-only: this checkout is a disposable mirror of
  # origin/main, never a place for local edits, so any local drift (e.g. a
  # manual chmod applied directly on the box) should always lose, not block
  # the update. .env/.venv/.cache aren't tracked, so this never touches them.
  git reset --hard "$1" &&
    chown -R homepanel:homepanel /opt/homepanel &&
    su -s /bin/bash homepanel -c "/opt/homepanel/.venv/bin/pip install -q -r requirements.txt" &&
    systemctl restart homepanel
}

healthy() {
  local attempt
  for attempt in $(seq 15); do
    sleep 2
    .venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)" 2>/dev/null && return 0
  done
  return 1
}

echo "$(date -Iseconds) updating $LOCAL -> $REMOTE"
if deploy "$REMOTE" && healthy; then
  rm -f "$BAD"
  echo "$(date -Iseconds) restarted homepanel at $REMOTE"
else
  echo "$REMOTE" > "$BAD"
  echo "$(date -Iseconds) $REMOTE is not healthy, going back to $LOCAL"
  deploy "$LOCAL"
  exit 1
fi
