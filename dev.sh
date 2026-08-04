#!/usr/bin/env bash
# Linux / Cloud Agent counterpart to dev.ps1
#   ./dev.sh         # open Blender + enable addon + watch reload (needs display)
#   ./dev.sh check   # headless enable check, then exit
#   ./dev.sh reload  # hot-reload addon in an already-running Blender
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "${ROOT}"

CMD="${1:-run}"

BLENDER="${DUCKX_BLENDER:-}"
if [[ -z "${BLENDER}" ]]; then
  if command -v blender >/dev/null 2>&1; then
    BLENDER="$(command -v blender)"
  else
    echo "Blender not found. Set DUCKX_BLENDER or install Blender on PATH." >&2
    exit 1
  fi
fi

case "${CMD}" in
  reload)
    echo reload > "${ROOT}/.reload_trigger"
    echo "[dev] touched ${ROOT}/.reload_trigger (Blender must already be running via ./dev.sh)"
    ;;
  check)
    echo "[dev] headless check via ${BLENDER}"
    exec "${BLENDER}" --background --python "${ROOT}/dev_run.py"
    ;;
  run|*)
    echo "[dev] launching ${BLENDER}"
    exec "${BLENDER}" --python "${ROOT}/dev_run.py"
    ;;
esac
