"""
optional.py
Purpose: Registers the optional modules (log intake, reports) with the route registry, and only the ones a consumer turned on. With
         neither setting present nothing is imported, no route or background task is added and no file is created.
Date:    2026-11-07

Settings: OPSCENTER_LOG_INTAKE   any non empty value other than 0, false or off turns the log intake routes on
          OPSCENTER_DOCS_DRIFT_PROVIDER   a provider (path/to/file.py:ClassName) is the opt in for the docs drift feed (docs_drift.py)
          OPSCENTER_BUILDS_PROVIDER       the same for the active builds feed (active_builds.py), read only
          OPSCENTER_EXTENSIONS_PROVIDER   the same for the extension manifest (extensions.py): pages a consumer adds to the rail, read only
          OPSCENTER_EXTENSIONS_FILE       the data-only form: a JSON file of pages and rows instead of a provider class
          OPSCENTER_DOCS_PIPELINE_PROVIDER the same for the document pipeline (doc_pipeline.py): queue, draft, preview, suggest, decide, restore, guarded publish
          OPSCENTER_DRAFTS_PROVIDER       the same for drafts (drafts.py): list, archive, restore, reply drafts that are never sent
          OPSCENTER_PHONE_PROVIDER        the same for phone pairing and alerts (phone_pairing.py): pair, devices, test, remove, the app connection group (connection, connect, connect_test), and pair_status, pair_cancel
          OPSCENTER_WORKTREE_CONFIG       the data-only form of the worktree cleanup slot (worktree_cleanup.py): a JSON file of repos, protected paths and branches, limits
          OPSCENTER_WORKTREE_PROVIDER     the same as a provider (config() and an optional authorize)
          OPSCENTER_DISK_CONFIG           the data-only form of the disk cleanup slot (disk_cleanup.py): a JSON file of categories, roots and thresholds
          OPSCENTER_DISK_PROVIDER         the same as a provider (config() and an optional authorize)
          OPSCENTER_DOCUMENT_ROOTS        folders local documents may be served from (documents.py): a row or plan entry can link to a file in them
          OPSCENTER_REPORTS      the same for the reports routes
Providers: OPSCENTER_LOG_INTAKE_PROVIDER and OPSCENTER_REPORTS_PROVIDER (`path/to/file.py:ClassName`), see each module's http_routes.py.
API:      enabled(name) -> bool     register(registry) -> [names of the modules registered]
"""

import os
import sys
from pathlib import Path

MODULES = Path(__file__).resolve().parent / "modules"
OFF = ("", "0", "false", "off", "no")


def enabled(name):
    return os.environ.get(name, "").strip().lower() not in OFF


