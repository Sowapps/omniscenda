# Wiki visitor guide

Open `/en/wiki/` for English or `/fr/wiki/` for French. The home page offers
a search field and up to three examples from the current readable edition.
Use a title or a keyword. An empty search returns the home page. To ask for
missing knowledge, follow **Requests** in the header and sign in with your
personal key.

## Read and navigate

- Open a result to read its article. A result pointing to a passage opens
  at that passage. The type, excerpt, and path help distinguish subjects
  that share a title. In French the chooser is labeled **Homonymie**.
  A generated calendar year opens a timeline of documented dates.
- Open **Technical record** to see available structured facts and source
  details for the same article. The location links lead back to the article
  and to the wiki home. **Back to search** retains the submitted query.
- **Open the full subarticle** opens an included article on its own.
  **Back to the parent article** returns to the inclusion in the named
  parent. When an article is included in several pages, choose one of the
  listed parents.
- Use **History** to see recorded dates next to the available revisions.
  **Export** appears when the full page is available for reuse. The
  section menu lists available extracts.

## Change language or theme

Open **Preferences** to see the current interface language and theme. Choose
the other language to stay on the corresponding article and view, with the
same submitted query. With JavaScript enabled, the active fragment is carried
to the new address. An anchor only scrolls to content present in that edition.
Changing the language of search results restarts pagination. Article text
may use its available source language, indicated alongside the text.
A regional link such as `?lang=fr-ca` keeps the selected article text
when opening the composed and technical views.

The default theme is **Dark**. Choose **Light** or **Dark** to apply it
immediately. The selection is saved in this browser when storage is available.
When saving is denied, the panel indicates that the change applies to the
current page. On the keyboard, open the panel with Enter or Space, move
between controls with Tab, and use arrow keys to change the theme. With
JavaScript enabled, Escape closes the panel and returns focus to its summary.

## Verify a local integration

Run `python3 -B app/tests/v1-wiki.py` from the repository root with PHP and
mbstring available. The test uses in-memory visitor projections and needs
no running service.

In the integrated reader, open both language homes with an accessible example
and follow its link. Check a shared title, a search passage, a technical
record, and a subarticle that is included in more than one place. Change the
language while viewing a technical record with a query and a section fragment.
Open Preferences with the keyboard on a narrow phone viewport and on a wide
screen. Reload after selecting Light. Follow the knowledge requests link and
verify the destination independently of the wiki.
