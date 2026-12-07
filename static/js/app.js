const state = {
  examples: [],
  currentExample: null,
  varSigns: null,
  proposed: null,
  model: null,
  result: null,
  dual: null,
  sensitivity: null,
  postoptimal: null,
  compare: null,
  mode: "text",
  hints: [],
  theme: "light",
  palette: "teal",
  parseToken: 0,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function pretty(value) {
  const text = String(value);
  return text.replace(/(\d+)$/, "<sub>$1</sub>");
}

function hintHtml(hints) {
  return (hints || []).map((hint) => `<div class="lp-line hint-line">${escapeHtml(hint)}</div>`).join("");
}

function objectiveLabel(sense) {
  return sense === "min" ? "minimum of z" : "maximum of z";
}

async function api(path, body) {
  if (window.LP_API && window.LP_API.request) {
    return window.LP_API.request(path, body);
  }
  const options = body === undefined
    ? {}
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  let data;
  try {
    data = await response.json();
  } catch (error) {
    throw new Error("The server returned an unreadable answer.");
  }
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || `Request failed (${response.status}).`);
  }
  return data;
}

function toast(message, kind = "", duration = 4200) {
  const node = document.createElement("div");
  node.className = `toast ${kind}`.trim();
  node.textContent = message;
  $("#toasts").appendChild(node);
  if (duration > 0) setTimeout(() => node.remove(), duration);
  return node;
}

const UI_STRINGS = {
  en: {
    export_preparing: "Preparing the {format} export…",
    export_done: "{format} report downloaded.",
    export_installing_pdf: "Installing the PDF engine (ReportLab)… first use only.",
    export_installing_docx: "Installing the DOCX engine (python-docx)… first use only.",
    export_loading_fonts: "Loading the DejaVu fonts for the report…",
    export_loading_runtime: "Preparing the in-browser solver…",
    export_print_fallback: "Choose 'Save as PDF' in the print dialog.",
    export_graph_needs_two: "The graph needs exactly 2 variables",
    export_solve_first: "Solve a model first",
    export_raster_failed: "The browser could not rasterise the SVG graph.",
  },
  fr: {
    export_preparing: "Préparation de l'export {format}…",
    export_done: "Rapport {format} téléchargé.",
    export_installing_pdf: "Installation du moteur PDF (ReportLab)… uniquement au premier usage.",
    export_installing_docx: "Installation du moteur DOCX (python-docx)… uniquement au premier usage.",
    export_loading_fonts: "Chargement des polices DejaVu du rapport…",
    export_loading_runtime: "Préparation du solveur dans le navigateur…",
    export_print_fallback: "Choisissez « Enregistrer au format PDF » dans la boîte d'impression.",
    export_graph_needs_two: "The graph needs exactly 2 variables",
    export_solve_first: "Solve a model first",
    export_raster_failed: "Le navigateur n'a pas pu convertir le graphe SVG.",
  },
};

function interfaceLanguage() {
  const tag = (document.documentElement && document.documentElement.lang)
    || (typeof navigator !== "undefined" && navigator.language) || "en";
  return String(tag).toLowerCase().startsWith("fr") ? "fr" : "en";
}

function t(key, values = {}) {
  const language = interfaceLanguage();
  const table = UI_STRINGS[language] || UI_STRINGS.en;
  let text = table[key] || UI_STRINGS.en[key] || key;
  Object.keys(values).forEach((name) => {
    text = text.split(`{${name}}`).join(String(values[name]));
  });
  return text;
}

let exportProgress = null;
let exportInFlight = false;

function showExportProgress(message) {
  if (!message) return;
  if (!exportProgress || !exportProgress.isConnected) {
    exportProgress = toast(message, "progress", 0);
  } else {
    exportProgress.textContent = message;
  }
}

function hideExportProgress() {
  if (exportProgress) {
    exportProgress.remove();
    exportProgress = null;
  }
}

function runtimeProgressText(detail) {
  if (!detail) return "";
  if (detail.stage === "installing") {
    return String(detail.package || "").toLowerCase().includes("docx")
      ? t("export_installing_docx") : t("export_installing_pdf");
  }
  if (detail.stage === "fonts") return t("export_loading_fonts");
  if (detail.stage === "loading") return t("export_loading_runtime");
  return "";
}

function requireResult() {
  if (!state.result) {
    toast("Solve a model first", "error");
    return false;
  }
  return true;
}

function formatDecimal(value, digits = 6) {
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value ?? "—");
  const text = number.toFixed(digits);
  const trimmed = text.includes(".") ? text.replace(/0+$/, "").replace(/\.$/, "") : text;
  return trimmed === "-0" ? "0" : trimmed;
}

function setTheme(theme) {
  state.theme = theme;
  document.documentElement.dataset.theme = theme;
  const toggle = $("#theme-toggle");
  toggle.setAttribute("aria-pressed", String(theme === "dark"));
  toggle.textContent = theme === "dark" ? "☀" : "◐";
  syncThemeColour();
  localStorage.setItem("lp-theme", theme);
}

function syncThemeColour() {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent-strong").trim();
  const background = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  meta.setAttribute("content", state.theme === "dark" ? background : accent);
}

function initTheme() {
  const saved = localStorage.getItem("lp-theme");
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  setTheme(saved || (prefersDark ? "dark" : "light"));
}

const PALETTES = ["teal", "indigo", "amber", "rose", "graphite"];

function setPalette(palette, persist = true) {
  state.palette = PALETTES.includes(palette) ? palette : "teal";
  document.documentElement.dataset.palette = state.palette;
  $$(".palette-option").forEach((option) => {
    option.setAttribute("aria-checked", String(option.dataset.palette === state.palette));
  });
  syncThemeColour();
  if (persist) localStorage.setItem("lp-palette", state.palette);
}

function initPalette() {
  setPalette(localStorage.getItem("lp-palette") || "teal", false);
  const button = $("#palette-button");
  const menu = $("#palette-menu");
  const close = () => {
    menu.classList.remove("is-open");
    button.setAttribute("aria-expanded", "false");
  };
  button.addEventListener("click", () => {
    const open = menu.classList.toggle("is-open");
    button.setAttribute("aria-expanded", String(open));
    if (open) menu.querySelector(".palette-option").focus();
  });
  $$(".palette-option").forEach((option) => option.addEventListener("click", () => {
    setPalette(option.dataset.palette);
    close();
    button.focus();
  }));
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".palette-wrap")) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
}

function pulseStep(number) {
  const step = $(`.step[data-step="${number}"]`);
  step.classList.remove("is-pulsing");
  void step.offsetWidth;
  step.classList.add("is-pulsing");
}

function goToStep(number) {
  $$(".step").forEach((button) => {
    const active = Number(button.dataset.step) === number;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  $$(".step-panel").forEach((panel) => panel.classList.toggle("is-active", Number(panel.dataset.panel) === number));
  localStorage.setItem("lp-step", String(number));
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function selectResultTab(name) {
  $$(".result-tab").forEach((button) => {
    const active = button.dataset.tab === name;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", String(active));
  });
  $$(".result-panel").forEach((panel) => panel.classList.toggle("is-active", panel.id === `panel-${name}`));
}

function updateLineNumbers() {
  const count = $("#lp-text").value.split("\n").length;
  $("#line-numbers").textContent = Array.from({ length: count }, (_, index) => index + 1).join("\n");
}

function showParseError(message) {
  const box = $("#parse-error");
  const textarea = $("#lp-text");
  box.textContent = message;
  box.hidden = false;
  textarea.setAttribute("aria-invalid", "true");
  $("#parse-status").textContent = "Needs a fix";
  $("#parse-status").className = "pill bad";
  const match = message.match(/Line (\d+)/i);
  $$("#line-numbers > *").forEach((node) => node.classList.remove("error-line"));
  $("#line-numbers").textContent = Array.from(
    { length: $("#lp-text").value.split("\n").length },
    (_, index) => index + 1,
  ).join("\n");
  if (match) {
    const target = Number(match[1]);
    const lines = $("#line-numbers").textContent.split("\n");
    lines[target - 1] = `<span class="error-line">${target}</span>`;
    $("#line-numbers").innerHTML = lines.join("\n");
  }
}

function clearParseError() {
  $("#parse-error").hidden = true;
  $("#lp-text").removeAttribute("aria-invalid");
}

function renderUnderstood() {
  const model = state.model;
  if (!model) return;
  const objective = `${model.sense === "max" ? "Maximise" : "Minimise"} z = ` +
    model.c.map((coefficient, index) => `${coefficient}${escapeHtml(model.var_names[index])}`).join(" + ");
  const rows = model.constraints.map((row) => `<div class="lp-line">${escapeHtml(row.text)}</div>`).join("");
  $("#understood").innerHTML = `
    <div class="lp-line"><strong>${escapeHtml(objective)}</strong></div>
    ${rows}
    <div class="lp-line muted">${model.var_names.map((name) => pretty(name)).join(", ")} ≥ 0</div>
    ${hintHtml(state.hints)}
  `;
  $("#parse-status").textContent = `${model.var_names.length} variable${model.var_names.length === 1 ? "" : "s"} · ${model.constraints.length} constraint${model.constraints.length === 1 ? "" : "s"}`;
  $("#parse-status").className = "pill";
  clearParseError();
}

async function parseModel(showErrors = false) {
  const text = $("#lp-text").value.trim();
  if (!text) {
    state.model = null;
    state.hints = [];
    $("#understood").className = "understood empty-state";
    $("#understood").textContent = "Start typing a model. The parsed problem appears here instantly.";
    $("#parse-status").textContent = "Waiting for input";
    $("#parse-status").className = "pill warn";
    return false;
  }
  const token = ++state.parseToken;
  try {
    const data = await api("/api/parse", { text });
    if (token !== state.parseToken) return false;
    state.model = data.model;
    state.hints = data.hints || [];
      $("#understood").className = "understood";
      renderUnderstood();
      if (state.mode === "form") renderForm(data.model);
      updateGraphExportState();
      saveSession();
      return true;
  } catch (error) {
    if (token !== state.parseToken) return false;
    if (showErrors) showParseError(error.message);
    return false;
  }
}

function debounce(callback, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...args), delay);
  };
}

