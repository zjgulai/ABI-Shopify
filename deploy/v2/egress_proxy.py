"""Stdlib-only fail-closed forward egress proxy enforcing egress-allowlist.conf."""

from __future__ import annotations

import ipaddress, json, os, re, select, signal, socket, threading
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterable

DEFAULT_ALLOWLIST_PATH = "/etc/abi-egress/allowlist.conf"
DEFAULT_LISTEN_HOST, DEFAULT_LISTEN_PORT = "0.0.0.0", 3128
TUNNEL_IDLE_TIMEOUT_SEC, UPSTREAM_CONNECT_TIMEOUT_SEC = 60.0, 10.0
_VALID_HOST_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


@dataclass(frozen=True)
class EgressPolicy:
    default_policy: str = "DENY"
    listen_port: int = DEFAULT_LISTEN_PORT
    allowed_methods: frozenset[str] = frozenset({"CONNECT"})
    allowed_ports: frozenset[int] = frozenset({443})
    allow_raw_ip_literals: bool = False
    allow_hosts: frozenset[str] = frozenset()
    allow_suffixes: tuple[str, ...] = ()
    deny_cidrs: tuple[IPNetwork, ...] = ()


def parse_allowlist_text(text: str) -> EgressPolicy:
    listen_port, allow_raw_ips = DEFAULT_LISTEN_PORT, False
    methods, ports, hosts = set[str](), set[int](), set[str]()
    suffixes, cidrs = list[str](), list[IPNetwork]()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (p.strip() for p in line.split("=", 1))
        if not key or not value:
            continue
        if key == "LISTEN_PORT":
            listen_port = int(value)
        elif key == "ALLOWED_METHODS":
            methods.update(m.strip().upper() for m in value.split(",") if m.strip())
        elif key == "ALLOWED_PORTS":
            ports.update(int(p.strip()) for p in value.split(",") if p.strip())
        elif key == "ALLOW_RAW_IP_LITERALS":
            allow_raw_ips = value.lower() in {"true", "1", "yes"}
        elif key == "ALLOW_HOST":
            hosts.add(value.lower().rstrip("."))
        elif key == "ALLOW_SUFFIX":
            sfx = value.lower().rstrip(".")
            suffixes.append(sfx if sfx.startswith(".") else f".{sfx}")
        elif key == "DENY_CIDR":
            cidrs.append(ipaddress.ip_network(value, strict=False))
    return EgressPolicy(
        default_policy="DENY",
        listen_port=listen_port,
        allowed_methods=frozenset(methods or {"CONNECT"}),
        allowed_ports=frozenset(ports or {443}),
        allow_raw_ip_literals=allow_raw_ips,
        allow_hosts=frozenset(hosts),
        allow_suffixes=tuple(dict.fromkeys(suffixes)),
        deny_cidrs=tuple(cidrs),
    )


def load_allowlist_policy(path: str | Path | None = None) -> EgressPolicy:
    target = Path(path if path is not None else os.getenv("EGRESS_ALLOWLIST_PATH", DEFAULT_ALLOWLIST_PATH))
    return parse_allowlist_text(target.read_text(encoding="utf-8")) if target.is_file() else EgressPolicy()


def _ip_denied(addr: IPAddress, deny_cidrs: tuple[IPNetwork, ...]) -> bool:
    addrs = [addr] + ([addr.ipv4_mapped] if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped else [])
    return any(c.version == net.version and c in net for c in addrs for net in deny_cidrs)


def parse_connect_authority(authority: str) -> tuple[str, int] | None:
    raw = authority.strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1 or end + 2 > len(raw) or raw[end + 1] != ":":
            return None
        host, port_str = raw[1:end], raw[end + 2 :]
    elif raw.count(":") == 1:
        host, port_str = raw.split(":", 1)
    else:
        return None
    if not host or not port_str.isdigit():
        return None
    port = int(port_str)
    return (host, port) if 1 <= port <= 65535 else None


def evaluate_target(
    policy: EgressPolicy, method: str, host: str, port: int, *, resolved_ips: Iterable[str] | None = None
) -> tuple[bool, str]:
    if policy.default_policy != "DENY":
        return False, "NON_DENY_DEFAULT_REJECTED"
    if method.upper() not in policy.allowed_methods:
        return False, "METHOD_NOT_ALLOWED"
    if port not in policy.allowed_ports:
        return False, "PORT_NOT_ALLOWED"
    cleaned = host.strip().lower()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    cleaned = cleaned.rstrip(".")
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False, "INVALID_HOST"
    try:
        ip_literal: IPAddress | None = ipaddress.ip_address(cleaned)
    except ValueError:
        ip_literal = None
    if ip_literal is not None:
        if _ip_denied(ip_literal, policy.deny_cidrs):
            return False, "DENY_CIDR"
        if not policy.allow_raw_ip_literals:
            return False, "RAW_IP_DENIED"
        return (True, "ALLOWED") if cleaned in policy.allow_hosts else (False, "HOST_NOT_ALLOWLISTED")
    if not _VALID_HOST_RE.match(cleaned):
        return False, "INVALID_HOSTNAME"
    suffix_ok = any(
        cleaned.endswith(s) and len(cleaned) > len(s) and not cleaned[: -len(s)].endswith(".")
        for s in policy.allow_suffixes
    )
    if cleaned not in policy.allow_hosts and not suffix_ok:
        return False, "HOST_NOT_ALLOWLISTED"
    for raw_ip in resolved_ips or ():
        try:
            addr = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False, "INVALID_RESOLVED_IP"
        if _ip_denied(addr, policy.deny_cidrs):
            return False, "RESOLVED_IP_DENIED_CIDR"
    return True, "ALLOWED"


