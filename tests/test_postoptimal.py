"""Chapter 4 post-optimal derivations, checked against the course sheets.

The expected numbers come from the printed Chapter 4 / TD corrigés.  The
engine reads the final tableau, so the tests also re-solve the modified LP at
the middle of each interval and compare the objective and the basic values.
"""

import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solver.examples import EXAMPLES
from solver.model import F, fmt
from solver.parser import parse_lp
from solver.postoptimal import (
    DELTA,
    LinExpr,
    all_derivations,
    cost_derivation,
    rational,
    rhs_derivation,
    solve_inequality,
    z_curve,
)
from solver.sensitivity import changed_lp, shifted_basic_values, sensitivity_report
from solver.simplex import MNum, solve


def derivations(key):
    """Solve a named example and return (lp, result, derivations)."""
    lp = parse_lp(EXAMPLES[key]["text"])
    result = solve(lp)
    assert result.status == "optimal", key
    return lp, result, all_derivations(lp, result)


def by_label(items, label):
    """Pick one derivation by its course label (C1, b2, ...)."""
    return next(item for item in items if item["label"] == label)


def expr_value(payload, delta):
    """Evaluate the linear Z(Δ) from the two endpoint values."""
    low, high = F(payload["z_min"]), F(payload["z_max"])
    lo, hi = F(payload["delta_min"]), F(payload["delta_max"])
    slope = (high - low) / (hi - lo)
    return low + slope * (F(delta) - lo)


def test_linexpr_arithmetic_and_printing():
    """LinExpr adds, subtracts, scales and prints exactly like the slides."""
    expression = LinExpr(-100, -1) + LinExpr(0, 2)
    assert expression == LinExpr(-100, 1)
    assert str(expression) == "-100+Δ"
    assert str(LinExpr(Fraction(-5, 3), Fraction(1, 3))) == "-5/3+1/3Δ"
    assert str(LinExpr(0, -1)) == "-Δ"
    assert str(LinExpr(0, 2)) == "2Δ"
    assert expression.evaluate(50) == F(-50)
    assert 3 * LinExpr(1, 2) == LinExpr(3, 6)
    assert LinExpr(1, 2) * 2 == LinExpr(2, 4)
    assert LinExpr.of(7) == LinExpr(7, 0)


def test_solve_inequality_directions():
    """a+bΔ<=0 gives the right lower/upper bound and handles constants."""
    lower = solve_inequality(LinExpr(-100, -1), "<=")
    assert (lower["kind"], lower["value"]) == ("lower", F(-100))
    upper = solve_inequality(LinExpr(-100, 1), "<=")
    assert (upper["kind"], upper["value"]) == ("upper", F(100))
    assert solve_inequality(LinExpr(-1, 0), "<=")["kind"] == "always"
    assert solve_inequality(LinExpr(1, 0), "<=")["kind"] == "never"


def test_rational_rejects_symbolic_m():
    """A reduced cost with an M part means the tableau is not optimal."""
    with pytest.raises(ValueError):
        rational(MNum(0, -1))
    assert rational(MNum(Fraction(5, 2), 0)) == Fraction(5, 2)


def test_furniture_cost_derivations():
    """C1 and C2 intervals, coefficient ranges and Z(Δ) match Chapter 4."""
    lp, result, data = derivations("furniture")
    c1 = by_label(data["objective"], "C1")
    assert (c1["delta_min"], c1["delta_max"]) == ("-100", "100")
    assert c1["coef_range"] == ["200", "400"]
    assert c1["z_expression"] == "3400+10Δ"
    assert (c1["z_min"], c1["z_max"]) == ("2400", "4400")
    c2 = by_label(data["objective"], "C2")
    assert (c2["delta_min"], c2["delta_max"]) == ("-50", "100")
    assert c2["coef_range"] == ["150", "300"]
    assert c2["z_expression"] == "3400+2Δ"
    assert (c2["z_min"], c2["z_max"]) == ("3300", "3600")
    assert c1["tableau"]["cj_minus_zj"][4] == "-100+Δ"


