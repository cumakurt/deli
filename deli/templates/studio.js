"use strict";
// The portal calls these helpers after the DOM and the shared form state are ready.
let selectedTargets = null;
let targetStats = null;
function renderTargets() {
  const file = fields.targets.files[0];
  fields.url.disabled = fields.source.value !== "url" || Boolean(file);
  fields.url.required = !file;
  fields.url.hidden = Boolean(file);
  $("#clearTargets").hidden = !file;
  $("#targetHint").hidden = !file;
  const count = $("#targetCount");
  count.hidden = !file;
  if (!file) return;
  const stats = targetStats;
  const message = !stats
    ? t("Liste kontrol ediliyor…", "Checking list…")
    : stats.error
      ? translateError(stats.error)
      : t(
          `${format(stats.count)} URL · ${format(stats.hosts)} farklı sunucu adı`,
          `URLs · ${format(stats.count)} · Hosts · ${format(stats.hosts)}`,
        );
  count.textContent = message;
  count.classList.toggle("remove", Boolean(stats?.error));
  fields.targets.setCustomValidity(!stats || stats.error ? message : "");
}
async function checkTargets() {
  const file = fields.targets.files[0] || null;
  if (selectedTargets === file) {
    renderTargets();
    return;
  }
  selectedTargets = file;
  targetStats = null;
  fields.targets.setCustomValidity("");
  renderTargets();
  if (!file) return;
  let stats;
  try {
    stats = await request("targets", { targets: await file.text() });
  } catch (e) {
    stats = { error: e.message };
  }
  if (file !== selectedTargets) return;
  targetStats = stats;
  renderTargets();
}
function configureStudio() {
  checkTargets();
  const manual = fields.source.value === "url",
    auth = fields.auth.value;
  show($("#identity"), manual && ["basic", "oauth2"].includes(auth));
  show($("#secret"), manual && auth !== "none");
  show($("#keyHeader"), manual && auth === "api-key");
  show($("#oauth"), manual && auth === "oauth2");
  const load = fields.mode.value === "load",
    scenario = fields.scenario.value;
  show($("#basicLoad"), load && scenario !== "custom");
  show($("#stepLength"), load && ["step", "wave"].includes(scenario));
  show($("#stepSize"), load && scenario === "step");
  show($("#designer"), load && scenario === "custom");
  show($("#rate"), load);
  fields.rps.required = scenario === "rps" && !fields.loadFile.files.length;
  if (load && scenario === "custom") drawProfile();
}

function stages() {
  return fields.stages.value.split(",").map((s) => s.split(":").map(Number));
}
function drawProfile(ceiling) {
  const canvas = $("#profile"),
    ctx = canvas.getContext("2d");
  const rows = stages(),
    width = canvas.width / rows.length;
  ctx.clearRect(0, 0, 600, 220);
  const css = getComputedStyle(document.documentElement);
  ctx.fillStyle = css.getPropertyValue("--muted");
  ctx.font = "bold 23px Arial";
  ctx.textAlign = "center";
  if (
    rows.some(
      (r) =>
        r.length !== 2 || !(r[0] > 0) || !Number.isInteger(r[1]) || r[1] < 0,
    )
  ) {
    ctx.fillText(t("Örnek", "Example") + " · 5:1,10:5,5:1", 300, 110);
    return;
  }
  const top =
    ceiling || Math.max(10, ...rows.map((row) => Math.ceil(row[1] * 1.25)));
  canvas.dataset.top = top;
  rows.forEach(([seconds, n], i) => {
    const height = (150 * n) / top;
    ctx.fillStyle = css.getPropertyValue("--green");
    ctx.fillRect(
      i * width + 3,
      180 - height,
      Math.max(1, width - 6),
      height + 2,
    );
    ctx.fillStyle = css.getPropertyValue("--text");
    ctx.fillText(n, (i + 0.5) * width, 170 - height, width - 1);
    ctx.fillText(seconds + " s", (i + 0.5) * width, 211, width - 1);
  });
}

