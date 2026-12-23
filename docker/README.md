# Omniscenda containers

Use this definition for any environment that runs the project image. Promote a qualified image by digest. Give each instance its own Compose project, public origin, access mode, private storage and trusted gateway. Keep these settings outside the source tree. Follow the [hosting contract](../app/hosting.md) for preparation, access, recovery and release checks. The current hosting team builds a separate image from the source tag.

From the repository root, `python3 -IB tools/dev/tests/container.py` validates the committed definitions without using a daemon. With a local rootless engine, the same command with `--run` creates a uniquely named Omniscenda project, tests the service and removes the rehearsal stack, volume and temporary image tag. The runner exercises image, audio and PDF conversion in the service, then stops the server before testing recovery. A conversion failure keeps the overall result negative even if recovery succeeds. Only use the project’s own resources. No browser port or live data is needed.

## Container build

Use BuildKit with symbolic `COPY --chmod` support and a clean export of the reviewed revision. Export only the tracked application and this directory. The Dockerfile-specific ignore list further limits build inputs. The default build uses Ubuntu 26.04 packages for Apache, PHP 8.5, Python and the media utilities. Composer is installed only in the build stage. Pin the Ubuntu base by digest with `OS_BASE_IMAGE` for a release build. Record its digest and the resulting image ID. Never build from a live instance or pass secrets as build arguments.

Example for an isolated rehearsal, from the reviewed checkout in a fresh shell. The commands export only committed files and run Compose from that export. The Compose project, origin and image name below are examples. Use a unique project and volume for each instance.

```sh
set -eu
work=$(mktemp -d)
git archive --output="$work/source.tar" HEAD app docker
tar -xf "$work/source.tar" -C "$work"
cd "$work"
export OS_IMAGE=omniscenda:trial
export OS_PUBLIC_ORIGIN=https://wiki.example.invalid
export OS_READER_MODE=restricted
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml config --quiet
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml build wiki
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml up --no-build --pull never --wait -d
docker compose --env-file /dev/null -p omniscenda-trial -f docker/compose.yaml exec -T wiki python3 -IB tests/hosted.py --port 8080 --full
```

The [image](Dockerfile) installs Composer packages during build. Its working directory is `/srv/omniscenda/app`. The [entry point](runtime/start.sh) runs preparation before Apache as `www-data`. The [Compose service](compose.yaml) uses an isolated network with no published port, a read-only root filesystem, a temporary /tmp and a persistent parent volume at `/srv/data`. Use a stable service UID and keep this volume across container replacement. Do not mount the checkout over the packaged application. The internal port is 8080. Only a trusted gateway may share this network with the service. Follow the gateway rules in the application contract if connecting an isolated test gateway. A direct untrusted client must not control the forwarded scheme.

Record the exact image ID for each run. The site builder produces a separate image from the tagged source. Starting with `--no-build --pull never` assumes that exact image is present. A healthy HTTP probe does not establish that the container permits nested media isolation. Stop on failed health or media isolation and retain the prior data and image. Keep the existing capability and network restrictions in place. A Compose syntax check does not qualify a build, runtime or live gateway.
