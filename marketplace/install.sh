#!/usr/bin/env bash
# ABI-Shopify OS v2 — 14-Module External Agent Marketplace Installer (default: --dry-run)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
SKILLS_SRC_DIR="$SCRIPT_DIR/skills"
ALL_MODULES="m00 m01 m02 m03 m04 m05 m06 m07 m08 m09 m10 m90 m91 m92"
TARGET="claude"; MODULES_ARG="all"; DEST_ROOT=""; APPLY_MODE=0

usage() { echo "Usage: marketplace/install.sh [--target claude|cursor|gemini|codex] [--modules all|m03,m05] [--dest-root DIR] [--dry-run|--apply]"; }
skill_dir_for_module() {
  case "$1" in
    m00) echo "abi-shopify-m00-strategy-onboarding" ;;
    m01) echo "abi-shopify-m01-product-pricing" ;;
    m02) echo "abi-shopify-m02-storefront-launchpad" ;;
    m03) echo "abi-shopify-m03-catalog-compliance" ;;
    m04) echo "abi-shopify-m04-creative-media-factory" ;;
    m05) echo "abi-shopify-m05-growth-ad-stop-loss" ;;
    m06) echo "abi-shopify-m06-cro-aeo-geo" ;;
    m07) echo "abi-shopify-m07-finance-attribution" ;;
    m08) echo "abi-shopify-m08-fulfillment-returns" ;;
    m09) echo "abi-shopify-m09-retention-lifecycle" ;;
    m10) echo "abi-shopify-m10-orchestration-vigil" ;;
    m90) echo "abi-shopify-m90-ai-capability-contract" ;;
    m91) echo "abi-shopify-m91-security-gatekeeper" ;;
    m92) echo "abi-shopify-m92-sop-knowledge-base" ;;
    *) return 1 ;;
  esac
}
default_dest_for_target() {
  case "$1" in
    claude) echo "$HOME/.claude/abi-shopify" ;;
    cursor) echo "$HOME/.cursor/abi-shopify" ;;
    gemini) echo "$HOME/.gemini/abi-shopify" ;;
    codex)  echo "$HOME/.codex/abi-shopify" ;;
    *) return 1 ;;
  esac
}
check_no_symlink_escape() {
  local rest="${1#/}" cur="" seg="" link_val="" OLD_IFS="$IFS"
  IFS="/"
  for seg in $rest; do
    [ -z "$seg" ] && continue
    cur="$cur/$seg"
    if [ -L "$cur" ]; then
      link_val="$(readlink "$cur" 2>/dev/null || true)"
      if [ "$cur" = "/tmp" ] && [ "$link_val" = "private/tmp" ]; then continue; fi
      if [ "$cur" = "/var" ] && [ "$link_val" = "private/var" ]; then continue; fi
      if [ "$cur" = "/etc" ] && [ "$link_val" = "private/etc" ]; then continue; fi
      IFS="$OLD_IFS"; echo "ERROR: symlink escape rejected at: $cur" >&2; return 2
    fi
  done
  IFS="$OLD_IFS"
}
while [ "$#" -gt 0 ]; do
  case "$1" in
    --target) [ "$#" -ge 2 ] || { echo "ERROR: --target requires a value" >&2; exit 2; }; TARGET="$2"; shift 2 ;;
    --modules) [ "$#" -ge 2 ] || { echo "ERROR: --modules requires a value" >&2; exit 2; }; MODULES_ARG="$2"; shift 2 ;;
    --dest-root) [ "$#" -ge 2 ] || { echo "ERROR: --dest-root requires a value" >&2; exit 2; }; DEST_ROOT="$2"; shift 2 ;;
    --dry-run) APPLY_MODE=0; shift ;;
    --apply) APPLY_MODE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

