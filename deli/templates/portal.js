"use strict";
const $ = (selector) => document.querySelector(selector);
const all = (selector) => [...document.querySelectorAll(selector)];
const form = $("#setup"),
  fields = form.elements;
const root = document.documentElement;
const t = (tr, en) => (root.lang === "tr" ? tr : en);
const locale = () => t("tr-TR", "en-US");
const labels = {
  load: ["Yük testi", "Load test"],
  stress: ["Stres testi", "Stress test"],
  smoke: ["Doğrulama", "Smoke test"],
};
const states = {
  idle: ["Hazır", "Ready"],
  running: ["Çalışıyor", "Running"],
  stopping: ["Durduruluyor", "Stopping"],
  stopped: ["Durduruldu", "Stopped"],
  done: ["Tamamlandı", "Completed"],
  failed: ["Kontrol başarısız", "Check failed"],
  error: ["Hata", "Error"],
};
const format = (n) => n.toLocaleString(locale(), { maximumFractionDigits: 2 });
const reportUrl = (id) => "/reports/" + id + "/report.html?lang=" + root.lang;
let state = { points: [], history: [], status: "idle" },
  pending = false,
  historyKey = "";
const busy = () => ["running", "stopping"].includes(state.status);

function show(element, visible) {
  element.hidden = !visible;
  element
    .querySelectorAll("input,select,textarea")
    .forEach((input) => (input.disabled = !visible));
}
function updateDefaults() {
  const imported =
    fields.loadFile.files.length || fields.source.value === "jmeter";
  all("#spike input").forEach((input) => (input.required = !imported));
  const defaults = imported
    ? t("Dosyadan", "From file")
    : t("Sabit (varsayılan)", "Constant (default)");
  fields.scenario.options[0].textContent = defaults;
  fields.users.placeholder = imported ? t("Dosyadan", "From file") : "10";
  fields.duration.placeholder = imported ? t("Dosyadan", "From file") : "60";
}
function configure() {
  const source = fields.source.value;
  all("[data-source]").forEach((el) => show(el, el.dataset.source === source));
  show($("#variables"), source !== "url");
  const smoke = fields.mode.querySelector('[value="smoke"]');
  smoke.disabled = source === "url";
  if (smoke.disabled && fields.mode.value === "smoke")
    fields.mode.value = "load";
  const mode = fields.mode.value;
  for (const key of Object.keys(labels)) show($("#" + key), mode === key);
  show($("#scenario"), mode === "load");
  show($("#fail"), mode !== "smoke");
  configureStudio();
  updateDefaults();
  for (const input of all(".upload input")) {
    input.parentElement.querySelector(".filename").textContent =
      input.files[0]?.name || "";
  }
  show($("#spike"), mode === "load" && fields.scenario.value === "spike");
  if (mode === "load" && fields.scenario.value === "gradual")
    $("#advanced").open = true;
  if (mode === "stress") {
    const preset = $("#preset").value;
    show($("#stressYaml"), preset === "yaml");
    show($("#stressFields"), preset !== "yaml");
    show($("#soak"), preset === "soak_stress");
    show($("#burst"), preset === "spike_stress");
    show($("#ramp"), preset === "linear_overload" || preset === "soak_stress");
  }
}
$("#stressFile").onchange = async (e) => {
  const file = e.target.files[0];
  if (file) {
    fields.config.value = "";
    fields.config.value = await file.text();
  }
};
form.onchange = configure;
form.addEventListener(
  "invalid",
  (e) => {
    const details = e.target.closest("details");
    if (details) details.open = true;
  },
  true,
);
$("#sample").onclick = () => {
  form.reset();
  $("#notice").textContent = "";
  fields.url.value = location.origin + "/demo";
  fields.users.value = 2;
  fields.duration.value = 10;
  fields["think-time"].value = 100;
  $("#advanced").open = false;
  configure();
  fields.url.focus();
};
configure();