def test_furniture_rhs_derivations():
    """b1 stays marginal while b2 and b3 are binding with price 100."""
    lp, result, data = derivations("furniture")
    b1 = by_label(data["rhs"], "b1")
    assert b1["classification"] == "marginal"
    assert (b1["rhs_domain"], b1["shadow_price"]) == (["14", None], "0")
    b2 = by_label(data["rhs"], "b2")
    assert b2["classification"] == "saturated"
    assert (b2["delta_min"], b2["delta_max"]) == ("-6", "2")
    assert b2["rhs_domain"] == ["16", "24"]
    assert (b2["shadow_price"], b2["z_expression"]) == ("100", "3400+100Δ")
    b3 = by_label(data["rhs"], "b3")
    assert b3["rhs_domain"] == ["11", "14"]
    assert b3["shadow_price"] == "100"


def test_chapter4_cost_derivations():
    """The three coefficients of the Chapter 4 exercise give 8, 6 and c3."""
    lp, result, data = derivations("chapter4")
    c1 = by_label(data["objective"], "C1")
    assert (c1["delta_min"], c1["delta_max"]) == ("-50", "100")
    assert c1["coef_range"] == ["250", "400"]
    assert c1["z_expression"] == "3600+8Δ"
    c2 = by_label(data["objective"], "C2")
    assert (c2["delta_min"], c2["delta_max"]) == ("-50", "400")
    assert c2["coef_range"] == ["150", "600"]
    assert c2["z_expression"] == "3600+6Δ"
    c3 = by_label(data["objective"], "C3")
    assert c3["basic"] is False
    assert (c3["delta_min"], c3["delta_max"]) == (None, "50/3")
    assert c3["coef_range"] == [None, "500/3"]
    assert c3["z_expression"] == "3600"


def test_chapter4_rhs_derivations():
    """The right-hand sides match b2=11..44 and b3=10..40 with prices."""
    lp, result, data = derivations("chapter4")
    b1 = by_label(data["rhs"], "b1")
    assert b1["rhs_domain"] == ["0", "14"]
    assert b1["shadow_price"] == "0"
    b2 = by_label(data["rhs"], "b2")
    assert b2["rhs_domain"] == ["11", "44"]
    assert b2["shadow_price"] == "100/3"
    b3 = by_label(data["rhs"], "b3")
    assert b3["rhs_domain"] == ["10", "40"]
    assert b3["shadow_price"] == "400/3"


def test_equality_rows_use_the_artificial_column():
    """Equality right-hand sides get a real domain and a non-zero price."""
    lp, result, data = derivations("td1_p2_ex4")
    b1 = by_label(data["rhs"], "b1")
    assert b1["rhs_domain"] == ["30", None]
    assert b1["shadow_price"] == "1"
    lp2, result2, data2 = derivations("series3_p2")
    b2 = by_label(data2["rhs"], "b2")
    assert b2["rhs_domain"] == ["0", "23"]
    assert b2["shadow_price"] == "-1"
    assert result2.final["ops"][1] == "="


def test_rhs_price_agrees_with_the_dual():
    """The tableau price of an equality row equals the dual y variable."""
    from solver.dual import dual_solution
    for key in ("td1_p2_ex4", "series3_p2", "series3_p4"):
        lp = parse_lp(EXAMPLES[key]["text"])
        result = solve(lp)
        info = dual_solution(lp, result)
        data = all_derivations(lp, result)
        for price, y in zip([F(item["shadow_price"]) for item in data["rhs"]], info["y"]):
            assert price == y, (key, price, y)


def test_postoptimal_agrees_with_sensitivity_everywhere():
    """Every example gives the same ranges as the Chapter 4 sensitivity tab."""
    for key, example in EXAMPLES.items():
        lp = parse_lp(example["text"])
        result = solve(lp)
        if result.status != "optimal":
            continue
        data = all_derivations(lp, result)
        report = sensitivity_report(lp, result)
        for ours, theirs in zip(data["objective"], report["objective"]):
            assert ours["delta_min"] == _text(theirs["delta_min"]), key
            assert ours["delta_max"] == _text(theirs["delta_max"]), key
        for ours, theirs in zip(data["rhs"], report["rhs"]):
            assert ours["delta_min"] == _text(theirs["delta_min"]), key
            assert ours["delta_max"] == _text(theirs["delta_max"]), key
            assert ours["shadow_price"] == _text(theirs["shadow_price"]), key


