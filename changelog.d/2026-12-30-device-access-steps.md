phone access: the Device access steps match a host with no LAN login and the app's own menus

- Changed: with no LAN login the first card is titled Trust the certificate and holds only the certificate steps. It no longer says to sign in as the LAN user, to tick Trust this device, or offers Open https address, and the empty Trusted devices card is hidden. A host with a LAN login, or where the login is unknown, is unchanged.
- Changed: the scan steps name the app's real menus, for the connection code and for the alerts code, and the alerts step uses the provider's `name`.
- Changed: the connection line no longer claims which sessions the app lists, and the connection test says it ran from this Mac.
- Changed: with no LAN login the cards are numbered Step 1 to 3 in the order to do them, the alerts card sits above Status, and the certificate steps name every tap on an iPhone, including installing the profile.
- Fixed: a device whose pairing time is only a day shows the day, not hours counted from midnight.
- Added: unit tests for the card with no LAN login.
- Adoption risk: low. Text and visibility only. A provider that sets `name` should give the app's own name, since it now completes the alerts setting's title.
