# Hosting Omniscenda

Build the same image for development and production. Keep origins, credentials and persistent data separate. The development gateway must protect every path before traffic reaches the application, including API, media and static assets.

## Container build

Use a clean export of the reviewed revision. The application directory is the entire build context. The default base `sowapps/web5-php:8.5` is supplied by the hosting platform. It must be available to the builder. A compatible immutable reference can be supplied as `OS_BASE_IMAGE`. Record its digest and the resulting image ID. Never build from a live instance or pass secrets as build arguments.

Example for an isolated rehearsal, from the reviewed checkout in a fresh shell. The commands export only committed files and run Compose from that export. The Compose project, origin and image name below are examples. Use a unique project and volume for each instance.

```sh
set -eu
work=$(mktemp -d)
git archive --output="$work/source.tar" HEAD app
tar -xf "$work/source.tar" -C "$work"
cd "$work"
export OS_IMAGE=omniscenda:trial
export OS_PUBLIC_ORIGIN=https://wiki.example.invalid
export OS_READER_MODE=restricted
docker compose --env-file /dev/null -p os-trial -f app/compose.yaml config --quiet
docker compose --env-file /dev/null -p os-trial -f app/compose.yaml build wiki
docker compose --env-file /dev/null -p os-trial -f app/compose.yaml up --no-build --pull never --wait -d
docker compose --env-file /dev/null -p os-trial -f app/compose.yaml exec -T wiki python3 -IB tests/hosted.py --port 8080 --full
```

The [image](Dockerfile) installs Composer packages during build. Its working directory is `/srv/omniscenda/app`. The [entry point](docker/start.sh) runs preparation before Apache as `www-data`. The [Compose service](compose.yaml) uses an isolated network with no published port, a read-only root filesystem, a temporary /tmp and a persistent parent volume at `/srv/data`. Use a stable service UID and keep this volume across container replacement. Do not mount the checkout over the packaged application. The internal port is 8080. Only a trusted gateway may share this network with the service. Provision the gateway separately with the rules below. A direct untrusted client must not control the forwarded scheme.

For a release, promote the tested image by digest. Keep storage, traffic and origins independent of development. Starting with `--no-build --pull never` assumes that exact image is present. A healthy HTTP probe does not establish that the container permits nested media isolation. Stop on failed health or media isolation and retain the prior data and image. Keep the existing capability and network restrictions in place. A Compose syntax check does not qualify a build, runtime or live gateway.

## Runtime requirements for image builders

- Use the reviewed Git tree. Exclude private tooling, credentials and runtime data. Use Linux x86-64, Apache 2.4 prefork with mod_php and PHP CLI 8.5, Composer 2 and Python 3.12+ with SQLite. Use the same PHP extensions for Apache and CLI as declared in `app/composer.json`. Enable native ctype, mbstring, iconv, intl, POSIX and sodium. The PHP runtime needs `proc_open` and access to `python3` and `php` on PATH. The hosted entry does not use pcntl.
- From the repository root run `composer --working-dir=app install --no-dev --no-plugins --no-scripts --optimize-autoloader --no-interaction` then `composer --working-dir=app check-platform-reqs --no-dev`. Include `app/packages/php-service` in the build. Composer writes `app/vendor`.
- Provide the libraries from `app/requirements.txt` to isolated Python processes. System packages or an image-managed environment work if `python3 -IB` can import them. For workers and media include PyYAML, Pillow, Bubblewrap, util-linux (prlimit), FFmpeg and Poppler utilities. Check actual process isolation as the service user. Do not grant the application privileged container access. Provider credentials and live acquisition are separate.

## Runtime

1. Serve **only `app/web/`**. Load mime with a valid TypesConfig, rewrite, dir, authz_core and setenvif. Verify the root redirect and article as well as readiness after each image change. Honor the supplied `.htaccess` including `CGIPassAuth`. Disable error display. Keep code read-only. Allow the 64 MiB verification operation through Apache, PHP and the proxy. The application limits ordinary operations to 256 KiB.
2. Terminate TLS at the trusted gateway. Only that gateway should reach Apache from outside the container. Discard client forwarding headers there and set the scheme from the actual connection. Preserve Host, Origin and the application's Authorization and Cookie headers. Set Apache's `HTTPS=on` only for confirmed HTTPS. Never trust a client-supplied scheme. Avoid logging credentials, cookies and request bodies.
3. Set `OS_PUBLIC_ORIGIN=https://wiki.example.org` to the canonical lowercase HTTPS origin without port, path or trailing slash. Set `OS_READER_MODE=public` for anonymous wiki access or `restricted` for signed-in readers. Use the default page mode.
4. Mount an instance-specific local persistent **parent** folder, e.g. `/srv/data`. Use `OS_PRIVATE_HOME=/srv/data/instance`. The service account needs write access to the parent. Leave the child absent on first install. The installer creates it privately with mode 0700. Keep it outside `app/`. Use the same service UID for CLI and Apache.
5. The packaged entry point already runs preparation. For other image builders, the equivalent from the repository root is `python3 -B app/bin/install.py --prepare` as that account before switching traffic. It checks access and storage, initializes a new instance once, then exits without opening a socket. The initial founder key remains in `$OS_PRIVATE_HOME/keys/founder.key`. Keep it in private custody. Give participants individual grants. On failure inspect the instance, preserve its keys and use the [maintenance guide](manual/maintenance.md) for migration or recovery.

## Access and acceptance

| Request | Access and result |
|---|---|
| GET or HEAD `/readyz` | Internal probe with canonical Host, no credentials. HTTP allowed here only. 200 for accessible storage, 503 for invalid configuration or missing storage. Keep it behind the gateway. |
| GET or HEAD `/` | Select a language from Accept-Language. |
| GET or HEAD `/fr`, `/en`, with or without a trailing slash | 302 to the selected wiki home. Legacy mode is local only and hosted checks reject it with 503. The destination enforces reader access. A compatible regional lang and an unambiguous search term can be carried forward. |
| GET or HEAD `/fr/wiki/`, `/en/wiki/` | Wiki access follows reader mode. Unknown web pages use a localized HTML 404. API errors retain their JSON contracts. |
| GET `/workspace/` and `/openapi.json` | Sign-in shell and HTTP contract, no application credential. Private actions require a role key or a scoped account as documented for each operation. |
| POST `/v1/session` and `/v1/session/logout` | JSON object and matching Origin. Login uses a personal bearer key. Logout uses the session. Hosted cookies are Secure, HttpOnly and SameSite Strict. |

For the packaged image use the Compose command above, which runs `tests/hosted.py` from the application directory on port 8080. For a separate builder serving on port 80 from a repository checkout, the equivalent is `python3 -IB app/tests/hosted.py --full` from its repository root as the service user. The check simulates gateway forwarding and tests isolated media execution. The public-mode test expects the initial project article. Restricted mode checks the sign-in redirects and denies anonymous reader API access. Both modes check that private files, development tools and the specification tree are inaccessible. Keep tmux, developer login state and browser tests out of the web runtime. Success exits zero. It does not check the external gateway.

From outside, verify anonymous denial at the development gateway, then open the project article, sign in with a test account, perform an authorized read and sign out. Verify that private data and tooling cannot be served. Recreate the container and verify the same instance and article. Before upgrades, back up persistent state, evidence and keys separately. Rehearse restore offline. Roll back to a compatible image and data checkpoint together.
