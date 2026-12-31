"""agent_update: the agent runtime update card, with a guarded Update button. The flag is the opt in: off, there is no route and no file."""

from . import Slot

SLOT = Slot(
    name="agent_update",
    module="agent_update",
    flag="OPSCENTER_AGENT_UPDATE",
)
