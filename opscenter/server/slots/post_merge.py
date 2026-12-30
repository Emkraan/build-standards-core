"""post_merge: checks that can only run after a pull request merged. The provider is the opt in: with none there is no route and no store file."""

from . import Slot

SLOT = Slot(
    name="post_merge",
    module="post_merge_checks",
    provider="OPSCENTER_POST_MERGE_PROVIDER",
    any_env=("OPSCENTER_POST_MERGE_PROVIDER",),
)