function renderForm(model) {
  const names = model.var_names;
  $("#vars-grid").style.setProperty("--cols", 2);
  $("#vars-grid").innerHTML = names.map((name, index) => `
    <div class="form-line">
      <span class="mini-label">x${index + 1}</span>
      <input class="mini-input" data-var-name="${index}" value="${escapeHtml(name)}" aria-label="Variable ${index + 1} name">
      <input class="mini-input" data-obj="${index}" value="${escapeHtml(model.c[index])}" aria-label="Objective coefficient ${index + 1}">
      <span></span>
    </div>
  `).join("");
  $("#constraints-grid").style.setProperty("--cols", Math.max(names.length + 2, 3));
  $("#constraints-grid").innerHTML = model.constraints.map((row, index) => `
    <div class="form-line" data-constraint="${index}">
      <span class="mini-label">Row ${index + 1}</span>
      ${row.coeffs.map((coefficient, variable) => `<input class="mini-input" data-coeff="${index}-${variable}" value="${escapeHtml(coefficient)}" aria-label="Row ${index + 1} coefficient ${variable + 1}">`).join("")}
      <select class="mini-input" data-op="${index}" aria-label="Row ${index + 1} operator">
        ${["<=", ">=", "="].map((op) => `<option ${op === row.op ? "selected" : ""}>${op}</option>`).join("")}
      </select>
      <input class="mini-input" data-rhs="${index}" value="${escapeHtml(row.rhs)}" aria-label="Row ${index + 1} right hand side">
      <button class="icon-tiny" data-remove-constraint="${index}" type="button" aria-label="Remove row ${index + 1}">✕</button>
    </div>
  `).join("");
  $("#form-sense").value = model.sense;
  $$("[data-remove-constraint]").forEach((button) => button.addEventListener("click", () => {
    const index = Number(button.dataset.removeConstraint);
    const rows = $$("#constraints-grid .form-line");
    if (rows.length > 1) rows[index].remove();
    renumberFormRows();
  }));
}

function renumberFormRows() {
  $$("#constraints-grid .form-line").forEach((row, index) => {
    $(".mini-label", row).textContent = `Row ${index + 1}`;
  });
}

function formToPayload() {
  const names = $$("[data-var-name]").map((input) => input.value.trim() || `x${Number(input.dataset.varName) + 1}`);
  const c = $$("[data-obj]").map((input) => input.value.trim() || "0");
  const rows = $$("#constraints-grid .form-line");
  const A = rows.map((row, index) => names.map((_, variable) => $(`[data-coeff="${index}-${variable}"]`, row)?.value || "0"));
  const ops = rows.map((row, index) => $(`[data-op="${index}"]`, row)?.value || "<=");
  const b = rows.map((row, index) => $(`[data-rhs="${index}"]`, row)?.value || "0");
  return { sense: $("#form-sense").value, c, A, ops, b, names };
}

function setMode(mode) {
  state.mode = mode;
  $$(".segment").forEach((button) => {
    const active = button.dataset.mode === mode;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", String(active));
  });
  $("#mode-text").hidden = mode !== "text";
  $("#mode-form").hidden = mode !== "form";
  if (mode === "form") {
    if (state.model) renderForm(state.model);
    else parseModel(false).then((ok) => { if (ok) renderForm(state.model); });
  }
}

function normaliseExamples(payload) {
  let source = payload;
  if (payload && !Array.isArray(payload)) {
    source = payload.examples || payload.items;
  }
  if (!Array.isArray(source) && source && typeof source === "object") {
    source = Object.entries(source).map(([id, item]) => ({ id, key: id, ...item }));
  }
  if (!Array.isArray(source)) return [];
  return source.map((item, index) => ({
    id: item.id || item.key || String(index),
    title: item.title || item.name || `Example ${index + 1}`,
    description: item.description || "",
    text: item.text || "",
    ...(item.var_signs ? { var_signs: item.var_signs } : {}),
    ...(item.proposed ? { proposed: item.proposed } : {}),
  }));
}

function applyExample(example) {
  state.currentExample = example.id;
  state.varSigns = example.var_signs || null;
  state.proposed = example.proposed || null;
  $("#lp-text").value = example.text || "";
  $("#problem-notes").value = example.description || "";
  updateLineNumbers();
}

async function loadExamples() {
  try {
    const data = await api("/api/examples");
    state.examples = normaliseExamples(data);
    renderExamples();
  } catch (error) {
    $("#examples-grid").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  }
}

function renderExamples() {
  $("#examples-grid").innerHTML = state.examples.map((example) => `
    <button class="example-card" data-example="${escapeHtml(example.id)}" type="button">
      <strong>${escapeHtml(example.title)}</strong>
      <span>${escapeHtml(example.description)}</span>
    </button>
  `).join("");
  $$("[data-example]").forEach((button) => button.addEventListener("click", () => loadExample(button.dataset.example)));
}

async function loadExample(id) {
  const example = state.examples.find((item) => item.id === id);
  if (!example) return;
  applyExample(example);
  await parseModel(true);
  goToStep(2);
  toast(`Loaded ${example.title}.`, "success");
  saveSession();
}

function saveSession() {
  try {
    localStorage.setItem("lp-session", JSON.stringify({
      text: $("#lp-text").value,
      notes: $("#problem-notes").value,
      result: state.result,
      dual: state.dual,
      sensitivity: state.sensitivity,
      postoptimal: state.postoptimal,
      currentExample: state.currentExample,
      varSigns: state.varSigns,
      proposed: state.proposed,
    }));
  } catch (error) {
    localStorage.removeItem("lp-session");
  }
}

function restoreSession() {
  let session;
  try {
    session = JSON.parse(localStorage.getItem("lp-session") || "null");
  } catch (error) {
    return;
  }
  if (!session) return;
  $("#lp-text").value = session.text || "";
  $("#problem-notes").value = session.notes || "";
  state.currentExample = session.currentExample || null;
  state.varSigns = session.varSigns || null;
  state.proposed = session.proposed || null;
  state.result = session.result || null;
  state.dual = session.dual || null;
  state.sensitivity = session.sensitivity || null;
  state.postoptimal = session.postoptimal || null;
  updateLineNumbers();
  parseModel(false);
  if (state.result) renderAllViews();
}

async function solveModel() {
  let modelReady = false;
  if (state.mode === "text") {
    modelReady = await parseModel(true);
  } else {
    try {
      const data = await api("/api/parse", formToPayload());
      state.model = data.model;
      state.hints = [];
      renderUnderstood();
      modelReady = true;
    } catch (error) {
      showParseError(error.message);
    }
  }
  if (!modelReady) return;

  $("#solve-skeleton").hidden = false;
  $("#result-empty").hidden = true;
  $("#result-content").hidden = true;
  goToStep(3);
  const payload = state.mode === "text" ? { text: $("#lp-text").value } : formToPayload();
  if (state.varSigns) payload.var_signs = state.varSigns;
  try {
    const result = await api("/api/solve", payload);
    state.result = result;
    state.hints = result.hints || [];
    const dualRequest = api("/api/dual", payload).catch(() => null);
    const sensitivityRequest = api("/api/sensitivity", payload).catch(() => null);
    const postoptimalRequest = api("/api/postoptimal", payload).catch(() => null);
    const [dual, sensitivity, postoptimal] = await Promise.all([
      dualRequest, sensitivityRequest, postoptimalRequest,
    ]);
    state.dual = dual;
    state.sensitivity = sensitivity;
    state.postoptimal = postoptimal;
    renderAllViews();
    pulseStep(3);
    toast(result.status === "optimal" ? "Optimal solution found." : `Status: ${result.status}.`, "success");
  } catch (error) {
    $("#result-empty").hidden = false;
    $("#result-empty").textContent = error.message;
    toast(error.message, "error");
  } finally {
    $("#solve-skeleton").hidden = true;
    saveSession();
  }
}

