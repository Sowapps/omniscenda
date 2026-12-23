# Omniscenda containers

Use this definition for any environment that runs the project image. Promote a qualified image by digest. Give each instance its own Compose project, public origin, access mode, private storage and trusted gateway. Keep these settings outside the source tree. Follow the [hosting contract](../app/hosting.md) for preparation, access, recovery and release checks. The current hosting team builds a separate image from the source tag.

From the repository root, `python3 -IB tools/dev/tests/container.py` validates the committed definitions without using a daemon. With a local rootless engine, the same command with `--run` creates a uniquely named Omniscenda project, tests the service and removes the rehearsal stack, volume and temporary image tag. The runner exercises image, audio and PDF conversion in the service, then stops the server before testing recovery. A conversion failure keeps the overall result negative even if recovery succeeds. Only use the project’s own resources. No browser port or live data is needed.

Set `OS_SUBMISSIONS=closed` for the public launch and recreate the web service to apply changes. See [host activation](../app/hosting.md#public-rollout-and-optional-scheduled-service). This stack does not enable scheduled spending or mount provider credentials.

## Media isolation

Build the web and media targets together from the same commit. Give them different immutable image references. The media service has no network interface beyond loopback and no instance storage. Only its private socket directory is shared with the web service, read-only on the web side. Keep the same service UID on both sides. The worker accepts one bounded request at a time. It validates media and fragment coordinates and constructs each command internally. The Compose limits apply independently to both containers. Do not mount the Docker socket or grant extra capabilities. Readiness of the web listener alone does not establish worker readiness.

The IPC volume is disposable and must be private to the Compose project. Keep the data volume across replacements. Stop the web service first. Restart the media service before restoring web traffic. Check both images and their health after a rollback. Never use the test runner against an existing volume.

## Container build

Use BuildKit with symbolic `COPY --chmod` support and a clean export of the reviewed revision. Export only the tracked application and this directory. The Dockerfile-specific ignore list further limits build inputs. The web build uses Ubuntu 26.04 packages for Apache, PHP 8.5 and Python. Composer is installed only in the build stage. The decoder uses Ubuntu 24.04 for a media package set without a transitive Bubblewrap dependency. Pin both bases by digest with `OS_BASE_IMAGE` and `OS_MEDIA_BASE_IMAGE` for a release build. Record both digests and resulting image IDs. Never build from a live instance or pass secrets as build arguments.

Example for an isolated rehearsal, from the reviewed checkout in a fresh shell. The commands export only committed files and run Compose from that export. The Compose project, origin and image name below are examples. Use a unique project and volume for each instance.

```sh
set -eu
work=$(mktemp -d)
git archive --output="$work/source.tar" HEAD app docker
tar -xf "$work/source.tar" -C "$work"
cd "$work"
export OS_IMAGE=omniscenda:trial
export OS_MEDIA_IMAGE=omniscenda-media:trial
export OS_PUBLIC_ORIGIN=https://wiki.example.invalid
export OS_READER_MODE=restricted
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml config --quiet
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml build wiki media
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml up --no-build --pull never --wait -d
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml exec -T wiki python3 -IB tests/hosted.py --port 8080 --full
```

The [image](Dockerfile) installs Composer packages during build. Its working directory is `/srv/omniscenda/app`. The [entry point](runtime/start.sh) runs preparation before Apache as `www-data`. The [Compose service](compose.yaml) uses an isolated network with no published port, a read-only root filesystem, a temporary /tmp and a persistent parent volume at `/srv/data`. Use a stable service UID and keep this volume across container replacement. Do not mount the checkout over the packaged application. The internal port is 8080. Only a trusted gateway may share this network with the service. Follow the gateway rules in the application contract if connecting an isolated test gateway. A direct untrusted client must not control the forwarded scheme.

Record the exact image ID for each run. The site builder produces a separate image from the tagged source. Starting with `--no-build --pull never` assumes that exact image is present. Confirm transformations through the decoder as well as HTTP health. Stop on failed health or media isolation and retain the prior data and image. Keep the existing capability and network restrictions in place. A Compose syntax check does not qualify a build, runtime or live gateway.
