# -*- coding: utf-8 -*-
"""
Tower of Babel - UI Pages Package
Lazily imports and exports modular page widgets to keep startup fast.
"""

import importlib

_PAGE_CLASS_MAP = {
    "DashboardPage": "ui.pages.dashboard_page",
    "SettingsPage": "ui.pages.settings_page",
    "AppearancePage": "ui.pages.appearance_page",
    "LunaHookPage": "ui.pages.lunahook_page",
    "Anime4KPage": "ui.pages.anime4k_page",
    "LiveSubPage": "ui.pages.livesub_page",
    "KeybindsPage": "ui.pages.keybinds_page",
    "ToolsPage": "ui.pages.tools_page",
    "LogsPage": "ui.pages.logs_page",
}

__all__ = list(_PAGE_CLASS_MAP.keys())


def __getattr__(name):
    """Lazily resolves page classes on attribute access."""
    mod_path = _PAGE_CLASS_MAP.get(name)
    if mod_path:
        mod = importlib.import_module(mod_path)
        cls = getattr(mod, name)
        globals()[name] = cls
        return cls
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
