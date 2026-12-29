# Wiki visitor guide

The catalogue path shows filing. The separate parent line shows broader subjects with evidence. A pending subject opens its incoming references without commissioning a new text. Use **Edition and citations** to check where a document came from and return to the passages using it. A technical deposit and a journal publication have different addresses. See [reviewing references](references.md).

Open `/en/wiki/` for English or `/fr/wiki/` for French. The **OmniScenda**
wordmark returns to search. Enter a subject or keyword, or submit an empty
search to return home. **Explore the catalogue** links directly to selected
articles from the current reader edition and shows their subject types when
available. The selection favors different types among the available candidates,
with up to three entries including the project when it is readable. The project
appears in its own panel with links to the article, technical record and history.
**Explore the catalogue** appears only when there are suggestions besides the
project. Search and knowledge requests are available on every wiki home page.

The profile icon opens **Member area**. Select **Knowledge requests**,
**Contributions** or **Notifications**. The personal view checks your
session and asks you to sign in if necessary. The icon is always visible.
**Make a request** on the home page opens the same private requests view.

## Read and navigate

- Open a result to read its article. A result pointing to a passage opens
  at that passage. The type, excerpt, and path help distinguish subjects
  that share a title. In French the chooser is labeled **Homonymie**.
  Bookmarked chooser addresses continue to work for long or accented titles
  while the chooser is available.
  A generated calendar year opens a timeline of documented dates.
- Open **Technical record** to see available structured facts and source
  details for the same article. The location links lead back to the article
  and to the wiki home. **Back to search** retains the submitted query.
- A technical record can show the status **To complete**, in French **À compléter**, with its reason. The link lists every subject in this state. The text stays readable and sourced as it is.
- **Related subjects** links to available articles in the same edition. A subject can be related without being part of the current article. Open the source details from an available citation. A separate external link identifies the publisher's site when a usable address is available.
- **Open the full subarticle** opens an included article on its own.
  **Back to the parent article** returns to the inclusion in the named
  parent. When an article is included in several pages, choose one of the
  listed parents.
- Use **History** to see recorded dates next to the available revisions. Bold text identifies the displayed revision. Follow a link to read a different revision. The current label identifies the latest version.
  **Export** appears when the full page is available for reuse. The
  section menu lists available extracts.

## Change language or theme

Open the language code in the header to see the available languages. Choose
the other language to stay on the corresponding article and view, with the
same submitted query. With JavaScript enabled, the active fragment is carried
to the new address. An anchor only scrolls to content present in that edition.
Changing the language of search results restarts pagination. Article text
may use its available source language, indicated alongside the text.
A regional link such as `?lang=fr-ca` keeps the selected article text
when opening the composed and technical views.

The default theme is dark. Toggle **Light theme** with the sun or moon
control. Use Tab to reach it and Space to switch. With JavaScript enabled,
the setting is saved in this browser when storage is available. If saving
fails, a notice explains that the change applies to the current page.
Press Enter or Space to open a header menu. With JavaScript enabled, Escape
closes the menu and returns focus to its summary.

## Verify a local integration

Run `python3 -B app/tests/v1-wiki.py` from the repository root with PHP and
mbstring available. The test uses in-memory visitor projections and needs
no running service.

In the integrated reader, open both language homes with populated, project-only
and empty catalogues. Check the separation between the catalogue and project
panel in both themes at narrow and wide widths. Tab to a suggested article and
follow its link. With the project alone, check that its links, search and
requests are available and the catalogue section is absent. After withdrawing
an example, reload and check that its link is gone. Check a shared title, a search
passage, a technical record, and a subarticle included in more than one place. Change the
language while viewing a technical record with a query and a section fragment.
Open Preferences with the keyboard on a narrow phone viewport and on a wide
screen. Reload after selecting Light. Follow the requests link in the member menu and
verify the destination independently of the wiki.

## Search examples

Enter a name or phrase for ordinary lookup. When **Search examples** appears below the search field, open it and choose a comparison. The guide selects from 34 candidates per language using the current readable edition. Every link has a match and at least four in five have multiple matches. If the catalogue is too sparse, enter a comparison directly. Changing the value, unit, date or edition can change the results.

| Subject | Try in English | Try in French |
| --- | --- | --- |
| Monument | `monument > 300 m` | `monument hauteur d’origine < 100 m` |
| Building | `building height > 200 m` | `bâtiment hauteur ≤ 50 m` |
| Tower | `tower height ≥ 0.5 km` | `tour hauteur < 120 m` |
| Mountain | `mountains over 4 000 m` | `montagne altitude ≥ 2 500 m` |
| Watercourse | `rivers over 1 000 km` | `fleuves de plus de 1 000 km` |
| Bridge | `bridge length ≥ 2 km` | `pont hauteur > 100 m` |
| Tunnel | `tunnel length < 800 m` | `tunnel longueur ≥ 1,5 km` |
| Lake | `lake depth > 100 m` | `lac profondeur ≤ 25 m` |
| Planet | `planet volumetric mean radius > 6 000 km` | `planètes rayon moyen volumétrique ≤ 6 371,000 km` |

For `bridge > 10 000 cm` or `pont > 100 000 mm`, choose length or height. Each choice keeps the operator, exact threshold and any cutoff date. Lake depth means maximum depth. In French, `fleuve` and `rivière` select those specific classifications. Use `cours d’eau` for the wider group. A subject containing a bridge does not become a bridge.

For planets, enter the full property name `volumetric mean radius` or `rayon moyen volumétrique`. The comparison requires a direct, explicitly labelled fact about a planet with a visible citation. It excludes diameters, other radius definitions, dwarf planets and moons.

Use `>`, `<`, `>=`, `<=`, `≥` or `≤`. Use spaces to group thousands. A comma or a point marks a decimal. Enter non-negative thresholds in `km`, `m`, `cm` or `mm`. Full names work in English (including US spellings) and French, for example `building height > 20 000 centimeters` and `bâtiment hauteur > 200 000 millimètres`. The two thresholds are exactly 200 m. Use an inclusive operator to include equality.

Add a cutoff such as `@ 2000-01-01` to require recorded dates no later than that day. A year or month counts at its recorded precision. This is a filter on evidence in the present edition. It does not reconstruct an older catalogue.

Check the measurement and follow its source where available. If no eligible measurement meets the threshold, try a different value. If none are available, try a broader subject or remove the cutoff. Conflicting evidence, including a disputed range, can prevent a measurement from qualifying. A new source edition may require a fresh search.

A result can show the precision of its date, an approximate or attributed value, or that the antenna is included. Open the knowledge itself for the other details, such as the water level of a depth or the points between which a height is measured. The search uses the direct measurement and its recorded effective date.

## Height and languages

Try `monument > 300 m`. This filter distinguishes current and original height. An invalid constraint stays in the search box for correction. A competing disputed measurement excludes a monument from the comparison. Refresh the article or restart the search after an edition conflict (HTTP 409). Older revisions can lack language information. History and source details indicate the available text languages. Check the permitted uses on the source edition before reusing a citation.
