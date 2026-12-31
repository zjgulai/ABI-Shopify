"""Lightweight orchestrator runtime daemon with fail-closed readiness probe."""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .registry import ROUTINE_DEFINITIONS
from .scheduler import RoutineOrchestrator

DEFAULT_HEALTH_HOST = "127.0.0.1"
DEFAULT_HEALTH_PORT = 8090
EXPECTED_ROUTINES_COUNT = 24
_DEFAULT_HEALTH_TENANT = "tnt_healthcheck"
_DEFAULT_HEALTH_STORE = "str_healthcheck"


def detect_runtime_lake_engine() -> str:
    """Detect lakehouse engine honestly via connectors package or duckdb probe."""
    try:
        from connectors.order_lakehouse import detect_lake_engine

        return str(detect_lake_engine())
    except Exception:
        if importlib.util.find_spec("duckdb") is not None:
            return "duckdb_parquet"
        return "stdlib_jsonl_archive"


def detect_runtime_image_engine() -> str:
    """Detect image processing backend honestly (matches visual_theme_ops)."""
    if importlib.util.find_spec("PIL") is not None:
        return "pillow"
    return "stdlib_png"


def verify_orchestrator_ready(orchestrator: RoutineOrchestrator) -> int:
    """Ensure all 24 canonical routines load cleanly into the orchestrator."""
    views = orchestrator.list_routines(_DEFAULT_HEALTH_TENANT, _DEFAULT_HEALTH_STORE)
    count = len(views)
    if count != EXPECTED_ROUTINES_COUNT or len(ROUTINE_DEFINITIONS) != EXPECTED_ROUTINES_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_ROUTINES_COUNT} orchestrator routines, loaded {count}"
        )
    return count


def build_healthz_payload(
    orchestrator: RoutineOrchestrator | None = None,
) -> dict[str, Any]:
    """Build deterministic JSON payload for GET /healthz."""
    orch = orchestrator if orchestrator is not None else RoutineOrchestrator()
    routines_count = verify_orchestrator_ready(orch)
    return {
        "status": "ok",
        "service": "abi-shopify-orchestrator",
        "routines_count": routines_count,
        "lake_engine": detect_runtime_lake_engine(),
        "image_engine": detect_runtime_image_engine(),
    }


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_health_server(
    host: str = DEFAULT_HEALTH_HOST,
    port: int = DEFAULT_HEALTH_PORT,
    orchestrator: RoutineOrchestrator | None = None,
) -> ThreadingHTTPServer:
    """Create a bound HTTP server serving GET /healthz for the orchestrator daemon."""
    orch = orchestrator if orchestrator is not None else RoutineOrchestrator()
    verify_orchestrator_ready(orch)

    class _HealthHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                try:
                    payload = build_healthz_payload(orch)
                    self._send_json(HTTPStatus.OK, payload)
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        {"status": "error", "detail": str(exc)},
                    )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

    return _ReusableThreadingHTTPServer((host, port), _HealthHandler)


def main() -> int:
    """Run the orchestrator health daemon until SIGTERM or SIGINT."""
    host = os.getenv("ORCHESTRATOR_HEALTH_HOST", DEFAULT_HEALTH_HOST).strip() or DEFAULT_HEALTH_HOST
    raw_port = os.getenv("ORCHESTRATOR_HEALTH_PORT", str(DEFAULT_HEALTH_PORT)).strip()
    try:
        port = int(raw_port)
    except ValueError:
        print(f"Invalid ORCHESTRATOR_HEALTH_PORT: {raw_port!r}", file=sys.stderr, flush=True)
        return 2

    orchestrator = RoutineOrchestrator()
    payload = build_healthz_payload(orchestrator)
    server = create_health_server(host=host, port=port, orchestrator=orchestrator)

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
    thread.start()
    print(
        json.dumps(
            {
                "event": "orchestrator_daemon_started",
                "listen": f"{host}:{server.server_address[1]}",
                **payload,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )

    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=0.5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
