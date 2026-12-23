# Private composition media custody

An authenticated human with a current C05 grant for the domain can provision or restrict a composition source from the local console. A provision records the actual file's type, byte count, SHA-256 and dimensions or duration. It also records the license, attribution, effective dates, allowed uses, exact rights evidence and any parent. Use C03 to create a media edition tied to the resulting custody revision. Use the reviewed composition path to obtain bytes for its pinned figures.

## Provision a source

Place an approved local copy at `<home>/media/<sha256>` before provisioning. The name is its lowercase SHA-256. The instance directory, media directory and file must be owned by the application user with no group or other access. Use an ordinary file with one hard link and a path free of symlink components. The command accepts no path or remote URL and leaves the staged bytes under operator custody.

Pass the following JSON to the console operation. Replace the illustrative digest and evidence reference with those for the local copy and its verified rights proof.

```json
{
  "action": "provision",
  "id": "guide-illustration",
  "revision": 0,
  "mime": "image/png",
  "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "evidence": {"id": "illustration-permission", "revision": 2},
  "license": "Permission recorded in the verified evidence",
  "credit": {"en": "Example Studio"},
  "rights": {"display": true, "download": false, "transform": true, "redistribute": false},
  "validFrom": 0,
  "validUntil": null,
  "reason": "Authorize the reviewed guide illustration"
}
```

Use revision zero to create the record and its current revision to revise it. Times are UTC epoch seconds. The end is exclusive and can be null for an open grant. A derivative also supplies `derivedFrom` as an exact custody `{id, revision}` pointer and names the corresponding parent edition rendition in C03. Its custody interval and rights must fit the parent's applicable grants. The proof and its upstream evidence must be verified, retained and eligible for the requested uses. Applicable source profiles use the domain, `kind: composition_media_source`, and the custody ID as `subjectId`.

To hold a source, submit `action: "restrict"` with its ID, current revision and a reason. The hold blocks the current source, its prior pins and dependent renditions even if the bytes have gone missing. Provision again with the current revision and checked proof to record a new explicit grant. A grant change can require a new edition or composition review.

## Read a reviewed figure

The private application returns the actual served MIME, SHA-256, byte count, dimensions and base64 bytes for each projected figure key. Display requires a display grant. Exports also require download and redistribution grants. Transforming figures requires a transform grant. A source change, expired right, missing byte or unavailable conversion causes refusal at projection. Figures omitted by composition review stay omitted.

| Selection | Source | Served format |
| --- | --- | --- |
| Region | PNG, JPEG | PNG containing the selected pixels |
| Region | MP4 | MP4 containing the selected pixels across frames, without audio |
| Page | PDF | Rendered PNG of the selected one-based page |
| Time | WAV, MP3 | PCM WAV containing the selected audio samples |
| Time | MP4 | MP4 with re-encoded frames and optional lossless ALAC audio |
| Whole rendition | PNG, JPEG, WAV, MP3, MP4 | Checked bytes in the original allowed MIME |
| Whole rendition | PDF | Image-only PDF assembled from rendered pages with transform permission |

Region coordinates are zero-based encoded pixels. Time uses milliseconds with an exclusive end. A region or time fragment must exclude part of the rendition. Video selections that cannot be encoded within the given time interval are refused. PDF rendering suppresses annotations and keeps the original document's actions out of the served result. Encrypted PDFs are refused.

The packaged web service sends bounded bytes and a selection to a dedicated decoder over a private Unix socket. The decoder uses prlimit, FFmpeg and ffprobe for raster, audio and video, Poppler for PDF metadata and rendering, and Pillow for whole-PDF encoding. The worker has no route to the network or private application storage. A failed connection refuses the operation. Neither container requires Bubblewrap.

For standalone Linux processing, a trusted local caller may select the same isolated service through an absolute `OS_MEDIA_SOCKET` path to its protected Unix socket. The packaged deployment uses `/run/omniscenda-media/decoder.sock` and takes precedence. Without either endpoint the standalone utilities require a working host Bubblewrap installation with unprivileged user namespaces. They never run a local decoder without isolation. Utility failures, unsupported codecs, invalid measurements and exhausted limits cause refusal. Custody and projection enforce per-file, dimension, duration, page-count, process and aggregate size limits. Legacy PHP media remain available through their existing paths.

A late conversion failure on a figure marked optional leaves a placement omission. Reading and reuse preserve the remaining authorized material. Required figures and source validation stay strict.
