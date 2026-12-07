# LP Studio

A hand-written linear programming solver with a modern web interface for
operations research courses.

[![tests](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/tests.yml/badge.svg)](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/tests.yml)
[![quality](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/quality.yml/badge.svg)](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/quality.yml)
[![pages](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/pages.yml/badge.svg)](https://github.com/chihab-gheraibia/Linear-Programming-and-Optimization-studio/actions/workflows/pages.yml)

**Live demo:** <https://chihab-gheraibia.github.io/Linear-Programming-and-Optimization-studio/>

## Features

- Exact arithmetic engine (`fractions.Fraction`, symbolic Big-M) for max and min problems.
- Big-M simplex with a stored trace of every tableau and a step-by-step player.
- Graphical method for two variables, drawn with hand-written SVG.
- Dualisation, shadow prices, complementary slackness and sensitivity analysis.
- What-if sliders that use the final tableau inside a range, then re-solve outside it.
- Chapter 4 post-optimal derivations for every objective coefficient and right-hand
  side, with an exact `z(Δ)` curve.
- Professional reports with cover page, table of contents, numbered sections,
  aligned model and vector graph; export to PDF, DOCX, LaTeX, Markdown, CSV, JSON,
  SVG and PNG, with a print-ready HTML fallback.
- One solver, two runtimes: the Flask API and the in-browser Pyodide build call the
  same `solver/api_core.py`.
- Offline single-page interface: no framework, no CDN, no external fonts.
- Warm light and dark themes with five palettes and an automated WCAG contrast audit.
- Optional comparison with docplex/CPLEX when it is installed locally.

## Quick start

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open <http://localhost:5000>.

The desktop build works fully offline: HTML, CSS, JavaScript and fonts are served
from this repository.

## Run in the browser

The GitHub Pages build runs the solver client-side through
[Pyodide](https://pyodide.org/); no model data leaves the device. Open the live
demo above, or build and preview it locally:

```bash
python tools/build_site.py
python -m http.server 8000 --directory _site
```

The first visit downloads the Pyodide runtime from a CDN. Every analysis and
export works in the browser; the first PDF or DOCX export also installs
ReportLab or python-docx and downloads the bundled fonts, then reuses them. See
[HOSTING.md](HOSTING.md) for deployment and limitations.

## Using the interface

1. **Describe** — pick a course example or write your own notes.
2. **Model** — type the LP in text mode or switch to form mode. Parsing is live.
3. **Solve** — inspect the exact solution, play the simplex iterations, view the
   graph, read the dual and explore ranges.
4. **Post-optimal** — follow the Chapter 4 derivation for each coefficient or
   right-hand side, with the exact objective curve.
5. **Interpret** — read the plain-language summary, compare with docplex, copy,
   download JSON or export a report.

Text syntax is one objective per model and one constraint per line:

```text
Max z = 300x1 + 200x2
x1 + 2x2 <= 20
2x1 + x2 <= 22
x1 + x2 <= 12
```

`<=`, `>=`, `=`, `≤`, `≥` and unicode coefficients are accepted.

## Project layout

```text
lp_studio/
├── app.py                     Thin Flask wrapper over solver.api_core
├── run_demo.py                Terminal simplex trace
├── templates/index.html       Single-page interface
├── static/css/styles.css      Design tokens, light/dark themes, print styles
├── static/js/app.js           State, panels, simplex player, SVG, ranges
├── static/js/api.js           Server/worker transport switch
├── static/js/pyodide-worker.js  In-browser solver runtime
├── solver/
│   ├── api_core.py            Transport-independent JSON API
│   ├── model.py               Exact LP model and formatting
│   ├── parser.py              Free-text LP parser
│   ├── graphical.py           Two-variable method and drawing data
│   ├── simplex.py             Big-M simplex with symbolic M and tableaux
│   ├── dual.py                Dual rules, solution and shadow prices
│   ├── complementary.py       Exact complementary-slackness check
│   ├── sensitivity.py         Objective/rhs ranges and what-if
│   ├── postoptimal.py         Chapter 4 derivations and z-curve
│   ├── report.py              Report content and every export format
│   ├── report_pdf.py          Vector PDF layout with ReportLab
│   ├── examples.py            Course examples
│   ├── display.py             Console tableau helper
│   └── verify_docplex.py      Optional CPLEX comparison
├── tools/
│   ├── build_site.py          Assemble the GitHub Pages bundle
│   ├── build_samples.py       Regenerate docs/samples
│   └── check_contrast.py      WCAG audit of the design tokens
├── docs/samples/              Generated example reports
└── tests/                     Engine, modeling, report, hosting and JS tests
```

## API

All routes answer `{ "ok": true, ... }` or `{ "ok": false, "error": "..." }`.

| Route | Purpose |
| --- | --- |
| `GET /api/examples` | List ready-to-load examples |
| `POST /api/parse` | Echo the parsed model |
| `POST /api/solve` | Solve and return steps, flags, exact and decimal values |
| `POST /api/dual` | Dual, solution, rules and shadow prices |
| `POST /api/check` | Complementary-slackness verdict for a proposed `x` |
| `POST /api/sensitivity` | All coefficient and right-hand-side ranges |
| `POST /api/postoptimal` | Chapter 4 derivation for every coefficient and `b` |
| `POST /api/zcurve` | Exact objective curve along one parameter |
| `POST /api/whatif` | Exact answer to one coefficient change |
| `POST /api/report/<fmt>` | Report or export in any supported format |
| `POST /api/verify` | Optional docplex comparison |

Each POST accepts either `{ "text": "..." }` or a structured model with `sense`,
`c`, `A`, `ops`, `b` and `names`.

## Reports and exports

`/api/report/<fmt>` accepts `pdf`, `docx`, `tex` (alias `latex`), `md` (alias
`markdown`), `csv`, `json`, `html`, `svg` and `png`. The report dialog controls the
title, author, institution, language, paper size, font size, colour mode, palette,
sections, cover, table of contents, iterations, footer and transparent PNG
background. Downloads are named `lpstudio_<title>_<yyyymmdd>.<ext>`. SVG and PNG
are available only for two-variable models and never write an empty graph.

## Tests

```bash
python -m pytest -q                    # 87 Python tests
node tests/test_frontend.js            # front-end helpers
python tools/check_contrast.py         # WCAG contrast audit
python tests/fuzz_vs_scipy.py          # optional, needs scipy
python tools/build_samples.py          # regenerate docs/samples
```

GitHub Actions runs the Python suite on Python 3.10 and 3.12, checks the
JavaScript and audits contrast on every push.

## Documentation

- [EXPLAIN.md](EXPLAIN.md) — course-oriented explanation of every method, the dual
  rules, Big-M, exact arithmetic, post-optimal derivations, reports and validation.
- [HOSTING.md](HOSTING.md) — GitHub Pages deployment, the Pyodide runtime and its
  limitations.

## License

MIT — see [LICENSE](LICENSE). If you use LP Studio in teaching or research, cite it
with [CITATION.cff](CITATION.cff).

## Git workflow

Work happens on short feature branches. Each branch is merged into `main` with
`--no-ff` and pushed. `v0.1-engine`, `v0.2-theory`, `v1.0` and `v1.2.0` mark the
release checkpoints.
