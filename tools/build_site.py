"""Build the static GitHub Pages site.

The solver is pure Python, so the whole application can run in the browser via
Pyodide. This script assembles a self-contained ``_site`` directory:

* ``index.html`` – the Flask template with ``url_for`` links resolved;
* ``static/`` – CSS, JavaScript and the Pyodide worker;
* ``assets/fonts/`` – the DejaVu fonts, fetched only for a PDF/DOCX export;
* ``solver.zip`` – the ``solver`` package loaded by the worker;
* ``.nojekyll`` – tells GitHub Pages not to run Jekyll.

Run it from the repository root::

    python tools/build_site.py
"""

from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "_site"
TEMPLATE = ROOT / "templates" / "index.html"

RUNTIME_FLAG = '<script>window.LP_RUNTIME = "static";</script>\n  '


def render_template(template):
    """Resolve the Flask helpers without depending on Flask itself."""
    def replace_static(match):
        return "static/" + match.group(1)

    html = re.sub(r"\{\{\s*url_for\('static',\s*filename='([^']+)'\)\s*\}\}",
                  replace_static, template)
    html = html.replace(
        '<script src="static/js/api.js"></script>',
        RUNTIME_FLAG + '<script src="static/js/api.js"></script>')
    return html


def build_solver_zip(destination):
    """Zip the solver modules the Pyodide worker will import."""
    modules = sorted((ROOT / "solver").glob("*.py"))
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for module in modules:
            archive.write(module, arcname=f"solver/{module.name}")
    return modules


def build_site():
    """Create ``_site`` from the template, static assets and solver package."""
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "static").parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "static", SITE / "static")
    shutil.copytree(ROOT / "assets" / "fonts", SITE / "assets" / "fonts")

    html = render_template(TEMPLATE.read_text(encoding="utf-8"))
    (SITE / "index.html").write_text(html, encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")

    modules = build_solver_zip(SITE / "solver.zip")
    size = (SITE / "solver.zip").stat().st_size
    print(f"Built {SITE} with {len(modules)} solver modules "
          f"(solver.zip: {size / 1024:.0f} KiB).")
    return SITE


if __name__ == "__main__":
    try:
        build_site()
    except OSError as error:
        print(f"Build failed: {error}", file=sys.stderr)
        raise
