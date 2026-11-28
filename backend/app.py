"""
AeroPulse • Urban Air Quality Intelligence Platform
Flask Application Factory & Entrypoint
"""

import os
from flask import Flask, jsonify, send_from_directory
from config import Config
from routes import api_bp
from database import is_database_configured, run_migrations, seed_reference_catalog


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.register_blueprint(api_bp)

    if is_database_configured() and Config.DB_AUTO_MIGRATE:
        try:
            run_migrations()
            seed_reference_catalog()
        except Exception as exc:
            # Never crash app startup on transient DB outage; /api/health/database surfaces status.
            print(f"[AeroPulse DB] Auto-migration skipped ({type(exc).__name__}).")

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        return response

    @app.route("/", methods=["GET"])
    def serve_index():
        if os.path.exists(os.path.join(Config.FRONTEND_DIR, "index.html")):
            return send_from_directory(Config.FRONTEND_DIR, "index.html")
        return jsonify({"service": Config.APP_NAME, "status": "ok"}), 200

    @app.route("/<path:filename>", methods=["GET"])
    def serve_frontend_assets(filename):
        target = os.path.join(Config.FRONTEND_DIR, filename)
        if os.path.isfile(target):
            return send_from_directory(Config.FRONTEND_DIR, filename)
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Endpoint not found"}), 404

    @app.errorhandler(500)
    def internal_error(_err):
        return jsonify({"error": "Internal server error"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    print(f"Starting {Config.APP_NAME} v{Config.VERSION} on http://127.0.0.1:{Config.PORT}")
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
