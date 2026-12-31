"""Portable Storia-AI ONNX font classifier, TTF glyph validator, and Google Fonts manager."""

import datetime
import json
import math
import os
import re
import shutil
import struct
import threading
import time

import cv2
import numpy as np
import requests
import yaml

import config
from core.logger import log_sys
from locales import tr
import state

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_GOOGLE_DIR = os.path.join(ROOT_DIR, "fonts", "google")
MANIFEST_PATH = os.path.join(FONTS_GOOGLE_DIR, "manifest.json")
CATALOG_CACHE_PATH = os.path.join(FONTS_GOOGLE_DIR, "catalog_cache.json")
MODEL_DIR = os.path.join(ROOT_DIR, "models", "font_classify")

MODEL_FILES = {
    "model.onnx": "https://huggingface.co/storia/font-classify-onnx/resolve/main/model.onnx",
    "model_config.yaml": "https://huggingface.co/storia/font-classify-onnx/resolve/main/model_config.yaml",
    "fonts_mapping.yaml": "https://huggingface.co/storia/font-classify-onnx/resolve/main/fonts_mapping.yaml",
}

GOOGLE_FONTS_METADATA_URL = "https://fonts.google.com/metadata/fonts"
GOOGLE_FONTS_RAW_BASE = "https://raw.githubusercontent.com/google/fonts/main"
LICENSE_DIRS = ("ofl", "apache", "ufl")
CATALOG_TTL_SECONDS = 7 * 24 * 3600
VALID_SFNT_MAGICS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")
MIN_FONT_BYTES = 2048
MIN_MODEL_ONNX_BYTES = 10 * 1024 * 1024

LATIN_TARGET_LANGS = {
    "tr", "en", "de", "fr", "es", "pt", "it", "pl", "cs", "ro", "hu", "sv", "vi",
}

UNUSABLE_FONT_TOKENS = (
    "highlight",
    "barcode",
    "redacted",
    "flow ",
    "adobe blank",
    "inline",
    "outline",
    "shadow",
    "collegiate",
    "mosaic",
    "signwriting",
    "icons",
    "symbols",
    "emoji",
    "shade",
    "yarndings",
    "wavefont",
    "linefont",
    "monoton",
    "pixels",
    "blocks",
    "khitan",
    "cuneiform",
    "hieroglyph",
    "tangut",
    "nushu",
    "braille",
)

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

LANG_SUBSET_MAP = {
    "tr": "latin-ext",
    "pl": "latin-ext",
    "cs": "latin-ext",
    "ro": "latin-ext",
    "hu": "latin-ext",
    "sv": "latin-ext",
    "de": "latin-ext",
    "fr": "latin-ext",
    "es": "latin-ext",
    "pt": "latin-ext",
    "it": "latin-ext",
    "vi": "vietnamese",
    "ru": "cyrillic",
    "uk": "cyrillic",
    "el": "greek",
    "ar": "arabic",
    "th": "thai",
    "hi": "devanagari",
    "ja": "japanese",
    "ko": "korean",
    "zh-cn": "chinese-simplified",
    "zh": "chinese-simplified",
    "zh-tw": "chinese-traditional",
    "en": "latin",
}

LANG_REQUIRED_CHARS = {
    "tr": "ğĞıİşŞçÇöÖüÜ",
    "ru": "АБДЖЯабджя",
    "uk": "АБДЖЯЄЇабджяєї",
    "ja": "あいアイ",
    "ko": "가나다",
    "zh-cn": "的一是",
    "zh": "的一是",
    "zh-tw": "的一是",
    "ar": "ابتم",
    "el": "αβΩ",
    "de": "äöüßÄÖÜ",
    "fr": "éèêëàçùœ",
    "es": "áéíóúñ¿¡",
    "pl": "ąćęłńóśźż",
    "cs": "áčďéěňřšťůž",
    "ro": "ăâîșț",
    "hu": "áéíóöőúüű",
    "vi": "ăâđêôơư",
}

_HTTP_HEADERS = {"User-Agent": "BabilGemV5Lite-FontClassify/1.0"}

_state_lock = threading.Lock()
_manifest_lock = threading.Lock()
_catalog_lock = threading.Lock()
_model_lock = threading.Lock()

_event_emitter = None
_armed_target = None
_armed_at = 0.0
_busy = False

_cached_session = None
_cached_config = None
_cached_mapping = None
_cached_input_name = "input"
_cached_catalog = None


def set_event_emitter(cb) -> None:
    """Register the IPC callback invoked with (event_name, payload)."""
    global _event_emitter
    _event_emitter = cb


def _emit(event_name: str, payload: dict) -> None:
    cb = _event_emitter
    if callable(cb):
        try:
            cb(event_name, payload)
        except Exception as exc:
            log_sys(f"[WARN] [Fonts] Event emit failed ({event_name}): {exc}")


def _show_toast(message: str) -> None:
    if not message:
        return
    overlay = getattr(state, "overlay_instance", None)
    if overlay is not None:
        try:
            state.ui_queue.put(lambda m=message: overlay.show_message(m))
        except Exception:
            pass


def _ensure_dirs() -> None:
    os.makedirs(FONTS_GOOGLE_DIR, exist_ok=True)
    os.makedirs(MODEL_DIR, exist_ok=True)


def slugify_family(family: str) -> str:
    """Convert a font family display name into the google/fonts directory slug."""
    return re.sub(r"[^a-z0-9]", "", (family or "").lower())


def get_required_subset_for_language(target_lang: str | None) -> str:
    """Return the Google Fonts subset identifier required for target_lang."""
    code = (target_lang or "tr").strip().lower()
    return LANG_SUBSET_MAP.get(code, "latin")


def get_required_chars_for_language(target_lang: str | None) -> str:
    """Return representative mandatory characters used to verify glyph coverage."""
    code = (target_lang or "tr").strip().lower()
    return LANG_REQUIRED_CHARS.get(code, "AZaz")


# ---------------------------------------------------------------------------
# Pure-Python SFNT / TTF cmap parser
# ---------------------------------------------------------------------------

