const $ = (id) => document.getElementById(id);
const icons = {
  arrow: "M4 12h16m-7-7 7 7-7 7",
  back: "M20 12H4m7 7-7-7 7-7",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3h.01",
  logout: "M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5",
  plus: "M5 12h14M12 5v14",
  full: "M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5",
  refresh: "M20 10a8 8 0 1 0-1 7M20 4v6h-6",
  drive: "M3 13l3-9h12l3 9v7H3zm0 0h18m-4 3h.01",
  power: "M12 2v10m-5-7a9 9 0 1 0 10 0",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  monitor: "M3 4h18v13H3zM12 17v4m-4 0h8",
};
const icon = (key) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
  icons[key] +
  '"/></svg>';
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
let state,
  filter = "all",
  client,
  current,
  timer,
  revision = 0;
function show(page) {
  for (const id of ["viewer", "dashboard", "signin"])
    $(id).hidden = id !== page;
}
function notify(message) {
  const toast = $("notice");
  (document.querySelector("dialog[open]") || document.body).append(toast);
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (toast.hidden = true), 5000);
}
async function run(button, task, label) {
  const before = button.innerHTML;
  button.disabled = true;
  if (label) button.textContent = label;
  try {
    await task();
  } catch (err) {
    notify(err.message);
  } finally {
    button.disabled = false;
    button.innerHTML = before;
  }
}
function disconnect() {
  const old = client;
  client = null;
  old?.disconnect();
}
function signedOut() {
  revision++;
  disconnect();
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  state = null;
  filter = "all";
  $("cards").replaceChildren();
  show("signin");
}
async function api(path, method = "GET", data) {
  const response = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    if (response.status === 401) signedOut();
    throw new Error((await response.text()) || "Request failed");
  }
  return response.json();
}
async function refresh() {
  const version = ++revision;
  const next = await api("desktops");
  if (revision !== version) return;
  state = next;
  $("username").textContent = state.user;
  document.querySelector(".avatar").textContent = state.user[0].toUpperCase();
  show("dashboard");
  render();
}
function resources(size) {
  const [cpu, mb] = state.sizes[size];
  return cpu + " vCPU · " + mb / 1024 + " GB RAM";
}
function render() {
  const all = state.desktops;
  const running = all.filter((d) => d.running);
  $("summary").innerHTML =
    "<span>" +
    icon("monitor") +
    all.length +
    ' total</span><span><b class="dot"></b>' +
    running.length +
    " running</span><span>" +
    icon("drive") +
    running.reduce((n, d) => n + state.sizes[d.size][1], 0) / 1024 +
    " GB allocated</span>";
  document.querySelectorAll("[data-filter]").forEach((b) => {
    b.classList.toggle("selected", b.dataset.filter === filter);
    b.setAttribute("aria-pressed", String(b.dataset.filter === filter));
  });
  const cards = $("cards");
  cards.replaceChildren();
  for (const d of all) {
    if (filter !== "all" && d.running !== (filter === "running")) continue;
    const card = document.createElement("article");
    const action = d.running ? "Force off" : "Delete desktop";
    card.innerHTML =
      '<div class="wallpaper"></div><div class="content"><div class="row"><h3></h3><span class="badge ' +
      (d.running ? "online" : "") +
      '">' +
      (d.running ? "Running" : "Stopped") +
      '</span></div><div class="details"><span></span><span>' +
      resources(d.size) +
      '</span></div><div class="actions"><button class="' +
      (d.running ? "primary" : "") +
      '">' +
      icon(d.running ? "monitor" : "power") +
      (d.running ? "Open console" : "Start & open") +
      '</button><button title="' +
      action +
      '" aria-label="' +
      action +
      '">' +
      icon(d.running ? "power" : "trash") +
      "</button></div></div>";
    card.querySelector(".wallpaper").classList.add(d.image);
    card.querySelector("h3").textContent = d.name;
    card.querySelector(".details span").textContent =
      state.images[d.image] || d.image;
    const [open, danger] = card.querySelectorAll("button");
    const url = "desktops/" + d.id;
    open.onclick = () =>
      run(
        open,
        async () => {
          if (!d.running) await api(url + "/start", "POST");
          await connect(d);
        },
        "Opening…",
      );
    danger.onclick = () =>
      run(danger, async () => {
        if (
          !confirm(
            d.running
              ? "Force off " +
                  d.name +
                  "? Unsaved work may be lost. Shut down inside the OS when possible."
              : "Permanently delete " + d.name + " and all files on its disk?",
          )
        )
          return;
        await api(
          url + (d.running ? "/stop" : ""),
          d.running ? "POST" : "DELETE",
        );
        await refresh();
      });
    cards.append(card);
  }
  if (!cards.children.length) {
    const ready = state.ready && Object.keys(state.images).length;
    const message = !state.ready
      ? "The desktop runtime is missing on this host."
      : !ready
        ? "No desktop images installed."
        : "Choose an OS and size to launch your first desktop.";
    cards.innerHTML =
      '<div class="empty">' +
      icon("monitor") +
      "<h3>" +
      (all.length
        ? "No " + filter + " desktops"
        : "Your workspace starts here") +
      "</h3><p>" +
      (all.length ? "Switch to All to view your library." : message) +
      '</p><button class="primary">' +
      (all.length ? "Show all" : ready ? "Create desktop" : "Setup guide") +
      "</button></div>";
    cards.querySelector("button").onclick = () => {
      if (all.length) {
        filter = "all";
        render();
      } else $("new").click();
    };
  }
}
function choice(group, name, entries) {
  $(group).replaceChildren();
  entries.forEach(([key, label, description], index) => {
    const option = document.createElement("label");
    const radio = document.createElement("input");
    Object.assign(radio, {
      type: "radio",
      name,
      value: key,
      checked: index === 0,
    });
    option.append(radio, label);
    if (description) {
      const line = document.createElement("span");
      line.textContent = description;
      option.append(line);
    }
    $(group).append(option);
  });
}
$("new").onclick = () => {
  if (!state.ready || !Object.keys(state.images).length)
    return $("guide").showModal();
  $("launch").reset();
  choice("images", "image", Object.entries(state.images));
  choice(
    "sizes",
    "size",
    Object.keys(state.sizes).map((k) => [
      k,
      k[0].toUpperCase() + k.slice(1),
      resources(k),
    ]),
  );
  $("creator").showModal();
};
$("credentials").onsubmit = (e) => {
  e.preventDefault();
  run(
    e.submitter,
    async () => {
      await api("login", "POST", Object.fromEntries(new FormData(e.target)));
      e.target.reset();
      await refresh();
    },
    "Signing in…",
  );
};
$("launch").onsubmit = (e) => {
  e.preventDefault();
  run(
    e.submitter,
    async () => {
      const d = await api(
        "desktops",
        "POST",
        Object.fromEntries(new FormData(e.target)),
      );
      $("creator").close();
      filter = "all";
      await connect(d);
    },
    "Starting desktop…",
  );
};
async function connect(d) {
  revision++;
  disconnect();
  current = d;
  $("screen").replaceChildren();
  $("title").textContent = d.name;
  $("connection").textContent = "Connecting…";
  $("retry").hidden = true;
  show("viewer");
  try {
    const { default: RFB } = await import("/novnc/core/rfb.js");
    if ($("viewer").hidden) return;
    const url = new URL("/api/desktops/" + d.id + "/console", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const rfb = (client = new RFB($("screen"), url.href));
    rfb.scaleViewport = true;
    rfb.addEventListener("connect", () => {
      if (rfb === client) {
        $("connection").textContent = "Connected";
        rfb.focus();
      }
    });
    rfb.addEventListener("disconnect", () => {
      if (rfb !== client) return;
      $("connection").textContent = "Disconnected";
      $("retry").hidden = false;
    });
  } catch {
    $("connection").textContent = "Console unavailable";
    $("retry").hidden = false;
    notify("Check the noVNC installation and use HTTPS or localhost.");
  }
}
$("retry").onclick = () => connect(current);
$("cad").onclick = () => client?.sendCtrlAltDel();
$("full").onclick = () =>
  run($("full"), async () => {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await $("viewer").requestFullscreen();
  });
$("back").onclick = () =>
  run($("back"), async () => {
    if (document.fullscreenElement) await document.exitFullscreen();
    disconnect();
    await refresh();
  });
$("logout").onclick = () =>
  run($("logout"), async () => {
    await api("logout", "POST");
    signedOut();
  });
$("refresh").onclick = () => run($("refresh"), refresh);
$("help").onclick = () => $("guide").showModal();
document
  .querySelectorAll("[data-close]")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
document.querySelectorAll("[data-filter]").forEach(
  (b) =>
    (b.onclick = () => {
      filter = b.dataset.filter;
      render();
    }),
);
setInterval(() => {
  if (
    !$("dashboard").hidden &&
    !document.hidden &&
    !document.querySelector("dialog[open],button:disabled")
  )
    refresh().catch((e) => notify(e.message));
}, 15000);
refresh().catch((e) => {
  show("signin");
  if (!e.message.includes("sign in")) notify(e.message);
});