function renderAllViews() {
  $("#result-empty").hidden = true;
  $("#result-content").hidden = false;
  if (typeof renderSolution === "function") renderSolution(state.result);
  if (typeof renderSimplex === "function") renderSimplex(state.result);
  if (typeof renderGraph === "function") renderGraph(state.result);
  if (typeof renderDual === "function") renderDual(state.dual);
  if (typeof renderSensitivity === "function") renderSensitivity(state.sensitivity);
  if (typeof renderPostoptimal === "function") renderPostoptimal(state.postoptimal);
  if (typeof renderInterpret === "function") renderInterpret();
  updateGraphExportState();
}

function clearAll() {
  $("#lp-text").value = "";
  $("#problem-notes").value = "";
  state.model = null;
  state.hints = [];
  state.result = null;
  state.dual = null;
  state.sensitivity = null;
  state.postoptimal = null;
  state.compare = null;
  state.currentExample = null;
  state.varSigns = null;
  state.proposed = null;
  updateLineNumbers();
  parseModel(false);
  $("#result-content").hidden = true;
  $("#result-empty").hidden = false;
  $("#result-empty").textContent = "Solve a model to see the results here.";
  $("#understood").className = "understood empty-state";
  $("#understood").textContent = "Start typing a model. The parsed problem appears here instantly.";
  localStorage.removeItem("lp-session");
  updateGraphExportState();
  goToStep(1);
}

function bindCoreEvents() {
  $("#theme-toggle").addEventListener("click", () => setTheme(state.theme === "dark" ? "light" : "dark"));
  $$(".step").forEach((button) => button.addEventListener("click", () => goToStep(Number(button.dataset.step))));
  $$(".segment").forEach((button) => button.addEventListener("click", () => setMode(button.dataset.mode)));
  $$(".result-tab").forEach((button) => button.addEventListener("click", () => selectResultTab(button.dataset.tab)));
  $("#lp-text").addEventListener("input", debounce(() => { updateLineNumbers(); parseModel(false); }, 350));
  $("#solve-button").addEventListener("click", solveModel);
  $("#clear-button").addEventListener("click", clearAll);
  $("#examples-refresh").addEventListener("click", loadExamples);
  $("#examples-menu").addEventListener("click", () => { goToStep(1); $("#examples-grid").scrollIntoView({ behavior: "smooth" }); });
  $("#help-button").addEventListener("click", () => toast("Syntax: one objective like 'Max z = 3x1 + 2x2', then one constraint per line with <=, >= or =."));
  $("#load-example-button").addEventListener("click", () => { goToStep(1); $("#examples-grid").scrollIntoView({ behavior: "smooth" }); });
  $("#add-var").addEventListener("click", () => {
    const count = $$("[data-var-name]").length + 1;
    $("#vars-grid").insertAdjacentHTML("beforeend", `
      <div class="form-line">
        <span class="mini-label">x${count}</span>
        <input class="mini-input" data-var-name="${count - 1}" value="x${count}" aria-label="Variable ${count} name">
        <input class="mini-input" data-obj="${count - 1}" value="0" aria-label="Objective coefficient ${count}">
        <span></span>
      </div>
    `);
    $$("#constraints-grid .form-line").forEach((row, index) => {
      const input = document.createElement("input");
      input.className = "mini-input";
      input.dataset.coeff = `${index}-${count - 1}`;
      input.value = "0";
      input.setAttribute("aria-label", `Row ${index + 1} coefficient ${count}`);
      row.insertBefore(input, row.querySelector("[data-op]"));
    });
  });
  $("#add-constraint").addEventListener("click", () => {
    const variableCount = $$("[data-var-name]").length;
    const index = $$("#constraints-grid .form-line").length;
    $("#constraints-grid").insertAdjacentHTML("beforeend", `
      <div class="form-line">
        <span class="mini-label">Row ${index + 1}</span>
        ${Array.from({ length: variableCount }, (_, variable) => `<input class="mini-input" data-coeff="${index}-${variable}" value="0" aria-label="Row ${index + 1} coefficient ${variable + 1}">`).join("")}
        <select class="mini-input" data-op="${index}" aria-label="Row ${index + 1} operator">
          <option>&lt;=</option><option>&gt;=</option><option>=</option>
        </select>
        <input class="mini-input" data-rhs="${index}" value="0" aria-label="Row ${index + 1} right hand side">
        <button class="icon-tiny" data-remove-constraint="${index}" type="button" aria-label="Remove row ${index + 1}">✕</button>
      </div>
    `);
    $(`[data-remove-constraint="${index}"]`).addEventListener("click", (event) => {
      event.currentTarget.closest(".form-line").remove();
      renumberFormRows();
    });
  });
  $("#problem-notes").addEventListener("input", saveSession);
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initPalette();
  bindCoreEvents();
  loadExamples();
  const savedStep = Number(localStorage.getItem("lp-step") || 1);
  goToStep(savedStep >= 1 && savedStep <= 4 ? savedStep : 1);
  restoreSession();
});

function statusLabel(status) {
  return {
    optimal: "Optimal",
    infeasible: "Infeasible",
    unbounded: "Unbounded",
  }[status] || status;
}

function renderSolution(result) {
  if (!result) return;
  const names = state.model ? state.model.var_names : (result.x || []).map((_, index) => `x${index + 1}`);
  const variables = result.x ? result.x.map((value, index) => `
    <tr><td>${pretty(names[index] || `x${index + 1}`)}</td><td>${escapeHtml(value)}</td><td>${formatDecimal(result.x_float[index])}</td></tr>
  `).join("") : "";
  const flags = [
    result.degenerate ? '<span class="pill warn">Degenerate</span>' : "",
    result.multiple_optima ? '<span class="pill warn">Alternative optima</span>' : "",
    result.status === "optimal" ? '<span class="pill">Exact arithmetic</span>' : "",
  ].join("");
  const notes = (result.notes || []).map((note) => `<li>${escapeHtml(note)}</li>`).join("");
  $("#panel-solution").innerHTML = `
    <div class="card-head row">
      <span class="status-badge status-${escapeHtml(result.status)}">${escapeHtml(statusLabel(result.status))}</span>
      <span class="muted">${result.iterations} iteration${result.iterations === 1 ? "" : "s"}</span>
    </div>
    ${result.z === null ? `<div class="empty-state">${escapeHtml((result.notes || []).join(" ") || "No objective value for this status.")}</div>` : `
      <div class="z-hero"><span class="value">${escapeHtml(result.z)}</span><span class="label">= ${objectiveLabel(state.model ? state.model.sense : "max")} (exact)</span></div>
      <table class="data-table"><thead><tr><th>Variable</th><th>Exact value</th><th>Decimal</th></tr></thead><tbody>${variables}</tbody></table>
    `}
    <div class="flag-row">${flags}</div>
    ${notes ? `<ul class="rule-list">${notes}</ul>` : ""}
  `;
}

function renderTableau(step) {
  const head = step.col_names.map((name, index) => `
    <th class="${name === step.pivot?.col ? "entering-col" : ""}">${pretty(name)}<br><span class="muted">${escapeHtml(step.cj[index])}</span></th>
  `).join("");
  const rows = step.rows.map((row, index) => `
    <tr class="${step.leaving && step.basis[index] === step.leaving ? "leaving-row" : ""}">
      <td>${pretty(step.basis[index])}</td><td>${escapeHtml(step.cb[index])}</td>
      ${row.map((value, column) => {
        const isPivot = step.pivot && step.pivot.row === index + 1 && step.pivot.col === step.col_names[column];
        const isEntering = step.pivot && step.pivot.col === step.col_names[column];
        return `<td class="${isPivot ? "pivot-cell" : isEntering ? "entering-col" : ""}">${escapeHtml(value)}</td>`;
      }).join("")}
      <td>${escapeHtml(step.b[index])}</td><td class="muted">${escapeHtml(step.ratio_by_row[index])}</td>
    </tr>
  `).join("");
  const markerRow = (label, values) => `<tr><td><strong>${label}</strong></td><td></td>${values.map((value) => `<td>${escapeHtml(value)}</td>`).join("")}<td></td><td></td></tr>`;
  return `
    <div class="tableau-scroll"><table class="tableau">
      <thead><tr><th>Basis</th><th>Cb</th>${head}<th>b</th><th>Ratio</th></tr></thead>
      <tbody>${rows}${markerRow("Zj", step.zj)}${markerRow("Δj", step.delta)}</tbody>
    </table></div>
  `;
}

