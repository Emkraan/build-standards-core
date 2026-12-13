"""
optional.py
Purpose: Registers the optional modules (log intake, reports, the feeds and the cleanup slots) with the route registry, and only the
         ones a consumer turned on. With no setting present nothing is imported, no route or background task is added and no file
         is created.
Date:    2026-11-07

Each optional module is one file in server/slots/ (see slots/__init__.py for the fields): that file names the settings that turn it
on, the module to import and the provider setting. This file finds them, so adding a slot adds a file and edits no shared list.
API:      enabled(name) -> bool     slots() -> [Slot]     register(registry) -> [names of the modules registered]
"""

import importlib
import os
import pkgutil
import sys
from pathlib import Path

MODULES = Path(__file__).resolve().parent / "modules"
OFF = ("", "0", "false", "off", "no")


def enabled(name):
    return os.environ.get(name, "").strip().lower() not in OFF


def _set(name):
    return bool(os.environ.get(name, "").strip())


def slots():
    """Every slot descriptor in server/slots/, by name."""
    import slots as pkg

    found = []
    for info in pkgutil.iter_modules(pkg.__path__):
        mod = importlib.import_module(f"slots.{info.name}")
        if hasattr(mod, "SLOT"):
            found.append(mod.SLOT)
    return sorted(found, key=lambda s: s.name)


def _is_on(s):
    return (bool(s.flag) and enabled(s.flag)) or any(_set(e) for e in s.any_env)


def register(r):
    on = []
    active = [s for s in slots() if _is_on(s)]
    if not active:
        return on
    if str(MODULES) not in sys.path:
        sys.path.insert(0, str(MODULES))
    import optional_provider as op

    for s in active:
        mod = importlib.import_module(s.module)
        if not s.provider:
            mod.register(r)
        elif s.file_env and _set(s.file_env) and not _set(s.provider):
            # The data only form of the same slot: a JSON file, no code.
            mod.register(r, getattr(mod, s.file_provider)(os.environ[s.file_env].strip()))
        else:
            mod.register(r, op.load(s.provider))
        on.append(s.name)
    return on
