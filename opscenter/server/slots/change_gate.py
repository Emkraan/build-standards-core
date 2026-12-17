"""change_gate: the change gate owner switch and waiver slot. The provider is the opt in: with none there is no route and nothing is written."""

from . import Slot

SLOT = Slot(
    name="change_gate",
    module="change_gate",
    provider="OPSCENTER_CHANGE_GATE_PROVIDER",
    any_env=("OPSCENTER_CHANGE_GATE_PROVIDER",),
)