def _read_sfnt_offset(data: bytes) -> int | None:
    if len(data) < 12:
        return None
    magic = data[:4]
    if magic == b"ttcf":
        if len(data) < 16:
            return None
        num_fonts = struct.unpack_from(">I", data, 8)[0]
        if num_fonts < 1:
            return None
        offset = struct.unpack_from(">I", data, 12)[0]
        return offset if offset + 12 <= len(data) else None
    if magic in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        return 0
    return None


def _parse_cmap_format4(data: bytes, offset: int, codepoints: set[int]) -> None:
    if offset + 16 > len(data):
        return
    length = struct.unpack_from(">H", data, offset + 2)[0]
    if length < 16 or offset + length > len(data):
        return
    seg_count_x2 = struct.unpack_from(">H", data, offset + 6)[0]
    seg_count = seg_count_x2 // 2
    if seg_count <= 0:
        return

    end_codes_off = offset + 14
    start_codes_off = end_codes_off + seg_count_x2 + 2
    id_delta_off = start_codes_off + seg_count_x2
    id_range_off = id_delta_off + seg_count_x2
    table_end = offset + length
    if id_range_off + seg_count_x2 > table_end:
        return

    for i in range(seg_count):
        end_code = struct.unpack_from(">H", data, end_codes_off + i * 2)[0]
        start_code = struct.unpack_from(">H", data, start_codes_off + i * 2)[0]
        if start_code == 0xFFFF and end_code == 0xFFFF:
            break
        if start_code > end_code:
            continue
        id_delta = struct.unpack_from(">h", data, id_delta_off + i * 2)[0]
        range_offset_pos = id_range_off + i * 2
        id_range_offset = struct.unpack_from(">H", data, range_offset_pos)[0]

        if id_range_offset == 0:
            for cp in range(start_code, end_code + 1):
                if ((cp + id_delta) & 0xFFFF) != 0:
                    codepoints.add(cp)
        else:
            for cp in range(start_code, end_code + 1):
                glyph_pos = range_offset_pos + id_range_offset + 2 * (cp - start_code)
                if glyph_pos + 2 > table_end:
                    break
                glyph_id = struct.unpack_from(">H", data, glyph_pos)[0]
                if glyph_id != 0 and ((glyph_id + id_delta) & 0xFFFF) != 0:
                    codepoints.add(cp)


def _parse_cmap_format12(data: bytes, offset: int, codepoints: set[int]) -> None:
    if offset + 16 > len(data):
        return
    length, _lang, num_groups = struct.unpack_from(">III", data, offset + 4)
    if length < 16 or offset + length > len(data):
        return
    groups_off = offset + 16
    table_end = offset + length
    for i in range(num_groups):
        pos = groups_off + i * 12
        if pos + 12 > table_end:
            break
        start_cp, end_cp, start_gid = struct.unpack_from(">III", data, pos)
        if start_gid == 0 and start_cp == end_cp:
            continue
        if end_cp < start_cp:
            continue
        # Guard against pathological ranges in corrupt fonts.
        if end_cp - start_cp > 65536:
            continue
        for cp in range(start_cp, end_cp + 1):
            codepoints.add(cp)


def extract_ttf_codepoints(ttf_path: str) -> set[int] | None:
    """Parse SFNT cmap Format 4/12 subtables and return mapped Unicode codepoints."""
    if not ttf_path or not os.path.isfile(ttf_path):
        return None
    try:
        with open(ttf_path, "rb") as f:
            data = f.read()
    except OSError:
        return None

    sfnt_off = _read_sfnt_offset(data)
    if sfnt_off is None:
        return None

    try:
        num_tables = struct.unpack_from(">H", data, sfnt_off + 4)[0]
        cmap_off = None
        cmap_len = 0
        dir_off = sfnt_off + 12
        for i in range(num_tables):
            rec_off = dir_off + i * 16
            if rec_off + 16 > len(data):
                return None
            tag = data[rec_off:rec_off + 4]
            if tag == b"cmap":
                _chk, cmap_off, cmap_len = struct.unpack_from(">III", data, rec_off + 4)
                break
        if cmap_off is None or cmap_off + 4 > len(data) or cmap_off + cmap_len > len(data):
            return None

        _version, num_subtables = struct.unpack_from(">HH", data, cmap_off)
        codepoints: set[int] = set()
        for i in range(num_subtables):
            rec = cmap_off + 4 + i * 8
            if rec + 8 > len(data):
                break
            platform_id, encoding_id, sub_rel = struct.unpack_from(">HHI", data, rec)
            if not (
                platform_id == 0
                or (platform_id == 3 and encoding_id in (1, 10))
            ):
                continue
            sub_off = cmap_off + sub_rel
            if sub_off + 2 > len(data):
                continue
            fmt = struct.unpack_from(">H", data, sub_off)[0]
            if fmt == 4:
                _parse_cmap_format4(data, sub_off, codepoints)
            elif fmt == 12:
                _parse_cmap_format12(data, sub_off, codepoints)

        return codepoints if codepoints else None
    except struct.error:
        return None


def ttf_supports_language(ttf_path: str, target_lang: str | None) -> bool:
    """Return True if ttf_path maps every required character for target_lang."""
    codepoints = extract_ttf_codepoints(ttf_path)
    if not codepoints:
        return False
    required = get_required_chars_for_language(target_lang)
    return all(ord(ch) in codepoints for ch in required)


# ---------------------------------------------------------------------------
# Portable manifest & installed font registry
# ---------------------------------------------------------------------------

def _load_raw_manifest() -> dict:
    if not os.path.isfile(MANIFEST_PATH):
        return {"fonts": {}}
    try:
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("fonts"), dict):
            return data
    except Exception as exc:
        log_sys(f"[WARN] [Fonts] Failed reading manifest.json: {exc}")
    return {"fonts": {}}


def _save_raw_manifest(manifest: dict) -> None:
    _ensure_dirs()
    tmp_path = MANIFEST_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, MANIFEST_PATH)


