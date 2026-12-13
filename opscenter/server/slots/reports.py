"""reports: the reports slot (see slots/__init__.py)."""

from . import Slot

SLOT = Slot(
    name="reports",
    module="reports.http_routes",
    flag="OPSCENTER_REPORTS",
    provider="OPSCENTER_REPORTS_PROVIDER",
)
