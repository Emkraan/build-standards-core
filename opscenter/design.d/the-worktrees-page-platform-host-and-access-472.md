### The Worktrees page (Platform, Host and access)

The page for the worktree cleanup slot of 12.116. It is an item of Host and access, `/platform/host/worktrees`, and it exists only while `GET /api/worktrees` answers: a 404 means the slot is off, the item is absent and a deep link lands on the Overview (the same wait as Live automation until the first answer). No route is added, so `routes.lock.json` is unchanged.

- **What it shows.** The last scan grouped as the server sorted it: merged and safe, has work, idle. The kept rows are only counted. Each row names its branch, its pull request, its size and the server's reasons. The client holds no rule about what is safe.
- **How a removal goes.** Remove sends the dry run first and shows what would be lost, in plain words. The confirm is typed (the sorted folder names the server asks for), and the real call repeats the server's approval and the counts. A refusal keeps the dialog open with the server's words. The page says Removed only after every row of the answer says ok, which is the server's read back of git and the disk, never the exit code.
- **Limits it keeps.** One row with work in it per request (the server says the same). A row the dry run marks not removable is shown as kept by the server and nothing is sent. Merged rows may go together with the Remove N merged button.
- **State.** `lib/worktreesSlot.ts` holds the decisions free of React, `lib/worktreesData.ts` the store and the three writes, `components/Worktrees.tsx` the page. `tests/worktreesSlot.test.mjs` pins them.
