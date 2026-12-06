"""Professional reports for a solved model: PDF, DOCX and LaTeX.

The three formats share one ``content`` dictionary built by :func:`report_content`.
The PDF is drawn with ReportLab (vector tables, no raster images), the DOCX is
built with python-docx and the LaTeX file is plain ``article`` source that
compiles with the standard TeX Live packages.  Nothing is re-computed here:
the solver result, the dual, the sensitivity payload and the post-optimal
derivations are passed in already exact.
"""

from dataclasses import dataclass
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from . import report_pdf as pdf_support
from .dual import dual_solution
from .model import fmt
from .postoptimal import all_derivations
from .sensitivity import sensitivity_report
from .simplex import solve


LABELS = {
    "fr": {
        "title": "Rapport LP Studio",
        "subtitle": "Modélisation, résolution exacte et analyse post-optimale",
        "language": "Langue",
        "generated": "Généré le",
        "model": "Modèle",
        "notes": "Notes du problème",
        "solution": "Solution optimale",
        "status": "Statut",
        "objective": "Valeur de la fonction objectif",
        "variables": "Variables de décision",
        "variable": "Variable",
        "exact": "Valeur exacte",
        "decimal": "Valeur décimale",
        "iterations": "Itérations du simplexe",
        "simplex": "Tableau final du simplexe",
        "basis": "Base",
        "cb": "Cb",
        "rhs": "b",
        "zj": "Zj",
        "delta": "Cj−Zj",
        "graph": "Résolution graphique",
        "vertex": "Sommet",
        "x_coordinate": "x1",
        "y_coordinate": "x2",
        "z_value": "z",
        "dual": "Dualité",
        "dual_problem": "Problème dual",
        "dual_solution": "Solution duale",
        "y_variable": "Variable duale",
        "shadow": "Prix d'ombre",
        "sensitivity": "Analyse de sensibilité",
        "cost_ranges": "Plages d'optimalité des coefficients cⱼ",
        "rhs_ranges": "Plages de validité des seconds membres bᵢ",
        "name": "Nom",
        "current": "Actuel",
        "lower": "Borne inf.",
        "upper": "Borne sup.",
        "z_min": "Z min",
        "z_max": "Z max",
        "state": "État",
        "postoptimal": "Analyse post-optimale (méthode du cours)",
        "cost_derivations": "Coefficients de l'objectif",
        "rhs_derivations": "Seconds membres",
        "inequalities": "Inéquations en Δ",
        "conclusion": "Conclusion",
        "no_optimal": "Aucune analyse post-optimale : la solution n'est pas optimale.",
        "missing_reportlab": "ReportLab n'est pas installé : impossible de générer le PDF.",
        "missing_docx": "python-docx n'est pas installé : impossible de générer le DOCX.",
        "footer": "LP Studio — rapport généré automatiquement, aucune solution n'est recalculée.",
        "status_optimal": "optimale",
        "status_infeasible": "irréalisable",
        "status_unbounded": "non bornée",
        "yes": "oui",
        "no": "non",
    },
    "en": {
        "title": "LP Studio report",
        "subtitle": "Modeling, exact solving and post-optimal analysis",
        "language": "Language",
        "generated": "Generated on",
        "model": "Model",
        "notes": "Problem notes",
        "solution": "Optimal solution",
        "status": "Status",
        "objective": "Objective value",
        "variables": "Decision variables",
        "variable": "Variable",
        "exact": "Exact value",
        "decimal": "Decimal value",
        "iterations": "Simplex iterations",
        "simplex": "Final simplex tableau",
        "basis": "Basis",
        "cb": "Cb",
        "rhs": "b",
        "zj": "Zj",
        "delta": "Cj−Zj",
        "graph": "Graphical solution",
        "vertex": "Vertex",
        "x_coordinate": "x1",
        "y_coordinate": "x2",
        "z_value": "z",
        "dual": "Duality",
        "dual_problem": "Dual problem",
        "dual_solution": "Dual solution",
        "y_variable": "Dual variable",
        "shadow": "Shadow price",
        "sensitivity": "Sensitivity analysis",
        "cost_ranges": "Optimality ranges for objective coefficients cⱼ",
        "rhs_ranges": "Validity ranges for right-hand sides bᵢ",
        "name": "Name",
        "current": "Current",
        "lower": "Lower",
        "upper": "Upper",
        "z_min": "Z min",
        "z_max": "Z max",
        "state": "State",
        "postoptimal": "Post-optimal analysis (course method)",
        "cost_derivations": "Objective coefficients",
        "rhs_derivations": "Right-hand sides",
        "inequalities": "Inequalities in Δ",
        "conclusion": "Conclusion",
        "no_optimal": "No post-optimal analysis: the solution is not optimal.",
        "missing_reportlab": "ReportLab is not installed, so the PDF cannot be generated.",
        "missing_docx": "python-docx is not installed, so the DOCX cannot be generated.",
        "footer": "LP Studio — automatically generated report; no solution is recomputed.",
        "status_optimal": "optimal",
        "status_infeasible": "infeasible",
        "status_unbounded": "unbounded",
        "yes": "yes",
        "no": "no",
    },
}


