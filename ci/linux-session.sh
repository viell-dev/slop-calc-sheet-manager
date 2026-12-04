#!/usr/bin/env bash
set -euo pipefail
output=${SHEET_MANAGER_LAB_RESULTS:-/results}
unset WAYLAND_DISPLAY
mkdir -p "$output" "$HOME"
cp /opt/ci-metadata/* "$output"/
/opt/lo/program/soffice --version | tee "$output"/office-version.txt
/opt/lo/program/python -c 'import sys, uno; print(sys.version)' | tee "$output"/python-version.txt
exec xvfb-run --auto-servernum --server-args='-screen 0 1600x1000x24 -nolisten tcp' \
    env SHEET_MANAGER_PRIVATE_DISPLAY=1 dbus-run-session -- bash /work/ci/desktop-session.sh "$@"