def _to_abs_google_path(rel_path: str | None) -> str:
    if not rel_path:
        return ""
    if os.path.isabs(rel_path):
        return os.path.normpath(rel_path)
    return os.path.normpath(os.path.join(FONTS_GOOGLE_DIR, rel_path))


def _entry_to_dto(entry: dict) -> dict | None:
    family = str(entry.get("family", "")).strip()
    slug = str(entry.get("slug", "")).strip() or slugify_family(family)
    if not family or not slug:
        return None
    files = entry.get("files") if isinstance(entry.get("files"), dict) else {}
    reg_abs = _to_abs_google_path(files.get("regular"))
    if not reg_abs or not os.path.isfile(reg_abs):
        return None
    bold_abs = _to_abs_google_path(files.get("bold"))
    if bold_abs and not os.path.isfile(bold_abs):
        bold_abs = ""
    rel_dir = entry.get("dir") or slug
    dir_abs = _to_abs_google_path(rel_dir)
    return {
        "family": family,
        "slug": slug,
        "source": str(entry.get("source", "manual")).strip().lower() or "manual",
        "dir": dir_abs,
        "regular_path": reg_abs,
        "bold_path": bold_abs,
        "subsets": list(entry.get("subsets") or []),
        "downloaded_at": str(entry.get("downloaded_at", "")),
    }


def list_installed_google_fonts() -> list[dict]:
    """Return installed portable Google Fonts resolved to absolute runtime paths."""
    with _manifest_lock:
        manifest = _load_raw_manifest()
        items = []
        for entry in manifest.get("fonts", {}).values():
            if not isinstance(entry, dict):
                continue
            dto = _entry_to_dto(entry)
            if dto is not None:
                items.append(dto)
    items.sort(key=lambda x: (0 if x["source"] == "auto" else 1, x["family"].lower()))
    return items


def delete_google_font(family: str) -> dict:
    """Delete a downloaded portable Google Font family from fonts/google and manifest."""
    slug = slugify_family(family)
    if not slug:
        return {"ok": False, "error": "Invalid font family."}

    removed = False
    with _manifest_lock:
        manifest = _load_raw_manifest()
        fonts = manifest.get("fonts", {})
        if slug in fonts:
            del fonts[slug]
            _save_raw_manifest(manifest)
            removed = True

    font_dir = os.path.join(FONTS_GOOGLE_DIR, slug)
    if os.path.isdir(font_dir):
        try:
            shutil.rmtree(font_dir)
            removed = True
        except OSError as exc:
            log_sys(f"[WARN] [Fonts] Failed removing folder {font_dir}: {exc}")

    try:
        from core.text_render import reload_portable_fonts
        reload_portable_fonts()
    except Exception:
        pass

    installed = list_installed_google_fonts()
    _emit("fonts.installed_changed", {"fonts": installed})
    return {"ok": removed, "slug": slug, "fonts": installed}


# ---------------------------------------------------------------------------
# Google Fonts catalog & GitHub METADATA.pb downloader
# ---------------------------------------------------------------------------

