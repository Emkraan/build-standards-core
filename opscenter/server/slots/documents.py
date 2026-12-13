"""documents: the local documents slot. The roots are the opt in: with none there is no route and a path is never a link (DESIGN.md 12.106)."""

from . import Slot

SLOT = Slot(
    name="documents",
    module="documents",
    any_env=("OPSCENTER_DOCUMENT_ROOTS",),
)
