phone access: the edge certificate is one a phone accepts, and one client cannot hold the listener

- Fixed: `tls` signs with SHA-256. Some openssl builds sign a request with SHA-1 by default, and a phone refuses that certificate even with the authority trusted. A SHA-1 certificate, or one with no authority key identifier, is replaced on the next `tls` run and the authority is kept, so nothing is reinstalled on the phone.
- Fixed: each TLS handshake runs in its connection's own thread with a 10 second limit. A client that connected and said nothing blocked every other client.
- Added: a failed handshake is one log line with the client address and the reason, and https sent to the trust port is one line instead of a traceback.
- Changed: the iPhone steps on the trust page name each tap: download, install the profile, turn on full trust.
- Adoption risk: low. Run `tls` again with the same names, then restart the edge.