def get_google_fonts_catalog(force_refresh: bool = False) -> list[dict]:
    """Load the trimmed Google Fonts catalog from local cache or fonts.google.com metadata."""
    global _cached_catalog
    with _catalog_lock:
        if not force_refresh and _cached_catalog is not None:
            return _cached_catalog

        if not force_refresh and os.path.isfile(CATALOG_CACHE_PATH):
            age = time.time() - os.path.getmtime(CATALOG_CACHE_PATH)
            if age < CATALOG_TTL_SECONDS:
                try:
                    with open(CATALOG_CACHE_PATH, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    # Force refresh if an older cache lacks primary_script metadata.
                    if isinstance(cached, list) and cached and "primary_script" in cached[0]:
                        _cached_catalog = cached
                        return _cached_catalog
                except Exception:
                    pass

        try:
            resp = requests.get(GOOGLE_FONTS_METADATA_URL, headers=_HTTP_HEADERS, timeout=20)
            resp.raise_for_status()
            text = resp.text
            if text.startswith(")]}'"):
                nl = text.find("\n")
                text = text[nl + 1:] if nl >= 0 else text[4:]
            raw = json.loads(text)
            trimmed = []
            for item in raw.get("familyMetadataList", []):
                family = str(item.get("family", "")).strip()
                if not family:
                    continue
                trimmed.append({
                    "family": family,
                    "category": str(item.get("category", "")).strip(),
                    "primary_script": str(item.get("primaryScript") or "").strip(),
                    "subsets": [str(s) for s in (item.get("subsets") or []) if s != "menu"],
                    "popularity": int(item.get("popularity") or 99999),
                })
            trimmed.sort(key=lambda x: (x["popularity"], x["family"].lower()))
            _ensure_dirs()
            tmp = CATALOG_CACHE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(trimmed, f, ensure_ascii=False)
            os.replace(tmp, CATALOG_CACHE_PATH)
            _cached_catalog = trimmed
            return _cached_catalog
        except Exception as exc:
            log_sys(f"[WARN] [Fonts] Catalog refresh failed: {exc}")
            if os.path.isfile(CATALOG_CACHE_PATH):
                try:
                    with open(CATALOG_CACHE_PATH, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if isinstance(cached, list):
                        _cached_catalog = cached
                        return _cached_catalog
                except Exception:
                    pass
            return []


def parse_metadata_pb(text: str) -> dict | None:
    """Parse Google Fonts METADATA.pb text to locate regular/bold TTF filenames and subsets."""
    if not text or not isinstance(text, str):
        return None

    name_match = re.search(r'^name:\s*"([^"]+)"', text, flags=re.MULTILINE)
    family_name = name_match.group(1).strip() if name_match else ""
    subsets = re.findall(r'^subsets:\s*"([^"]+)"', text, flags=re.MULTILINE)

    font_blocks = re.findall(r"fonts\s*\{([^}]*)\}", text, flags=re.DOTALL)
    parsed_fonts = []
    for block in font_blocks:
        fn_m = re.search(r'filename:\s*"([^"]+)"', block)
        if not fn_m:
            continue
        style_m = re.search(r'style:\s*"([^"]+)"', block)
        weight_m = re.search(r"weight:\s*(\d+)", block)
        style = (style_m.group(1).strip().lower() if style_m else "normal")
        weight = int(weight_m.group(1)) if weight_m else 400
        filename = fn_m.group(1).strip()
        if not filename.lower().endswith((".ttf", ".otf")):
            continue
        parsed_fonts.append({"filename": filename, "style": style, "weight": weight})

    if not parsed_fonts:
        return None

    normal_fonts = [f for f in parsed_fonts if f["style"] == "normal"] or parsed_fonts
    regular = min(normal_fonts, key=lambda f: (abs(f["weight"] - 400), f["filename"]))

    bold_candidates = [f for f in normal_fonts if f["weight"] >= 600 and f["filename"] != regular["filename"]]
    bold = None
    if bold_candidates:
        bold = min(bold_candidates, key=lambda f: (abs(f["weight"] - 700), f["filename"]))

    return {
        "name": family_name,
        "subsets": [s for s in subsets if s != "menu"],
        "regular": regular["filename"],
        "bold": bold["filename"] if bold else "",
    }


def resolve_github_font_meta(family: str) -> dict | None:
    """Fetch and parse METADATA.pb from raw.githubusercontent.com/google/fonts."""
    slug = slugify_family(family)
    if not slug:
        return None
    for lic in LICENSE_DIRS:
        url = f"{GOOGLE_FONTS_RAW_BASE}/{lic}/{slug}/METADATA.pb"
        try:
            resp = requests.get(url, headers=_HTTP_HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            parsed = parse_metadata_pb(resp.text)
            if parsed is not None:
                parsed["license_dir"] = lic
                parsed["slug"] = slug
                parsed["base_url"] = f"{GOOGLE_FONTS_RAW_BASE}/{lic}/{slug}"
                return parsed
        except Exception:
            continue
    return None


def _is_valid_font_file(path: str) -> bool:
    if not path or not os.path.isfile(path):
        return False
    try:
        if os.path.getsize(path) < MIN_FONT_BYTES:
            return False
        with open(path, "rb") as f:
            magic = f.read(4)
        return magic in VALID_SFNT_MAGICS
    except OSError:
        return False


def _download_binary(url: str, dest_path: str, timeout: int = 30) -> bool:
    tmp_path = dest_path + ".tmp"
    try:
        with requests.get(url, headers=_HTTP_HEADERS, timeout=timeout, stream=True) as resp:
            if resp.status_code != 200:
                return False
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with open(tmp_path, "wb") as out:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        out.write(chunk)
        os.replace(tmp_path, dest_path)
        return True
    except Exception:
        if os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def download_google_font(
    family: str,
    source: str = "manual",
    verify_lang: str | None = None,
) -> dict:
    """Download a Google Font family from GitHub into portable fonts/google/{slug}/."""
    clean_family = (family or "").strip()
    slug = slugify_family(clean_family)
    if not slug:
        return {"ok": False, "reason": "invalid_name", "family": clean_family}

    meta = resolve_github_font_meta(clean_family)
    if meta is None:
        return {"ok": False, "reason": "not_found", "family": clean_family}

    canonical_family = meta.get("name") or clean_family
    font_dir = os.path.join(FONTS_GOOGLE_DIR, slug)
    os.makedirs(font_dir, exist_ok=True)

    reg_filename = meta["regular"]
    reg_url = f"{meta['base_url']}/{requests.utils.quote(reg_filename)}"
    tmp_reg = os.path.join(font_dir, reg_filename + ".dl")

    if not _download_binary(reg_url, tmp_reg) or not _is_valid_font_file(tmp_reg):
        if os.path.isfile(tmp_reg):
            os.remove(tmp_reg)
        if not os.listdir(font_dir):
            shutil.rmtree(font_dir, ignore_errors=True)
        return {"ok": False, "reason": "download_failed", "family": canonical_family}

    if verify_lang and not ttf_supports_language(tmp_reg, verify_lang):
        os.remove(tmp_reg)
        if not os.listdir(font_dir):
            shutil.rmtree(font_dir, ignore_errors=True)
        return {"ok": False, "reason": "missing_glyphs", "family": canonical_family}

    final_reg = os.path.join(font_dir, reg_filename)
    os.replace(tmp_reg, final_reg)

    bold_rel = ""
    bold_filename = meta.get("bold") or ""
    if bold_filename and bold_filename != reg_filename:
        bold_url = f"{meta['base_url']}/{requests.utils.quote(bold_filename)}"
        final_bold = os.path.join(font_dir, bold_filename)
        if _download_binary(bold_url, final_bold) and _is_valid_font_file(final_bold):
            bold_rel = f"{slug}/{bold_filename}"
        elif os.path.isfile(final_bold):
            try:
                os.remove(final_bold)
            except OSError:
                pass

    entry = {
        "family": canonical_family,
        "slug": slug,
        "source": "auto" if source == "auto" else "manual",
        "dir": slug,
        "files": {
            "regular": f"{slug}/{reg_filename}",
            "bold": bold_rel,
        },
        "subsets": list(meta.get("subsets") or []),
        "downloaded_at": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }

    with _manifest_lock:
        manifest = _load_raw_manifest()
        manifest.setdefault("fonts", {})[slug] = entry
        _save_raw_manifest(manifest)

    try:
        from core.text_render import reload_portable_fonts
        reload_portable_fonts()
    except Exception:
        pass

    dto = _entry_to_dto(entry)
    installed = list_installed_google_fonts()
    _emit("fonts.installed_changed", {"fonts": installed})
    return {"ok": True, "font": dto, "fonts": installed}


# ---------------------------------------------------------------------------
# Armed one-shot capture & Storia-AI/font-classify ONNX inference
# ---------------------------------------------------------------------------

def arm_auto_detect(target: str = "inpaint") -> dict:
    """Arm one-shot screen capture font classification for the next translate trigger."""
    global _armed_target, _armed_at
    norm_target = "box" if str(target).strip().lower() == "box" else "inpaint"
    with _state_lock:
        _armed_target = norm_target
        _armed_at = time.time()
    msg = tr("msg_font_auto_armed")
    payload = {"phase": "armed", "armed": True, "target": norm_target, "message": msg}
    _emit("fonts.auto_status", payload)
    _show_toast(msg)
    return payload


def cancel_auto_detect() -> dict:
    """Disarm pending auto font detection."""
    global _armed_target, _armed_at
    with _state_lock:
        was_armed = _armed_target is not None
        _armed_target = None
        _armed_at = 0.0
    msg = tr("msg_font_auto_cancelled") if was_armed else ""
    payload = {"phase": "idle", "armed": False, "target": "", "message": msg}
    _emit("fonts.auto_status", payload)
    if msg:
        _show_toast(msg)
    return payload


def is_armed() -> bool:
    """Return True when the next translate trigger is reserved for auto font detection."""
    with _state_lock:
        return _armed_target is not None


def consume_armed_target() -> str | None:
    """Atomically read and clear the armed auto font detection target."""
    global _armed_target, _armed_at
    with _state_lock:
        target = _armed_target
        _armed_target = None
        _armed_at = 0.0
        return target


def get_armed_state() -> dict:
    """Return current armed and busy status flags."""
    with _state_lock:
        return {"armed": _armed_target is not None, "target": _armed_target or "", "busy": _busy}


def is_classifier_model_ready() -> bool:
    """Return True when all Storia-AI ONNX model files exist and pass minimum size checks."""
    for filename in MODEL_FILES:
        dest = os.path.join(MODEL_DIR, filename)
        min_bytes = MIN_MODEL_ONNX_BYTES if filename == "model.onnx" else 100
        if not os.path.isfile(dest) or os.path.getsize(dest) < min_bytes:
            return False
    return True


def get_classifier_model_status() -> dict:
    """Return installation status and approximate download size for the classifier model."""
    return {
        "installed": is_classifier_model_ready(),
        "size_mb": 61.3,
        "model_dir": MODEL_DIR,
    }


def ensure_classifier_model(progress_cb=None) -> bool:
    """Download Storia-AI font-classify ONNX assets on demand into models/font_classify."""
    _ensure_dirs()
    for filename, url in MODEL_FILES.items():
        dest = os.path.join(MODEL_DIR, filename)
        min_bytes = MIN_MODEL_ONNX_BYTES if filename == "model.onnx" else 100
        if os.path.isfile(dest) and os.path.getsize(dest) >= min_bytes:
            continue

        tmp = dest + ".tmp"
        log_sys(f"[INFO] [Fonts] Downloading classifier asset: {filename}")
        try:
            with requests.get(url, headers=_HTTP_HEADERS, timeout=60, stream=True) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                last_pct = -1
                with open(tmp, "wb") as out:
                    for chunk in resp.iter_content(chunk_size=131072):
                        if not chunk:
                            continue
                        out.write(chunk)
                        done += len(chunk)
                        if total > 0 and callable(progress_cb):
                            raw_pct = min(1.0, done / float(total))
                            # Weight model.onnx as 0..98% and YAML metadata files as 99..100%.
                            pct = int(raw_pct * 98) if filename == "model.onnx" else 99
                            if pct != last_pct and (pct % 2 == 0 or pct >= 98):
                                last_pct = pct
                                progress_cb(filename, pct)
            os.replace(tmp, dest)
        except Exception as exc:
            if os.path.isfile(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            log_sys(f"[ERROR] [Fonts] Failed downloading {filename}: {exc}")
            return False
    if callable(progress_cb):
        progress_cb("done", 100)
    return True


def download_classifier_model_with_progress() -> dict:
    """Download classifier model assets explicitly with progress event emissions."""
    if is_classifier_model_ready():
        ready_msg = tr("msg_font_auto_model_ready")
        _emit("fonts.auto_status", {
            "phase": "model_ready",
            "armed": False,
            "target": "",
            "percent": 100,
            "message": ready_msg,
        })
        return {"ok": True, "installed": True}

    _emit("fonts.auto_status", {
        "phase": "downloading_model",
        "armed": False,
        "target": "",
        "percent": 0,
        "message": tr("msg_font_auto_downloading_model").format(pct=0),
    })

    def _on_prog(_fn: str, pct: int) -> None:
        _emit("fonts.auto_status", {
            "phase": "downloading_model",
            "armed": False,
            "target": "",
            "percent": pct,
            "message": tr("msg_font_auto_downloading_model").format(pct=pct),
        })

    ok = ensure_classifier_model(progress_cb=_on_prog)
    if ok and is_classifier_model_ready():
        ready_msg = tr("msg_font_auto_model_ready")
        _emit("fonts.auto_status", {
            "phase": "model_ready",
            "armed": False,
            "target": "",
            "percent": 100,
            "message": ready_msg,
        })
        return {"ok": True, "installed": True}

    err_msg = tr("msg_font_auto_model_download_failed")
    _emit("fonts.auto_status", {
        "phase": "error",
        "armed": False,
        "target": "",
        "percent": 0,
        "message": err_msg,
    })
    return {"ok": False, "installed": False, "error": err_msg}


def _load_classifier_session():
    global _cached_session, _cached_config, _cached_mapping, _cached_input_name
    with _model_lock:
        if _cached_session is not None and _cached_config is not None:
            return _cached_session, _cached_config, _cached_mapping or {}, _cached_input_name

        cfg_path = os.path.join(MODEL_DIR, "model_config.yaml")
        map_path = os.path.join(MODEL_DIR, "fonts_mapping.yaml")
        model_path = os.path.join(MODEL_DIR, "model.onnx")

        with open(cfg_path, "r", encoding="utf-8") as f:
            _cached_config = yaml.safe_load(f) or {}
        if os.path.isfile(map_path):
            with open(map_path, "r", encoding="utf-8") as f:
                _cached_mapping = yaml.safe_load(f) or {}
        else:
            _cached_mapping = {}

        import onnxruntime as ort

        with getattr(state, "onnx_lock", threading.Lock()):
            sess_opts = ort.SessionOptions()
            sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_opts.enable_mem_pattern = False
            sess_opts.enable_cpu_mem_arena = False
            try:
                _cached_session = ort.InferenceSession(
                    model_path,
                    sess_options=sess_opts,
                    providers=["DmlExecutionProvider", "CPUExecutionProvider"],
                )
            except Exception as exc:
                log_sys(f"[WARN] [Fonts] DirectML init failed, falling back to CPU: {exc}")
                _cached_session = ort.InferenceSession(
                    model_path,
                    sess_options=sess_opts,
                    providers=["CPUExecutionProvider"],
                )
            _cached_input_name = _cached_session.get_inputs()[0].name

        return _cached_session, _cached_config, _cached_mapping, _cached_input_name


def is_usable_candidate_for_lang(meta: dict | None, target_lang: str | None) -> bool:
    """Filter out non-Latin-primary, subset-incompatible, and novelty/gimmick fonts."""
    if not meta or not isinstance(meta, dict):
        return False

    family_low = str(meta.get("family", "")).strip().lower()
    if not family_low or any(tok in family_low for tok in UNUSABLE_FONT_TOKENS):
        return False

    lang = (target_lang or "tr").strip().lower()
    primary_script = str(meta.get("primary_script") or "").strip().lower()
    if lang in LATIN_TARGET_LANGS and primary_script and primary_script != "latn":
        return False

    required_subset = get_required_subset_for_language(lang)
    subsets = {str(s).lower() for s in (meta.get("subsets") or [])}
    if required_subset != "latin" and subsets and required_subset not in subsets:
        return False

    return True


def normalize_crop_to_dark_on_white(crop_rgb: np.ndarray) -> np.ndarray:
    """Normalize light-on-dark or tinted game text crops to crisp dark text on pure white."""
    if crop_rgb.ndim == 2:
        gray = crop_rgb
    else:
        gray = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)

    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    bg_lum = float(np.median(border))

    if bg_lum < 128.0:
        inv = 255 - gray
        lo, hi = np.percentile(inv, [3, 68])
        denom = max(float(hi - lo), 12.0)
        stretched = np.clip((inv.astype(np.float32) - float(lo)) * (255.0 / denom), 0, 255).astype(np.uint8)
    else:
        lo, hi = np.percentile(gray, [10, 88])
        denom = max(float(hi - lo), 12.0)
        stretched = np.clip((gray.astype(np.float32) - float(lo)) * (255.0 / denom), 0, 255).astype(np.uint8)

    return cv2.cvtColor(stretched, cv2.COLOR_GRAY2RGB)


def slice_crop_tiles(
    norm_rgb: np.ndarray,
    aspect_multipliers: tuple[float, ...] = (5.0, 6.2),
    tiles_per_scale: int = 3,
) -> list[np.ndarray]:
    """Slice wide text lines into overlapping windows so glyphs stay ~50-64px tall at 320px."""
    h, w = norm_rgb.shape[:2]
    if h <= 0 or w <= 0:
        return []

    tiles: list[np.ndarray] = []
    for mult in aspect_multipliers:
        chunk_w = max(int(h * 2.5), min(w, int(h * mult)))
        if w <= int(chunk_w * 1.15):
            tiles.append(norm_rgb)
        else:
            xs = np.linspace(0, w - chunk_w, max(1, tiles_per_scale), dtype=int)
            for x in xs:
                tiles.append(norm_rgb[:, int(x):int(x) + chunk_w])
    return tiles if tiles else [norm_rgb]


def preprocess_crop(
    img_rgb: np.ndarray,
    input_size: int = 320,
    normalize_contrast: bool = True,
    assume_bgr: bool = False,
) -> np.ndarray:
    """Prepare an RGB text crop (optionally BGR) into an ImageNet-normalized NCHW float32 tensor."""
    if img_rgb.ndim == 2:
        rgb = cv2.cvtColor(img_rgb, cv2.COLOR_GRAY2RGB)
    elif img_rgb.shape[2] == 4:
        rgb = cv2.cvtColor(img_rgb, cv2.COLOR_BGRA2RGB if assume_bgr else cv2.COLOR_RGBA2RGB)
    elif assume_bgr:
        rgb = cv2.cvtColor(img_rgb, cv2.COLOR_BGR2RGB)
    else:
        rgb = img_rgb

    if normalize_contrast:
        rgb = normalize_crop_to_dark_on_white(rgb)

    # CutMax(1024) matching Storia-AI training preprocessing.
    if rgb.shape[0] > 1024:
        rgb = rgb[:1024, :, :]
    if rgb.shape[1] > 1024:
        rgb = rgb[:, :1024, :]

    # ResizeWithPad maintaining aspect ratio on white canvas.
    h, w = rgb.shape[:2]
    ratio = float(input_size) / float(max(h, w, 1))
    new_w = max(1, int(round(w * ratio)))
    new_h = max(1, int(round(h * ratio)))
    interp = cv2.INTER_CUBIC if ratio > 1.0 else cv2.INTER_AREA
    resized = cv2.resize(rgb, (new_w, new_h), interpolation=interp)

    delta_w = input_size - new_w
    delta_h = input_size - new_h
    top = delta_h // 2
    bottom = delta_h - top
    left = delta_w // 2
    right = delta_w - left
    padded = cv2.copyMakeBorder(
        resized,
        top,
        bottom,
        left,
        right,
        cv2.BORDER_CONSTANT,
        value=(255, 255, 255),
    )

    arr = padded.astype(np.float32) / 255.0
    arr = (arr - IMAGENET_MEAN) / IMAGENET_STD
    arr = np.transpose(arr, (2, 0, 1))
    return np.expand_dims(arr, axis=0).astype(np.float32)


def _extract_crops_with_script_info(
    img_rgb: np.ndarray,
    ocr_boxes,
    max_crops: int = 4,
) -> tuple[list[np.ndarray], int, int]:
    """Extract top text crops while counting Latin vs total alphabetic OCR characters."""
    if img_rgb is None or img_rgb.size == 0:
        return [], 0, 0
    img_h, img_w = img_rgb.shape[:2]
    candidates = []
    latin_chars = 0
    total_alpha_chars = 0

    if ocr_boxes:
        for item in ocr_boxes:
            text = ""
            if isinstance(item, (list, tuple)) and len(item) >= 2 and isinstance(item[0], (list, tuple, np.ndarray)):
                pts = item[0]
                if isinstance(item[1], (list, tuple)) and item[1]:
                    text = str(item[1][0] or "")
                elif isinstance(item[1], str):
                    text = item[1]
            else:
                pts = item

            box_latin = sum(1 for ch in text if "a" <= ch.lower() <= "z")
            box_alpha = sum(1 for ch in text if ch.isalpha())
            latin_chars += box_latin
            total_alpha_chars += box_alpha

            try:
                xs = [float(p[0]) for p in pts]
                ys = [float(p[1]) for p in pts]
            except Exception:
                continue
            x1 = max(0, int(math.floor(min(xs))) - 6)
            y1 = max(0, int(math.floor(min(ys))) - 6)
            x2 = min(img_w, int(math.ceil(max(xs))) + 6)
            y2 = min(img_h, int(math.ceil(max(ys))) + 6)
            cw = x2 - x1
            ch = y2 - y1
            if cw >= 20 and ch >= 12:
                candidates.append((box_latin > 0, cw * ch, x1, y1, x2, y2))

    # Prefer Latin-bearing boxes when Latin text exists on screen.
    candidates.sort(key=lambda c: (1 if c[0] else 0, c[1]), reverse=True)
    crops = [img_rgb[y1:y2, x1:x2] for (_has_lat, _a, x1, y1, x2, y2) in candidates[:max_crops]]
    return (crops if crops else [img_rgb]), latin_chars, total_alpha_chars


def extract_text_crops(img_rgb: np.ndarray, ocr_boxes, max_crops: int = 5) -> list[np.ndarray]:
    """Extract up to max_crops largest horizontal text regions for ensemble classification."""
    crops, _latin, _total = _extract_crops_with_script_info(img_rgb, ocr_boxes, max_crops=max_crops)
    return crops


def _classify_non_latin_visual_style(norm_crops: list[np.ndarray]) -> list[str]:
    """Fallback Google Font candidates for pure non-Latin screens using stroke contrast and density."""
    if not norm_crops:
        return ["Noto Sans", "Inter", "Open Sans", "Lato"]

    contrast_ratios = []
    ink_densities = []
    for crop in norm_crops:
        gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY) if crop.ndim == 3 else crop
        gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)).mean()
        gy = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)).mean()
        if gy > 1e-3:
            contrast_ratios.append(gx / gy)
        ink_densities.append(float((gray < 140).mean()))

    avg_contrast = float(np.mean(contrast_ratios)) if contrast_ratios else 1.0
    avg_ink = float(np.mean(ink_densities)) if ink_densities else 0.12

    if avg_contrast >= 1.28:
        return ["Noto Serif", "Lora", "Merriweather", "PT Serif"]
    if avg_ink >= 0.24:
        return ["Montserrat", "Plus Jakarta Sans", "Nunito", "Poppins"]
    return ["Noto Sans", "Inter", "Open Sans", "Lato"]