function renderHistory() {
  const full = location.hash === "#reports";
  const projects = location.hash === "#projects";
  $("#test").hidden = full || projects;
  $("#history").hidden = projects;
  $("#projects").hidden = !projects;
  renderComparison(full);
  all("nav a").forEach((a) =>
    a.classList.toggle(
      "active",
      a.hash === (full ? "#reports" : projects ? "#projects" : "#test"),
    ),
  );
  $("#history h2 span").textContent = full
    ? t("Raporlar", "Reports")
    : t("Son testler", "Recent tests");
  $("#history a[href]").hidden = full;
  $("#search").hidden = !full;
  const term = full ? $("#search").value.toLocaleLowerCase(root.lang) : "";
  const rows = full
    ? state.history.filter((row) =>
        ((row.project || "") + " " + row.name + " " + t(...labels[row.mode]))
          .toLocaleLowerCase(root.lang)
          .includes(term),
      )
    : state.history.slice(0, 5);
  const body = $("#history table tbody");
  body.replaceChildren();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of [
      new Date(row.time * 1000).toLocaleString(locale()),
      row.project ? row.project + " · " + row.name : row.name,
      t(...labels[row.mode]),
      format(row.total),
    ])
      tr.insertCell().textContent = value;
    const badge = document.createElement("span");
    badge.className =
      "badge" + (row.interrupted ? " neutral" : row.passed ? "" : " bad");
    badge.textContent = row.interrupted
      ? t("Kesildi", "Interrupted")
      : row.passed
        ? t("Başarılı", "Passed")
        : t("Başarısız", "Failed");
    tr.insertCell().append(badge);
    const cell = tr.insertCell();
    for (const [file, title] of [
      ["report.html", t("Aç ↗", "Open ↗")],
      ["report.html?download", "HTML"],
      ["report.json", "JSON"],
      ["report.xml", "JUnit"],
      ["report_raw.json", t("Ham veri", "Raw data")],
    ]) {
      if (!row.files.includes(file.split("?")[0])) continue;
      const a = document.createElement("a");
      a.href = "/reports/" + row.id + "/" + file;
      a.textContent = title;
      if (file === "report.html") {
        a.href = reportUrl(row.id);
        a.target = "_blank";
        a.rel = "noopener";
      }
      cell.append(a);
    }
    rowActions(row, cell);
  }
  $("#noReports").hidden = rows.length > 0;
  $("#noReports").textContent = term
    ? t("Eşleşen rapor yok.", "No matching reports.")
    : t("Henüz rapor yok.", "No reports yet.");
}
window.onhashchange = renderHistory;
$("#search").oninput = renderHistory;
renderHistory();

function draw() {
  const canvas = $("#chart"),
    ctx = canvas.getContext("2d");
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (!w || !h) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = w * scale;
  canvas.height = h * scale;
  ctx.scale(scale, scale);
  const css = getComputedStyle(document.documentElement),
    color = (key) => css.getPropertyValue("--" + key).trim();
  const points = state.points,
    metric = $("#metric").value;
  const max = Math.max(1, ...points.map((p) => p[metric]));
  const step = 10 ** Math.floor(Math.log10(max));
  const top = (Math.ceil((max / step) * 2) * step) / 2;
  const first = points[0]?.seconds || 0,
    last = Math.max(first + 1, points.at(-1)?.seconds || 10);
  const compact = (n) =>
    n.toLocaleString(locale(), {
      notation: "compact",
      maximumFractionDigits: 1,
    });
  ctx.font = "12px Arial";
  const left = Math.max(40, ctx.measureText(compact(top)).width + 18),
    right = w - 22,
    bottom = h - 30;
  const x = (t) => left + ((right - left) * (t - first)) / (last - first);
  const y = (n) => bottom - ((bottom - 12) * n) / top;
  ctx.fillStyle = color("muted");
  ctx.strokeStyle = color("border");
  ctx.setLineDash([4, 4]);
  for (let i = 0; i <= 4; i++) {
    const v = (top * i) / 4;
    ctx.fillText(formatTick(v), 0, y(v) + 4);
    ctx.beginPath();
    ctx.moveTo(left, y(v));
    ctx.lineTo(right, y(v));
    ctx.stroke();
  }
  function formatTick(v) {
    return v >= 1000 ? compact(v) : format(v);
  }
  ctx.textAlign = "center";
  const count = w < 480 ? 2 : 5;
  for (let i = 0; i <= count; i++) {
    const tick = first + ((last - first) * i) / count;
    ctx.fillText(compact(tick) + t(" sn", " s"), x(tick), h - 5);
  }
  if (points.length) {
    ctx.setLineDash([]);
    ctx.beginPath();
    points.forEach((p) => ctx.lineTo(x(p.seconds), y(p[metric])));
    ctx.strokeStyle = color("green");
    ctx.lineWidth = 2.5;
    ctx.stroke();
    const tail = points.at(-1);
    ctx.lineTo(x(tail.seconds), bottom);
    ctx.lineTo(left, bottom);
    const fill = ctx.createLinearGradient(0, 0, 0, bottom);
    fill.addColorStop(0, color("green") + "44");
    fill.addColorStop(1, color("green") + "04");
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x(tail.seconds), y(tail[metric]), 4, 0, Math.PI * 2);
    ctx.fillStyle = color("green");
    ctx.fill();
  }
}
$("#metric").onchange = draw;
new ResizeObserver(draw).observe($("#plot"));
root.classList.toggle("dark", localStorage.getItem("deli.theme") === "dark");
$("#theme").onclick = () => {
  const dark = root.classList.toggle("dark");
  localStorage.setItem("deli.theme", dark ? "dark" : "light");
  draw();
  drawProfile();
};

