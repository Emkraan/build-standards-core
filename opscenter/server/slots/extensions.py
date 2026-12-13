"""extensions: the extension manifest slot. Both routes are read only; the data only form is a JSON file, no code (see slots/__init__.py)."""

from . import Slot

SLOT = Slot(
    name="extensions",
    module="extensions",
    provider="OPSCENTER_EXTENSIONS_PROVIDER",
    file_env="OPSCENTER_EXTENSIONS_FILE",
    file_provider="FileProvider",
    any_env=("OPSCENTER_EXTENSIONS_PROVIDER", "OPSCENTER_EXTENSIONS_FILE"),
)
