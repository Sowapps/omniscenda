#!/usr/bin/env bash
set -eu
cd -P -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")/../.."
case "${1-}" in
  ''|claude|codex)
    # Every refusal speaks here, in the terminal of the operator. A message inside a session that closes at once is lost.
    python3 -IB scripts/dev/agents/supervisor.py --ready "$@"
    # The forge starts the session or joins the one that runs. It gives the environment of a new login.
    exec forge agent start ADP -- env "PATH=$PATH" OS_ADP_SESSION=1 python3 -IB scripts/dev/agents/supervisor.py "$@" ;;
  *) exec python3 -IB scripts/dev/agents/supervisor.py "$@" ;;
esac