function renderSimplex(result) {
  clearInterval(state.playerTimer);
  state.playerTimer = null;
  const steps = (result && result.steps) || [];
  if (!steps.length) {
    $("#panel-simplex").innerHTML = '<div class="empty-state">No simplex tableau is available for this status.</div>';
    return;
  }
  let index = 0;
  const panel = $("#panel-simplex");
  const draw = () => {
    const step = steps[index];
    panel.innerHTML = `
      <div class="player-controls">
        <button class="button button-ghost" data-player="first" type="button">⏮</button>
        <button class="button button-ghost" data-player="prev" type="button">◀</button>
        <button class="button button-primary" data-player="play" type="button">▶ Play</button>
        <button class="button button-ghost" data-player="next" type="button">▶</button>
        <button class="button button-ghost" data-player="last" type="button">⏭</button>
        <strong>Iteration ${step.iteration} / ${steps.length - 1}</strong>
        <span class="muted">z = ${escapeHtml(step.z)}</span>
      </div>
      <input type="range" min="0" max="${steps.length - 1}" value="${index}" data-player-range aria-label="Simplex iteration">
      <div class="progress"><span style="width:${(index / Math.max(steps.length - 1, 1)) * 100}%"></span></div>
      ${renderTableau(step)}
      <div class="player-message">${escapeHtml(step.message)}</div>
      ${step.ratios.length ? `<p class="muted">Ratios: ${step.ratios.map((ratio) => `row ${escapeHtml(ratio.row)} → ${escapeHtml(ratio.value)}`).join(" · ")}</p>` : ""}
    `;
    $$("[data-player]", panel).forEach((button) => button.addEventListener("click", () => {
      const action = button.dataset.player;
      if (action === "play") {
        if (state.playerTimer) {
          clearInterval(state.playerTimer);
          state.playerTimer = null;
          draw();
          return;
        }
        $('[data-player="play"]', panel).textContent = "❚❚ Pause";
        state.playerTimer = setInterval(() => {
          if (index >= steps.length - 1) {
            clearInterval(state.playerTimer);
            state.playerTimer = null;
            draw();
          } else {
            index += 1;
            draw();
          }
        }, 900);
        return;
      }
      if (action === "first") index = 0;
      if (action === "prev") index = Math.max(0, index - 1);
      if (action === "next") index = Math.min(steps.length - 1, index + 1);
      if (action === "last") index = steps.length - 1;
      draw();
    }));
    $("[data-player-range]", panel).addEventListener("input", (event) => {
      clearInterval(state.playerTimer);
      state.playerTimer = null;
      index = Number(event.target.value);
      draw();
    });
  };
  draw();
}

function niceStep(range) {
  const rough = range / 8;
  const power = Math.pow(10, Math.floor(Math.log10(Math.max(rough, 1e-9))));
  const scaled = rough / power;
  const factor = scaled >= 5 ? 10 : scaled >= 2 ? 5 : scaled >= 1 ? 2 : 1;
  return factor * power;
}

function graphBounds(graphical) {
  const xs = [0];
  const ys = [0];
  graphical.lines.forEach((line) => {
    if (line.x_intercept !== null) xs.push(line.x_intercept);
    if (line.y_intercept !== null) ys.push(line.y_intercept);
  });
  graphical.polygon.forEach((point) => { xs.push(point.x); ys.push(point.y); });
  let minX = Math.min(...xs);
  let maxX = Math.max(...xs);
  let minY = Math.min(...ys);
  let maxY = Math.max(...ys);
  if (maxX - minX < 6) { minX -= 3; maxX += 3; }
  if (maxY - minY < 6) { minY -= 3; maxY += 3; }
  const padX = (maxX - minX) * 0.12;
  const padY = (maxY - minY) * 0.12;
  return {
    minX: minX - padX, maxX: maxX + padX,
    minY: minY - padY, maxY: maxY + padY,
  };
}

function lineEndpoints(a, b, rhs, bounds, project, width, height) {
  const points = [];
  const add = (x, y) => {
    if (x >= bounds.minX - 1e-7 && x <= bounds.maxX + 1e-7
      && y >= bounds.minY - 1e-7 && y <= bounds.maxY + 1e-7) {
      const [px, py] = project(x, y);
      if (px >= -1 && px <= width + 1 && py >= -1 && py <= height + 1) points.push([px, py]);
    }
  };
  if (Math.abs(b) > 1e-9) {
    add(bounds.minX, (rhs - a * bounds.minX) / b);
    add(bounds.maxX, (rhs - a * bounds.maxX) / b);
  }
  if (Math.abs(a) > 1e-9) {
    add((rhs - b * bounds.minY) / a, bounds.minY);
    add((rhs - b * bounds.maxY) / a, bounds.maxY);
  }
  if (points.length < 2) return null;
  return [points[0], points[points.length - 1]];
}

function renderGraph(result) {
  const panel = $("#panel-graph");
  const g = result && result.graphical;
  if (!g) {
    panel.innerHTML = '<div class="empty-state">The graph is available for models with exactly two variables.</div>';
    return;
  }
  const W = 720;
  const H = 480;
  const margin = 56;
  const bounds = graphBounds(g);
  const project = (x, y) => [
    margin + ((x - bounds.minX) / (bounds.maxX - bounds.minX)) * (W - 2 * margin),
    H - margin - ((y - bounds.minY) / (bounds.maxY - bounds.minY)) * (H - 2 * margin),
  ];
  const [originX, originY] = project(0, 0);
  const constraints = g.lines.map((line, index) => {
    const ends = lineEndpoints(line.a, line.b, line.rhs, bounds, project, W, H);
    if (!ends) return "";
    const colour = `line-${(index % 6) + 1}`;
    return `<line class="constraint-line ${colour} ${line.op === "=" ? "equality" : ""}" x1="${ends[0][0]}" y1="${ends[0][1]}" x2="${ends[1][0]}" y2="${ends[1][1]}"><title>${escapeHtml(line.label)}</title></line>`;
  }).join("");
  const polygon = g.polygon.map((point) => project(point.x, point.y).join(",")).join(" ");
  const vertices = g.polygon.map((point) => {
    const [cx, cy] = project(point.x, point.y);
    return `<circle class="graph-vertex ${point.optimal ? "is-optimal" : ""}" cx="${cx}" cy="${cy}" r="${point.optimal ? 6 : 3.5}"><title>${escapeHtml(point.tooltip)}</title></circle>`;
  }).join("");
  const stepX = niceStep(bounds.maxX - bounds.minX);
  const stepY = niceStep(bounds.maxY - bounds.minY);
  const grid = [];
  for (let x = Math.ceil(bounds.minX / stepX) * stepX; x <= bounds.maxX; x += stepX) {
    const [px] = project(x, 0);
    grid.push(`<line class="grid-line" x1="${px}" y1="${margin}" x2="${px}" y2="${H - margin}"/><text x="${px}" y="${H - margin + 18}" text-anchor="middle">${Number(x.toFixed(2))}</text>`);
  }
  for (let y = Math.ceil(bounds.minY / stepY) * stepY; y <= bounds.maxY; y += stepY) {
    const [, py] = project(0, y);
    grid.push(`<line class="grid-line" x1="${margin}" y1="${py}" x2="${W - margin}" y2="${py}"/><text x="${margin - 10}" y="${py + 4}" text-anchor="end">${Number(y.toFixed(2))}</text>`);
  }
  const c = g.objective.c.map(Number);
  const corners = [[bounds.minX, bounds.minY], [bounds.minX, bounds.maxY], [bounds.maxX, bounds.minY], [bounds.maxX, bounds.maxY]];
  const objectives = corners.map((point) => c[0] * point[0] + c[1] * point[1])
    .concat(g.polygon.map((point) => point.z));
  let kMin = Math.min(...objectives);
  let kMax = Math.max(...objectives);
  if (kMax - kMin < 1e-9) { kMin -= 1; kMax += 1; }
  const startK = g.z === null ? (kMin + kMax) / 2 : Number(g.z);
  panel.innerHTML = `
    <div class="graph-wrap">
      <svg class="graph-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Graphical solution">
        ${grid.join("")}
        <line class="axis" x1="${margin}" y1="${originY}" x2="${W - margin + 8}" y2="${originY}"/>
        <line class="axis" x1="${originX}" y1="${H - margin}" x2="${originX}" y2="${margin - 8}"/>
        <text x="${W - margin + 12}" y="${originY + 4}">x₁</text>
        <text x="${originX + 8}" y="${margin - 12}">x₂</text>
        ${polygon ? `<polygon class="feasible-region" points="${polygon}"/>` : ""}
        ${constraints}
        <line id="objective-line" class="objective-line" x1="0" y1="0" x2="0" y2="0"/>
        <text id="objective-label" class="objective-label" x="${W - margin}" y="${margin - 18}" text-anchor="end"></text>
        ${vertices}
      </svg>
    </div>
    <div class="graph-legend">
      ${g.lines.map((line, index) => `<span><i class="line-${(index % 6) + 1}" aria-hidden="true"></i>${escapeHtml(line.label)}</span>`).join("")}
      <span><i class="legend-objective" aria-hidden="true"></i>objective z</span>
    </div>
    <div class="slider-row">
      <label for="objective-slider">Objective z</label>
      <input id="objective-slider" type="range" min="${kMin}" max="${kMax}" step="${(kMax - kMin) / 200}" value="${startK}">
      <span id="objective-value" class="range-value">z = ${formatDecimal(startK)}</span>
    </div>
    <p class="muted">${g.region_bounded ? "The feasible region is bounded; the optimum is at a vertex." : "The feasible region is unbounded; the arrow of improving z never stops."}</p>
  `;
  const objectiveLine = $("#objective-line");
  const objectiveLabel = $("#objective-label");
  const objectiveValue = $("#objective-value");
  const updateObjective = (k) => {
    const ends = lineEndpoints(c[0], c[1], k, bounds, project, W, H);
    if (!ends) return;
    objectiveLine.setAttribute("x1", ends[0][0]);
    objectiveLine.setAttribute("y1", ends[0][1]);
    objectiveLine.setAttribute("x2", ends[1][0]);
    objectiveLine.setAttribute("y2", ends[1][1]);
    objectiveLabel.textContent = `z = ${formatDecimal(k)}`;
    objectiveValue.textContent = `z = ${formatDecimal(k)}`;
  };
  updateObjective(startK);
  $("#objective-slider").addEventListener("input", (event) => {
    state.graphK = Number(event.target.value);
    updateObjective(state.graphK);
  });
}