DEFAULT_DEST="$(default_dest_for_target "$TARGET")" || { echo "ERROR: unsupported --target '$TARGET'" >&2; exit 2; }
[ -n "$DEST_ROOT" ] || DEST_ROOT="$DEFAULT_DEST"
case "/$DEST_ROOT/" in */../*) echo "ERROR: path traversal '..' forbidden: $DEST_ROOT" >&2; exit 2 ;; esac
[ "$DEST_ROOT" != "/" ] || { echo "ERROR: refusing root '/'" >&2; exit 2; }
case "$DEST_ROOT" in /*) ;; *) DEST_ROOT="$(pwd -P)/$DEST_ROOT" ;; esac
DEST_ROOT="${DEST_ROOT%/}"

check_no_symlink_escape "$DEST_ROOT"
check_no_symlink_escape "$DEST_ROOT/skills"
check_no_symlink_escape "$DEST_ROOT/mcp-config.json"
[ ! -e "$DEST_ROOT" ] || [ -d "$DEST_ROOT" ] || { echo "ERROR: --dest-root not a directory: $DEST_ROOT" >&2; exit 2; }
[ ! -e "$DEST_ROOT/skills" ] || [ -d "$DEST_ROOT/skills" ] || { echo "ERROR: skills path not a directory: $DEST_ROOT/skills" >&2; exit 2; }

SELECTED_MODULES=""
if [ "$MODULES_ARG" = "all" ]; then
  SELECTED_MODULES="$ALL_MODULES"
else
  OLD_IFS="$IFS"; IFS=","
  for raw_mod in $MODULES_ARG; do
    if [ -z "$raw_mod" ] || ! skill_dir_for_module "$raw_mod" >/dev/null 2>&1; then
      IFS="$OLD_IFS"; echo "ERROR: unknown module ID '$raw_mod'" >&2; exit 2
    fi
    case " $SELECTED_MODULES " in *" $raw_mod "*) ;; *) SELECTED_MODULES="${SELECTED_MODULES:+$SELECTED_MODULES }$raw_mod" ;; esac
  done
  IFS="$OLD_IFS"
fi
[ -n "$SELECTED_MODULES" ] || { echo "ERROR: no modules selected" >&2; exit 2; }

MODULES_CSV=""
for mod in $SELECTED_MODULES; do
  MODULES_CSV="${MODULES_CSV:+$MODULES_CSV,}$mod"
  src_dir="$SKILLS_SRC_DIR/$(skill_dir_for_module "$mod")"
  [ -d "$src_dir" ] && [ ! -L "$src_dir" ] || { echo "ERROR: invalid source skill dir: $src_dir" >&2; exit 2; }
done

if [ "$APPLY_MODE" -eq 0 ]; then
  echo "[DRY-RUN] target=$TARGET dest_root=$DEST_ROOT modules=$MODULES_CSV"
  for mod in $SELECTED_MODULES; do
    sname="$(skill_dir_for_module "$mod")"
    echo "[DRY-RUN] symlink: $DEST_ROOT/skills/$sname -> $SKILLS_SRC_DIR/$sname"
  done
  echo "[DRY-RUN] mcp_config: $DEST_ROOT/mcp-config.json (zero files written)"
  exit 0
fi

mkdir -p "$DEST_ROOT/skills"
check_no_symlink_escape "$DEST_ROOT/skills"
for mod in $SELECTED_MODULES; do
  sname="$(skill_dir_for_module "$mod")"
  dst_link="$DEST_ROOT/skills/$sname"
  [ ! -e "$dst_link" ] || [ -L "$dst_link" ] || { echo "ERROR: refusing to overwrite real path: $dst_link" >&2; exit 2; }
  ln -sfn "$SKILLS_SRC_DIR/$sname" "$dst_link"
done

CONFIG_KEY="mcpServers"; [ "$TARGET" = "codex" ] && CONFIG_KEY="mcp_servers"
cat >"$DEST_ROOT/mcp-config.json" <<EOF
{
  "$CONFIG_KEY": {
    "abi-shopify": {
      "command": "python3",
      "args": ["-m", "mcp_gateway", "--modules", "$MODULES_CSV"],
      "env": { "ABI_MCP_MODULES": "$MODULES_CSV" }
    }
  }
}
EOF
echo "[APPLIED] target=$TARGET dest_root=$DEST_ROOT modules=$MODULES_CSV"
