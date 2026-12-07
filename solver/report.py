"""Professional reports for a solved model: PDF, DOCX, LaTeX and more.

One renderer-independent ``content`` dictionary is built by :func:`report_content`
and then handed to the PDF, DOCX, LaTeX, Markdown or CSV renderer.  Nothing is
recomputed here: the solver result, the dual, the sensitivity payload and the
post-optimal derivations arrive already exact, so the report always agrees with
what the interface shows.

The PDF is drawn with ReportLab and the bundled DejaVu fonts (serif body, sans
headings, mono matrices) so that ``Δ ≤ ≥ ∈ ∞ ⇔ α β λ`` render on any machine.
"""

from dataclasses import dataclass, field
from datetime import date
from io import BytesIO
import csv
import json
import re
from xml.sax.saxutils import escape

from . import report_pdf as pdf_support
from .dual import dual_solution
from .model import F, fmt
from .postoptimal import all_derivations, derivation_latex, derivation_text
from .sensitivity import sensitivity_report
from .simplex import solve


LABELS = {
    "fr": {
        "title": "Rapport LP Studio",
        "subtitle": "Modélisation, résolution exacte et analyse post-optimale",
        "language": "Langue", "generated": "Généré le", "model": "Modèle",
        "notes": "Notes du problème", "solution": "Solution optimale",
        "status": "Statut", "objective": "Valeur de la fonction objectif",
        "variables": "Variables de décision", "variable": "Variable",
        "exact": "Valeur exacte", "decimal": "Valeur décimale",
        "iterations": "Itérations du simplexe", "simplex": "Tableau final du simplexe",
        "simplex_all": "Tableaux du simplexe", "basis": "Base", "cb": "Cb",
        "rhs": "b", "zj": "Zj", "delta": "Cj−Zj", "graph": "Résolution graphique",
        "vertex": "Sommet", "x_coordinate": "x1", "y_coordinate": "x2",
        "z_value": "z", "dual": "Dualité", "dual_problem": "Problème dual",
        "dual_solution": "Solution duale", "y_variable": "Variable duale",
        "shadow": "Prix d'ombre", "sensitivity": "Analyse de sensibilité",
        "cost_ranges": "Plages d'optimalité des coefficients cⱼ",
        "rhs_ranges": "Plages de validité des seconds membres bᵢ",
        "name": "Nom", "current": "Actuel", "lower": "Borne inf.",
        "upper": "Borne sup.", "z_min": "Z min", "z_max": "Z max",
        "state": "État", "postoptimal": "Analyse post-optimale (méthode du cours)",
        "cost_derivations": "Coefficients de l'objectif",
        "rhs_derivations": "Seconds membres", "inequalities": "Inéquations en Δ",
        "conclusion": "Conclusion",
        "no_optimal": "Aucune analyse post-optimale : la solution n'est pas optimale.",
        "missing_reportlab": "ReportLab n'est pas installé : impossible de générer le PDF.",
        "missing_docx": "python-docx n'est pas installé : impossible de générer le DOCX.",
        "footer": "LP Studio — rapport généré automatiquement, aucune solution n'est recalculée.",
        "status_optimal": "optimale", "status_infeasible": "irréalisable",
        "status_unbounded": "non bornée", "yes": "oui", "no": "non",
        "contents": "Table des matières", "cover": "Page de garde",
        "author": "Auteur", "institution": "Institution / cours",
        "date": "Date", "paper": "Format", "font_size": "Taille de police",
        "colour_mode": "Couleur", "colour": "Couleur", "bw": "Noir et blanc",
        "key_results": "Résultats clés", "solution_vector": "Vecteur solution",
        "binding": "Contraintes saturées", "none": "aucune",
        "figure": "Figure", "table": "Tableau", "caption_model": "Modèle mathématique",
        "appendix": "Annexe", "input_data": "Données d'entrée",
        "engine_notes": "Notes du moteur", "version": "Version de l'application",
        "statement": "Énoncé", "modeling": "Modélisation",
        "interpretation": "Interprétation", "generated_with": "Généré avec LP Studio",
        "entering": "Entrante", "leaving": "Sortante", "page": "Page",
        "objective_short": "Objectif", "flags": "Remarques",
        "dual_strong": "dualité forte vérifiée", "dual_not_strong": "dualité forte non vérifiée",
        "no_table": "Aucun tableau.", "warning": "Attention",
        "callout_key": "Résultat clé", "callout_interp": "Interprétation",
    },
    "en": {
        "title": "LP Studio report",
        "subtitle": "Modeling, exact solving and post-optimal analysis",
        "language": "Language", "generated": "Generated on", "model": "Model",
        "notes": "Problem notes", "solution": "Optimal solution",
        "status": "Status", "objective": "Objective value",
        "variables": "Decision variables", "variable": "Variable",
        "exact": "Exact value", "decimal": "Decimal value",
        "iterations": "Simplex iterations", "simplex": "Final simplex tableau",
        "simplex_all": "Simplex tableaux", "basis": "Basis", "cb": "Cb",
        "rhs": "b", "zj": "Zj", "delta": "Cj−Zj", "graph": "Graphical solution",
        "vertex": "Vertex", "x_coordinate": "x1", "y_coordinate": "x2",
        "z_value": "z", "dual": "Duality", "dual_problem": "Dual problem",
        "dual_solution": "Dual solution", "y_variable": "Dual variable",
        "shadow": "Shadow price", "sensitivity": "Sensitivity analysis",
        "cost_ranges": "Optimality ranges for objective coefficients cⱼ",
        "rhs_ranges": "Validity ranges for right-hand sides bᵢ",
        "name": "Name", "current": "Current", "lower": "Lower",
        "upper": "Upper", "z_min": "Z min", "z_max": "Z max",
        "state": "State", "postoptimal": "Post-optimal analysis (course method)",
        "cost_derivations": "Objective coefficients",
        "rhs_derivations": "Right-hand sides", "inequalities": "Inequalities in Δ",
        "conclusion": "Conclusion",
        "no_optimal": "No post-optimal analysis: the solution is not optimal.",
        "missing_reportlab": "ReportLab is not installed, so the PDF cannot be generated.",
        "missing_docx": "python-docx is not installed, so the DOCX cannot be generated.",
        "footer": "LP Studio — automatically generated report; no solution is recomputed.",
        "status_optimal": "optimal", "status_infeasible": "infeasible",
        "status_unbounded": "unbounded", "yes": "yes", "no": "no",
        "contents": "Table of contents", "cover": "Cover page",
        "author": "Author", "institution": "Institution / course",
        "date": "Date", "paper": "Paper", "font_size": "Font size",
        "colour_mode": "Colour", "colour": "Colour", "bw": "Black & white",
        "key_results": "Key results", "solution_vector": "Solution vector",
        "binding": "Binding constraints", "none": "none",
        "figure": "Figure", "table": "Table", "caption_model": "Mathematical model",
        "appendix": "Appendix", "input_data": "Input data",
        "engine_notes": "Engine notes", "version": "Application version",
        "statement": "Statement", "modeling": "Modeling",
        "interpretation": "Interpretation", "generated_with": "Generated with LP Studio",
        "entering": "Entering", "leaving": "Leaving", "page": "Page",
        "objective_short": "Objective", "flags": "Flags",
        "dual_strong": "strong duality verified", "dual_not_strong": "strong duality not verified",
        "no_table": "No table.", "warning": "Warning",
        "callout_key": "Key result", "callout_interp": "Interpretation",
    },
}

SECTION_KEYS = ["model", "solution", "simplex", "graph", "dual",
                "sensitivity", "postoptimal"]

ACCENTS = {
    "teal": ("#0f766e", "#0d9488", "#e3f3f0"),
    "indigo": ("#4338ca", "#4f46e5", "#e7e9fb"),
    "amber": ("#92400e", "#b45309", "#fdf0dc"),
    "rose": ("#9f1239", "#be123c", "#fce7ec"),
    "graphite": ("#374151", "#4b5563", "#ecedef"),
}

OKABE_ITO = ["#0072b2", "#e69f00", "#009e73", "#cc79a7", "#56b4e9", "#d55e00"]


class ReportDependencyError(RuntimeError):
    """A clear, localized error when an optional report dependency is missing."""


@dataclass
class ReportOptions:
    """Every choice offered by the report dialog, with safe defaults."""

    title: str | None = None
    subtitle: str | None = None
    author: str = ""
    institution: str = ""
    date: str = field(default_factory=lambda: date.today().isoformat())
    language: str = "fr"
    paper: str = "A4"
    font_size: int = 11
    colour_mode: str = "colour"
    palette: str = "teal"
    cover: bool = True
    toc: bool = True
    iterations: str = "final"
    sections: dict = field(default_factory=lambda: {key: True for key in SECTION_KEYS})
    footer: bool = True
    transparent: bool = False

    def normalised(self):
        """Clamp every field to a value a renderer can trust."""
        self.language = self.language if self.language in LABELS else "fr"
        self.paper = "Letter" if str(self.paper).lower() == "letter" else "A4"
        self.font_size = self.font_size if self.font_size in (10, 11, 12) else 11
        self.colour_mode = "bw" if str(self.colour_mode).lower() in ("bw", "mono", "grayscale") else "colour"
        self.palette = self.palette if self.palette in ACCENTS else "teal"
        self.iterations = "all" if self.iterations == "all" else "final"
        self.transparent = bool(self.transparent)
        self.date = str(self.date or date.today().isoformat())[:40]
        merged = {key: True for key in SECTION_KEYS}
        if isinstance(self.sections, dict):
            merged.update({key: bool(value) for key, value in self.sections.items() if key in merged})
        self.sections = merged
        return self


def normalise_options(options, lang="fr"):
    """Turn an API dictionary into a :class:`ReportOptions`."""
    if isinstance(options, ReportOptions):
        base = options
    else:
        data = dict(options or {})
        data.setdefault("language", lang)
        allowed = {field.name for field in ReportOptions.__dataclass_fields__.values()}
        base = ReportOptions(**{key: value for key, value in data.items() if key in allowed})
    base.language = base.language or lang
    return base.normalised()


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