class ReportDependencyError(RuntimeError):
    """A clear, localized error when an optional report dependency is missing."""


def decimal(value):
    """Format a float with at most six digits, or keep None."""
    if value is None:
        return "—"
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def text(value):
    """Render an exact or optional value as a string."""
    return "—" if value is None else str(value)


def status_word(status, labels):
    """Translate a solver status into the report language."""
    return labels.get(f"status_{status}", status)


def section(heading, paragraphs=None, code=None, tables=None, graph=None,
            page_break=False):
    """Build one renderer-independent report section."""
    return {
        "heading": heading,
        "paragraphs": [item for item in (paragraphs or []) if item],
        "code": code,
        "tables": tables or [],
        "graph": graph,
        "page_break": page_break,
    }


def table(caption, header, rows, numeric=True):
    """Build one renderer-independent table."""
    return {"caption": caption, "header": header, "rows": rows, "numeric": numeric}


def model_section(lp, notes, labels):
    """Describe the model and any notes typed by the student."""
    paragraphs = [f"{labels['notes']}: {notes}"] if notes else []
    return section(labels["model"], paragraphs=paragraphs, code=lp.to_dict()["text"])


def solution_section(result, lp, labels):
    """Show the status, the objective and the decision variables."""
    if result.status != "optimal":
        paragraph = f"{labels['status']}: {status_word(result.status, labels)}."
        return section(labels["solution"], paragraphs=[paragraph])
    z = f"{fmt(result.z)} ({decimal(float(result.z))})"
    flags = []
    if result.multiple_optima:
        flags.append("multiple optima")
    if result.degenerate:
        flags.append("degenerate")
    paragraphs = [
        f"{labels['status']}: {status_word(result.status, labels)}.",
        f"{labels['objective']}: z = {z}.",
        f"{labels['iterations']}: {len(result.steps) - 1}.",
    ]
    if flags:
        paragraphs.append("Flags: " + ", ".join(flags) + ".")
    rows = [[name, fmt(result.x[index]), decimal(float(result.x[index]))]
            for index, name in enumerate(lp.var_names)]
    variables = table(labels["variables"],
                      [labels["variable"], labels["exact"], labels["decimal"]], rows)
    return section(labels["solution"], paragraphs=paragraphs, tables=[variables])


