"""docs_drift: the docs drift slot. The provider is the opt in: with none there is no route and no tab (see slots/__init__.py)."""

from . import Slot

SLOT = Slot(
    name="docs_drift",
    module="docs_drift",
    provider="OPSCENTER_DOCS_DRIFT_PROVIDER",
    any_env=("OPSCENTER_DOCS_DRIFT_PROVIDER",),
)
