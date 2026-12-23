(() => {
  const id = (name) => document.getElementById(name);
  const icon = (name) => `<svg aria-hidden="true"><use href="/static/icons.svg#${name}"></use></svg>`;
  const input = document.querySelector("#field input");
  const results = id("results"),
    dots = id("dots");
  const tiles = [...document.querySelectorAll("#grid .tile")];
  const items = [...tiles, ...document.querySelectorAll("#menu .tile"), id("state")];
  const routes = [...document.querySelectorAll("[data-route]")];
  let selected = 0;

  function tick() {
    const now = new Date();
    id("clock-time").textContent = now.toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" });
    id("clock-date").textContent = now.toLocaleDateString("es", {
      weekday: "short",
      day: "numeric",
      month: "short",
    });
  }
  tick();
  setInterval(tick, 1000);

  function menu(show) {
    if (!dots) return;
    id("menu").hidden = !show;
    dots.setAttribute("aria-expanded", show);
  }
  if (dots)
    dots.onclick = () => {
      clearSearch();
      menu(id("menu").hidden);
    };

  const panel = id("appearance"),
    theme = id("theme");
  panel.innerHTML =
    '<h2>Apariencia</h2><div class="switch">' +
    modes.map((m, i) => '<button data-mode="' + i + '">' + m + "</button>").join("") +
    '</div><h3>Color</h3><div class="samples">' +
    Object.keys(palettes)
      .map((p) => '<button data-palette="' + p + '"><i></i>' + p + icon("check") + "</button>")
      .join("") +
    "</div>";
  function preview() {
    theme.innerHTML = icon(dark ? "sun" : "moon");
    panel.querySelectorAll("button").forEach((b) => {
      let p = b.dataset.palette;
      b.setAttribute("aria-pressed", p ? p === palette : +b.dataset.mode === choice);
      if (p) {
        let c = palettes[p][+dark].split(" ");
        b.firstChild.style.background =
          "linear-gradient(110deg,#" + c[0] + " 36%,#" + c[3] + " 36% 68%,#" + c[6] + " 68%)";
      }
    });
  }
  preview();
  function appearance(show) {
    panel.hidden = !show;
    theme.setAttribute("aria-expanded", show);
  }
  theme.onclick = () => {
    clearSearch();
    menu(false);
    appearance(panel.hidden);
  };
  panel.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.palette) palette = b.dataset.palette;
    else choice = +b.dataset.mode;
    try {
      localStorage.setItem("orbita.apariencia", JSON.stringify([palette, choice]));
    } catch {}
    apply();
    preview();
  };
  system.onchange = () => {
    apply();
    preview();
  };
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#theme,#appearance")) appearance(false);
  });
  document.addEventListener("focusin", (e) => {
    if (!e.target.closest("#theme,#appearance")) appearance(false);
  });

  function closeOutside(e) {
    if (!e.target.closest("#menu,#dots")) menu(false);
    if (!e.target.closest("#finder")) clearSearch();
  }
  document.addEventListener("focusin", closeOutside);
  document.addEventListener("click", closeOutside);

  // A URL's scheme and position in the catalog say nothing about its host type.
  function kind(url) {
    const host = new URL(url, document.baseURI).hostname;
    return host.startsWith("[") || /^\d+\.\d+\.\d+\.\d+$/.test(host) ? "IP" : "Dominio";
  }
  function selectRoute(route) {
    const primary = route === "Principal";
    id("options").querySelector("b").hidden = primary;
    routes.forEach((b) => b.setAttribute("aria-pressed", b.dataset.route === route));
    for (const tile of tiles) {
      const { url, alt } = tile.dataset;
      const match = primary ? url : [url, alt].find((u) => u && kind(u) === route);
      tile.href = match || url;
      tile.classList.toggle("missing", !match);
      const label = tile.querySelector(".only");
      label.hidden = !!match;
      label.textContent = match ? "" : kind(url) === "IP" ? "Solo IP" : "Solo dominio";
    }
  }
  routes.forEach((b) => (b.onclick = () => selectRoute(b.dataset.route)));

  // Leave native navigation intact, including middle-click and modifier keys.
  function followed(e) {
    const link = e.target.closest("a");
    if (!link || (e.type === "auxclick" && e.button !== 1)) return;
    setTimeout(() => {
      if (link.dataset.url) selectRoute("Principal");
      menu(false);
      clearSearch();
    }, 0);
  }
  document.addEventListener("click", followed);
  document.addEventListener("auxclick", followed);

  function clearSearch() {
    input.value = "";
    results.hidden = true;
    id("selection").textContent = "";
  }
  function normalize(text) {
    return text
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }
  function resultLink(item) {
    const link = document.createElement("a");
    link.href = item.href;
    if (item.target) {
      link.target = "_blank";
      link.rel = "noopener";
    }
    if (item.dataset.url) {
      link.dataset.url = item.dataset.url;
      link.dataset.alt = item.dataset.alt;
    }
    const info = document.createElement("small");
    info.textContent = item.dataset.url
      ? (item.classList.contains("down") ? "! Sin respuesta · " : "") + kind(item.href)
      : "Externo";
    if (item === id("state")) info.textContent = "Panel";
    link.append(
      item.querySelector(".logo")?.cloneNode(true) || "",
      item.dataset.name || item.textContent,
      info,
    );
    return link;
  }
  function highlight(index) {
    selected = (index + results.children.length) % results.children.length;
    for (const link of results.children) link.classList.toggle("active", link === results.children[selected]);
    const current = results.children[selected];
    id("selection").textContent = current.innerText;
    current.scrollIntoView({ block: "nearest" });
  }
  function search() {
    const term = normalize(input.value.trim());
    if (!term) {
      results.hidden = true;
      id("selection").textContent = "";
      return;
    }
    const starts = (item) => normalize(item.dataset.name || item.textContent).startsWith(term);
    const matches = items.filter((item) => normalize(item.dataset.search || item.textContent).includes(term));
    matches.sort((a, b) => starts(b) - starts(a));
    results.replaceChildren(...matches.map(resultLink));
    if (!matches.length) {
      const google = document.createElement("a");
      google.textContent = "Buscar en Google ↗";
      google.href = "https://www.google.com/search?q=" + encodeURIComponent(input.value.trim());
      google.target = "_blank";
      google.rel = "noopener";
      results.append(google);
    }
    results.hidden = false;
    highlight(0);
  }
  input.oninput = search;
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (e.key === "Escape") {
      if (!panel.hidden) theme.focus();
      if (dots && !id("menu").hidden) dots.focus();
      if (!results.hidden) input.focus();
      appearance(false);
      menu(false);
      clearSearch();
      return;
    }
    if (e.target !== input) {
      // Focus before the browser composes an accented first character.
      if (e.key === "Dead" || e.key === "Process") {
        input.focus();
        return;
      }
      if (e.key === "/" || (e.key.length === 1 && e.key !== " ")) {
        e.preventDefault();
        input.focus();
        if (e.key !== "/") {
          input.setRangeText(e.key, input.selectionStart, input.selectionEnd, "end");
          search();
        }
      }
      return;
    }
    if (e.key === "/" && !input.value) e.preventDefault();
    if (results.hidden) return;
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (step) {
      e.preventDefault();
      highlight(selected + step);
    }
    if (e.key === "Enter") {
      e.preventDefault();
      const link = results.children[selected];
      if (e.shiftKey && link.dataset.alt)
        link.href = link.href === new URL(link.dataset.url).href ? link.dataset.alt : link.dataset.url;
      link.click();
    }
  });

  document.querySelectorAll("[data-refresh]").forEach((element) => {
    async function refresh() {
      try {
        const response = await fetch(element.dataset.refresh);
        if (!response.ok) throw Error();
        const html = await response.text();
        const focused = element.contains(document.activeElement)
          ? [...element.querySelectorAll("a")].indexOf(document.activeElement)
          : -1;
        element.innerHTML = html;
        element.querySelectorAll("a")[focused]?.focus({ preventScroll: true });
      } catch {
        element.textContent = element.id === "weather" ? "Tiempo —" : "Sin datos actuales";
      }
      setTimeout(refresh, element.dataset.every * 1000);
    }
    refresh();
  });
  async function refreshStates() {
    let delay = 30000;
    const states = new Map();
    try {
      const response = await fetch("/api/apps");
      const data = await response.json();
      for (const app of data.apps) states.set(app.url, app.state);
      if (data.apps.some((a) => a.state === "unknown")) delay = 3000;
    } catch {
      /* Leave links usable with unknown health. */
    }
    for (const tile of tiles) {
      tile.classList.remove("ok", "down", "unknown");
      tile.classList.add(states.get(tile.dataset.url) || "unknown");
    }
    setTimeout(refreshStates, delay);
  }
  if (tiles.length) refreshStates();
})();
