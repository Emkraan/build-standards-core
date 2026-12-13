"""worktree_cleanup: the worktree cleanup slot. Either setting is the opt in: a removal is dry run first, typed confirm, loopback only (DESIGN.md 12.116)."""

from . import Slot

SLOT = Slot(
    name="worktree_cleanup",
    module="worktree_cleanup",
    provider="OPSCENTER_WORKTREE_PROVIDER",
    any_env=("OPSCENTER_WORKTREE_CONFIG", "OPSCENTER_WORKTREE_PROVIDER"),
)