def _text(value):
    """Turn an optional Fraction into the string used in the payloads."""
    return None if value is None else fmt(value)


def test_midpoint_resolves_match_the_linear_derivation():
    """Inside every finite interval, a re-solve matches Z(Δ) and the basis."""
    checked = 0
    for key, example in EXAMPLES.items():
        lp = parse_lp(example["text"])
        result = solve(lp)
        if result.status != "optimal":
            continue
        data = all_derivations(lp, result)
        for payload in data["objective"] + data["rhs"]:
            lo, hi = payload["delta_min"], payload["delta_max"]
            if lo is None or hi is None:
                continue
            mid = (F(lo) + F(hi)) / 2
            kind = "c" if payload["kind"] == "cost" else "b"
            current = lp.c[payload["index"]] if kind == "c" else lp.constraints[payload["index"]].rhs
            solved = solve(changed_lp(lp, kind, payload["index"], current + mid))
            assert solved.status == "optimal", (key, payload["label"])
            assert solved.z == expr_value(payload, mid), (key, payload["label"], mid)
            if kind == "b":
                assert solved.x == shifted_basic_values(result, payload["index"], mid)
            else:
                assert solved.x == result.x
            checked += 1
    assert checked >= 50


def test_z_curve_samples_the_rebuilt_model():
    """The Z curve interpolates the exact re-solves, not a formula."""
    lp = parse_lp(EXAMPLES["furniture"]["text"])
    curve = z_curve(lp, "c", 0, -100, 100, 5)
    assert [point["value"] for point in curve["points"]] == [
        "2400", "2900", "3400", "3900", "4400"
    ]
    rhs_curve = z_curve(lp, "b", 1, 2, -6, 5)
    assert rhs_curve["range"] == ["-6", "2"]
    assert [point["value"] for point in rhs_curve["points"]] == [
        "2800", "3000", "3200", "3400", "3600"
    ]
    assert all(point["status"] == "optimal" for point in curve["points"])


def test_text_and_latex_render_without_crashing():
    """Both exports contain the Δ symbol and the final interval."""
    lp, result, data = derivations("furniture")
    b2 = by_label(data["rhs"], "b2")
    assert DELTA in b2["text"] and "[-6 ; 2]" in b2["text"]
    assert b2["sentence_fr"].startswith("Contrainte saturée")
    assert b2["sentence_en"].startswith("Binding constraint")
    assert "\\Delta" in b2["latex"] and "\\begin{aligned}" in b2["latex"]
    assert "\\Delta" in by_label(data["objective"], "C1")["latex"]


def test_english_and_french_sentences_differ():
    """The chosen language is exposed in the conclusion sentence."""
    lp = parse_lp(EXAMPLES["furniture"]["text"])
    result = solve(lp)
    french = cost_derivation(result, 0, "fr")
    english = cost_derivation(result, 0, "en")
    assert french["sentence"] == french["sentence_fr"]
    assert english["sentence"] == english["sentence_en"]
    assert french["sentence"] != english["sentence"]


def test_api_postoptimal_and_zcurve():
    """The Flask endpoints expose the derivations and the exact curve."""
    from app import create_app
    client = create_app().test_client()
    payload = client.post("/api/postoptimal", json={"text": EXAMPLES["furniture"]["text"]}).get_json()
    assert payload["ok"] is True and payload["status"] == "optimal"
    assert [item["label"] for item in payload["objective"]] == ["C1", "C2"]
    assert [item["label"] for item in payload["rhs"]] == ["b1", "b2", "b3"]
    assert payload["rhs"][1]["rhs_domain"] == ["16", "24"]
    curve = client.post("/api/zcurve", json={
        "text": EXAMPLES["furniture"]["text"], "kind": "c", "index": 0,
        "delta_min": -100, "delta_max": 100, "n": 3,
    }).get_json()
    assert curve["ok"] is True
    assert [point["value"] for point in curve["points"]] == ["2400", "3400", "4400"]


def test_non_optimal_problem_is_refused():
    """There is no post-optimal analysis without an optimal basis."""
    lp = parse_lp(EXAMPLES["unbounded"]["text"])
    result = solve(lp)
    with pytest.raises(ValueError):
        rhs_derivation(result, 0)


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"\n{len(tests)} tests passed.")
