# Reviewed composition in the reader and exports

The current catalogue can supply a reviewed article document at its existing page ID and subject. The wiki, page API and search resolve that document against the current authorized knowledge projection. Canonical and legacy paths still use the article address registry. The technical view, citations and article revision history continue to use the knowledge projection. History evaluates the effects of earlier authorized knowledge revisions in the current layout.

## Live catalogue input

The publication adapter adds `_composition` to an admitted `state.catalog` row for the current request. The attachment supplies `document` and `omissions` from `reviewed_composition`. Its `media` map contains one entry per eligible figure key.

| Field | Value |
| --- | --- |
| `mime` | `image/png`, `image/jpeg`, `application/pdf`, `audio/wav`, `audio/mpeg` or `video/mp4` |
| `sha256`, `size`, `bytes` | Lowercase SHA-256, positive byte count and canonical base64 for the exact authorized output |
| `dimensions` | Positive integer `width` and `height` for images, `pages` for PDF, `duration_ms` for audio, or `width`, `height` and `duration_ms` for MP4 |
| `credit`, `license` | Localized plain text credit keyed by `fr` or `en`, and the reviewed license as plain text |
| `export` | Boolean permission for package inclusion, covering download and redistribution |

The adapter checks current authorizations, rendition pins, relations, fragment bounds and transform rights. For a fragment it supplies the selected file and that file's own metadata. PHP checks the encoded bytes against the digest, size and MIME. It uses PHP Fileinfo and checks image dimensions against the decoded image header.

## Read and reuse

Each figure URL binds a page revision, figure placement and selected output. An inclusion uses the figure placement of its source document. The media route reopens the current read projection and accepts `GET`, `HEAD` and single byte ranges over the selected file. Images render inline, audio and video use player controls, and PDFs open through a labeled link.

A figure is required unless its reviewed node declares `required: false`. Unavailable optional figures disappear from the read view. A visible optional figure with reuse denied produces a generic omission in an export. An unavailable required dependency makes the affected page unavailable for that use. The existing independently cleared knowledge extracts remain available under their existing rules.

Page, edition and node packages include only cleared figure bytes. Portable schemas 2 and 3 record checksums in their media inventories and carry the reviewed license alongside the credit. Private compositions are evaluated for each request and kept out of the edition cache. The public bundle can cache an authorized page and its placement metadata. The next request must match the local state, rights window and installed bundle and supply the matching file from that bundle. Illustration bytes never enter the cache. Archived attachments supply no current media authorization.