def section(key, heading, paragraphs=None, code=None, tables=None, graph=None,
            page_break=False, model_rows=None):
    """Build one renderer-independent report section."""
    return {
        "key": key, "heading": heading,
        "paragraphs": [item for item in (paragraphs or []) if item],
        "code": code, "tables": tables or [], "graph": graph,
        "model_rows": model_rows, "page_break": page_break,
    }


def table(caption, header, rows, numeric=True):
    """Build one renderer-independent table."""
    return {"caption": caption, "header": header, "rows": rows, "numeric": numeric}


def _rich_name(name):
    """Italicise a variable and turn a trailing index into a subscript."""
    match = re.match(r"^(.*?)(\d+)$", str(name))
    if match and match.group(1):
        return f"<i>{escape(match.group(1))}</i><sub>{escape(match.group(2))}</sub>"
    return f"<i>{escape(str(name))}</i>"


def algebra_markup(coeffs, names):
    """Write ``a·x`` terms without a coefficient 1 and with a real minus."""
    terms = []
    for coefficient, name in zip(coeffs, names):
        value = F(coefficient)
        if value == 0:
            continue
        magnitude = abs(value)
        number = "" if magnitude == 1 else fmt(magnitude)
        term = f"{number}{_rich_name(name)}"
        if not terms:
            terms.append(("−" if value < 0 else "") + term)
        else:
            terms.append(f" {'−' if value < 0 else '+'} {term}")
    return "".join(terms) or "0"


def model_rows(lp):
    """Return the aligned pieces of the mathematical model."""
    kind = "Max" if lp.sense == "max" else "Min"
    constraints = []
    for constraint in lp.constraints:
        symbol = {"<=": "≤", ">=": "≥", "=": "="}[constraint.op]
        constraints.append({
            "lhs": algebra_markup(constraint.coeffs, lp.var_names),
            "op": symbol, "rhs": fmt(constraint.rhs),
        })
    return {
        "objective": f"{kind} z = {algebra_markup(lp.c, lp.var_names)}",
        "constraints": constraints,
        "declaration": ", ".join(_rich_name(name) for name in lp.var_names) + " ≥ 0",
    }


def model_text(lp):
    """A plain-text model without a spurious coefficient 1."""
    kind = "Max" if lp.sense == "max" else "Min"
    lines = [f"{kind} z = {algebra_plain(lp.c, lp.var_names)}", "s.c."]
    for constraint in lp.constraints:
        lines.append("  " + algebra_plain(constraint.coeffs, lp.var_names) +
                     f" {constraint.op} {fmt(constraint.rhs)}")
    lines.append("  " + ", ".join(lp.var_names) + " >= 0")
    return "\n".join(lines)


def algebra_plain(coeffs, names):
    """Plain-text twin of :func:`algebra_markup`, used by the code block."""
    terms = []
    for coefficient, name in zip(coeffs, names):
        value = F(coefficient)
        if value == 0:
            continue
        magnitude = abs(value)
        number = "" if magnitude == 1 else fmt(magnitude)
        term = f"{number}{name}"
        if not terms:
            terms.append(("-" if value < 0 else "") + term)
        else:
            terms.append(f" {'-' if value < 0 else '+'} {term}")
    return "".join(terms) or "0"


def model_section(lp, notes, labels):
    """Describe the model and any notes typed by the student."""
    paragraphs = [f"{labels['notes']}: {notes}"] if notes else []
    item = section("model", labels["model"], paragraphs=paragraphs,
                   code=model_text(lp), model_rows=model_rows(lp))
    item["model_plain"] = model_text(lp)
    item["model_latex"] = model_latex(lp)
    return item


def solution_section(result, lp, labels):
    """Show the status, the objective and the decision variables."""
    if result.status != "optimal":
        paragraph = f"{labels['status']}: {status_word(result.status, labels)}."
        return section("solution", labels["solution"], paragraphs=[paragraph])
    z = f"{fmt(result.z)} ({decimal(float(result.z))})"
    paragraphs = [
        f"{labels['status']}: {status_word(result.status, labels)}.",
        f"{labels['objective']}: z = {z}.",
        f"{labels['iterations']}: {len(result.steps) - 1}.",
    ]
    flags = []
    if result.multiple_optima:
        flags.append("multiple optima")
    if result.degenerate:
        flags.append("degenerate")
    if flags:
        paragraphs.append(f"{labels['flags']}: " + ", ".join(flags) + ".")
    rows = [[name, fmt(result.x[index]), decimal(float(result.x[index]))]
            for index, name in enumerate(lp.var_names)]
    variables = table(labels["variables"],
                      [labels["variable"], labels["exact"], labels["decimal"]], rows)
    return section("solution", labels["solution"], paragraphs=paragraphs, tables=[variables])


def _simplex_table(step, labels):
    """One tableau as plain rows; the renderers style the pivot themselves."""
    header = [labels["basis"], labels["cb"], *step["col_names"], labels["rhs"]]
    rows = [[basis, cb, *values, rhs] for basis, cb, values, rhs in zip(
        step["basis"], step["cb"], step["rows"], step["b"])]
    rows.append([labels["zj"], "", *step["zj"], step["z"]])
    rows.append([labels["delta"], "", *step["delta"], ""])
    caption = None
    if step.get("entering"):
        caption = (f"Iteration {step['iteration']} — {labels['entering']} "
                   f"{step['entering']}, {labels['leaving']} {step.get('leaving') or '—'}")
    return {"caption": caption, "header": header, "rows": rows, "numeric": True,
            "pivot": step.get("pivot"), "entering": step.get("entering"),
            "col_names": step["col_names"], "iteration": step.get("iteration")}


