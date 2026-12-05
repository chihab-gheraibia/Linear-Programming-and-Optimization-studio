"""Chapter 4 post-optimal analysis written as a step-by-step derivation.

The course introduces a symbolic ``Δ`` inside the final tableau and then asks
one question for every row or column: which inequality must ``Δ`` satisfy so
that the current basis stays optimal (coefficients) or feasible (right-hand
sides)?  This module reproduces that method exactly with :class:`LinExpr`
objects, i.e. expressions ``a + b·Δ`` whose coefficients are exact
``Fraction`` values.  Nothing here re-solves the model: the tableau is read
once and the derivations are pure algebra.
"""

from dataclasses import dataclass
from fractions import Fraction

from .model import F, LP, fmt
from .sensitivity import changed_lp, require_optimal
from .simplex import solve

DELTA = "\u0394"  # Greek capital delta, the parameter of the course method.
INF = "\u221e"


@dataclass(frozen=True)
class LinExpr:
    """An exact expression ``a + b·Δ`` used by the course method."""

    a: Fraction
    b: Fraction = Fraction(0)

    def __post_init__(self):
        """Normalise both coefficients to exact Fractions once."""
        object.__setattr__(self, "a", F(self.a))
        object.__setattr__(self, "b", F(self.b))

    def __add__(self, other):
        """Add another LinExpr or a plain number."""
        other = LinExpr.of(other)
        return LinExpr(self.a + other.a, self.b + other.b)

    def __radd__(self, other):
        """Allow a plain number or zero to be added on the left."""
        return self.__add__(other)

    def __sub__(self, other):
        """Subtract another LinExpr or a plain number."""
        return self.__add__(-LinExpr.of(other))

    def __rsub__(self, other):
        """Allow a plain number minus a LinExpr."""
        return LinExpr.of(other).__sub__(self)

    def __neg__(self):
        """Change the sign of both coefficients."""
        return LinExpr(-self.a, -self.b)

    def __mul__(self, other):
        """Multiply by an exact Fraction (never by another LinExpr)."""
        if isinstance(other, LinExpr):
            raise ValueError("The product of two LinExpr objects is not linear in Δ.")
        return LinExpr(self.a * F(other), self.b * F(other))

    def __rmul__(self, other):
        """Allow a number times a LinExpr."""
        return self.__mul__(other)

    @classmethod
    def of(cls, value):
        """Build a constant expression from a number or keep an existing one."""
        if isinstance(value, LinExpr):
            return value
        return cls(F(value), Fraction(0))

    def evaluate(self, delta):
        """Return the exact numeric value a + b·Δ."""
        return self.a + self.b * F(delta)

    def solve_le_zero(self):
        """Solve ``a + b·Δ <= 0`` and return a human-readable bound."""
        bound = solve_inequality(self, "<=")
        if bound["kind"] in ("always", "never"):
            return bound["kind"] + " true" if bound["kind"] == "always" else "never true"
        return f"{DELTA} {bound['relation']} {bound['value']}"

    def __str__(self):
        """Print like the course: -100-Δ, 100+2Δ or 500/3+1/3Δ."""
        if self.b == 0:
            return fmt(self.a)
        if self.a == 0:
            return ("-" if self.b < 0 else "") + _delta_term(abs(self.b))
        operator = "+" if self.b > 0 else "-"
        return f"{fmt(self.a)}{operator}{_delta_term(abs(self.b))}"


def _delta_term(coefficient):
    """Write the Δ part alone, hiding a coefficient of one."""
    absolute = abs(coefficient)
    if absolute == 1:
        return DELTA
    return f"{fmt(absolute)}{DELTA}"


def rational(value):
    """Return the rational part of an MNum, refusing one with a symbolic M."""
    if hasattr(value, "b") and value.b != 0:
        raise ValueError("A reduced cost still contains M; the tableau is not optimal.")
    return F(value.a) if hasattr(value, "a") else F(value)


def user_delta(final, column):
    """Return Cj−Zj in the user's sense as an exact Fraction."""
    return final["internal_sign"] * rational(final["delta"][column])


def user_zj(final, column):
    """Return Zj in the user's sense as an exact Fraction."""
    return final["internal_sign"] * rational(final["zj"][column])