function verdictPillClass(check) {
  if (check.verdict === "optimal") return "pill";
  if (check.verdict === "undetermined") return "pill warn";
  return "pill bad";
}

function dualStateText(check) {
  if (!check.y || check.y.length === 0) return "no dual vector derived";
  return check.dual_feasible ? "dual feasible" : "dual not feasible";
}

function renderCheckResult(check) {
  const box = $("#check-output");
  if (!box) return;
  if (!check) {
    box.innerHTML = '<div class="empty-state">Enter a point and press Check.</div>';
    return;
  }
  const verdictClass = verdictPillClass(check);
  const y = check.y ? check.y.map((value, index) => `<tr><td>y${index + 1}</td><td>${escapeHtml(value)}</td></tr>`).join("") : "";
  const steps = (check.steps || []).map((step) => `<li>${escapeHtml(typeof step === "string" ? step : JSON.stringify(step))}</li>`).join("");
  box.innerHTML = `
    <div class="card-head row">
      <span class="${verdictClass}">${escapeHtml(check.verdict)}</span>
      <span class="muted">primal ${check.primal_feasible ? "feasible" : "not feasible"} · ${dualStateText(check)}</span>
    </div>
    ${y ? `<table class="data-table"><thead><tr><th>Dual variable</th><th>Exact value</th></tr></thead><tbody>${y}</tbody></table>` : ""}
    ${steps ? `<ul class="rule-list">${steps}</ul>` : ""}
  `;
}

function degenerateDualNote(dual) {
  if (!dual || !dual.degenerate || !dual.alternative_ys || dual.alternative_ys.length < 2) return "";
  const examples = dual.alternative_ys.slice(0, 2)
    .map((vector) => `(${vector.join(", ")})`).join(" and ");
  return `Degenerate primal: the dual has several optimal solutions, e.g. ${examples}; shadow prices are not unique.`;
}

function renderDual(dual) {
  const panel = $("#panel-dual");
  if (!dual) {
    panel.innerHTML = '<div class="empty-state">The dual is unavailable for this model.</div>';
    return;
  }
  const primalText = state.model
    ? `${state.model.sense === "max" ? "Max" : "Min"} z = ${state.model.c.map((value, index) => `${value}${state.model.var_names[index]}`).join(" + ")}\n${state.model.constraints.map((row) => row.text).join("\n")}`
    : "";
  const y = dual.y ? dual.y.map((value, index) => `<tr><td>${pretty(dual.dual.var_names[index])}</td><td>${escapeHtml(value)}</td><td>${formatDecimal(dual.y_float[index])}</td></tr>`).join("") : "";
  const shadows = dual.shadow_prices.map((price, index) => {
    const label = state.model && state.model.constraints[index]
      ? state.model.constraints[index].text : `Constraint ${index + 1}`;
    return `<div class="shadow-card"><span class="muted">${escapeHtml(label)}</span><br><strong>${price === null ? "—" : escapeHtml(price)}</strong></div>`;
  }).join("");
  const rules = (dual.rules || []).map((rule) => `<li>${escapeHtml(rule)}</li>`).join("");
  const note = degenerateDualNote(dual);
  const degenerateNote = note ? `<div class="inline-hint">${escapeHtml(note)}</div>` : "";
  const proposed = state.proposed || (state.result && state.result.x) || [];
  panel.innerHTML = `
    <div class="dual-grid">
      <div class="dual-card primal"><h3>Primal</h3><pre>${escapeHtml(primalText)}</pre></div>
      <div class="dual-arrows" aria-hidden="true">Aᵀ ⟷ c<br>b ⟷ cᵀ<br>≤ ⟷ ≥</div>
      <div class="dual-card dual-problem"><h3>Dual</h3><pre>${escapeHtml(dual.dual.text)}</pre></div>
    </div>
    <h3 style="margin-top:20px">Solution of the dual</h3>
    ${y ? `<table class="data-table"><thead><tr><th>Variable</th><th>Exact</th><th>Decimal</th></tr></thead><tbody>${y}</tbody></table>` : '<div class="empty-state">The dual has no optimal solution.</div>'}
    ${degenerateNote}
    <div class="z-hero"><span class="value">${dual.w === null ? "—" : escapeHtml(dual.w)}</span><span class="label">w = ${dual.strong_duality ? "equals z (strong duality)" : "dual objective"}</span></div>
    <h3>Shadow prices (same y as the table)</h3>
    <div class="shadow-grid">${shadows || '<div class="empty-state">Not available.</div>'}</div>
    <ul class="rule-list">${rules}</ul>
    <h3 style="margin-top:20px">Complementary slackness</h3>
    <label class="field-label" for="check-input">Proposed x values (comma separated)</label>
    <div class="row">
      <input id="check-input" class="input" value="${escapeHtml(proposed.join(", "))}" placeholder="0, 4/3, 2/3">
      <button id="check-button" class="button button-primary" type="button">Check</button>
    </div>
    <div id="check-output" style="margin-top:12px"></div>
  `;
  renderCheckResult(null);
  $("#check-button").addEventListener("click", async () => {
    const payload = state.mode === "text" ? { text: $("#lp-text").value } : formToPayload();
    payload.x = $("#check-input").value.split(/[\s,;]+/).filter(Boolean);
    try {
      renderCheckResult(await api("/api/check", payload));
    } catch (error) {
      toast(error.message, "error");
    }
  });
}

function exactNumber(value) {
  if (value === null || value === undefined) return null;
  const text = String(value).trim();
  const fraction = text.match(/^([+-]?\d+)\/(\d+)$/);
  if (fraction) return Number(fraction[1]) / Number(fraction[2]);
  const number = Number(text);
  return Number.isFinite(number) ? number : null;
}

function rangeBar(row, suffix) {
  const current = exactNumber(row.current) ?? 0;
  const fallback = Math.max(Math.abs(current) * 0.5, 1);
  let lower = exactNumber(row.lower);
  let upper = exactNumber(row.upper);
  if (lower === null) lower = current - fallback;
  if (upper === null) upper = current + fallback;
  let domainMin = Math.min(lower, current);
  let domainMax = Math.max(upper, current);
  const padding = (domainMax - domainMin) * 0.08 || 1;
  domainMin -= padding;
  domainMax += padding;
  const percent = (value) => Math.max(0, Math.min(100, ((value - domainMin) / (domainMax - domainMin)) * 100));
  const left = percent(lower);
  const right = percent(upper);
  return `
    <div class="range-row">
      <strong>${pretty(row.name)}</strong>
      <div class="range-bar" title="${escapeHtml(`${row.lower ?? "−∞"} to ${row.upper ?? "+∞"}`)}">
        <span class="fill" style="left:${left}%;width:${Math.max(right - left, 1)}%"></span>
        <span class="marker" style="left:${percent(current)}%"></span>
      </div>
      <span class="range-value">now ${escapeHtml(row.current)}<br>${escapeHtml(row.lower ?? "−∞")} … ${escapeHtml(row.upper ?? "+∞")}${suffix}</span>
    </div>
  `;
}

