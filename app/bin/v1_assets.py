"""Private custody and byte projection for Python V1 compositions."""

import base64
from contextlib import ExitStack, contextmanager
from decimal import Decimal
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

import media_transport as wire
import requests_evidence
import v1_composition as composition
from v1_core import Problem, field, identifier, require
from v1_drafts import hex_digest, payload
from v1_lineage import available, current_profile, default_profile, now_utc

KIND = "composition_media_source"
MAX_BYTES = wire.MAX_BYTES
MAX_PROJECTION = 32 * 1024 * 1024
MAX_SECONDS = 120
MAX_PIXELS = 4096 * 4096
MAX_PAGES = 16
INPUT = "/proc/self/fd/0"
DEMUXERS = {
    "image/png": "png_pipe", "image/jpeg": "jpeg_pipe",
    "audio/wav": "wav", "audio/mpeg": "mp3", "video/mp4": "mov",
}
PROFILE_USES = {
    "cite": ("reference",), "retain": ("store",), "display": ("read",),
    "download": ("read", "store"), "transform": ("read", "store"),
    "redistribute": ("read", "reference"),
}
PROOF_USES = {"display": "display", "download": "display", "redistribute": "redistribute"}


class TextOutputLimit(Problem):
    def __init__(self):
        super().__init__(409, "PDF text exceeds the working limit.")


@contextmanager
def opened(path, flags, *, parent=None):
    fd = os.open(path, flags | os.O_CLOEXEC, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def private(fd):
    info = os.fstat(fd)
    require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
            "Media custody is not private.", 409)
    return info


def read_blob(ctx, sha256):
    """Read the exact verified bytes through checked Linux directory descriptors."""
    hex_digest(sha256)
    home = Path(ctx.home)
    require(home.is_absolute() and home.anchor == "/" and ".." not in home.parts,
            "An absolute private instance is required.", 409)
    directory = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    try:
        with ExitStack() as stack:
            fd = stack.enter_context(opened("/", directory))
            for part in home.parts[1:]:
                fd = stack.enter_context(opened(part, directory, parent=fd))
            private(fd)
            media = stack.enter_context(opened("media", directory, parent=fd))
            private(media)
            with opened(sha256, os.O_PATH | os.O_NOFOLLOW, parent=media) as entry:
                before = private(entry)
                require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                        and 0 < before.st_size <= MAX_BYTES, "Invalid custody file.", 409)
                with open(f"/proc/self/fd/{entry}", "rb") as source:
                    data = source.read(before.st_size + 1)
                    after = os.fstat(source.fileno())
                require((before.st_ctime_ns, before.st_mtime_ns, before.st_size, before.st_nlink)
                        == (after.st_ctime_ns, after.st_mtime_ns, after.st_size, after.st_nlink)
                        and len(data) == before.st_size and hashlib.sha256(data).hexdigest() == sha256,
                        "Custody bytes changed or do not match the digest.", 409)
                return data
    except OSError:
        raise Problem(409, "Custody file unavailable.") from None


def media_tool(tool, args, data, deadline, *, limit=MAX_BYTES):
    """Run a local decoder with sealed input, bounded output and no network or instance access."""
    require(wire.endpoint() is None and os.access("/usr/bin/bwrap", os.X_OK),
            "An isolated media utility is unavailable.", 503)
    wrapper = [
        "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
    ]
    for name, value in DECODER_ENV.items():
        wrapper.extend(("--setenv", name, value))
    return _run(wrapper + ["--"], tool, args, data, deadline, limit)


DECODER_ENV = {
    "LC_ALL": "C", "OPENBLAS_NUM_THREADS": "1",
    "LD_LIBRARY_PATH": "/usr/lib/x86_64-linux-gnu/blas:/usr/lib/x86_64-linux-gnu/lapack",
}


def container_tool(tool, args, data, deadline, *, limit=MAX_BYTES):
    """Only the isolated worker image provides this deployment marker."""
    require(Path("/etc/omniscenda-decoder").is_file(), "Missing media isolation.", 503)
    return _run([], tool, args, data, deadline, limit)