def solve_inequality(expression, relation):
    """Solve ``expression <= 0`` (or ``>= 0``) for Δ and describe the bound."""
    working = expression if relation == "<=" else -expression
    if working.b == 0:
        return {
            "kind": "always" if working.a <= 0 else "never",
            "relation": relation,
            "value": None,
            "solved": "always true" if working.a <= 0 else "never true",
        }
    bound = -working.a / working.b
    if working.b > 0:
        kind, sign = "upper", "<="
    else:
        kind, sign = "lower", ">="
    return {
        "kind": kind,
        "relation": sign,
        "value": bound,
        "solved": f"{DELTA} {sign} {fmt(bound)}",
    }


def accumulate(lower, upper, bound):
    """Intersect one solved inequality into a (lower, upper) Δ interval."""
    if bound["kind"] == "never":
        return None, None, False
    if bound["kind"] == "lower":
        lower = bound["value"] if lower is None else max(lower, bound["value"])
    elif bound["kind"] == "upper":
        upper = bound["value"] if upper is None else min(upper, bound["value"])
    feasible = lower is None or upper is None or lower <= upper
    return lower, upper, feasible


def relation_for(lp):
    """Return the optimality relation on Cj−Zj for the problem's sense."""
    return "<=" if lp.sense == "max" else ">="


def range_text(lower, upper):
    """Format a Δ interval using the course's ``[a ; b]`` notation."""
    if lower is None and upper is None:
        return f"(-{INF} ; +{INF})"
    left = f"(-{INF}" if lower is None else f"[{fmt(lower)}"
    right = f"+{INF})" if upper is None else f"{fmt(upper)}]"
    return f"{left} ; {right}"


def pair_text(lower, upper):
    """Return a two-element list of exact strings, keeping unbounded ends."""
    return [None if value is None else fmt(value) for value in (lower, upper)]


def change_expression(current, delta=Fraction(1)):
    """Return a LinExpr for ``current + delta·Δ`` used in the modified tableau."""
    return LinExpr(current, delta)


def user_cb(final, column):
    """Return the user-sense cost of a basic column, or a symbolic label."""
    value = final["cj"][column]
    if value.b != 0:
        return str(value * final["internal_sign"])
    return fmt(final["internal_sign"] * value.a)


def user_zj_string(final, column):
    """Return Zj as a LinExpr string, allowing a symbolic M for artificials."""
    value = final["zj"][column] * final["internal_sign"]
    if value.b != 0:
        return str(value)
    return str(LinExpr.of(value.a))


def user_delta_string(final, column):
    """Return Cj−Zj as a LinExpr string, allowing a symbolic M for artificials."""
    value = final["delta"][column] * final["internal_sign"]
    if value.b != 0:
        return str(value)
    return str(LinExpr.of(value.a))


def cost_tableau(result, j):
    """Build the modified final tableau when the cost Cj becomes Cj + Δ."""
    final = result.final
    basic = j in final["basis"]
    row = final["basis"].index(j) if basic else None
    columns = list(final["col_names"])
    basis_names = [columns[column] for column in final["basis"]]
    rows, cb_dependent = [], []
    for index, column in enumerate(final["basis"]):
        changed = basic and index == row
        cost = LinExpr.of(F(final["internal_sign"] * final["cj"][column].a)) if not changed \
            else change_expression(final["internal_sign"] * final["cj"][column].a)
        rows.append({
            "basis": basis_names[index], "column": columns[column],
            "cb": str(cost), "cells": [fmt(value) for value in final["T"][index]],
            "b": fmt(final["b"][index]),
        })
        cb_dependent.append(changed)
    zj = []
    delta = []
    delta_flags = []
    for column in range(len(columns)):
        artificial = final["kinds"][column] == "artificial"
        if artificial:
            zj.append(user_zj_string(final, column))
            delta.append(user_delta_string(final, column))
            delta_flags.append(False)
        elif basic and column != j:
            zj.append(str(LinExpr(user_zj(final, column), final["T"][row][column])))
            delta.append(str(LinExpr(user_delta(final, column), -final["T"][row][column])))
            delta_flags.append(final["T"][row][column] != 0)
        elif basic and column == j:
            zj.append(str(LinExpr(user_zj(final, column), final["T"][row][column])))
            delta.append("0")
            delta_flags.append(False)
        else:
            zj.append(str(LinExpr.of(user_zj(final, column))))
            delta.append(str(LinExpr.of(user_delta(final, column))))
            delta_flags.append(False)
    z_expression = LinExpr(result.z, result.x[j] if basic and result.x else 0)
    return {
        "columns": columns, "basis": basis_names, "rows": rows,
        "zj": zj, "cj_minus_zj": delta, "delta_dependent": delta_flags,
        "cb_dependent": cb_dependent, "b_dependent": [False] * len(rows),
        "z": str(z_expression), "changed": f"C{j + 1}",
    }


