"""now_feed: the Live tab feed slot. The provider is the opt in and the route is read only (DESIGN section 5)."""

from . import Slot

SLOT = Slot(
    name="now_feed",
    module="now_feed",
    provider="OPSCENTER_NOW_PROVIDER",
    any_env=("OPSCENTER_NOW_PROVIDER",),
)
