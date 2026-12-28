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
# Join the knowledges of this release with those already received, beside the site. Its start never waits for it.
# Its pages are then prepared, so that no visit waits for a new version.
(python3 -IB bin/knowledge_exchange.py build || echo 'The knowledges in use stay as they were.' >&2
 php bin/prepare-pages.php fr en || echo 'The first visits prepare their pages.' >&2) &
exec /usr/sbin/apache2 -f "$PWD/docker/apache.conf" -DFOREGROUND