def _split_camel_case(name: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return " ".join(s.split())


def resolve_family_from_classname(classname: str, catalog_slug_map: dict[str, str] | None = None) -> str:
    """Resolve an ONNX classname like 'Montserrat-Bold' or 'AROneSans[ARRR,wght]' to a display family."""
    base = re.sub(r"\[.*$", "", str(classname or "")).strip()
    base = re.sub(r"\.(?:ttf|otf)$", "", base, flags=re.IGNORECASE)
    if "-" in base:
        base = base.split("-", 1)[0]
    slug = slugify_family(base)
    if catalog_slug_map and slug in catalog_slug_map:
        return catalog_slug_map[slug]
    return _split_camel_case(base) or base


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp_v = np.exp(shifted)
    return exp_v / np.sum(exp_v)


def run_auto_detect_on_capture(
    img_rgb: np.ndarray,
    ocr_boxes,
    target: str = "inpaint",
    target_lang: str | None = None,
) -> dict:
    """Run Storia-AI classification on normalized tiled RGB crops, verify target glyphs, and apply font."""
    global _busy
    lang = (target_lang or getattr(state, "target_lang", "tr") or "tr").strip().lower()
    norm_target = "box" if str(target).strip().lower() == "box" else "inpaint"

    with _state_lock:
        _busy = True

    try:
        # 1. Ensure classifier weights are available locally (on-demand).
        if not is_classifier_model_ready():
            _emit("fonts.auto_status", {
                "phase": "downloading_model",
                "armed": False,
                "target": norm_target,
                "percent": 0,
                "message": tr("msg_font_auto_downloading_model").format(pct=0),
            })
            _show_toast(tr("msg_font_auto_downloading_model").format(pct=0))

            def _on_prog(_fn: str, pct: int) -> None:
                _emit("fonts.auto_status", {
                    "phase": "downloading_model",
                    "armed": False,
                    "target": norm_target,
                    "percent": pct,
                    "message": tr("msg_font_auto_downloading_model").format(pct=pct),
                })

            if not ensure_classifier_model(progress_cb=_on_prog):
                err_msg = tr("msg_font_auto_failed")
                _emit("fonts.auto_status", {"phase": "error", "armed": False, "target": norm_target, "message": err_msg})
                _show_toast(err_msg)
                return {"ok": False, "reason": "model_download_failed"}

        # 2. Extract crops and detect whether screen text is predominantly Latin.
        _emit("fonts.auto_status", {
            "phase": "analyzing",
            "armed": False,
            "target": norm_target,
            "message": tr("msg_font_auto_analyzing"),
        })
        crops, latin_chars, total_alpha_chars = _extract_crops_with_script_info(img_rgb, ocr_boxes, max_crops=4)
        if not crops:
            raise RuntimeError("No valid text crops available for classification.")

        norm_crops = [normalize_crop_to_dark_on_white(c) for c in crops]
        is_pure_non_latin = (
            total_alpha_chars >= 4
            and latin_chars < 4
            and (float(latin_chars) / float(total_alpha_chars)) < 0.20
        )

        if is_pure_non_latin:
            # Storia-AI is trained on English text; fall back to visual stroke-contrast style matching.
            style_families = _classify_non_latin_visual_style(norm_crops)
            log_sys(
                f"[INFO] [Fonts] Non-Latin source detected ({latin_chars}/{total_alpha_chars} Latin chars); "
                f"using stroke-style candidates: {style_families}"
            )
            candidates = [(fam, 0.70 - i * 0.05) for i, fam in enumerate(style_families)]
        else:
            session, cfg, _mapping, input_name = _load_classifier_session()
            input_size = int(cfg.get("size") or 320)
            classnames = list(cfg.get("classnames") or [])
            if not classnames:
                raise RuntimeError("Classifier model_config.yaml contains no classnames.")

            probs_sum = np.zeros(len(classnames), dtype=np.float64)
            tile_count = 0
            for norm_crop in norm_crops:
                for tile in slice_crop_tiles(norm_crop):
                    tensor = preprocess_crop(tile, input_size=input_size, normalize_contrast=False, assume_bgr=False)
                    with getattr(state, "onnx_lock", threading.Lock()):
                        logits = session.run(None, {input_name: tensor})[0][0]
                    probs_sum += _softmax(np.asarray(logits, dtype=np.float64))
                    tile_count += 1
            if tile_count > 0:
                probs_sum /= float(tile_count)

            # 3. Collapse variant scores per family and filter by script, subset, and usability.
            catalog = get_google_fonts_catalog(force_refresh=False)
            slug_to_meta = {slugify_family(c["family"]): c for c in catalog}
            slug_to_family = {k: v["family"] for k, v in slug_to_meta.items()}

            family_scores: dict[str, float] = {}
            top_indices = np.argsort(probs_sum)[::-1][:400]
            for idx in top_indices:
                cls_name = classnames[int(idx)]
                prob = float(probs_sum[int(idx)])
                family = resolve_family_from_classname(cls_name, slug_to_family)
                if not family:
                    continue
                meta = slug_to_meta.get(slugify_family(family))
                if slug_to_meta and not is_usable_candidate_for_lang(meta, lang):
                    continue
                prev = family_scores.get(family, 0.0)
                if prob > prev:
                    family_scores[family] = prob

            ranked = sorted(family_scores.items(), key=lambda kv: kv[1], reverse=True)
            candidates = ranked[:40] if ranked else [(fam, 0.5) for fam in _classify_non_latin_visual_style(norm_crops)]

        installed_by_slug = {item["slug"]: item for item in list_installed_google_fonts()}

        # 4. Download / verify first candidate that genuinely covers the target language glyphs.
        chosen_family = None
        chosen_conf = 0.0
        for family, score in candidates:
            slug = slugify_family(family)
            _emit("fonts.auto_status", {
                "phase": "downloading_font",
                "armed": False,
                "target": norm_target,
                "family": family,
                "message": tr("msg_font_auto_downloading_font").format(font=family),
            })

            existing = installed_by_slug.get(slug)
            if existing and ttf_supports_language(existing["regular_path"], lang):
                # Mark as auto-discovered if it wasn't already.
                if existing.get("source") != "auto":
                    with _manifest_lock:
                        manifest = _load_raw_manifest()
                        if slug in manifest.get("fonts", {}):
                            manifest["fonts"][slug]["source"] = "auto"
                            _save_raw_manifest(manifest)
                    _emit("fonts.installed_changed", {"fonts": list_installed_google_fonts()})
                chosen_family = existing["family"]
                chosen_conf = score
                break

            res = download_google_font(family, source="auto", verify_lang=lang)
            if res.get("ok") and res.get("font"):
                chosen_family = res["font"]["family"]
                chosen_conf = score
                break

        if not chosen_family:
            err_msg = tr("msg_font_auto_failed")
            _emit("fonts.auto_status", {"phase": "error", "armed": False, "target": norm_target, "message": err_msg})
            _show_toast(err_msg)
            return {"ok": False, "reason": "no_compatible_font"}

        # 5. Apply winning font to the requested target and persist config.
        if norm_target == "box":
            state.box_overlay_font_family = chosen_family
        else:
            state.text_font_family = chosen_family
        config.save_config()

        _emit("fonts.config_changed", {"target": norm_target, "family": chosen_family})
        found_msg = tr("msg_font_auto_found").format(font=chosen_family, pct=round(chosen_conf * 100.0))
        _emit("fonts.auto_status", {
            "phase": "completed",
            "armed": False,
            "target": norm_target,
            "family": chosen_family,
            "confidence": round(chosen_conf, 4),
            "lang_verified": True,
            "message": found_msg,
        })
        _show_toast(found_msg)
        log_sys(f"[INFO] [Fonts] Auto-detected font '{chosen_family}' (conf={chosen_conf:.3f}, target={norm_target}, lang={lang}).")
        return {"ok": True, "family": chosen_family, "confidence": round(chosen_conf, 4), "target": norm_target}
    except Exception as exc:
        log_sys(f"[ERROR] [Fonts] Auto font detection failed: {exc}")
        err_msg = tr("msg_font_auto_failed")
        _emit("fonts.auto_status", {"phase": "error", "armed": False, "target": norm_target, "message": err_msg})
        _show_toast(err_msg)
        return {"ok": False, "reason": str(exc)}
    finally:
        with _state_lock:
            _busy = False