def build_healthz_payload(policy: EgressPolicy) -> dict[str, Any]:
    return {
        "status": "ok", "service": "abi-shopify-egress-proxy", "default_policy": policy.default_policy,
        "allowed_methods": sorted(policy.allowed_methods), "allowed_ports": sorted(policy.allowed_ports),
        "allow_raw_ip_literals": policy.allow_raw_ip_literals, "allow_hosts_count": len(policy.allow_hosts),
        "allow_suffixes_count": len(policy.allow_suffixes), "deny_cidrs_count": len(policy.deny_cidrs),
    }


def _relay_bidirectional(client_sock: socket.socket, upstream_sock: socket.socket) -> None:
    sockets = (client_sock, upstream_sock)
    try:
        while True:
            readable, _, errored = select.select(sockets, (), sockets, TUNNEL_IDLE_TIMEOUT_SEC)
            if errored or not readable:
                return
            for sock in readable:
                chunk = sock.recv(16384)
                if not chunk:
                    return
                (upstream_sock if sock is client_sock else client_sock).sendall(chunk)
    except OSError:
        return


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_egress_server(
    policy: EgressPolicy, host: str = DEFAULT_LISTEN_HOST, port: int | None = None
) -> ThreadingHTTPServer:
    listen_port = policy.listen_port if port is None else port

    class _Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        log_message = lambda self, format, *args: None  # noqa: E731

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def _reject(self) -> None:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "EGRESS_DENIED", "reason": "METHOD_NOT_ALLOWED"})

        def do_GET(self) -> None:  # noqa: N802
            if self.path.split("?", 1)[0] == "/healthz":
                self._send_json(HTTPStatus.OK, build_healthz_payload(policy))
            else:
                self._reject()

        do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _reject

        def do_CONNECT(self) -> None:  # noqa: N802
            parsed = parse_connect_authority(self.path)
            if parsed is None:
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "EGRESS_DENIED", "reason": "INVALID_AUTHORITY"})
            host_name, target_port = parsed
            ok, reason = evaluate_target(policy, "CONNECT", host_name, target_port)
            if not ok:
                return self._send_json(HTTPStatus.FORBIDDEN, {"error": "EGRESS_DENIED", "reason": reason})
            try:
                infos = socket.getaddrinfo(host_name, target_port, type=socket.SOCK_STREAM)
            except OSError:
                return self._send_json(HTTPStatus.BAD_GATEWAY, {"error": "DNS_RESOLUTION_FAILED"})
            ok_dns, reason_dns = evaluate_target(
                policy, "CONNECT", host_name, target_port, resolved_ips=[str(i[4][0]) for i in infos]
            )
            if not ok_dns:
                return self._send_json(HTTPStatus.FORBIDDEN, {"error": "EGRESS_DENIED", "reason": reason_dns})
            family, socktype, proto, _, sockaddr = infos[0]
            upstream = socket.socket(family, socktype, proto)
            try:
                upstream.settimeout(UPSTREAM_CONNECT_TIMEOUT_SEC)
                upstream.connect(sockaddr)
                upstream.settimeout(None)
                self.wfile.write(b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: abi-egress\r\n\r\n")
                self.wfile.flush()
                _relay_bidirectional(self.connection, upstream)
            except OSError:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": "UPSTREAM_CONNECT_FAILED"})
            finally:
                upstream.close()

    return _ReusableThreadingHTTPServer((host, listen_port), _Handler)


def main() -> int:
    policy = load_allowlist_policy()
    host = os.getenv("EGRESS_LISTEN_HOST", DEFAULT_LISTEN_HOST).strip() or DEFAULT_LISTEN_HOST
    port = int(os.getenv("EGRESS_LISTEN_PORT", str(policy.listen_port)).strip())
    server, stop = create_egress_server(policy, host=host, port=port), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
    thread.start()
    print(json.dumps({"event": "egress_proxy_started", "listen": f"{host}:{port}", **build_healthz_payload(policy)}), flush=True)
    try:
        while not stop.is_set():
            stop.wait(timeout=0.5)
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
