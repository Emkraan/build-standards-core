ops center: a record of every chat approval answered from the Action Center

- Added: with chat approvals on, each answer sent from the Action Center adds one line to a private history in the plugin folder (mode 0600, newest 500 kept): when, what was asked, what was chosen, which chat, how it ended and where it came from (this computer or another device). The panel shows the last 24 hours in a collapsed "Answered here" row, and `GET /api/chat-approvals` carries them as `recent` and `record_problem`.
- Added: the route request carries the peer address, so a write route can say where a call came from. The origin is read from the connection, never from a header.
- A password, secret or code prompt, a request that is no longer waiting and a request that changed after it was shown are stored with no text. A line that cannot be written never undoes the answer, and a record that cannot be read is a problem on the page, never an empty history.
- It is a history only, not evidence: an answer given in a chat is not in it. The work feed does not read it, and with chat approvals off nothing is created.
- Adoption risk: low. A consumer that does not turn chat approvals on sees no change. One that does sees one new row and one new file.