def simplex_section(result, labels):
    """Show the final tableau, whose rows already read like the course."""
    if result.status != "optimal" or not result.steps:
        return section(labels["simplex"], paragraphs=[labels["no_optimal"]],
                       page_break=True)
    step = result.steps[-1]
    header = [labels["basis"], labels["cb"], *step["col_names"], labels["rhs"]]
    rows = [[basis, cb, *values, rhs] for basis, cb, values, rhs in zip(
        step["basis"], step["cb"], step["rows"], step["b"])]
    rows.append([labels["zj"], "", *step["zj"], step["z"]])
    rows.append([labels["delta"], "", *step["delta"], ""])
    final = table(None, header, rows)
    paragraph = f"{labels['iterations']}: {max(len(result.steps) - 1, 0)}."
    return section(labels["simplex"], paragraphs=[paragraph], tables=[final],
                   page_break=True)


def graph_section(graphical, labels):
    """Return the vector graph and its vertices for two-variable models."""
    if not graphical or not graphical.get("polygon"):
        return None
    rows = [[f"({point['x_text']}; {point['y_text']})", point["z_text"],
             labels["yes"] if point["optimal"] else labels["no"]]
            for point in graphical["polygon"]]
    vertices = table(labels["vertex"],
                     [f"({labels['x_coordinate']}; {labels['y_coordinate']})",
                      labels["z_value"], labels["status"]], rows, numeric=False)
    return section(labels["graph"], tables=[vertices], graph=graphical)


def dual_section(info, labels, primal_z=None):
    """Describe the dual problem, its solution and the shadow prices."""
    if not info:
        return None
    dual = info["dual"]
    paragraphs = []
    if info.get("w") is not None:
        matches = primal_z is not None and info.get("w") == primal_z
        paragraphs.append(f"w = {text(info['w'])} (strong duality: "
                          f"{labels['yes'] if matches else labels['no']}).")
    y = info.get("y")
    tables = []
    if y is not None:
        rows = [[f"y{index + 1}", text(value)] for index, value in enumerate(y)]
        tables.append(table(labels["dual_solution"], [labels["y_variable"], labels["exact"]], rows))
    prices = info.get("shadow_prices") or []
    if prices:
        rows = [[f"b{index + 1}", text(value)] for index, value in enumerate(prices)]
        tables.append(table(labels["shadow"], [labels["name"], labels["exact"]], rows))
    return section(labels["dual"], paragraphs=paragraphs, code=dual.to_text(),
                   tables=tables)


def sensitivity_section(report, labels):
    """Tabulate the optimality and validity ranges."""
    if not report:
        return None
    cost_rows = [[row["name"], text(row["current"]), text(row["lower"]), text(row["upper"]),
                  text(row["z_min"]), text(row["z_max"])]
                 for row in report["objective"]]
    rhs_rows = [[row["name"], text(row["current"]), text(row["lower"]), text(row["upper"]),
                 text(row["shadow_price"]), row["state"], text(row["z_min"]), text(row["z_max"])]
                for row in report["rhs"]]
    cost = table(labels["cost_ranges"],
                 [labels["name"], labels["current"], labels["lower"], labels["upper"],
                  labels["z_min"], labels["z_max"]], cost_rows)
    rhs = table(labels["rhs_ranges"],
                [labels["name"], labels["current"], labels["lower"], labels["upper"],
                 labels["shadow"], labels["state"], labels["z_min"], labels["z_max"]], rhs_rows)
    return section(labels["sensitivity"], tables=[cost, rhs])


def derivation_paragraphs(payload, lang, labels):
    """Turn one post-optimal derivation into report paragraphs."""
    sentence = payload["sentence"] if lang in ("fr", "en") else payload["sentence_fr"]
    paragraphs = [
        f"{payload['label']} — {payload['name']}: "
        f"Δ ∈ {range_text(payload['delta_min'], payload['delta_max'])}; "
        f"value ∈ {range_text(*value_range(payload))}; "
        f"Z(Δ) = {payload['z_expression']}.",
        f"{labels['inequalities']}:",
    ]
    paragraphs.extend(f"  - {item['text']}" for item in payload["inequalities"])
    paragraphs.append(f"{labels['conclusion']}: {sentence}")
    return paragraphs