function initDesigner() {
  const canvas = $("#profile");
  fields.stages.oninput = () => drawProfile();
  $("#addStage").onclick = () => {
    fields.stages.value += ",5:1";
    drawProfile();
  };
  $("#removeStage").onclick = () => {
    fields.stages.value =
      fields.stages.value.split(",").slice(0, -1).join(",") || "5:1";
    drawProfile();
  };
  let drag = null;
  function move(e) {
    if (drag === null) return;
    const rows = stages(),
      height = 180 - (e.offsetY * 220) / canvas.clientHeight,
      top = Number(canvas.dataset.top);
    rows[drag][1] = Math.max(
      0,
      Math.min(top, Math.round((height * top) / 150)),
    );
    fields.stages.value = rows.map((r) => r.join(":")).join(",");
    drawProfile(top);
  }
  canvas.onpointerdown = (e) => {
    if (busy() || !canvas.dataset.top) return;
    canvas.setPointerCapture(e.pointerId);
    drag = Math.min(
      stages().length - 1,
      Math.floor((e.offsetX * stages().length) / canvas.clientWidth),
    );
    move(e);
  };
  canvas.onpointermove = move;
  canvas.onlostpointercapture = () => {
    drag = null;
    drawProfile();
  };
}
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function safe(action) {
  return async (e) => {
    e?.preventDefault();
    error("");
    try {
      await action(e);
    } catch (err) {
      error(err.message);
    }
  };
}
function button(text, action, cls = "") {
  const el = element("button", text, cls);
  el.type = "button";
  el.onclick = safe(action);
  return el;
}
const dateText = (seconds) => new Date(seconds * 1000).toLocaleString(locale());
function deleteButton(action, data, description) {
  const label =
    action === "cancel" ? t("Kaldır", "Remove") : t("Sil", "Delete");
  const trigger = button(
    label,
    () => {
      const group = element("div", null, "delete-actions");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", description);
      const cancel = button(t("Vazgeç", "Cancel"), () => {
        group.replaceWith(trigger);
        trigger.focus();
      });
      const remove = button(
        t("Kalıcı olarak sil", "Delete permanently"),
        async () => {
          cancel.disabled = remove.disabled = true;
          try {
            update(await request(action, data));
          } finally {
            cancel.disabled = remove.disabled = false;
          }
        },
        "delete-confirm",
      );
      group.onkeydown = (event) => {
        if (event.key === "Escape") cancel.click();
      };
      group.append(element("span", description), cancel, remove);
      trigger.replaceWith(group);
      cancel.focus();
    },
    "remove",
  );
  return trigger;
}

