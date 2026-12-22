// Everything the page does in the browser. The links come in the HTML, so they
// work without any of this.
(() => {
  const DAYS = ["DOM", "LUN", "MAR", "MIE", "JUE", "VIE", "SAB"];
  const MONTHS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];
  const pad = n => String(n).padStart(2, "0");

  function tickClock() {
    const t = new Date();
    document.getElementById("clock-time").textContent =
      `${pad(t.getHours())}:${pad(t.getMinutes())}:${pad(t.getSeconds())}`;
    document.getElementById("clock-date").textContent =
      `${DAYS[t.getDay()]} ${pad(t.getDate())} ${MONTHS[t.getMonth()]} ${t.getFullYear()}`;
  }
  tickClock();
  setInterval(tickClock, 1000);

  // Server-rendered fragments: replace the element's content every N seconds.
  // Only the content changes, so a scrolled panel stays where it was.
  document.querySelectorAll("[data-refresh]").forEach(element => {
    async function refresh() {
      try {
        const response = await fetch(element.dataset.refresh);
        if (response.ok) element.innerHTML = await response.text();
      } catch { /* homepanel unreachable: keep what is on screen */ }
      setTimeout(refresh, element.dataset.every * 1000);
    }
    refresh();
  });

  const tiles = [...document.querySelectorAll(".tile")];

  async function refreshStates() {
    let delay = 30000;
    try {
      const data = await (await fetch("/api/apps")).json();
      const states = new Map(data.apps.map(app => [app.url, app.state]));
      tiles.forEach(tile => {
        tile.classList.remove("ok", "down", "unknown");
        tile.classList.add(states.get(tile.dataset.url) || "unknown");
      });
      document.getElementById("status-badge").className = "status-badge " + data.badge.css;
      document.getElementById("status-text").textContent = data.badge.text;
      // Right after a restart the first round of checks is still running.
      if (data.apps.some(app => app.state === "unknown")) delay = 3000;
    } catch {
      document.getElementById("status-badge").className = "status-badge dim";
      document.getElementById("status-text").textContent = "SIN DATOS";
    }
    setTimeout(refreshStates, delay);
  }
  refreshStates();

  const input = document.getElementById("search-input");
  if (!input) return;

  const hint = document.getElementById("search-hint");
  const items = [...tiles, ...document.querySelectorAll(".external-link")];
  let found = [];
  let selected = 0;

  const startsWith = (item, q) => (item.dataset.name || "").toLowerCase().startsWith(q);

  function search() {
    const q = input.value.trim().toLowerCase();
    found = q ? items.filter(item => item.dataset.search.includes(q)) : [];
    found.sort((a, b) => startsWith(b, q) - startsWith(a, q));
    if (q && "estado".startsWith(q)) found.push({ dataset: { name: "Estado" }, status: true });

    tiles.forEach(tile => { tile.hidden = Boolean(q) && !found.includes(tile); });
    document.querySelectorAll(".app-group").forEach(group => {
      group.hidden = !group.querySelector(".tile:not([hidden])");
    });
    selected = 0;
    paint();
  }

  function paint() {
    const q = input.value.trim();
    items.forEach(item => item.classList.toggle("selected", item === found[selected]));
    hint.textContent = !q ? "/ PARA BUSCAR"
      : found[selected] ? "INTRO → " + found[selected].dataset.name.toUpperCase()
      : "INTRO → BUSCAR EN GOOGLE";
  }

  function open(alternative) {
    const item = found[selected];
    if (!item) {
      window.open("https://www.google.com/search?q=" + encodeURIComponent(input.value.trim()), "_blank", "noopener");
    } else if (item.status) {
      location.href = "/estado";
    } else {
      const link = (alternative && item.querySelector(".tile-alt")) || item.querySelector(".tile-main") || item;
      window.open(link.href, "_blank", "noopener");
    }
  }

  input.addEventListener("input", search);
  input.addEventListener("keydown", e => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (e.key === "Escape") {
      input.value = "";
      search();
    } else if (e.key === "Enter" && input.value.trim()) {
      open(e.shiftKey);
    } else if (step && found.length) {
      selected = (selected + step + found.length) % found.length;
      paint();
    } else {
      return;
    }
    e.preventDefault();
  });

  document.addEventListener("keydown", e => {
    if (e.key !== "/" || document.activeElement === input) return;
    e.preventDefault();
    input.focus();
  });

  // Not on touch screens: it would open the keyboard on every visit.
  if (matchMedia("(pointer: fine)").matches) input.focus();
})();