def register(r):
    on = []
    if (
        enabled("OPSCENTER_LOG_INTAKE")
        or enabled("OPSCENTER_REPORTS")
        or os.environ.get("OPSCENTER_DOCS_DRIFT_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_BUILDS_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_EXTENSIONS_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_PHONE_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_EXTENSIONS_FILE", "").strip()
        or os.environ.get("OPSCENTER_DOCS_PIPELINE_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_DRAFTS_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_WORKTREE_CONFIG", "").strip()
        or os.environ.get("OPSCENTER_WORKTREE_PROVIDER", "").strip()
        or os.environ.get("OPSCENTER_DISK_CONFIG", "").strip()
        or os.environ.get("OPSCENTER_DISK_PROVIDER", "").strip()
    ):
        if str(MODULES) not in sys.path:
            sys.path.insert(0, str(MODULES))
        import optional_provider as op
    if enabled("OPSCENTER_LOG_INTAKE"):
        from log_intake import http_routes

        http_routes.register(r, op.load("OPSCENTER_LOG_INTAKE_PROVIDER"))
        on.append("log_intake")
    if enabled("OPSCENTER_REPORTS"):
        from reports import http_routes

        http_routes.register(r, op.load("OPSCENTER_REPORTS_PROVIDER"))
        on.append("reports")
    if os.environ.get("OPSCENTER_DOCS_DRIFT_PROVIDER", "").strip():
        # The provider is the opt in: with none there is no route and no tab (a null slot hides the page).
        import docs_drift

        docs_drift.register(r, op.load("OPSCENTER_DOCS_DRIFT_PROVIDER"))
        on.append("docs_drift")
    if os.environ.get("OPSCENTER_BUILDS_PROVIDER", "").strip():
        # The provider is the opt in and the route is read only: with none there is no route and the panel is hidden.
        import active_builds

        active_builds.register(r, op.load("OPSCENTER_BUILDS_PROVIDER"))
        on.append("active_builds")
    if os.environ.get("OPSCENTER_EXTENSIONS_PROVIDER", "").strip():
        # The provider is the opt in and both routes are read only: with none there is no route and the rail shows nothing extra.
        import extensions

        extensions.register(r, op.load("OPSCENTER_EXTENSIONS_PROVIDER"))
        on.append("extensions")
    if (
        os.environ.get("OPSCENTER_EXTENSIONS_FILE", "").strip()
        and not os.environ.get("OPSCENTER_EXTENSIONS_PROVIDER", "").strip()
    ):
        # The data-only form of the same slot: a JSON file, no code (extensions.FileProvider).
        import extensions

        extensions.register(
            r, extensions.FileProvider(os.environ["OPSCENTER_EXTENSIONS_FILE"].strip())
        )
        on.append("extensions")
    if os.environ.get("OPSCENTER_DOCUMENT_ROOTS", "").strip():
        # The roots are the opt in: with none there is no route and a document path is never turned into a link (DESIGN.md 12.106).
        if str(MODULES) not in sys.path:
            sys.path.insert(0, str(MODULES))
        import documents

        documents.register(r)
        on.append("documents")
    if os.environ.get("OPSCENTER_DOCS_PIPELINE_PROVIDER", "").strip():
        # The provider is the opt in: with none there is no route and the Knowledge tab is hidden (DESIGN.md 12.97).
        import doc_pipeline

        doc_pipeline.register(r, op.load("OPSCENTER_DOCS_PIPELINE_PROVIDER"))
        on.append("doc_pipeline")
    if os.environ.get("OPSCENTER_DRAFTS_PROVIDER", "").strip():
        # The provider is the opt in: with none there is no route and the Drafts tab is hidden. No send and no delete route exists (12.100).
        import drafts

        drafts.register(r, op.load("OPSCENTER_DRAFTS_PROVIDER"))
        on.append("drafts")
    if os.environ.get("OPSCENTER_PHONE_PROVIDER", "").strip():
        # The provider is the opt in: with none there is no route and the page shows the setup steps. Pair is loopback only (12.77).
        import phone_pairing

        phone_pairing.register(r, op.load("OPSCENTER_PHONE_PROVIDER"))
        on.append("phone_pairing")
    if (
        os.environ.get("OPSCENTER_WORKTREE_CONFIG", "").strip()
        or os.environ.get("OPSCENTER_WORKTREE_PROVIDER", "").strip()
    ):
        # Either one is the opt in: with neither there is no route and no Worktrees page. A removal is dry run first, typed confirm,
        # an approval bound to the live row, loopback only, read back (12.116).
        import worktree_cleanup

        worktree_cleanup.register(r, op.load("OPSCENTER_WORKTREE_PROVIDER"))
        on.append("worktree_cleanup")
    if (
        os.environ.get("OPSCENTER_DISK_CONFIG", "").strip()
        or os.environ.get("OPSCENTER_DISK_PROVIDER", "").strip()
    ):
        # Either one is the opt in: with neither there is no route and no Disk tab. A clean is dry run first, typed confirm, loopback only (12.115).
        import disk_cleanup

        disk_cleanup.register(r, op.load("OPSCENTER_DISK_PROVIDER"))
        on.append("disk_cleanup")
    return on