function update(next) {
  const changed =
    next.current !== state.current || next.status !== state.status;
  state = next;
  renderStudio();
  $("#controls").disabled = busy();
  $("#start").hidden = busy();
  $("#sample").disabled = busy();
  $("#stop").hidden = !busy();
  $("#stop").textContent =
    state.status === "stopping"
      ? t("Hemen sonlandır", "Force stop")
      : t("Testi durdur", "Stop test");
  $("#status").textContent = t(...states[state.status]);
  $("#status").classList.toggle(
    "bad",
    ["error", "failed"].includes(state.status),
  );
  const point = state.points.at(-1);
  for (const key of ["total", "tps", "error", "p95"])
    $("#stat-" + key).textContent = point
      ? key === "error"
        ? (point.error / 100).toLocaleString(locale(), {
            style: "percent",
            maximumFractionDigits: 2,
          })
        : format(point[key])
      : "—";
  const sec = Math.floor(point?.seconds || 0);
  $("#clock").textContent = [Math.floor(sec / 60), sec % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
  $("#empty").hidden = Boolean(point);
  $("#logs").hidden = !state.log?.length;
  $("#logs pre").textContent = state.log?.join("\n") || "";
  if (changed)
    $("#logs").open = state.status === "error" || state.status === "failed";
  const report = state.history.find((row) => row.id === state.current);
  $("#result").hidden = !report && !point;
  $("#result span").textContent = report
    ? report.interrupted
      ? t("Kısmi rapor", "Partial report")
      : report.passed
        ? t("Başarılı", "Passed")
        : t("Başarısız", "Failed")
    : point
      ? format(point.users) +
        t(" kullanıcı", point.users === 1 ? " user" : " users")
      : "";
  if (point && (report?.mode === "stress" || point.phase > 1))
    $("#result span").textContent += t(
      ` · ${point.phase}. aşama ölçümleri`,
      ` · Phase ${point.phase} metrics`,
    );
  $("#result a").hidden = !report;
  if (report) $("#result a").href = reportUrl(report.id);
  const key = state.history.map((row) => row.id).join();
  if (key !== historyKey) {
    historyKey = key;
    renderHistory();
  }
  if (changed || busy()) draw();
}

async function request(action, data) {
  const options = { headers: { "X-Deli": $('meta[name="deli"]').content } };
  if (data) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const response = await fetch("/api/" + action, options);
  if (!response.ok)
    throw new Error(
      (await response.json()).error || "Portal isteği reddedildi.",
    );
  return response.json();
}
function error(message) {
  $("#error").hidden = !message;
  $("#error").dataset.message = message;
  $("#error").textContent = translateError(message);
  if (message) $("#error").scrollIntoView({ block: "nearest" });
}
async function collectForm() {
  const data = {};
  if (fields.mode.value === "stress" && $("#preset").value !== "yaml") {
    const config = { scenario: $("#preset").value };
    for (const input of all("#stressFields input:enabled"))
      config[input.dataset.key] = input.valueAsNumber;
    data.config = JSON.stringify(config);
  }
  for (const [key, value] of new FormData(form)) {
    if (value instanceof File) {
      if (value.name) {
        data[key === "loadFile" ? "config" : key] = await value.text();
        if (key === "jmeter" || key === "collection")
          data.filename = value.name;
        if (key === "targets") data.targetFilename = value.name;
      }
    } else if (value !== "") data[key] = value;
  }

  const channels = all("[data-channel]:checked").map(
    (el) => el.dataset.channel,
  );
  if (channels.length) data.notify = channels.join(",");
  return data;
}
async function submit(action) {
  if (pending) return;
  pending = true;
  error("");
  $("#start").disabled = $("#stop").disabled = true;
  try {
    const data =
      action === "stop" ? { id: state.current } : await collectForm();
    update(await request(action, data));
    if (action === "start" && matchMedia("(max-width:820px)").matches)
      $("#monitor").scrollIntoView();
  } catch (e) {
    error(e.message);
  } finally {
    pending = false;
    $("#start").disabled = $("#stop").disabled = false;
  }
}
form.onsubmit = (e) => {
  e.preventDefault();
  submit("start");
};
$("#stop").onclick = () => submit("stop");
async function poll() {
  const previous = state;
  try {
    if (!pending) {
      const next = await request("state");
      if (!pending && previous === state) update(next);
      $("#online").classList.remove("off");
      connectionLabel();
    }
  } catch {
    $("#online").classList.add("off");
    connectionLabel();
  } finally {
    setTimeout(poll, busy() ? 750 : 2500);
  }
}
const translations = all("[data-en]").map((el) => [el, el.textContent]);
function connectionLabel() {
  const online = $("#online");
  online.lastChild.textContent = online.classList.contains("off")
    ? t("Bağlantı kesildi", "Disconnected")
    : t("Yerel bağlantı", "Local connection");
}
function translateError(message) {
  if (message.startsWith("Invalid URL on lines: "))
    return (
      t("Geçersiz URL bulunan satırlar: ", "Invalid URL on lines: ") +
      message.split(": ")[1]
    );
  const errors = [
    ["Aynı türde iki rapor seçin.", "Select two reports of the same type"],
    ["Proje adı girin.", "Invalid name"],
    ["Tarih gelecekte olmalı.", "Invalid date or interval"],
    [
      "Parola kaydetmek yerine DELI_SECRET_* ortam değişkeni kullanın.",
      "Use a DELI_SECRET_* variable to save credentials",
    ],
    ["URL listesi boş.", "The URL list is empty."],
    ["Tek URL veya URL listesi seçin.", "Choose a URL or a URL list."],
    ["Geçersiz form.", "Invalid form."],
    ["Geçersiz test türü.", "Invalid test type."],
    ["Geçersiz hedef.", "Invalid target."],
    ["Önce çalışan testi durdurun.", "Stop the running test first."],
    ["Form en fazla 32 MB olabilir.", "The form cannot exceed 32 MB."],
    ["Her satırda ANAHTAR=değer kullanın.", "Use KEY=value on each line."],
    [
      "Doğrulama için Postman veya JMeter seçin.",
      "Select Postman or JMeter for a smoke test.",
    ],
    ["Portal isteği reddedildi.", "Portal request denied."],
    ["Dosya boş.", "The file is empty."],
    [
      "Geçerli bir HTTP veya HTTPS adresi girin.",
      "Invalid manual URL. Use an HTTP or HTTPS address.",
    ],
    ["Hedef URL boş bırakılamaz.", "Manual URL must not be empty"],
    ["Portala bağlanılamadı.", "Failed to fetch"],
  ];
  const pair = errors.find((values) => values.includes(message));
  return pair ? t(...pair) : message;
}
function setLanguage(lang) {
  root.lang = lang;
  document.title = "deli · " + t("Performans testi", "Performance test");
  for (const [el, tr] of translations) el.textContent = t(tr, el.dataset.en);
  for (const button of all(".languages button"))
    button.setAttribute("aria-pressed", button.lang === lang);
  $(".languages").setAttribute("aria-label", t("Dil", "Language"));
  $("#theme").title = t("Temayı değiştir", "Toggle theme");
  $("#theme").setAttribute("aria-label", $("#theme").title);
  $("#search").placeholder = t(
    "Hedef veya test türü ara",
    "Search target or test type",
  );
  $("#search").setAttribute("aria-label", t("Rapor ara", "Search reports"));
  $("#metric").setAttribute("aria-label", t("Grafik ölçümü", "Chart metric"));
  $("#chart").setAttribute(
    "aria-label",
    t("Zamana göre ölçümler", "Metrics over time"),
  );
  $("#error").textContent = translateError($("#error").dataset.message || "");
  connectionLabel();
  updateDefaults();
  translateStudio();
  renderHistory();
  update(state);
  draw();
}
for (const button of all(".languages button")) {
  button.onclick = () => {
    setLanguage(button.lang);
    localStorage.setItem("deli.lang", button.lang);
  };
}
initStudio();
setLanguage(localStorage.getItem("deli.lang") === "en" ? "en" : "tr");
poll();