def value_range(payload):
    """Return the value interval shown next to Δ for one derivation."""
    if payload["kind"] == "cost":
        return payload["coef_range"]
    return payload["rhs_domain"]


def range_text(lower, upper):
    """Format an interval with infinity endpoints."""
    left = "−∞" if lower is None else lower
    right = "+∞" if upper is None else upper
    return f"[{left} ; {right}]"


def postoptimal_section(data, lang, labels):
    """Describe the Chapter 4 derivations for both coefficient families."""
    if not data or data.get("status") != "optimal":
        return section(labels["postoptimal"], paragraphs=[labels["no_optimal"]],
                       page_break=True)
    paragraphs = [f"{labels['cost_derivations']}:"]
    for payload in data["objective"]:
        paragraphs.extend(derivation_paragraphs(payload, lang, labels))
    paragraphs.append(f"{labels['rhs_derivations']}:")
    for payload in data["rhs"]:
        paragraphs.extend(derivation_paragraphs(payload, lang, labels))
    return section(labels["postoptimal"], paragraphs=paragraphs, page_break=True)


def report_content(lp, result=None, dual_info=None, sensitivity=None,
                   postoptimal=None, graphical=None, notes="", lang="fr", title=None):
    """Assemble every report section once, for all three renderers."""
    lang = lang if lang in LABELS else "fr"
    labels = LABELS[lang]
    result = result or solve(lp)
    optimal = result.status == "optimal"
    if optimal:
        dual_info = dual_info if dual_info is not None else dual_solution(lp, result)
        sensitivity = sensitivity if sensitivity is not None else sensitivity_report(lp, result)
        postoptimal = postoptimal if postoptimal is not None else all_derivations(lp, result, lang)
    else:
        dual_info = sensitivity = postoptimal = None
    sections = [model_section(lp, notes, labels), solution_section(result, lp, labels),
                simplex_section(result, labels)]
    graph = graph_section(graphical, labels)
    if graph:
        sections.append(graph)
    for optional in (dual_section(dual_info, labels, result.z),
                     sensitivity_section(sensitivity, labels),
                     postoptimal_section(postoptimal, lang, labels)):
        if optional:
            sections.append(optional)
    return {
        "title": title or labels["title"],
        "subtitle": labels["subtitle"],
        "language": lang,
        "meta": [f"{labels['language']}: {'Français' if lang == 'fr' else 'English'}",
                 f"{labels['generated']}: {date.today().isoformat()}"],
        "footer": labels["footer"],
        "sections": sections,
    }


def _require_pdf(lang):
    """Raise a friendly error when ReportLab or a Unicode font is missing."""
    if pdf_support._IMPORT_ERROR is not None:
        raise ReportDependencyError(LABELS[lang]["missing_reportlab"])
    path, name = pdf_support._find_font(lang)
    pdf_support.check_glyphs(path, lang)
    return pdf_support._register_font(path, name)


def _pdf_styles(font):
    """Build the report styles from the shared teal ReportLab styles."""
    return pdf_support._styles(font)


def _pdf_table(spec, styles):
    """Draw one table with a repeated header and a teal header row."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, TableStyle

    width = pdf_support.A4[0] - 36 * mm
    count = len(spec["header"])
    first = min(70, width * 0.28)
    others = (width - first) / max(count - 1, 1)
    data = [spec["header"]] + spec["rows"]
    table = LongTable(data, colWidths=[first] + [others] * (count - 1), repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), styles["small"].fontName),
        ("FONTSIZE", (0, 0), (-1, -1), 6.4),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cfe1dc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#e6f1ee")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if spec["numeric"]:
        style.append(("ALIGN", (1, 1), (-1, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    return table


def _pdf_decorate(canvas, doc, content, font):
    """Draw the running title and page number."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    canvas.setPageCompression(0)
    canvas.saveState()
    canvas.setFont(font, 7)
    canvas.setFillColor(colors.HexColor("#4d6a66"))
    canvas.drawString(18 * mm, A4[1] - 12 * mm, content["title"])
    canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, str(doc.page))
    canvas.setStrokeColor(colors.HexColor("#cfe1dc"))
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.restoreState()