def _run(prefix, tool, args, data, deadline, limit):
    require(tool in ("ffmpeg", "ffprobe", "pdfinfo", "pdftoppm", "pdftotext"), "Unknown media utility.", 503)
    executable = "/usr/bin/" + tool
    require(all(os.access(path, os.X_OK) for path in (executable, "/usr/bin/prlimit")),
            "An isolated media utility is unavailable.", 503)
    command = prefix + [
        "/usr/bin/prlimit", f"--fsize={limit}:{limit}", "--as=1073741824:1073741824",
        "--cpu=8:8", "--nofile=64:64", "--core=0:0", "--", executable, *args,
    ]
    try:
        with (
            os.fdopen(os.memfd_create("media-input", os.MFD_ALLOW_SEALING), "w+b") as source,
            os.fdopen(os.memfd_create("media-output"), "rb") as output,
            os.fdopen(os.memfd_create("media-errors"), "rb") as errors,
        ):
            source.write(data)
            source.flush()
            fcntl.fcntl(source, fcntl.F_ADD_SEALS,
                        fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
            source.seek(0)
            remaining = deadline - time.monotonic()
            require(remaining > 0, "Media processing limit exceeded.", 409)
            result = subprocess.run(command, stdin=source, stdout=output, stderr=errors,
                                    timeout=min(remaining, 12), check=False, cwd="/", env=DECODER_ENV)
            if tool == "pdftotext" and os.fstat(output.fileno()).st_size >= limit:
                raise TextOutputLimit()
            require(result.returncode == 0 and not os.fstat(errors.fileno()).st_size,
                    "Media utility refused the file or isolation failed.", 409)
            output.seek(0)
            value = output.read(limit + 1)
            require(0 < len(value) < limit, "Media output limit exceeded.", 409)
            return value
    except (OSError, subprocess.TimeoutExpired):
        raise Problem(409, "Media processing failed or exceeded its time limit.") from None


def input_args(mime):
    return ["-protocol_whitelist", "file,pipe", "-f", DEMUXERS[mime], "-threads", "1", "-i", INPUT]


def pixel_dimensions(width, height):
    require(type(width) is int and type(height) is int and 0 < width <= 4096
            and 0 < height <= 4096 and width * height <= MAX_PIXELS, "Image dimensions exceed limits.", 409)
    return {"width": width, "height": height}


def duration_ms(seconds):
    value = int(seconds * 1000)
    require(0 < value <= MAX_SECONDS * 1000 and seconds <= MAX_SECONDS,
            "Media duration exceeds limits.", 409)
    return value


def audio_seconds(frames, stream):
    rate = sample_rate(stream)
    return Decimal(sum(frame["nb_samples"] for frame in frames)) / rate


def sample_rate(stream):
    rate = int(stream["sample_rate"])
    require(0 < rate <= 192000 and 0 < stream["channels"] <= 8, "Unsupported audio layout.", 409)
    return rate


def check_container(mime, data):
    if mime == "image/png":
        matches = data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82")
    elif mime == "image/jpeg":
        matches = data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")
    elif mime == "audio/wav":
        matches = data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    elif mime == "audio/mpeg":
        matches = data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224)
    elif mime == "video/mp4":
        matches = data[4:8] == b"ftyp" and data[8:12] in (
            b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"avc1", b"mp41", b"mp42", b"M4V ", b"dash")
    else:
        matches = mime == "application/pdf" and data.startswith(b"%PDF-")
    require(matches, "Custody bytes do not match the declared media type.", 409)


def check_tools(deadline, run=None):
    if run is None:
        path = wire.endpoint()
        if path is not None:
            wire.request(path, "health", None, b"", deadline)
            return
        run = media_tool
    for name in ("prlimit", "ffmpeg", "ffprobe", "pdfinfo", "pdftoppm"):
        require(os.access("/usr/bin/" + name, os.X_OK), "Media dependency unavailable.", 503)
    run("ffprobe", ["-version"], b"", deadline)


def extract_text(data, deadline, run):
    """Use only the existing decoder boundary and the verified document limits."""
    measure("application/pdf", data, deadline, run)
    return run("pdftotext", ["-enc", "UTF-8", INPUT, "-"], data, deadline, limit=wire.MAX_REPORT_TEXT)