def simplex_section(result, labels, options=None):
    """Show the final tableau, or every tableau when requested."""
    if result.status != "optimal" or not result.steps:
        return section("simplex", labels["simplex"], paragraphs=[labels["no_optimal"]],
                       page_break=True)
    show_all = options is not None and options.iterations == "all"
    steps = result.steps if show_all else result.steps[-1:]
    heading = labels["simplex_all"] if show_all else labels["simplex"]
    tables = [_simplex_table(step, labels) for step in steps]
    paragraph = f"{labels['iterations']}: {max(len(result.steps) - 1, 0)}."
    return section("simplex", heading, paragraphs=[paragraph], tables=tables,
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
    return section("graph", labels["graph"], tables=[vertices], graph=graphical)


def dual_section(info, labels, primal_z=None):
    """Describe the dual problem, its solution and the shadow prices."""
    if not info:
        return None
    dual = info["dual"]
    paragraphs = []
    if info.get("w") is not None:
        matches = primal_z is not None and info.get("w") == primal_z
        sentence = labels["dual_strong"] if matches else labels["dual_not_strong"]
        paragraphs.append(f"w = {text(info['w'])} ({sentence}).")
    tables = []
    y = info.get("y")
    if y is not None:
        rows = [[f"y{index + 1}", text(value)] for index, value in enumerate(y)]
        tables.append(table(labels["dual_solution"], [labels["y_variable"], labels["exact"]], rows))
    prices = info.get("shadow_prices") or []
    if prices:
        rows = [[f"b{index + 1}", text(value)] for index, value in enumerate(prices)]
        tables.append(table(labels["shadow"], [labels["name"], labels["exact"]], rows))
    return section("dual", labels["dual"], paragraphs=paragraphs, code=dual.to_text(),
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
    return section("sensitivity", labels["sensitivity"], tables=[cost, rhs])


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
        return section("postoptimal", labels["postoptimal"], paragraphs=[labels["no_optimal"]],
                       page_break=True)
    paragraphs = [f"{labels['cost_derivations']}:"]
    for payload in data["objective"]:
        paragraphs.extend(derivation_paragraphs(payload, lang, labels))
    paragraphs.append(f"{labels['rhs_derivations']}:")
    for payload in data["rhs"]:
        paragraphs.extend(derivation_paragraphs(payload, lang, labels))
    return section("postoptimal", labels["postoptimal"], paragraphs=paragraphs,
                   page_break=True)


def key_results(result, sensitivity, labels):
    """Build the small key-results box printed on the cover page."""
    if result.status != "optimal":
        return {"status": status_word(result.status, labels), "z": "—",
                "solution": "—", "binding": labels["none"]}
    binding = [row["name"] for row in (sensitivity or {}).get("rhs", [])
               if row.get("shadow_price") not in (None, "0")]
    solution = ", ".join(f"{name} = {fmt(value)}"
                         for name, value in zip(result.lp.var_names, result.x))
    return {"status": status_word(result.status, labels), "z": fmt(result.z),
            "solution": solution, "binding": ", ".join(binding) or labels["none"]}


def report_content(lp, result=None, dual_info=None, sensitivity=None,
                   postoptimal=None, graphical=None, notes="", lang="fr",
                   title=None, options=None):
    """Assemble every report section once, for all renderers."""
    opts = normalise_options(options, lang)
    lang = opts.language
    labels = LABELS[lang]
    result = result or solve(lp)
    optimal = result.status == "optimal"
    if optimal:
        dual_info = dual_info if dual_info is not None else dual_solution(lp, result)
        sensitivity = sensitivity if sensitivity is not None else sensitivity_report(lp, result)
        postoptimal = postoptimal if postoptimal is not None else all_derivations(lp, result, lang)
    else:
        dual_info = sensitivity = postoptimal = None
    candidates = [
        model_section(lp, notes, labels),
        solution_section(result, lp, labels),
        simplex_section(result, labels, opts),
        graph_section(graphical, labels),
        dual_section(dual_info, labels, result.z),
        sensitivity_section(sensitivity, labels),
        postoptimal_section(postoptimal, lang, labels),
    ]
    sections = []
    for candidate in candidates:
        if not candidate or not opts.sections.get(candidate["key"], True):
            continue
        sections.append(candidate)
    for index, item in enumerate(sections, start=1):
        item["number"] = index
    content = {
        "title": opts.title or labels["title"],
        "subtitle": opts.subtitle or labels["subtitle"],
        "language": lang,
        "options": opts,
        "meta": [f"{labels['language']}: {'Français' if lang == 'fr' else 'English'}",
                 f"{labels['generated']}: {opts.date}"],
        "cover": {"title": opts.title or labels["title"],
                  "subtitle": opts.subtitle or labels["subtitle"],
                  "author": opts.author, "institution": opts.institution,
                  "date": opts.date},
        "key_results": key_results(result, sensitivity, labels),
        "toc": opts.toc,
        "footer_text": labels["footer"] if opts.footer else "",
        "sections": sections,
    }
    return content


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def _require_pdf(lang):
    """Raise a friendly error when ReportLab is missing."""
    if pdf_support._IMPORT_ERROR is not None:
        raise ReportDependencyError(LABELS[lang]["missing_reportlab"])


def _palette(options):
    """Return the ReportLab colours used by the PDF in colour or B&W mode."""
    from reportlab.lib import colors
    accents = ACCENTS.get(options.palette, ACCENTS["teal"])
    if options.colour_mode == "bw":
        return {
            "accent": colors.black, "accent_text": colors.black,
            "soft": colors.HexColor("#efefef"), "text": colors.black,
            "muted": colors.HexColor("#444444"), "rule": colors.HexColor("#888888"),
            "header_bg": colors.HexColor("#dedede"), "header_fg": colors.black,
            "zebra": colors.HexColor("#f4f4f4"), "region": colors.HexColor("#ededed"),
            "lines": [colors.black] * 6, "optimum": colors.black,
            "success": colors.black, "danger": colors.black, "warning": colors.black,
        }
    return {
        "accent": colors.HexColor(accents[0]), "accent_text": colors.HexColor(accents[0]),
        "soft": colors.HexColor(accents[2]), "text": colors.HexColor("#1f2328"),
        "muted": colors.HexColor("#5b6068"), "rule": colors.HexColor(accents[2]),
        "header_bg": colors.HexColor(accents[0]), "header_fg": colors.white,
        "zebra": colors.HexColor("#f7f6f2"), "region": colors.HexColor(accents[2]),
        "lines": [colors.HexColor(value) for value in OKABE_ITO],
        "optimum": colors.HexColor("#15803d"), "success": colors.HexColor("#15803d"),
        "danger": colors.HexColor("#b91c1c"), "warning": colors.HexColor("#b45309"),
    }


def _report_styles(fonts, options, palette):
    """Build all PDF paragraph styles from the bundled font families."""
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle
    size = options.font_size
    body = fonts["body"]
    head = fonts["heading_bold"]
    return {
        "Body": ParagraphStyle("Body", fontName=body, fontSize=size, leading=size * 1.38,
                               spaceAfter=5, textColor=palette["text"]),
        "Small": ParagraphStyle("Small", fontName=body, fontSize=size - 2,
                                leading=(size - 2) * 1.35, spaceAfter=4,
                                textColor=palette["muted"]),
        "H1": ParagraphStyle("H1", fontName=head, fontSize=size + 4, leading=(size + 4) * 1.2,
                             spaceBefore=10, spaceAfter=6, textColor=palette["accent_text"],
                             keepWithNext=True),
        "H2": ParagraphStyle("H2", fontName=head, fontSize=size + 1, leading=(size + 1) * 1.25,
                             spaceBefore=8, spaceAfter=4, textColor=palette["text"],
                             keepWithNext=True),
        "Caption": ParagraphStyle("Caption", fontName=head, fontSize=size - 2,
                                  leading=(size - 2) * 1.3, spaceBefore=6, spaceAfter=3,
                                  textColor=palette["muted"]),
        "Code": ParagraphStyle("Code", fontName=fonts["mono"], fontSize=size - 2,
                               leading=(size - 2) * 1.3, backColor=palette["soft"],
                               borderPadding=5, spaceAfter=6, textColor=palette["text"]),
        "CoverTitle": ParagraphStyle("CoverTitle", fontName=head, fontSize=28, leading=33,
                                     alignment=TA_CENTER, textColor=palette["accent_text"]),
        "CoverSubtitle": ParagraphStyle("CoverSubtitle", fontName=body, fontSize=13,
                                        leading=18, alignment=TA_CENTER,
                                        textColor=palette["muted"]),
        "CoverMeta": ParagraphStyle("CoverMeta", fontName=body, fontSize=size,
                                    leading=size * 1.5, alignment=TA_CENTER,
                                    textColor=palette["text"]),
        "TOCHeading": ParagraphStyle("TOCHeading", fontName=head, fontSize=16, leading=20,
                                     spaceAfter=10, textColor=palette["accent_text"]),
        "TOCEntry1": ParagraphStyle("TOCEntry1", fontName=body, fontSize=size,
                                    leading=size * 1.5, leftIndent=0,
                                    textColor=palette["text"]),
        "Footer": ParagraphStyle("Footer", fontName=body, fontSize=size - 3,
                                 leading=(size - 3) * 1.3, alignment=TA_LEFT,
                                 textColor=palette["muted"]),
        "Box": ParagraphStyle("Box", fontName=body, fontSize=size, leading=size * 1.4,
                              textColor=palette["text"]),
    }


def _cover_flowables(content, styles, palette):
    """Build the cover page with the accent bar and the key-results box."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    cover = content["cover"]
    story = [Spacer(1, 42 * mm),
             Paragraph(escape(cover["title"]), styles["CoverTitle"]),
             Spacer(1, 3 * mm),
             Paragraph(escape(cover["subtitle"]), styles["CoverSubtitle"]),
             Spacer(1, 6 * mm)]
    bar = Table([[""]], colWidths=[70 * mm], rowHeights=[3 * mm])
    bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), palette["accent"]),
                             ("BOX", (0, 0), (-1, -1), 0, palette["accent"])]))
    bar.hAlign = "CENTER"
    story.append(bar)
    story.append(Spacer(1, 8 * mm))
    meta = []
    labels = LABELS[content["language"]]
    for label, value in ((labels["author"], cover["author"]),
                         (labels["institution"], cover["institution"]),
                         (labels["date"], cover["date"])):
        if value:
            meta.append(f"{label}: {value}")
    if meta:
        story.append(Paragraph("<br/>".join(escape(line) for line in meta), styles["CoverMeta"]))
    story.append(Spacer(1, 18 * mm))
    key = content["key_results"]
    rows = [
        [labels["status"], key["status"]],
        [labels["objective"], f"z = {key['z']}"],
        [labels["solution_vector"], key["solution"]],
        [labels["binding"], key["binding"]],
    ]
    box = Table(rows, colWidths=[42 * mm, 105 * mm])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), palette["soft"]),
        ("BOX", (0, 0), (-1, -1), 0.7, palette["accent"]),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, palette["rule"]),
        ("FONTNAME", (0, 0), (0, -1), styles["H2"].fontName),
        ("FONTNAME", (1, 0), (1, -1), styles["Body"].fontName),
        ("FONTSIZE", (0, 0), (-1, -1), content["options"].font_size),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    box.hAlign = "CENTER"
    story.append(box)
    return story


def _model_block(rows, styles, palette):
    """Typeset the objective and aligned constraints in the centre of the page."""
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    story = [Paragraph(escape(rows["objective"]).replace("−", "−"), styles["Body"]),
             Spacer(1, 2)]
    data = [[Paragraph(item["lhs"], styles["Body"]),
             Paragraph(item["op"], styles["Body"]),
             Paragraph(item["rhs"], styles["Body"])] for item in rows["constraints"]]
    if data:
        table_ = Table(data, colWidths=[95 * mm, 8 * mm, 30 * mm])
        table_.setStyle(TableStyle([
            ("ALIGN", (0, 0), (0, -1), "RIGHT"),
            ("ALIGN", (1, 0), (1, -1), "CENTER"),
            ("ALIGN", (2, 0), (2, -1), "LEFT"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
        ]))
        table_.hAlign = "CENTER"
        story.append(table_)
    story.append(Paragraph(escape(rows["declaration"]), styles["Body"]))
    return story


def _pdf_table_block(spec, styles, palette, number, labels):
    """Draw one table with a repeated header, zebra rows and a pivot highlight."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, TableStyle
    available = 210 * mm - 50 * mm
    header = spec["header"]
    count = len(header)
    font_size = max(5.0, min(7.4, 7.4 - max(0, count - 8) * 0.18))
    first = min(38 * mm, available * 0.3)
    others = (available - first) / max(count - 1, 1)
    data = [[Paragraph(escape(str(cell)), styles["Small"]) for cell in header]] + spec["rows"]
    widths = [first] + [others] * (count - 1)
    table_ = LongTable(data, colWidths=widths, repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), styles["Body"].fontName),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("BACKGROUND", (0, 0), (-1, 0), palette["header_bg"]),
        ("TEXTCOLOR", (0, 0), (-1, 0), palette["header_fg"]),
        ("GRID", (0, 0), (-1, -1), 0.25, palette["rule"]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, palette["zebra"]]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    if spec.get("numeric"):
        style.append(("ALIGN", (1, 1), (-1, -1), "RIGHT"))
    pivot = spec.get("pivot")
    if pivot:
        column = 2 + (spec.get("col_names") or []).index(pivot["col"]) \
            if pivot.get("col") in (spec.get("col_names") or []) else None
        if column is not None:
            style.append(("BACKGROUND", (column, pivot["row"]), (column, pivot["row"]),
                          palette["soft"]))
            style.append(("BOX", (column, pivot["row"]), (column, pivot["row"]),
                          1.1, palette["accent"]))
    table_.setStyle(TableStyle(style))
    story = []
    if spec.get("caption"):
        story.append(Paragraph(
            f"{labels['table']} {number} — {escape(spec['caption'])}", styles["Caption"]))
    story.extend([table_, _spacer(6)])
    return story


def _spacer(height):
    """Small helper so the story code stays short."""
    from reportlab.platypus import Spacer
    return Spacer(1, height)


def _canvas_factory(content, fonts, palette):
    """Return a canvas class that numbers every page ``x / y`` after the fact."""
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    class NumberedCanvas(canvas.Canvas):
        """Two-pass canvas able to print the total page count."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.setPageCompression(0)
            self._saved_page_states = []

        def showPage(self):
            """Store the page state instead of flushing it immediately."""
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            """Draw the running frame with the real total, then flush."""
            total = len(self._saved_page_states)
            for number, state in enumerate(self._saved_page_states, start=1):
                self.__dict__.update(state)
                self._frame(number, total)
                super().showPage()
            super().save()

        def _frame(self, number, total):
            if content["options"].cover and number == 1:
                return
            width, height = self._pagesize
            labels = LABELS[content["language"]]
            self.saveState()
            self.setFont(fonts["heading"], 7.5)
            self.setFillColor(palette["muted"])
            self.drawString(25 * mm, height - 18 * mm, content["title"][:90])
            self.drawRightString(width - 25 * mm, height - 18 * mm, "LP Studio")
            self.setStrokeColor(palette["rule"])
            self.setLineWidth(0.5)
            self.line(25 * mm, height - 20 * mm, width - 25 * mm, height - 20 * mm)
            if content["footer_text"]:
                self.setFont(fonts["body"], 7)
                self.drawString(25 * mm, 13 * mm, content["footer_text"][:120])
            self.setFont(fonts["heading"], 8)
            self.drawRightString(width - 25 * mm, 13 * mm,
                                 f"{labels['page']} {number} / {total}")
            self.restoreState()

    return NumberedCanvas


class GraphFigure(pdf_support.Flowable):
    """Draw the feasible region, grid, axes, lines, vertices and optimum."""

    def __init__(self, graphical, fonts, palette, labels, width=460, height=280):
        self.graphical, self.fonts, self.palette = graphical, fonts, palette
        self.labels, self.width, self.height = labels, width, height

    def wrap(self, available_width, available_height):
        """Occupy the full column width with a fixed 280 pt height."""
        return min(self.width, available_width), self.height

    def _limits(self, graph):
        xs = [0.0] + [point["x"] for point in graph["polygon"]]
        ys = [0.0] + [point["y"] for point in graph["polygon"]]
        for line in graph["lines"]:
            if line.get("x_intercept") is not None:
                xs.append(abs(line["x_intercept"]))
            if line.get("y_intercept") is not None:
                ys.append(abs(line["y_intercept"]))
        return max(1.0, max(xs) * 1.15), max(1.0, max(ys) * 1.15)

    def _project(self, x, y, x_limit, y_limit):
        pad = 34
        return (pad + float(x) / x_limit * (self.width - 2 * pad),
                pad + float(y) / y_limit * (self.height - 2 * pad))

    def _nice_step(self, span):
        rough = span / 6 or 1
        power = 10 ** __import__("math").floor(__import__("math").log10(max(rough, 1e-9)))
        return max(power, round(rough / power) * power)

    def _draw_grid(self, canvas, x_limit, y_limit):
        from reportlab.lib import colors
        canvas.setStrokeColor(colors.HexColor("#dddddd"))
        canvas.setLineWidth(0.4)
        step = self._nice_step(x_limit)
        value = step
        while value < x_limit:
            px = self._project(value, 0, x_limit, y_limit)[0]
            canvas.line(px, 34, px, self.height - 34)
            value += step
        step = self._nice_step(y_limit)
        value = step
        while value < y_limit:
            py = self._project(0, value, x_limit, y_limit)[1]
            canvas.line(34, py, self.width - 34, py)
            value += step

    def _draw_axes(self, canvas, x_limit, y_limit):
        from reportlab.lib import colors
        canvas.setStrokeColor(colors.HexColor("#555555"))
        canvas.setLineWidth(1.0)
        origin = self._project(0, 0, x_limit, y_limit)
        canvas.line(origin[0], 34, origin[0], self.height - 30)
        canvas.line(34, origin[1], self.width - 24, origin[1])
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.setFont(self.fonts["body"], 7)
        step = self._nice_step(x_limit)
        value = step
        while value < x_limit:
            px = self._project(value, 0, x_limit, y_limit)[0]
            canvas.drawCentredString(px, 24, fmt(F(round(value, 6))))
            value += step
        step = self._nice_step(y_limit)
        value = step
        while value < y_limit:
            py = self._project(0, value, x_limit, y_limit)[1]
            canvas.drawRightString(30, py - 2, fmt(F(round(value, 6))))
            value += step

    def _endpoints(self, line, x_limit, y_limit):
        a, b, rhs = line["a"], line["b"], line["rhs"]
        points = []
        if abs(b) > 1e-12:
            for x in (0.0, x_limit):
                y = (rhs - a * x) / b
                if 0 <= y <= y_limit:
                    points.append(self._project(x, y, x_limit, y_limit))
        if abs(a) > 1e-12:
            for y in (0.0, y_limit):
                x = (rhs - b * y) / a
                if 0 <= x <= x_limit:
                    points.append(self._project(x, y, x_limit, y_limit))
        return points[:2] if len(points) >= 2 else []

    def _draw_region(self, canvas, x_limit, y_limit):
        points = [self._project(point["x"], point["y"], x_limit, y_limit)
                  for point in self.graphical["polygon"]]
        if len(points) < 3:
            return
        path = canvas.beginPath()
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        path.close()
        canvas.setFillColor(self.palette["region"])
        canvas.drawPath(path, fill=1, stroke=0)

    def _draw_lines(self, canvas, x_limit, y_limit):
        dashes = [(1, 0), (4, 2), (1, 2), (6, 2, 1, 2), (3, 2), (8, 3)]
        for index, line in enumerate(self.graphical["lines"]):
            ends = self._endpoints(line, x_limit, y_limit)
            if not ends:
                continue
            canvas.setStrokeColor(self.palette["lines"][index % len(self.palette["lines"])])
            canvas.setLineWidth(1.2)
            canvas.setDash(dashes[index % len(dashes)])
            canvas.line(ends[0][0], ends[0][1], ends[1][0], ends[1][1])
            canvas.setDash(1, 0)
            mid = ((ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2)
            canvas.setFillColor(self.palette["lines"][index % len(self.palette["lines"])])
            canvas.setFont(self.fonts["body"], 6.5)
            canvas.drawString(mid[0] + 2, mid[1] + 2, line["label"][:34])

    def _draw_points(self, canvas, x_limit, y_limit):
        for point in self.graphical["polygon"]:
            px, py = self._project(point["x"], point["y"], x_limit, y_limit)
            colour = self.palette["optimum"] if point["optimal"] else self.palette["text"]
            canvas.setFillColor(colour)
            radius = 3.6 if point["optimal"] else 2.2
            canvas.circle(px, py, radius, stroke=0, fill=1)
            canvas.setFillColor(self.palette["muted"])
            canvas.setFont(self.fonts["body"], 6)
            canvas.drawString(px + 4, py + 4,
                              f"({point['x_text']}; {point['y_text']}) z={point['z_text']}")

    def draw(self):
        """Render the whole figure on the ReportLab canvas."""
        canvas = self.canv
        canvas.saveState()
        x_limit, y_limit = self._limits(self.graphical)
        self._draw_grid(canvas, x_limit, y_limit)
        self._draw_axes(canvas, x_limit, y_limit)
        self._draw_region(canvas, x_limit, y_limit)
        self._draw_lines(canvas, x_limit, y_limit)
        self._draw_points(canvas, x_limit, y_limit)
        canvas.restoreState()


def render_pdf(content):
    """Return the complete report as vector PDF bytes."""
    _require_pdf(content["language"])
    fonts = pdf_support.register_report_fonts()
    palette = _palette(content["options"])
    styles = _report_styles(fonts, content["options"], palette)
    labels = LABELS[content["language"]]
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate
    from reportlab.platypus.tableofcontents import TableOfContents

    pagesize = A4 if content["options"].paper == "A4" else letter

    class ReportDoc(SimpleDocTemplate):
        """Document that registers headings in the TOC and the PDF outline."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._headings = 0

        def handle_documentBegin(self):
            """Reset the per-pass heading counter before every build pass."""
            self._headings = 0
            super().handle_documentBegin()

        def afterFlowable(self, flowable):
            """Notify the TOC and the bookmarks for every H1 heading."""
            if isinstance(flowable, Paragraph) and flowable.style.name == "H1":
                self._headings += 1
                title = flowable.getPlainText()
                key = "section-" + "".join(
                    character if character.isalnum() else "-" for character in title)
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(title, key, 0, False)
                self.notify("TOCEntry", (0, title, self.page, key))

    buffer = BytesIO()
    document = ReportDoc(
        buffer, pagesize=pagesize, leftMargin=25 * mm, rightMargin=25 * mm,
        topMargin=24 * mm, bottomMargin=20 * mm, title=content["title"],
        author=content["options"].author or "LP Studio",
        subject=content["subtitle"], creator="LP Studio",
        keywords="linear programming, simplex, duality, sensitivity, LP Studio")
    story = []
    if content["options"].cover:
        story.extend(_cover_flowables(content, styles, palette))
        story.append(PageBreak())
    if content["options"].toc:
        story.append(Paragraph(escape(labels["contents"]), styles["TOCHeading"]))
        toc = TableOfContents()
        toc.levelStyles = [styles["TOCEntry1"]]
        story.extend([toc, PageBreak()])
    table_number = 0
    figure_number = 0
    for item in content["sections"]:
        if item.get("page_break"):
            story.append(PageBreak())
        heading = f"{item['number']}. {item['heading']}"
        story.append(Paragraph(escape(heading), styles["H1"]))
        for paragraph in item["paragraphs"]:
            story.append(Paragraph(escape(paragraph), styles["Body"]))
        if item.get("model_rows"):
            story.extend(_model_block(item["model_rows"], styles, palette))
        elif item.get("code"):
            story.append(Paragraph(escape(item["code"]).replace("\n", "<br/>"),
                                   styles["Code"]))
        for spec in item["tables"]:
            table_number += 1
            story.extend(_pdf_table_block(spec, styles, palette, table_number, labels))
        if item["graph"]:
            figure_number += 1
            story.append(Paragraph(
                f"{labels['figure']} {figure_number} — {escape(labels['graph'])}",
                styles["Caption"]))
            story.append(GraphFigure(item["graph"], fonts, palette, labels))
            story.append(_spacer(6))
    if content["footer_text"]:
        story.extend([_spacer(10), Paragraph(escape(content["footer_text"]), styles["Footer"])])
    canvasmaker = _canvas_factory(content, fonts, palette)
    if content["options"].toc:
        document.multiBuild(story, canvasmaker=canvasmaker)
    else:
        document.build(story, canvasmaker=canvasmaker)
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #

def _docx_document():
    """Import python-docx lazily so the solver works without it."""
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm, Pt
    except ImportError as error:
        raise ReportDependencyError(LABELS["en"]["missing_docx"]) from error
    return Document, WD_ALIGN_PARAGRAPH, Cm, Pt


def _docx_table(document, spec, labels):
    """Add one grid table with a bold, shaded header row."""
    from docx.shared import Pt
    table_ = document.add_table(rows=1, cols=len(spec["header"]))
    table_.style = "Table Grid"
    for index, label in enumerate(spec["header"]):
        cell = table_.rows[0].cells[index]
        cell.text = str(label)
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)
    for row in spec["rows"]:
        cells = table_.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value)
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9)
    return table_


