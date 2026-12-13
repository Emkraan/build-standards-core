"""log_intake: the log intake slot (see slots/__init__.py)."""

from . import Slot

SLOT = Slot(
    name="log_intake",
    module="log_intake.http_routes",
    flag="OPSCENTER_LOG_INTAKE",
    provider="OPSCENTER_LOG_INTAKE_PROVIDER",
)
