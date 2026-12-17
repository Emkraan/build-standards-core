### The Plans Follow up session picker (the app half of the runtime sessions verb)

The Follow up button on a Plans project card starts one runtime session for the tracker. When the runtime also declared the optional `sessions` verb (the runtime sessions verb section), the button opens a small modal that chooses where the brief goes, and the brief itself is still built on the server.

- **Null state.** The app reads `runtime.sessions` from `GET /api/tackle` (`lib/runtimeCaps.ts`, a malformed answer, no runtime or no flag is off). Off, the button posts at once exactly as before and `components/PlanFollowUp.tsx` is never mounted. No search box, no empty list, no extra request.
- **On state.** The modal offers a Segmented choice, New session or Existing session. Existing lists the chats from `GET /api/runtime/sessions?q=` (a debounced search by title, a radio list of title, source and age). Send stays disabled with the reason until one is picked, and a pick that drops out of a new search is cleared. The picked id goes as `session_id` on `POST /api/plans/follow-up`. A chat that closed meanwhile answers 400 and the modal shows the reason in place, nothing is sent.
- **Parts.** Only kit parts: Modal, ModalSection, Segmented, Input, Field, Textarea, Button, Pill. Styles use tokens and the list stacks at 640 px.
- **Not changed.** The brief, the live session reuse, the Open session link and the server routes.
