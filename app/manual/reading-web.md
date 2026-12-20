# Explore, compare and reuse

Use **English** or **Français** in the header to change the interface
language. The theme control selects light or dark mode. Tab moves between
controls, Enter submits a focused form, and Enter or Space opens a
collapsed section. A private instance may require a session and may deny
individual operations.

## Follow related articles

Open **Related records** at `/explore/`. Search by title, passage, or
exact ID, or set a starting ID directly. Filter by relationship type
(for example, `has_part`), direction, depth, and maximum articles. The
arrows follow the stored direction. Open an article from the results,
then choose **Explore from this article** to follow it with the same
filters. **Back to** returns to the preceding traversal. **Back to the
wiki** returns to the originating wiki page when its address is available.

## Select an edition and compare revisions

Open **Version selection** at `/reader/versions`. Select a listed
edition to see its articles or retained revisions. The list includes
the current catalogue and days with recorded publication or correction events.
Dated editions, when listed, open retained article revisions under
today’s access rights.

Use an article’s **History** action or open
`/reader/history/{id}`. Filter by an inclusive date range, open a
revision, or select two revisions and choose **Compare**. A date filter
excludes undated entries. The comparison identifies partial coverage.
**Inspect impact** shows visible changes in composed pages and current
dependants for a revision.

## Check a source

Open **Citation details** in an article, then **View source edition**.
The edition page shows the original publication link where available,
attribution, allowed uses, and references in visible articles.
**Check this use** checks reading, reference, quotation, or export.
**View citation** shows the locator and any extract supplied under the
current access rules. Keep the displayed attribution with reused material.

## Download and verify an export

Under **Export**, select the complete authorized edition or choose up to
16 distinct articles. To export a passage, select a matching passage
from search or select one article and enter the passage key or
slash-delimited path. The wiki may supply the article or
passage when opening the export screen. Choose a JSON schema and prepare
the download. Review the scoped contents, attribution and recorded
omissions. Download the data and receipt together, or save the small
receipt separately for a later notice check.

Under **Reuse notices**, open the saved receipt or data file and check
its notices. When the selection changes, compare it with a fresh export
before reuse. If a selection becomes unavailable, stop reusing it and
review the retained copy.

For offline verification, use **Verify the package offline** or run the
following from the application directory, using the downloaded filename.
The existing verifier reconstructs the package inventory. See
[Reader and reuse](reader.md) for passing an independently retained
digest as `expectedDigest`.

```sh
python3 -B -c 'import json,sys; print(json.dumps({"package": json.load(sys.stdin)["package"]}))' < export.json | python3 -B bin/v1_reader.py --verify
```
