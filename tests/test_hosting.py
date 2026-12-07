"""Tests for the transport-independent API and the static site builder."""

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from solver.api_core import ApiError, handle_request, report_payload  # noqa: E402
from solver.examples import EXAMPLES  # noqa: E402


def test_solver_imports_without_optional_dependencies():
    """Pyodide has no ReportLab, python-docx, Pillow, docplex or SciPy."""
    script = """
import builtins, sys
blocked = {"reportlab", "docx", "PIL", "docplex", "scipy"}
real_import = builtins.__import__
def guard(name, *args, **kwargs):
    if name.split(".")[0] in blocked:
        raise ImportError("blocked " + name)
    return real_import(name, *args, **kwargs)
builtins.__import__ = guard

from solver.api_core import handle_request, report_payload
text = "Max Z = 3x1 + 2x2\\nx1 + x2 <= 4\\nx1 <= 2\\nx2 <= 3"
assert handle_request("/api/solve", {"text": text})["ok"] is True
report, _, name = report_payload("tex", {"text": text, "lang": "en"})
assert report.startswith(b"\\\\documentclass") and name.endswith(".tex")
report, _, _ = report_payload("svg", {"text": text})
assert report.startswith(b"<svg")
try:
    report_payload("pdf", {"text": text})
except Exception as error:
    assert "ReportLab" in str(error) or "reportlab" in str(error)
else:
    raise AssertionError("PDF export should fail without ReportLab")
"""
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT,
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_core_and_flask_return_the_same_payloads():
    """The Pyodide worker calls the same functions as the Flask routes."""
    from app import create_app
    client = create_app().test_client()
    text = EXAMPLES["furniture"]["text"]
    cases = (
        ("/api/parse", {"text": text}),
        ("/api/solve", {"text": text}),
        ("/api/dual", {"text": text}),
        ("/api/sensitivity", {"text": text}),
        ("/api/postoptimal", {"text": text}),
        ("/api/zcurve", {"text": text, "kind": "c", "index": 0,
                         "delta_min": -100, "delta_max": 100, "n": 3}),
        ("/api/whatif", {"text": text, "kind": "c", "index": 0, "new_value": 350}),
        ("/api/check", {"text": text, "x": ["10", "2"]}),
    )
    for path, payload in cases:
        core = handle_request(path, payload)
        http = client.post(path, json=payload).get_json()
        assert core == http, path

    examples = handle_request("/api/examples")
    assert examples == client.get("/api/examples").get_json()


def test_core_reports_and_friendly_errors():
    """Reports are bytes plus metadata and unknown paths fail cleanly."""
    text = EXAMPLES["furniture"]["text"]
    report, mimetype, filename = report_payload("tex", {"text": text, "lang": "en"})
    assert report.startswith(b"\\documentclass")
    assert mimetype == "application/x-tex"
    assert filename.startswith("lpstudio_") and filename.endswith(".tex")

    try:
        handle_request("/api/nope")
    except ApiError as error:
        assert error.status == 404
    else:
        raise AssertionError("unknown endpoint should raise ApiError")

    try:
        handle_request("/api/solve", "not a dict")
    except ApiError as error:
        assert "JSON object" in error.message
    else:
        raise AssertionError("bad payload should raise ApiError")


def test_build_site_creates_a_runnable_bundle():
    """The Pages build contains the runtime switch, assets and solver zip."""
    import build_site

    site = build_site.build_site()
    index = (site / "index.html").read_text(encoding="utf-8")
    assert 'window.LP_RUNTIME = "static"' in index
    assert 'src="static/js/api.js"' in index
    assert 'src="static/js/app.js"' in index
    assert "{{" not in index
    assert (site / "static" / "js" / "pyodide-worker.js").exists()
    assert (site / "assets" / "fonts" / "DejaVuSerif.ttf").exists()
    assert (site / ".nojekyll").exists()
    with zipfile.ZipFile(site / "solver.zip") as archive:
        names = archive.namelist()
    assert "solver/api_core.py" in names
    assert "solver/simplex.py" in names
    assert "solver/__init__.py" in names


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"\n{len(tests)} hosting tests passed.")
