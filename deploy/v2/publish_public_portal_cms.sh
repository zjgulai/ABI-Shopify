#!/usr/bin/env bash
# ABI-Shopify OS v2 — OpenSSL CMS encrypted packaging, fail-closed atomic deploy, and rollback
# for the Screen 07 zero-credential read-only public portal.
#
# Subcommands:
#   --package  | package   Build static portal, verify safety, manifest + tar.gz + CMS encrypt
#   --deploy   | deploy    Validate target root & marker, decrypt, verify manifest + safety, atomic swap
#   --rollback | rollback  Validate target root & marker, verify backup manifest, atomic restore & verify
#
# Exit codes:
#   20  Invalid CLI arguments / missing required input
#   21  Target root (or live/backup subdir) is a symlink (fail closed)
#   22  Target root missing or .abi-portal-root marker missing/symlink/content mismatch
#   31  CMS decryption failed
#   32  Archive extraction or manifest integrity verification failed
#   33  Security / visual / anti-jargon compliance scan failed
#   41  Rollback backup directory missing
#   42  Rollback backup manifest missing or corrupted
#   43  Post-rollback tree hash mismatch

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
BUILDER_SCRIPT="${REPO_ROOT}/scripts/v2/build_public_portal.py"
MARKER_NAME=".abi-portal-root"
MARKER_EXPECTED="abi-shopify-public-portal"
CURRENT_MANIFEST="current.manifest.sha256"
PREVIOUS_MANIFEST="previous.manifest.sha256"

MODE=""
CERT_PATH="${CMS_CERT:-}"
KEY_PATH="${CMS_KEY:-}"
BUNDLE_PATH="${CMS_BUNDLE:-}"
TARGET_ROOT="${TARGET_ROOT:-}"
SNAPSHOT_JSON="${SNAPSHOT_JSON:-}"
PORTAL_SOURCE="${PORTAL_SOURCE:-}"

WORK_DIR=""
SWAP_STAGE=""
STALE_BACKUP=""
NEW_MANIFEST_TMP=""

cleanup() {
  if [[ -n "${WORK_DIR}" && -d "${WORK_DIR}" ]]; then
    rm -rf "${WORK_DIR}"
  fi
  if [[ -n "${SWAP_STAGE}" && -d "${SWAP_STAGE}" ]]; then
    rm -rf "${SWAP_STAGE}"
  fi
  if [[ -n "${STALE_BACKUP}" && -d "${STALE_BACKUP}" ]]; then
    rm -rf "${STALE_BACKUP}"
  fi
  if [[ -n "${NEW_MANIFEST_TMP}" && -f "${NEW_MANIFEST_TMP}" ]]; then
    rm -f "${NEW_MANIFEST_TMP}"
  fi
}
trap cleanup EXIT INT TERM

usage() {
  cat >&2 <<'EOF'
Usage:
  publish_public_portal_cms.sh --package  --cert CERT --bundle OUT.cms [--snapshot-json SNAP.json | --portal-source DIR]
  publish_public_portal_cms.sh --deploy   --key KEY   --bundle IN.cms  --target-root DIR
  publish_public_portal_cms.sh --rollback --target-root DIR

Also accepts positional verbs: package | deploy | rollback
Environment fallbacks: OPENSSL_BIN, CMS_CERT, CMS_KEY, CMS_BUNDLE, TARGET_ROOT, SNAPSHOT_JSON, PORTAL_SOURCE
EOF
}

resolve_openssl() {
  if [[ -n "${OPENSSL_BIN:-}" && -x "${OPENSSL_BIN}" ]]; then
    printf '%s\n' "${OPENSSL_BIN}"
  elif [[ -x /opt/homebrew/opt/openssl@3/bin/openssl ]]; then
    printf '%s\n' /opt/homebrew/opt/openssl@3/bin/openssl
  elif command -v openssl >/dev/null 2>&1; then
    command -v openssl
  else
    echo "ERROR: openssl binary not found" >&2
    exit 10
  fi
}

strip_trailing_slash() {
  local p="$1"
  while [[ "${p}" != "/" && "${p}" == */ ]]; do
    p="${p%/}"
  done
  printf '%s\n' "${p}"
}