def _docx_toc(document):
    """Insert a Word table-of-contents field that updates on demand."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    paragraph = document.add_paragraph()
    run = paragraph.add_run()
    for kind, payload in (("begin", None), ("instr", 'TOC \\o "1-2" \\h \\z \\u'),
                          ("separate", None), ("text", "Right-click, Update Field."),
                          ("end", None)):
        if kind == "instr":
            element = OxmlElement("w:instrText")
            element.set(qn("xml:space"), "preserve")
            element.text = payload
        elif kind == "text":
            element = OxmlElement("w:t")
            element.text = payload
        else:
            element = OxmlElement("w:fldChar")
            element.set(qn("w:fldCharType"), kind)
        run._r.append(element)


def render_docx(content):
    """Return the complete report as an editable DOCX in memory."""
    Document, WD_ALIGN_PARAGRAPH, Cm, Pt = _docx_document()
    document = Document()
    for section_ in document.sections:
        section_.top_margin = Cm(2.5)
        section_.bottom_margin = Cm(2)
        section_.left_margin = Cm(2.5)
        section_.right_margin = Cm(2.5)
    normal = document.styles["Normal"]
    normal.font.name = "DejaVu Serif"
    normal.font.size = Pt(content["options"].font_size)
    labels = LABELS[content["language"]]
    if content["options"].cover:
        title = document.add_heading(content["cover"]["title"], level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle = document.add_paragraph(content["cover"]["subtitle"])
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for label, value in ((labels["author"], content["cover"]["author"]),
                             (labels["institution"], content["cover"]["institution"]),
                             (labels["date"], content["cover"]["date"])):
            if value:
                paragraph = document.add_paragraph(f"{label}: {value}")
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        key = content["key_results"]
        box = document.add_table(rows=4, cols=2)
        box.style = "Table Grid"
        for row, (label, value) in enumerate((
                (labels["status"], key["status"]),
                (labels["objective"], f"z = {key['z']}"),
                (labels["solution_vector"], key["solution"]),
                (labels["binding"], key["binding"]))):
            box.rows[row].cells[0].text = label
            box.rows[row].cells[1].text = value
        document.add_page_break()
    if content["options"].toc:
        document.add_heading(labels["contents"], level=1)
        _docx_toc(document)
        document.add_page_break()
    for item in content["sections"]:
        if item.get("page_break"):
            document.add_page_break()
        document.add_heading(f"{item['number']}. {item['heading']}", level=1)
        for paragraph in item["paragraphs"]:
            document.add_paragraph(paragraph)
        if item.get("code"):
            code = document.add_paragraph()
            run = code.add_run(item["code"])
            run.font.name = "DejaVu Sans Mono"
            run.font.size = Pt(content["options"].font_size - 2)
        table_number = 0
        for spec in item["tables"]:
            table_number += 1
            if spec.get("caption"):
                document.add_paragraph(spec["caption"], style="Caption")
            _docx_table(document, spec, labels)
            document.add_paragraph()
        if item["graph"]:
            document.add_paragraph(f"{labels['graph']} — see the PDF export for the vector drawing.")
    if content["footer_text"]:
        document.add_paragraph(content["footer_text"])
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# LaTeX
# --------------------------------------------------------------------------- #

TEX_REPLACEMENTS = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}", "≤": r"$\le$", "≥": r"$\ge$", "Δ": r"$\Delta$",
    "∞": r"$\infty$", "ⱼ": r"$_j$", "ᵢ": r"$_i$", "−": r"$-$", "→": r"$\to$",
}


def tex_escape(value):
    """Escape a plain string for LaTeX while keeping course symbols readable."""
    return "".join(TEX_REPLACEMENTS.get(character, character) for character in str(value))


def latex_name(name):
    """Turn ``x1`` into ``x_{1}`` and italicise the base."""
    match = re.match(r"^(.*?)(\d+)$", str(name))
    if match and match.group(1):
        return r"\mathit{" + match.group(1) + "}_{" + match.group(2) + "}"
    return r"\mathit{" + str(name) + "}"


def latex_algebra(coeffs, names):
    """Write a linear expression the way it appears on a course sheet."""
    terms = []
    for coefficient, name in zip(coeffs, names):
        value = F(coefficient)
        if value == 0:
            continue
        magnitude = abs(value)
        number = "" if magnitude == 1 else fmt(magnitude)
        term = f"{number}{latex_name(name)}"
        if not terms:
            terms.append(("-" if value < 0 else "") + term)
        else:
            terms.append(f" {'-' if value < 0 else '+'} {term}")
    return "".join(terms) or "0"


def model_latex(lp):
    """Return the model as an ``align*`` block."""
    kind = r"\max" if lp.sense == "max" else r"\min"
    lines = [r"\begin{align*}", f"{kind}\\ z &= {latex_algebra(lp.c, lp.var_names)} \\\\"]
    for constraint in lp.constraints:
        relation = {"<=": r"\le", ">=": r"\ge", "=": "="}[constraint.op]
        lines.append(f"{latex_algebra(constraint.coeffs, lp.var_names)} &{relation} "
                     f"{fmt(constraint.rhs)} \\\\")
    declaration = ", ".join(latex_name(name) for name in lp.var_names)
    lines.extend([declaration + r" &\ge 0 \\", r"\end{align*}"])
    return "\n".join(lines)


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
    labels = LABELS[content["language"]]
    babel = "french" if content["language"] == "fr" else "english"
    lines = [
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage[utf8]{inputenc}", r"\usepackage[T1]{fontenc}",
        r"\usepackage{lmodern}", r"\usepackage[" + babel + r"]{babel}",
        r"\usepackage[margin=2.5cm]{geometry}", r"\usepackage{booktabs}",
        r"\usepackage{longtable}", r"\usepackage{amsmath}",
        r"\usepackage{graphicx}", r"\usepackage{xcolor}", r"\usepackage{hyperref}",
        r"\definecolor{lpstudio}{HTML}{0F766E}",
        r"\title{" + tex_escape(content["title"]) + "}",
        r"\author{" + tex_escape(content["cover"]["author"] or "LP Studio") + "}",
        r"\date{" + tex_escape(content["cover"]["date"]) + "}",
        r"\begin{document}", r"\maketitle",
        r"\begin{center}\textit{" + tex_escape(content["subtitle"]) + r"}\end{center}",
    ]
    if content["options"].toc:
        lines.extend([r"\tableofcontents", r"\newpage"])
    for item in content["sections"]:
        if item.get("page_break"):
            lines.append(r"\clearpage")
        title = f"{item['number']}. {tex_escape(item['heading'])}"
        lines.append(r"\section*{" + title + "}")
        lines.append(r"\addcontentsline{toc}{section}{" + title + "}")
        for paragraph in item["paragraphs"]:
            lines.append(tex_escape(paragraph) + "\n")
        if item.get("model_latex"):
            lines.append(item["model_latex"])
        elif item.get("code"):
            lines.extend([r"\begin{verbatim}", item["code"], r"\end{verbatim}"])
        table_number = 0
        for spec in item["tables"]:
            table_number += 1
            if spec.get("caption"):
                lines.append(r"\textbf{" + labels["table"] + f" {table_number} --- " +
                             tex_escape(spec["caption"]) + r"}\\")
            lines.append(_tex_table(spec))
            lines.append("")
        if item["graph"]:
            lines.append(r"\emph{" + tex_escape(labels["graph"]) +
                         r" --- see the PDF export for the vector drawing.}")
    if content["footer_text"]:
        lines.extend([r"\vfill", r"\footnotesize{" + tex_escape(content["footer_text"]) + "}"])
    lines.extend([r"\end{document}", ""])
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Markdown, CSV, JSON, figures and snippets
# --------------------------------------------------------------------------- #

def render_markdown(content):
    """Return a Markdown summary with headings, code and tables."""
    lines = [f"# {content['title']}", "", f"_{content['subtitle']}_", ""]
    lines.extend(f"- {line}" for line in content["meta"])
    lines.append("")
    for item in content["sections"]:
        lines.append(f"## {item['number']}. {item['heading']}")
        lines.append("")
        for paragraph in item["paragraphs"]:
            lines.extend([paragraph, ""])
        if item.get("model_plain"):
            lines.extend(["```text", item["model_plain"], "```", ""])
        elif item.get("code"):
            lines.extend(["```text", item["code"], "```", ""])
        for spec in item["tables"]:
            if spec.get("caption"):
                lines.extend([f"**{spec['caption']}**", ""])
            header = " | ".join(str(cell) for cell in spec["header"])
            separator = " | ".join("---" for _ in spec["header"])
            lines.extend([f"| {header} |", f"| {separator} |"])
            for row in spec["rows"]:
                lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
            lines.append("")
        if item["graph"]:
            lines.extend(["*Graphical solution: see the PDF or SVG export.*", ""])
    if content["footer_text"]:
        lines.extend(["---", content["footer_text"]])
    return "\n".join(lines)


HTML_STYLE = """
:root {
  --accent: __ACCENT__;
  --accent-soft: __ACCENT_SOFT__;
  --text: #1f2328;
  --muted: #5b6068;
  --rule: #b9c1bd;
  --header-bg: __ACCENT__;
  --header-fg: #ffffff;
  --zebra: #f7f6f2;
}
* { box-sizing: border-box; }
html { color-scheme: light; }
body {
  margin: 0;
  padding: 28px 34px 40px;
  background: #ffffff;
  color: var(--text);
  font-family: "DejaVu Serif", Georgia, "Times New Roman", serif;
  font-size: __FONT__px;
  line-height: 1.45;
}
h1, h2, h3, .cover-title, .cover-subtitle, .table-caption, .figure-caption {
  font-family: "DejaVu Sans", Arial, Helvetica, sans-serif;
}
.cover {
  min-height: 88vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  break-after: page;
  page-break-after: always;
  padding: 18mm 0;
}
.cover-title {
  margin: 0;
  max-width: 170mm;
  color: var(--accent);
  font-size: 30px;
  line-height: 1.16;
}
.cover-subtitle {
  margin: 10px 0 0;
  color: var(--muted);
  font-size: 14px;
  font-weight: 400;
}
.cover-bar {
  width: 70mm;
  height: 3mm;
  margin: 16px 0 22px;
  background: var(--accent);
}
.cover-meta { margin: 0 0 18mm; color: var(--text); }
.cover-meta p { margin: 3px 0; }
.key-results {
  width: min(155mm, 100%);
  border: 1px solid var(--accent);
  border-collapse: collapse;
  text-align: left;
}
.key-results th, .key-results td { padding: 6px 9px; border-bottom: 1px solid var(--rule); }
.key-results th {
  width: 38%;
  background: var(--accent-soft);
  color: var(--text);
  font-family: "DejaVu Sans", Arial, sans-serif;
}
.toc { break-after: page; page-break-after: always; }
.toc h2 { color: var(--accent); font-size: 18px; }
.toc ol { padding-left: 22px; }
.toc li { margin: 5px 0; }
.section { margin: 0 0 26px; }
.section h2 {
  margin: 22px 0 10px;
  padding-bottom: 5px;
  border-bottom: 1px solid var(--rule);
  color: var(--accent);
  font-size: 18px;
  break-after: avoid;
  page-break-after: avoid;
}
.section h3 {
  margin: 16px 0 6px;
  color: var(--text);
  font-size: 14px;
}
.section p { margin: 6px 0; }
pre, .code {
  margin: 8px 0 12px;
  padding: 10px 12px;
  overflow-x: auto;
  white-space: pre-wrap;
  background: var(--accent-soft);
  border-left: 3px solid var(--accent);
  font-family: "DejaVu Sans Mono", Consolas, "Liberation Mono", monospace;
  font-size: 0.86em;
  line-height: 1.35;
}
.model { margin: 10px 0 14px; }
.model-objective { margin: 0 0 6px; }
.model-row {
  display: grid;
  grid-template-columns: 1fr 8mm 24mm;
  gap: 4px;
  align-items: baseline;
}
.model-row .lhs { text-align: right; }
.model-row .op { text-align: center; }
.model-declaration { margin-top: 6px; }
table.data {
  width: 100%;
  border-collapse: collapse;
  margin: 4px 0 16px;
  font-size: 0.9em;
}
table.data thead { display: table-header-group; }
table.data tr { break-inside: avoid; page-break-inside: avoid; }
table.data th, table.data td {
  padding: 4px 6px;
  border: 1px solid var(--rule);
  vertical-align: top;
}
table.data th {
  background: var(--header-bg);
  color: var(--header-fg);
  font-family: "DejaVu Sans", Arial, sans-serif;
  font-weight: 700;
  text-align: left;
}
table.data tbody tr:nth-child(even) { background: var(--zebra); }
.table-caption, .figure-caption {
  margin: 14px 0 5px;
  color: var(--muted);
  font-size: 0.88em;
  break-after: avoid;
  page-break-after: avoid;
}
figure { margin: 0 0 18px; break-inside: avoid; page-break-inside: avoid; }
figure svg { display: block; width: 100%; height: auto; border: 1px solid var(--rule); }
.report-footer {
  margin-top: 26px;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
  color: var(--muted);
  font-size: 0.82em;
}
body.bw {
  --accent: #000000;
  --accent-soft: #ededed;
  --text: #000000;
  --muted: #333333;
  --rule: #888888;
  --header-bg: #dedede;
  --header-fg: #000000;
  --zebra: #f4f4f4;
}
body.bw .cover-bar { background: #000000; }
body.bw figure svg { border-color: #888888; }
@page {
  size: __PAPER__;
  margin: 22mm 18mm 20mm 18mm;
  @top-left {
    content: "__TITLE__";
    font-family: "DejaVu Sans", Arial, sans-serif;
    font-size: 8pt;
    color: #5b6068;
  }
  @top-right {
    content: "LP Studio";
    font-family: "DejaVu Sans", Arial, sans-serif;
    font-size: 8pt;
    color: #5b6068;
  }
  @bottom-left {
    content: "__FOOTER__";
    font-family: "DejaVu Serif", Georgia, serif;
    font-size: 7pt;
    color: #5b6068;
  }
  @bottom-right {
    content: "Page " counter(page) " / " counter(pages);
    font-family: "DejaVu Sans", Arial, sans-serif;
    font-size: 8pt;
    color: #5b6068;
  }
}
@page :first {
  @top-left { content: none; }
  @top-right { content: none; }
}
@media print {
  body { padding: 0; }
  .cover { min-height: auto; height: auto; }
  a { color: inherit; text-decoration: none; }
}
"""


def _html(value):
    """Escape text for HTML content and attribute values."""
    return escape(str(value if value is not None else ""), {'"': "&quot;"})


def _css_string(value):
    """Escape a value used inside a CSS string literal."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _html_table(spec, number, labels):
    """Render one table with a repeated header and a numbered caption."""
    rows = [f'<div class="table-caption">{_html(labels["table"])} {number} — '
            f'{_html(spec.get("caption") or "")}</div>' if spec.get("caption") else ""]
    head = "".join(f"<th>{_html(cell)}</th>" for cell in spec["header"])
    body = "".join(
        "<tr>" + "".join(f"<td>{_html(cell)}</td>" for cell in row) + "</tr>"
        for row in spec["rows"])
    rows.append(f'<table class="data"><thead><tr>{head}</tr></thead>'
                f"<tbody>{body}</tbody></table>")
    return "\n".join(rows)


def _html_model(item):
    """Render the aligned mathematical model or the plain code block."""
    if item.get("model_rows"):
        rows = item["model_rows"]
        lines = [f'<div class="model-objective">{rows["objective"]}</div>',
                 '<div class="model">']
        for constraint in rows["constraints"]:
            lines.append(
                '<div class="model-row">'
                f'<span class="lhs">{constraint["lhs"]}</span>'
                f'<span class="op">{constraint["op"]}</span>'
                f'<span class="rhs">{constraint["rhs"]}</span>'
                "</div>")
        lines.append(f'<div class="model-declaration">{rows["declaration"]}</div>')
        lines.append("</div>")
        return "\n".join(lines)
    if item.get("code"):
        return f'<pre>{_html(item["code"])}</pre>'
    return ""


def render_html(content):
    """Return a print-ready, self-contained HTML report.

    It carries exactly the sections, options, cover, table of contents,
    numbered headings and captions chosen for the PDF, so the browser print
    dialog can substitute for the PDF when ReportLab cannot be installed.
    """
    labels = LABELS[content["language"]]
    options = content["options"]
    accents = ACCENTS.get(options.palette, ACCENTS["teal"])
    accent, _, soft = accents
    if options.colour_mode == "bw":
        accent, soft = "#000000", "#ededed"
    style = (HTML_STYLE
             .replace("__ACCENT__", accent)
             .replace("__ACCENT_SOFT__", soft)
             .replace("__FONT__", str(options.font_size))
             .replace("__PAPER__", "A4" if options.paper == "A4" else "Letter")
             .replace("__TITLE__", _css_string(content["title"]))
             .replace("__FOOTER__", _css_string(labels["footer"])))
    body = []
    if options.cover:
        meta = "".join(
            f"<p>{_html(label)}: {_html(value)}</p>"
            for label, value in ((labels["author"], content["cover"]["author"]),
                                 (labels["institution"], content["cover"]["institution"]),
                                 (labels["date"], content["cover"]["date"]))
            if value)
        key = content["key_results"]
        body.extend([
            '<section class="cover">',
            f'<h1 class="cover-title">{_html(content["cover"]["title"])}</h1>',
            f'<p class="cover-subtitle">{_html(content["cover"]["subtitle"])}</p>',
            '<div class="cover-bar"></div>',
            f'<div class="cover-meta">{meta}</div>',
            '<table class="key-results"><tbody>',
            f'<tr><th>{_html(labels["status"])}</th><td>{_html(key["status"])}</td></tr>',
            f'<tr><th>{_html(labels["objective"])}</th><td>z = {_html(key["z"])}</td></tr>',
            f'<tr><th>{_html(labels["solution_vector"])}</th><td>{_html(key["solution"])}</td></tr>',
            f'<tr><th>{_html(labels["binding"])}</th><td>{_html(key["binding"])}</td></tr>',
            "</tbody></table>",
            "</section>",
        ])
    if options.toc:
        entries = "".join(
            f'<li>{_html(item["number"])}. {_html(item["heading"])}</li>'
            for item in content["sections"])
        body.append(f'<nav class="toc"><h2>{_html(labels["contents"])}</h2>'
                    f"<ol>{entries}</ol></nav>")
    table_number = 0
    figure_number = 0
    for item in content["sections"]:
        body.append(f'<section class="section" id="section-{item["number"]}">')
        body.append(f'<h2>{_html(item["number"])}. {_html(item["heading"])}</h2>')
        for paragraph in item["paragraphs"]:
            body.append(f"<p>{_html(paragraph)}</p>")
        model = _html_model(item)
        if model:
            body.append(model)
        for spec in item["tables"]:
            table_number += 1
            body.append(_html_table(spec, table_number, labels))
        if item.get("graph"):
            figure_number += 1
            svg = graph_svg(item["graph"], width=720, height=480, options=options)
            body.extend([
                "<figure>",
                f'<div class="figure-caption">{_html(labels["figure"])} '
                f'{figure_number} — {_html(labels["graph"])}</div>',
                svg,
                "</figure>",
            ])
        body.append("</section>")
    if content["footer_text"]:
        body.append(f'<footer class="report-footer">{_html(content["footer_text"])}</footer>')
    body_class = "bw" if options.colour_mode == "bw" else "colour"
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="' + content["language"] + '">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_html(content['title'])}</title>",
        f"<style>{style}</style>",
        "</head>",
        f'<body class="{body_class}">',
        *body,
        "</body>",
        "</html>",
        "",
    ])