function updateWhatIfOptions() {
  const kind = $("#whatif-kind").value;
  const rows = kind === "c" ? state.sensitivity.objective : state.sensitivity.rhs;
  const select = $("#whatif-index");
  select.innerHTML = rows.map((row, index) => `<option value="${index}">${escapeHtml(row.name)}</option>`).join("");
  updateWhatIfRange();
}

function updateWhatIfRange() {
  const kind = $("#whatif-kind").value;
  const index = Number($("#whatif-index").value || 0);
  const rows = kind === "c" ? state.sensitivity.objective : state.sensitivity.rhs;
  const row = rows[index];
  const current = exactNumber(row.current) ?? 0;
  const fallback = Math.max(Math.abs(current), 1);
  const min = exactNumber(row.lower) ?? current - fallback;
  const max = exactNumber(row.upper) ?? current + fallback;
  $("#whatif-range").min = min;
  $("#whatif-range").max = max;
  $("#whatif-range").step = Math.max((max - min) / 200, 1e-6);
  $("#whatif-range").value = current;
  $("#whatif-value").value = row.current;
  $("#whatif-output").innerHTML = '<div class="empty-state">Move the slider to see the exact result.</div>';
}

const runWhatIf = debounce(async () => {
  const payload = state.mode === "text" ? { text: $("#lp-text").value } : formToPayload();
  payload.kind = $("#whatif-kind").value;
  payload.index = Number($("#whatif-index").value || 0);
  payload.new_value = $("#whatif-value").value;
  try {
    const answer = await api("/api/whatif", payload);
    const variables = (state.model ? state.model.var_names : []).map((name, index) => `
      <tr><td>${pretty(name)}</td><td>${escapeHtml(answer.x[index])}</td></tr>
    `).join("");
    $("#whatif-output").innerHTML = `
      <div class="card-head row"><span class="pill ${answer.basis_changed ? "warn" : ""}">${escapeHtml(answer.message)}</span><strong>z = ${escapeHtml(answer.z)}</strong></div>
      <table class="data-table"><thead><tr><th>Variable</th><th>New exact value</th></tr></thead><tbody>${variables}</tbody></table>
    `;
  } catch (error) {
    $("#whatif-output").innerHTML = `<div class="inline-error">${escapeHtml(error.message)}</div>`;
  }
}, 280);

function renderSensitivity(sensitivity) {
  const panel = $("#panel-sensitivity");
  if (!sensitivity) {
    panel.innerHTML = '<div class="empty-state">Sensitivity needs an optimal solution.</div>';
    return;
  }
  const objective = sensitivity.objective.map((row) => rangeBar(row, "")).join("");
  const rhs = sensitivity.rhs.map((row) => rangeBar(row, "")).join("");
  panel.innerHTML = `
    <h3>Optimality ranges for objective coefficients cⱼ</h3>
    <p class="muted">Inside the band the current basis and x stay the same; z moves linearly.</p>
    ${objective}
    <h3 style="margin-top:24px">Validity ranges for right-hand sides bᵢ</h3>
    <p class="muted">Inside the band the shadow price stays valid. Binding rows have a non-zero price.</p>
    ${rhs}
    <h3 style="margin-top:24px">What if one number changes?</h3>
    <div class="form-line" style="grid-template-columns:120px 1fr 1fr auto">
      <select id="whatif-kind" class="mini-input" aria-label="Coefficient kind">
        <option value="c">Objective cⱼ</option><option value="b">Right-hand bᵢ</option>
      </select>
      <select id="whatif-index" class="mini-input" aria-label="Coefficient index"></select>
      <input id="whatif-value" class="mini-input" aria-label="New value">
      <span class="muted">new value</span>
    </div>
    <div class="slider-row"><span class="muted">Drag</span><input id="whatif-range" type="range" aria-label="New coefficient value"><span class="muted">exact input ↑</span></div>
    <div id="whatif-output" style="margin-top:12px"></div>
  `;
  $("#whatif-kind").addEventListener("change", updateWhatIfOptions);
  $("#whatif-index").addEventListener("change", updateWhatIfRange);
  $("#whatif-value").addEventListener("input", () => {
    $("#whatif-range").value = $("#whatif-value").value;
    runWhatIf();
  });
  $("#whatif-range").addEventListener("input", () => {
    $("#whatif-value").value = $("#whatif-range").value;
    runWhatIf();
  });
  updateWhatIfOptions();
}

function poInterval(lower, upper) {
  const left = lower === null || lower === undefined ? "−∞" : lower;
  const right = upper === null || upper === undefined ? "+∞" : upper;
  return `[${left} ; ${right}]`;
}

function poTableau(tableau) {
  const head = tableau.columns.map((name) => `<th>${escapeHtml(name)}</th>`).join("");
  const body = tableau.rows.map((row, rowIndex) => {
    const cells = row.cells.map((cell, index) => {
      const marked = tableau.delta_dependent && tableau.delta_dependent[index];
      return `<td class="${marked ? "po-changed" : ""}">${escapeHtml(cell)}</td>`;
    }).join("");
    const bClass = tableau.b_dependent && tableau.b_dependent[rowIndex] ? "po-changed" : "";
    const cbClass = tableau.cb_dependent && tableau.cb_dependent[rowIndex] ? "po-changed" : "";
    return `<tr><td class="po-basis">${escapeHtml(row.basis)}</td><td class="${cbClass}">${escapeHtml(row.cb)}</td>${cells}<td class="${bClass}">${escapeHtml(row.b)}</td></tr>`;
  }).join("");
  const zj = tableau.zj.map((cell) => `<td>${escapeHtml(cell)}</td>`).join("");
  const delta = tableau.cj_minus_zj.map((cell, index) => {
    const marked = tableau.delta_dependent && tableau.delta_dependent[index];
    return `<td class="${marked ? "po-changed" : ""}">${escapeHtml(cell)}</td>`;
  }).join("");
  return `
    <div class="tableau-scroll po-tableau">
      <table class="tableau">
        <thead><tr><th>Basis</th><th>C<sub>b</sub></th>${head}<th>b</th></tr></thead>
        <tbody>${body}
          <tr class="po-zj"><td>Z<sub>j</sub></td><td></td>${zj}<td>${escapeHtml(tableau.z)}</td></tr>
          <tr class="po-delta"><td>C<sub>j</sub>−Z<sub>j</sub></td><td></td>${delta}<td></td></tr>
        </tbody>
      </table>
    </div>
  `;
}

function poCard(payload) {
  const isCost = payload.kind === "cost";
  const classification = isCost
    ? (payload.basic ? "basic" : "non-basic")
    : (payload.classification === "saturated" ? "binding" : "marginal");
  const valueLabel = isCost ? "Coefficient" : "Right-hand side";
  const valueRange = isCost ? payload.coef_range : payload.rhs_domain;
  const inequalities = payload.inequalities.map((item) => `<li>${escapeHtml(item.text)}</li>`).join("");
  const price = isCost ? "" : `<span class="muted">shadow price ${escapeHtml(payload.shadow_price)}</span>`;
  return `
    <article class="po-card">
      <div class="card-head row">
        <div class="po-title">
          <span class="po-label">${escapeHtml(payload.label)}</span>
          <strong>${escapeHtml(payload.name)}</strong>
          <span class="pill ${payload.classification === "marginal" ? "warn" : ""}">${escapeHtml(classification)}</span>
          ${price}
        </div>
        <span class="po-range">Δ ∈ ${escapeHtml(poInterval(payload.delta_min, payload.delta_max))}</span>
      </div>
      <div class="po-facts">
        <div><span class="muted">${valueLabel}</span><br>${escapeHtml(payload.label)} ∈ ${escapeHtml(poInterval(valueRange[0], valueRange[1]))}</div>
        <div><span class="muted">Objective</span><br>Z(Δ) = ${escapeHtml(payload.z_expression)}</div>
        <div><span class="muted">Z range</span><br>${escapeHtml(poInterval(payload.z_min, payload.z_max))}</div>
      </div>
      <ol class="po-inequalities">${inequalities}</ol>
      <details class="po-details">
        <summary>Final tableau with Δ</summary>
        ${poTableau(payload.tableau)}
      </details>
      <p class="po-sentence"><strong>FR</strong> ${escapeHtml(payload.sentence_fr)}</p>
      <p class="po-sentence muted"><strong>EN</strong> ${escapeHtml(payload.sentence_en)}</p>
    </article>
  `;
}