validate_target_root() {
  if [[ -z "${TARGET_ROOT}" ]]; then
    echo "ERROR: --target-root is required" >&2
    exit 20
  fi
  TARGET_ROOT="$(strip_trailing_slash "${TARGET_ROOT}")"

  # Reject symlink TARGET_ROOT before any directory check.
  if [[ -L "${TARGET_ROOT}" ]]; then
    echo "ERROR: TARGET_ROOT must not be a symlink: ${TARGET_ROOT}" >&2
    exit 21
  fi
  if [[ ! -d "${TARGET_ROOT}" ]]; then
    echo "ERROR: TARGET_ROOT does not exist or is not a directory: ${TARGET_ROOT}" >&2
    exit 22
  fi

  local marker="${TARGET_ROOT}/${MARKER_NAME}"
  if [[ -L "${marker}" ]]; then
    echo "ERROR: Marker file must not be a symlink: ${marker}" >&2
    exit 22
  fi
  if [[ ! -f "${marker}" ]]; then
    echo "ERROR: Missing required marker file: ${marker}" >&2
    exit 22
  fi

  python3 - "${marker}" "${MARKER_EXPECTED}" <<'PY'
import sys
from pathlib import Path

marker_path = Path(sys.argv[1])
expected = (sys.argv[2] + "\n").encode("utf-8")
actual = marker_path.read_bytes()
if actual != expected:
    print(
        f"ERROR: Marker content mismatch in {marker_path}: expected exact {expected!r}",
        file=sys.stderr,
    )
    raise SystemExit(22)
PY

  if [[ -L "${TARGET_ROOT}/html" ]]; then
    echo "ERROR: Live directory must not be a symlink: ${TARGET_ROOT}/html" >&2
    exit 21
  fi
  if [[ -L "${TARGET_ROOT}/previous_backup" ]]; then
    echo "ERROR: Backup directory must not be a symlink: ${TARGET_ROOT}/previous_backup" >&2
    exit 21
  fi
}

scan_site_dir() {
  local site_dir="$1"
  python3 - "${REPO_ROOT}" "${site_dir}" <<'PY'
import importlib.util
import sys
from pathlib import Path

repo_root = Path(sys.argv[1])
site_dir = Path(sys.argv[2])
builder_path = repo_root / "scripts" / "v2" / "build_public_portal.py"

spec = importlib.util.spec_from_file_location("abi_portal_builder", builder_path)
if spec is None or spec.loader is None:
    print(f"ERROR: Cannot load builder module from {builder_path}", file=sys.stderr)
    raise SystemExit(33)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

if not site_dir.is_dir():
    print(f"ERROR: Site directory missing: {site_dir}", file=sys.stderr)
    raise SystemExit(33)

forbidden_suffixes = {".py", ".sh", ".env", ".key", ".p12", ".pfx", "." + "pem"}
forbidden_names = {".env", ".git", ".DS_Store"}
text_suffixes = {".html", ".htm", ".css", ".js", ".svg", ".txt", ".json", ".xml"}

files = []
for entry in sorted(site_dir.rglob("*")):
    if entry.is_symlink():
        print(f"ERROR: Symlink forbidden in portal payload: {entry}", file=sys.stderr)
        raise SystemExit(33)
    if not entry.is_file():
        continue
    if entry.name in forbidden_names or entry.suffix.lower() in forbidden_suffixes:
        print(f"ERROR: Forbidden file in portal payload: {entry}", file=sys.stderr)
        raise SystemExit(33)
    files.append(entry)

if not files:
    print("ERROR: Portal payload contains zero files", file=sys.stderr)
    raise SystemExit(33)

index_file = site_dir / "index.html"
if not index_file.is_file():
    print("ERROR: Missing index.html in portal payload", file=sys.stderr)
    raise SystemExit(33)

for entry in files:
    if entry.suffix.lower() in text_suffixes:
        content = entry.read_text(encoding="utf-8")
        is_html = entry.suffix.lower() in {".html", ".htm"}
        try:
            builder.validate_text_safety(content, is_html=is_html)
        except builder.PortalBuildError as exc:
            print(f"ERROR: Security scan failed for {entry.relative_to(site_dir)}: {exc}", file=sys.stderr)
            raise SystemExit(33)

index_text = index_file.read_text(encoding="utf-8").lower()
if '<meta name="robots" content="noindex, nofollow"' not in index_text:
    print("ERROR: index.html missing required noindex, nofollow robots meta tag", file=sys.stderr)
    raise SystemExit(33)
PY
}

