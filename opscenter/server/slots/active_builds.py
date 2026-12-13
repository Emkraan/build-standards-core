"""active_builds: the active builds slot. The provider is the opt in and the route is read only (see slots/__init__.py)."""

from . import Slot

SLOT = Slot(
    name="active_builds",
    module="active_builds",
    provider="OPSCENTER_BUILDS_PROVIDER",
    any_env=("OPSCENTER_BUILDS_PROVIDER",),
)
