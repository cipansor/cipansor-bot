#!/usr/bin/env bash
# Install the SDK the runner needs. Runs once per run, before the entrypoint.
set -euo pipefail

python3 -m pip install --quiet --disable-pip-version-check \
  openhands-sdk openhands-workspace openhands-tools