def pdf_metadata(data, deadline, run):
    info = run("pdfinfo", [INPUT], data, deadline, limit=65536)
    flags = re.findall(rb"^Encrypted:[ \t]*(.*)$", info, re.M)
    counts = re.findall(rb"^Pages:[ \t]*(.*)$", info, re.M)
    # Refuse ambiguous fields when a metadata value contains a line break.
    encrypted = re.match(rb"(yes|no)\b", flags[0]) if len(flags) == 1 else None
    pages = re.fullmatch(rb"([0-9]{1,10})[ \t]*", counts[0]) if len(counts) == 1 else None
    return encrypted[1] if encrypted else None, int(pages[1]) if pages else 0


def extract_report_text(data, deadline, run):
    """Read consecutive page ranges from the same PDF under one deadline and text budget."""
    if len(data) > wire.MAX_REPORT_BYTES:
        raise wire.ReportRefusal("pdf-byte-budget")
    if not data.startswith(b"%PDF-"):
        raise wire.ReportRefusal("pdf-invalid")
    wire.remaining(deadline)
    encrypted, pages = pdf_metadata(data, deadline, run)
    if encrypted == b"yes":
        raise wire.ReportRefusal("pdf-encrypted")
    if encrypted != b"no" or pages < 1:
        raise wire.ReportRefusal("pdf-invalid")
    if pages > wire.MAX_REPORT_PAGES:
        raise wire.ReportRefusal("pdf-page-limit")
    output = bytearray()
    for first in range(1, pages + 1, MAX_PAGES):
        wire.remaining(deadline)
        last = min(first + MAX_PAGES - 1, pages)
        count = last - first + 1
        room = wire.MAX_REPORT_TEXT - len(output)
        if room <= count:
            raise wire.ReportRefusal("pdf-text-limit")
        try:
            batch = run("pdftotext", ["-f", str(first), "-l", str(last), "-enc", "UTF-8", INPUT, "-"],
                        data, deadline, limit=room)
        except TextOutputLimit:
            raise wire.ReportRefusal("pdf-text-limit") from None
        if len(batch) >= room:
            raise wire.ReportRefusal("pdf-text-limit")
        if batch.count(b"\f") != count or not batch.endswith(b"\f"):
            raise wire.ReportRefusal("pdf-text-format")
        output.extend(batch)
    wire.remaining(deadline)
    return pages, bytes(output)


def research_text(data, deadline):
    wire.remaining(deadline)
    path = wire.endpoint()
    if path is None:
        pages, raw = extract_report_text(data, deadline, media_tool)
    else:
        result, raw = wire.request(path, "report-text", "application/pdf", data, deadline)
        pages = result["pages"]
    wire.remaining(deadline)
    if raw.count(b"\f") != pages or not raw.endswith(b"\f"):
        raise wire.ReportRefusal("pdf-text-format")
    try:
        return raw[:-1].decode("utf-8").split("\f")
    except UnicodeError:
        raise wire.ReportRefusal("pdf-text-format") from None


def probe(mime, data, deadline):
    path = wire.endpoint()
    if path is None:
        return measure(mime, data, deadline, media_tool)
    result, output = wire.request(path, "probe", mime, data, deadline)
    dimensions = result.get("dimensions")
    require(not output and type(dimensions) is dict, "Invalid media response.", 503)
    expected = {"application/pdf": {"pages"}, "video/mp4": {"width", "height", "duration_ms"}}
    fields = expected.get(mime, {"duration_ms"} if mime.startswith("audio/") else {"width", "height"})
    limits = {"width": 4096, "height": 4096, "duration_ms": MAX_SECONDS * 1000, "pages": MAX_PAGES}
    require(dimensions.keys() == fields and all(type(n) is int and 0 < n <= limits[k]
            for k, n in dimensions.items()), "Invalid media dimensions.", 503)
    return dimensions


