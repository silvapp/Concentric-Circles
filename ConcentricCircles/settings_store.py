"""File-backed application settings stored next to the program."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import QSettings


SETTINGS_FILENAME = "settings.ini"


def application_directory() -> Path:
    """Return the source root or the directory containing the frozen executable."""

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def create_settings_store() -> QSettings:
    """Create the application's local INI settings store."""

    settings_path = application_directory() / SETTINGS_FILENAME
    return QSettings(str(settings_path), QSettings.Format.IniFormat)
