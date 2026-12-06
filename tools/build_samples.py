"""Regenerate the PDF samples shipped in docs/samples.

Run from the repository root::

    python tools/build_samples.py

Each file is built with the same engine as the web export, so the samples stay
in sync with the report code. The athlete report exercises the modeling wizard.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from solver.examples import EXAMPLES  # noqa: E402
from solver.graphical import solve_graphical  # noqa: E402
from solver.modeling import MODELING_EXAMPLES, build_model  # noqa: E402
from solver.parser import parse_lp  # noqa: E402
from solver.report import build_report  # noqa: E402
from solver.simplex import solve  # noqa: E402

SAMPLES = ROOT / "docs" / "samples"


def furniture_report(lang, options=None):
    """Build the furniture reference report in one language."""
    lp = parse_lp(EXAMPLES["furniture"]["text"])
    result = solve(lp)
    graphical = solve_graphical(lp)
    return build_report(lp, "pdf", result=result, graphical=graphical,
                        lang=lang, notes="", options=options)


def athlete_report(options=None):
    """Build the athlete diet report from the modeling example."""
    model = build_model(MODELING_EXAMPLES["athlete"])
    result = solve(model.lp)
    graphical = solve_graphical(model.lp)
    return build_report(model.lp, "pdf", result=result, graphical=graphical,
                        lang="fr", notes=model.spec["statement"], options=options)


def main():
    """Write every sample and print its size."""
    SAMPLES.mkdir(parents=True, exist_ok=True)
    files = {
        "furniture_fr.pdf": furniture_report("fr"),
        "furniture_en.pdf": furniture_report("en"),
        "athlete_fr.pdf": athlete_report(),
        "athlete_bw.pdf": athlete_report({"colour_mode": "bw", "palette": "graphite"}),
    }
    for name, data in files.items():
        path = SAMPLES / name
        path.write_bytes(data)
        print(f"{name}: {len(data) / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
