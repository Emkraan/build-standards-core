docs: the documentation audit reads the changelog page the registry names

- Fixed: `opscenter/engine/doc_audit.py` holds a release to the page in the registry field `changelog_page` when that page sits under the home. Before, it read the first page with changelog in its title. A home that also holds the changelogs of other things could then report a listed release as missing, or hide a release that was missing.
- Added: a test with two changelog pages under one home, in both directions.
- Adoption risk: low. A thing with no `changelog_page` is read as before. A thing that names one can gain or lose a gap on the next run, because the right page is now read.