function rowActions(row, cell) {
  cell.append(
    button(t("Analiz", "Analyze"), async () => {
      const summary = await request("summary", { id: row.id });
      const findings = summary.findings || [];
      const details = element("div");
      details.append(element("h3", row.name));
      for (const item of findings)
        details.append(element("p", item[root.lang]));
      for (const [name, n] of Object.entries(summary.top_errors || {}))
        details.append(element("p", name + " × " + n));
      for (const [name, n] of Object.entries(summary.status_codes || {}))
        details.append(element("p", "HTTP " + name + " × " + n));
      if (!findings.length)
        details.append(
          element("p", t("Önceki sürüm raporu", "Earlier report version")),
        );
      $("#insights").replaceChildren(details);
      $("#findings").showModal();
    }),
    deleteButton(
      "delete",
      { id: row.id },
      t(
        "Bu testin tüm raporları silinecek.",
        "All reports for this run will be deleted.",
      ),
    ),
  );
}
function setOptions(select, items, fallback = 0) {
  const current = select.value;
  select.replaceChildren(...items.map(([label, id]) => new Option(label, id)));
  if (items.some((item) => item[1] === current)) select.value = current;
  else select.selectedIndex = fallback;
}
function renderComparison(full) {
  $("#comparison").hidden = !full || state.history.length < 2;
  if ($("#comparison").hidden) return;
  const options = state.history.map((row) => [
    dateText(row.time) +
      " · " +
      (row.project || row.name) +
      " · " +
      t(...labels[row.mode]),
    row.id,
  ]);
  setOptions($("#before"), options, 1);
  setOptions($("#after"), options);
  $("#diff").replaceChildren();
}
function displayMetric(key) {
  const captions = {
    total_requests: ["Toplam istek", "Total requests"],
    failed_requests: ["Hatalı istek", "Failed requests"],
    tps: ["İstek / sn", "Requests / s"],
    error_rate_pct: ["Hata oranı (%)", "Error rate (%)"],
    p50_ms: ["P50 (ms)", "P50 (ms)"],
    p95_ms: ["P95 (ms)", "P95 (ms)"],
    p99_ms: ["P99 (ms)", "P99 (ms)"],
    timeouts: ["Zaman aşımı", "Timeouts"],
    apdex: ["Apdex", "Apdex"],
    duration_seconds: ["Süre (sn)", "Duration (s)"],
    peak_tps: ["En yüksek TPS", "Peak TPS"],
    max_sustainable_load_users: [
      "Sürdürülebilir kullanıcı",
      "Sustainable users",
    ],
    breaking_point_users: ["Kırılma noktası", "Breaking point"],
    recovery_ms: ["Toparlanma (ms)", "Recovery (ms)"],
  };
  return captions[key] ? t(...captions[key]) : key;
}
function printDiff(result) {
  const head = [
    t("Ölçüm", "Metric"),
    t("Önce", "Before"),
    t("Sonra", "After"),
    t("Fark", "Change"),
  ];
  const table = element("div", null, "diffGrid");
  head.forEach((key) => table.append(element("strong", key)));
  for (const [key, { before, after, percent, delta }] of Object.entries(
    result,
  )) {
    const value = percent === null ? delta : percent;
    const good = [
      "tps",
      "peak_tps",
      "apdex",
      "max_sustainable_load_users",
    ].includes(key)
      ? delta > 0
      : delta < 0;
    const neutral =
      ["total_requests", "duration_seconds", "breaking_point_users"].includes(
        key,
      ) || !delta;
    table.append(
      element("span", displayMetric(key)),
      element("span", format(before)),
      element("span", format(after)),
      element(
        "strong",
        (value > 0 ? "+" : "") + format(value) + (percent === null ? "" : "%"),
        neutral ? "" : good ? "gain" : "remove",
      ),
    );
  }
  $("#diff").replaceChildren(table);
}
async function restoreProject(name) {
  if (busy()) return;
  const data = await request("project", { name });
  form.reset();
  $("#projectName").value = name;
  for (const field of Array.from(fields)) {
    if (!field.name) continue;
    const key = field.name === "loadFile" ? "config" : field.name;
    if (!(key in data)) continue;
    if (field.type === "file") {
      if (key === "config" && data.mode !== "load") continue;
      const files = new DataTransfer();
      const filename = {
        collection: data.filename || "plan.json",
        jmeter: data.filename || "plan.jmx",
        environment: "environment.json",
        config: "load.yaml",
        dataset: "data.csv",
        targets: data.targetFilename || "targets.txt",
      }[key];
      files.items.add(new File([data[key]], filename));
      field.files = files.files;
    } else if (field.type === "checkbox") field.checked = Boolean(data[key]);
    else if (field.type === "radio") field.checked = field.value === data[key];
    else field.value = data[key];
  }
  if (data.mode === "stress") {
    $("#preset").value = "yaml";
    try {
      const config = JSON.parse(data.config);
      if (
        config.scenario &&
        Object.keys(config).every(
          (key) =>
            key === "scenario" ||
            all("#stressFields input").some(
              (input) => input.dataset.key === key,
            ),
        )
      ) {
        $("#preset").value = config.scenario;
        for (const el of all("#stressFields input"))
          if (el.dataset.key in config) el.value = config[el.dataset.key];
      }
    } catch {
      /* User-authored YAML stays editable as text. */
    }
  }
  for (const el of all("[data-channel]"))
    el.checked = (data.notify || "").split(",").includes(el.dataset.channel);
  $("#editor").open = Boolean(
    data.body ||
      data.header ||
      data.query ||
      (data.auth && data.auth !== "none"),
  );
  $("#checks").open = Boolean(
    data.dataset ||
      data["expect-json"] ||
      data["expect-status"] ||
      data["expect-text"],
  );
  $("#notice").textContent = "";
  configure();
  location.hash = "test";
}
let workspaceKey = "";
function renderStudio() {
  $("#save").disabled = busy();
  const point = state.points.at(-1);
  $("#readings").hidden = !point;
  if (point) {
    const codes = Object.entries(point.codes || {}).map(
      ([code, n]) => code + " × " + format(n),
    );
    const values = [
      "P50 · " + format(point.p50) + " ms",
      "P99 · " + format(point.p99) + " ms",
      t("Aktif", "Active") + " · " + point.users,
      t("Hata", "Failed") + " · " + point.failed,
      ...codes,
    ];
    $("#readings").replaceChildren(...values.map((v) => element("span", v)));
  }
  const key = JSON.stringify([
    state.projects,
    state.jobs,
    root.lang,
    busy(),
    state.integrations,
  ]);
  if (workspaceKey === key) return;
  workspaceKey = key;
  for (const el of all("[data-channel]"))
    el.disabled = !state.integrations?.[el.dataset.channel];
  const projects = state.projects || [],
    jobs = state.jobs || [];
  setOptions(
    $("#jobProject"),
    projects.map((p) => [p.name, p.name]),
  );
  $("#schedule button").disabled = !projects.length;
  const saved = $("#saved");
  saved.replaceChildren();
  if (!projects.length)
    saved.append(
      element(
        "p",
        t(
          "Test ayarlarında bir ad girip Kaydet'e basın.",
          "Enter a name in the test editor and choose Save.",
        ),
      ),
    );
  for (const project of projects) {
    const name = project.name,
      row = element("div", null, "item");
    const edit = button(t("Düzenle", "Edit"), () => restoreProject(name));
    const run = button(t("Çalıştır", "Run"), async () => {
      if (
        !confirm(name + " · " + t("Test başlatılsın mı?", "Start this test?"))
      )
        return;
      update(await request("run", { name }));
      location.hash = "test";
    });
    edit.disabled = run.disabled = busy();
    row.append(
      element("strong", name),
      edit,
      run,
      button("JSON", async () => {
        const data = await request("project", { name });
        const link = element("a");
        link.href = URL.createObjectURL(
          new Blob([JSON.stringify(data, null, 2)], {
            type: "application/json",
          }),
        );
        link.download = "project.json";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      }),
      deleteButton(
        "remove-project",
        { name },
        t(
          "Proje ve planları silinecek.",
          "This project and its schedules will be deleted.",
        ),
      ),
    );
    saved.append(row);
  }
  $("#jobs").replaceChildren();
  if (!jobs.length)
    $("#jobs").append(
      element("p", t("Planlanmış test yok.", "No scheduled tests.")),
    );
  for (const job of jobs) {
    const row = element("div", null, "item");
    const status =
      job.status === "pending"
        ? t("Bekliyor", "Pending")
        : t(...states[job.status]);
    const repeat = job.period ? " · " + job.period / 3600 + " h" : "";
    row.append(
      element("strong", job.project),
      element("span", dateText(job.due) + repeat + " · " + status),
      deleteButton(
        "cancel",
        { id: job.id },
        t("Bu plan silinecek.", "This schedule will be deleted."),
      ),
    );
    $("#jobs").append(row);
  }
}
function translateStudio() {
  renderTargets();
  $("#projectName").placeholder = t("Proje adı", "Project name");
  $("#projectName").setAttribute("aria-label", $("#projectName").placeholder);
  $("#closeFindings").setAttribute("aria-label", t("Kapat", "Close"));
  drawProfile();
}
function initStudio() {
  initDesigner();
  $("#clearTargets").onclick = () => {
    fields.targets.value = "";
    configure();
    fields.url.focus();
  };
  $("#save").onclick = safe(async () => {
    if (!form.reportValidity()) return;
    const name = $("#projectName").value.trim();
    if (!name) {
      $("#projectName").focus();
      throw new Error("Invalid name");
    }
    const data = await collectForm();
    if (data["auth-secret"])
      throw new Error("Use a DELI_SECRET_* variable to save credentials");
    const overwrite = state.projects?.some((p) => p.name === name);
    const warning = t(
      "Form ve yüklenen dosyalar yerel diske kaydedilir. Gizli bilgi eklemeyin.",
      "The form and uploads are saved locally. Do not include secrets.",
    );
    if (
      !confirm(
        name +
          "\n" +
          warning +
          (overwrite
            ? "\n" +
              t(
                "Üzerine yazılıp bekleyen planlar kaldırılsın mı?",
                "Overwrite and clear pending schedules?",
              )
            : ""),
      )
    )
      return;
    update(await request("save", { name, form: data, overwrite }));
    $("#notice").textContent = t("Kaydedildi", "Saved") + " · " + name;
  });
  $("#schedule").onsubmit = safe(async () => {
    const name = $("#jobProject").value,
      due = new Date($("#when").value).getTime() / 1000,
      period = Number($("#period").value);
    if (
      !confirm(
        name +
          " · " +
          dateText(due) +
          " · " +
          $("#period").selectedOptions[0].textContent,
      )
    )
      return;
    update(await request("schedule", { name, due, period }));
  });
  $("#compare").onclick = safe(async () => {
    const before = $("#before").value,
      after = $("#after").value;
    if (before === after)
      throw new Error(
        t("İki farklı test seçin.", "Choose two different tests."),
      );
    printDiff(await request("compare", { before, after }));
  });
  for (const el of all("#comparison select"))
    el.onchange = () => $("#diff").replaceChildren();
  $("#closeFindings").onclick = () => $("#findings").close();
}
