"""Transport-independent API used by Flask and by the Pyodide worker.

Every function returns a JSON-ready dictionary or raises :class:`ApiError`.
The Flask routes are thin wrappers around these functions, and the browser
worker calls exactly the same code, so the desktop and static builds cannot
drift apart.
"""

from datetime import date
from fractions import Fraction
import re

from .complementary import check_optimality
from .dual import dual_solution, dual_solution_to_dict
from .examples import list_examples
from .graphical import graphical_to_dict, solve_graphical
from .model import LP, fmt
from .parser import operator_hints, parse_lp
from .postoptimal import all_derivations, z_curve
from .report import build_export, report_mimetype
from .sensitivity import sensitivity_report, what_if
from .simplex import solve
from .verify_docplex import solve_with_docplex


REPORT_FORMATS = ("pdf", "docx", "tex", "latex", "md", "markdown", "csv",
                  "json", "html", "svg", "png")
REPORT_OPTION_KEYS = ("author", "institution", "date", "paper", "font_size",
                      "colour_mode", "palette", "cover", "toc", "iterations",
                      "sections", "footer", "subtitle", "transparent")


class ApiError(Exception):
    """A friendly, user-facing error with an HTTP-like status code."""

    def __init__(self, message, status=400):
        super().__init__(str(message))
        self.message = str(message)
        self.status = status


def jsonable(value):
    """Convert exact numbers to strings so that every payload can be serialized."""
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if isinstance(value, (Fraction, bool, str, int, float)) or value is None:
        return value if not isinstance(value, Fraction) else str(value)
    if hasattr(value, "a") and hasattr(value, "b"):
        return str(value)
    return str(value)


def fmt_decimal(value):
    """Print a decimal with at most six digits and no trailing zeros."""
    if value is None:
        return None
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def ok_payload(**payload):
    """Wrap a successful payload in the common JSON envelope."""
    return jsonable({"ok": True, **payload})


def request_data(data):
    """Reject requests that are not JSON objects."""
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object with a 'text' field or a structured model.")
    return data


def load_model(data):
    """Build an LP from free text or from the structured form payload."""
    if data.get("text") is not None:
        return parse_lp(data["text"])
    if "c" in data and "A" in data:
        return LP.build(
            data.get("sense", "max"),
            data["c"],
            data["A"],
            data["ops"],
            data["b"],
            data.get("names") or data.get("var_names"),
        )
    raise ApiError("Provide either 'text' or sense, c, A, ops, b and names.")


def report_options(data):
    """Merge convenience fields and a nested options object into one dict."""
    options = dict(data.get("options") or {})
    for key in REPORT_OPTION_KEYS:
        if key in data:
            options.setdefault(key, data[key])
    options.setdefault("language", data.get("lang", "fr"))
    return options