function renderPostoptimal(postoptimal) {
  const panel = $("#panel-postoptimal");
  if (!panel) return;
  if (!postoptimal || postoptimal.ok === false || postoptimal.status !== "optimal") {
    panel.innerHTML = '<div class="empty-state">Post-optimal analysis needs an optimal solution.</div>';
    return;
  }
  const objective = postoptimal.objective.map(poCard).join("");
  const rhs = postoptimal.rhs.map(poCard).join("");
  panel.innerHTML = `
    <h3>Chapter 4 method: put Δ in the final tableau</h3>
    <p class="muted">Each row of the tableau gives one inequality in Δ. Solving them all keeps the current basis optimal (coefficients) or feasible (right-hand sides). No re-solve is needed.</p>
    <h4>Objective coefficients cⱼ</h4>
    ${objective}
    <h4>Right-hand sides bᵢ</h4>
    ${rhs}
    <p class="muted po-footnote">For an equality row the artificial column plays the role of the identity column. Intervals are exact; a right-hand side is clipped at 0 like in the slides.</p>
  `;
}

function summaryText() {
  if (!state.result) return "No model has been solved yet.";
  const result = state.result;
  const names = state.model ? state.model.var_names : [];
  const variables = result.x ? result.x.map((value, index) => `${names[index] || `x${index + 1}`} = ${value}`).join(", ") : "none";
  let text = `${statusLabel(result.status)}. Optimal value z = ${result.z ?? "—"}. Decision variables: ${variables}.\n`;
  if (result.status === "optimal" && state.sensitivity) {
    const binding = state.sensitivity.rhs.filter((row) => (exactNumber(row.shadow_price) || 0) !== 0);
    text += binding.length
      ? `Binding constraints: ${binding.map((row) => row.name).join(", ")}; each extra unit changes z by its shadow price.\n`
      : "No constraint is binding, so small resource changes do not change z.\n";
  }
  if (result.multiple_optima) text += "Other optimal solutions exist on a whole segment.\n";
  if (result.degenerate) text += "The basic solution is degenerate (a basic variable equals zero).\n";
  if (state.dual && state.dual.strong_duality) text += `The dual confirms the result: w = ${state.dual.w} equals z.\n`;
  return text;
}

function renderCompare(data) {
  const box = $("#compare");
  if (!box) return;
  if (!data || data.available === false) {
    box.innerHTML = `<div class="empty-state">${escapeHtml(data?.error || "docplex is not installed.")} Install it with <code>pip install docplex</code> to enable this panel.</div>`;
    return;
  }
  box.innerHTML = `
    <div class="card-head row"><span class="match-badge">${data.match ? "Results match" : "Results differ"}</span><span class="muted">${formatDecimal(data.docplex.time_ms, 3)} ms</span></div>
    <table class="data-table"><thead><tr><th>Solver</th><th>Status</th><th>z</th><th>Iterations</th></tr></thead><tbody>
      <tr><td>Our engine (Fraction + Big-M)</td><td>optimal</td><td>${escapeHtml(data.ours.z)}</td><td>${data.ours.iterations}</td></tr>
      <tr><td>docplex / CPLEX</td><td>${escapeHtml(data.docplex.status)}</td><td>${escapeHtml(data.docplex.z ?? "—")}</td><td>${data.docplex.iterations ?? "—"}</td></tr>
    </tbody></table>
  `;
}

function renderInterpret() {
  const summary = $("#summary");
  if (!summary) return;
  summary.className = "summary";
  summary.innerHTML = summaryText().trim().split("\n").map((line) => `<p>${escapeHtml(line)}</p>`).join("");
}

async function compareSolvers() {
  const payload = state.mode === "text" ? { text: $("#lp-text").value } : formToPayload();
  try {
    const response = await fetch("/api/verify", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    state.compare = await response.json();
    renderCompare(state.compare);
  } catch (error) {
    toast(error.message, "error");
  }
}

function postoptimalReport() {
  const data = state.postoptimal;
  if (!data || data.ok === false || data.status !== "optimal") return "";
  const section = (items, title) => `
    <h2>${title}</h2>
    ${items.map((item) => `
      <h3>${escapeHtml(item.label)} — ${escapeHtml(item.name)}</h3>
      <p>Δ ∈ ${escapeHtml(poInterval(item.delta_min, item.delta_max))} ;
         ${escapeHtml(item.kind === "cost" ? "coefficient" : "right-hand side")}
         ∈ ${escapeHtml(poInterval((item.kind === "cost" ? item.coef_range : item.rhs_domain)[0], (item.kind === "cost" ? item.coef_range : item.rhs_domain)[1]))} ;
         Z(Δ) = ${escapeHtml(item.z_expression)}.</p>
      <ul>${item.inequalities.map((ineq) => `<li>${escapeHtml(ineq.text)}</li>`).join("")}</ul>
      <p>${escapeHtml(item.sentence_fr)}</p>
    `).join("")}
  `;
  return section(data.objective, "Post-optimal: objective coefficients") +
    section(data.rhs, "Post-optimal: right-hand sides");
}

function reportHtml() {
  const modelText = state.model ? `${state.model.sense === "max" ? "Maximise" : "Minimise"} z = ${state.model.c.map((value, index) => `${value} ${state.model.var_names[index]}`).join(" + ")}\n${state.model.constraints.map((row) => row.text).join("\n")}` : "";
  const steps = state.result?.steps || [];
  const last = steps[steps.length - 1];
  const tableau = last ? renderTableau(last) : "";
  const graph = $("#panel-graph .graph-svg") ? $("#panel-graph .graph-svg").outerHTML : "";
  const ranges = state.sensitivity ? ["objective", "rhs"].map((kind) => `
    <h2>${kind === "objective" ? "Objective ranges" : "Right-hand-side ranges"}</h2>
    <table><thead><tr><th>Name</th><th>Current</th><th>Lower</th><th>Upper</th></tr></thead><tbody>
      ${state.sensitivity[kind].map((row) => `<tr><td>${escapeHtml(row.name)}</td><td>${escapeHtml(row.current)}</td><td>${escapeHtml(row.lower ?? "−∞")}</td><td>${escapeHtml(row.upper ?? "+∞")}</td></tr>`).join("")}
    </tbody></table>
  `).join("") : "";
  return `
    <h1>LP Studio — solution report</h1>
    <p><strong>Problem notes:</strong> ${escapeHtml($("#problem-notes").value || "—")}</p>
    <h2>Model</h2><pre>${escapeHtml(modelText)}</pre>
    <h2>Solution</h2><pre>${escapeHtml(summaryText())}</pre>
    <h2>Final simplex tableau</h2>${tableau}
    ${graph ? `<h2>Graphical view</h2>${graph}` : ""}
    ${ranges}
    ${postoptimalReport()}
  `;
}

const REPORT_STORAGE_KEY = "lpstudio.report.options";
const REPORT_SECTIONS = ["model", "solution", "simplex", "graph", "dual", "sensitivity", "postoptimal"];

function defaultReportOptions() {
  const sections = {};
  REPORT_SECTIONS.forEach((key) => { sections[key] = true; });
  return {
    title: "", author: "", institution: "", language: "fr", paper: "A4",
    font_size: 11, colour_mode: "colour", palette: state.palette || "teal",
    cover: true, toc: true, footer: true, iterations: "final", transparent: false,
    sections,
  };
}

function loadReportOptions() {
  const base = defaultReportOptions();
  try {
    const saved = JSON.parse(localStorage.getItem(REPORT_STORAGE_KEY) || "{}");
    return { ...base, ...saved, sections: { ...base.sections, ...(saved.sections || {}) } };
  } catch (error) {
    return base;
  }
}

function readReportForm() {
  const sections = {};
  $$("#opt-sections input[data-section]").forEach((input) => { sections[input.dataset.section] = input.checked; });
  return {
    title: $("#opt-title").value.trim() || null,
    author: $("#opt-author").value.trim(),
    institution: $("#opt-institution").value.trim(),
    language: $("#opt-language").value,
    paper: $("#opt-paper").value,
    font_size: Number($("#opt-font-size").value),
    colour_mode: $("#opt-colour").value,
    palette: $("#opt-palette").value,
    cover: $("#opt-cover").checked,
    toc: $("#opt-toc").checked,
    footer: $("#opt-footer").checked,
    transparent: $("#opt-transparent").checked,
    iterations: $("#opt-iterations").value,
    sections,
  };
}

function writeReportForm(options) {
  $("#opt-title").value = options.title || "";
  $("#opt-author").value = options.author || "";
  $("#opt-institution").value = options.institution || "";
  $("#opt-language").value = options.language;
  $("#opt-paper").value = options.paper;
  $("#opt-font-size").value = String(options.font_size);
  $("#opt-colour").value = options.colour_mode;
  $("#opt-palette").value = options.palette;
  $("#opt-iterations").value = options.iterations;
  $("#opt-cover").checked = Boolean(options.cover);
  $("#opt-toc").checked = Boolean(options.toc);
  $("#opt-footer").checked = Boolean(options.footer);
  $("#opt-transparent").checked = Boolean(options.transparent);
  $$("#opt-sections input[data-section]").forEach((input) => {
    input.checked = Boolean(options.sections[input.dataset.section]);
  });
}

function updateReportSummary(options) {
  const language = options.language === "en" ? "English" : "Français";
  const colour = options.colour_mode === "bw" ? "black & white" : "colour";
  const chosen = Object.values(options.sections).filter(Boolean).length;
  const summary = $("#report-summary");
  if (summary) {
    summary.textContent = `${language} · ${options.paper} · ${options.font_size} pt · ${colour} · ${chosen}/${REPORT_SECTIONS.length} sections`;
  }
}

function saveReportOptions() {
  const options = readReportForm();
  try { localStorage.setItem(REPORT_STORAGE_KEY, JSON.stringify(options)); } catch (error) { /* private mode */ }
  updateReportSummary(options);
  return options;
}

function initReportDialog() {
  const dialog = $("#report-dialog");
  if (!dialog) return;
  const options = loadReportOptions();
  writeReportForm(options);
  updateReportSummary(options);
  $("#report-options-button").addEventListener("click", () => {
    writeReportForm(loadReportOptions());
    dialog.showModal();
  });
  $("#report-cancel").addEventListener("click", () => dialog.close());
  $("#report-form").addEventListener("submit", () => saveReportOptions());
}

function reportFilename(disposition, fallback) {
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition || "");
  return match ? decodeURIComponent(match[1]) : fallback;
}

