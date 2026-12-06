"""Flask routes for LP Studio.

Every endpoint answers with {ok: true, ...} or {ok: false, error: "..."}.
No stack trace is ever sent to the browser. The actual work lives in
:mod:`solver.api_core` so the Pyodide build can reuse exactly the same code.
"""

from io import BytesIO

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

from solver.api_core import (
    ApiError, check_payload, dual_payload, examples_payload, fmt_decimal,
    parse_payload, postoptimal_payload, report_payload, request_data,
    sensitivity_payload, solve_payload, verify_payload, whatif_payload,
    zcurve_payload,
)


def error_response(message, status=400):
    """Wrap a friendly error in the common JSON envelope."""
    return jsonify({"ok": False, "error": str(message)}), status


def read_json():
    """Read the JSON body of the current request and validate it."""
    return request_data(request.get_json(silent=True))


def create_app():
    """Create the Flask application and register all routes."""
    app = Flask(__name__)

    @app.errorhandler(Exception)
    def handle_error(error):
        if isinstance(error, ApiError):
            return error_response(error.message, error.status)
        if isinstance(error, HTTPException):
            return error_response(error.description, error.code)
        return error_response(error.message if hasattr(error, "message") else str(error), 400)

    @app.route("/")
    def index():
        """Serve the single-page interface."""
        return render_template("index.html")

    @app.route("/api/examples")
    def api_examples():
        """List the ready-to-load course examples."""
        return jsonify(examples_payload())

    @app.route("/api/parse", methods=["POST"])
    def api_parse():
        """Echo the model that the parser understood."""
        return jsonify(parse_payload(read_json()))

    @app.route("/api/solve", methods=["POST"])
    def api_solve():
        """Solve with the simplex and, when possible, with the graphical method."""
        return jsonify(solve_payload(read_json()))

    @app.route("/api/dual", methods=["POST"])
    def api_dual():
        """Return the dual, its solution, the rules and the shadow prices."""
        return jsonify(dual_payload(read_json()))

    @app.route("/api/check", methods=["POST"])
    def api_check():
        """Run complementary slackness on a proposed solution."""
        return jsonify(check_payload(read_json()))

    @app.route("/api/sensitivity", methods=["POST"])
    def api_sensitivity():
        """Return all optimality and validity ranges."""
        return jsonify(sensitivity_payload(read_json()))

    @app.route("/api/postoptimal", methods=["POST"])
    def api_postoptimal():
        """Return the Chapter 4 course derivation for every coefficient and b."""
        return jsonify(postoptimal_payload(read_json()))

    @app.route("/api/zcurve", methods=["POST"])
    def api_zcurve():
        """Return the exact objective curve along one parameter."""
        return jsonify(zcurve_payload(read_json()))

    @app.route("/api/whatif", methods=["POST"])
    def api_whatif():
        """Answer a slider move with a formula result or a re-solve."""
        return jsonify(whatif_payload(read_json()))

    @app.route("/api/report/<fmt>", methods=["POST"])
    def api_report(fmt):
        """Download the full report or export in any supported format."""
        report, mimetype, filename = report_payload(fmt, read_json())
        return send_file(
            BytesIO(report), mimetype=mimetype, as_attachment=True,
            download_name=filename,
        )

    @app.route("/api/verify", methods=["POST"])
    def api_verify():
        """Compare our answer with docplex when the optional solver is installed."""
        return jsonify(verify_payload(read_json()))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