def render_csv(content):
    """Return every table of the report as concatenated CSV sections."""
    buffer = __import__("io").StringIO()
    writer = csv.writer(buffer)
    for item in content["sections"]:
        for spec in item["tables"]:
            if spec.get("caption"):
                writer.writerow([spec["caption"]])
            writer.writerow(spec["header"])
            writer.writerows(spec["rows"])
            writer.writerow([])
    return buffer.getvalue()


def _json_default(value):
    """Fallback JSON encoder for exact Fractions and objects."""
    return str(value)


def build_json(lp, result=None, extras=None):
    """Return the full solved result as a JSON string."""
    result = result or solve(lp)
    payload = {
        "model": lp.to_dict(),
        "result": result.to_dict(),
        "dual": extras.get("dual") if extras else None,
        "sensitivity": extras.get("sensitivity") if extras else None,
        "postoptimal": extras.get("postoptimal") if extras else None,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default)


GRAPH_DASHES = [None, (8, 4), (2, 3), (10, 3, 2, 3), (5, 5), (12, 4)]
GRAPH_FONT = "DejaVu Sans, Arial, Helvetica, sans-serif"


def _graph_option(options, name, default=None):
    """Read one option from a ReportOptions object or a plain dictionary."""
    if options is None:
        return default
    if isinstance(options, dict):
        return options.get(name, default)
    return getattr(options, name, default)


