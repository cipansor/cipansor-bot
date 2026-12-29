#!/usr/bin/env bash
# The automation sandbox is the agent server image, which ships the OpenHands
# SDK. Install only when the import is missing, and never let a dead network
# eat the whole 1800 s run: a bounded attempt fails fast and says why.
set -euo pipefail

if python3 -c 'import openhands.sdk, openhands.workspace, openhands.tools' 2>/dev/null; then
  echo "[setup] SDK already present"
  exit 0
fi

echo "[setup] SDK missing; installing with a 240 s cap"
if ! timeout 240 python3 -m pip install --quiet --disable-pip-version-check \
    openhands-sdk openhands-workspace openhands-tools; then
  echo "[setup] could not install the SDK in the sandbox" >&2
  exit 1
fi