def report_filename(fmt, title):
    """Return a stable, filesystem-safe download name."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(title or "report").lower()).strip("-")
    slug = slug[:48] or "report"
    _, extension = report_mimetype(fmt)
    return f"lpstudio_{slug}_{date.today():%Y%m%d}.{extension}"


def examples_payload():
    """List the ready-to-load course examples."""
    examples = list_examples()
    return ok_payload(examples=examples, items=examples)


def parse_payload(data):
    """Echo the model that the parser understood."""
    data = request_data(data)
    lp = load_model(data)
    hints = operator_hints(data["text"]) if isinstance(data.get("text"), str) else []
    return ok_payload(model=lp.to_dict(), hints=hints)


def solve_payload(data):
    """Solve with the simplex and, when possible, with the graphical method."""
    data = request_data(data)
    lp = load_model(data)
    result = solve(lp)
    payload = result.to_dict()
    payload["model"] = lp.to_dict()
    payload["hints"] = operator_hints(data["text"]) if isinstance(data.get("text"), str) else []
    payload["z_display"] = fmt_decimal(payload["z_float"])
    payload["x_display"] = None if payload["x_float"] is None else [
        fmt_decimal(value) for value in payload["x_float"]]
    payload["graphical"] = None
    if lp.n == 2:
        payload["graphical"] = graphical_to_dict(solve_graphical(lp), lp)
    return ok_payload(**payload)


def dual_payload(data):
    """Return the dual, its solution, the rules and the shadow prices."""
    data = request_data(data)
    lp = load_model(data)
    primal = solve(lp)
    info = dual_solution(lp, primal, data.get("var_signs"))
    payload = dual_solution_to_dict(info)
    payload["strong_duality"] = (
        primal.status == "optimal" and info["w"] is not None and info["w"] == primal.z
    )
    payload["z_primal"] = None if primal.z is None else fmt(primal.z)
    payload["z_float"] = None if primal.z is None else float(primal.z)
    payload["z_display"] = fmt_decimal(payload["z_float"])
    payload["y_display"] = None if info["y"] is None else [
        fmt_decimal(value) for value in info["y"]]
    payload["w_display"] = fmt_decimal(payload["w_float"])
    return ok_payload(**payload)


def check_payload(data):
    """Run complementary slackness on a proposed solution."""
    data = request_data(data)
    lp = load_model(data)
    proposed = data.get("x") or data.get("proposed")
    if not isinstance(proposed, list):
        raise ApiError("Send 'x' as a list of values, one per decision variable.")
    return ok_payload(**check_optimality(lp, proposed).to_dict())


def sensitivity_payload(data):
    """Return all optimality and validity ranges."""
    lp = load_model(request_data(data))
    return ok_payload(**sensitivity_report(lp))


def postoptimal_payload(data):
    """Return the course derivation for every coefficient and right-hand side."""
    data = request_data(data)
    lp = load_model(data)
    lang = data.get("lang", "fr")
    return ok_payload(**all_derivations(lp, lang=lang))


def zcurve_payload(data):
    """Return the exact objective curve along one parameter."""
    data = request_data(data)
    lp = load_model(data)
    for field in ("kind", "index", "delta_min", "delta_max"):
        if field not in data:
            raise ApiError("Send kind, index, delta_min and delta_max.")
    curve = z_curve(lp, data["kind"], int(data["index"]),
                    data["delta_min"], data["delta_max"], int(data.get("n", 40)))
    return ok_payload(**curve)


def whatif_payload(data):
    """Answer a slider move with a formula result or a re-solve."""
    data = request_data(data)
    lp = load_model(data)
    if "kind" not in data or "index" not in data or "new_value" not in data:
        raise ApiError("Send kind ('c' or 'b'), index and new_value.")
    answer = what_if(lp, data["kind"], int(data["index"]), data["new_value"])
    return jsonable(answer)


def verify_payload(data):
    """Compare our answer with docplex when the optional solver is installed."""
    lp = load_model(request_data(data))
    comparison = solve_with_docplex(lp)
    if not comparison.get("available"):
        error = comparison.get("error", "docplex is not installed")
        raise ApiError(error, 404)
    ours = solve(lp)
    match = (
        ours.status == "optimal" and comparison["status"] == "optimal"
        and abs(float(ours.z) - comparison["z"]) < 1e-6
    )
    return ok_payload(
        docplex=comparison,
        ours={"z": None if ours.z is None else fmt(ours.z),
              "z_float": None if ours.z is None else float(ours.z),
              "iterations": max(len(ours.steps) - 1, 0)},
        match=match,
    )


def report_payload(fmt, data):
    """Build one report and return ``(bytes, mimetype, filename)``."""
    if fmt not in REPORT_FORMATS:
        raise ApiError("Report format must be pdf, docx, tex, md, csv, json, "
                       "html, svg or png.")
    data = request_data(data)
    lp = load_model(data)
    result = solve(lp)
    graphical = solve_graphical(lp) if lp.n == 2 else None
    if fmt in ("svg", "png") and (lp.n != 2 or graphical is None):
        raise ApiError("The graph needs exactly 2 variables.", 400)
    report = build_export(
        lp, fmt, result=result, notes=data.get("notes", ""),
        lang=data.get("lang", "fr"), title=data.get("title"),
        graphical=graphical, options=report_options(data),
    )
    if report is None:
        raise ApiError("This export needs two decision variables; the PNG "
                       "export also needs Pillow.")
    if isinstance(report, str):
        report = report.encode("utf-8")
    mimetype, _ = report_mimetype(fmt)
    return report, mimetype, report_filename(fmt, data.get("title"))


def handle_request(path, data=None):
    """Dispatch one API path, exactly as the Flask routes do."""
    handlers = {
        "/api/examples": lambda payload: examples_payload(),
        "/api/parse": parse_payload,
        "/api/solve": solve_payload,
        "/api/dual": dual_payload,
        "/api/check": check_payload,
        "/api/sensitivity": sensitivity_payload,
        "/api/postoptimal": postoptimal_payload,
        "/api/zcurve": zcurve_payload,
        "/api/whatif": whatif_payload,
        "/api/verify": verify_payload,
    }
    if path in handlers:
        return handlers[path](data)
    if path.startswith("/api/report/"):
        return report_payload(path.rsplit("/", 1)[-1], data)
    raise ApiError(f"Unknown endpoint {path!r}.", 404)
