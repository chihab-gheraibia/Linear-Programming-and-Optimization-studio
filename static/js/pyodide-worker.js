/* Pyodide worker for the static GitHub Pages build.
 *
 * It loads Pyodide from a CDN, unpacks solver.zip into the virtual file system
 * and calls solver.api_core.handle_request / report_payload. The message
 * protocol is documented in static/js/api.js.
 */
"use strict";

const PYODIDE_URL = self.LP_PYODIDE_URL || "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";

/* Pure-Python wheels that micropip can install, pinned to versions compatible
 * with the Pillow and lxml shipped by Pyodide 0.26.4. */
const PACKAGES = {
  pdf: { name: "reportlab", spec: "reportlab==4.2.5" },
  docx: { name: "python-docx", spec: "python-docx==1.2.0" },
};

const FONT_FILES = [
  "DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
  "DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf",
  "DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf",
];

let readyPromise = null;
let pyodideInstance = null;
let handle = null;
let report = null;
let fontsPromise = null;
let fontsReady = false;
const packagePromises = new Map();

function postStatus(stage, extra) {
  self.postMessage(Object.assign({ type: "status", stage }, extra || {}));
}

function withTimeout(promise, milliseconds, message) {
  let timer = null;
  const timeout = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(new Error(message)), milliseconds);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

async function extractSolver(pyodide) {
  const siteRoot = new URL("../../", self.location.href);
  const response = await fetch(new URL("solver.zip", siteRoot));
  if (!response.ok) {
    throw new Error(`Could not download solver.zip (${response.status}).`);
  }
  const archive = new Uint8Array(await response.arrayBuffer());
  pyodide.FS.writeFile("/solver.zip", archive);
  pyodide.runPython(`
import os
import sys
import zipfile

os.makedirs("/lp_src", exist_ok=True)
with zipfile.ZipFile("/solver.zip") as bundle:
    bundle.extractall("/lp_src")
if "/lp_src" not in sys.path:
    sys.path.insert(0, "/lp_src")
`);
}

function installHandlers(pyodide) {
  pyodide.runPython(`
import base64
import json

from solver.api_core import ApiError, handle_request


def _error_payload(error):
    status = error.status if isinstance(error, ApiError) else 400
    message = error.message if isinstance(error, ApiError) else str(error)
    return {"ok": False, "error": message, "status": status}


def lp_handle(path, data_json):
    data = json.loads(data_json) if data_json else None
    try:
        return json.dumps({"ok": True, "result": handle_request(path, data)},
                          ensure_ascii=False)
    except Exception as error:
        return json.dumps(_error_payload(error), ensure_ascii=False)


def lp_report(fmt, data_json):
    data = json.loads(data_json) if data_json else None
    try:
        from solver.api_core import report_payload
        payload, mimetype, filename = report_payload(fmt, data)
        return json.dumps({
            "ok": True,
            "result": {
                "base64": base64.b64encode(payload).decode("ascii"),
                "mimetype": mimetype,
                "filename": filename,
            },
        }, ensure_ascii=False)
    except Exception as error:
        return json.dumps(_error_payload(error), ensure_ascii=False)
`);
  handle = pyodide.globals.get("lp_handle");
  report = pyodide.globals.get("lp_report");
}

async function boot() {
  postStatus("loading", { message: "Loading Pyodide…" });
  importScripts(PYODIDE_URL + "pyodide.js");
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  pyodideInstance = pyodide;
  postStatus("loading", { message: "Unpacking the solver…" });
  await extractSolver(pyodide);
  installHandlers(pyodide);
  postStatus("ready");
}

readyPromise = boot().catch((error) => {
  self.postMessage({ type: "fatal", error: String(error && error.message || error) });
  throw error;
});

function reloadReportModules() {
  /* report and report_pdf were imported at boot, before ReportLab existed.
   * Re-execute them in place so their ReportLab base classes are real. */
  pyodideInstance.runPython(`
import importlib
import sys

for _name in ("solver.report_pdf", "solver.report"):
    _module = sys.modules.get(_name)
    if _module is not None:
        importlib.reload(_module)
`);
}

async function ensurePackage(format) {
  const spec = PACKAGES[format];
  if (!spec) return;
  if (packagePromises.has(format)) {
    return packagePromises.get(format);
  }
  const task = (async () => {
    postStatus("installing", { package: spec.name, format });
    await pyodideInstance.loadPackage("micropip");
    const micropip = pyodideInstance.pyimport("micropip");
    await withTimeout(
      micropip.install(spec.spec), 120000,
      `Installing ${spec.name} took too long. Check the network connection.`);
    reloadReportModules();
  })();
  packagePromises.set(format, task);
  try {
    await task;
  } catch (error) {
    packagePromises.delete(format);
    throw error;
  }
}

async function ensureFonts() {
  if (fontsReady) return;
  if (!fontsPromise) {
    fontsPromise = (async () => {
      postStatus("fonts", {});
      const siteRoot = new URL("../../", self.location.href);
      const directory = "/lp_src/assets/fonts";
      pyodideInstance.FS.mkdirTree(directory);
      for (const name of FONT_FILES) {
        const response = await fetch(new URL(`assets/fonts/${name}`, siteRoot));
        if (!response.ok) {
          throw new Error(`Could not download ${name} (${response.status}).`);
        }
        const bytes = new Uint8Array(await response.arrayBuffer());
        pyodideInstance.FS.writeFile(`${directory}/${name}`, bytes);
      }
      fontsReady = true;
    })().finally(() => {
      if (!fontsReady) fontsPromise = null;
    });
  }
  return withTimeout(
    fontsPromise, 90000, "The report fonts took too long to download.");
}

async function ensureExtraPackage(format) {
  if (!pyodideInstance) return;
  if (format === "pdf" || format === "docx") {
    await ensurePackage(format);
    await ensureFonts();
  } else if (format === "png") {
    try {
      await pyodideInstance.loadPackage("pillow");
    } catch (error) {
      /* the report engine returns a friendly message if Pillow is missing */
    }
  }
}

self.addEventListener("message", async (event) => {
  const message = event.data || {};
  try {
    await readyPromise;
    if (message.kind === "report") {
      await ensureExtraPackage(message.fmt);
      const answer = JSON.parse(report(message.fmt, JSON.stringify(message.data)));
      self.postMessage(Object.assign({ id: message.id }, answer));
    } else {
      const answer = JSON.parse(handle(message.path, message.data === null ? "" : JSON.stringify(message.data)));
      self.postMessage(Object.assign({ id: message.id }, answer));
    }
  } catch (error) {
    self.postMessage({
      id: message.id, ok: false,
      error: String(error && error.message || error), status: 500,
    });
  }
});
