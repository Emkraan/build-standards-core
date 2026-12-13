"""disk_cleanup: the disk cleanup slot. Either setting is the opt in: a clean is dry run first, typed confirm, loopback only (DESIGN.md 12.115)."""

from . import Slot

SLOT = Slot(
    name="disk_cleanup",
    module="disk_cleanup",
    provider="OPSCENTER_DISK_PROVIDER",
    any_env=("OPSCENTER_DISK_CONFIG", "OPSCENTER_DISK_PROVIDER"),
)
