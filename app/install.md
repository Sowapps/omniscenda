# Start a local private workspace

Run the assistant from the Omniscenda directory after the locked platform
dependencies have been prepared as described in [README.md](../README.md). It
requires Linux with `/proc`, Python 3.12 or later, and 64-bit PHP CLI 8.4 or
later with `ctype`, `intl`, `mbstring`, `posix`, and `pcntl`. PHP must be on
`PATH`. The assistant uses the prepared `vendor/autoload.php` and runs without
Composer, network downloads, elevated privileges, or agent sessions.

## Diagnose and start

For a fresh workspace, choose a new absolute path under an existing directory
you control. Keep the instance outside the web document root. Replace the
example path with the same existing instance path on every subsequent run.

```sh
python3 -B bin/install.py --home "$HOME/omniscenda" --check
python3 -B bin/install.py --home "$HOME/omniscenda"
```

The first command checks prerequisites and, for an existing instance, verifies
founder access and the state read path. It leaves the instance and listener
untouched. `OS_PRIVATE_HOME` can supply the path when `--home` is omitted. To
reuse the legacy local instance, set the path to
`local/private-v1` under the repository root, using its absolute path.

The second command initializes an absent instance through `bin/private.php init`
in a private sibling directory. It creates and verifies the application and
request stores before publishing the directory without replacing the target.
For an older instance use the [maintenance guide](manual/maintenance.md)
before upgrading. Startup never migrates an existing database automatically.
An existing instance must have its original `data` and `keys` directories and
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
export OS_PRIVATE_HOME="$HOME/omniscenda"
printf '{}\n' | php bin/private.php call list "$OS_PRIVATE_HOME/keys/founder.key" > /dev/null
```

The workspace login page is available without a key. The private API requires
the appropriate role key. See [private.md](private.md) for role access and
recovery. Open `/fr/wiki/` anonymously on that service or sign in with
reading access in restricted mode. Use the same origin for all links. The dedicated
`acquire.php` client uses `OS_PRIVATE_PORT` or defaults to 18090. Verify that
the selected service belongs to the intended instance before sending a key.
For direct local calls use `php bin/private.php call OP KEY_FILE` with the matching home.
