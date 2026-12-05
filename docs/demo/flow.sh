#!/usr/bin/env bash
# Manual offline walkthrough (same story as make record-demo).
# Prefer: make record-demo
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT/scripts/record_demo.sh"
