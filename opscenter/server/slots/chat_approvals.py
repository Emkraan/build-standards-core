"""chat_approvals: what a chat waits on a person for, answered from the ops center. The flag is the opt in: off, there is no route and no file."""

from . import Slot

SLOT = Slot(
    name="chat_approvals",
    module="chat_approvals",
    flag="OPSCENTER_CHAT_APPROVALS",
    provider="OPSCENTER_APPROVALS_PROVIDER",
)