def measure(mime, data, deadline, run):
    check_container(mime, data)
    if mime == "application/pdf":
        require(os.access("/usr/bin/pdftoppm", os.X_OK), "An isolated PDF renderer is unavailable.", 503)
        encrypted, pages = pdf_metadata(data, deadline, run)
        require(encrypted == b"no", "Encrypted PDFs are not supported.", 409)
        require(1 <= pages <= MAX_PAGES, "Invalid or oversized PDF page count.", 409)
        return {"pages": pages}
    try:
        document = json.loads(run("ffprobe", [
            "-v", "error", "-err_detect", "explode", *input_args(mime),
            "-show_streams", "-show_frames", "-show_format", "-show_entries",
            "stream=index,codec_type,codec_name,width,height,sample_rate,channels:stream_disposition=attached_pic"
            ":frame=stream_index,width,height,nb_samples,best_effort_timestamp_time,pkt_duration_time,duration_time"
            ":format=start_time",
            "-of", "json",
        ], data, deadline, limit=4 * 1024 * 1024))
        streams = document["streams"]
        frames = document["frames"]
        audio = [stream for stream in streams if stream["codec_type"] == "audio"]
        video = [stream for stream in streams if stream["codec_type"] == "video"]
        if mime.startswith("audio/"):
            require(len(streams) == len(audio) == 1, "Unsupported audio streams.", 409)
            codec = audio[0]["codec_name"]
            require((mime == "audio/mpeg" and codec == "mp3")
                    or (mime == "audio/wav" and codec.startswith("pcm_")), "Unsupported audio codec.", 409)
            return {"duration_ms": duration_ms(audio_seconds(frames, audio[0]))}
        require(len(video) == 1 and len(audio) <= 1 and len(streams) == 1 + len(audio)
                and not video[0]["disposition"]["attached_pic"], "Unsupported video streams.", 409)
        visual = [frame for frame in frames if frame["stream_index"] == video[0]["index"]]
        dimensions = pixel_dimensions(video[0]["width"], video[0]["height"])
        require(visual and all(all(frame[key] == value for key, value in dimensions.items())
                               for frame in visual), "Inconsistent frame dimensions.", 409)
        codec = video[0]["codec_name"]
        if mime.startswith("image/"):
            require(len(visual) == len(streams) == 1 and codec == ("png" if mime == "image/png" else "mjpeg"),
                    "Unsupported image encoding.", 409)
            return dimensions
        require(mime == "video/mp4" and codec in ("h264", "hevc", "av1", "mpeg4"),
                "Unsupported video encoding.", 409)
        timestamps = [Decimal(frame["best_effort_timestamp_time"]) for frame in visual]
        ends = [timestamp + Decimal(frame.get("duration_time") or frame["pkt_duration_time"])
                for timestamp, frame in zip(timestamps, visual)]
        require(all(end > start for start, end in zip(timestamps, ends)), "Invalid video timing.", 409)
        first, last = min(timestamps), max(ends)
        if audio:
            samples = [frame for frame in frames if frame["stream_index"] == audio[0]["index"]]
            require(samples, "Empty audio stream.", 409)
            rate = sample_rate(audio[0])
            audio_times = [Decimal(frame["best_effort_timestamp_time"]) for frame in samples]
            first = min(first, *audio_times)
            last = max(last, max(at + Decimal(frame["nb_samples"]) / rate
                                 for at, frame in zip(audio_times, samples)))
        starts_at = document.get("format", {}).get("start_time")
        origin = Decimal(starts_at) if starts_at is not None else first
        return dict(dimensions, duration_ms=duration_ms(last - origin))
    except (KeyError, ValueError, TypeError, ArithmeticError):
        raise Problem(409, "Unable to measure media.") from None


def proof_chain(ctx, ref, uses, scope):
    pinned, current = (ctx.get("evidence", ref["id"], rev) for rev in (ref["revision"], None))
    stable = ("source", "edition", "digest", "locator", "upstream")
    require(all(pinned.get(key) == current.get(key) for key in stable), "Media proof identity changed.", 409)
    needed = {"cite", "retain"} | {PROOF_USES[use] for use in uses if use in PROOF_USES}
    policy_uses = {policy for use in ("cite", "retain", *uses) for policy in PROFILE_USES[use]}
    seen, active = set(), set()
    timestamp = now_utc(ctx)

    def verify(row, depth):
        key = row["id"]
        require(key not in active and depth < 32, "Media proof lineage exceeds limits.", 409)
        if key in seen:
            return
        require(len(seen) + len(active) < 128, "Media proof lineage exceeds limits.", 409)
        require(row.get("custody") == "retained" and all(available(row, right, ctx) for right in needed),
                "Media proof or upstream rights are unavailable.", 409)
        profile = current_profile(ctx, row["source"], row["edition"])
        profile = profile or default_profile(row["source"], row["edition"])
        require(profile.get("classification") not in ("unknown", "doubtful") and all(
            requests_evidence.source_use(row, profile, use, scope, now=timestamp)["verdict"] == "allowed"
            for use in policy_uses), "Media source profile restricts this use.", 409)
        parents = row.get("upstream", [])
        require(isinstance(parents, list) and len(parents) <= 100, "Media proof lineage exceeds limits.", 409)
        active.add(key)
        for parent in parents:
            verify(ctx.get("evidence", parent), depth + 1)
        active.remove(key)
        seen.add(key)

    require(pinned.get("custody") == "retained" and all(available(pinned, right, ctx) for right in needed),
            "Pinned media proof does not authorize this use.", 409)
    verify(current, 0)


