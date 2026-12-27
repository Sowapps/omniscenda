# Hosting Omniscenda

## Public rollout and optional scheduled service

Set `OS_SUBMISSIONS=closed` explicitly in the web runtime for a read-only launch with member submissions closed. The default when omitted remains open for compatibility. Only the exact value `open` opens submissions. Verify the effective environment after restart. Check a public search, a member receipt and a denied submission with a disposable member. Keep external writes blocked at the gateway during rollback to versions without this setting.

The office and V1 routes need the existing HTTPS origin and same-origin cookies. Preserve the Authorization and Idempotency-Key headers and exclude credentials, cookies, bodies and private paths from diagnostics. No additional web packages or database migration are required. The inspection entry is `/office/inspection`. Registration, domain grants and service activation are separate from shipping the image.

To exchange knowledges and acquire by title, run two more processes on the same image and data volume. `python3 -IB bin/knowledge_service.py exchange` needs `git`, an SSH client and a repository key that the code branches refuse. `python3 -IB bin/knowledge_service.py write` needs a signed-in model client in its own home, and never the key. Keep both secrets out of the data volume, which the site reads. The knowledge folder `/srv/data/knowledge` belongs in the backups. Run `python3 -IB bin/knowledge_exchange.py build` after the preparation, beside the site and without waiting for it, as the packaged entry point does. The [settings](../docs/specifications/current/exchange.md#settings) stay outside the source tree.

For automatic runs use the [campaign contract](manual/campaign.md) in a separate trusted process on the same release and instance, never in the web or media process. Provision the existing PHP, Composer and Python runtime plus the isolated provider client and its dedicated service authorization there only. Keep the two handoff paths private. Grant no Git access to the site. Stop new dispatch, reconcile active work and retain receipts before a release change. Snapshot the private instance with writers stopped and exercise restoration in isolation. Revert web and worker together and recheck reading and submission policy before reopening.

## Source delivery

The hosting team builds the site from an approved Git tag and operates the live instance. Its inputs are the tagged source and this hosting contract. The project also provides a reusable [container definition](../docker/README.md) for environments running their own image. The hosting platform builds independently. Keep the two environments' origins, credentials, data and routing separate.

| Site setting | Required value |
| --- | --- |
| Source and document root | Repository at the release tag. Only `app/web/` is served, including its tracked `.htaccess`. |
| Build | PHP 8.5 variant. The locked Composer install and platform check below run in `app/`. The repository root has no Composer manifest. Keep the local package and the tracked catalogue in the source. |
| System packages | Python 3.12+ with SQLite and `python3-pil` (Pillow ≥ 10.2) on both sides. Web and worker environment also needs `python3-yaml` (PyYAML ≥ 6.0). Only the decoder needs `util-linux`, `ffmpeg` and `poppler-utils`. See [Python dependencies](requirements.txt) and the [PHP manifest](composer.json). |
| Persistent parent | A dedicated local directory outside `app/`, such as `/srv/data`. Retain the entire parent between replacements. Set `OS_PRIVATE_HOME=/srv/data/instance` or the matching canonical child path. Prepare before routing traffic as described below. |
| Gateway and health | Apache on the site's internal listener, normally port 80. GET `/readyz` with the canonical Host, kept internal. See [runtime](#runtime) for TLS, headers and request limits. |
| Environment | `OS_PUBLIC_ORIGIN`, `OS_READER_MODE` and `OS_PRIVATE_HOME` as below. Keep `OS_PAGE_MODE` unset or set to `pages`. |
| Host acceptance | Check package installation, Composer working directory, private volume, preparation, internal routes, real gateway, isolated media and [recovery](manual/maintenance.md) before going live. |

The development gateway must protect every path before traffic reaches the application, including API, media and static assets.

## Runtime requirements for image builders

- Use the reviewed Git tree. Exclude private tooling, credentials and runtime data. Use Linux x86-64, Apache 2.4 prefork with mod_php and PHP CLI 8.5, Composer 2 and Python 3.12+ with SQLite. Use the same PHP extensions for Apache and CLI as declared in `app/composer.json`. Enable native ctype, mbstring, iconv, intl, POSIX and sodium. The PHP runtime needs `proc_open` and access to `python3` and `php` on PATH. The hosted entry does not use pcntl.
- From the repository root run `composer --working-dir=app install --no-dev --no-plugins --no-scripts --optimize-autoloader --no-interaction` then `composer --working-dir=app check-platform-reqs --no-dev`. Include `app/packages/php-service` in the build. Composer writes `app/vendor`.
- Provide the libraries from `app/requirements.txt` to isolated Python processes. System packages or an image-managed environment work if `python3 -IB` can import them. For workers and media include PyYAML, Pillow, util-linux (prlimit), FFmpeg and Poppler utilities. Check actual process isolation as the service user. Do not grant the application privileged container access. Provider credentials and live acquisition are separate.

## Hosted media

The web and decoder processes require separate containers. The web service connects to `/run/omniscenda-media/decoder.sock` on a dedicated read-only volume. Mount only that IPC volume writable at `/run/decoder` in the decoder. Initialize the directory as the service UID, mode 0700. Use the same UID on each side. The [worker](bin/media_service.py) runs as `python3 -IB bin/media_service.py` from the application directory, with its source modules, a root-owned regular file at `/etc/omniscenda-decoder` and the media dependencies. Check service health with the same command plus `--check`. The marker identifies the image role. The runtime must enforce the isolation.

Use a read-only root filesystem, a bounded private temporary directory, no capabilities, no new privileges, no network and no instance, login files or host control socket for the decoder. Limit the decoder to two CPUs, 1 GiB and 200 processes. Its private IPC volume is replaceable. The hosted profile requires no Bubblewrap or additional system call permissions. Use a decoder package set without a transitive Bubblewrap dependency. The reference build uses Ubuntu 24.04 for the decoder because the Ubuntu 26.04 FFmpeg dependency tree includes `glycin-loaders` and Bubblewrap. Keep FFmpeg out of the web image. Keep the release pending until the platform supports this topology and real media conversion passes.

## Runtime

1. Serve **only `app/web/`**. Load mime with a valid TypesConfig, rewrite, dir, authz_core and setenvif. Verify the root redirect and article as well as readiness after each image change. Honor the supplied `.htaccess` including `CGIPassAuth`. Disable error display. Keep code read-only. Allow the 64 MiB verification operation through Apache, PHP and the proxy. The application limits ordinary operations to 256 KiB.
2. Terminate TLS at the trusted gateway. Only that gateway should reach Apache from outside the container. Discard client forwarding headers there and set the scheme from the actual connection. Preserve Host, Origin and the application's Authorization and Cookie headers. Set Apache's `HTTPS=on` only for confirmed HTTPS. Never trust a client-supplied scheme. Avoid logging credentials, cookies and request bodies.
3. Set `OS_PUBLIC_ORIGIN=https://wiki.example.org` to the canonical lowercase HTTPS origin without port, path or trailing slash. Set `OS_READER_MODE=public` for anonymous wiki access or `restricted` for signed-in readers. Use the default page mode.
4. Mount an instance-specific local persistent **parent** folder, e.g. `/srv/data`. Use `OS_PRIVATE_HOME=/srv/data/instance`. The service account needs write access to the parent. Leave the child absent on first install. The installer creates it privately with mode 0700. Keep it outside `app/`. Use the same service UID for CLI and Apache.
5. The packaged entry point already runs preparation. For other image builders, the equivalent from the repository root is `python3 -B app/bin/install.py --prepare` as that account before switching traffic. It checks access and storage, initializes a new instance once, then exits without opening a socket. The initial founder key remains in `$OS_PRIVATE_HOME/keys/founder.key`. Keep it in private custody. Give participants individual grants. On failure inspect the instance, preserve its keys and use the [maintenance guide](manual/maintenance.md) for migration or recovery.

Use a canonical persistent path for `OS_PRIVATE_HOME`. Keep the repository's
`local/` out of service mounts. The Compose data volume can keep
`/srv/data/instance`. Page-edition cache is disposable under `app/var/cache/`.
A read-only image needs no mount for it. The reader then keeps editions in a
private directory of the temporary folder, about 10 MiB on 26 December 2026.
Provide a writable `/tmp` of 64 MiB. Without it each page is computed again,
which takes three times longer, and the site keeps serving from the persistent
instance.

## Access and acceptance

| Request | Access and result |
|---|---|
| GET or HEAD `/readyz` | Internal probe with canonical Host, no credentials. HTTP allowed here only. 200 for accessible storage, 503 for invalid configuration or missing storage. Keep it behind the gateway. |
| GET or HEAD `/` | Select a language from Accept-Language. |
| GET or HEAD `/fr`, `/en`, with or without a trailing slash | 302 to the selected wiki home. Legacy mode is local only and hosted checks reject it with 503. The destination enforces reader access. A compatible regional lang and an unambiguous search term can be carried forward. |
| GET or HEAD `/fr/wiki/`, `/en/wiki/` | Wiki access follows reader mode. Unknown web pages use a localized HTML 404. API errors retain their JSON contracts. |
| GET `/workspace/` and `/openapi.json` | Sign-in shell and HTTP contract, no application credential. Private actions require a role key or a scoped account as documented for each operation. |
| POST `/v1/session` and `/v1/session/logout` | JSON object and matching Origin. Login uses a personal bearer key. Logout uses the session. Hosted cookies are Secure, HttpOnly and SameSite Strict. |

For the site serving on port 80, the internal probe is `python3 -IB app/tests/hosted.py --full` from its repository root as the service user. For an alternate internal port append `--port NUMBER`. The check simulates gateway forwarding and tests isolated media execution. The public-mode test expects the initial project article. Restricted mode checks the sign-in redirects and denies anonymous reader API access. Both modes check that private files, development tools and the specification tree are inaccessible. Keep tmux, developer login state and browser tests out of the web runtime. Success exits zero. It does not check the external gateway.

From outside, verify anonymous denial at the development gateway, then open the project article, sign in with a test account, perform an authorized read and sign out. Verify that private data and tooling cannot be served. Recreate the container and verify the same instance and article. Before upgrades, back up persistent state, evidence and keys separately. Rehearse restore offline. Roll back to a compatible image and data checkpoint together.
