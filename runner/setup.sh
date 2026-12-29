#!/usr/bin/env bash
# The automation sandbox image ships the OpenHands SDK; reinstalling it costs
# minutes per run. Install only when the import is missing.
set -euo pipefail

if python3 -c 'import openhands.sdk, openhands.workspace, openhands.tools' 2>/dev/null; then
  exit 0
fi

python3 -m pip install --quiet --disable-pip-version-check \
  openhands-sdk openhands-workspace openhands-tools
