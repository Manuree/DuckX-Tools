#!/usr/bin/env bash
# Idempotent Cloud Agent install for DuckX Tools.
# Downloads Blender 5.2 (matches local LTS) and puts it on PATH as `blender`.
set -euo pipefail

BLENDER_VERSION="5.2.0"
BLENDER_DIR="${HOME}/.local/blender-${BLENDER_VERSION}"
BLENDER_BIN="${BLENDER_DIR}/blender"
# download.blender.org is often behind a Cloudflare bot challenge (HTTP 403)
# from cloud VMs; prefer a public release mirror, then fall back to official.
BLENDER_URLS=(
  "https://mirrors.ocf.berkeley.edu/blender/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
  "https://ftp.halifax.rwth-aachen.de/blender/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
  "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
)
BIN_DIR="${HOME}/.local/bin"

mkdir -p "${BIN_DIR}" "${HOME}/.local"

# Headless Blender needs a few X/OpenGL libs even in --background mode.
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    curl ca-certificates xz-utils \
    libx11-6 libxxf86vm1 libxfixes3 libxi6 libxkbcommon0 \
    libgl1 libegl1 libsm6 libxrender1 libxcb1 \
    >/dev/null
fi

if [[ ! -x "${BLENDER_BIN}" ]]; then
  echo "[install] downloading Blender ${BLENDER_VERSION}..."
  tmp="$(mktemp -d)"
  archive="${tmp}/blender.tar.xz"
  downloaded=0
  for url in "${BLENDER_URLS[@]}"; do
    echo "[install] trying ${url}"
    if curl -fL --retry 2 --retry-delay 2 "${url}" -o "${archive}"; then
      downloaded=1
      break
    fi
    echo "[install] failed: ${url}" >&2
    rm -f "${archive}"
  done
  if [[ "${downloaded}" -ne 1 ]]; then
    echo "[install] all Blender download mirrors failed" >&2
    rm -rf "${tmp}"
    exit 1
  fi
  rm -rf "${BLENDER_DIR}"
  mkdir -p "${BLENDER_DIR}"
  tar -xJf "${archive}" -C "${BLENDER_DIR}" --strip-components=1
  rm -rf "${tmp}"
  echo "[install] Blender extracted to ${BLENDER_DIR}"
else
  echo "[install] Blender ${BLENDER_VERSION} already present"
fi

ln -sfn "${BLENDER_BIN}" "${BIN_DIR}/blender"

# Ensure PATH for subsequent shells / agent sessions.
if ! grep -q 'HOME/.local/bin' "${HOME}/.bashrc" 2>/dev/null; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "${HOME}/.bashrc"
fi
export PATH="${BIN_DIR}:${PATH}"
export DUCKX_BLENDER="${BLENDER_BIN}"

# Smoke: Blender boots headless.
blender --version

echo "[install] done (DUCKX_BLENDER=${DUCKX_BLENDER})"