def covered(child, parent):
    start, end = composition.interval(child)
    lower, upper = composition.interval(parent)
    return start >= lower and (upper is None or (end is not None and end <= upper))


def source_chain(ctx, ref, uses, seen=None):
    """Enforce exact custody, proof and inherited grants for a local source."""
    seen = set() if seen is None else seen
    require(ref["id"] not in seen and len(seen) < 32, "Media custody lineage exceeds limits.", 409)
    seen.add(ref["id"])
    pinned, current = composition.local_source(ctx, ref)
    require(all(all(composition.rights(row["rights"])[use] for use in uses) for row in (pinned, current)),
            "Local media rights are restricted.", 409)
    proof_chain(ctx, pinned["evidence"], uses,
                {"domain": ctx.domain, "kind": KIND, "subjectId": ref["id"]})
    parent = pinned.get("derivedFrom")
    if parent is not None:
        upstream = source_chain(ctx, parent, uses | {"transform"}, seen)
        require(pinned["sha256"] != upstream["sha256"], "Derivative repeats its parent bytes.", 409)
    return pinned


def handle(ctx, data, *, cli=False):
    """Provision or restrict a source from the verified C05 console transport."""
    require(ctx.op == "C05" and cli is True and ctx.actor.get("kind") == "human"
            and not ctx.admin and "C05" in ctx.actor.get("actions", ()),
            "C05 requires a delegated human console actor.", 403)
    require(ctx.db.in_transaction, "Media custody requires the API transaction.", 503)
    action = composition.choose(data.get("action"), ("provision", "restrict"), "Custody action")
    common = ("action", "id", "revision", "reason")
    if action == "provision":
        composition.shape(data, (*common, "mime", "sha256", "license", "evidence", "credit", "rights",
                                 "validFrom", "validUntil"), ("derivedFrom",))
    else:
        composition.shape(data, common)
    key = identifier(data["id"])
    expected = composition.integer(data["revision"], "Custody revision", 0)
    reason = field(data, "reason")
    old = ctx.get(KIND, key, optional=True)
    require(expected == (old["revision"] if old else 0), "Custody revision conflict.", 409)
    if action == "restrict":
        require(old is not None and old["status"] == "authorized", "No authorized source to restrict.", 409)
        return ctx.save(KIND, key, dict(payload(old), status="restricted", reason=reason), expected)

    mime = composition.choose(data["mime"], composition.MEDIA, "Media type")
    sha256 = hex_digest(data["sha256"])
    proof = composition.pointer(data["evidence"], "Rights evidence")
    credit = data["credit"]
    composition.localized(credit, 2048, "Media credit")
    declared = composition.rights(data["rights"])
    uses = {use for use, granted in declared.items() if granted}
    license_id = field(data, "license", 256)
    start, end = composition.interval(data)
    require(end is None or end > ctx.now, "Media grant already expired.", 409)
    proof_chain(ctx, proof, uses, {"domain": ctx.domain, "kind": KIND, "subjectId": key})
    parent = data.get("derivedFrom")
    if parent is not None:
        parent = composition.pointer(parent, "Parent custody reference")
        upstream = source_chain(ctx, parent, uses | {"transform"}, {key})
        current = ctx.get(KIND, parent["id"])
        require(sha256 != upstream["sha256"] and all(covered(data, grant) for grant in (upstream, current)),
                "Derivative exceeds its parent custody grant.", 409)
    raw = read_blob(ctx, sha256)
    dimensions = probe(mime, raw, time.monotonic() + 15)
    return ctx.save(KIND, key, {
        "status": "authorized", "reason": reason, "mime": mime, "sha256": sha256, "size": len(raw),
        "dimensions": dimensions, "license": license_id, "evidence": proof, "credit": credit,
        "rights": declared, "validFrom": start, "validUntil": end, "derivedFrom": parent,
    }, expected)