def _graph_palette(options):
    """Return literal colours for the SVG and PNG, in colour or B&W mode."""
    if str(_graph_option(options, "colour_mode", "colour")).lower() == "bw":
        return {
            "background": "#ffffff", "grid": "#dddddd", "axis": "#000000",
            "text": "#000000", "muted": "#333333", "region": "#ededed",
            "region_stroke": "#000000", "lines": ["#000000"] * 6,
            "optimum": "#000000", "vertex": "#000000",
        }
    accent = ACCENTS.get(_graph_option(options, "palette", "teal"), ACCENTS["teal"])
    return {
        "background": "#ffffff", "grid": "#dddddd", "axis": "#555555",
        "text": "#1f2328", "muted": "#5b6068", "region": accent[2],
        "region_stroke": accent[1], "lines": OKABE_ITO,
        "optimum": "#15803d", "vertex": "#1f2328",
    }


def _nice_step(span, target=6):
    """Choose a readable axis step close to ``span / target``."""
    rough = span / max(target, 1) or 1
    power = 10 ** __import__("math").floor(__import__("math").log10(max(rough, 1e-9)))
    for factor in (1, 2, 5, 10):
        if rough <= factor * power:
            return factor * power
    return 10 * power


def _graph_limits(graphical):
    """Return plot limits that leave a margin around every drawn element."""
    xs = [0.0] + [point["x"] for point in graphical["polygon"]]
    ys = [0.0] + [point["y"] for point in graphical["polygon"]]
    for line in graphical["lines"]:
        if line.get("x_intercept") is not None:
            xs.append(abs(line["x_intercept"]))
        if line.get("y_intercept") is not None:
            ys.append(abs(line["y_intercept"]))
    return max(1.0, max(xs) * 1.15), max(1.0, max(ys) * 1.15)


