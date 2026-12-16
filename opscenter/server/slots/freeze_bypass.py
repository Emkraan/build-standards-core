"""freeze_bypass: the owner's freeze bypass routes. The provider is the opt in: with none there is no route (DESIGN.md 12.53)."""

from . import Slot

SLOT = Slot(
    name="freeze_bypass",
    module="freeze_bypass_routes",
    provider="OPSCENTER_FREEZE_BYPASS_PROVIDER",
    any_env=("OPSCENTER_FREEZE_BYPASS_PROVIDER",),
)