function graphExportAvailability(model = state.model, result = state.result) {
  const names = model && Array.isArray(model.var_names) ? model.var_names : null;
  const count = names ? names.length : null;
  const enabled = Boolean(count === 2 && result && result.graphical);
  let reason = "";
  if (count !== null && count !== 2) {
    reason = t("export_graph_needs_two");
  } else if (!enabled) {
    reason = t("export_solve_first");
  }
  return { enabled, reason };
}

function updateGraphExportState() {
  const { enabled, reason } = graphExportAvailability();
  ["#export-svg", "#export-png"].forEach((selector) => {
    const button = $(selector);
    if (!button) return;
    button.disabled = !enabled;
    button.title = reason;
    button.setAttribute("aria-disabled", String(!enabled));
  });
}

function svgDimensions(text) {
  const width = /<svg[^>]*\bwidth="([\d.]+)"/i.exec(text);
  const height = /<svg[^>]*\bheight="([\d.]+)"/i.exec(text);
  if (width && height) {
    return { width: Number(width[1]), height: Number(height[1]) };
  }
  const box = /<svg[^>]*\bviewBox="[\d.\-]+\s+[\d.\-]+\s+([\d.]+)\s+([\d.]+)"/i.exec(text);
  return box ? { width: Number(box[1]), height: Number(box[2]) } : { width: 720, height: 480 };
}

async function rasteriseSvg(svgText, scale = 2, opaque = true) {
  const size = svgDimensions(svgText);
  const source = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(source);
  try {
    const image = await new Promise((resolve, reject) => {
      const node = new Image();
      node.onload = () => resolve(node);
      node.onerror = () => reject(new Error(t("export_raster_failed")));
      node.src = url;
    });
    const width = Math.max(1, Math.round((image.naturalWidth || size.width) * scale));
    const height = Math.max(1, Math.round((image.naturalHeight || size.height) * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error(t("export_raster_failed"));
    if (opaque) {
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, width, height);
    }
    context.drawImage(image, 0, 0, width, height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error(t("export_raster_failed"));
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function requestPngReport() {
  const options = readReportForm();
  const answer = await requestReport("svg");
  if (!answer) return null;
  const svgText = await answer.blob.text();
  const blob = await rasteriseSvg(svgText, 2, !options.transparent);
  return {
    blob,
    filename: answer.filename.replace(/\.svg$/i, ".png"),
  };
}

function printHtmlInFrame(html) {
  const frame = document.createElement("iframe");
  frame.setAttribute("aria-hidden", "true");
  frame.style.position = "fixed";
  frame.style.right = "0";
  frame.style.bottom = "0";
  frame.style.width = "0";
  frame.style.height = "0";
  frame.style.border = "0";
  frame.srcdoc = html;
  frame.onload = () => {
    try {
      frame.contentWindow.focus();
      frame.contentWindow.print();
    } finally {
      setTimeout(() => frame.remove(), 60000);
    }
  };
  document.body.appendChild(frame);
}

async function openPrintReport() {
  const answer = await requestReport("html");
  if (!answer) return false;
  const html = await answer.blob.text();
  const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
  const tab = window.open(url, "_blank");
  if (!tab) {
    printHtmlInFrame(html);
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return true;
}

async function requestReport(format) {
  if (!requireResult()) return null;
  const options = readReportForm();
  const payload = state.mode === "text" ? { text: $("#lp-text").value } : formToPayload();
  payload.notes = $("#problem-notes").value;
  payload.lang = options.language;
  payload.options = options;
  if (window.LP_API && window.LP_API.report) {
    return window.LP_API.report(format, payload);
  }
  const response = await fetch(`/api/report/${format}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let message = `Report failed (${response.status}).`;
    try {
      const data = await response.json();
      message = data.error || message;
    } catch (error) { /* the server did not send JSON */ }
    throw new Error(message);
  }
  const blob = await response.blob();
  const extension = format === "latex" ? "tex" : format;
  return {
    blob,
    filename: reportFilename(response.headers.get("Content-Disposition"), `lpstudio-report.${extension}`),
  };
}

async function downloadReport(format) {
  if ((format === "svg" || format === "png") && !graphExportAvailability().enabled) {
    toast(t("export_graph_needs_two"), "error");
    return;
  }
  const label = format.toUpperCase();
  exportInFlight = true;
  showExportProgress(t("export_preparing", { format: label }));
  try {
    const answer = format === "png" ? await requestPngReport() : await requestReport(format);
    if (!answer) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(answer.blob);
    link.download = answer.filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    toast(t("export_done", { format: label }), "success");
  } catch (error) {
    if (format === "pdf" || format === "docx") {
      hideExportProgress();
      try {
        await openPrintReport();
        toast(t("export_print_fallback"), "warn");
      } catch (fallbackError) {
        toast(fallbackError.message || error.message, "error");
      }
    } else {
      toast(error.message, "error");
    }
  } finally {
    exportInFlight = false;
    hideExportProgress();
  }
}

async function copyLatex() {
  try {
    const answer = await requestReport("tex");
    if (!answer) return;
    await navigator.clipboard.writeText(await answer.blob.text());
    toast("LaTeX source copied.", "success");
  } catch (error) {
    toast(error.message, "error");
  }
}

function bindOutputEvents() {
  if (typeof window !== "undefined" && window.addEventListener) {
    window.addEventListener("lp-runtime-status", (event) => {
      if (!exportInFlight) return;
      const text = runtimeProgressText(event.detail);
      if (text) showExportProgress(text);
    });
  }
  $("#verify-button").addEventListener("click", compareSolvers);
  $("#export-pdf").addEventListener("click", () => downloadReport("pdf"));
  $("#export-docx").addEventListener("click", () => downloadReport("docx"));
  $("#export-tex").addEventListener("click", () => downloadReport("tex"));
  $("#export-md").addEventListener("click", () => downloadReport("md"));
  $("#export-csv").addEventListener("click", () => downloadReport("csv"));
  $("#export-json").addEventListener("click", () => downloadReport("json"));
  $("#export-svg").addEventListener("click", () => downloadReport("svg"));
  $("#export-png").addEventListener("click", () => downloadReport("png"));
  $("#copy-latex").addEventListener("click", copyLatex);
  initReportDialog();
  $("#copy-button").addEventListener("click", async () => {
    if (!requireResult()) return;
    try {
      await navigator.clipboard.writeText(summaryText());
      toast("Solution copied.", "success");
    } catch (error) {
      toast("Clipboard unavailable in this browser.", "error");
    }
  });
  $("#download-button").addEventListener("click", () => {
    if (!requireResult()) return;
    const blob = new Blob([JSON.stringify({
      model: state.model, result: state.result, dual: state.dual,
      sensitivity: state.sensitivity, postoptimal: state.postoptimal,
      compare: state.compare,
    }, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "lp-studio-solution.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  $("#export-button").addEventListener("click", () => {
    if (!requireResult()) return;
    $("#print-report").innerHTML = reportHtml();
    window.print();
  });
  updateGraphExportState();
}


document.addEventListener("DOMContentLoaded", bindOutputEvents);
