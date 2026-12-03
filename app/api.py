"""Flask API + tiny web page.

POST /api/audit  {"url": "...", "max_pages": 20, "use_llm": true}  ->  audit JSON
GET  /api/health                                                    ->  {"status": "ok"}
GET  /                                                              ->  the web page
"""
import threading

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from . import config
from .audit import run_audit
from .crawler import StartUrlError
from .fetcher import Fetcher
from .llm import client_from_env, describe_client
from .url_utils import InvalidURL, normalize_user_url

STATUS_FOR_CODE = {
    "site_unreachable": 502, "start_url_failed": 502, "not_html": 422,
    "blocked_by_robots": 422, "blocked_target": 422,
}


def error_response(code: str, message: str, http_status: int, **extra):
    body = {"error": {"code": code, "message": message, **extra}}
    return jsonify(body), http_status


def create_app(fetcher=None, llm_client="env", allow_private=None, crawl_delay=None, static_dir=None):
    """Factory. Tests pass a fake `fetcher` and `llm_client`; production uses the defaults."""
    import os
    app = Flask(__name__, static_folder=None)
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024          # a request is ~100 bytes; 10 KB is plenty
    private_ok = config.allow_private_hosts() if allow_private is None else allow_private
    delay = config.CRAWL_DELAY if crawl_delay is None else crawl_delay
    slots = threading.BoundedSemaphore(config.MAX_CONCURRENT_AUDITS)
    static_dir = static_dir or os.path.join(os.path.dirname(__file__), "static")

    @app.get("/")
    def home():
        return send_from_directory(static_dir, "index.html")

    @app.get("/api/health")
    def health():
        client = client_from_env() if llm_client == "env" else llm_client
        return jsonify({"status": "ok", "llm": describe_client(client)})

    @app.post("/api/audit")
    def audit():
        payload = request.get_json(force=True, silent=True)
        if not isinstance(payload, dict):
            return error_response("invalid_json", "Send a JSON object such as {\"url\": \"https://example.com\"}.", 400)
        if "url" not in payload or payload["url"] in (None, ""):
            return error_response("missing_url", "The 'url' field is required.", 400)
        try:
            url = normalize_user_url(payload["url"])
        except InvalidURL as exc:
            return error_response("invalid_url", str(exc), 422)

        max_pages = payload.get("max_pages", config.DEFAULT_MAX_PAGES)
        if isinstance(max_pages, bool) or not isinstance(max_pages, int) \
                or not 1 <= max_pages <= config.HARD_MAX_PAGES:
            return error_response("invalid_max_pages",
                                  f"max_pages must be a whole number from 1 to {config.HARD_MAX_PAGES}.", 422)
        use_llm = payload.get("use_llm", True)
        if not isinstance(use_llm, bool):
            return error_response("invalid_use_llm", "use_llm must be true or false.", 422)

        if not slots.acquire(blocking=False):
            return error_response("busy", "Too many audits are running. Try again in a minute.", 429)
        try:
            site_fetcher = fetcher or Fetcher(allow_private=private_ok)
            client = client_from_env() if llm_client == "env" else llm_client
            result = run_audit(url, site_fetcher, llm_client=client, max_pages=max_pages,
                               use_llm=use_llm, delay=delay)
            return jsonify(result)
        except StartUrlError as exc:
            extra = {"upstream_status": exc.upstream_status} if exc.upstream_status else {}
            return error_response(exc.code, exc.message, STATUS_FOR_CODE.get(exc.code, 502), **extra)
        finally:
            slots.release()

    @app.errorhandler(HTTPException)
    def http_error(exc):
        codes = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large"}
        return error_response(codes.get(exc.code, "http_error"), exc.description, exc.code)

    @app.errorhandler(Exception)
    def unexpected(exc):                                   # never leak a stack trace to the client
        app.logger.exception("unexpected error")
        return error_response("internal_error", "Something went wrong while auditing this site.", 500)

    return app


app = None


def get_app():
    global app
    if app is None:
        app = create_app()
    return app
