/* Pyodide worker for the static GitHub Pages build.
 *
 * It loads Pyodide from a CDN, unpacks solver.zip into the virtual file system
 * and calls solver.api_core.handle_request / report_payload. The message
 * protocol is documented in static/js/api.js.
 */
"use strict";

const PYODIDE_URL = self.LP_PYODIDE_URL || "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";

let readyPromise = null;
let pyodideInstance = null;
let handle = null;
let report = null;

function postStatus(stage, extra) {
  self.postMessage(Object.assign({ type: "status", stage }, extra || {}));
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

from solver.api_core import ApiError, handle_request, report_payload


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

async function ensureExtraPackage(fmt) {
  if (fmt === "png" && pyodideInstance) {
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
