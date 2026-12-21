#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")/../.."
exec python3 -IB tools/dev/agents/supervisor.py "$@"
