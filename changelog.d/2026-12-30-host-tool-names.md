ops center: pages name the tools the consumer has and offer only what works

- Added: the build time variables `VITE_TRACKER_NAME`, `VITE_CHANGES_NAME` and `VITE_DOCS_NAME` (defaults Tracker, Change desk and Docs) name the tracker, the change desk and the documentation home in every visible text. A guard test fails on a new hardcoded name.
- Changed: the hint for a lapsed tracker token shows only when `VITE_TRACKER_CONNECTOR` names the connector to test.
- Changed: the data file form of the tracker answers `read_only: true`. Sprint, Needs me and Backlog then say the list is read only and draw no control that cannot work, and a change whose key the decision route refuses has no Approve or Decline.
- Fixed: the board link shows only when the sprint carries a real `board_url`, which the reference tracker now builds from `browse_url`. The Sprint scope reads Team, and the secrets card hides when no secrets check is configured.
- Fixed: ticket and documentation page links went to a placeholder host. They now come from the build time variables `VITE_TRACKER_URL` and `VITE_DOCS_URL`, and show as plain text without them.
- Fixed: seven pages wrote clock times in UTC with a trailing Z. They now use the shared formatter, and a guard test fails on a new one. The Reviews banner no longer ends in empty brackets.
- Added: `VITE_APP_VERSION` sets the version in the rail badge and build card, which otherwise shows the app package version.
- Adoption risk: medium. A consumer that sets no variable sees the neutral names. To keep its own names, links and token hint, it sets the name, address and connector variables before it builds. A sprint source that sends only `board_id` no longer shows the placeholder board link.
