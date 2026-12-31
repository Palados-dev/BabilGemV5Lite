"""PySide6-free Pillow and FreeType2 text measurement and outlined rendering engine."""

import json
from functools import lru_cache
import math
import os
import re
import threading
import winreg

from PIL import ImageDraw, ImageFont

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PORTABLE_GOOGLE_FONTS_DIR = os.path.join(_ROOT_DIR, "fonts", "google")
_FONTS_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FONT_REGISTRY_LOCK = threading.Lock()
_FONT_MAP = None


def _normalize_family_key(name: str) -> str:
    """Normalize a Windows font registry display name into regular lookup key."""
    cleaned = re.sub(r"\s*\((?:TrueType|OpenType|All res)\)\s*$", "", name, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*&\s*.*$", "", cleaned)
    return " ".join(cleaned.lower().split())


def _load_portable_google_fonts(mapping: dict[str, dict[str, str]]) -> None:
    """Index downloaded portable Google Fonts under fonts/google/ before Windows registry lookup."""
    if not os.path.isdir(_PORTABLE_GOOGLE_FONTS_DIR):
        return

    manifest_path = os.path.join(_PORTABLE_GOOGLE_FONTS_DIR, "manifest.json")
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            fonts_dict = data.get("fonts") if isinstance(data, dict) else None
            if isinstance(fonts_dict, dict):
                for entry in fonts_dict.values():
                    if not isinstance(entry, dict):
                        continue
                    fam = " ".join(str(entry.get("family", "")).lower().split())
                    files = entry.get("files") if isinstance(entry.get("files"), dict) else {}
                    reg_rel = files.get("regular") or ""
                    bold_rel = files.get("bold") or ""
                    reg_abs = reg_rel if os.path.isabs(reg_rel) else os.path.normpath(os.path.join(_PORTABLE_GOOGLE_FONTS_DIR, reg_rel))
                    if fam and reg_rel and os.path.isfile(reg_abs):
                        bucket = mapping.setdefault(fam, {})
                        bucket["regular"] = reg_abs
                        if bold_rel:
                            bold_abs = bold_rel if os.path.isabs(bold_rel) else os.path.normpath(os.path.join(_PORTABLE_GOOGLE_FONTS_DIR, bold_rel))
                            if os.path.isfile(bold_abs):
                                bucket["bold"] = bold_abs
        except Exception:
            pass

    for root, _dirs, filenames in os.walk(_PORTABLE_GOOGLE_FONTS_DIR):
        for fn in filenames:
            if not fn.lower().endswith((".ttf", ".otf")):
                continue
            full_path = os.path.join(root, fn)
            stem = os.path.splitext(fn)[0]
            base = re.sub(r"\[.*$", "", stem).split("-", 1)[0]
            norm_base = " ".join(re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", base).lower().split())
            if not norm_base:
                continue
            bucket = mapping.setdefault(norm_base, {})
            if "bold" in fn.lower() and "bold" not in bucket:
                bucket["bold"] = full_path
            elif "regular" not in bucket:
                bucket["regular"] = full_path


def reload_portable_fonts() -> None:
    """Invalidate the cached font map and FreeType cache after portable font changes."""
    global _FONT_MAP
    with _FONT_REGISTRY_LOCK:
        _FONT_MAP = None
        _load_cached_freetype_font.cache_clear()


def _load_windows_font_map() -> dict[str, dict[str, str]]:
    """Scan portable Google Fonts and Windows font registry keys indexed by family."""
    global _FONT_MAP
    if _FONT_MAP is not None:
        return _FONT_MAP

    with _FONT_REGISTRY_LOCK:
        if _FONT_MAP is not None:
            return _FONT_MAP

        mapping: dict[str, dict[str, str]] = {}
        _load_portable_google_fonts(mapping)
        reg_paths = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
        ]
        for hive, subkey in reg_paths:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    idx = 0
                    while True:
                        try:
                            display_name, file_val, _ = winreg.EnumValue(key, idx)
                            idx += 1
                        except OSError:
                            break

                        if not isinstance(file_val, str) or not file_val.strip():
                            continue

                        lower_val = file_val.lower()
                        if not lower_val.endswith((".ttf", ".otf", ".ttc")):
                            continue

                        font_path = file_val if os.path.isabs(file_val) else os.path.join(_FONTS_DIR, file_val)
                        if not os.path.isfile(font_path):
                            continue

                        norm_raw = _normalize_family_key(display_name)
                        is_italic = any(tok in norm_raw for tok in (" italic", " oblique"))
                        if is_italic:
                            continue

                        is_bold = norm_raw.endswith(" bold") or " bold " in norm_raw
                        base_family = re.sub(r"\s+(?:bold|regular|normal|semilight|light|medium|semibold|black)\b.*$", "", norm_raw).strip()
                        if not base_family:
                            base_family = norm_raw

                        entry = mapping.setdefault(base_family, {})
                        variant = "bold" if is_bold else "regular"
                        if variant not in entry:
                            entry[variant] = font_path
                        if norm_raw not in mapping:
                            mapping[norm_raw] = {"regular": font_path}
            except OSError:
                continue

        _FONT_MAP = mapping
        return _FONT_MAP


def _resolve_font_path(font_family: str, is_bold: bool) -> str | None:
    """Resolve the best matching TrueType/OpenType font file for family and weight."""
    raw = (font_family or "").strip()
    family = "segoe ui" if (not raw or raw.lower() == "default") else " ".join(raw.lower().split())

    font_map = _load_windows_font_map()
    candidates = []

    entry = font_map.get(family)
    if entry:
        if is_bold and entry.get("bold"):
            candidates.append(entry["bold"])
        if entry.get("regular"):
            candidates.append(entry["regular"])

    if is_bold:
        candidates.extend([
            os.path.join(_FONTS_DIR, "segoeuib.ttf"),
            os.path.join(_FONTS_DIR, "arialbd.ttf"),
            os.path.join(_FONTS_DIR, "calibrib.ttf"),
        ])

    candidates.extend([
        os.path.join(_FONTS_DIR, "segoeui.ttf"),
        os.path.join(_FONTS_DIR, "arial.ttf"),
        os.path.join(_FONTS_DIR, "calibri.ttf"),
        os.path.join(_FONTS_DIR, "msyh.ttc"),
        os.path.join(_FONTS_DIR, "msgothic.ttc"),
    ])

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


@lru_cache(maxsize=512)
def _load_cached_freetype_font(
    font_path: str | None,
    pixel_size: int,
    is_bold: bool = False,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load and cache a FreeType font object by resolved path, size, and variable weight."""
    clamped = max(8, int(pixel_size))
    if font_path:
        try:
            ft = ImageFont.truetype(font_path, size=clamped)
            # Apply requested weight axis on variable Google Fonts (e.g. Montserrat[wght].ttf).
            if ("[wght]" in os.path.basename(font_path).lower() or "[wdth,wght]" in os.path.basename(font_path).lower()) and hasattr(ft, "set_variation_by_axes"):
                try:
                    ft.set_variation_by_axes([700 if is_bold else 400])
                except Exception:
                    pass
            return ft
        except Exception:
            pass

    for fallback_name in ("segoeui.ttf", "arial.ttf"):
        fallback_path = os.path.join(_FONTS_DIR, fallback_name)
        if os.path.isfile(fallback_path):
            try:
                return ImageFont.truetype(fallback_path, size=clamped)
            except Exception:
                pass
    return ImageFont.load_default()


class PilFont:
    """Lightweight font descriptor wrapping a cached Pillow FreeTypeFont."""

    def __init__(self, font_family: str, pixel_size: int, is_bold: bool):
        self.family = font_family or "Default"
        self.pixel_size = max(8, int(pixel_size))
        self.is_bold = bool(is_bold)
        self.font_path = _resolve_font_path(self.family, self.is_bold)
        self.font = _load_cached_freetype_font(self.font_path, self.pixel_size, self.is_bold)


class PilFontMetrics:
    """QFontMetrics-compatible text measurement facade backed by Pillow FreeType."""

    def __init__(self, pil_font: PilFont, _paint_device=None):
        self._pil_font = pil_font
        self._font = pil_font.font
        if hasattr(self._font, "getmetrics"):
            asc, desc = self._font.getmetrics()
            self._ascent = max(1, int(asc))
            self._descent = max(0, int(abs(desc)))
        else:
            self._ascent = pil_font.pixel_size
            self._descent = max(2, int(round(pil_font.pixel_size * 0.2)))

    def ascent(self) -> int:
        """Return distance from baseline to top of font glyph bounds."""
        return self._ascent

    def descent(self) -> int:
        """Return positive distance from baseline to bottom of font glyph bounds."""
        return self._descent

    def height(self) -> int:
        """Return total single-line pixel height matching ascent + descent."""
        return max(1, self._ascent + self._descent)

    def horizontalAdvance(self, text: str) -> int:
        """Measure rendered horizontal advance width in integer pixels."""
        if not text:
            return 0
        try:
            return int(math.ceil(self._font.getlength(text)))
        except Exception:
            bbox = self._font.getbbox(text)
            return max(0, int(math.ceil(bbox[2] - bbox[0]))) if bbox else 0


def build_inpaint_font(font_family: str, f_size: int, is_bold: bool) -> PilFont:
    """Create a cached PilFont configured with pixel sizing and requested bold weight."""
    return PilFont(font_family, max(8, int(f_size)), bool(is_bold))


def parse_hex_rgba(value: str, fallback: tuple[int, int, int, int] = (255, 255, 255, 255)) -> tuple[int, int, int, int]:
    """Parse #RRGGBB or #AARRGGBB hex color strings into an RGBA 4-tuple."""
    raw = (value or "").strip().lstrip("#")
    try:
        if len(raw) == 6:
            r = int(raw[0:2], 16)
            g = int(raw[2:4], 16)
            b = int(raw[4:6], 16)
            return (r, g, b, 255)
        if len(raw) == 8:
            a = int(raw[0:2], 16)
            r = int(raw[2:4], 16)
            g = int(raw[4:6], 16)
            b = int(raw[6:8], 16)
            return (r, g, b, a)
        if len(raw) == 3:
            r = int(raw[0] * 2, 16)
            g = int(raw[1] * 2, 16)
            b = int(raw[2] * 2, 16)
            return (r, g, b, 255)
    except ValueError:
        pass
    return fallback


def draw_outlined_text(
    draw: ImageDraw.ImageDraw,
    x: float,
    baseline_y: float,
    text: str,
    pil_font: PilFont,
    text_rgba: tuple[int, int, int, int],
    outline_enabled: bool = True,
    outline_width: int = 1,
    outline_rgba: tuple[int, int, int, int] = (10, 10, 10, 255),
) -> None:
    """Render anti-aliased text anchored on baseline with optional uniform stroke outline."""
    if not text:
        return

    is_freetype = isinstance(pil_font.font, ImageFont.FreeTypeFont)
    stroke_w = max(1, int(round(max(1, outline_width) * 0.6))) if (outline_enabled and outline_width > 0) else 0

    kwargs = {
        "xy": (float(x), float(baseline_y)),
        "text": text,
        "font": pil_font.font,
        "fill": text_rgba,
    }
    if is_freetype:
        kwargs["anchor"] = "ls"
    else:
        kwargs["xy"] = (float(x), max(0.0, float(baseline_y) - pil_font.pixel_size))

    if stroke_w > 0:
        kwargs["stroke_width"] = stroke_w
        kwargs["stroke_fill"] = outline_rgba

    draw.text(**kwargs)
