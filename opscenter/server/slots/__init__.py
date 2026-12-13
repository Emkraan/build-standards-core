"""
slots
Purpose: One small file per optional module (a slot), so adding a slot adds a file and edits no shared list. optional.py finds every
         file in this folder, so two pull requests that each add a slot never touch the same line (the shared append-only rule).
Date:    2026-12-13

A slot file defines SLOT = Slot(...). The settings named in it are read by tools/settings_inventory.py like any other.
  name           the name optional.register returns for it
  module         the module to import, only when the slot is on (nothing is imported while it is off)
  any_env        the slot is on when any of these settings is non empty
  flag           the slot is on when this setting is a switch that is not 0, false, off or no (log intake, reports)
  provider       the setting that names the provider class; its loaded value is the second argument of register (none: register(r))
  file_env       a data only form of the same slot: when the provider is unset and this setting is a JSON file path,
  file_provider  the module's class of that name is built from the path and used as the provider (extensions.FileProvider)
"""

from typing import NamedTuple


class Slot(NamedTuple):
    name: str
    module: str
    any_env: tuple = ()
    flag: str = ""
    provider: str = ""
    file_env: str = ""
    file_provider: str = ""
