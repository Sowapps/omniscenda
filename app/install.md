# Start a local private workspace

Run the assistant from `app/` after the locked platform
dependencies have been prepared as described in [README.md](../README.md). It
requires Linux with `/proc`, Python 3.12+ with SQLite, and 64-bit PHP CLI
8.4.1+ with the Composer platform requirements and `pcntl`. PHP must be on
`PATH`. The assistant uses the prepared `vendor/autoload.php` and runs without
Composer, network downloads, elevated privileges, or agent sessions.

## Diagnose and start

For a fresh workspace, choose a new absolute path under an existing directory
you control. Keep the instance in private persistent storage outside the checkout.
Use the same path on every subsequent run.

```sh
python3 -B bin/install.py --home "$HOME/omniscenda-instance" --check
python3 -B bin/install.py --home "$HOME/omniscenda-instance"
```

The first command checks prerequisites and, for an existing instance, verifies
founder access and the state read path. It leaves the instance and listener
untouched. `OS_PRIVATE_HOME` can supply the path when `--home` is omitted.
Point the web service, console and worker at the same instance. Use a canonical
absolute path with real directories at every component. The repository's
`local/` belongs to the operator. Choose separate locations for application
instances, inputs, archives and handoff files.

The second command explicitly initializes an absent instance through `bin/private.php init`
in a private sibling directory. It creates and verifies the application and
request stores before publishing the directory without replacing the target.
For an older instance use the [maintenance guide](manual/maintenance.md)
before upgrading. Startup never migrates an existing database automatically.
Ordinary web and console requests require existing storage. The existing
development and Docker paths can keep their persistent volumes. An existing
instance must have its original `data` and `keys` directories and
working founder access. Incomplete paths and inaccessible state cause an error.
The assistant keeps existing keys, data, and ownership intact. For a failed or
interrupted first run, inspect the reported instance before retrying. An abrupt
exit can leave a private `.os-install-*` staging directory beside it.

The assistant starts the existing managed PHP runtime on
`http://127.0.0.1:18090/` by default. Use `OS_PRIVATE_PORT` for another
decimal port from 1024 through 65535. Set `OS_READER_MODE=restricted` to
require a signed-in reader before starting. The default is `public` on loopback.
Use the same mode and port on each launch. Run the same command again to reuse the verified
listener or to start it again after its process has exited. The managed runtime
refuses other listeners on the selected port. Its diagnostic log is `runtime.log`
inside the instance. Success requires an HTTP 200 from the workspace and HTTP
401 from an anonymous private list request. The command displays the URL, PID,
and location of the founder key file.

## Relocate an existing instance

Use this procedure if the instance was previously placed under the checkout's
`local/`, including the former `local/private-v1` default. The operator copies
the files with a filesystem tool before configuring the application.
Keep the old path out of application arguments, environment and mounts.

1. Pause scheduling and reconcile in-flight operations. Stop every writer and
   reader using the instance. Record the original service settings and take a
   private backup while the instance is quiescent.
2. Choose an unused destination path in owner-only persistent storage outside
   `local/` and all document roots. Copy the complete instance into a private
   staging directory beside the destination, preserving ownership, modes and
   relative layout. Include `data/`, `keys/`, both SQLite databases and any
   sidecars, and all private media, evidence, work queues and receipts. Check
   file inventories and digests against the source before switching over.
   Resolve any links or embedded absolute paths in configuration or durable
   records under separate operator review. Copy the authorized bytes into the
   new location and preserve their provenance. Keep the source and backup
   protected until acceptance.
3. Move the verified staging directory into place without replacing an
   existing destination. Point `OS_PRIVATE_HOME`, service mounts and explicit
   CLI paths at this copy. Run `python3 -B bin/install.py --check` and, for an
   existing native repository, `php bin/console repository:verify` with that
   environment. Compare retained counts and revisions, verify approved reading
   access and review pending work before resuming the worker. Follow the
   [maintenance guide](manual/maintenance.md) if the earlier release needs a
   separately approved schema preparation or upgrade.
4. If verification fails, keep the destination offline. Correct the copied
   files or restore the private backup to a separate durable path. Preserve
   any new writes before a rollback.

Prepared pages are kept in `app/var/cache/prepared-pages/` when it is writable, or
in the folder that `OS_PAGE_CACHE` names. That
directory is disposable and may be cleared with services stopped. Pages that nobody
opened for three days leave it. The
application keeps them in a private directory of the system temporary folder on a
read-only deployment, or in memory when that folder is not safe. Old
`.page-editions/` directories are expendable after the copy is verified.

## Project article

The standard installer adds the bilingual [Omniscenda article](http://127.0.0.1:18090/fr/wiki/omniscenda) to a new instance. It uses the same catalogue, citations and reading permissions as other articles. Its first edition permits reading and references only.

Existing workspaces are left intact. To add the article to one, set `OS_PRIVATE_HOME` to the absolute instance path and use the founder key file from that instance. Run from `app/`.

```sh
php bin/private.php project "$OS_PRIVATE_HOME/keys/founder.key"
```

The command reports `installed` or `preserved`. It never replaces an existing record, including a withdrawn one. The lower-level `init` command still creates an empty workspace for restoration.

## Open and verify access

Open the reported loopback URL and enter the key from the reported private file
on the workspace sign-in page. Keep the key value out of command arguments,
logs, tickets, and screenshots. Sign out after use. This optional shell check
reads the private list and discards the response.

```sh
export OS_PRIVATE_HOME="$HOME/omniscenda-instance"
printf '{}\n' | php bin/private.php call list "$OS_PRIVATE_HOME/keys/founder.key" > /dev/null
```

The workspace login page is available without a key. The private API requires
the appropriate role key. See [private.md](private.md) for role access and
recovery. Open `/fr/wiki/` anonymously on that service or sign in with
reading access in restricted mode. Use the same origin for all links. The dedicated
`acquire.php` client uses `OS_PRIVATE_PORT` or defaults to 18090. Verify that
the selected service belongs to the intended instance before sending a key.
For direct local calls use `php bin/private.php call OP KEY_FILE` with the matching home.
