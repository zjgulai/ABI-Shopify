"""Isolated HTTP runtime server for Liquid strict2 audit and Checkout E2E replay."""

from __future__ import annotations

import dataclasses
import json
import os
import signal
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .checkout_e2e import (
    CheckoutE2EScenario,
    detect_checkout_runner,
    run_checkout_e2e_verification,
)
from .liquid_sandbox import audit_liquid_template, detect_liquid_engine

DEFAULT_SANDBOX_HOST = "0.0.0.0"
DEFAULT_SANDBOX_PORT = 8080
MAX_BODY_BYTES = 1024 * 1024

_SCENARIO_ALLOWED_FIELDS: frozenset[str] = frozenset(
    f.name for f in dataclasses.fields(CheckoutE2EScenario)
)


def parse_strict_offline(raw: str | None = None) -> bool:
    """Parse SANDBOX_STRICT_OFFLINE env flag (defaults to fail-closed True)."""
    val = os.getenv("SANDBOX_STRICT_OFFLINE", "true") if raw is None else raw
    return val.strip().lower() not in {"0", "false", "no", "off"}


def build_healthz_payload() -> dict[str, Any]:
    """Build deterministic health response reporting real detected sandbox engines."""
    return {
        "status": "ok",
        "service": "abi-shopify-sandbox",
        "liquid_engine": detect_liquid_engine(),
        "checkout_runner": detect_checkout_runner(),
        "strict_offline": parse_strict_offline(),
    }


def handle_liquid_audit_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and execute an offline Liquid strict2 template audit."""
    template = payload.get("template")
    if template is None and "template_source" in payload:
        template = payload.get("template_source")
    if not isinstance(template, str):
        raise ValueError("'template' must be a string")

    kwargs: dict[str, Any] = {}
    if payload.get("allowed_variables") is not None:
        if not isinstance(payload["allowed_variables"], list):
            raise ValueError("'allowed_variables' must be a list of strings")
        kwargs["allowed_variables"] = [str(v) for v in payload["allowed_variables"]]
    if "metafields_json" in payload and payload["metafields_json"] is not None:
        kwargs["metafields_json"] = payload["metafields_json"]
    if "render_score_limit" in payload and payload["render_score_limit"] is not None:
        kwargs["render_score_limit"] = int(payload["render_score_limit"])
    if "collection_size_hint" in payload and payload["collection_size_hint"] is not None:
        kwargs["collection_size_hint"] = int(payload["collection_size_hint"])
    if payload.get("forbidden_filters") is not None:
        if not isinstance(payload["forbidden_filters"], list):
            raise ValueError("'forbidden_filters' must be a list of strings")
        kwargs["forbidden_filters"] = [str(v) for v in payload["forbidden_filters"]]
    if payload.get("force_engine") is not None:
        kwargs["force_engine"] = str(payload["force_engine"])

    report = audit_liquid_template(template, **kwargs)
    return dataclasses.asdict(report)


def handle_checkout_e2e_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and execute an isolated zero-network checkout E2E replay."""
    unknown = set(payload.keys()) - _SCENARIO_ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"Unsupported checkout E2E fields: {sorted(unknown)}")

    cleaned = dict(payload)
    if "variant_properties" in cleaned and cleaned["variant_properties"] is not None:
        raw_props = cleaned["variant_properties"]
        if not isinstance(raw_props, list) or not all(isinstance(item, dict) for item in raw_props):
            raise ValueError("'variant_properties' must be a list of objects")
        cleaned["variant_properties"] = tuple(
            {str(k): str(v) for k, v in item.items()} for item in raw_props
        )

    scenario = CheckoutE2EScenario(**cleaned)
    report = run_checkout_e2e_verification(scenario)
    return dataclasses.asdict(report)


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_sandbox_server(
    host: str = DEFAULT_SANDBOX_HOST,
    port: int = DEFAULT_SANDBOX_PORT,
) -> ThreadingHTTPServer:
    """Create a bound sandbox HTTP server exposing healthz, Liquid audit, and E2E."""

    class _SandboxHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: HTTPStatus, body_obj: dict[str, Any]) -> None:
            raw = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_object(self, *, allow_empty: bool = False) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0").strip()
            try:
                content_length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header") from exc
            if content_length < 0 or content_length > MAX_BODY_BYTES:
                raise ValueError(f"Request body exceeds limit ({MAX_BODY_BYTES} bytes)")
            if content_length == 0:
                if allow_empty:
                    return {}
                raise ValueError("Request body must be a JSON object")
            data = self.rfile.read(content_length)
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("Malformed JSON request body") from exc
            if not isinstance(parsed, dict):
                raise ValueError("Request body must be a JSON object")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                self._send_json(HTTPStatus.OK, build_healthz_payload())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            try:
                if path == "/v1/liquid/audit":
                    req_obj = self._read_json_object(allow_empty=False)
                    self._send_json(HTTPStatus.OK, handle_liquid_audit_request(req_obj))
                    return
                if path == "/v1/checkout/e2e":
                    req_obj = self._read_json_object(allow_empty=True)
                    self._send_json(HTTPStatus.OK, handle_checkout_e2e_request(req_obj))
                    return
            except (ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"detail": str(exc)})
                return
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"detail": str(exc)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

    return _ReusableThreadingHTTPServer((host, port), _SandboxHandler)


def main() -> int:
    """Run the sandbox HTTP server until SIGTERM or SIGINT."""
    host = os.getenv("SANDBOX_HOST", DEFAULT_SANDBOX_HOST).strip() or DEFAULT_SANDBOX_HOST
    raw_port = os.getenv("SANDBOX_PORT", str(DEFAULT_SANDBOX_PORT)).strip()
    try:
        port = int(raw_port)
    except ValueError:
        print(f"Invalid SANDBOX_PORT: {raw_port!r}", file=sys.stderr, flush=True)
        return 2

    payload = build_healthz_payload()
    server = create_sandbox_server(host=host, port=port)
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
                "event": "sandbox_server_started",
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