def check_rendition(ctx, asset, version, rendition, uses):
    """Extend composition's edition checks with custody lineage and live source profiles."""
    uses = set(uses)
    require(uses <= set(composition.USES), "Unknown media use.", 409)
    selected = composition.rendition_for_use(ctx, asset, version, rendition, uses)
    for _ in range(32):
        entry = ctx.get("media_edition", asset, version)["renditions"][rendition]
        # A later encoding may have new bytes. The exact reviewed encoding remains pinned,
        # with both its original grant and the current edition grant checked above.
        local = source_chain(ctx, entry["source"], uses)
        require(all(entry[key] == local.get(key) for key in
                    ("mime", "sha256", "size", "dimensions", "evidence", "license")),
                "Media edition differs from measured custody.", 409)
        parent = entry["derivedFrom"]
        if parent is None:
            require(local.get("derivedFrom") is None, "Media custody lineage is unbound.", 409)
            return selected
        asset, version, rendition = parent["id"], parent["revision"], parent["rendition"]
        parent_row = ctx.get("media_edition", asset, version)["renditions"].get(rendition)
        require(parent_row and parent_row["source"] == local.get("derivedFrom"),
                "Media custody lineage changed.", 409)
        uses.add("transform")
    raise Problem(409, "Media edition lineage exceeds limits.")


def render_pdf_page(data, number, deadline, run):
    return run("pdftoppm", [
        "-f", str(number), "-l", str(number), "-singlefile", "-hide-annotations",
        "-scale-to", "1600", "-png", INPUT,
    ], data, deadline)


def passive_pdf(data, pages, deadline, run):
    # Pillow reads only bounded PNGs generated by the isolated renderer.
    try:
        from PIL import Image
    except ImportError:
        raise Problem(503, "Passive PDF encoding is unavailable.") from None
    with ExitStack() as stack:
        images = []
        for number in range(1, pages + 1):
            png = render_pdf_page(data, number, deadline, run)
            source = stack.enter_context(Image.open(BytesIO(png), formats=["PNG"]))
            pixel_dimensions(*source.size)
            image = source.convert("RGB")
            stack.callback(image.close)
            images.append(image)
        output = BytesIO()
        images[0].save(output, "PDF", save_all=True, append_images=images[1:],
                       creationDate=None, modDate=None)
        require(output.tell() < MAX_BYTES, "Passive PDF exceeds the output limit.", 409)
        return output.getvalue()


def milliseconds(value):
    return f"{value // 1000}.{value % 1000:03d}"


def isolate(data, entry, fragment, deadline):
    mime = entry["mime"]
    if fragment is None and mime != "application/pdf":
        return mime, data
    path = wire.endpoint()
    if path is None:
        return convert(data, entry, fragment, deadline, media_tool)
    result, output = wire.request(path, "convert", mime, data, deadline, fragment)
    expected = ("application/pdf" if fragment is None else "video/mp4" if mime == "video/mp4"
                else "audio/wav" if mime.startswith("audio/") else "image/png")
    require(result.get("mime") == expected and output, "Invalid media conversion.", 503)
    check_container(expected, output)
    return expected, output


