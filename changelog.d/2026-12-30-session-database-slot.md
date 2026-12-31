opscenter: an optional page shows the agent runtime's session database and compacts it

- Added: `server/modules/session_store.py` and its slot `server/slots/session_store.py`. A consumer that sets `OPSCENTER_SESSION_STORE_PROVIDER` gets `GET /api/session-store`, `POST /api/session-store/compact` and a Session database item under Host and access with the size, the trend, the free disk, what is using the file and a Compact now button.
- Added: tests for both states, in `server/modules/session_store_test.py`, `server/optional_test.py` and `app/tests/sessionStoreSlot.test.mjs`. With no provider no route is registered, nothing is imported and the page is hidden.
- Added: a design section on the session database.
- Adoption risk: none until a consumer sets the provider. A compaction stops the agent runtime until it ends, so the provider must start the runtime again in every case.