write_manifest() {
  local site_dir="$1"
  local manifest_path="$2"
  python3 - "${site_dir}" "${manifest_path}" <<'PY'
import hashlib
import sys
from pathlib import Path

site_dir = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])

entries = []
total_bytes = 0
for path in sorted(p for p in site_dir.rglob("*") if p.is_file()):
    rel = path.relative_to(site_dir).as_posix()
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    size = len(data)
    total_bytes += size
    entries.append(f"{digest}  {size}  {rel}")

tree_hash = hashlib.sha256(("\n".join(entries) + "\n").encode("utf-8")).hexdigest()
header = [
    "# abi-shopify-public-portal-manifest v1",
    f"# file_count={len(entries)}",
    f"# total_bytes={total_bytes}",
    f"# tree_sha256={tree_hash}",
]
manifest_path.write_text("\n".join(header + entries) + "\n", encoding="utf-8")
print(f"file_count={len(entries)} total_bytes={total_bytes} tree_sha256={tree_hash}")
PY
}

verify_manifest() {
  local site_dir="$1"
  local manifest_path="$2"
  local fail_code="$3"
  python3 - "${site_dir}" "${manifest_path}" "${fail_code}" <<'PY'
import hashlib
import sys
from pathlib import Path

site_dir = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
fail_code = int(sys.argv[3])

if not manifest_path.is_file() or manifest_path.is_symlink():
    print(f"ERROR: Missing or invalid manifest: {manifest_path}", file=sys.stderr)
    raise SystemExit(fail_code)
if not site_dir.is_dir() or site_dir.is_symlink():
    print(f"ERROR: Missing or invalid site directory: {site_dir}", file=sys.stderr)
    raise SystemExit(fail_code)

lines = manifest_path.read_text(encoding="utf-8").splitlines()
meta = {}
expected_entries = {}
ordered_lines = []
for line in lines:
    if not line.strip():
        continue
    if line.startswith("# "):
        body = line[2:]
        if "=" in body:
            k, v = body.split("=", 1)
            meta[k.strip()] = v.strip()
        continue
    parts = line.split("  ", 2)
    if len(parts) != 3:
        print(f"ERROR: Malformed manifest line: {line!r}", file=sys.stderr)
        raise SystemExit(fail_code)
    digest, size_str, rel = parts
    if rel.startswith("/") or ".." in Path(rel).parts:
        print(f"ERROR: Unsafe manifest path: {rel!r}", file=sys.stderr)
        raise SystemExit(fail_code)
    expected_entries[rel] = (digest, int(size_str))
    ordered_lines.append(line)

if not expected_entries:
    print("ERROR: Manifest contains no file entries", file=sys.stderr)
    raise SystemExit(fail_code)

actual_entries = {}
actual_lines = []
total_bytes = 0
for path in sorted(p for p in site_dir.rglob("*")):
    if path.is_symlink():
        print(f"ERROR: Unexpected symlink in site directory: {path}", file=sys.stderr)
        raise SystemExit(fail_code)
    if not path.is_file():
        continue
    rel = path.relative_to(site_dir).as_posix()
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    size = len(data)
    actual_entries[rel] = (digest, size)
    actual_lines.append(f"{digest}  {size}  {rel}")
    total_bytes += size

if set(actual_entries.keys()) != set(expected_entries.keys()):
    print(
        f"ERROR: File set mismatch: expected={sorted(expected_entries)} actual={sorted(actual_entries)}",
        file=sys.stderr,
    )
    raise SystemExit(fail_code)

for rel, (exp_digest, exp_size) in expected_entries.items():
    act_digest, act_size = actual_entries[rel]
    if act_digest != exp_digest or act_size != exp_size:
        print(
            f"ERROR: Digest/size mismatch for {rel}: expected=({exp_digest},{exp_size}) actual=({act_digest},{act_size})",
            file=sys.stderr,
        )
        raise SystemExit(fail_code)

actual_tree_hash = hashlib.sha256(("\n".join(actual_lines) + "\n").encode("utf-8")).hexdigest()
expected_tree_hash = meta.get("tree_sha256", "")
expected_count = meta.get("file_count", "")
expected_bytes = meta.get("total_bytes", "")

if str(len(actual_entries)) != expected_count:
    print(f"ERROR: file_count mismatch: expected={expected_count} actual={len(actual_entries)}", file=sys.stderr)
    raise SystemExit(fail_code)
if str(total_bytes) != expected_bytes:
    print(f"ERROR: total_bytes mismatch: expected={expected_bytes} actual={total_bytes}", file=sys.stderr)
    raise SystemExit(fail_code)
if actual_tree_hash != expected_tree_hash:
    print(
        f"ERROR: tree_sha256 mismatch: expected={expected_tree_hash} actual={actual_tree_hash}",
        file=sys.stderr,
    )
    raise SystemExit(fail_code)

print(f"file_count={len(actual_entries)} total_bytes={total_bytes} tree_sha256={actual_tree_hash}")
PY
}

