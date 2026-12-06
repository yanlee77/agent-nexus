#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 board.py "${1:-8100}"
