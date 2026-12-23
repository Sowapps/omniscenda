#!/bin/sh
set -eu
code=$(curl --silent --show-error --noproxy '*' --max-time 8 --output /dev/null \
    --header "Host: ${OS_PUBLIC_ORIGIN#https://}" --write-out '%{http_code}' \
    http://127.0.0.1:8080/readyz)
test "$code" = 200