safe_extract_tar() {
  local archive_path="$1"
  local dest_dir="$2"
  python3 - "${archive_path}" "${dest_dir}" <<'PY'
import os
import sys
import tarfile
from pathlib import Path

archive_path = Path(sys.argv[1])
dest_dir = Path(sys.argv[2]).resolve()
dest_dir.mkdir(parents=True, exist_ok=True)

try:
    with tarfile.open(archive_path, "r:gz") as tf:
        members = tf.getmembers()
        if not members:
            print("ERROR: Empty tar.gz payload", file=sys.stderr)
            raise SystemExit(32)
        for m in members:
            name = m.name
            if name.startswith("/") or name.startswith("\\"):
                print(f"ERROR: Absolute path forbidden in archive: {name!r}", file=sys.stderr)
                raise SystemExit(32)
            parts = Path(name).parts
            if not parts or ".." in parts:
                print(f"ERROR: Path traversal forbidden in archive: {name!r}", file=sys.stderr)
                raise SystemExit(32)
            if parts[0] not in {"site", "manifest.sha256"}:
                print(f"ERROR: Unexpected top-level entry in archive: {name!r}", file=sys.stderr)
                raise SystemExit(32)
            if m.issym() or m.islnk() or m.isdev() or m.isfifo():
                print(f"ERROR: Unsafe tar entry type forbidden: {name!r}", file=sys.stderr)
                raise SystemExit(32)
            if not (m.isdir() or m.isfile()):
                print(f"ERROR: Unsupported tar entry type: {name!r}", file=sys.stderr)
                raise SystemExit(32)
            target = (dest_dir / name).resolve()
            if target != dest_dir and dest_dir not in target.parents:
                print(f"ERROR: Extracted path escapes destination: {name!r}", file=sys.stderr)
                raise SystemExit(32)

        for m in members:
            target = (dest_dir / m.name).resolve()
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
                os.chmod(target, 0o755)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(m)
                if src is None:
                    print(f"ERROR: Failed reading tar member: {m.name!r}", file=sys.stderr)
                    raise SystemExit(32)
                with src, open(target, "wb") as out:
                    out.write(src.read())
                os.chmod(target, 0o644)
except (tarfile.TarError, OSError, EOFError) as exc:
    print(f"ERROR: Corrupted or invalid tar.gz payload: {exc}", file=sys.stderr)
    raise SystemExit(32)
PY
}

cmd_package() {
  if [[ -z "${CERT_PATH}" || -z "${BUNDLE_PATH}" ]]; then
    echo "ERROR: --package requires --cert and --bundle" >&2
    exit 20
  fi
  if [[ ! -f "${CERT_PATH}" ]]; then
    echo "ERROR: Recipient certificate not found: ${CERT_PATH}" >&2
    exit 20
  fi

  local openssl_bin
  openssl_bin="$(resolve_openssl)"

  WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/abi_portal_pkg.XXXXXX")"
  mkdir -p "${WORK_DIR}/payload/site"

  if [[ -n "${PORTAL_SOURCE}" ]]; then
    if [[ ! -d "${PORTAL_SOURCE}" || -L "${PORTAL_SOURCE}" ]]; then
      echo "ERROR: Invalid --portal-source directory: ${PORTAL_SOURCE}" >&2
      exit 20
    fi
    cp -R "${PORTAL_SOURCE}/." "${WORK_DIR}/payload/site/"
  else
    local build_args=(--output "${WORK_DIR}/payload/site/index.html")
    if [[ -n "${SNAPSHOT_JSON}" ]]; then
      if [[ ! -f "${SNAPSHOT_JSON}" ]]; then
        echo "ERROR: Snapshot JSON not found: ${SNAPSHOT_JSON}" >&2
        exit 20
      fi
      build_args+=(--snapshot-json "${SNAPSHOT_JSON}")
    fi
    python3 "${BUILDER_SCRIPT}" "${build_args[@]}" >/dev/null
  fi

  scan_site_dir "${WORK_DIR}/payload/site"
  local manifest_info
  manifest_info="$(write_manifest "${WORK_DIR}/payload/site" "${WORK_DIR}/payload/manifest.sha256")"

  COPYFILE_DISABLE=1 tar -czf "${WORK_DIR}/payload.tar.gz" -C "${WORK_DIR}/payload" manifest.sha256 site

  local bundle_dir
  bundle_dir="$(dirname "${BUNDLE_PATH}")"
  mkdir -p "${bundle_dir}"
  local bundle_tmp="${WORK_DIR}/bundle.cms.tmp"

  "${openssl_bin}" cms -encrypt -binary -aes-256-cbc \
    -in "${WORK_DIR}/payload.tar.gz" \
    -out "${bundle_tmp}" \
    "${CERT_PATH}"

  mv -f "${bundle_tmp}" "${BUNDLE_PATH}"
  chmod 0600 "${BUNDLE_PATH}"
  echo "PACKAGE_OK bundle=${BUNDLE_PATH} ${manifest_info} openssl=${openssl_bin}"
}

