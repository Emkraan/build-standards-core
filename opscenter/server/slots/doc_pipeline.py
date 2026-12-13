"""doc_pipeline: the document pipeline slot. The provider is the opt in: with none there is no route and no Knowledge tab (DESIGN.md 12.97)."""

from . import Slot

SLOT = Slot(
    name="doc_pipeline",
    module="doc_pipeline",
    provider="OPSCENTER_DOCS_PIPELINE_PROVIDER",
    any_env=("OPSCENTER_DOCS_PIPELINE_PROVIDER",),
)
