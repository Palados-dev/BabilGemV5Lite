"""
Backward-compatibility alias wrapper for TextractorService.
Redirects all operations to the modern LunaHookService.
"""
from core.lunahook_service import (
    LunaHookService as TextractorService,
    is_lunahook_installed as is_textractor_installed,
    download_and_extract_lunahook as download_and_extract_textractor,
    get_process_architecture,
    list_game_processes,
    get_lunahook_dir as get_textractor_dir,
)

__all__ = [
    "TextractorService",
    "is_textractor_installed",
    "download_and_extract_textractor",
    "get_process_architecture",
    "list_game_processes",
    "get_textractor_dir",
]
