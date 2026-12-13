"""phone_pairing: the phone pairing and alerts slot. The provider is the opt in; pair is loopback only (DESIGN.md 12.77)."""

from . import Slot

SLOT = Slot(
    name="phone_pairing",
    module="phone_pairing",
    provider="OPSCENTER_PHONE_PROVIDER",
    any_env=("OPSCENTER_PHONE_PROVIDER",),
)
