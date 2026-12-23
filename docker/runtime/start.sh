#!/bin/sh
set -eu
umask 077
: "${OS_PUBLIC_ORIGIN:?Set the canonical HTTPS origin}"
: "${OS_PRIVATE_HOME:?Set the private instance directory}"
case "${OS_READER_MODE:-}" in
    public|restricted) ;;
    *) echo 'Set OS_READER_MODE to public or restricted.' >&2; exit 1 ;;
esac
test "$(id -u)" != 0
test ! -w web/index.php
OS_HTTP_RUNTIME=$(mktemp -d /tmp/omniscenda-http.XXXXXXXX)
export OS_HTTP_RUNTIME
python3 -B bin/install.py --prepare
exec /usr/sbin/apache2 -f "$PWD/docker/apache.conf" -DFOREGROUND
