"""session_store: the agent runtime's session database. The provider is the opt in: with none there is no route and no page."""

from . import Slot

SLOT = Slot(
    name="session_store",
    module="session_store",
    provider="OPSCENTER_SESSION_STORE_PROVIDER",
    any_env=("OPSCENTER_SESSION_STORE_PROVIDER",),
)
