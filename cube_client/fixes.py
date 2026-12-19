"""Focused compatibility and bug fixes applied by the client at install time."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_PORT = 50505

FIXES = (
    'HUD and settings use correct bullet glyphs instead of garbled text.',
    'Opening the add-ons folder no longer crashes on Linux or macOS.',
    'Empty or malformed multiplayer addresses are rejected before connecting.',
    'The boot splash no longer shows the old Fall update download screen.',
    'Optimizer always restores the previous Fast CPE state, even after errors.',
    'F8 menu input is consumed on the title screen and cannot click through.',
    'The licence is remembered after the first accepted launch.',
)


def open_folder(path) -> bool:
    """Open a folder cross-platform. Return False when no opener is available."""
    folder = Path(path)
    try:
        if sys.platform == 'win32' and hasattr(os, 'startfile'):
            os.startfile(str(folder))  # type: ignore[attr-defined]
            return True
        if sys.platform == 'darwin':
            subprocess.Popen(['open', str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        opener = shutil.which('xdg-open')
        if opener:
            subprocess.Popen([opener, str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return True
    except (OSError, ValueError):
        return False
    return False


def parse_address(value) -> tuple[str, int] | None:
    """Parse 'host' or 'host:port'. Empty, malformed and out-of-range values return None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or any(character.isspace() for character in value):
        return None
    host, separator, port_text = value.rpartition(':')
    if separator:
        if not host or not port_text.isdigit():
            return None
        port = int(port_text)
        if not 1 <= port <= 65535:
            return None
        return host, port
    return value, DEFAULT_PORT
