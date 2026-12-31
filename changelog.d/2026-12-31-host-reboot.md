ops center: an optional card that reboots the host

- Added: a second card on the runtime page reboots the whole host. It shows only when the restart script exposes `reboot(note, who)` and `reboot_info()`. The confirm lists what stops and needs typed text, which the server checks again.
- A reason in `blocked` hides the button and refuses the request with a 409.
- Adoption risk: low. A host whose script does not offer it sees no change.