cmd_deploy() {
  validate_target_root
  if [[ -z "${KEY_PATH}" || -z "${BUNDLE_PATH}" ]]; then
    echo "ERROR: --deploy requires --key and --bundle" >&2
    exit 20
  fi
  if [[ ! -f "${KEY_PATH}" ]]; then
    echo "ERROR: Recipient key not found: ${KEY_PATH}" >&2
    exit 20
  fi
  if [[ ! -f "${BUNDLE_PATH}" ]]; then
    echo "ERROR: Encrypted bundle not found: ${BUNDLE_PATH}" >&2
    exit 20
  fi

  local openssl_bin
  openssl_bin="$(resolve_openssl)"

  # Keep staging inside TARGET_ROOT so final directory swaps remain atomic on one filesystem.
  WORK_DIR="$(mktemp -d "${TARGET_ROOT}/.abi_deploy_work.XXXXXX")"

  if ! "${openssl_bin}" cms -decrypt -binary \
    -in "${BUNDLE_PATH}" \
    -inkey "${KEY_PATH}" \
    -out "${WORK_DIR}/payload.tar.gz" 2>"${WORK_DIR}/openssl.err"; then
    echo "ERROR: OpenSSL CMS decrypt failed" >&2
    cat "${WORK_DIR}/openssl.err" >&2 || true
    exit 31
  fi

  safe_extract_tar "${WORK_DIR}/payload.tar.gz" "${WORK_DIR}/extract"

  local manifest_info
  manifest_info="$(verify_manifest "${WORK_DIR}/extract/site" "${WORK_DIR}/extract/manifest.sha256" 32)"
  scan_site_dir "${WORK_DIR}/extract/site"

  SWAP_STAGE="${TARGET_ROOT}/.abi_new_stage.$$"
  mv "${WORK_DIR}/extract/site" "${SWAP_STAGE}"
  NEW_MANIFEST_TMP="${TARGET_ROOT}/.abi_new_manifest.$$"
  cp "${WORK_DIR}/extract/manifest.sha256" "${NEW_MANIFEST_TMP}"
  chmod 0644 "${NEW_MANIFEST_TMP}"

  local live_dir="${TARGET_ROOT}/html"
  local backup_dir="${TARGET_ROOT}/previous_backup"
  local cur_manifest="${TARGET_ROOT}/${CURRENT_MANIFEST}"
  local prev_manifest="${TARGET_ROOT}/${PREVIOUS_MANIFEST}"

  if [[ -d "${live_dir}" ]]; then
    if [[ -d "${backup_dir}" ]]; then
      STALE_BACKUP="${TARGET_ROOT}/.abi_stale_backup.$$"
      mv "${backup_dir}" "${STALE_BACKUP}"
    fi
    mv "${live_dir}" "${backup_dir}"
    if ! mv "${SWAP_STAGE}" "${live_dir}"; then
      # Best-effort immediate restore if swap unexpectedly fails.
      mv "${backup_dir}" "${live_dir}" || true
      if [[ -n "${STALE_BACKUP}" && -d "${STALE_BACKUP}" ]]; then
        mv "${STALE_BACKUP}" "${backup_dir}" || true
        STALE_BACKUP=""
      fi
      echo "ERROR: Atomic swap failed; live directory restored" >&2
      exit 32
    fi
    SWAP_STAGE=""
    if [[ -f "${cur_manifest}" ]]; then
      mv -f "${cur_manifest}" "${prev_manifest}"
    fi
    mv -f "${NEW_MANIFEST_TMP}" "${cur_manifest}"
    NEW_MANIFEST_TMP=""
    if [[ -n "${STALE_BACKUP}" && -d "${STALE_BACKUP}" ]]; then
      rm -rf "${STALE_BACKUP}"
      STALE_BACKUP=""
    fi
  else
    mv "${SWAP_STAGE}" "${live_dir}"
    SWAP_STAGE=""
    mv -f "${NEW_MANIFEST_TMP}" "${cur_manifest}"
    NEW_MANIFEST_TMP=""
  fi

  echo "DEPLOY_OK target_root=${TARGET_ROOT} ${manifest_info} openssl=${openssl_bin}"
}