def graph_svg(graphical, width=720, height=480, options=None):
    """Return a fully standalone SVG drawing of the feasible region.

    Every colour is a literal hex value resolved here, nothing depends on a
    CSS variable or an external stylesheet, and the root carries the namespace,
    explicit width/height and a viewBox.
    """
    if not graphical:
        raise ValueError("The graph needs exactly 2 variables.")
    language = _graph_option(options, "language", "en") or "en"
    labels = LABELS.get(language, LABELS["en"])
    colours = _graph_palette(options)
    transparent = bool(_graph_option(options, "transparent", False))
    margin = 56
    x_limit, y_limit = _graph_limits(graphical)

    def project(x, y):
        return (margin + x / x_limit * (width - 2 * margin),
                height - margin - y / y_limit * (height - 2 * margin))

    title = labels["graph"]
    description = ("Feasible region, constraint lines, axes and vertices"
                   if language == "en" else
                   "Région réalisable, droites de contraintes, axes et sommets")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="lp-graph-title lp-graph-desc" '
        f'font-family="{GRAPH_FONT}">',
        f'<title id="lp-graph-title">{escape(title)}</title>',
        f'<desc id="lp-graph-desc">{escape(description)}</desc>',
    ]
    if not transparent:
        parts.append(f'<rect class="background" width="{width}" height="{height}" '
                     f'fill="{colours["background"]}"/>')
    parts.append('<g class="grid">')
    step = _nice_step(x_limit)
    value = step
    while value < x_limit:
        px = project(value, 0)[0]
        parts.append(f'<line class="grid-line" x1="{px:.1f}" y1="{margin}" '
                     f'x2="{px:.1f}" y2="{height - margin}" stroke="{colours["grid"]}" '
                     'stroke-width="0.7"/>')
        parts.append(f'<text x="{px:.1f}" y="{height - margin + 18}" text-anchor="middle" '
                     f'font-size="11" fill="{colours["muted"]}">{escape(fmt(F(round(value, 6))))}</text>')
        value += step
    step = _nice_step(y_limit)
    value = step
    while value < y_limit:
        py = project(0, value)[1]
        parts.append(f'<line class="grid-line" x1="{margin}" y1="{py:.1f}" '
                     f'x2="{width - margin}" y2="{py:.1f}" stroke="{colours["grid"]}" '
                     'stroke-width="0.7"/>')
        parts.append(f'<text x="{margin - 10}" y="{py + 4:.1f}" text-anchor="end" '
                     f'font-size="11" fill="{colours["muted"]}">{escape(fmt(F(round(value, 6))))}</text>')
        value += step
    parts.append("</g>")
    origin = project(0, 0)
    parts.append('<g class="axes">')
    parts.append(f'<line class="axis" x1="{origin[0]:.1f}" y1="{height - margin}" '
                 f'x2="{origin[0]:.1f}" y2="{margin - 8}" stroke="{colours["axis"]}" '
                 'stroke-width="1.3"/>')
    parts.append(f'<line class="axis" x1="{margin}" y1="{origin[1]:.1f}" '
                 f'x2="{width - margin + 8}" y2="{origin[1]:.1f}" '
                 f'stroke="{colours["axis"]}" stroke-width="1.3"/>')
    parts.append(f'<text x="{width - margin + 12}" y="{origin[1] + 4:.1f}" font-size="12" '
                 f'fill="{colours["text"]}">x₁</text>')
    parts.append(f'<text x="{origin[0] + 8:.1f}" y="{margin - 12}" font-size="12" '
                 f'fill="{colours["text"]}">x₂</text>')
    parts.append("</g>")
    polygon = " ".join(
        f"{project(point['x'], point['y'])[0]:.1f},{project(point['x'], point['y'])[1]:.1f}"
        for point in graphical["polygon"])
    if polygon:
        parts.append(f'<polygon class="feasible-region" points="{polygon}" '
                     f'fill="{colours["region"]}" stroke="{colours["region_stroke"]}" '
                     'stroke-width="1.5"/>')
    parts.append('<g class="constraint-lines">')
    for index, line in enumerate(graphical["lines"]):
        ends = _line_ends(line, x_limit, y_limit)
        if not ends:
            continue
        first, second = project(*ends[0]), project(*ends[1])
        colour = colours["lines"][index % len(colours["lines"])]
        dash_style = GRAPH_DASHES[index % len(GRAPH_DASHES)]
        dash = (f' stroke-dasharray="{",".join(str(item) for item in dash_style)}"'
                if dash_style else "")
        parts.append(f'<line class="constraint-line line-{(index % 6) + 1}" '
                     f'x1="{first[0]:.1f}" y1="{first[1]:.1f}" '
                     f'x2="{second[0]:.1f}" y2="{second[1]:.1f}" '
                     f'stroke="{colour}" stroke-width="2"{dash}/>')
        parts.append(f'<text x="{(first[0] + second[0]) / 2:.1f}" '
                     f'y="{(first[1] + second[1]) / 2 - 4:.1f}" font-size="11" '
                     f'fill="{colour}">{escape(line["label"])}</text>')
    parts.append("</g>")
    parts.append('<g class="vertices">')
    for point in graphical["polygon"]:
        px, py = project(point["x"], point["y"])
        colour = colours["optimum"] if point["optimal"] else colours["vertex"]
        parts.append(f'<circle class="graph-vertex{" is-optimal" if point["optimal"] else ""}" '
                     f'cx="{px:.1f}" cy="{py:.1f}" r="{5 if point["optimal"] else 3}" '
                     f'fill="{colour}"><title>{escape(point["tooltip"])}</title></circle>')
        parts.append(f'<text x="{px + 6:.1f}" y="{py - 6:.1f}" font-size="10" '
                     f'fill="{colours["muted"]}">'
                     f'({escape(point["x_text"])}; {escape(point["y_text"])})</text>')
    parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts)