def rhs_direction(final, index):
    """Return how the basic values move when b_i increases by one.

    ``<='' rows use the slack column, ``>='' rows the surplus column with a
    minus sign (the slide writes ``bi = bi - x4·Δ``), and equality rows use the
    artificial column, which plays the role of the identity column.
    """
    op = final["ops"][index]
    if op == "<=":
        column, factor = final["n"] + index, 1
    elif op == ">=":
        column, factor = final["n"] + index, -1
    else:
        column, factor = final["artificial_of"][index], 1
    return [factor * row[column] for row in final["T"]]


def rhs_tableau(result, index):
    """Build the modified tableau when the right-hand side b_i becomes b_i+Δ."""
    final = result.final
    direction = rhs_direction(final, index)
    columns = list(final["col_names"])
    basis_names = [columns[column] for column in final["basis"]]
    rows = []
    for row, value in enumerate(final["b"]):
        rows.append({
            "basis": basis_names[row], "column": columns[final["basis"][row]],
            "cb": user_cb(final, final["basis"][row]),
            "cells": [fmt(cell) for cell in final["T"][row]],
            "b": str(change_expression(value, direction[row])),
        })
    return {
        "columns": columns, "basis": basis_names, "rows": rows,
        "zj": [user_zj_string(final, column) for column in range(len(columns))],
        "cj_minus_zj": [user_delta_string(final, column) for column in range(len(columns))],
        "delta_dependent": [False] * len(columns), "cb_dependent": [False] * len(rows),
        "b_dependent": [direction[row] != 0 for row in range(len(rows))],
        "z": str(change_expression(result.z, shadow_slope(result, index))),
        "changed": f"b{index + 1}",
    }


def shadow_slope(result, index):
    """Return dz/db_i, i.e. the shadow price, including equality rows."""
    final = result.final
    op = final["ops"][index]
    if op == "<=":
        return final["internal_sign"] * rational(final["zj"][final["n"] + index])
    if op == ">=":
        return -final["internal_sign"] * rational(final["zj"][final["n"] + index])
    return final["internal_sign"] * rational(final["zj"][final["artificial_of"][index]])


def cost_bounds(result, j):
    """Intersect the optimality inequalities of a basic cost Cj + Δ."""
    final = result.final
    row = final["basis"].index(j)
    relation = relation_for(result.lp)
    lower, upper = None, None
    inequalities = []
    for column in range(len(final["col_names"])):
        if column in final["basis"] or final["kinds"][column] == "artificial":
            continue
        expression = LinExpr(user_delta(final, column), -final["T"][row][column])
        solved = solve_inequality(expression, relation)
        lower, upper, feasible = accumulate(lower, upper, solved)
        inequalities.append(inequality_payload(expression, relation, solved, feasible))
    return lower, upper, inequalities


def nonbasic_bounds(result, j):
    """Give the single inequality of a non-basic cost Cj + Δ."""
    final = result.final
    relation = relation_for(result.lp)
    expression = LinExpr(user_delta(final, j), 1)
    solved = solve_inequality(expression, relation)
    lower, upper, feasible = accumulate(None, None, solved)
    return lower, upper, [inequality_payload(expression, relation, solved, feasible)]


def inequality_payload(expression, relation, solved, feasible):
    """Package one solved inequality for the interface and the PDF."""
    symbol = "\u2264" if relation == "<=" else "\u2265"
    arrow = "\u21d2"
    return {
        "expression": str(expression),
        "relation": relation,
        "solved": solved["solved"],
        "bound_kind": solved["kind"],
        "value": None if solved["value"] is None else fmt(solved["value"]),
        "feasible": feasible,
        "text": f"{expression} {symbol} 0  {arrow}  {solved['solved']}",
    }


def z_values(result, slope, lower, upper):
    """Return the objective at both ends of a Δ interval, keeping open ends."""
    low = None if lower is None else result.z + slope * lower
    high = None if upper is None else result.z + slope * upper
    return low, high