def convert(data, entry, fragment, deadline, run):
    mime = entry["mime"]
    dimensions = entry["dimensions"]
    if fragment is None:
        if mime == "application/pdf":
            try:
                return mime, passive_pdf(data, dimensions["pages"], deadline, run)
            except OSError:
                raise Problem(409, "Passive PDF encoding failed.") from None
        return mime, data

    kind = composition.fragment_shape(fragment, "Reviewed fragment")
    composition.check_bounds(fragment, entry)
    if kind == "page":
        return "image/png", render_pdf_page(data, fragment["number"], deadline, run)
    args = ["-nostdin", "-v", "error", "-xerror", "-err_detect", "explode", "-noautorotate",
            *input_args(mime), "-filter_threads", "1", "-map_metadata", "-1", "-map_chapters", "-1"]
    if kind == "region":
        require((fragment["width"], fragment["height"]) != (dimensions["width"], dimensions["height"]),
                "A region must exclude part of the rendition.", 409)
        crop = "crop={width}:{height}:{x}:{y}:exact=1".format(**fragment)
        args.extend(("-map", "0:v:0", "-an", "-vf", "format=rgba," + crop))
        if mime.startswith("image/"):
            return "image/png", run("ffmpeg", [
                *args, "-frames:v", "1", "-threads", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1",
            ], data, deadline)
    else:
        start, end = fragment["start_ms"], fragment["end_ms"]
        require(start > 0 or end < dimensions["duration_ms"],
                "A time fragment must exclude part of the rendition.", 409)
        origin = milliseconds(start)
        span = f"start={origin}:end={milliseconds(end)}"
        audio = f"atrim={span},asetpts=PTS-STARTPTS"
        if mime.startswith("audio/"):
            return "audio/wav", run("ffmpeg", [
                *args, "-map", "0:a:0", "-af", audio, "-threads", "1",
                "-c:a", "pcm_s16le", "-f", "wav", "pipe:1",
            ], data, deadline)
        args.extend(("-map", "0:v:0", "-map", "0:a:0?", "-vf", f"trim={span},setpts=PTS-{origin}/TB",
                     "-af", f"atrim={span},asetpts=PTS-{origin}/TB", "-c:a", "alac",
                     "-t", milliseconds(end - start)))
    return "video/mp4", run("ffmpeg", [
        *args, "-threads", "1", "-c:v", "libx264", "-bf", "0",
        "-fps_mode", "passthrough", "-pix_fmt", "yuv444p",
        "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1",
    ], data, deadline)


def projected_assets(ctx, reviewed, *, for_export=False, optional_keys=()):
    """Project reviewed figures; allow late conversion omissions only for opted-in placements."""
    if reviewed is None or not reviewed["media"]:
        return {}
    require(ctx.db.in_transaction, "Media projection requires a consistent API transaction.", 503)
    deadline = time.monotonic() + 30
    result, outputs = {}, {}
    total = consumed = 0
    for key, pin in reviewed["media"].items():
        require(time.monotonic() < deadline, "Media projection time limit exceeded.", 409)
        uses = {"display"}
        if for_export:
            uses.update(("download", "redistribute"))
        if pin["fragment"] or pin["mime"] == "application/pdf":
            uses.add("transform")
        entry = check_rendition(ctx, pin["assetId"], pin["revision"], pin["rendition"], uses)
        require(all(entry[field] == pin[field] for field in
                    ("mime", "sha256", "dimensions", "evidence", "source", "license")),
                "Reviewed media pin changed.", 409)
        request = (entry["sha256"], entry["mime"],
                   tuple(sorted((pin["fragment"] or {}).items())))
        if request not in outputs:
            consumed += entry["size"]
            require(consumed <= MAX_PROJECTION, "Media projection input limit exceeded.", 409)
            raw = read_blob(ctx, entry["sha256"])
            require(len(raw) == entry["size"], "Measured custody size changed.", 409)
            try:
                mime, data = isolate(raw, entry, pin["fragment"], deadline)
                dimensions = entry["dimensions"] if data is raw else probe(mime, data, deadline)
                fragment = pin["fragment"]
                if fragment and fragment["kind"] == "region":
                    require(all(dimensions.get(axis) == fragment[axis] for axis in ("width", "height")),
                            "The encoded region differs from its selection.", 409)
                if fragment and fragment["kind"] == "time":
                    require(0 < dimensions.get("duration_ms", 0) <= fragment["end_ms"] - fragment["start_ms"],
                            "The encoded time fragment exceeds its selection.", 409)
            except Problem:
                if key not in optional_keys:
                    raise
                continue
            outputs[request] = {
                "mime": mime, "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data), "dimensions": dimensions, "bytes": base64.b64encode(data).decode("ascii"),
            }
        item = outputs[request]
        total += item["size"]
        require(total <= MAX_PROJECTION, "Media projection output limit exceeded.", 409)
        result[key] = dict(item, dimensions=dict(item["dimensions"]))
    return result