def render_pdf(content):
    """Return the complete report as vector PDF bytes."""
    lang = content["language"]
    font = _require_pdf(lang)
    styles = _pdf_styles(font)
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        PageBreak, Paragraph, SimpleDocTemplate, Spacer,
    )

    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=pdf_support.A4, leftMargin=18 * mm,
                                 rightMargin=18 * mm, topMargin=20 * mm,
                                 bottomMargin=18 * mm, title=content["title"])
    story = [Paragraph(escape(content["title"]), styles["title"]),
             Paragraph(escape(content["subtitle"]), styles["subtitle"]),
             Paragraph(escape(" · ".join(content["meta"])), styles["small"]),
             Spacer(1, 8)]
    for item in content["sections"]:
        if item["page_break"]:
            story.append(PageBreak())
        story.append(Paragraph(escape(item["heading"]), styles["heading"]))
        for paragraph in item["paragraphs"]:
            story.append(Paragraph(escape(paragraph), styles["body"]))
        if item["code"]:
            story.append(Paragraph(escape(item["code"]).replace("\n", "<br/>"),
                                   styles["code"]))
        for spec in item["tables"]:
            if spec["caption"]:
                story.append(Paragraph(escape(spec["caption"]), styles["small"]))
            story.append(_pdf_table(spec, styles))
            story.append(Spacer(1, 8))
        if item["graph"]:
            story.append(pdf_support.GraphFlowable(item["graph"], font,
                                                   {"graph": LABELS[lang]["graph"]}))
            story.append(Spacer(1, 6))
    document.build(story,
                   onFirstPage=lambda canvas, doc: _pdf_decorate(canvas, doc, content, font),
                   onLaterPages=lambda canvas, doc: _pdf_decorate(canvas, doc, content, font))
    return buffer.getvalue()


def _docx_document():
    """Import python-docx lazily so the solver keeps working without it."""
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm, Pt
    except ImportError as error:
        raise ReportDependencyError(LABELS["en"]["missing_docx"]) from error
    return Document, WD_ALIGN_PARAGRAPH, Cm, Pt


def _docx_table(document, spec):
    """Add one grid table and mark the header row bold."""
    from docx.shared import Pt
    table = document.add_table(rows=1, cols=len(spec["header"]))
    table.style = "Table Grid"
    for index, label in enumerate(spec["header"]):
        cell = table.rows[0].cells[index]
        cell.text = str(label)
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)
    for row in spec["rows"]:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value)
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
    return table


def render_docx(content):
    """Return the complete report as a DOCX file in memory."""
    Document, WD_ALIGN_PARAGRAPH, Cm, Pt = _docx_document()
    document = Document()
    for section in document.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    title = document.add_heading(content["title"], level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = document.add_paragraph(content["subtitle"])
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta = document.add_paragraph(" · ".join(content["meta"]))
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for item in content["sections"]:
        if item["page_break"]:
            document.add_page_break()
        document.add_heading(item["heading"], level=1)
        for paragraph in item["paragraphs"]:
            document.add_paragraph(paragraph)
        if item["code"]:
            code = document.add_paragraph()
            run = code.add_run(item["code"])
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        for spec in item["tables"]:
            if spec["caption"]:
                document.add_paragraph(spec["caption"])
            _docx_table(document, spec)
            document.add_paragraph()
        if item["graph"]:
            document.add_paragraph(LABELS[content["language"]]["graph"] +
                                   " — see the PDF export for the vector drawing.")
    document.add_paragraph(content["footer"])
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


TEX_REPLACEMENTS = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}", "≤": r"$\le$", "≥": r"$\ge$", "Δ": r"$\Delta$",
    "∞": r"$\infty$", "ⱼ": r"$_j$", "ᵢ": r"$_i$", "−": r"$-$", "→": r"$\to$",
}


