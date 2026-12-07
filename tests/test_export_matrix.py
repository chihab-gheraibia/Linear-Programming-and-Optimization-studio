"""Audit every export on both the core API and the Flask download routes."""

import io
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from solver.api_core import REPORT_FORMATS, report_payload  # noqa: E402
from solver.examples import EXAMPLES  # noqa: E402
from solver.report import report_mimetype  # noqa: E402


CASES = {
    "pdf": (b"%PDF-", b"%%EOF"),
    "docx": (b"PK\x03\x04", None),
    "tex": (b"\\documentclass", b"\\end{document}"),
    "latex": (b"\\documentclass", b"\\end{document}"),
    "md": (b"# ", b"## "),
    "markdown": (b"# ", b"## "),
    "csv": (b"Decision", b","),
    "json": (b"{", b"}"),
    "html": (b"<!DOCTYPE html>", b"</html>"),
    "svg": (b"<svg", b"</svg>"),
    "png": (b"\x89PNG\r\n\x1a\n", None),
}


def check_export(fmt, data):
    """Validate one format from the core API and from Flask."""
    prefix, suffix = CASES[fmt]
    report, mimetype, filename = report_payload(fmt, data)
    assert report.startswith(prefix), fmt
    if suffix:
        assert suffix in report, fmt
    expected_mimetype, extension = report_mimetype(fmt)
    assert mimetype == expected_mimetype, fmt
    assert filename.startswith("lpstudio_") and filename.endswith(f".{extension}"), fmt

    if fmt == "docx":
        with zipfile.ZipFile(io.BytesIO(report)) as archive:
            assert "word/document.xml" in archive.namelist()
    elif fmt == "json":
        payload = json.loads(report)
        assert "model" in payload and "result" in payload
    elif fmt in ("svg",):
        root = ElementTree.fromstring(report)
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert "var(" not in report.decode("utf-8")
    elif fmt == "png":
        from PIL import Image
        image = Image.open(io.BytesIO(report))
        assert image.size == (1440, 960)
    elif fmt == "html":
        text = report.decode("utf-8")
        assert "@page" in text and "<table" in text and "<svg" in text
    elif fmt == "csv":
        assert report.count(b"\n") > 2
    elif fmt in ("md", "markdown"):
        assert b"|" in report and b"z" in report

    from app import create_app
    response = create_app().test_client().post(
        f"/api/report/{fmt}",
        json={**data, "lang": "en", "notes": "Export audit"},
    )
    assert response.status_code == 200, fmt
    assert response.data.startswith(prefix), fmt
    if suffix:
        assert suffix in response.data, fmt
    assert response.headers["Content-Type"].startswith(expected_mimetype)
    assert response.headers["Content-Disposition"].endswith(f".{extension}")


def test_every_export_format_on_core_and_flask():
    """The static worker and Flask use the same report builder, format by format."""
    data = {"text": EXAMPLES["furniture"]["text"], "title": "Export audit",
            "lang": "en", "options": {"transparent": False}}
    for fmt in REPORT_FORMATS:
        check_export(fmt, data)


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"\n{len(tests)} export matrix tests passed.")
