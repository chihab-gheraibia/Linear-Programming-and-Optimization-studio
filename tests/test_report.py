"""Tests for the professional PDF, DOCX and LaTeX report builders."""

import io
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solver.examples import EXAMPLES
from solver.graphical import solve_graphical
from solver.parser import parse_lp
from solver.report import build_report, report_content, report_mimetype, tex_escape
from solver.report_pdf import page_count
from solver.simplex import solve


def furniture():
    """Return the solved furniture LP and its graphical payload."""
    lp = parse_lp(EXAMPLES["furniture"]["text"])
    result = solve(lp)
    return lp, result, solve_graphical(lp)


def test_content_has_every_section():
    """The assembled content covers model, solution, dual, ranges and Δ."""
    lp, result, graphical = furniture()
    content = report_content(lp, result=result, graphical=graphical, notes="Memo", lang="en")
    headings = [section["heading"] for section in content["sections"]]
    assert headings[0] == "Model"
    assert "Optimal solution" in headings
    assert "Final simplex tableau" in headings
    assert "Graphical solution" in headings
    assert "Duality" in headings
    assert "Sensitivity analysis" in headings
    assert any("Post-optimal" in heading for heading in headings)
    assert content["title"] == "LP Studio report"
    assert "Memo" in " ".join(content["sections"][0]["paragraphs"])


def test_pdf_is_vector_multipage_both_languages():
    """Each PDF is a valid multi-page vector document in FR and EN."""
    lp, result, graphical = furniture()
    for lang in ("fr", "en"):
        pdf = build_report(lp, "pdf", result=result, graphical=graphical, lang=lang)
        assert pdf.startswith(b"%PDF-")
        assert pdf.endswith(b"%%EOF\n")
        assert page_count(pdf) >= 3
        assert b"/Subtype /Image" not in pdf
        assert b" m\n" in pdf


def test_docx_is_a_real_editable_document():
    """The DOCX is a zip package with the title and real tables."""
    lp, result, graphical = furniture()
    data = build_report(lp, "docx", result=result, graphical=graphical, lang="fr")
    assert data.startswith(b"PK\x03\x04")
    package = zipfile.ZipFile(io.BytesIO(data))
    names = package.namelist()
    assert "word/document.xml" in names
    document = package.read("word/document.xml").decode("utf-8")
    assert "Rapport LP Studio" in document
    assert "<w:tbl>" in document
    assert "Résolution" in document or "graph" in document.lower() or "PDF" in document


def test_latex_source_is_balanced_and_complete():
    """The LaTeX file has balanced braces, longtables and math symbols."""
    lp, result, graphical = furniture()
    tex = build_report(lp, "tex", result=result, graphical=graphical, lang="fr")
    assert tex.startswith("\\documentclass")
    assert "\\begin{document}" in tex and "\\end{document}" in tex
    assert tex.count("{") == tex.count("}")
    assert tex.count("\\begin{longtable}") == tex.count("\\end{longtable}")
    assert tex.count("\\section*") == 7
    assert "$\\Delta$" in tex
    assert tex_escape("50% & #1_x") == r"50\% \& \#1\_x"


def test_languages_change_title_and_subtitle():
    """FR and EN reports are visibly different."""
    lp, result, graphical = furniture()
    french = report_content(lp, result=result, graphical=graphical, lang="fr")
    english = report_content(lp, result=result, graphical=graphical, lang="en")
    assert french["title"] != english["title"]
    assert french["subtitle"] != english["subtitle"]
    assert french["sections"][0]["heading"] == "Modèle"


def test_non_optimal_models_still_generate_reports():
    """An infeasible model produces a report that says so instead of crashing."""
    lp = parse_lp(EXAMPLES["td1_p2_ex3"]["text"])
    result = solve(lp)
    assert result.status == "infeasible"
    pdf = build_report(lp, "pdf", result=result, lang="en")
    assert pdf.startswith(b"%PDF-")
    content = report_content(lp, result=result, lang="en")
    joined = " ".join(" ".join(section["paragraphs"]) for section in content["sections"])
    assert "infeasible" in joined


def test_exports_cover_markdown_csv_json_and_vector_graph():
    """The extra export formats are complete and self-contained."""
    lp, result, graphical = furniture()
    markdown = build_report(lp, "md", result=result, graphical=graphical, lang="en")
    assert "# LP Studio report" in markdown
    assert "|" in markdown
    csv_data = build_report(lp, "csv", result=result, graphical=graphical, lang="en")
    assert "x1" in csv_data and "300" in csv_data
    import json
    payload = json.loads(build_report(lp, "json", result=result, graphical=graphical, lang="en"))
    assert payload["model"]["c"] == ["300", "200"]
    svg = build_report(lp, "svg", result=result, graphical=graphical, lang="en")
    assert svg.startswith("<svg") and "<polygon" in svg and "<line" in svg