def tex_escape(value):
    """Escape a plain string for LaTeX while keeping course symbols readable."""
    return "".join(TEX_REPLACEMENTS.get(character, character) for character in str(value))


def _tex_table(spec):
    """Render one table as a longtable with a repeated header."""
    count = len(spec["header"])
    columns = "l" + "r" * (count - 1) if spec["numeric"] else "l" * count
    lines = [r"\begin{longtable}{" + columns + "}", r"\toprule",
             " & ".join(tex_escape(item) for item in spec["header"]) + r" \\",
             r"\midrule", r"\endhead"]
    for row in spec["rows"]:
        lines.append(" & ".join(tex_escape(item) for item in row) + r" \\")
    lines.extend([r"\bottomrule", r"\end{longtable}"])
    return "\n".join(lines)


def render_latex(content):
    """Return a self-contained LaTeX article as UTF-8 text."""
    lines = [
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage{lmodern}",
        r"\usepackage[margin=2cm]{geometry}",
        r"\usepackage{booktabs}",
        r"\usepackage{longtable}",
        r"\usepackage{amsmath}",
        r"\usepackage{xcolor}",
        r"\usepackage{hyperref}",
        r"\definecolor{lpstudio}{HTML}{0F766E}",
        r"\title{" + tex_escape(content["title"]) + "}",
        r"\author{LP Studio}",
        r"\date{" + tex_escape(content["meta"][-1]) + "}",
        r"\begin{document}",
        r"\maketitle",
        r"\begin{center}\textit{" + tex_escape(content["subtitle"]) + r"}\end{center}",
        r"\tableofcontents",
        r"\newpage",
    ]
    for item in content["sections"]:
        if item["page_break"]:
            lines.append(r"\clearpage")
        lines.append(r"\section*{" + tex_escape(item["heading"]) + "}")
        lines.append(r"\addcontentsline{toc}{section}{" + tex_escape(item["heading"]) + "}")
        for paragraph in item["paragraphs"]:
            lines.append(tex_escape(paragraph) + "\n")
        if item["code"]:
            lines.extend([r"\begin{verbatim}", item["code"], r"\end{verbatim}"])
        for spec in item["tables"]:
            if spec["caption"]:
                lines.append(r"\textbf{" + tex_escape(spec["caption"]) + "}\\")
            lines.append(_tex_table(spec))
            lines.append("")
        if item["graph"]:
            lines.append(r"\emph{" + tex_escape(LABELS[content["language"]]["graph"]) +
                         r" --- see the PDF export for the vector drawing.}")
    lines.extend([r"\vfill", r"\footnotesize{" + tex_escape(content["footer"]) + "}",
                  r"\end{document}", ""])
    return "\n".join(lines)


def build_report(lp, fmt="pdf", result=None, notes="", lang="fr", title=None,
                 dual_info=None, sensitivity=None, postoptimal=None, graphical=None):
    """Build one report in ``pdf``, ``docx`` or ``tex`` format."""
    content = report_content(lp, result=result, dual_info=dual_info,
                             sensitivity=sensitivity, postoptimal=postoptimal,
                             graphical=graphical, notes=notes, lang=lang, title=title)
    if fmt == "pdf":
        return render_pdf(content)
    if fmt == "docx":
        return render_docx(content)
    if fmt in ("tex", "latex"):
        return render_latex(content)
    raise ValueError("fmt must be 'pdf', 'docx' or 'tex'.")


def report_mimetype(fmt):
    """Return the MIME type and file extension of one report format."""
    return {
        "pdf": ("application/pdf", "pdf"),
        "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
        "tex": ("application/x-tex", "tex"),
        "latex": ("application/x-tex", "tex"),
    }[fmt]
