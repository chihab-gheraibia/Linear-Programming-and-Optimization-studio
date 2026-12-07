# Hosting LP Studio

LP Studio runs in two places from the same code:

1. **Desktop / server** – Flask serves the single-page app and performs all
   work in Python. This build supports every export, including PDF and DOCX.
2. **GitHub Pages** – the same interface runs entirely in the browser through
   [Pyodide](https://pyodide.org/). No solver data leaves the device, and every
   export works there too; PDF and DOCX install their Python packages on first use.

Both builds call `solver/api_core.py`, so a model gives the same answer in the
two environments.

## GitHub Pages

The workflow `.github/workflows/pages.yml` builds `_site/` and deploys it.

1. Push to `main` (or run the **pages** workflow manually).
2. In the repository, open **Settings → Pages** and set **Source** to
   **GitHub Actions**.
3. The site is published at:

   ```
   https://chihab-gheraibia.github.io/Linear-Programming-and-Optimization-studio/
   ```

The first visit downloads the Pyodide runtime from the jsDelivr CDN (a few
megabytes, cached afterwards) together with `solver.zip` (about 70 KiB).

### What works in the browser

| Feature | Static build |
| --- | --- |
| Parse, solve, simplex trace | Yes |
| Graphical method | Yes |
| Dual, complementary slackness | Yes |
| Sensitivity and what-if | Yes |
| Post-optimal derivations and z-curve | Yes |
| LaTeX, Markdown, CSV, JSON export | Yes |
| HTML print-ready report | Yes |
| SVG graph export | Yes (standalone, literal colours) |
| PNG graph export | Yes (canvas from SVG, transparent option) |
| PDF export | Yes (ReportLab `4.2.5` installs on first use) |
| DOCX export | Yes (python-docx `1.2.0` installs on first use) |
| Copy LaTeX | Yes (clipboard) |
| docplex comparison | Desktop build only |

The first PDF or DOCX export downloads its package and the six bundled DejaVu
fonts, so it needs network access; later exports reuse them. If that download
fails, PDF and DOCX fall back to a print-ready HTML report that can be saved as
PDF from the browser. Graph exports are disabled for models that do not have
exactly two variables, instead of writing an empty file.

## Preview the static build locally

Browsers refuse to load Web Workers and `fetch` resources from `file://`, so
serve the folder over HTTP:

```bash
python tools/build_site.py
python -m http.server 8000 --directory _site
```

Then open <http://localhost:8000/>. The `_site/` directory is ignored by Git.

## How the static build is assembled

`tools/build_site.py`:

- copies `static/` (CSS, JavaScript, the Pyodide worker);
- writes `index.html` with the Flask `url_for` links rewritten to relative
  paths and adds `window.LP_RUNTIME = "static"`;
- zips the `solver` package into `solver.zip`;
- writes `.nojekyll` so GitHub Pages serves the files unchanged.

At runtime, `static/js/api.js` sends every request either to `/api/...` (Flask)
or to `static/js/pyodide-worker.js` (static). The worker unpacks `solver.zip`
and calls `solver.api_core.handle_request`.

## Troubleshooting

- **Blank page or “Loading Pyodide…” forever** – check the browser console; a
  corporate proxy may block `cdn.jsdelivr.net`. You can point the worker at
  another Pyodide mirror by setting `LP_PYODIDE_URL` in
  `static/js/pyodide-worker.js`.
- **First PDF/DOCX export is slow** – ReportLab or python-docx is downloading
  from PyPI. Later exports are fast; if the download is blocked, use the
  print-ready HTML fallback.
- **Stale files after an update** – hard-refresh the page so the service worker
  cache and `solver.zip` are re-fetched.
