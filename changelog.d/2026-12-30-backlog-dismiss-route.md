backlog: Dismiss on a backlog hint reaches the server

- Fixed: the Dismiss button on an engineering backlog hint called `POST /api/eng-backlog/dismiss`, which had no route, so every press failed. The route now calls the existing `eng_curate.dismiss`.
- Changed: a dismiss with a blank or unknown entry, or a blank hint, answers 404 and writes nothing.
- Adoption risk: none. No setting changes.
