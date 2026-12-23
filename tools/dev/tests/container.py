"""Verify the committed application with Compose. Runtime tests are explicitly opt-in."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import tarfile
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = "https://wiki.example.invalid"
PORT = "8080"
CONTAINERS = Path("docker")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def export_app(folder):
    revision = sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryFile() as output:
        sp.run(["git", "archive", revision, "app", CONTAINERS, "tools/dev/tests/container-state.py"], cwd=ROOT, stdout=output, check=True)
        output.seek(0)
        with tarfile.open(fileobj=output) as source:
            require(all(entry.isfile() or entry.isdir() for entry in source), "Unexpected archive entry")
            source.extractall(folder, filter="data")
    print("Source", revision, flush=True)
    return folder / CONTAINERS


def check(folder, run):
    definition = export_app(folder)
    project = "omniscenda-test-" + uuid4().hex
    image = "omniscenda-test:" + project
    media_image = image + "-media"
    # Ignore ambient Docker contexts, Compose project overrides and dotenv files.
    env = dict(PATH=os.environ["PATH"], HOME=str(folder), DOCKER_CONFIG=str(folder / ".docker-client"),
               COMPOSE_DISABLE_ENV_FILE="1", OS_IMAGE=image, OS_MEDIA_IMAGE=media_image, OS_PUBLIC_ORIGIN=ORIGIN,
               OS_READER_MODE="public")
    for base in ("OS_BASE_IMAGE", "OS_MEDIA_BASE_IMAGE"):
        if os.environ.get(base):
            env[base] = os.environ[base]
    compose = ["compose", "--env-file", "/dev/null", "-p", project, "-f", "compose.yaml"]

    def docker(*args, capture=False, timeout=180, stdin=None):
        result = sp.run(["docker", *args], env=env, cwd=definition, text=True, check=True, input=stdin,
                        stdout=sp.PIPE if capture else None, timeout=timeout)
        if capture:
            return result.stdout.strip()

    def stack(*args, **kwargs):
        return docker(*compose, *args, **kwargs)

    def verify_config(mode, submissions=None):
        env["OS_READER_MODE"] = mode
        if submissions is None:
            env.pop("OS_SUBMISSIONS", None)
        else:
            env["OS_SUBMISSIONS"] = submissions
        model = json.loads(stack("config", "--format", "json", capture=True))
        services = model["services"]
        require(model["name"] == project and set(services) == {"wiki", "media"}, "Wrong project")
        wiki, media = services["wiki"], services["media"]
        require(wiki["environment"] == {"OS_PUBLIC_ORIGIN": ORIGIN, "OS_READER_MODE": mode,
                                        "OS_SUBMISSIONS": submissions if submissions is not None else "open"}
                and not media.get("environment"), "Unexpected environment")
        require(not wiki.get("network_mode") and media["network_mode"] == "none"
                and not media.get("networks") and wiki["depends_on"]["media"]["condition"] == "service_healthy",
                "Unexpected service connectivity")
        for service, reference, target in ((wiki, image, "runtime"), (media, media_image, "media")):
            build = service["build"]
            require(service["image"] == reference and build["target"] == target
                    and Path(build["context"]).resolve() == folder.resolve()
                    and build["dockerfile"] == str(CONTAINERS / "Dockerfile"), "Wrong image context")
            require(not service.get("ports") and not service.get("privileged") and not service.get("cap_add")
                    and service["read_only"] and service["cap_drop"] == ["ALL"]
                    and service["security_opt"] == ["no-new-privileges:true"]
                    and int(service["mem_limit"]) == 1024**3 and service["cpus"] == 2
                    and service["pids_limit"] == 200 and service["init"], "Unexpected exposure or access")
        require(set(model["volumes"]) == {"data", "ipc"}, "Unexpected storage")
        for name, volume in model["volumes"].items():
            require(not volume.get("external") and volume["name"] == project + "_" + name, "Shared storage")

        def mounts(service):
            return sorted((v["type"], v["source"], v["target"], v.get("read_only", False))
                          for v in service["volumes"])

        require(mounts(wiki) == [("volume", "data", "/srv/data", False),
                                 ("volume", "ipc", "/run/omniscenda-media", True)]
                and mounts(media) == [("volume", "ipc", "/run/decoder", False)], "Unexpected mounts")

    for name in ("start.sh", "health.sh"):
        sp.run(["sh", "-n", definition / "runtime" / name], check=True)
    for mode in ("restricted", "public"):
        for setting in (None, "", "open", "closed"):
            verify_config(mode, setting)
    print("PASS offline Compose, private volume, both modes and shell syntax", flush=True)
    if not run:
        return

    # Resolve only the account's rootless engine. Keep client state inside the rehearsal.
    endpoint = Path("/run/user") / str(os.getuid()) / "docker.sock"
    require(endpoint.is_socket(), "Local rootless Docker socket unavailable")
    env["DOCKER_HOST"] = "unix://" + str(endpoint)
    env["BUILDX_CONFIG"] = str(folder / "buildx")
    options = json.loads(docker("info", "--format", "{{json .SecurityOptions}}", capture=True))
    require("name=rootless" in options, "Expected the rootless rehearsal engine")
    docker("version", "--format", "{{.Server.Version}}")
    print("Isolated project", project, flush=True)
    try:
        stack("build", "wiki", "media", timeout=3600)
        built = docker("image", "inspect", "--format", "{{.Id}}", image, capture=True)
        print("Image ID", built, flush=True)
        decoder = docker("image", "inspect", "--format", "{{.Id}}", media_image, capture=True)
        require(built != decoder, "The service images must be distinct")
        print("Media image ID", decoder, flush=True)
        previous = None
        original = None
        for mode, setting in (("public", "closed"), ("restricted", "closed"), ("public", "open")):
            verify_config(mode, setting)
            stack("up", "--pull", "never", "--no-build", "--force-recreate", "--wait",
                  "--wait-timeout", "150", "-d", "wiki")
            media_id = stack("ps", "--quiet", "media", capture=True)
            require(media_id and docker("inspect", "--format", "{{.Image}}", media_id, capture=True)
                    == decoder, "Unexpected decoder image")
            current = stack("ps", "--quiet", "wiki", capture=True)
            require(current and current != previous, "Service was not recreated")
            previous = current
            require(docker("inspect", "--format", "{{.Image}}", current, capture=True) == built,
                    "Unexpected runtime image")
            identity = stack("exec", "-T", "wiki", "stat", "-c", "%u %i %w",
                             "/srv/data/instance/application.sqlite", capture=True)
            if original is None:
                original = identity
            require(original == identity, "Database replaced during recreation")
            stack("exec", "-T", "wiki", "python3", "-IB", "tests/hosted.py", "--port", PORT)
            print("PASS hosted", mode, flush=True)
        for service in ("media", "wiki"):
            stack("exec", "-T", service, "python3", "-IB", "-c",
                  "import os, shutil; assert os.geteuid() != 0 and not shutil.which('bwrap')")
        stack("exec", "-T", "wiki", "python3", "-IB", "-c",
              "import shutil; assert not any(map(shutil.which, ['ffmpeg', 'ffprobe', 'pdfinfo', 'pdftoppm']))")
        stack("exec", "-T", "media", "python3", "-IB", "-c",
              "import socket, os; assert {name for _, name in socket.if_nameindex()} <= {'lo'}; "
              "assert not any(map(os.path.exists, ['/srv/data', '/var/run/docker.sock', '/srv/omniscenda']))")
        print("PASS unprivileged services without Bubblewrap, private networkless decoder", flush=True)
        # Run the existing application fixtures under the service identity and isolation.
        # The test suite resolves its imports relative to the tests directory.
        failures = []
        try:
            stack("exec", "-T", "-w", "/srv/omniscenda/app/tests", "wiki", "python3", "-IB",
                  "-", "-v", "--require-all", "--work-dir", "/tmp", "CustodyTests.test_region_pixel_selection",
                  "CustodyTests.test_time_fragment_contains_only_selected_wav_samples",
                  "CustodyTests.test_pdf_page_and_passive_whole",
                  "CustodyTests.test_no_fallback_when_tool_missing",
                  "CustodyTests.test_pdf_refusal_when_poppler_is_missing",
                  stdin=(folder / "app/tests/v1-assets.py").read_text())
        except sp.CalledProcessError:
            failures.append("media conversions")
        try:
            stack("exec", "-T", "wiki", "python3", "-IB", "tests/hosted.py", "--port", PORT, "--full")
        except sp.CalledProcessError:
            failures.append("full runtime probe")
        stack("stop", "media")
        stack("exec", "-T", "wiki", "python3", "-IB", "-", stdin="""
import sys, time
sys.path.insert(0, "bin")
from v1_assets import check_tools, Problem
try:
    check_tools(time.monotonic() + 3)
except Problem as error:
    assert error.status == 503
else:
    raise RuntimeError("Decoder outage did not fail closed")
print("PASS decoder outage refused")
""")
        stack("stop", "wiki")

        stack("run", "--rm", "--no-deps", "--pull", "never", "-T", "--entrypoint", "python3",
              "wiki", "-IB", "-", stdin=(folder / "tools/dev/tests/container-state.py").read_text())
        require(not failures, "Container qualification failed for " + ", ".join(failures))
    finally:
        try:
            stack("down", "--volumes", "--timeout", "15")
        finally:
            for tag in (image, media_image):
                if docker("image", "ls", "--quiet", tag, capture=True):
                    docker("image", "rm", tag)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Build and test on the local Docker engine")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with tempfile.TemporaryDirectory(prefix="os-container-") as work:
        check(Path(work), args.run)