cmd_rollback() {
  validate_target_root

  local live_dir="${TARGET_ROOT}/html"
  local backup_dir="${TARGET_ROOT}/previous_backup"
  local cur_manifest="${TARGET_ROOT}/${CURRENT_MANIFEST}"
  local prev_manifest="${TARGET_ROOT}/${PREVIOUS_MANIFEST}"

  if [[ ! -d "${backup_dir}" ]]; then
    echo "ERROR: Rollback backup directory not found: ${backup_dir}" >&2
    exit 41
  fi
  if [[ ! -f "${prev_manifest}" ]]; then
    echo "ERROR: Rollback manifest not found: ${prev_manifest}" >&2
    exit 42
  fi

  verify_manifest "${backup_dir}" "${prev_manifest}" 42 >/dev/null

  SWAP_STAGE="${TARGET_ROOT}/.abi_rollback_displaced.$$"
  local had_live=0
  if [[ -d "${live_dir}" ]]; then
    mv "${live_dir}" "${SWAP_STAGE}"
    had_live=1
  fi

  if ! mv "${backup_dir}" "${live_dir}"; then
    if [[ "${had_live}" -eq 1 && -d "${SWAP_STAGE}" ]]; then
      mv "${SWAP_STAGE}" "${live_dir}" || true
      SWAP_STAGE=""
    fi
    echo "ERROR: Atomic rollback swap failed" >&2
    exit 43
  fi

  if [[ "${had_live}" -eq 1 && -d "${SWAP_STAGE}" ]]; then
    mv "${SWAP_STAGE}" "${backup_dir}"
    SWAP_STAGE=""
  fi

  local tmp_manifest="${TARGET_ROOT}/.abi_manifest_swap.$$"
  if [[ -f "${cur_manifest}" ]]; then
    mv "${cur_manifest}" "${tmp_manifest}"
    mv "${prev_manifest}" "${cur_manifest}"
    mv "${tmp_manifest}" "${prev_manifest}"
  else
    mv "${prev_manifest}" "${cur_manifest}"
  fi

  local verified_info
  verified_info="$(verify_manifest "${live_dir}" "${cur_manifest}" 43)"
  echo "ROLLBACK_OK target_root=${TARGET_ROOT} ${verified_info}"
}

if [[ $# -eq 0 ]]; then
  usage
  exit 20
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --package|package)
      MODE="package"
      shift
      ;;
    --deploy|deploy)
      MODE="deploy"
      shift
      ;;
    --rollback|rollback)
      MODE="rollback"
      shift
      ;;
    --cert)
      CERT_PATH="${2:-}"
      shift 2
      ;;
    --key)
      KEY_PATH="${2:-}"
      shift 2
      ;;
    --bundle)
      BUNDLE_PATH="${2:-}"
      shift 2
      ;;
    --target-root)
      TARGET_ROOT="${2:-}"
      shift 2
      ;;
    --snapshot-json)
      SNAPSHOT_JSON="${2:-}"
      shift 2
      ;;
    --portal-source)
      PORTAL_SOURCE="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      usage
      exit 20
      ;;
  esac
done

case "${MODE}" in
  package) cmd_package ;;
  deploy) cmd_deploy ;;
  rollback) cmd_rollback ;;
  *)
    echo "ERROR: Must specify one of --package, --deploy, or --rollback" >&2
    usage
    exit 20
    ;;
esac