def base_payload(kind, index, name, label):
    """Create the common fields of every derivation dictionary."""
    return {
        "kind": kind, "index": index, "name": name, "label": label,
        "delta_min": None, "delta_max": None, "delta_range": [None, None],
        "coef_range": None, "rhs_range": None, "rhs_domain": None,
        "clipped_at_zero": False, "shadow_price": None,
        "z_expression": None, "z_min": None, "z_max": None, "z_range": [None, None],
        "classification": None, "basic": None,
    }


def finish_payload(payload, lower, upper, slope, result):
    """Fill the interval, coefficient and Z fields shared by every derivation."""
    payload["delta_min"] = None if lower is None else fmt(lower)
    payload["delta_max"] = None if upper is None else fmt(upper)
    payload["delta_range"] = pair_text(lower, upper)
    payload["z_expression"] = str(LinExpr(result.z, slope))
    low, high = z_values(result, slope, lower, upper)
    payload["z_min"] = None if low is None else fmt(low)
    payload["z_max"] = None if high is None else fmt(high)
    payload["z_range"] = pair_text(low, high)
    return payload


def sentence_cost(payload, lp, lang):
    """Return the conclusion sentence of a cost-coefficient derivation."""
    name = payload["name"]
    label = payload["label"]
    interval = range_text(_f(payload["delta_min"]), _f(payload["delta_max"]))
    coefs = payload["coef_range"]
    coef_text = range_text(_f(coefs[0]), _f(coefs[1]))
    if lang == "fr":
        if payload["basic"]:
            return (f"Tant que {label} reste dans {coef_text}, la solution optimale "
                    f"ne change pas ; la valeur de Z change. ({DELTA} \u2208 {interval})")
        return (f"Tant que {label} reste dans {coef_text}, la solution optimale ne "
                f"change pas et Z reste constant. Au-delà, {name} entre dans la "
                f"base et il faut trouver la nouvelle solution optimale.")
    if payload["basic"]:
        return (f"As long as {label} stays in {coef_text}, the optimal solution does "
                f"not change; the value of Z changes. ({DELTA} \u2208 {interval})")
    return (f"As long as {label} stays in {coef_text}, the optimal solution does not "
            f"change and Z stays constant. Beyond it, {name} enters the basis and the "
            f"new optimal solution must be found.")


def sentence_rhs(payload, lp, lang):
    """Return the conclusion sentence of a right-hand-side derivation."""
    label = payload["label"]
    lower = _f(payload["delta_min"])
    upper = _f(payload["delta_max"])
    domain = payload["rhs_domain"]
    domain_text = range_text(_f(domain[0]), _f(domain[1]))
    endpoint = ""
    if upper is not None:
        endpoint = f"b{payload['index'] + 1} = {fmt(lp.constraints[payload['index']].rhs + upper)}"
        below = "au-dessus" if lang == "fr" else "above"
    elif lower is not None:
        endpoint = f"b{payload['index'] + 1} = {fmt(lp.constraints[payload['index']].rhs + lower)}"
        below = "en dessous" if lang == "fr" else "below"
    if lang == "fr":
        if payload["classification"] == "saturated":
            return (f"Contrainte saturée : tout changement au terme de droite de cette "
                    f"contrainte entraînera une modification de la valeur de la fonction "
                    f"objectif. (b{payload['index'] + 1} \u2208 {domain_text})")
        tail = f" ; {below} de {endpoint} la solution optimale va changer" if endpoint else ""
        return (f"Contrainte marginale : toute variation au terme de droite n'entraînera "
                f"pas de modification de la valeur de la fonction objectif{tail}. "
                f"(b{payload['index'] + 1} \u2208 {domain_text})")
    if payload["classification"] == "saturated":
        return (f"Binding constraint: any change in this right-hand side changes the "
                f"value of the objective function. (b{payload['index'] + 1} \u2208 {domain_text})")
    tail = f"; {below} {endpoint} the optimal solution changes" if endpoint else ""
    return (f"Marginal constraint: a change in this right-hand side does not change "
            f"the objective value{tail}. (b{payload['index'] + 1} \u2208 {domain_text})")


def _f(text):
    """Turn an exact string back into a Fraction, or keep None."""
    return None if text is None else F(text)