def test_svg_is_standalone_and_uses_only_literal_colours():
    """The SVG parses as XML, carries its own metadata and five vertices."""
    lp, result, graphical = furniture()
    svg = build_report(lp, "svg", result=result, graphical=graphical, lang="en")
    root = ElementTree.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.get("width") == "720" and root.get("height") == "480"
    assert root.get("viewBox") == "0 0 720 480"
    assert root.find("{http://www.w3.org/2000/svg}title") is not None
    assert root.find("{http://www.w3.org/2000/svg}desc") is not None
    assert "var(" not in svg
    assert "stylesheet" not in svg.lower()
    assert 'class="axis"' in svg
    assert 'class="feasible-region"' in svg
    assert svg.count('class="graph-vertex') == 5
    assert 'font-family="DejaVu Sans, Arial, Helvetica, sans-serif"' in svg


def test_svg_and_png_need_exactly_two_variables():
    """A three-variable problem can never write an empty graph file."""
    lp = parse_lp(EXAMPLES["chapter4"]["text"])
    result = solve(lp)
    try:
        build_report(lp, "svg", result=result)
    except ValueError as error:
        assert "exactly 2 variables" in str(error)
    else:
        raise AssertionError("SVG export should reject a 3-variable model")
    from solver.api_core import ApiError, report_payload
    try:
        report_payload("png", {"text": EXAMPLES["chapter4"]["text"]})
    except ApiError as error:
        assert "exactly 2 variables" in error.message
    else:
        raise AssertionError("PNG export should reject a 3-variable model")


def test_png_is_2x_and_honours_transparency():
    """The PNG is a real 1440x960 image in opaque and transparent modes."""
    from PIL import Image
    lp, result, graphical = furniture()
    png = build_report(lp, "png", result=result, graphical=graphical, lang="en")
    assert png.startswith(b"\x89PNG")
    image = Image.open(io.BytesIO(png))
    assert image.size == (1440, 960)
    svg = build_report(lp, "svg", result=result, graphical=graphical, lang="en",
                       options={"transparent": True})
    assert 'class="background"' not in svg


def test_report_options_toggle_cover_toc_and_sections():
    """Options remove the cover/TOC and skip hidden sections."""
    lp, result, graphical = furniture()
    options = {"cover": False, "toc": False, "sections": {"dual": False},
               "colour_mode": "bw", "palette": "graphite", "font_size": 12}
    content = report_content(lp, result=result, graphical=graphical, lang="en",
                             options=options)
    headings = [section["key"] for section in content["sections"]]
    assert "dual" not in headings
    assert content["toc"] is False
    assert content["options"].colour_mode == "bw"
    pdf = build_report(lp, "pdf", result=result, graphical=graphical, lang="en",
                       options=options)
    assert pdf.startswith(b"%PDF-")


def test_model_text_never_prints_a_one_coefficient():
    """A coefficient of one is written as 'x1', not '1x1'."""
    lp = parse_lp("Max z = x1 + x2\nx1 + x2 <= 4")
    rendered = lp.to_text()
    assert "1x1" not in rendered and "1x2" not in rendered
    assert "Max z = x1 + x2" in rendered
    assert "x1 + x2 ≤ 4" in rendered


def test_api_report_endpoints():
    """The download routes send the right MIME type and file name."""
    from app import create_app
    client = create_app().test_client()
    formats = (
        ("pdf", b"%PDF-"), ("docx", b"PK\x03\x04"), ("tex", b"\\documentclass"),
        ("md", b"# "), ("csv", b"Decision"), ("json", b"{"), ("svg", b"<svg"),
        ("png", b"\x89PNG"),
    )
    for fmt, prefix in formats:
        response = client.post(f"/api/report/{fmt}", json={
            "text": EXAMPLES["furniture"]["text"], "lang": "en", "notes": "API test",
        })
        assert response.status_code == 200, fmt
        assert response.data.startswith(prefix), fmt
        mimetype, extension = report_mimetype(fmt)
        assert response.headers["Content-Type"].startswith(mimetype)
        assert response.headers["Content-Disposition"].endswith(f".{extension}")



if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"\n{len(tests)} report tests passed.")
