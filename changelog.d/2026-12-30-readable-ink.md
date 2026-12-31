opscenter: small text reads on its own tint and every control has a name

- Changed: priority chips and link tile initials mix their hue toward the text colour, so they keep a 4.5 to 1 contrast on their own tint in both themes.
- Changed: small accent text uses the accent text step, not the fill step. Finished sprint cards fade less.
- Changed: a link inside a sentence is underlined, so it is told apart by more than its colour.
- Changed: action columns carry a hidden header name and no longer offer a sort.
- Changed: on a person card the name is the button. The whole card still opens on click, and nested controls are no longer inside another button.
- Added: `tests/readableText.test.mjs` pins these rules, because the browser accessibility run only sees pages without rows.
- Adoption risk: low. Colours shift slightly. A consumer that styles `.pp-person-name` as a span should check its own rule.