def derivation_text(payload):
    """Render one derivation as plain text for the clipboard or the console."""
    lines = [f"{payload['label']} ({payload['name']})", ""]
    tableau = payload["tableau"]
    lines.append("Final tableau with " + DELTA + ":")
    for row in tableau["rows"]:
        cells = "  ".join(row["cells"])
        lines.append(f"  {row['basis']:>4} {row['cb']:>8} | {cells} | {row['b']}")
    lines.append(f"  {'Zj':>4} {'':>8} | " + "  ".join(tableau["zj"]) + f" | {tableau['z']}")
    lines.append(f"  {'Cj-Zj':>4} {'':>8} | " + "  ".join(tableau["cj_minus_zj"]))
    lines.append("")
    lines.append("Inequalities solved for " + DELTA + ":")
    for item in payload["inequalities"]:
        lines.append("  " + item["text"])
    lines.append("")
    lines.append(f"Result: {DELTA} \u2208 {range_text(_f(payload['delta_min']), _f(payload['delta_max']))}")
    if payload["coef_range"]:
        coef = payload["coef_range"]
        lines.append(f"        {payload['label']} \u2208 {range_text(_f(coef[0]), _f(coef[1]))}")
    if payload["rhs_domain"]:
        domain = payload["rhs_domain"]
        lines.append(f"        b{payload['index'] + 1} \u2208 {range_text(_f(domain[0]), _f(domain[1]))}"
                     + (" (clipped at 0)" if payload["clipped_at_zero"] else ""))
    lines.append(f"        Z({DELTA}) = {payload['z_expression']}, Z \u2208 "
                 f"{range_text(_f(payload['z_min']), _f(payload['z_max']))}")
    lines.append("")
    lines.append("FR: " + payload["sentence_fr"])
    lines.append("EN: " + payload["sentence_en"])
    return "\n".join(lines)


def latex_expression(text):
    """Convert one exact expression into a small LaTeX fragment."""
    return (str(text).replace(DELTA, "\\Delta").replace("\u2264", "\\le")
            .replace("\u2265", "\\ge").replace("\u21d2", "\\Rightarrow"))


def derivation_latex(payload):
    """Render one derivation as an ``aligned`` LaTeX block."""
    lines = ["\\begin{aligned}"]
    for item in payload["inequalities"]:
        relation = "\\le" if item["relation"] == "<=" else "\\ge"
        lines.append(f"  {latex_expression(item['expression'])} &{relation} 0 "
                     f"\\;\\Rightarrow\\; {latex_expression(item['solved'])}\\\\")
    lines.append(f"  \\Delta &\\in {latex_expression(range_text(_f(payload['delta_min']), _f(payload['delta_max'])))}\\\\")
    if payload["coef_range"]:
        lines.append(f"  {payload['label']} &\\in {latex_expression(range_text(_f(payload['coef_range'][0]), _f(payload['coef_range'][1])))}\\\\")
    lines.append(f"  Z(\\Delta) &= {latex_expression(payload['z_expression'])}, \\quad "
                 f"Z \\in {latex_expression(range_text(_f(payload['z_min']), _f(payload['z_max'])))}\\\\")
    lines.append("\\end{aligned}")
    return "\n".join(lines)


def cost_derivation(result, j, lang="fr"):
    """Build the complete derivation for one objective coefficient Cj."""
    require_optimal(result)
    lp = result.lp
    payload = base_payload("cost", j, lp.var_names[j], f"C{j + 1}")
    payload["basic"] = j in result.final["basis"]
    payload["classification"] = "basic" if payload["basic"] else "nonbasic"
    if payload["basic"]:
        lower, upper, inequalities = cost_bounds(result, j)
    else:
        lower, upper, inequalities = nonbasic_bounds(result, j)
    current = lp.c[j]
    payload["coef_range"] = pair_text(
        None if lower is None else current + lower,
        None if upper is None else current + upper,
    )
    slope = result.x[j] if payload["basic"] else Fraction(0)
    finish_payload(payload, lower, upper, slope, result)
    payload["tableau"] = cost_tableau(result, j)
    payload["inequalities"] = inequalities
    payload["sentence_fr"] = sentence_cost(payload, lp, "fr")
    payload["sentence_en"] = sentence_cost(payload, lp, "en")
    payload["sentence"] = sentence_cost(payload, lp, lang)
    payload["text"] = derivation_text(payload)
    payload["latex"] = derivation_latex(payload)
    return payload


