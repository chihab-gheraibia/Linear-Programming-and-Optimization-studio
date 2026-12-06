/* Transport layer: talk to the Flask server, or to Pyodide in the browser.
 *
 * app.js calls window.LP_API.request(path, body) and
 * window.LP_API.report(format, payload). In the desktop build the functions
 * use fetch(); in the GitHub Pages build they talk to pyodide-worker.js, which
 * runs exactly the same solver.api_core code as the Flask routes.
 */
(function () {
  "use strict";

  function runtimeMode() {
    return window.LP_RUNTIME === "static" ? "static" : "server";
  }

  function filenameFrom(disposition, fallback) {
    const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition || "");
    return match ? decodeURIComponent(match[1]) : fallback;
  }

  async function readError(response, fallback) {
    try {
      const data = await response.json();
      return data.error || fallback;
    } catch (error) {
      return fallback;
    }
  }

  async function serverRequest(path, body) {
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

  async function serverReport(format, payload) {
    const response = await fetch(`/api/report/${format}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      throw new Error(await readError(response, `Report failed (${response.status}).`));
    }
    const extension = format === "latex" ? "tex" : format;
    return {
      blob: await response.blob(),
      filename: filenameFrom(response.headers.get("Content-Disposition"), `lpstudio-report.${extension}`),
    };
  }

  function base64ToBytes(text) {
    const binary = atob(text);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index);
    }
    return bytes;
  }

  function createWorkerClient() {
    const script = document.currentScript;
    const workerUrl = new URL("pyodide-worker.js", script ? script.src : window.location.href);
    const worker = new Worker(workerUrl.href);
    const pending = new Map();
    let sequence = 0;

    worker.addEventListener("message", (event) => {
      const message = event.data || {};
      if (message.type === "status") {
        window.dispatchEvent(new CustomEvent("lp-runtime-status", { detail: message }));
        return;
      }
      if (message.type === "fatal") {
        window.dispatchEvent(new CustomEvent("lp-runtime-status", { detail: { stage: "error", error: message.error } }));
        return;
      }
      const entry = pending.get(message.id);
      if (!entry) return;
      pending.delete(message.id);
      if (message.ok) {
        entry.resolve(message.result);
      } else {
        const error = new Error(message.error || "The in-browser solver failed.");
        error.status = message.status || 400;
        entry.reject(error);
      }
    });

    worker.addEventListener("error", (event) => {
      window.dispatchEvent(new CustomEvent("lp-runtime-status", { detail: { stage: "error", error: event.message } }));
    });

    function send(message) {
      return new Promise((resolve, reject) => {
        pending.set(message.id, { resolve, reject });
        worker.postMessage(message);
      });
    }

    return {
      request(path, body) {
        sequence += 1;
        return send({ id: sequence, kind: "request", path, data: body === undefined ? null : body });
      },
      async report(format, payload) {
        sequence += 1;
        const answer = await send({ id: sequence, kind: "report", fmt: format, data: payload });
        return {
          blob: new Blob([base64ToBytes(answer.base64)], { type: answer.mimetype }),
          filename: answer.filename,
        };
      },
    };
  }

  const staticMode = runtimeMode() === "static";
  const worker = staticMode ? createWorkerClient() : null;

  window.LP_API = staticMode ? worker : {
    request: serverRequest,
    report: serverReport,
  };
  document.documentElement.dataset.runtime = runtimeMode();
})();
