"""drafts: the drafts slot. The provider is the opt in; there is no send and no delete route (DESIGN.md 12.100)."""

from . import Slot

SLOT = Slot(
    name="drafts",
    module="drafts",
    provider="OPSCENTER_DRAFTS_PROVIDER",
    any_env=("OPSCENTER_DRAFTS_PROVIDER",),
)