def rhs_derivation(result, i, lang="fr"):
    """Build the complete derivation for one right-hand side bi."""
    require_optimal(result)
    lp = result.lp
    payload = base_payload("rhs", i, f"b{i + 1}", f"b{i + 1}")
    direction = rhs_direction(result.final, i)
    lower, upper = None, None
    inequalities = []
    for row, value in enumerate(result.final["b"]):
        expression = change_expression(value, direction[row])
        solved = solve_inequality(expression, ">=")
        lower, upper, feasible = accumulate(lower, upper, solved)
        inequalities.append(inequality_payload(expression, ">=", solved, feasible))
    slope = shadow_slope(result, i)
    payload["shadow_price"] = fmt(slope)
    finish_payload(payload, lower, upper, slope, result)
    current = lp.constraints[i].rhs
    payload["rhs_range"] = pair_text(
        None if lower is None else current + lower,
        None if upper is None else current + upper,
    )
    payload["rhs_domain"], payload["clipped_at_zero"] = clipped_domain(payload["rhs_range"])
    payload["classification"] = "saturated" if slope != 0 else "marginal"
    payload["tableau"] = rhs_tableau(result, i)
    payload["inequalities"] = inequalities
    payload["sentence_fr"] = sentence_rhs(payload, lp, "fr")
    payload["sentence_en"] = sentence_rhs(payload, lp, "en")
    payload["sentence"] = sentence_rhs(payload, lp, lang)
    payload["text"] = derivation_text(payload)
    payload["latex"] = derivation_latex(payload)
    return payload


def clipped_domain(rhs_range):
    """Clip a raw right-hand side interval at zero, as the slides do."""
    lower = _f(rhs_range[0])
    clipped = lower is None or lower < 0
    display_lower = 0 if clipped else lower
    return [None if display_lower is None else fmt(display_lower), rhs_range[1]], clipped


def all_derivations(lp, result=None, lang="fr"):
    """Return every cost and right-hand-side derivation for the UI and the PDF."""
    result = result or solve(lp)
    lang = lang if lang in ("fr", "en") else "fr"
    return {
        "ok": True,
        "lang": lang,
        "status": result.status,
        "objective": [cost_derivation(result, j, lang) for j in range(lp.n)],
        "rhs": [rhs_derivation(result, i, lang) for i in range(lp.m)],
    }


def sample_deltas(lower, upper, n):
    """Return n evenly spaced exact Δ values between two bounds."""
    lower, upper = F(lower), F(upper)
    if n <= 1 or lower == upper:
        return [lower]
    step = (upper - lower) / (n - 1)
    return [lower + step * index for index in range(n)]


def z_curve(lp, kind, index, lo, hi, n=40):
    """Re-solve the LP along a parameter and return the exact Z curve.

    ``kind`` is ``"c"`` (objective coefficient) or ``"b"`` (right-hand side);
    ``index`` selects the coefficient.  The points are exact re-solves, so the
    chart only shows what the engine actually returns.
    """
    kind = "c" if kind in ("c", "ci", "cost", "objective") else "b"
    lower = F(lo)
    upper = F(hi)
    if lower > upper:
        lower, upper = upper, lower
    current = lp.c[index] if kind == "c" else lp.constraints[index].rhs
    points = []
    for delta in sample_deltas(lower, upper, n):
        changed = changed_lp(lp, kind, index, current + delta)
        solved = solve(changed)
        points.append({
            "delta": fmt(delta),
            "delta_float": float(delta),
            "value": None if solved.z is None else fmt(solved.z),
            "z": None if solved.z is None else float(solved.z),
            "status": solved.status,
        })
    breakpoints = []
    for delta in (lower, upper):
        changed = changed_lp(lp, kind, index, current + delta)
        solved = solve(changed)
        breakpoints.append({
            "delta": fmt(delta), "delta_float": float(delta),
            "value": None if solved.z is None else fmt(solved.z),
            "z": None if solved.z is None else float(solved.z),
        })
    return {
        "ok": True, "kind": kind, "index": index, "n": n,
        "delta_min": fmt(lower), "delta_max": fmt(upper),
        "range": [fmt(lower), fmt(upper)],
        "points": points, "breakpoints": breakpoints,
    }