def _line_ends(line, x_limit, y_limit):
    """Compute the visible ends of one boundary line in data coordinates."""
    a, b, rhs = line["a"], line["b"], line["rhs"]
    points = []
    if abs(b) > 1e-12:
        for x in (0.0, x_limit):
            y = (rhs - a * x) / b
            if 0 <= y <= y_limit:
                points.append((x, y))
    if abs(a) > 1e-12:
        for y in (0.0, y_limit):
            x = (rhs - b * y) / a
            if 0 <= x <= x_limit:
                points.append((x, y))
    return points[:2] if len(points) >= 2 else []


def _png_font(size):
    """Load the bundled DejaVu Sans for PNG labels, or Pillow's fallback."""
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    path = pdf_support.FONT_DIR / "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(str(path), max(int(size), 6))
    except (OSError, ValueError):
        try:
            return ImageFont.load_default()
        except Exception:
            return None


def _dashed_line(draw, start, end, fill, width, dash=None):
    """Draw a straight segment, optionally with a dash pattern."""
    if not dash:
        draw.line([start, end], fill=fill, width=width)
        return
    import math
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 0:
        return
    ux, uy = dx / length, dy / length
    position, index, visible = 0.0, 0, True
    while position < length:
        segment = min(dash[index % len(dash)], length - position)
        if visible:
            draw.line([
                (start[0] + ux * position, start[1] + uy * position),
                (start[0] + ux * (position + segment), start[1] + uy * (position + segment)),
            ], fill=fill, width=width)
        position += segment
        index += 1
        visible = not visible


def graph_png(graphical, scale=2, options=None):
    """Return a PNG rendered from the standalone SVG at ``scale`` (2x default)."""
    if not graphical:
        raise ValueError("The graph needs exactly 2 variables.")
    transparent = bool(_graph_option(options, "transparent", False))
    svg = graph_svg(graphical, options=options)
    try:
        import cairosvg
        return cairosvg.svg2png(
            bytestring=svg.encode("utf-8"), scale=scale,
            background_color=None if transparent else "white")
    except Exception:
        pass
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    colours = _graph_palette(options)
    width, height, margin = 720, 480, 56
    x_limit, y_limit = _graph_limits(graphical)

    def project(x, y):
        return ((margin + x / x_limit * (width - 2 * margin)) * scale,
                (height - margin - y / y_limit * (height - 2 * margin)) * scale)

    mode = "RGBA" if transparent else "RGB"
    background = (0, 0, 0, 0) if transparent else "white"
    image = Image.new(mode, (width * scale, height * scale), background)
    draw = ImageDraw.Draw(image)
    step = _nice_step(x_limit)
    value = step
    while value < x_limit:
        px = project(value, 0)[0]
        draw.line([(px, margin * scale), (px, (height - margin) * scale)],
                  fill=colours["grid"], width=max(1, scale // 2))
        value += step
    step = _nice_step(y_limit)
    value = step
    while value < y_limit:
        py = project(0, value)[1]
        draw.line([(margin * scale, py), ((width - margin) * scale, py)],
                  fill=colours["grid"], width=max(1, scale // 2))
        value += step
    origin = project(0, 0)
    draw.line([(origin[0], (height - margin) * scale), (origin[0], (margin - 8) * scale)],
              fill=colours["axis"], width=max(1, scale))
    draw.line([(margin * scale, origin[1]), ((width - margin + 8) * scale, origin[1])],
              fill=colours["axis"], width=max(1, scale))
    polygon = [project(point["x"], point["y"]) for point in graphical["polygon"]]
    if len(polygon) >= 3:
        draw.polygon(polygon, fill=colours["region"], outline=colours["region_stroke"])
    for index, line in enumerate(graphical["lines"]):
        ends = _line_ends(line, x_limit, y_limit)
        if not ends:
            continue
        first, second = project(*ends[0]), project(*ends[1])
        dash = GRAPH_DASHES[index % len(GRAPH_DASHES)]
        scaled = tuple(item * scale for item in dash) if dash else None
        _dashed_line(draw, first, second, colours["lines"][index % len(colours["lines"])],
                     max(1, scale), scaled)
    for point in graphical["polygon"]:
        px, py = project(point["x"], point["y"])
        radius = (5 if point["optimal"] else 3) * scale
        draw.ellipse([px - radius, py - radius, px + radius, py + radius],
                     fill=colours["optimum"] if point["optimal"] else colours["vertex"])
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def model_snippet(lp):
    """LaTeX snippet for the model."""
    return model_latex(lp)


def tableau_snippet(step):
    """LaTeX snippet for one simplex tableau."""
    labels = LABELS["en"]
    spec = _simplex_table(step, labels)
    return _tex_table(spec)


def solution_snippet(result, lp):
    """LaTeX snippet for the solution table."""
    rows = " \\\\\n".join(
        f"{latex_name(name)} & {fmt(value)}"
        for name, value in zip(lp.var_names, result.x or []))
    return (r"\begin{tabular}{lr}" + "\n" + r"\toprule" + "\n" +
            r"Variable & Value \\" + "\n" + r"\midrule" + "\n" + rows + "\n" +
            r"\bottomrule" + "\n" + r"\end{tabular}")


def dual_snippet(info):
    """LaTeX snippet for the dual problem and its solution."""
    if not info:
        return "% No dual available."
    return (r"\begin{verbatim}" + "\n" + info["dual"].to_text() + "\n" +
            r"\end{verbatim}")


def snippet(kind, lp, result=None, extra=None):
    """Return a named LaTeX snippet for the copy buttons."""
    result = result or solve(lp)
    if kind == "model":
        return model_latex(lp)
    if kind == "solution":
        return solution_snippet(result, lp)
    if kind == "tableau":
        step = (extra or {}).get("step") or (result.steps[-1] if result.steps else None)
        return tableau_snippet(step) if step else "% No tableau."
    if kind == "dual":
        return dual_snippet(extra)
    if kind == "postoptimal":
        payloads = extra or []
        return "\n\n".join(derivation_latex(item) for item in payloads)
    raise ValueError("Unknown snippet kind.")


# --------------------------------------------------------------------------- #
# Public build API
# --------------------------------------------------------------------------- #

def build_report(lp, fmt="pdf", result=None, notes="", lang="fr", title=None,
                 dual_info=None, sensitivity=None, postoptimal=None,
                 graphical=None, options=None):
    """Build one report in ``pdf``, ``docx``, ``tex``, ``md``, ``csv`` or ``json``."""
    if fmt == "json":
        return build_json(lp, result)
    if fmt in ("svg", "png") and (lp.n != 2 or graphical is None):
        raise ValueError("The graph needs exactly 2 variables.")
    content = report_content(lp, result=result, dual_info=dual_info,
                             sensitivity=sensitivity, postoptimal=postoptimal,
                             graphical=graphical, notes=notes, lang=lang,
                             title=title, options=options)
    if fmt == "pdf":
        return render_pdf(content)
    if fmt == "docx":
        return render_docx(content)
    if fmt in ("tex", "latex"):
        return render_latex(content)
    if fmt in ("md", "markdown"):
        return render_markdown(content)
    if fmt == "csv":
        return render_csv(content)
    if fmt == "html":
        return render_html(content)
    if fmt == "svg":
        return graph_svg(graphical, options=content["options"])
    if fmt == "png":
        return graph_png(graphical, options=content["options"])
    raise ValueError("fmt must be pdf, docx, tex, md, csv, json, html, svg or png.")


def build_export(lp, fmt, result=None, lang="fr", notes="", title=None,
                 graphical=None, options=None):
    """Build a non-PDF export with all derived payloads computed once."""
    result = result or solve(lp)
    if fmt == "json":
        extras = {}
        if result.status == "optimal":
            extras = {"dual": dual_solution(lp, result),
                      "sensitivity": sensitivity_report(lp, result),
                      "postoptimal": all_derivations(lp, result, lang)}
        return build_json(lp, result, extras)
    if fmt in ("svg", "png"):
        if lp.n != 2 or graphical is None:
            raise ValueError("The graph needs exactly 2 variables.")
        return build_report(lp, fmt, result=result, graphical=graphical,
                            lang=lang, options=options)
    extras = {}
    if result.status == "optimal":
        extras = {
            "dual_info": dual_solution(lp, result),
            "sensitivity": sensitivity_report(lp, result),
            "postoptimal": all_derivations(lp, result, lang),
        }
    return build_report(lp, fmt, result=result, notes=notes, lang=lang,
                        title=title, graphical=graphical, options=options, **extras)


def report_mimetype(fmt):
    """Return the MIME type and file extension of one report format."""
    return {
        "pdf": ("application/pdf", "pdf"),
        "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
        "tex": ("application/x-tex", "tex"),
        "latex": ("application/x-tex", "tex"),
        "md": ("text/markdown", "md"),
        "markdown": ("text/markdown", "md"),
        "csv": ("text/csv", "csv"),
        "json": ("application/json", "json"),
        "html": ("text/html", "html"),
        "svg": ("image/svg+xml", "svg"),
        "png": ("image/png", "png"),
    }[fmt]
