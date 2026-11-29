# -*- coding: utf-8 -*-
"""
Tower of Babel - UI Components Package
Exports reusable UI components, delegates, drop zones, dialogs, filters, and global actions.
"""

from ui.components.base_page import BasePage, METHOD_TO_PAGE_MAP
from ui.components.minimap import MinimapCanvas
from ui.components.delegates import (
    FormatItemDelegate, FormatColorComboBox, get_format_colors, get_format_type_from_text
)
from ui.components.drop_zone import LunaGameDropZone
from ui.components.filters import MouseWheelControlFilter
from ui.components.dialogs import (
    ModelDeleteConfirmDialog, RegionSelector, select_region, set_and_save_region
)
from ui.components.actions import (
    get_key_display_name, switch_profile_by_id, toggle_translation_engine,
    toggle_auto_hide, toggle_bg_clean, toggle_input_lock, toggle_auto_mode,
    trigger_borderless_fullscreen, apply_configured_keybindings
)

__all__ = [
    "BasePage",
    "METHOD_TO_PAGE_MAP",
    "MinimapCanvas",
    "FormatItemDelegate",
    "FormatColorComboBox",
    "get_format_colors",
    "get_format_type_from_text",
    "LunaGameDropZone",
    "MouseWheelControlFilter",
    "ModelDeleteConfirmDialog",
    "RegionSelector",
    "select_region",
    "set_and_save_region",
    "get_key_display_name",
    "switch_profile_by_id",
    "toggle_translation_engine",
    "toggle_auto_hide",
    "toggle_bg_clean",
    "toggle_input_lock",
    "toggle_auto_mode",
    "trigger_borderless_fullscreen",
    "apply_configured_keybindings",
]
