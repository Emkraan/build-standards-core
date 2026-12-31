ops center: the restart card says when restart is not set up

- Fixed: with no restart script configured, the Hermes engine card read "running" and offered restart buttons that could only answer 501. It now reads "restart not set up", says where the setup is described and shows no buttons. A script that cannot be read shows its error the same way.
- Adoption risk: low. A host with a working restart script sees no change.
