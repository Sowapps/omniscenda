# Write and review interface text

Use the [shared terminology guide](terminology.md) when writing controls, help, accessible names, errors, empty states and notifications. Use the [wiki guide](wiki.md) to check what the screen can do.

## Prepare the text

1. **Start from the screen and state.** Identify who sees the text, what just happened and what they can do next. Label a control with the action it performs. For help, give an input the screen accepts. For an empty state, distinguish a new catalogue, a valid search with no match and a service failure. For a notification, verify the event and the scope of its effect. Use concise headings and put recovery instructions beside the affected control where possible.
2. **Review complete messages in French and English.** Insert realistic values for every variable. Check a long subject name, zero, one and several results where applicable, and unavailable optional values. Check plural agreement, word order and punctuation after insertion. Verify that submitted queries, links and identifiers keep their meaning. Keep restricted names and paths out of denial messages.
3. **Check units and values.** Use the formatter appropriate to the language and context. Keep the property, operator, value, unit and precision intact. Check decimal and thousands separators, spacing and labels. For a search example, submit the displayed expression. Compare the resulting threshold and property with the help text.
4. **Check accessible names and recovery.** Give icon controls a meaningful name in both languages. Ensure visible labels agree with accessible names and the focused field is associated with its instructions or error. Check that language changes in content remain identifiable to assistive technology. Use Tab, Enter or Space and, where supported, Escape. Check focus after closing a menu and after following a recovery action.

## Review the screens

Open the affected pages at desktop and phone widths in both languages and both themes. Exercise the normal state, a long label, an empty state and the applicable error or notification. Check wrapping, legibility, focus visibility and whether the reader can reach the action without horizontal scrolling. Try the narrow search field with its compact hint and verify that it retains a descriptive accessible name. Record the screen, language, width, state and observed outcome, including any unverified state.

## Worked checks

- **Invalid comparison.** Try an invalid comparison in French and English. The HTML error has a short heading and a separate explanation. The search field retains the expression for correction. Verify that you can correct and resubmit it by keyboard in the requested language. Reject “No results” for this state. Check a valid comparison with no match separately.
- **Threshold and ambiguity.** Compare `bridge length > 2.5 km` and `pont longueur > 2,5 km`. Both ask for lengths strictly above 2,500 m. Reject a translation that changes length to height or `>` to `≥`. For `pont > 2,5 km`, check that both length and height choices keep the exact threshold and operator.
- **Theme notification.** If the browser cannot save the theme setting, check that the notice communicates the current-page effect. Reject wording that says the preference was saved. Reach the control by keyboard and verify its name and visible focus at both widths. See [language and theme](wiki.md#change-language-or-theme).
