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
    # Ignore ambient Docker contexts, Compose project overrides and dotenv files.
    env = dict(PATH=os.environ["PATH"], HOME=str(folder), DOCKER_CONFIG=str(folder / ".docker-client"),
               COMPOSE_DISABLE_ENV_FILE="1", OS_IMAGE=image, OS_PUBLIC_ORIGIN=ORIGIN,
               OS_READER_MODE="public")
    if os.environ.get("OS_BASE_IMAGE"):
        env["OS_BASE_IMAGE"] = os.environ["OS_BASE_IMAGE"]
    compose = ["compose", "--env-file", "/dev/null", "-p", project, "-f", "compose.yaml"]

    def docker(*args, capture=False, timeout=180, stdin=None):
        result = sp.run(["docker", *args], env=env, cwd=definition, text=True, check=True, input=stdin,
                        stdout=sp.PIPE if capture else None, timeout=timeout)
        if capture:
            return result.stdout.strip()

    def stack(*args, **kwargs):
        return docker(*compose, *args, **kwargs)

    def verify_config(mode):
        env["OS_READER_MODE"] = mode
        model = json.loads(stack("config", "--format", "json", capture=True))
        require(model["name"] == project and set(model["services"]) == {"wiki"}, "Wrong project")
        wiki = model["services"]["wiki"]
        require(wiki["image"] == image and Path(wiki["build"]["context"]).resolve() == folder.resolve()
                and wiki["build"]["dockerfile"] == str(CONTAINERS / "Dockerfile"), "Wrong image context")
        require(wiki["environment"] == {"OS_PUBLIC_ORIGIN": ORIGIN, "OS_READER_MODE": mode},
                "Unexpected environment")
        require(not wiki.get("ports") and not wiki.get("privileged") and not wiki.get("cap_add")
                and not wiki.get("network_mode") and wiki["read_only"]
                and wiki["cap_drop"] == ["ALL"] and wiki["security_opt"] == ["no-new-privileges:true"],
                "Unexpected exposure or access")
        require(list(model["volumes"]) == ["data"] and not model["volumes"]["data"].get("external")
                and model["volumes"]["data"]["name"] == project + "_data", "Shared storage")
        volume, = wiki["volumes"]
        require((volume["type"], volume["source"], volume["target"]) == ("volume", "data", "/srv/data"),
                "Unexpected mount")

    for name in ("start.sh", "health.sh"):
        sp.run(["sh", "-n", definition / "runtime" / name], check=True)
    for mode in ("restricted", "public"):
        verify_config(mode)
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
        stack("build", "wiki", timeout=3600)
        built = docker("image", "inspect", "--format", "{{.Id}}", image, capture=True)
        print("Image ID", built, flush=True)
        previous = None
        original = None
        for mode in ("public", "restricted", "public"):
            verify_config(mode)
            stack("up", "--pull", "never", "--no-build", "--force-recreate", "--wait",
                  "--wait-timeout", "150", "-d", "wiki")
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
        # Run the existing application fixtures under the service identity and isolation.
        # The test suite resolves its imports relative to the tests directory.
        failures = []
        try:
            stack("exec", "-T", "-w", "/srv/omniscenda/app/tests", "wiki", "python3", "-IB",
                  "-", "--work-dir", "/tmp", "CustodyTests.test_region_pixel_selection",
                  "CustodyTests.test_time_fragment_contains_only_selected_wav_samples",
                  "CustodyTests.test_pdf_page_and_passive_whole",
                  "CustodyTests.test_no_fallback_when_tool_missing",
                  stdin=(folder / "app/tests/v1-assets.py").read_text())
        except sp.CalledProcessError:
            failures.append("media conversions")
        try:
            stack("exec", "-T", "wiki", "python3", "-IB", "tests/hosted.py", "--port", PORT, "--full")
        except sp.CalledProcessError:
            failures.append("full runtime probe")
        stack("stop", "wiki")

        stack("run", "--rm", "--no-deps", "--pull", "never", "-T", "--entrypoint", "python3",
              "wiki", "-IB", "-", stdin=(folder / "tools/dev/tests/container-state.py").read_text())
        require(not failures, "Container qualification failed for " + ", ".join(failures))
    finally:
        try:
            stack("down", "--volumes", "--timeout", "15")
        finally:
            if docker("image", "ls", "--quiet", image, capture=True):
                docker("image", "rm", image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Build and test on the local Docker engine")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with tempfile.TemporaryDirectory(prefix="os-container-") as work:
        check(Path(work), args.run)
