#!/usr/bin/env bash
set -eu
cd -P -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")/../.."
exec python3 -IB scripts/dev/agents/supervisor.py "$@"
