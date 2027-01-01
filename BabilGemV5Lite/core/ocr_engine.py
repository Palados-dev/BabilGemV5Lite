import time

def _is_box_overlay_route(force_box=False):
    import state
    if not getattr(state, "box_overlay_enabled", True):
        return False
    if getattr(state, "live_inpaint_mode", False):
        return False
    if (getattr(state, "lunahook_mode", False) or getattr(state, "textractor_mode", False)) and getattr(state, "lunahook_render_mode", "box") == "inpaint" and not force_box:
        return False
    return bool(
        force_box
        or getattr(state, "live_subtitle_mode", False)
        or getattr(state, "is_box_translate", False)
        or not getattr(state, "use_cv2_inpaint", True)
    )


def _resolve_latest_box_text():
    import state
    last_tr = getattr(state, "last_turkish_translation", "")
    if not last_tr:
        cached_data = getattr(state, "last_live_translation_data", None)
        if cached_data and isinstance(cached_data, tuple) and len(cached_data) > 1:
            if isinstance(cached_data[1], str):
                last_tr = cached_data[1]
            elif isinstance(cached_data[1], list) and cached_data[1]:
                last_tr = " ".join(str(x) for x in cached_data[1] if x)
    if not last_tr:
        last_tr = getattr(state, "last_translated_text", "")
    return str(last_tr or "").strip()


def _route_show_overlay(img, force_box=False, trans_color="#fe01fe", custom_geom=None):
    import state
    if _is_box_overlay_route(force_box=force_box):
        last_tr = _resolve_latest_box_text()
        if last_tr:
            try:
                from core.box_overlay_service import get_box_overlay_service
                svc = get_box_overlay_service()
                svc.sync_config()
                svc.show_text(
                    last_tr,
                    source_text=getattr(state, "last_raw_ocr_text", ""),
                    entry_id=getattr(state, "trans_counter", 0),
                )
            except Exception:
                pass
        if getattr(state, "out_instance", None):
            try:
                state.out_instance.hide()
            except Exception:
                pass
        if getattr(state, "luna_out_instance", None):
            try:
                state.luna_out_instance.hide_overlay()
            except Exception:
                pass
        return

    if getattr(state, "out_instance", None):
        try:
            state.out_instance.show(img, force_box=force_box, trans_color=trans_color, custom_geom=custom_geom)
            if force_box and getattr(state, "luna_out_instance", None):
                state.luna_out_instance.hide_overlay()
        except Exception:
            pass


def _route_hide_overlay():
    import state
    state.lunahook_inpaint_visible = False
    state.lunahook_box_visible = False
    box_svc = getattr(state, "box_overlay_instance", None)
    if box_svc is not None:
        try:
            if hasattr(box_svc, "is_running") and box_svc.is_running():
                box_svc.hide()
        except Exception:
            pass
    if getattr(state, "out_instance", None):
        try:
            if hasattr(state.out_instance, "hide_overlay"):
                state.out_instance.hide_overlay()
            else:
                state.out_instance.hide()
        except Exception:
            pass
    if getattr(state, "luna_out_instance", None):
        try:
            state.luna_out_instance.hide_overlay()
        except Exception:
            pass


def _route_show_placeholder():
    import state
    if getattr(state, "box_overlay_enabled", True):
        try:
            from core.box_overlay_service import get_box_overlay_service
            get_box_overlay_service().show_preview()
            return
        except Exception:
            pass
    if getattr(state, "out_instance", None):
        try:
            state.out_instance.show_placeholder()
        except Exception:
            pass

import threading
lunahook_render_lock = threading.RLock()
import numpy as np
import cv2
import textwrap
import re
import difflib
from PIL import Image, ImageDraw, ImageFont, ImageChops
from core.capture import (
    capture_screen,
    get_last_capture_backend,
    is_foreground_fullscreen,
    mark_foreground_needs_dxgi,
    _is_frame_blank,
)
from rapidocr_onnxruntime import RapidOCR

def get_font_name_for_lang(lang_code, is_bold=True):
    lang = lang_code.lower()
    if lang == "ja":
        return "msgothic.ttc"
    elif lang == "ko":
        return "malgun.ttf"
    elif lang in ["zh-cn", "zh-tw", "zh"]:
        return "msyh.ttc"
    else:
        return "arialbd.ttf" if is_bold else "arial.ttf"

def is_box_inside_envelopes(box_pts, envelopes):
    if not envelopes:
        return False
    bx1 = min(p[0] for p in box_pts)
    by1 = min(p[1] for p in box_pts)
    bx2 = max(p[0] for p in box_pts)
    by2 = max(p[1] for p in box_pts)
    box_area = max(1, (bx2 - bx1) * (by2 - by1))
    
    for ex1, ey1, ex2, ey2 in envelopes:
        ox1 = max(bx1, ex1)
        oy1 = max(by1, ey1)
        ox2 = min(bx2, ex2)
        oy2 = min(by2, ey2)
        if ox2 > ox1 and oy2 > oy1:
            overlap_area = (ox2 - ox1) * (oy2 - oy1)
            if (overlap_area / box_area) > 0.50:
                return True
    return False

import onnxruntime as ort
_original_init = ort.InferenceSession.__init__
def _new_init(self, path_or_bytes, sess_options=None, providers=None, provider_options=None, **kwargs):
    # Preserve explicit offline CPU sessions (e.g., ONNX graph constant-folding to disk).
    opt_path = getattr(sess_options, "optimized_model_filepath", "") if sess_options is not None else ""
    is_explicit_cpu_opt = bool(opt_path) and providers == ["CPUExecutionProvider"]
    if not is_explicit_cpu_opt:
        # Overriding RapidOCR's default CPU request to inject DirectML GPU support
        providers = ['DmlExecutionProvider', 'CPUExecutionProvider']
    if sess_options is None:
        sess_options = ort.SessionOptions()
    sess_options.add_session_config_entry('session.intra_op.allow_spinning', '0')
    sess_options.add_session_config_entry('session.inter_op.allow_spinning', '0')
    # DirectML requires sequential execution and disabled mem pattern to prevent 0xC0000005 crashes.
    sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    sess_options.enable_mem_pattern = False
    sess_options.enable_cpu_mem_arena = False
    _original_init(self, path_or_bytes, sess_options, providers, provider_options, **kwargs)
ort.InferenceSession.__init__ = _new_init

import state
from core.text_utils import group_text_lines, apply_smart_bg_filter
from core.translation import google_js_translate, start_google, format_bracket_batch, parse_bracket_batch, translate_batch
from core.local_llm_engine import is_local_engine_code
from core.quickmt_engine import is_quickmt_engine_code
from core.logger import log_sys, log_ocr, log_trans

from core.window_utils import is_vn_active

def perform_ocr(img_np):
    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        return ocr.ocr(img_np, cls=False)

_TRANSLATION_ERROR_PREFIXES = ("[Sistem]", "[System]", "[Local AI Error", "[Yerel AI Hatası", "[QuickMT Error")


def _is_valid_translation_text(val):
    """Returns True when val is non-empty and not an error banner."""
    return bool(val) and not any(val.startswith(p) for p in _TRANSLATION_ERROR_PREFIXES)


def _translate_text_groups(group_texts, nl_replacement=" "):
    """Translates OCR text groups via single-query or local/remote batch pipeline."""
    active_eng = getattr(state, "translation_engine", "")
    is_local = is_local_engine_code(active_eng) or is_quickmt_engine_code(active_eng)

    if len(group_texts) == 1:
        full_query = group_texts[0].strip()
        raw_out = google_js_translate(full_query)
        translated_full = str(raw_out).replace("\\n", nl_replacement).strip() if raw_out else ""
        if _is_valid_translation_text(translated_full):
            state.live_translation_success = True
            state.last_turkish_translation = translated_full
            return [translated_full]
        state.live_translation_success = False
        state.last_turkish_translation = ""
        return []

    if is_local:
        batch_res = translate_batch(group_texts) or []
        blocks = [
            str(tb).replace("\\n", nl_replacement).strip() if tb else ""
            for tb in batch_res
        ]
        cleaned_blocks = [tb if _is_valid_translation_text(tb) else "" for tb in blocks]
        valid_blocks = [tb for tb in cleaned_blocks if tb]
        if valid_blocks:
            state.live_translation_success = True
            state.last_turkish_translation = " ".join(valid_blocks)
            return cleaned_blocks
        state.live_translation_success = False
        state.last_turkish_translation = ""
        return []

    full_query = format_bracket_batch(group_texts)
    raw_out = google_js_translate(full_query)
    translated_full = str(raw_out).replace("\\n", "\n") if raw_out else ""
    if _is_valid_translation_text(translated_full):
        state.live_translation_success = True
        blocks = parse_bracket_batch(translated_full, len(group_texts), group_texts)
        state.last_turkish_translation = " ".join([tb.strip() for tb in blocks if tb.strip()])
        return blocks
    state.live_translation_success = False
    state.last_turkish_translation = ""
    return []


def toggle_ocr_engine():
    import config
    current_tier = getattr(state, "ocr_model_tier", "medium").lower()
    next_map = {"medium": "small", "small": "tiny", "tiny": "medium"}
    new_tier = next_map.get(current_tier, "medium")
    
    state.ocr_model_tier = new_tier
    _release_rapidocr_instance()
    config.save_config()
    
    from locales import tr
    tier_names = {
        "medium": tr("ocr_medium"),
        "small": tr("ocr_small"),
        "tiny": tr("ocr_tiny")
    }
    msg = tier_names.get(new_tier, new_tier.upper())
    log_sys(f"[INFO] [Engine] Active OCR Model changed: {msg}")
    if state.overlay_instance:
        state.ui_queue.put(lambda: state.overlay_instance.show_message(f"OCR: {msg}"))
    if state.app_instance and hasattr(state.app_instance, "refresh_ocr_engine_ui"):
        state.ui_queue.put(lambda: state.app_instance.refresh_ocr_engine_ui())

def _normalize_lama_channels(inpainted_crop, frame_shape):
    """Aligns LaMa output channels to match the target frame channel count."""
    if len(frame_shape) == 3 and len(inpainted_crop.shape) == 2:
        return cv2.cvtColor(inpainted_crop, cv2.COLOR_GRAY2BGR)
    if len(frame_shape) == 3 and inpainted_crop.shape[2] != frame_shape[2]:
        if frame_shape[2] == 3 and inpainted_crop.shape[2] == 4:
            return cv2.cvtColor(inpainted_crop, cv2.COLOR_BGRA2BGR)
        if frame_shape[2] == 4 and inpainted_crop.shape[2] == 3:
            return cv2.cvtColor(inpainted_crop, cv2.COLOR_BGR2BGRA)
    return inpainted_crop


def _apply_lama_crop(cleaned, blurred_alpha, remaining_mask, tile, inpainted_crop):
    """Composites one LaMa crop back into its tile core using the tight 3x3 feather."""
    if inpainted_crop is None or inpainted_crop.size == 0:
        return
    tx1, ty1, tx2, ty2 = tile["core"]
    cx1, cy1, cx2, cy2 = tile["crop"]
    w_crop, h_crop = cx2 - cx1, cy2 - cy1
    if inpainted_crop.shape[:2] != (h_crop, w_crop):
        inpainted_crop = cv2.resize(inpainted_crop, (w_crop, h_crop), interpolation=cv2.INTER_LANCZOS4)
    inpainted_crop = _normalize_lama_channels(inpainted_crop, cleaned.shape)

    ox1, oy1 = tx1 - cx1, ty1 - cy1
    ox2, oy2 = tx2 - cx1, ty2 - cy1
    core_pred = inpainted_crop[oy1:oy2, ox1:ox2].astype(np.float32)
    core_orig = cleaned[ty1:ty2, tx1:tx2].astype(np.float32)
    alpha = blurred_alpha[ty1:ty2, tx1:tx2]
    if len(core_orig.shape) == 3:
        alpha = np.expand_dims(alpha, axis=-1)

    cleaned[ty1:ty2, tx1:tx2] = (core_pred * alpha + core_orig * (1.0 - alpha)).astype(np.uint8)
    remaining_mask[ty1:ty2, tx1:tx2] = 0


def _pack_and_run_lama_wave(cleaned, blurred_alpha, remaining_mask, wave_tiles, onnx_lock):
    """Packs independent native-resolution crops into 512x512 atlases to minimize GPU calls."""
    guard = 4
    max_packable = 512 - 2 * guard
    context_pad = 32
    prepared = []
    for tx1, ty1, tx2, ty2 in wave_tiles:
        if cv2.countNonZero(remaining_mask[ty1:ty2, tx1:tx2]) == 0:
            continue
        tw, th = tx2 - tx1, ty2 - ty1
        pad_x = min(context_pad, max(0, (max_packable - tw) // 2))
        pad_y = min(context_pad, max(0, (max_packable - th) // 2))
        cx1 = max(0, tx1 - pad_x)
        cy1 = max(0, ty1 - pad_y)
        cx2 = min(cleaned.shape[1], tx2 + pad_x)
        cy2 = min(cleaned.shape[0], ty2 + pad_y)
        prepared.append({
            "core": (tx1, ty1, tx2, ty2),
            "crop": (cx1, cy1, cx2, cy2),
            "img": cleaned[cy1:cy2, cx1:cx2],
            "mask": remaining_mask[cy1:cy2, cx1:cx2],
            "cw": cx2 - cx1,
            "ch": cy2 - cy1,
        })

    if not prepared:
        return

    # Run crops too large for a guarded 512x512 atlas slot (>504px) directly
    packable = []
    for item in prepared:
        if item["cw"] > max_packable or item["ch"] > max_packable:
            with onnx_lock:
                out = state.lama_inpaint(item["img"], item["mask"])
            _apply_lama_crop(cleaned, blurred_alpha, remaining_mask, item, out)
        else:
            packable.append(item)

    if not packable:
        return

    # Shelf bin-pack independent items onto 512x512 canvases with a 4px replicated guard rim
    guard = 4
    packable.sort(key=lambda it: it["ch"], reverse=True)
    atlases = []
    curr_slots = []
    ax = 0
    ay = 0
    row_h = 0

    for item in packable:
        sw = item["cw"] + 2 * guard
        sh = item["ch"] + 2 * guard
        if ax + sw > 512:
            ax = 0
            ay += row_h
            row_h = 0
        if ay + sh > 512:
            atlases.append(curr_slots)
            curr_slots = []
            ax = 0
            ay = 0
            row_h = 0
        curr_slots.append((ax, ay, item))
        ax += sw
        row_h = max(row_h, sh)
    if curr_slots:
        atlases.append(curr_slots)

    for slots in atlases:
        if len(slots) == 1:
            item = slots[0][2]
            with onnx_lock:
                out = state.lama_inpaint(item["img"], item["mask"])
            _apply_lama_crop(cleaned, blurred_alpha, remaining_mask, item, out)
            continue

        bg_color = np.mean(slots[0][2]["img"], axis=(0, 1)).astype(np.uint8) if cleaned.ndim == 3 else int(np.mean(slots[0][2]["img"]))
        if cleaned.ndim == 3:
            atlas_img = np.broadcast_to(bg_color, (512, 512, cleaned.shape[2])).copy()
        else:
            atlas_img = np.full((512, 512), bg_color, dtype=np.uint8)
        atlas_mask = np.zeros((512, 512), dtype=np.uint8)

        for sx, sy, item in slots:
            cw, ch = item["cw"], item["ch"]
            bordered = cv2.copyMakeBorder(item["img"], guard, guard, guard, guard, cv2.BORDER_REPLICATE)
            atlas_img[sy:sy + ch + 2 * guard, sx:sx + cw + 2 * guard] = bordered
            atlas_mask[sy + guard:sy + guard + ch, sx + guard:sx + guard + cw] = item["mask"]

        with onnx_lock:
            out_atlas = state.lama_inpaint(atlas_img, atlas_mask)

        if out_atlas is None or out_atlas.size == 0:
            continue
        if out_atlas.shape[:2] != (512, 512):
            out_atlas = cv2.resize(out_atlas, (512, 512), interpolation=cv2.INTER_LANCZOS4)

        for sx, sy, item in slots:
            cw, ch = item["cw"], item["ch"]
            crop_out = out_atlas[sy + guard:sy + guard + ch, sx + guard:sx + guard + cw]
            _apply_lama_crop(cleaned, blurred_alpha, remaining_mask, item, crop_out)


def _merge_lama_paragraph_rects(raw_rects):
    """Iteratively merges nearby line/word boxes into coherent paragraph blocks for LaMa tiling."""
    merged_rects = [list(r) for r in raw_rects]
    changed = True
    while changed:
        changed = False
        next_rects = []
        for rect in merged_rects:
            rx1, ry1, rx2, ry2 = rect
            rw, rh = rx2 - rx1, ry2 - ry1
            merged = False
            for idx, m in enumerate(next_rects):
                mx1, my1, mx2, my2 = m
                mw, mh = mx2 - mx1, my2 - my1
                gap_x = max(0, max(rx1 - mx2, mx1 - rx2))
                gap_y = max(0, max(ry1 - my2, my1 - ry2))
                if gap_x <= 28 and gap_y <= 28:
                    overlap_x = max(0, min(mx2, rx2) - max(mx1, rx1))
                    overlap_y = max(0, min(my2, ry2) - max(my1, ry1))
                    area_sum = (mw * mh) + (rw * rh)
                    ux1, uy1 = min(mx1, rx1), min(my1, ry1)
                    ux2, uy2 = max(mx2, rx2), max(my2, ry2)
                    area_union = (ux2 - ux1) * (uy2 - uy1)
                    if (
                        overlap_x >= min(mw, rw) * 0.25
                        or overlap_y >= min(mh, rh) * 0.25
                        or area_union <= max(area_sum * 1.8, 65536)
                    ):
                        next_rects[idx] = [ux1, uy1, ux2, uy2]
                        merged = True
                        changed = True
                        break
            if not merged:
                next_rects.append([rx1, ry1, rx2, ry2])
        merged_rects = next_rects
    return merged_rects


def _inpaint_lama_tiles(frame, full_mask):
    """
    Runs LaMa on 1:1 native-resolution context tiles (<= 512x512 each) packed into
    shared 512x512 atlases to minimize GPU calls while preserving sharp surroundings.
    """
    cleaned = frame.copy()
    img_h, img_w = frame.shape[:2]

    kernel_group = cv2.getStructuringElement(cv2.MORPH_RECT, (16, 8))
    group_mask = cv2.dilate(full_mask, kernel_group, iterations=1)
    contours, _ = cv2.findContours(group_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    padding = 8
    raw_rects = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        x1 = max(0, x - padding)
        y1 = max(0, y - padding)
        x2 = min(img_w, x + w + padding)
        y2 = min(img_h, y + h + padding)
        if (x2 - x1) >= 5 and (y2 - y1) >= 5:
            raw_rects.append([x1, y1, x2, y2])

    merged_rects = _merge_lama_paragraph_rects(raw_rects)

    # Precompute an outward-only 3x3 feather mask globally to keep masked interiors 100% replaced
    from core.text_mask import compute_outward_feather_alpha
    blurred_alpha = compute_outward_feather_alpha(full_mask)
    remaining_mask = full_mask.copy()
    onnx_lock = getattr(state, "onnx_lock", __import__("contextlib").nullcontext())

    # Split large paragraphs into balanced tiles and schedule 4-color checkerboard waves
    # so non-adjacent tiles pack into shared atlases while seams inherit cleaned context
    single_axis_limit = 480
    split_tile_span = 440
    rect_wave_queues = []
    for x1, y1, x2, y2 in merged_rects:
        box_w, box_h = x2 - x1, y2 - y1
        if box_w < 5 or box_h < 5:
            continue
        if box_w <= single_axis_limit:
            xs = [(x1, x2)]
        else:
            nx = (box_w + split_tile_span - 1) // split_tile_span
            xs = [(x1 + (i * box_w) // nx, x1 + ((i + 1) * box_w) // nx) for i in range(nx)]

        if box_h <= single_axis_limit:
            ys = [(y1, y2)]
        else:
            ny = (box_h + split_tile_span - 1) // split_tile_span
            ys = [(y1 + (i * box_h) // ny, y1 + ((i + 1) * box_h) // ny) for i in range(ny)]

        parity_buckets = {(0, 0): [], (0, 1): [], (1, 0): [], (1, 1): []}
        for r, (ty1, ty2) in enumerate(ys):
            for c, (tx1, tx2) in enumerate(xs):
                parity_buckets[(r % 2, c % 2)].append((tx1, ty1, tx2, ty2))

        batches = [
            parity_buckets[key]
            for key in ((0, 0), (0, 1), (1, 0), (1, 1))
            if parity_buckets[key]
        ]
        if batches:
            rect_wave_queues.append(batches)

    pending = [q for q in rect_wave_queues if q]
    while pending:
        wave = []
        next_pending = []
        for q in pending:
            cand_tiles = q[0]
            overlaps_wave = any(
                not (cx2 <= wx1 or wx2 <= cx1 or cy2 <= wy1 or wy2 <= cy1)
                for cx1, cy1, cx2, cy2 in cand_tiles
                for wx1, wy1, wx2, wy2 in wave
            )
            if overlaps_wave:
                next_pending.append(q)
            else:
                wave.extend(cand_tiles)
                if len(q) > 1:
                    next_pending.append(q[1:])
        if wave:
            _pack_and_run_lama_wave(cleaned, blurred_alpha, remaining_mask, wave, onnx_lock)
        pending = next_pending

    return cleaned


def perform_inpaint(frame, current_mask):
    """
    Performs image inpainting using AOT-GAN (DirectML), LaMa (DirectML),
    or fast OpenCV Telea (CPU) based on state.inpaint_engine.
    """
    if current_mask is None or current_mask.size == 0 or np.count_nonzero(current_mask) == 0:
        return frame.copy()

    # Use tightly contoured mask without redundant global dilation
    dilated_full_mask = current_mask

    engine = getattr(state, "inpaint_engine", "manga_aot")

    # 1. AI AOT-GAN Inpainting (DirectML GPU - ~110ms)
    if engine == "manga_aot":
        if getattr(state, "manga_aot", None) is None and not getattr(state, "manga_aot_loading", False):
            import core.manga_aot_utils as manga_aot_utils
            manga_aot_utils.load_manga_aot()

        if getattr(state, "manga_aot", None) is not None and not getattr(state, "manga_aot_loading", False):
            try:
                cleaned = frame.copy()
                
                # Group nearby words with a compact kernel strictly within line bounds
                kernel_group = cv2.getStructuringElement(cv2.MORPH_RECT, (12, 6))
                group_mask = cv2.dilate(dilated_full_mask, kernel_group, iterations=1)

                contours, _ = cv2.findContours(group_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

                # Collect padded bounding boxes and coalesce overlapping or adjacent ones
                padding = 16
                img_h, img_w = frame.shape[:2]
                raw_rects = []
                for cnt in contours:
                    x, y, w, h = cv2.boundingRect(cnt)
                    x1 = max(0, x - padding)
                    y1 = max(0, y - padding)
                    x2 = min(img_w, x + w + padding)
                    y2 = min(img_h, y + h + padding)
                    if (x2 - x1) >= 5 and (y2 - y1) >= 5:
                        raw_rects.append([x1, y1, x2, y2])

                merged_rects = []
                for rect in raw_rects:
                    rx1, ry1, rx2, ry2 = rect
                    merged = False
                    for idx, m in enumerate(merged_rects):
                        mx1, my1, mx2, my2 = m
                        gap_x = max(0, max(rx1 - mx2, mx1 - rx2))
                        gap_y = max(0, max(ry1 - my2, my1 - my2))
                        if gap_x <= 16 and gap_y <= 6:
                            ux1, uy1 = min(mx1, rx1), min(my1, ry1)
                            ux2, uy2 = max(mx2, rx2), max(my2, ry2)
                            area_sum = ((mx2 - mx1) * (my2 - my1)) + ((rx2 - rx1) * (ry2 - ry1))
                            area_union = (ux2 - ux1) * (uy2 - uy1)
                            if area_union <= max(area_sum * 1.6, 65536):
                                merged_rects[idx] = [ux1, uy1, ux2, uy2]
                                merged = True
                                break
                    if not merged:
                        merged_rects.append(rect)

                for x1, y1, x2, y2 in merged_rects:
                    if (x2 - x1) >= 5 and (y2 - y1) >= 5:
                        crop_img = cleaned[y1:y2, x1:x2]
                        crop_mask = dilated_full_mask[y1:y2, x1:x2]
                        
                        if cv2.countNonZero(crop_mask) == 0:
                            continue
                            
                        with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
                            inpainted_crop = state.manga_aot(crop_img, crop_mask)
                        
                        if inpainted_crop is not None and inpainted_crop.size > 0:
                            h_crop, w_crop = crop_img.shape[:2]
                            if inpainted_crop.shape[:2] != (h_crop, w_crop):
                                inpainted_crop = cv2.resize(inpainted_crop, (w_crop, h_crop))
                            
                            if len(frame.shape) == 3 and len(inpainted_crop.shape) == 2:
                                inpainted_crop = cv2.cvtColor(inpainted_crop, cv2.COLOR_GRAY2BGR)
                            elif len(frame.shape) == 3 and inpainted_crop.shape[2] != frame.shape[2]:
                                if frame.shape[2] == 3 and inpainted_crop.shape[2] == 4:
                                    inpainted_crop = cv2.cvtColor(inpainted_crop, cv2.COLOR_BGRA2BGR)
                                elif frame.shape[2] == 4 and inpainted_crop.shape[2] == 3:
                                    inpainted_crop = cv2.cvtColor(inpainted_crop, cv2.COLOR_BGR2BGRA)

                            # Ramp only interior crop edges; keep frame-touching borders at 1.0 to prevent original text bleed
                            ramp_top = np.arange(h_crop, dtype=np.float32).clip(0, 10) / 10.0 if y1 > 0 else np.ones(h_crop, dtype=np.float32)
                            ramp_bot = np.arange(h_crop, dtype=np.float32)[::-1].clip(0, 10) / 10.0 if y2 < img_h else np.ones(h_crop, dtype=np.float32)
                            ramp_left = np.arange(w_crop, dtype=np.float32).clip(0, 10) / 10.0 if x1 > 0 else np.ones(w_crop, dtype=np.float32)
                            ramp_right = np.arange(w_crop, dtype=np.float32)[::-1].clip(0, 10) / 10.0 if x2 < img_w else np.ones(w_crop, dtype=np.float32)
                            edge_alpha = np.outer(np.minimum(ramp_top, ramp_bot), np.minimum(ramp_left, ramp_right))

                            from core.text_mask import compute_outward_feather_alpha
                            smooth_mask = compute_outward_feather_alpha(crop_mask)
                            
                            if len(crop_img.shape) == 3:
                                edge_alpha = np.expand_dims(edge_alpha, axis=-1)
                                smooth_mask = np.expand_dims(smooth_mask, axis=-1)

                            final_alpha = smooth_mask * edge_alpha

                            blended_crop = (inpainted_crop.astype(np.float32) * final_alpha + 
                                            crop_img.astype(np.float32) * (1.0 - final_alpha)).astype(np.uint8)

                            cleaned[y1:y2, x1:x2] = blended_crop
                            
                return cleaned
            except Exception as e:
                log_sys(f"[ERROR] [AOT-GAN] Inpainting failed: {e}")

    # 1b. AI LaMa Inpainting (DirectML GPU - 1:1 native 512x512 tiles with tight 3x3 feather)
    elif engine == "lama":
        if getattr(state, "lama_inpaint", None) is None and not getattr(state, "lama_loading", False):
            import core.lama_utils as lama_utils
            lama_utils.load_lama()

        if getattr(state, "lama_inpaint", None) is not None and not getattr(state, "lama_loading", False):
            try:
                return _inpaint_lama_tiles(frame, dilated_full_mask)
            except Exception as e:
                log_sys(f"[ERROR] [LaMa] Inpainting failed: {e}")

    # 2. Fast OpenCV Telea Inpainting (CPU - Disjoint Merged Bounding-Box Cropped)
    from core.text_mask import inpaint_cv2_anti_poison
    try:
        cleaned = frame.copy()
        img_h, img_w = frame.shape[:2]

        # Group nearby text boxes/words with compact kernel
        kernel_group = cv2.getStructuringElement(cv2.MORPH_RECT, (12, 6))
        group_mask = cv2.dilate(dilated_full_mask, kernel_group, iterations=1)
        contours, _ = cv2.findContours(group_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        # padding=12 ensures clean background sampling around glyph borders
        padding = 12
        raw_rects = []
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            x1 = max(0, x - padding)
            y1 = max(0, y - padding)
            x2 = min(img_w, x + w + padding)
            y2 = min(img_h, y + h + padding)
            if (x2 - x1) >= 5 and (y2 - y1) >= 5:
                raw_rects.append([x1, y1, x2, y2])

        # Merge overlapping or touching padded rects so adjacent lines never clip outlines
        merged_rects = raw_rects
        changed = True
        while changed:
            changed = False
            next_rects = []
            for rx1, ry1, rx2, ry2 in merged_rects:
                did_merge = False
                for idx, (mx1, my1, mx2, my2) in enumerate(next_rects):
                    if rx1 <= mx2 and mx1 <= rx2 and ry1 <= my2 and my1 <= ry2:
                        next_rects[idx] = [min(mx1, rx1), min(my1, ry1), max(mx2, rx2), max(my2, ry2)]
                        did_merge = True
                        changed = True
                        break
                if not did_merge:
                    next_rects.append([rx1, ry1, rx2, ry2])
            merged_rects = next_rects

        for x1, y1, x2, y2 in merged_rects:
            if (x2 - x1) >= 5 and (y2 - y1) >= 5:
                crop_img = np.ascontiguousarray(cleaned[y1:y2, x1:x2])
                crop_mask = np.ascontiguousarray(dilated_full_mask[y1:y2, x1:x2])

                if cv2.countNonZero(crop_mask) == 0:
                    continue

                cleaned[y1:y2, x1:x2] = inpaint_cv2_anti_poison(crop_img, crop_mask, radius=4)

        return cleaned
    except Exception as e:
        log_sys(f"[ERROR] [CV2 Inpaint] Cropped inpaint failed: {e}")
        return inpaint_cv2_anti_poison(
            np.ascontiguousarray(frame),
            np.ascontiguousarray(dilated_full_mask),
            radius=4,
        )


def create_text_mask(img, text_groups, is_only_dots=False):
    """Delegates text stroke and halo mask generation to core.text_mask.build_text_mask."""
    from core.text_mask import build_text_mask
    return build_text_mask(img, text_groups, is_only_dots=is_only_dots)


def _process_words_for_learning(text, force=False):
    if not force and not (getattr(state, "word_learning_enabled", False) or getattr(state, "in_game_word_translate", False)):
        return

    # Skip re-processing only when text is unchanged and word_pool is already populated.
    if text and text == getattr(state, "last_learned_text", None) and getattr(state, "word_pool", None):
        return

    from core.input_sim import (
        _normalize_key_name,
        _normalize_tr_chars,
        sync_typing_buffer_for_word_pool,
    )

    new_unique = []
    new_map = {}
    if text:
        raw_tokens = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)*", text, re.UNICODE)
        word_pool = []
        for raw_tok in raw_tokens:
            tok = raw_tok.replace("’", "'")
            if len(tok) < 2:
                continue
            variants = [tok]
            if "'" in tok:
                variants.append(tok.replace("'", ""))
                base = tok.split("'")[0]
                if len(base) >= 2:
                    variants.append(base)

            for v in variants:
                w_lower = _normalize_key_name(v)
                if w_lower.isascii() and w_lower.isalpha():
                    if w_lower not in new_map:
                        new_map[w_lower] = tok
                        word_pool.append(w_lower)
                else:
                    norm_clean = "".join(c for c in _normalize_tr_chars(v) if c.isalpha())
                    if norm_clean and len(norm_clean) >= 2 and norm_clean.isascii():
                        if norm_clean not in new_map:
                            new_map[norm_clean] = tok
                            word_pool.append(norm_clean)
                    if w_lower not in new_map and len(w_lower) >= 2:
                        new_map[w_lower] = tok
                        word_pool.append(w_lower)

        if word_pool:
            new_unique = list(dict.fromkeys(word_pool))
        else:
            new_map = {}

    # Preserve typing buffer when OCR punctuation/cursor flicker yields the same word set.
    if text and set(new_unique) == set(getattr(state, "word_pool", [])):
        state.last_learned_text = text
        state.word_map = new_map
        return

    state.last_learned_text = text or ""
    state.word_pool = new_unique
    state.word_map = new_map

    try:
        sync_typing_buffer_for_word_pool(new_unique, new_map)
    except Exception:
        pass

_ocr_instance = None
_current_rapidocr_lang = None
_current_ocr_tier = None


def _release_rapidocr_instance():
    """Releases RapidOCR ONNX sessions and resets cached language/tier state."""
    global _ocr_instance, _current_rapidocr_lang, _current_ocr_tier
    import gc

    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        inst = _ocr_instance
        if inst is not None:
            for comp_name in ("text_det", "text_rec", "text_cls"):
                comp = getattr(inst, comp_name, None)
                if comp is None:
                    continue
                for holder_name in ("infer", "session"):
                    holder = getattr(comp, holder_name, None)
                    if holder is not None and hasattr(holder, "session"):
                        try:
                            holder.session = None
                        except Exception:
                            pass
                if hasattr(comp, "session"):
                    try:
                        comp.session = None
                    except Exception:
                        pass
        _ocr_instance = None
        _current_rapidocr_lang = None
        _current_ocr_tier = None
        gc.collect()


def unload_inpaint_models_only():
    """Releases AI inpainting ONNX sessions (AOT-GAN and LaMa) without unloading RapidOCR."""
    import gc

    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        m_aot = getattr(state, "manga_aot", None)
        if m_aot is not None:
            try:
                if hasattr(m_aot, "sess"):
                    m_aot.sess = None
                if hasattr(m_aot, "enabled"):
                    m_aot.enabled = False
            except Exception:
                pass
            state.manga_aot = None
        state.manga_aot_loading = False

        m_lama = getattr(state, "lama_inpaint", None)
        if m_lama is not None:
            try:
                if hasattr(m_lama, "sess"):
                    m_lama.sess = None
                if hasattr(m_lama, "enabled"):
                    m_lama.enabled = False
            except Exception:
                pass
            state.lama_inpaint = None
        state.lama_loading = False

        gc.collect()


def get_rapidocr_instance():
    global _ocr_instance, _current_rapidocr_lang, _current_ocr_tier
    req_lang = getattr(state, "source_lang", "en")
    req_tier = getattr(state, "ocr_model_tier", "medium").lower()
    
    if _ocr_instance is None or _current_rapidocr_lang != req_lang or _current_ocr_tier != req_tier:
        if _ocr_instance is not None:
            _release_rapidocr_instance()
        import os
        from rapidocr_onnxruntime import RapidOCR
        from core.logger import log_sys
        
        from config import get_writable_dir
        base_dir = get_writable_dir()
        if not os.path.exists(os.path.join(base_dir, "models")):
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        det_v6_path = os.path.join(base_dir, "models", f"PP-OCRv6_{req_tier}_det_infer.onnx")
        rec_v6_path = os.path.join(base_dir, "models", f"PP-OCRv6_{req_tier}_rec_infer.onnx")
        if req_tier == "tiny":
            keys_v6_path = os.path.join(base_dir, "models", "PP-OCRv6_tiny_keys.txt")
        else:
            keys_v6_path = os.path.join(base_dir, "models", "PP-OCRv6_keys.txt")
        
        # Priority 1: Language-specific custom model in models/ folder
        lang_model_path = os.path.join(base_dir, "models", f"{req_lang}_PP-OCR_rec_infer.onnx")
        lang_dict_path = os.path.join(base_dir, "models", f"{req_lang}_dict.txt")
        
        if not (os.path.exists(det_v6_path) and os.path.exists(rec_v6_path)):
            try:
                from core.bootstrap import check_and_download_models
                log_sys(f"[INFO] [OCR] PP-OCRv6 {req_tier} models not found locally. Fetching from Hugging Face...")
                check_and_download_models()
            except Exception as e:
                log_sys(f"[WARN] [OCR] Auto-download models failed: {e}")

        if os.path.exists(lang_model_path) and os.path.exists(lang_dict_path):
            log_sys(f"[INFO] [OCR] Loading language-specific PP-OCR model for '{req_lang}'...")
            _ocr_instance = RapidOCR(
                text_score=0.5,
                use_cls=False,
                det_limit_type="max",
                det_limit_side_len=1280,
                rec_model_path=lang_model_path,
                rec_keys_path=lang_dict_path,
            )
        elif os.path.exists(det_v6_path) and os.path.exists(rec_v6_path):
            log_sys(f"[INFO] [OCR] PP-OCRv6 {req_tier.capitalize()} (DirectML GPU) initialized for language: {req_lang.upper()}")
            kwargs = {
                "text_score": 0.5,
                "use_cls": False,
                "det_limit_type": "max",
                "det_limit_side_len": 1280,
                "det_model_path": det_v6_path,
                "rec_model_path": rec_v6_path
            }
            if os.path.exists(keys_v6_path):
                kwargs["rec_keys_path"] = keys_v6_path
            _ocr_instance = RapidOCR(**kwargs)
            if hasattr(_ocr_instance, 'text_det') and hasattr(_ocr_instance.text_det, 'postprocess_op'):
                _ocr_instance.text_det.postprocess_op.unclip_ratio = 1.22
        else:
            _ocr_instance = RapidOCR(
                text_score=0.5,
                use_cls=False,
                det_limit_type="max",
                det_limit_side_len=1280,
            )
            if hasattr(_ocr_instance, 'text_det') and hasattr(_ocr_instance.text_det, 'postprocess_op'):
                _ocr_instance.text_det.postprocess_op.unclip_ratio = 1.22
            log_sys(f"[INFO] [OCR] RapidOCR engine initialized for language: {req_lang.upper()}")
            
        _current_rapidocr_lang = req_lang
        _current_ocr_tier = req_tier
    return _ocr_instance

def _prepare_ocr_image(img, max_side_cap):
    """Proportionally downscales an image if its longest edge exceeds max_side_cap."""
    if img is None or img.size == 0 or max_side_cap <= 0:
        return img, 1.0
    h, w = img.shape[:2]
    max_side = max(h, w)
    if max_side <= max_side_cap:
        return img, 1.0
    scale_factor = float(max_side_cap) / float(max_side)
    new_w = max(1, int(round(w * scale_factor)))
    new_h = max(1, int(round(h * scale_factor)))
    resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return resized, scale_factor

class OCRWrapper:
    def ocr(self, img, cls=False):
        try:
            max_cap = 736 if getattr(state, "rapidocr_fast_mode", True) else 1280
            proc_img, scale_factor = _prepare_ocr_image(img, max_cap)

            with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
                r_res, _ = get_rapidocr_instance()(proc_img, use_cls=cls)
            
            if r_res:
                if scale_factor != 1.0:
                    inv_scale = 1.0 / scale_factor
                    new_res = []
                    for box in r_res:
                        new_pts = [[pt[0] * inv_scale, pt[1] * inv_scale] for pt in box[0]]
                        new_res.append([new_pts, box[1], box[2]])
                    r_res = new_res
                    
                return [[ [box[0], (box[1], box[2])] for box in r_res ]]
        except Exception:
            pass
        return [None]

ocr = OCRWrapper()

def detect_text_boxes_fast(img):
    """
    Fast DBNet text box detection with text recognition verification.
    Filters false-positive boxes on non-text backgrounds (character limbs, clothing, artwork)
    by running text recognition (use_rec=True) so that only genuine text boxes are retained.
    Returns: [[ [box, (text, score)], ... ]] format compatible with group_text_lines and create_text_mask.
    """
    if img is None or img.size == 0:
        return [None]
    try:
        proc_img, scale_factor = _prepare_ocr_image(img, 1280)
        with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
            r_res, _ = get_rapidocr_instance()(proc_img, use_det=True, use_cls=False, use_rec=True)
        if r_res:
            inv_scale = (1.0 / scale_factor) if scale_factor != 1.0 else 1.0
            dt_boxes = []
            for item in r_res:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    pts = item[0]
                    if inv_scale != 1.0 and pts:
                        pts = [[pt[0] * inv_scale, pt[1] * inv_scale] for pt in pts]
                    if len(item) == 3:
                        text, score = str(item[1]), float(item[2])
                    elif isinstance(item[1], (tuple, list)) and len(item[1]) >= 2:
                        text, score = str(item[1][0]), float(item[1][1])
                    else:
                        text, score = str(item[1]), 1.0

                    if text.strip() and score >= 0.25:
                        dt_boxes.append([pts, (text, score)])
            if dt_boxes:
                return [dt_boxes]
    except Exception as e:
        log_sys(f"[WARN] [LunaHook] Fast box detection failed: {e}")
    return [None]

# --- Thread-safe lock for OCR operations ---
_ocr_lock = threading.Lock()


def is_box_hud_or_junk(box_text, box_pts, img_h):
    """
    [DISABLED] Determines if a detected OCR text box is a video player HUD element
    (like timestamp, volume, playback buttons) or noise.
    """
    # Deprecated HUD box filtering
    return False


def update_clean_background(frame, ocr_data):
    with state.bg_clean_lock:
        if not ocr_data or not ocr_data[0]:
            state.acc_clean_bg = frame.copy()
            state.acc_mask = np.zeros(frame.shape[:2], dtype=np.uint8)
            return state.acc_clean_bg
        
        img_h, img_w = frame.shape[:2]
        
        # --- SCENE CHANGE DETECTION ---
        scene_changed = False
        if state.acc_clean_bg is not None and state.acc_mask is not None and state.acc_mask.shape == (img_h, img_w):
            non_text_mask = state.acc_mask == 0
            if np.count_nonzero(non_text_mask) > 100:
                old_pixels = state.acc_clean_bg[non_text_mask].astype(np.float32)
                new_pixels = frame[non_text_mask].astype(np.float32)
                mean_diff = np.mean(np.abs(old_pixels - new_pixels))
                if mean_diff > 15.0:
                    scene_changed = True
                    log_sys(f"[Cache] Scene change detected (diff={mean_diff:.1f}). Cache resetting.")
        
        if state.acc_mask is None or state.acc_mask.shape != (img_h, img_w) or scene_changed:
            state.acc_clean_bg = frame.copy()
            state.acc_mask = np.zeros((img_h, img_w), np.uint8)
            
        text_groups = group_text_lines(ocr_data[0]) if ocr_data and ocr_data[0] else []
        current_mask = create_text_mask(frame, text_groups)
        
        # Always update non-text regions from current frame
        bg_region = current_mask == 0
        if state.acc_clean_bg is not None:
            state.acc_clean_bg[bg_region] = frame[bg_region]

        # Mask difference: areas where new text appears
        new_text_area = cv2.bitwise_and(current_mask, cv2.bitwise_not(state.acc_mask))
        new_pts = cv2.findNonZero(new_text_area)
        
        mask_diff = cv2.bitwise_xor(current_mask, state.acc_mask)
        mask_diff_pts = cv2.findNonZero(mask_diff)
        mask_changed_significantly = mask_diff_pts is not None and len(mask_diff_pts) > 200
        
        needs_inpaint = (new_pts is not None and len(new_pts) > 50) or mask_changed_significantly
        
        if needs_inpaint:
            cleaned = perform_inpaint(frame, current_mask)
            state.acc_clean_bg = cleaned
            state.acc_mask = current_mask.copy()
            
        return state.acc_clean_bg

def draw_box_translate_frame(draw, img_w, img_h, border_color, box_style="Brackets"):
    """
    Renders one of 6 visual box frames for Box Translate / Live Subtitles:
    1. Brackets (Default): Clean outer boundary with sharp corner L-brackets.
    2. Cyber: Tactical sci-fi HUD with dual chamfered corners, tick notches and brackets.
    3. Anime: Visual Novel / JRPG dialogue frame with diamond corner jewels and centered pips.
    4. Cinematic: Widescreen letterbox film style with top/bottom glowing accent bars and corner ticks.
    5. Chamfer: 45-degree chamfered polygon outline on all 4 corners.
    6. Pill: Smooth rounded capsule frame.
    """
    if not border_color or border_color == "None":
        return
        
    def hex_to_rgb(h):
        h = h.lstrip('#')
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
        
    try: rgb_color = hex_to_rgb(border_color)
    except: rgb_color = (255, 255, 255)
    
    dim_color = tuple(max(20, int(c * 0.35)) for c in rgb_color)
    
    style = str(box_style).lower()
    
    if style in ["cyber", "hud", "tactical"]:
        # ─── Style 2: Cyber HUD ───
        cut = 12
        poly = [
            (cut, 0), (img_w - 1, 0),
            (img_w - 1, img_h - 1 - cut), (img_w - 1 - cut, img_h - 1),
            (0, img_h - 1), (0, cut)
        ]
        draw.polygon(poly, outline=dim_color, width=1)
        # Bold cut corners
        draw.line([(0, cut), (cut, 0)], fill=rgb_color, width=2)
        draw.line([(img_w - 1, img_h - 1 - cut), (img_w - 1 - cut, img_h - 1)], fill=rgb_color, width=2)
        # Top-right & bottom-left square brackets
        c_len = 14
        draw.line([(img_w - 1 - c_len, 0), (img_w - 1, 0)], fill=rgb_color, width=2)
        draw.line([(img_w - 1, 0), (img_w - 1, c_len)], fill=rgb_color, width=2)
        draw.line([(0, img_h - 1 - c_len), (0, img_h - 1)], fill=rgb_color, width=2)
        draw.line([(0, img_h - 1), (c_len, img_h - 1)], fill=rgb_color, width=2)
        # Tech notches
        draw.line([(24, 0), (32, 0)], fill=rgb_color, width=2)
        draw.line([(img_w - 32, img_h - 1), (img_w - 24, img_h - 1)], fill=rgb_color, width=2)

    elif style in ["anime", "rpg", "classic"]:
        # ─── Style 3: Anime / RPG ───
        draw.rectangle([0, 0, img_w - 1, img_h - 1], outline=dim_color, width=1)
        draw.rectangle([3, 3, img_w - 4, img_h - 4], outline=rgb_color, width=1)
        # Diamond corner ornaments
        corners = [(4, 4), (img_w - 5, 4), (4, img_h - 5), (img_w - 5, img_h - 5)]
        for cx, cy in corners:
            draw.polygon([(cx - 3, cy), (cx, cy - 3), (cx + 3, cy), (cx, cy + 3)], fill=rgb_color)
        # Center accent pips
        mid_x = img_w // 2
        draw.line([(mid_x - 15, 0), (mid_x + 15, 0)], fill=rgb_color, width=2)
        draw.line([(mid_x - 15, img_h - 1), (mid_x + 15, img_h - 1)], fill=rgb_color, width=2)

    elif style in ["cinematic", "cinema", "movie", "minimal", "minimal_lines"]:
        # ─── Style 4: Cinematic ───
        draw.rectangle([0, 0, img_w - 1, 1], fill=rgb_color)
        draw.rectangle([0, img_h - 2, img_w - 1, img_h - 1], fill=rgb_color)
        draw.line([(0, 0), (0, img_h - 1)], fill=dim_color, width=1)
        draw.line([(img_w - 1, 0), (img_w - 1, img_h - 1)], fill=dim_color, width=1)
        # Edge accent pips
        draw.line([(0, 0), (0, 8)], fill=rgb_color, width=2)
        draw.line([(img_w - 1, 0), (img_w - 1, 8)], fill=rgb_color, width=2)
        draw.line([(0, img_h - 9), (0, img_h - 1)], fill=rgb_color, width=2)
        draw.line([(img_w - 1, img_h - 9), (img_w - 1, img_h - 1)], fill=rgb_color, width=2)

    elif style in ["chamfer", "chamfered", "cut"]:
        # ─── Style 5: Cut Corner ───
        cut = 12
        poly = [
            (cut, 0), (img_w - 1 - cut, 0),
            (img_w - 1, cut), (img_w - 1, img_h - 1 - cut),
            (img_w - 1 - cut, img_h - 1), (cut, img_h - 1),
            (0, img_h - 1 - cut), (0, cut)
        ]
        draw.polygon(poly, outline=dim_color, width=1)
        # 4 bold cuts
        draw.line([(0, cut), (cut, 0)], fill=rgb_color, width=2)
        draw.line([(img_w - 1 - cut, 0), (img_w - 1, cut)], fill=rgb_color, width=2)
        draw.line([(img_w - 1, img_h - 1 - cut), (img_w - 1 - cut, img_h - 1)], fill=rgb_color, width=2)
        draw.line([(cut, img_h - 1), (0, img_h - 1 - cut)], fill=rgb_color, width=2)

    elif style in ["pill", "curved", "rounded"]:
        # ─── Style 6: Curved ───
        draw.rounded_rectangle([0, 0, img_w - 1, img_h - 1], radius=14, outline=rgb_color, width=1)

    else:
        # ─── Style 1 (Default): Brackets ───
        draw.rectangle([0, 0, img_w - 1, img_h - 1], outline=dim_color, width=1)
        c_len = 18
        c_w = 2
        draw.line([(0, 0), (c_len, 0)], fill=rgb_color, width=c_w)
        draw.line([(0, 0), (0, c_len)], fill=rgb_color, width=c_w)
        draw.line([(img_w - 1, 0), (img_w - 1 - c_len, 0)], fill=rgb_color, width=c_w)
        draw.line([(img_w - 1, 0), (img_w - 1, c_len)], fill=rgb_color, width=c_w)
        draw.line([(0, img_h - 1), (c_len, img_h - 1)], fill=rgb_color, width=c_w)
        draw.line([(0, img_h - 1), (0, img_h - 1 - c_len)], fill=rgb_color, width=c_w)
        draw.line([(img_w - 1, img_h - 1), (img_w - 1 - c_len, img_h - 1)], fill=rgb_color, width=c_w)
        draw.line([(img_w - 1, img_h - 1), (img_w - 1, img_h - 1 - c_len)], fill=rgb_color, width=c_w)

def _build_inpaint_qfont(font_family, f_size, is_bold):
    """Creates a cached Pillow FreeType font configured with pixel sizing."""
    from core.text_render import build_inpaint_font
    return build_inpaint_font(font_family, f_size, is_bold)


def _wrap_words_to_width(words, fm, max_width):
    """Wraps a list of words into lines constrained by QFontMetrics pixel width."""
    wrapped_lines = []
    current_line = []
    for word in words:
        test_line = " ".join(current_line + [word]) if current_line else word
        if fm.horizontalAdvance(test_line) <= max_width:
            current_line.append(word)
        else:
            if current_line:
                wrapped_lines.append(" ".join(current_line))
                current_line = [word]
            else:
                wrapped_lines.append(word)
    if current_line:
        wrapped_lines.append(" ".join(current_line))
    return wrapped_lines


def _spans_overlap(a1, a2, b1, b2):
    """Returns True when two open intervals (a1, a2) and (b1, b2) intersect."""
    return a1 < b2 and b1 < a2


def _measure_wrapped_height(line_count, fm, line_spacing=4):
    """Returns total vertical pixel height for line_count stacked lines."""
    if line_count <= 0:
        return 0
    return (line_count - 1) * (fm.height() + line_spacing) + fm.height()


def _resolve_vertical_pack(blocks, img_h, margin_y, min_gap=2):
    """
    Packs vertically ordered blocks without overlap while pulling overflowing
    bottom blocks upward into available space when needed.
    Returns (ys, all_fit).
    """
    n = len(blocks)
    if n == 0:
        return [], True

    ys = []
    for i, (lx, rx, orig_y, h) in enumerate(blocks):
        y = max(margin_y, int(orig_y))
        for j in range(i):
            plx, prx, _, ph = blocks[j]
            if _spans_overlap(lx, rx, plx, prx):
                y = max(y, ys[j] + ph + min_gap)
        ys.append(y)

    if any(ys[i] + blocks[i][3] > (img_h - margin_y) for i in range(n)):
        for i in range(n - 1, -1, -1):
            lx, rx, _, h = blocks[i]
            bottom_limit = img_h - margin_y
            for k in range(i + 1, n):
                klx, krx, _, _ = blocks[k]
                if _spans_overlap(lx, rx, klx, krx):
                    bottom_limit = min(bottom_limit, ys[k] - min_gap)
            if ys[i] + h > bottom_limit:
                ys[i] = bottom_limit - h

    all_fit = True
    for i in range(n):
        lx, rx, _, h = blocks[i]
        if ys[i] < margin_y or (ys[i] + h) > (img_h - margin_y):
            all_fit = False
            break
        for j in range(i + 1, n):
            jlx, jrx, _, _ = blocks[j]
            if _spans_overlap(lx, rx, jlx, jrx) and (ys[i] + h + min_gap) > ys[j]:
                all_fit = False
                break
        if not all_fit:
            break

    return ys, all_fit


def _layout_fluid_split_blocks(
    items,
    img_w,
    img_h,
    margin_x,
    margin_y,
    font_family,
    is_bold,
    is_auto_font,
    user_font_size,
    paint_device=None,
    line_spacing=4,
):
    """
    Groups OCR line slots into paragraphs and reflows translated words across slots
    using Pillow font metrics so lines never collide or overflow the region.
    """
    from core.text_render import PilFontMetrics

    if not items:
        return []

    sorted_items = sorted(items, key=lambda it: (it["min_y"], it["min_x"]))
    paragraphs = [[sorted_items[0]]]
    for slot in sorted_items[1:]:
        prev = paragraphs[-1][-1]
        v_gap = slot["min_y"] - prev["max_y"]
        max_para_gap = max(12, int(max(prev["median_h"], slot["median_h"]) * 0.75))
        horiz_related = (
            _spans_overlap(prev["min_x"], prev["max_x"], slot["min_x"], slot["max_x"])
            or abs(slot["min_x"] - prev["min_x"]) <= max(80, int(img_w * 0.25))
        )
        if v_gap <= max_para_gap and horiz_related:
            paragraphs[-1].append(slot)
        else:
            paragraphs.append([slot])

    active_paragraphs = []
    all_heights = []
    for slots in paragraphs:
        if not any(s["tr_text"] for s in slots):
            continue
        active_paragraphs.append(slots)
        for s in slots:
            all_heights.extend(s["heights"])

    if not active_paragraphs:
        return []

    if not is_auto_font and user_font_size >= 8:
        init_f_size = int(user_font_size)
    else:
        med_h = float(np.median(all_heights)) if all_heights else 20.0
        init_f_size = max(12, min(45, int(med_h * 0.85)))

    preserve_threshold = max(12, int(init_f_size * 0.75))
    fallback_entries = []
    min_slot_gap = 2

    for f_size in range(init_f_size, 7, -1):
        font = _build_inpaint_qfont(font_family, f_size, is_bold)
        fm = PilFontMetrics(font)

        para_data = []
        fits_w = True

        for slots in active_paragraphs:
            carry_over = []
            raw_lines = []
            max_line_x_limit = max(margin_x, img_w - margin_x - 20)
            max_avail = max(20, img_w - 2 * margin_x)

            for s_idx, slot in enumerate(slots):
                slot_words = carry_over + (slot["tr_text"].split() if slot["tr_text"] else [])
                carry_over = []
                if not slot_words:
                    continue

                slot_x = max(margin_x, min(slot["min_x"], max_line_x_limit))
                avail_w = max(20, img_w - slot_x - margin_x)

                if s_idx < len(slots) - 1:
                    full_slot_text = " ".join(slot_words)
                    full_w = fm.horizontalAdvance(full_slot_text)
                    if full_w <= avail_w:
                        raw_lines.append((slot_x, slot["min_y"], full_slot_text))
                    elif full_w <= max_avail and slot_x > margin_x:
                        slot_x = max(margin_x, img_w - margin_x - full_w)
                        raw_lines.append((slot_x, slot["min_y"], full_slot_text))
                    else:
                        # Cascade only horizontal overflow words downward to the next line slot.
                        taken = []
                        while slot_words:
                            cand = " ".join(taken + [slot_words[0]]) if taken else slot_words[0]
                            if fm.horizontalAdvance(cand) <= avail_w:
                                taken.append(slot_words.pop(0))
                            else:
                                break
                        if not taken:
                            word0 = slot_words.pop(0)
                            w0_w = fm.horizontalAdvance(word0)
                            if w0_w > avail_w and slot_x > margin_x:
                                slot_x = max(margin_x, img_w - margin_x - w0_w)
                            taken.append(word0)
                        raw_lines.append((slot_x, slot["min_y"], " ".join(taken)))
                        carry_over = slot_words
                else:
                    rem_text = " ".join(slot_words)
                    rem_w = fm.horizontalAdvance(rem_text)
                    if rem_w > avail_w and rem_w <= max_avail:
                        slot_x = max(margin_x, img_w - margin_x - rem_w)
                        avail_w = max(20, img_w - slot_x - margin_x)
                    tail_lines = _wrap_words_to_width(slot_words, fm, avail_w)
                    max_tail_w = max((fm.horizontalAdvance(l) for l in tail_lines), default=0)
                    if max_tail_w > avail_w and slot_x > margin_x:
                        slot_x = max(margin_x, img_w - margin_x - max_tail_w)
                        avail_w = max(20, img_w - slot_x - margin_x)
                        tail_lines = _wrap_words_to_width(slot_words, fm, avail_w)
                    for t_idx, t_line in enumerate(tail_lines):
                        orig_y = slot["min_y"] if t_idx == 0 else None
                        raw_lines.append((slot_x, orig_y, t_line))

            if not raw_lines:
                continue

            adjusted_lines = []
            line_widths = []
            for lx, orig_y, l_text in raw_lines:
                lw = fm.horizontalAdvance(l_text)
                if (lx + lw) > (img_w - margin_x) and lx > margin_x:
                    lx = max(margin_x, img_w - margin_x - lw)
                if lx < margin_x or (lx + lw) > (img_w - margin_x):
                    fits_w = False
                adjusted_lines.append((lx, orig_y, l_text))
                line_widths.append(lw)

            para_lx = min(lx for lx, _, _ in adjusted_lines)
            para_rx = max(lx + lw for (lx, _, _), lw in zip(adjusted_lines, line_widths))
            para_orig_y = max(margin_y, slots[0]["min_y"])
            first_orig_y = max(
                margin_y,
                adjusted_lines[0][1] if adjusted_lines[0][1] is not None else slots[0]["min_y"],
            )

            rel_ys = [0]
            for l_idx in range(1, len(adjusted_lines)):
                _, orig_y, _ = adjusted_lines[l_idx]
                prev_bottom_rel = rel_ys[-1] + fm.height()
                if orig_y is not None:
                    target_rel = max(0, orig_y - first_orig_y, prev_bottom_rel + min_slot_gap)
                else:
                    target_rel = prev_bottom_rel + line_spacing
                rel_ys.append(target_rel)
            pref_h = rel_ys[-1] + fm.height()

            compact_rel_ys = [l_idx * (fm.height() + line_spacing) for l_idx in range(len(adjusted_lines))]
            compact_h = compact_rel_ys[-1] + fm.height()

            para_data.append({
                "slots": slots,
                "lines": adjusted_lines,
                "para_lx": para_lx,
                "para_rx": para_rx,
                "para_orig_y": para_orig_y,
                "rel_ys": rel_ys,
                "pref_h": pref_h,
                "compact_rel_ys": compact_rel_ys,
                "compact_h": compact_h,
            })

        if not para_data:
            return []

        ys, fits_h = _resolve_vertical_pack(
            [(p["para_lx"], p["para_rx"], p["para_orig_y"], p["pref_h"]) for p in para_data],
            img_h,
            margin_y,
            min_gap=line_spacing,
        )
        rel_key = "rel_ys"
        h_key = "pref_h"
        if not fits_h:
            ys_compact, fits_compact = _resolve_vertical_pack(
                [(p["para_lx"], p["para_rx"], p["para_orig_y"], p["compact_h"]) for p in para_data],
                img_h,
                margin_y,
                min_gap=2,
            )
            if fits_compact or sum(p["compact_h"] for p in para_data) < sum(p["pref_h"] for p in para_data):
                ys, fits_h = ys_compact, fits_compact
                rel_key = "compact_rel_ys"
                h_key = "compact_h"

        candidate_entries = []
        displaced_next_para = False
        for p_idx, p_info in enumerate(para_data):
            first_y = ys[p_idx]
            if p_idx > 0 and first_y > p_info["para_orig_y"]:
                displaced_next_para = True

            rendered_lines = [
                (lx, first_y + rel_y, l_text)
                for (lx, _, l_text), rel_y in zip(p_info["lines"], p_info[rel_key])
            ]
            para_ty = rendered_lines[0][1]
            para_by = first_y + p_info[h_key]

            slots = p_info["slots"]
            slot_min_x = min(s["min_x"] for s in slots)
            slot_min_y = min(s["min_y"] for s in slots)
            slot_max_x = max(s["max_x"] for s in slots)
            slot_max_y = max(s["max_y"] for s in slots)
            env = (
                max(0, min(slot_min_x, p_info["para_lx"])),
                max(0, min(slot_min_y, para_ty)),
                min(img_w, max(slot_max_x, p_info["para_rx"])),
                min(img_h, max(slot_max_y, para_by)),
            )
            candidate_entries.append((f_size, rendered_lines, env))

        fallback_entries = candidate_entries
        if fits_w and fits_h:
            if not is_auto_font or not displaced_next_para or f_size <= preserve_threshold:
                return candidate_entries

    return fallback_entries


def _layout_in_place_blocks(
    items,
    img_w,
    img_h,
    margin_x,
    margin_y,
    font_family,
    is_bold,
    is_auto_font,
    user_font_size,
    is_dialogue_mode,
    paint_device=None,
    line_spacing=4,
):
    """
    Places translated blocks near their original OCR slots while enforcing horizontal
    neighbor bounds, zero vertical overlap, and strict region containment.
    """
    from core.text_render import PilFontMetrics

    active_items = [it for it in items if it.get("tr_text")]
    if not active_items:
        return []

    sorted_items = sorted(active_items, key=lambda it: (it["min_y"], it["min_x"]))
    row_bounds = []
    for idx, it in enumerate(sorted_items):
        it_cx = (it["min_x"] + it["max_x"]) * 0.5
        left_bound = margin_x
        right_bound = img_w - margin_x
        for o_idx, other in enumerate(sorted_items):
            if o_idx == idx:
                continue
            if not _spans_overlap(it["min_y"], it["max_y"], other["min_y"], other["max_y"]):
                continue
            other_cx = (other["min_x"] + other["max_x"]) * 0.5
            if other["max_x"] <= it["min_x"] + 6 or other_cx < it_cx:
                if other["max_x"] <= it["min_x"] + 8:
                    left_bound = max(left_bound, other["max_x"] + 6)
            if other["min_x"] >= it["max_x"] - 6 or other_cx > it_cx:
                if other["min_x"] >= it["max_x"] - 8:
                    right_bound = min(right_bound, other["min_x"] - 6)
        if right_bound - left_bound < 20:
            left_bound = margin_x
            right_bound = img_w - margin_x
        row_bounds.append((left_bound, right_bound))

    max_init_f = max(it["init_f_size"] for it in sorted_items)
    fallback_entries = []
    min_gap = 2

    def _build_entries_from_layouts(item_layouts, ys):
        entries = []
        for idx, b in enumerate(item_layouts):
            start_y = ys[idx]
            fm = b["fm"]
            rendered_lines = []
            curr_top_y = start_y
            for l_text in b["wrapped_lines"]:
                rendered_lines.append((b["block_lx"], curr_top_y, l_text))
                curr_top_y += fm.height() + line_spacing
            it = b["item"]
            block_by = start_y + b["total_text_h"]
            env = (
                max(0, min(it["min_x"], b["block_lx"])),
                max(0, min(it["min_y"], start_y)),
                min(img_w, max(it["max_x"], b["block_rx"])),
                min(img_h, max(it["max_y"], block_by)),
            )
            entries.append((b["f_size"], rendered_lines, env))
        return entries

    for global_cap in range(max_init_f, 7, -1):
        if not is_auto_font:
            item_layouts = []
            all_fits_w = True
            for i, item in enumerate(sorted_items):
                row_left_bound, row_right_bound = row_bounds[i]
                anchor_x = item["first_line_x"] if is_dialogue_mode else item["min_x"]
                anchor_y = item["first_line_y"] if is_dialogue_mode else item["min_y"]
                raw_x = max(row_left_bound, min(anchor_x, max(row_left_bound, row_right_bound - 20)))
                raw_y = max(margin_y, anchor_y)
                f_size = min(item["init_f_size"], global_cap)
                words = item["tr_text"].split()

                font = _build_inpaint_qfont(font_family, f_size, is_bold)
                fm = PilFontMetrics(font)
                full_w = fm.horizontalAdvance(item["tr_text"])
                avail_r = max(20, row_right_bound - raw_x)

                if full_w <= avail_r:
                    text_start_x = raw_x
                    box_width = avail_r
                else:
                    shift_left = min(full_w - avail_r, max(0, raw_x - row_left_bound))
                    text_start_x = raw_x - shift_left
                    box_width = max(20, row_right_bound - text_start_x)

                wrapped_lines = _wrap_words_to_width(words, fm, box_width)
                max_line_w = max((fm.horizontalAdvance(l) for l in wrapped_lines), default=0)
                total_text_h = _measure_wrapped_height(len(wrapped_lines), fm, line_spacing)
                block_lx = text_start_x
                block_rx = text_start_x + max_line_w
                if block_lx < row_left_bound or block_rx > row_right_bound:
                    all_fits_w = False

                item_layouts.append({
                    "item": item,
                    "f_size": f_size,
                    "fm": fm,
                    "wrapped_lines": wrapped_lines,
                    "block_lx": block_lx,
                    "block_rx": block_rx,
                    "raw_y": raw_y,
                    "total_text_h": total_text_h,
                })

            ys, all_fits_h = _resolve_vertical_pack(
                [(b["block_lx"], b["block_rx"], b["raw_y"], b["total_text_h"]) for b in item_layouts],
                img_h,
                margin_y,
                min_gap=min_gap,
            )
            pass_entries = _build_entries_from_layouts(item_layouts, ys)
            fallback_entries = pass_entries
            if all_fits_w and all_fits_h:
                return pass_entries
            continue

        placed_rects = []
        item_layouts = []
        all_fits_w = True

        for i, item in enumerate(sorted_items):
            row_left_bound, row_right_bound = row_bounds[i]
            anchor_x = item["first_line_x"] if is_dialogue_mode else item["min_x"]
            anchor_y = item["first_line_y"] if is_dialogue_mode else item["min_y"]
            raw_x = max(row_left_bound, min(anchor_x, max(row_left_bound, row_right_bound - 20)))
            raw_y = max(margin_y, anchor_y)
            start_f = min(item["init_f_size"], global_cap)
            words = item["tr_text"].split()

            chosen = None
            for f_size in range(start_f, 7, -1):
                font = _build_inpaint_qfont(font_family, f_size, is_bold)
                fm = PilFontMetrics(font)
                full_w = fm.horizontalAdvance(item["tr_text"])
                avail_r = max(20, row_right_bound - raw_x)

                if full_w <= avail_r:
                    text_start_x = raw_x
                    box_width = avail_r
                else:
                    shift_left = min(full_w - avail_r, max(0, raw_x - row_left_bound))
                    text_start_x = raw_x - shift_left
                    box_width = max(20, row_right_bound - text_start_x)

                wrapped_lines = _wrap_words_to_width(words, fm, box_width)
                max_line_w = max((fm.horizontalAdvance(l) for l in wrapped_lines), default=0)
                total_text_h = _measure_wrapped_height(len(wrapped_lines), fm, line_spacing)
                block_lx = text_start_x
                block_rx = text_start_x + max_line_w

                min_allowed_y = margin_y
                for plx, pty, prx, pby in placed_rects:
                    if _spans_overlap(block_lx, block_rx, plx, prx):
                        min_allowed_y = max(min_allowed_y, pby + min_gap)

                next_min_y = None
                span_rx = max(block_rx, item["max_x"])
                for j in range(i + 1, len(sorted_items)):
                    nxt = sorted_items[j]
                    if nxt["min_y"] > item["min_y"] and _spans_overlap(block_lx, span_rx, nxt["min_x"], nxt["max_x"]):
                        if next_min_y is None or nxt["min_y"] < next_min_y:
                            next_min_y = nxt["min_y"]

                has_next = next_min_y is not None
                slot_bottom = (next_min_y - min_gap) if has_next else (img_h - margin_y)
                start_y = max(min_allowed_y, raw_y)

                fits_w = (block_lx >= row_left_bound) and (block_rx <= row_right_bound)
                fits_region_h = (start_y + total_text_h) <= (img_h - margin_y)

                if not is_dialogue_mode:
                    fits_slot_h = (not has_next) or ((start_y + total_text_h) <= slot_bottom)
                    allow_push = f_size <= max(10, int(item["init_f_size"] * 0.65))
                    accepted = fits_w and fits_region_h and (fits_slot_h or allow_push)
                else:
                    accepted = fits_w and fits_region_h

                chosen = (f_size, fm, wrapped_lines, block_lx, start_y, block_rx, total_text_h, fits_w)
                if accepted:
                    break

            f_size, fm, wrapped_lines, block_lx, start_y, block_rx, total_text_h, block_fits_w = chosen
            if not block_fits_w:
                all_fits_w = False
            placed_rects.append((block_lx, start_y, block_rx, start_y + total_text_h))
            item_layouts.append({
                "item": item,
                "f_size": f_size,
                "fm": fm,
                "wrapped_lines": wrapped_lines,
                "block_lx": block_lx,
                "block_rx": block_rx,
                "raw_y": raw_y,
                "start_y": start_y,
                "total_text_h": total_text_h,
            })

        ys = [b["start_y"] for b in item_layouts]
        all_fits_h = all(
            ys[idx] >= margin_y and (ys[idx] + item_layouts[idx]["total_text_h"]) <= (img_h - margin_y)
            for idx in range(len(item_layouts))
        )
        if not all_fits_h:
            ys_packed, fits_packed = _resolve_vertical_pack(
                [(b["block_lx"], b["block_rx"], b["raw_y"], b["total_text_h"]) for b in item_layouts],
                img_h,
                margin_y,
                min_gap=min_gap,
            )
            if fits_packed:
                ys, all_fits_h = ys_packed, True

        pass_entries = _build_entries_from_layouts(item_layouts, ys)
        fallback_entries = pass_entries
        if all_fits_w and all_fits_h:
            return pass_entries

    return fallback_entries


def draw_text_with_qpainter(img_pil, is_live_mode, is_box_mode, translated_blocks, text_groups):
    import state
    from PIL import ImageDraw
    from core.text_render import (
        PilFontMetrics,
        build_inpaint_font,
        draw_outlined_text,
        parse_hex_rgba,
    )

    rgba_img = img_pil.convert("RGBA")
    img_w, img_h = rgba_img.width, rgba_img.height
    draw = ImageDraw.Draw(rgba_img)

    font_family = getattr(state, "text_font_family", "Default")
    is_bold = bool(getattr(state, "text_font_bold", False))

    if is_live_mode:
        font_size = getattr(state, "live_subtitle_font_size", 20)
    elif is_box_mode:
        font_size = 45
    else:
        font_size = 28

    outline_enabled = bool(getattr(state, "trans_font_stroke", True))
    outline_width = int(getattr(state, "trans_stroke_width", 1) or 1)
    outline_rgba = parse_hex_rgba(getattr(state, "trans_stroke_color", "#0a0a0a"), (10, 10, 10, 255))
    text_rgba = parse_hex_rgba(getattr(state, "trans_text_color", "#ffffff"), (255, 255, 255, 255))

    if is_live_mode or is_box_mode:
        merged_tr_text = " ".join([b.strip() for b in translated_blocks if b.strip()])
        if merged_tr_text:
            min_x, max_x = 25, img_w - 25
            box_width = max(20, max_x - min_x)

            wrapped_lines = []
            px_size = max(10, int(round(font_size * 96.0 / 72.0)))
            font = build_inpaint_font(font_family, px_size, is_bold)
            fm = PilFontMetrics(font)
            total_text_h = 0

            while font_size > 10:
                px_size = max(10, int(round(font_size * 96.0 / 72.0)))
                font = build_inpaint_font(font_family, px_size, is_bold)
                fm = PilFontMetrics(font)

                wrapped_lines = []
                if getattr(state, "live_sub_tsuki_mode", False):
                    for b in translated_blocks:
                        if b.strip():
                            words = b.strip().split()
                            current_line = []
                            for word in words:
                                test_line = " ".join(current_line + [word]) if current_line else word
                                if fm.horizontalAdvance(test_line) <= box_width:
                                    current_line.append(word)
                                else:
                                    if current_line:
                                        wrapped_lines.append(" ".join(current_line))
                                        current_line = [word]
                                    else:
                                        wrapped_lines.append(word)
                            if current_line:
                                wrapped_lines.append(" ".join(current_line))
                else:
                    words = merged_tr_text.split()
                    current_line = []
                    for word in words:
                        test_line = " ".join(current_line + [word]) if current_line else word
                        if fm.horizontalAdvance(test_line) <= box_width:
                            current_line.append(word)
                        else:
                            if current_line:
                                wrapped_lines.append(" ".join(current_line))
                                current_line = [word]
                            else:
                                wrapped_lines.append(word)
                    if current_line:
                        wrapped_lines.append(" ".join(current_line))

                total_text_h = len(wrapped_lines) * (fm.height() + 4)
                if total_text_h > (img_h - 20):
                    font_size -= 1
                else:
                    break

            curr_y = max(10, (img_h - total_text_h) / 2) + fm.ascent()
            mid_x = (min_x + max_x) / 2

            for line in wrapped_lines:
                tw = fm.horizontalAdvance(line)
                line_x = mid_x - (tw / 2)
                draw_outlined_text(draw, line_x, curr_y, line, font, text_rgba, outline_enabled, outline_width, outline_rgba)
                curr_y += fm.height() + 4
    else:
        rendered_envelopes = []
        placement_mode = getattr(state, "placement_mode", "Dialogue Box")
        is_fluid_split = (placement_mode == "Accurate Flow")
        is_dialogue_mode = (placement_mode == "Dialogue Box")
        is_auto_font = getattr(state, "inpaint_font_size_auto", True)
        user_font_size = int(getattr(state, "inpaint_font_size", 22) or 22)
        stroke_pad = ((int(outline_width) + 1) // 2 + 1) if (outline_enabled and int(outline_width) > 0) else 0
        margin_x = max(4, stroke_pad + 1)
        margin_y = max(4, stroke_pad + 1)

        items = []
        for i, group in enumerate(text_groups):
            if not group:
                continue
            tr_text = str(translated_blocks[i]).strip() if i < len(translated_blocks) else ""
            all_points = []
            heights = []
            for box in group:
                all_points.append(np.array(box[0]))
                heights.append(abs(box[0][3][1] - box[0][0][1]))
            all_points = np.vstack(all_points)
            min_x, max_x = int(np.min(all_points[:, 0])), int(np.max(all_points[:, 0]))
            min_y, max_y = int(np.min(all_points[:, 1])), int(np.max(all_points[:, 1]))
            first_box = group[0]
            first_line_x = int(min(first_box[0][0][0], first_box[0][3][0]))
            first_line_y = int(min(first_box[0][0][1], first_box[0][1][1]))
            median_h = float(np.median(heights)) if heights else 20.0
            init_f_size = (
                max(8, user_font_size)
                if (not is_auto_font and user_font_size >= 8)
                else max(12, min(45, int(median_h * 0.85)))
            )
            items.append({
                "tr_text": tr_text,
                "min_x": min_x,
                "max_x": max_x,
                "min_y": min_y,
                "max_y": max_y,
                "first_line_x": first_line_x,
                "first_line_y": first_line_y,
                "heights": heights,
                "median_h": median_h,
                "init_f_size": init_f_size,
            })

        if is_fluid_split:
            layout_entries = _layout_fluid_split_blocks(
                items,
                img_w,
                img_h,
                margin_x,
                margin_y,
                font_family,
                is_bold,
                is_auto_font,
                user_font_size,
            )
        else:
            layout_entries = _layout_in_place_blocks(
                items,
                img_w,
                img_h,
                margin_x,
                margin_y,
                font_family,
                is_bold,
                is_auto_font,
                user_font_size,
                is_dialogue_mode=is_dialogue_mode,
            )

        for f_size, rendered_lines, env in layout_entries:
            font = _build_inpaint_qfont(font_family, f_size, is_bold)
            fm = PilFontMetrics(font)
            for line_x, line_top_y, line_text in rendered_lines:
                baseline_y = line_top_y + fm.ascent()
                draw_outlined_text(draw, line_x, baseline_y, line_text, font, text_rgba, outline_enabled, outline_width, outline_rgba)

            rendered_envelopes.append((
                max(0, int(env[0])),
                max(0, int(env[1])),
                min(img_w, int(env[2])),
                min(img_h, int(env[3])),
            ))

        state.last_rendered_envelopes = rendered_envelopes

    return rgba_img

def process_translation_overlay(original_img, ocr_data, translated_blocks=None):
    is_live_inpaint = getattr(state, "live_inpaint_mode", False)
    is_live_mode = getattr(state, "live_subtitle_mode", False) and not is_live_inpaint
    is_box_mode = (getattr(state, "is_box_translate", False) or not getattr(state, "use_cv2_inpaint", True)) and not is_live_inpaint
    
    if (is_live_mode or is_box_mode) and not is_live_inpaint:
        if getattr(state, "box_overlay_enabled", True):
            if original_img is None:
                original_img = np.zeros((160, 800, 3), dtype=np.uint8)
        else:
            geom = getattr(state, "live_sub_geom", None)
            if not geom:
                geom = [560, 800, 800, 120]
                state.live_sub_geom = geom
            x1, y1, w, h = geom
            bg_mode = getattr(state, "live_sub_bg_mode", "Semi-Transparent")
            if bg_mode == "Blur":
                bg_img = capture_screen(region=(x1, y1, x1 + w, y1 + h), hide_overlays=False)
                if bg_img is None:
                    bg_img = np.zeros((h, w, 3), dtype=np.uint8)
                original_img = bg_img
            else:
                original_img = np.zeros((h, w, 3), dtype=np.uint8)

    if original_img is None:
        return None
        
    is_empty_ocr = not ocr_data or not ocr_data[0]
    
    if is_empty_ocr:
        if not ((is_live_mode or is_box_mode) and getattr(state, "live_sub_keep_visible", False)):
            return None
            
    text_groups = group_text_lines(ocr_data[0]) if not is_empty_ocr else []
    group_texts = [" ".join([box[1][0] for box in g]) for g in text_groups]
            
    raw_full = " ".join([gt.strip() for gt in group_texts if gt.strip()])
    if raw_full:
        log_ocr(raw_full, is_raw=True)
        
    inpaint_future = None
    inpaint_executor = None
    needs_inpaint = is_live_inpaint or (not (is_live_mode or is_box_mode) and not (state.bg_clean_enabled or getattr(state, "cv2_cache_enabled", False)))
    
    if translated_blocks is None:
        if needs_inpaint and getattr(state, "use_cv2_inpaint", True) and len(text_groups) > 0:
            mask = create_text_mask(original_img, text_groups)
            non_zero_pts = cv2.findNonZero(mask)
            if non_zero_pts is not None:
                import concurrent.futures
                inpaint_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                inpaint_future = inpaint_executor.submit(perform_inpaint, original_img, mask)
                
        translated_blocks = []
        if len(group_texts) > 0:
            if (is_live_mode or is_box_mode) and getattr(state, "live_sub_tsuki_mode", False):
                # Tsuki Mode: Pure N and N+1 Logic (For Subtitle Box mode)
                full_current_text = " ".join([g.replace('\n', ' ').strip() for g in group_texts])
                
                # Strip cursor noise while preserving punctuation.
                full_current_text = re.sub(r'([\s]+)[^IaA\.\?!'"'"'”’]\s*$', r'\1', full_current_text).strip()
                
                if not hasattr(state, "tsuki_n"):
                    state.tsuki_n = ""
                    state.tsuki_tr = ""
                    
                N = getattr(state, "tsuki_n", "")
                new_text = full_current_text
                
                # --- OCR Dropout Protection ---
                if len(new_text) > 0 and len(new_text) < len(N) - 2:
                    is_dropout = False
                    if new_text in N:
                        is_dropout = True
                    else:
                        match = difflib.SequenceMatcher(None, new_text, N).find_longest_match(0, len(new_text), 0, len(N))
                        if match.size >= len(new_text) * 0.80:
                            is_dropout = True
                    
                    if is_dropout:
                        new_text = N # Ignore missing read, preserve original full text
                # ------------------------------------------
                
                plus_one = ""
                is_append = False
                
                if N and new_text.startswith(N):
                    # Exact N+1 match
                    plus_one = new_text[len(N):].strip()
                    is_append = True
                elif N:
                    N_words = N.split()
                    new_words = new_text.split()
                    if len(new_words) > len(N_words):
                        prefix_words = new_words[:len(N_words)]
                        s = difflib.SequenceMatcher(None, " ".join(N_words), " ".join(prefix_words))
                        if s.ratio() > 0.80:
                            plus_one = " ".join(new_words[len(N_words):]).strip()
                            is_append = True
                    elif len(new_words) > 0:
                        s = difflib.SequenceMatcher(None, N, new_text)
                        if s.ratio() > 0.80:
                            plus_one = "" # No new text
                            is_append = True
                            
                if is_append:
                    if plus_one:
                        alnum_count = len([c for c in plus_one if c.isalnum()])
                        if alnum_count >= 1 or plus_one in ["I", "a", "A", "i"]:
                            tr = str(google_js_translate(plus_one) or "")
                            if tr and not tr.startswith("[Sistem]") and not tr.startswith("[System]"):
                                state.tsuki_tr = tr
                                state.tsuki_n = new_text
                                state.live_translation_success = True
                            else:
                                state.live_translation_success = False
                        else:
                            state.live_translation_success = True
                    else:
                        state.live_translation_success = True
                else:
                    if new_text != N:
                        tr = str(google_js_translate(new_text) or "")
                        if tr and not tr.startswith("[Sistem]") and not tr.startswith("[System]"):
                            state.tsuki_tr = tr
                            state.tsuki_n = new_text
                            state.live_translation_success = True
                        else:
                            state.live_translation_success = False
                    else:
                        state.live_translation_success = True
                        
                if state.tsuki_tr:
                    translated_blocks = [state.tsuki_tr]
                    state.last_turkish_translation = state.tsuki_tr
                else:
                    translated_blocks = []
            elif is_live_mode or is_box_mode:
                full_query = " ".join([gt.strip() for gt in group_texts if gt.strip()])
                full_query = " ".join(full_query.split())
                translated_full = google_js_translate(full_query)
                translated_full = str(translated_full).replace("\\n", "\n") if translated_full else ""
                
                if translated_full and not translated_full.startswith("[Sistem]") and not translated_full.startswith("[System]"):
                    state.live_translation_success = True
                    state.last_turkish_translation = translated_full
                    translated_blocks = [translated_full]
                else:
                    state.live_translation_success = False
                    state.last_turkish_translation = ""
                    translated_blocks = []
            elif getattr(state, "placement_mode", "Dialogue Box") == "Accurate Flow":
                # Accurate Flow Mode: Pure delimiter-free flow translation
                full_query = " ".join([gt.strip() for gt in group_texts if gt.strip()])
                full_query = " ".join(full_query.split())
                translated_full = google_js_translate(full_query)
                translated_full = str(translated_full).replace("\\n", " ").replace("\n", " ").strip() if translated_full else ""
                
                if translated_full and not translated_full.startswith("[Sistem]") and not translated_full.startswith("[System]"):
                    state.live_translation_success = True
                    state.last_turkish_translation = translated_full
                    
                    words = translated_full.split()
                    total_words = len(words)
                    orig_lens = [max(1, len(gt.strip())) for gt in group_texts]
                    total_orig_len = sum(orig_lens)
                    
                    translated_blocks = []
                    curr_idx = 0
                    for k in range(len(text_groups)):
                        if k == len(text_groups) - 1:
                            box_words = words[curr_idx:]
                        else:
                            target_count = max(1, round(total_words * (orig_lens[k] / total_orig_len)))
                            rem_boxes = len(text_groups) - 1 - k
                            max_avail = max(1, len(words) - curr_idx - rem_boxes)
                            target_count = min(target_count, max_avail)
                            box_words = words[curr_idx : curr_idx + target_count]
                            curr_idx += len(box_words)
                        translated_blocks.append(" ".join(box_words))
                else:
                    state.live_translation_success = False
                    state.last_turkish_translation = ""
                    translated_blocks = []
            elif getattr(state, "placement_mode", "Dialogue Box") == "Dialogue Box":
                # Dialogue Box Mode: Unified translation without delimiter fragmentation
                translated_blocks = _translate_text_groups(group_texts, nl_replacement=" ")
            else:
                translated_blocks = _translate_text_groups(group_texts, nl_replacement="\n")
            while len(translated_blocks) < len(text_groups):
                translated_blocks.append("")

            tr_out = " ".join([tb.strip() for tb in translated_blocks if tb.strip()]) if translated_blocks else (translated_full if 'translated_full' in locals() else "")
            if _is_valid_translation_text(tr_out):
                log_trans(tr_out)

    if (is_live_mode or is_box_mode) and not is_live_inpaint and getattr(state, "box_overlay_enabled", True):
        from core.box_overlay_service import get_box_overlay_service
        tr_out = " ".join([str(tb).strip() for tb in (translated_blocks or []) if str(tb).strip()])
        if tr_out:
            state.last_turkish_translation = tr_out
        state.last_live_translation_data = (ocr_data, translated_blocks or [])
        if getattr(state, "out_instance", None):
            try:
                state.ui_queue.put(lambda: state.out_instance.hide())
            except Exception:
                pass
        if getattr(state, "luna_out_instance", None):
            try:
                state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
            except Exception:
                pass
        svc = get_box_overlay_service()
        svc.sync_config()
        if tr_out:
            svc.show_text(tr_out, source_text=raw_full, entry_id=getattr(state, "trans_counter", 0))
        elif not getattr(state, "live_sub_keep_visible", False):
            svc.hide()
        return None

    img_h, img_w = original_img.shape[:2]
    
    if is_live_mode or is_box_mode:
        bg_mode = getattr(state, "live_sub_bg_mode", "Semi-Transparent")
        box_style = getattr(state, "live_sub_box_style", "Brackets")
        if bg_mode == "Blur":
            small = cv2.resize(original_img, (0, 0), fx=0.25, fy=0.25, interpolation=cv2.INTER_LINEAR)
            blurred_small = cv2.GaussianBlur(small, (7, 7), 0)
            blurred = cv2.resize(blurred_small, (img_w, img_h), interpolation=cv2.INTER_LINEAR)
            dark_tint = np.full_like(blurred, 18)
            blended = cv2.addWeighted(blurred, 0.5, dark_tint, 0.5, 0)
            img_pil = Image.fromarray(blended).convert("RGBA")
        elif bg_mode == "Semi-Transparent":
            img_pil = Image.new("RGBA", (img_w, img_h), (18, 20, 26, 255))
        elif bg_mode == "Solid":
            img_pil = Image.new("RGBA", (img_w, img_h), (14, 16, 20, 255))
        else: # "None" (Transparent)
            img_pil = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))

        # Apply shape alpha clipping so background never bleeds outside borders
        style_lower = str(box_style).lower()
        if style_lower in ["chamfer", "chamfered", "cut"]:
            cut = 12
            mask_img = Image.new("L", (img_w, img_h), 0)
            d_mask = ImageDraw.Draw(mask_img)
            poly = [
                (cut, 0), (img_w - 1 - cut, 0),
                (img_w - 1, cut), (img_w - 1, img_h - 1 - cut),
                (img_w - 1 - cut, img_h - 1), (cut, img_h - 1),
                (0, img_h - 1 - cut), (0, cut)
            ]
            d_mask.polygon(poly, fill=255)
            r, g, b, a = img_pil.split()
            img_pil.putalpha(ImageChops.multiply(a, mask_img))
        elif style_lower in ["pill", "curved", "rounded"]:
            mask_img = Image.new("L", (img_w, img_h), 0)
            d_mask = ImageDraw.Draw(mask_img)
            d_mask.rounded_rectangle([0, 0, img_w - 1, img_h - 1], radius=14, fill=255)
            r, g, b, a = img_pil.split()
            img_pil.putalpha(ImageChops.multiply(a, mask_img))
        elif style_lower in ["cyber", "hud", "tactical"]:
            cut = 12
            mask_img = Image.new("L", (img_w, img_h), 0)
            d_mask = ImageDraw.Draw(mask_img)
            poly = [
                (cut, 0), (img_w - 1, 0),
                (img_w - 1, img_h - 1 - cut), (img_w - 1 - cut, img_h - 1),
                (0, img_h - 1), (0, cut)
            ]
            d_mask.polygon(poly, fill=255)
            r, g, b, a = img_pil.split()
            img_pil.putalpha(ImageChops.multiply(a, mask_img))
    elif state.bg_clean_enabled or getattr(state, "cv2_cache_enabled", False):
        clean_img = update_clean_background(original_img, ocr_data)
        img_pil = Image.fromarray(clean_img)
    else:
        if inpaint_future is not None:
            clean_img = inpaint_future.result()
            img_pil = Image.fromarray(clean_img)
            inpaint_executor.shutdown(wait=False)
        else:
            mask = create_text_mask(original_img, text_groups)
            non_zero_pts = cv2.findNonZero(mask)
            
            if non_zero_pts is not None and getattr(state, "use_cv2_inpaint", True):
                clean_img = perform_inpaint(original_img, mask)
                img_pil = Image.fromarray(clean_img)
            else:
                img_pil = Image.fromarray(original_img)
        
    draw = ImageDraw.Draw(img_pil)

    img_pil = draw_text_with_qpainter(img_pil, is_live_mode, is_box_mode, translated_blocks, text_groups)
    
    # Re-initialize draw for border brackets
    draw = ImageDraw.Draw(img_pil)
    
    prof_name = state.profiles[state.current_profile_id]['name']
            
    # Draw custom border design for Box Translate / Live Subtitles
    if is_live_mode or is_box_mode:
        border_color = getattr(state, "live_sub_border_color", "#ffffff")
        box_style = getattr(state, "live_sub_box_style", "Brackets")
        draw_box_translate_frame(draw, img_w, img_h, border_color, box_style)
            
        # Draw edit mode borders if unlocked
        if not getattr(state, "region_lock", True):
            draw.rectangle([0, 0, img_w - 1, img_h - 1], outline="#00ffff", width=2)
            try: helper_font = ImageFont.truetype("arial.ttf", 10)
            except: helper_font = ImageFont.load_default()
            draw.text((5, 5), "[Edit Mode: Move/Resize]", fill="#00ffff", font=helper_font)

    if is_live_mode or is_box_mode:
        state.last_live_translation_data = (ocr_data, translated_blocks)

    return img_pil


# --- Background worker: translation processing is fully async ---
_bg_translation_active = threading.Event()
_bg_translation_start_time = 0.0
_BG_TRANSLATION_TIMEOUT = 4.0  # seconds — force-clear gate if translation is stuck

def _do_bg_translation(frame, ocr_data, current_text):
    """Runs translation in a separate thread; prevents overlapping translations."""
    global _bg_translation_start_time
    _bg_translation_active.set()
    _bg_translation_start_time = time.time()
    try:
        src_lang_pre = str(getattr(state, "source_lang", "ja")).lower()
        if src_lang_pre in ("ja", "zh", "ko", "japanese", "chinese", "korean"):
            _process_words_for_learning("", force=True)
        else:
            _process_words_for_learning(current_text, force=True)
        state.live_translation_success = False
        t_img = process_translation_overlay(frame, ocr_data)
        if getattr(state, "live_translation_success", False):
            state.last_raw_ocr_text = current_text
            src_lang = getattr(state, "source_lang", "ja")
            tr_text = getattr(state, "last_turkish_translation", "")
            learning_src = tr_text if src_lang in ("ja", "zh", "ko", "japanese", "chinese", "korean") else current_text
            _process_words_for_learning(learning_src, force=True)
            
        if t_img is not None and state.out_instance:
            is_box = not getattr(state, "use_cv2_inpaint", True)
            tc = "#010101" if (is_box and getattr(state, "live_sub_bg_mode", "Semi-Transparent") == "None") else "#fe01fe"
            state.ui_queue.put(lambda img=t_img, tc=tc, force=is_box: _route_show_overlay(img, force_box=force, trans_color=tc))
    except Exception as e:
        import traceback
        log_sys(f"[ERROR] Background translation error: {e}")
        traceback.print_exc()
    finally:
        _bg_translation_active.clear()

# ==============================================================================
# ─── LIVE INPAINT ENGINE DISPATCH ─────────────────────────────────────────────
# ==============================================================================

def compute_active_inpaint_bbox(ocr_data, img_w, img_h):
    """Returns the full inpaint canvas bounding box without dynamic shrinking."""
    return (0, 0, img_w, img_h)

def _do_bg_live_inpaint(frame, ocr_data, current_text):
    """Dispatches Live Inpaint with dynamic expanding per-line transparency."""
    global _bg_translation_start_time
    _bg_translation_active.set()
    _bg_translation_start_time = time.time()
    try:
        src_lang_pre = str(getattr(state, "source_lang", "ja")).lower()
        if src_lang_pre in ("ja", "zh", "ko", "japanese", "chinese", "korean"):
            _process_words_for_learning("", force=True)
        else:
            _process_words_for_learning(current_text, force=True)
        state.last_rendered_envelopes = []
        state.accumulated_envelopes = []
        state.accumulated_inpaint_canvas = None
        state.live_translation_success = False
        t_img = process_translation_overlay(frame, ocr_data)
        if getattr(state, "live_translation_success", False) and t_img is not None:
            state.last_raw_ocr_text = current_text
            state.last_live_translation_data = (ocr_data, getattr(state, "last_turkish_translation", ""))
            src_lang = getattr(state, "source_lang", "ja")
            tr_text = getattr(state, "last_turkish_translation", "")
            learning_src = tr_text if src_lang in ("ja", "zh", "ko", "japanese", "chinese", "korean") else current_text
            _process_words_for_learning(learning_src, force=True)
            if state.out_instance:
                img_w, img_h = t_img.width, t_img.height
                envelope = (0, 0, img_w, img_h)
                new_patch = t_img.convert("RGBA")

                state.accumulated_inpaint_canvas = new_patch
                state.accumulated_envelopes = [envelope]
                state.last_rendered_envelopes = [envelope]
                state.ui_queue.put(lambda img=new_patch: _route_show_overlay(img, force_box=False, trans_color=None))
    except Exception as e:
        import traceback
        log_sys(f"[ERROR] Live Inpaint error: {e}")
        traceback.print_exc()
    finally:
        _bg_translation_active.clear()


def release_ocr_and_inpaint_vram():
    """
    Unloads RapidOCR and AI inpaint models from RAM and VRAM to free GPU memory for games.
    Thread-safe with onnx_lock to prevent access violations during active inference.
    """
    import sys
    import state
    from core.logger import log_sys

    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        # 1. Unload RapidOCR sessions and 2. Unload AI inpainting models
        _release_rapidocr_instance()
        unload_inpaint_models_only()

        # Clear PyTorch CUDA cache if torch is already loaded.
        if "torch" in sys.modules:
            try:
                torch = sys.modules["torch"]
                if hasattr(torch, "cuda") and torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.ipc_collect()
            except Exception:
                pass

    log_sys("[INFO] [LunaHook] OCR and Inpaint models successfully purged from VRAM.")


def release_ocr_and_inpaint_vram_fast():
    """Non-blocking shutdown teardown that releases ONNX references without waiting on active locks or GC."""
    global _ocr_instance, _current_rapidocr_lang, _current_ocr_tier
    lock = getattr(state, "onnx_lock", None)
    acquired = False
    if lock is not None:
        acquired = lock.acquire(blocking=False)
        if not acquired:
            return False
    try:
        inst = _ocr_instance
        if inst is not None:
            for comp_name in ("text_det", "text_rec", "text_cls"):
                comp = getattr(inst, comp_name, None)
                if comp is None:
                    continue
                for holder_name in ("infer", "session"):
                    holder = getattr(comp, holder_name, None)
                    if holder is not None and hasattr(holder, "session"):
                        try:
                            holder.session = None
                        except Exception:
                            pass
                if hasattr(comp, "session"):
                    try:
                        comp.session = None
                    except Exception:
                        pass
        _ocr_instance = None
        _current_rapidocr_lang = None
        _current_ocr_tier = None

        for attr, loading_attr in (("manga_aot", "manga_aot_loading"), ("lama_inpaint", "lama_loading")):
            model_obj = getattr(state, attr, None)
            if model_obj is not None:
                try:
                    if hasattr(model_obj, "sess"):
                        model_obj.sess = None
                    if hasattr(model_obj, "enabled"):
                        model_obj.enabled = False
                except Exception:
                    pass
                setattr(state, attr, None)
            setattr(state, loading_attr, False)
        return True
    finally:
        if acquired and lock is not None:
            lock.release()


def render_text_to_luna_box(translated_text, seq_id=None):
    """
    Renders pure text into the C# BabilBoxOverlay (or injected test double)
    with sequence-ID ordering protection.
    """
    if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
        return

    if not translated_text or not translated_text.strip():
        state.lunahook_box_visible = False
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.hide()
        return

    clean_text = translated_text.strip()
    state.lunahook_box_visible = True
    state.lunahook_inpaint_visible = False

    if getattr(state, "luna_out_instance", None):
        def _show_box(t=clean_text, s_id=seq_id):
            if s_id is not None and s_id != getattr(state, "lunahook_current_sequence_id", s_id):
                return
            state.lunahook_box_visible = True
            state.lunahook_inpaint_visible = False
            state.luna_out_instance.show_text(t)
        state.ui_queue.put(_show_box)
        return

    if getattr(state, "box_overlay_enabled", True):
        if getattr(state, "out_instance", None):
            state.ui_queue.put(lambda: state.out_instance.hide())
        from core.box_overlay_service import get_box_overlay_service
        svc = get_box_overlay_service()
        svc.sync_config()
        svc.show_text(
            clean_text,
            source_text=getattr(state, "last_lunahook_orig_text", ""),
            entry_id=getattr(state, "trans_counter", 0),
        )
        return

    if getattr(state, "out_instance", None):
        def _show_fallback_box(t=clean_text, s_id=seq_id):
            if s_id is not None and s_id != getattr(state, "lunahook_current_sequence_id", s_id):
                return
            state.lunahook_box_visible = True
            state.lunahook_inpaint_visible = False
            render_text_to_sub_box(t)
        state.ui_queue.put(_show_fallback_box)



def draw_lunahook_inpaint_text(clean_img_np, tr_text, text_groups=None, target_font_size=None, detected_char_h=None):
    """
    Renders translated text onto clean_img using Pillow FreeType2.
    Positions text across the target dialogue region, dynamically scaling font size proportionally to detected character dimensions.
    """
    from PIL import Image, ImageDraw
    import numpy as np
    from core.text_render import (
        PilFontMetrics,
        build_inpaint_font,
        draw_outlined_text,
        parse_hex_rgba,
    )

    img_h, img_w = clean_img_np.shape[:2]
    rgba_img = Image.fromarray(clean_img_np).convert("RGBA")
    draw = ImageDraw.Draw(rgba_img)

    # 1. Dialogue Margins & Coordinates from verified OCR groups
    pad_left = 32
    pad_top = 22
    char_h = detected_char_h if (detected_char_h and detected_char_h >= 12) else getattr(state, "last_detected_char_h", 24)
    all_boxes = []
    box_min_x = pad_left
    box_max_x = img_w - 32
    box_min_y = pad_top
    box_max_y = img_h - 16

    active_groups = text_groups if text_groups else getattr(state, "lunahook_last_text_groups", [])
    if active_groups:
        all_boxes = [box for group in active_groups for box in group if box and len(box) > 0]
        if all_boxes:
            box_min_x = min(min(b[0][0][0], b[0][3][0]) for b in all_boxes)
            box_max_x = max(max(b[0][1][0], b[0][2][0]) for b in all_boxes)
            box_min_y = min(min(b[0][0][1], b[0][1][1]) for b in all_boxes)
            box_max_y = max(max(b[0][2][1], b[0][3][1]) for b in all_boxes)

            char_heights = [abs(b[0][3][1] - b[0][0][1]) for b in all_boxes if abs(b[0][3][1] - b[0][0][1]) > 10]
            if char_heights:
                char_h = int(np.median(char_heights))
            # Align with detected dialogue left indent if within reasonable bounds (15-180px)
            if 15 <= box_min_x <= 180:
                pad_left = int(box_min_x)
            # Baseline top position from first line
            if 10 <= box_min_y <= int(img_h * 0.45):
                pad_top = int(box_min_y)

    # 2. Text layout boundaries: Use the full reading width of the dialogue box clamped to region
    pad_left = max(4, min(pad_left, max(4, img_w - 24)))
    dialogue_reading_w = max(img_w - pad_left - 24, int(box_max_x - pad_left))
    box_width = max(20, min(dialogue_reading_w, img_w - pad_left - 6))
    usable_h = max(20, img_h - 12)

    # 3. Typography setup
    font_family = getattr(state, "text_font_family", "Default")
    is_bold = bool(getattr(state, "text_font_bold", False))

    is_auto_font = getattr(state, "inpaint_font_size_auto", True)
    user_font_size = getattr(state, "inpaint_font_size", 22)

    if not is_auto_font and user_font_size and user_font_size >= 12:
        target_size = int(user_font_size)
    elif target_font_size and int(target_font_size) >= 12:
        target_size = int(target_font_size)
    elif char_h and char_h >= 14:
        target_size = max(18, min(55, int(round(char_h * 0.95))))
    else:
        target_size = max(18, min(45, int(user_font_size)))

    f_size = target_size
    words = tr_text.split()
    wrapped_lines = []
    min_allowed_size = 8

    font = build_inpaint_font(font_family, f_size, is_bold)
    fm = PilFontMetrics(font)
    total_h = fm.height()

    while f_size >= min_allowed_size:
        font = build_inpaint_font(font_family, f_size, is_bold)
        fm = PilFontMetrics(font)

        wrapped_lines = []
        cur_line = []
        for word in words:
            test = " ".join(cur_line + [word]) if cur_line else word
            if fm.horizontalAdvance(test) <= box_width:
                cur_line.append(word)
            else:
                if cur_line:
                    wrapped_lines.append(" ".join(cur_line))
                    cur_line = [word]
                else:
                    wrapped_lines.append(word)
        if cur_line:
            wrapped_lines.append(" ".join(cur_line))

        line_spacing = max(3, int(fm.height() * 0.15))
        total_h = len(wrapped_lines) * fm.height() + max(0, len(wrapped_lines) - 1) * line_spacing
        max_rendered_w = max((fm.horizontalAdvance(l) for l in wrapped_lines), default=0)
        fits_w = (pad_left + max_rendered_w) <= (img_w - 6)
        fits_h = (total_h + fm.descent()) <= usable_h
        if (not fits_h or not fits_w) and f_size > min_allowed_size:
            f_size -= 1
        else:
            break

    # Reflect dynamically computed font size to backend app proxy when auto font scaling is enabled.
    if is_auto_font and f_size and f_size >= 12 and getattr(state, "inpaint_font_size", None) != f_size:
        state.inpaint_font_size = f_size
        app_inst = getattr(state, "app_instance", None)
        if app_inst is not None and hasattr(app_inst, "notify_inpaint_font_size"):
            state.ui_queue.put(lambda sz=f_size, inst=app_inst: inst.notify_inpaint_font_size(sz))

    # Determine vertical position: center vertically for 3+ lines; preserve top alignment for 1-2 lines.
    if len(wrapped_lines) <= 2:
        opt_pad_top = pad_top
    else:
        opt_pad_top = max(8, min(pad_top, int((img_h - total_h) / 2)))

    # 4. Render text with high contrast stroke
    outline_enabled = bool(getattr(state, "trans_font_stroke", True))
    outline_width = int(getattr(state, "trans_stroke_width", 2) or 2)
    outline_rgba = parse_hex_rgba(getattr(state, "trans_stroke_color", "#0a0a0a"), (10, 10, 10, 255))
    text_rgba = parse_hex_rgba(getattr(state, "trans_text_color", "#ffffff"), (255, 255, 255, 255))

    font = build_inpaint_font(font_family, f_size, is_bold)
    fm = PilFontMetrics(font)
    line_spacing = max(3, int(fm.height() * 0.15))
    opt_pad_top = max(4, min(opt_pad_top, max(4, img_h - total_h - fm.descent() - 4)))

    curr_y = opt_pad_top + fm.ascent()
    max_line_w = 0
    for line in wrapped_lines:
        lw = fm.horizontalAdvance(line)
        if lw > max_line_w:
            max_line_w = lw
        draw_outlined_text(draw, pad_left, curr_y, line, font, text_rgba, outline_enabled, outline_width, outline_rgba)
        curr_y += fm.height() + line_spacing

    # Render target inpaint area without dynamic resizing.
    envelope = (0, 0, img_w, img_h)

    arr = np.array(rgba_img, dtype=np.uint8)
    arr[:, :, 3] = 255

    res_pil = Image.fromarray(arr, "RGBA")
    return res_pil, envelope


class InpaintContext:
    def __init__(self, frame=None, clean_img=None, text_groups=None, geom=None, detected_char_h=24, seq_id=None, has_boxes=False, failed=False, err=""):
        self.frame = frame
        self.clean_img = clean_img
        self.text_groups = text_groups if text_groups is not None else []
        self.geom = geom
        self.detected_char_h = detected_char_h
        self.seq_id = seq_id
        self.has_boxes = has_boxes
        self.failed = failed
        self.err = err


def prepare_lunahook_inpaint_context(seq_id=None, region=None, is_only_dots=False, is_stage2=False):
    """
    Captures the dedicated LunaHook inpaint dialogue region, detects text boxes via fast detection
    (without CRNN recognition score filtering), dilates the mask, and inpaints original characters.
    Caches state.lunahook_clean_bg for Dual Translate Stage 2 instant reuse.
    Returns: InpaintContext instance or None if superseded by newer sequence ID.
    """
    if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
        return None

    if not region or len(region) < 4:
        region = getattr(state, "lunahook_inpaint_region", None)
    if not region or len(region) < 4:
        profile = state.profiles.get(state.current_profile_id, {})
        region = profile.get("region")

    if not region or len(region) < 4:
        log_sys("[WARN] [LunaHook Inpaint] No valid Inpaint Region selected. Please select a region using 'Bölge Seç' in LunaHook tab.")
        return InpaintContext(failed=True, err="no_region", seq_id=seq_id)

    with lunahook_render_lock:
        try:
            if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
                return None

            tx = int(region[0])
            ty = int(region[1])
            tw = int(region[2] - region[0])
            th = int(region[3] - region[1])
            geom = [tx, ty, tw, th]

            # Do not restore stale overlays when capturing for a new dialogue context
            restore_ov = False
            frame = capture_screen(region=region, hide_overlays=True, restore_overlays=restore_ov)
            if frame is None or frame.size == 0:
                log_sys("[WARN] [LunaHook Inpaint] Failed to capture region frame.")
                return InpaintContext(failed=True, err="capture_failed", seq_id=seq_id, geom=geom)

            if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
                return None

            # Fast text detection (det-only, no rec / cls) to preserve short 1-3 char words
            ocr_data = detect_text_boxes_fast(frame)

            if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
                return None

            raw_boxes = ocr_data[0] if (ocr_data and ocr_data[0]) else []
            valid_boxes = []
            if raw_boxes:
                for item in raw_boxes:
                    pts = np.array(item[0], np.int32)
                    bx, by, bw, bh = cv2.boundingRect(pts)
                    if bw < 5 or bh < 5:
                        continue
                    # Verify text recognition score to reject non-text artwork (character limbs, clothing folds)
                    score = 1.0
                    if len(item) >= 2 and isinstance(item[1], (tuple, list)) and len(item[1]) >= 2:
                        try:
                            score = float(item[1][1])
                        except Exception:
                            score = 1.0
                    elif len(item) >= 3:
                        try:
                            score = float(item[2])
                        except Exception:
                            score = 1.0

                    if score < 0.25:
                        continue
                    valid_boxes.append(item)

            text_groups = []
            if valid_boxes:
                from core.text_utils import group_text_lines
                text_groups = group_text_lines(valid_boxes)

            if not text_groups:
                clean_img = frame.copy()
                state.lunahook_clean_bg = clean_img.copy()
                state.lunahook_clean_bg_seq_id = seq_id or getattr(state, "lunahook_current_sequence_id", 0)
                state.lunahook_last_text_groups = []
                state.lunahook_last_geom = geom
                return InpaintContext(
                    frame=frame,
                    clean_img=clean_img,
                    text_groups=[],
                    geom=geom,
                    seq_id=seq_id,
                    has_boxes=False
                )

            # Inpaint detected original characters and trailing/intermediate dots
            clean_img = frame.copy()
            mask = create_text_mask(frame, text_groups, is_only_dots=is_only_dots)
            if mask is not None and cv2.countNonZero(mask) > 0:
                clean_img = perform_inpaint(frame, mask)

            detected_char_h = 0
            all_b = [box for group in text_groups for box in group if box and len(box) > 0]
            heights = [abs(b[0][3][1] - b[0][0][1]) for b in all_b if abs(b[0][3][1] - b[0][0][1]) >= 10]
            if heights:
                detected_char_h = int(np.median(heights))
                state.last_detected_char_h = detected_char_h
            elif hasattr(state, "last_detected_char_h") and state.last_detected_char_h > 12:
                detected_char_h = state.last_detected_char_h

            if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
                return None

            # Cache cleaned background and metadata for instant Stage 2 envelope reuse
            state.lunahook_clean_bg = clean_img.copy()
            state.lunahook_clean_bg_seq_id = seq_id or getattr(state, "lunahook_current_sequence_id", 0)
            state.lunahook_last_text_groups = text_groups
            state.lunahook_last_geom = geom

            return InpaintContext(
                frame=frame,
                clean_img=clean_img,
                text_groups=text_groups,
                geom=geom,
                detected_char_h=detected_char_h,
                seq_id=seq_id,
                has_boxes=True
            )
        except Exception as e:
            import traceback
            log_sys(f"[ERROR] [LunaHook Inpaint] Failed to prepare inpaint context: {e}")
            traceback.print_exc()
            return InpaintContext(failed=True, err=str(e), seq_id=seq_id)


def finish_lunahook_inpaint_render(translated_text, inpaint_ctx, seq_id=None, is_only_dots=False):
    """
    Renders pure translated text onto clean_img from inpaint_ctx using high-contrast QPainter
    and displays the inpaint overlay seamlessly.
    When is_only_dots is True or text is empty, cleanly displays inpainted background without drawing text.
    Safely routes to subtitle box if inpaint_ctx is invalid or no text boxes were detected.
    """
    if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
        return

    is_blank = not translated_text or not translated_text.strip()
    if is_only_dots or is_blank:
        state.lunahook_inpaint_visible = False
        state.accumulated_inpaint_canvas = None
        state.accumulated_envelopes = []
        state.last_rendered_envelopes = []
        state.ui_queue.put(lambda: _route_hide_overlay())
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
        return

    clean_text = translated_text.strip()

    # Recovery if inpaint_ctx is None or failed: stay in inpaint mode on selected region
    if inpaint_ctx is None or inpaint_ctx.failed:
        region = getattr(state, "lunahook_inpaint_region", None)
        if not region or len(region) < 4:
            profile = state.profiles.get(state.current_profile_id, {})
            region = profile.get("region")
        if region and len(region) >= 4:
            tx = int(region[0])
            ty = int(region[1])
            tw = int(region[2] - region[0])
            th = int(region[3] - region[1])
            geom = [tx, ty, tw, th]
            clean_bg = getattr(state, "lunahook_clean_bg", None)
            if clean_bg is not None and clean_bg.shape[:2] == (th, tw):
                clean_img = clean_bg.copy()
            else:
                captured = capture_screen(region=region, hide_overlays=True, restore_overlays=False)
                clean_img = captured if (captured is not None and captured.size > 0) else np.full((th, tw, 3), 20, dtype=np.uint8)
            inpaint_ctx = InpaintContext(
                frame=clean_img,
                clean_img=clean_img,
                text_groups=getattr(state, "lunahook_last_text_groups", []),
                geom=geom,
                detected_char_h=getattr(state, "last_detected_char_h", 24),
                seq_id=seq_id,
                has_boxes=False
            )
        else:
            log_sys("[WARN] [LunaHook Inpaint] No valid region selected. Falling back to Subtitle Box.")
            state.lunahook_inpaint_visible = False
            render_text_to_luna_box(clean_text, seq_id=seq_id)
            return

    # Ensure clean_img is available
    if inpaint_ctx.clean_img is None:
        if inpaint_ctx.frame is not None:
            inpaint_ctx.clean_img = inpaint_ctx.frame.copy()
        elif getattr(state, "lunahook_clean_bg", None) is not None:
            inpaint_ctx.clean_img = state.lunahook_clean_bg.copy()
        elif inpaint_ctx.geom:
            inpaint_ctx.clean_img = np.full((inpaint_ctx.geom[3], inpaint_ctx.geom[2], 3), 20, dtype=np.uint8)

    if not inpaint_ctx.has_boxes:
        log_sys("[INFO] [LunaHook Inpaint] No text boxes detected in dialogue region. Rendering onto dialogue region using previous/default layout.")
        if not inpaint_ctx.text_groups and getattr(state, "lunahook_last_text_groups", None):
            inpaint_ctx.text_groups = state.lunahook_last_text_groups

    with lunahook_render_lock:
        try:
            if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
                return

            clean_img = inpaint_ctx.clean_img
            text_groups = inpaint_ctx.text_groups
            detected_char_h = inpaint_ctx.detected_char_h
            geom = inpaint_ctx.geom
            img_h, img_w = clean_img.shape[:2]

            target_fs = None if getattr(state, "inpaint_font_size_auto", True) else getattr(state, "inpaint_font_size", 22)
            t_img_rgba, envelope = draw_lunahook_inpaint_text(
                clean_img, clean_text, text_groups=text_groups, target_font_size=target_fs, detected_char_h=detected_char_h
            )

            # Preserve tight alpha mask from draw_lunahook_inpaint_text;
            # areas outside active text band (character limbs, clothing, artwork) remain 100% transparent.
            new_patch = t_img_rgba

            # Cache cleaned background and metadata to guarantee instant Stage 2 envelope reuse
            state.lunahook_clean_bg = clean_img.copy()
            state.lunahook_clean_bg_seq_id = seq_id or getattr(state, "lunahook_current_sequence_id", 0)
            state.lunahook_last_text_groups = text_groups
            state.lunahook_last_geom = geom

            state.accumulated_inpaint_canvas = new_patch
            state.accumulated_envelopes = [envelope]
            state.last_rendered_envelopes = [envelope]
            state.lunahook_last_rendered_seq_id = seq_id or getattr(state, "lunahook_current_sequence_id", 0)
            state.lunahook_inpaint_visible = True
            state.lunahook_box_visible = False

            def _show_inpaint(patch=new_patch, g=geom, s_id=seq_id):
                if s_id is not None and s_id != getattr(state, "lunahook_current_sequence_id", s_id):
                    return
                state.lunahook_inpaint_visible = True
                state.lunahook_box_visible = False
                _route_show_overlay(patch, force_box=False, trans_color=None, custom_geom=g)
            state.ui_queue.put(_show_inpaint)

            if getattr(state, "luna_out_instance", None):
                state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

        except Exception as e:
            import traceback
            log_sys(f"[ERROR] [LunaHook Inpaint] Failed to finish inpaint render: {e}")
            traceback.print_exc()


def render_lunahook_inpaint(translated_text, is_stage2=False, seq_id=None, is_only_dots=False):
    """
    Renders pure translation text directly onto the game screen within the dedicated LunaHook Inpaint Region,
    detecting text boxes in the region via fast DBNet detection, inpainting original characters,
    and rendering translated text inside a transparent canvas envelope with proportional typography.
    Supports Stage 2 Dual Translate fast path with zero OCR latency by reusing Stage 1 cleaned background and envelopes.
    """
    if seq_id is not None and seq_id != getattr(state, "lunahook_current_sequence_id", seq_id):
        return

    if is_only_dots:
        state.lunahook_inpaint_visible = False
        state.accumulated_inpaint_canvas = None
        state.accumulated_envelopes = []
        state.last_rendered_envelopes = []
        state.ui_queue.put(lambda: _route_hide_overlay())
        if getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())
        return

    if not translated_text or not translated_text.strip():
        if getattr(state, "out_instance", None):
            state.ui_queue.put(lambda: _route_hide_overlay())
        return

    clean_text = translated_text.strip()

    # Dedicated LunaHook Inpaint Region takes priority over general profile region
    region = getattr(state, "lunahook_inpaint_region", None)
    if not region or len(region) < 4:
        profile = state.profiles.get(state.current_profile_id, {})
        region = profile.get("region")

    if not region or len(region) < 4:
        log_sys("[WARN] [LunaHook Inpaint] No valid Inpaint Region selected. Please select a region using 'Bölge Seç' in LunaHook tab.")
        state.lunahook_inpaint_visible = False
        render_text_to_luna_box(clean_text, seq_id=seq_id)
        return

    tx = int(region[0])
    ty = int(region[1])
    tw = int(region[2] - region[0])
    th = int(region[3] - region[1])
    geom = [tx, ty, tw, th]

    # Fast path for Stage 2 Dual Translate: Reuse Stage 1 cleaned background & envelopes
    cached_bg = getattr(state, "lunahook_clean_bg", None)
    cached_geom = getattr(state, "lunahook_last_geom", None)
    is_geom_match = (cached_geom == geom) or (cached_bg is not None and cached_bg.shape[:2] == (th, tw))
    if is_stage2 and cached_bg is not None and is_geom_match:
        ctx = InpaintContext(
            frame=None,
            clean_img=cached_bg.copy(),
            text_groups=getattr(state, "lunahook_last_text_groups", []),
            geom=geom,
            detected_char_h=getattr(state, "last_detected_char_h", 24),
            seq_id=seq_id,
            has_boxes=True
        )
        finish_lunahook_inpaint_render(clean_text, ctx, seq_id=seq_id)
        return

    if is_stage2:
        # Fallback for Stage 2 without cached background: prepare context without restoring old overlay
        inpaint_ctx = prepare_lunahook_inpaint_context(seq_id=seq_id, region=region, is_only_dots=is_only_dots, is_stage2=True)
        finish_lunahook_inpaint_render(clean_text, inpaint_ctx, seq_id=seq_id, is_only_dots=is_only_dots)
        return

    # Synchronous full inpaint pipeline fallback
    inpaint_ctx = prepare_lunahook_inpaint_context(seq_id=seq_id, region=region, is_only_dots=is_only_dots)
    finish_lunahook_inpaint_render(clean_text, inpaint_ctx, seq_id=seq_id, is_only_dots=is_only_dots)


def render_text_to_sub_box(translated_text):
    """
    Renders pure text into the Box Translate overlay, routing through C# BabilBoxOverlay when enabled.
    """
    if not translated_text or not translated_text.strip():
        _route_hide_overlay()
        return

    if getattr(state, "box_overlay_enabled", True) or getattr(state, "active_box_type", "luna") == "luna":
        render_text_to_luna_box(translated_text)
        if getattr(state, "out_instance", None):
            state.ui_queue.put(lambda: state.out_instance.hide())
        return

    if getattr(state, "luna_out_instance", None):
        state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

    geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
    img_w, img_h = max(100, int(geom[2])), max(40, int(geom[3]))

    bg_mode = getattr(state, "live_sub_bg_mode", "Semi-Transparent")
    box_style = getattr(state, "live_sub_box_style", "Brackets")

    if bg_mode == "Semi-Transparent":
        img_pil = Image.new("RGBA", (img_w, img_h), (18, 20, 26, 255))
    elif bg_mode == "Solid":
        img_pil = Image.new("RGBA", (img_w, img_h), (14, 16, 20, 255))
    else:  # "None" (Transparent)
        img_pil = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))

    # Apply corner clipping if chamfered
    style_lower = str(box_style).lower()
    if style_lower in ["chamfer", "chamfered", "cut"]:
        cut = 12
        mask_img = Image.new("L", (img_w, img_h), 0)
        d_mask = ImageDraw.Draw(mask_img)
        poly = [
            (cut, 0), (img_w - 1 - cut, 0),
            (img_w - 1, cut), (img_w - 1, img_h - 1 - cut),
            (img_w - 1 - cut, img_h - 1), (cut, img_h - 1),
            (0, img_h - 1 - cut), (0, cut)
        ]
        d_mask.polygon(poly, fill=255)
        r, g, b, a = img_pil.split()
        img_pil.putalpha(ImageChops.multiply(a, mask_img))

    # Draw border frame
    border_color = getattr(state, "live_sub_border_color", "#ffffff")
    draw_f = ImageDraw.Draw(img_pil)
    draw_box_translate_frame(draw_f, img_w, img_h, border_color, box_style)

    # Render text using QPainter
    clean_text = translated_text.strip()
    t_img = draw_text_with_qpainter(img_pil, is_live_mode=True, is_box_mode=False, translated_blocks=[clean_text], text_groups=[[None, None]])
    if t_img is not None and getattr(state, "out_instance", None):
        tc = "#010101" if bg_mode == "None" else "#fe01fe"
        state.ui_queue.put(lambda img=t_img, tc=tc: _route_show_overlay(img, force_box=True, trans_color=tc))


def trigger_live_sub_redraw():
    """Redraws the live subtitle box immediately when dragged, resized, or setting changes."""
    if getattr(state, "box_overlay_enabled", True) and not getattr(state, "live_inpaint_mode", False):
        box_svc = getattr(state, "box_overlay_instance", None)
        if box_svc is not None and box_svc.is_running():
            box_svc.sync_config()
            last_tr = _resolve_latest_box_text()
            if last_tr:
                box_svc.show_text(last_tr, entry_id=getattr(state, "trans_counter", 0))
            return

    active_box = getattr(state, "active_box_type", "luna")
    if getattr(state, "textractor_mode", False) or getattr(state, "lunahook_mode", False) or active_box == "luna":
        last_tr = getattr(state, "last_turkish_translation", "")
        if not last_tr:
            cached_data = getattr(state, "last_live_translation_data", None)
            if cached_data and isinstance(cached_data, tuple) and len(cached_data) > 1:
                if isinstance(cached_data[1], str):
                    last_tr = cached_data[1]
                elif isinstance(cached_data[1], list) and cached_data[1]:
                    last_tr = " ".join(cached_data[1])
        if not last_tr:
            last_tr = getattr(state, "last_translated_text", "")
        if last_tr:
            if getattr(state, "out_instance", None):
                state.ui_queue.put(lambda: state.out_instance.hide())
            render_text_to_luna_box(last_tr)
            return
        elif getattr(state, "luna_out_instance", None):
            state.ui_queue.put(lambda: state.luna_out_instance.update())
            return
        elif not getattr(state, "region_lock", True) and getattr(state, "out_instance", None):
            state.ui_queue.put(lambda: _route_show_placeholder())
            return

    if getattr(state, "luna_out_instance", None) and not (getattr(state, "lunahook_mode", False) or getattr(state, "textractor_mode", False)):
        state.ui_queue.put(lambda: state.luna_out_instance.hide_overlay())

    cached_data = getattr(state, "last_live_translation_data", None)
    if cached_data is not None:
        cached_ocr, cached_blocks = cached_data
        try:
            t_img = process_translation_overlay(None, cached_ocr, cached_blocks)
            if t_img is not None and state.out_instance:
                tc = "#010101" if (not getattr(state, "use_cv2_inpaint", True) and getattr(state, "live_sub_bg_mode", "Semi-Transparent") == "None") else "#fe01fe"
                state.ui_queue.put(lambda img=t_img, tc=tc: _route_show_overlay(img, trans_color=tc))
        except Exception as e:
            log_sys(f"[ERROR] Background translation error: {e}")
    elif not getattr(state, "region_lock", True):
        if state.out_instance:
            state.ui_queue.put(lambda: _route_show_placeholder())


_bg_worker_wake_event = threading.Event()
_bg_wake_timer = None
_bg_wake_lock = threading.Lock()


def wake_background_ocr(delay=0.0):
    """Wakes the background OCR worker immediately or after a short settle delay."""
    global _bg_wake_timer
    with _bg_wake_lock:
        if _bg_wake_timer is not None:
            _bg_wake_timer.cancel()
            _bg_wake_timer = None
        if delay <= 0:
            _bg_worker_wake_event.set()
        else:
            t = threading.Timer(delay, _bg_worker_wake_event.set)
            t.daemon = True
            _bg_wake_timer = t
            t.start()


def _bg_worker_sleep(seconds):
    """Sleeps up to seconds while allowing early wakeup for fresh OCR word scans or shutdown."""
    if seconds <= 0 or state.shutdown_event.is_set():
        return
    _bg_worker_wake_event.wait(timeout=seconds)
    _bg_worker_wake_event.clear()


def background_worker_loop():
    while not state.shutdown_event.is_set():
        if state.input_locked:
            if state.shutdown_event.wait(0.5):
                break
            continue
            
        is_luna_connected = bool(
            getattr(state, "lunahook_connected", False)
            or getattr(state, "textractor_connected", False)
        )
        # Skip background OCR while LunaHook is actively connected.
        if is_luna_connected:
            if state.shutdown_event.wait(0.5):
                break
            continue
            
        if (getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False)) and getattr(state, "live_subtitle_paused", False):
            if state.shutdown_event.wait(0.2):
                break
            continue
            
        ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
        
        # Suppress redundant BoxTranslate redraw.
            
        # Bypass foreground check for live subtitle mode.
        is_active = True
        if not ((getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False)) and not getattr(state, "is_box_translate", False)):
            is_active = is_vn_active(ocr_region)
            
        if not is_active:
            if state.shutdown_event.wait(1.0):
                break
            continue
            
        word_learning_ocr = (
            getattr(state, "word_learning_enabled", False)
            or getattr(state, "in_game_word_translate", False)
        ) and not is_luna_connected
        if ocr_region and (state.auto_mode or getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False) or word_learning_ocr):
            try:
                if state.shutdown_event.is_set():
                    break
                img = capture_screen(region=ocr_region, force_mss=False, hide_overlays=False)
                if img is None:
                    if state.shutdown_event.wait(0.2):
                        break
                    continue

                if state.shutdown_event.is_set():
                    break
                # OCR on pristine raw screen
                t0 = time.time()
                res = perform_ocr(img)
                ocr_duration = time.time() - t0
                
                if res and res[0]:
                    img_h = img.shape[0]
                    res[0] = apply_smart_bg_filter(res[0])

                # Retry once with DXGI when MSS captures stale desktop behind a fullscreen game.
                if not state.shutdown_event.is_set() and not (res and res[0]) and get_last_capture_backend() == "mss" and is_foreground_fullscreen():
                    img_dxgi = capture_screen(region=ocr_region, prefer_dxgi=True, hide_overlays=False)
                    if img_dxgi is not None and not state.shutdown_event.is_set():
                        res_dxgi = perform_ocr(img_dxgi)
                        if res_dxgi and res_dxgi[0]:
                            res_dxgi[0] = apply_smart_bg_filter(res_dxgi[0])
                        if res_dxgi and res_dxgi[0]:
                            img = img_dxgi
                            res = res_dxgi
                            mark_foreground_needs_dxgi()
                            log_sys("[INFO] [Capture] Fullscreen capture switched to DXGI for active game.")

                if state.shutdown_event.is_set():
                    break

                raw_boxes = res[0] if res and res[0] else []
                current_text = ""
                if raw_boxes:
                    current_text = " ".join([box[1][0] for group in group_text_lines(raw_boxes) for box in group])
                    
                # --- Clean single-character OCR noise caused by UI cursors (C, S, ≡, =, etc.) ---
                import re
                current_text = re.sub(r'([\s\.\?!,;:\-\]\)]+)[^IaA\.\?!'"'"'”’]\s*$', r'\1', current_text).strip()
                
                if (state.bg_clean_enabled or getattr(state, "cv2_cache_enabled", False)) and not (getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False)):
                    update_clean_background(img, res)

                if state.auto_mode or getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False):
                    if getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False):
                        # ─── Live Subtitle Mode Logic ───
                        if getattr(state, "live_subtitle_paused", False):
                            if state.shutdown_event.wait(getattr(state, "live_ocr_interval", 0.1)):
                                break
                            continue
                            
                        import re
                        text_clean = re.sub(r'[^\w]', '', current_text.lower())
                        
                        # Filter out numbers and empty sequences
                        if text_clean.isdigit() or not text_clean:
                            current_text = ""
                            text_clean = ""
                            
                        if current_text == "":
                            keep_alive_s = getattr(state, "live_subtitle_keep_alive", 1.5)
                            ocr_interval = getattr(state, "live_ocr_interval", 0.1)
                            max_empty_ticks = max(1, int(keep_alive_s / max(0.01, ocr_interval)))

                            if getattr(state, "live_inpaint_mode", False):
                                state.live_inpaint_empty_ticks = getattr(state, "live_inpaint_empty_ticks", 0) + 1
                                if state.live_inpaint_empty_ticks >= max_empty_ticks:
                                    try:
                                        from core.live_inpaint_engine import clear_live_inpaint_cache
                                        clear_live_inpaint_cache()
                                    except Exception:
                                        pass
                                    if state.out_instance:
                                        state.ui_queue.put(lambda: _route_hide_overlay())
                                    _process_words_for_learning("", force=True)
                                    state.last_raw_ocr_text = ""
                                    state.last_auto_text = ""
                                    state.last_translated_text = ""
                                    state.last_turkish_translation = ""
                                    state.last_rendered_envelopes = []
                            else:
                                state.empty_ticks = getattr(state, "empty_ticks", 0) + 1
                                if state.empty_ticks >= max_empty_ticks:
                                    if getattr(state, "live_sub_keep_visible", False):
                                        try:
                                            t_img = process_translation_overlay(img, None, [])
                                            if t_img and state.out_instance:
                                                tc = "#010101" if (not getattr(state, "use_cv2_inpaint", True) and getattr(state, "live_sub_bg_mode", "Semi-Transparent") == "None") else "#fe01fe"
                                                state.ui_queue.put(lambda img=t_img, tc=tc: _route_show_overlay(img, trans_color=tc))
                                        except Exception:
                                            pass
                                    else:
                                        state.ui_queue.put(lambda: _route_hide_overlay())
                                    _process_words_for_learning("", force=True)
                                    state.last_raw_ocr_text = ""
                                    state.last_auto_text = ""
                                    state.last_translated_text = ""
                                    state.last_turkish_translation = ""
                                    state.tsuki_n = ""
                                    state.tsuki_tr = ""
                                    state.tsuki_layout = None
                                    if hasattr(state, "last_live_translation_data"):
                                        state.last_live_translation_data = None
                                else:
                                    pass
                        else:
                            state.empty_ticks = 0
                            state.live_inpaint_empty_ticks = 0
                            
                            # Debounce check ignoring punctuation and cursor symbols.
                            last_seen_clean = getattr(state, "last_seen_text_clean", "")
                            
                            if text_clean == last_seen_clean:
                                state.stable_ticks = getattr(state, "stable_ticks", 0) + 1
                            else:
                                state.last_seen_text_clean = text_clean
                                state.stable_ticks = 0
                                
                            last_translated = getattr(state, "last_raw_ocr_text", "")
                            last_translated_clean = re.sub(r'[^\w]', '', last_translated.lower())
                            
                            stable_req = 1
                            is_stable = getattr(state, "stable_ticks", 0) >= stable_req
                            
                            # Smart Translation Trigger
                            trigger_translation = False
                            if is_stable and text_clean != last_translated_clean:
                                trigger_translation = True
                                # Typo guard: ignore 1-2 character OCR flickering if the text didn't significantly change or append
                                if len(text_clean) > 0 and len(last_translated_clean) > 0:
                                    if abs(len(text_clean) - len(last_translated_clean)) <= 3:
                                        s = difflib.SequenceMatcher(None, last_translated_clean, text_clean)
                                        if s.ratio() > 0.90:
                                            trigger_translation = False
                                            
                                # If it's reading the Turkish text, prevent re-translation loop
                                if trigger_translation and not getattr(state, "live_sub_tsuki_mode", False):
                                    import re
                                    clean_curr = re.sub(r'\W+', '', text_clean).lower()
                                    
                                    possible_trs = [
                                        getattr(state, "last_turkish_translation", ""),
                                        getattr(state, "last_translated_text", ""),
                                        getattr(state, "tsuki_tr", "")
                                    ]
                                    cached_data = getattr(state, "last_live_translation_data", None)
                                    if cached_data and isinstance(cached_data, tuple) and len(cached_data) > 1:
                                        if isinstance(cached_data[1], str):
                                            possible_trs.append(cached_data[1])
                                        elif isinstance(cached_data[1], list):
                                            possible_trs.extend(cached_data[1])

                                    for turkish_tr in possible_trs:
                                        if turkish_tr and isinstance(turkish_tr, str):
                                            clean_tr = re.sub(r'\W+', '', turkish_tr).lower()
                                            if clean_curr and clean_tr:
                                                s = difflib.SequenceMatcher(None, clean_curr, clean_tr)
                                                # Only block if it is virtually the exact same text with similar length
                                                if s.ratio() > 0.85 and abs(len(clean_curr) - len(clean_tr)) <= 4:
                                                    trigger_translation = False
                                                    break
                            
                            if trigger_translation:
                                if _bg_translation_active.is_set() and time.time() - _bg_translation_start_time > _BG_TRANSLATION_TIMEOUT:
                                    log_sys("[WARN] [Live] Hanging process detected, force unlocking.")
                                    _bg_translation_active.clear()
                                    
                                if not _bg_translation_active.is_set():
                                    if getattr(state, "live_inpaint_mode", False):
                                        threading.Thread(
                                            target=_do_bg_live_inpaint,
                                            args=(img.copy(), res, current_text),
                                            daemon=True
                                        ).start()
                                    else:
                                        threading.Thread(
                                            target=_do_bg_translation,
                                            args=(img.copy(), res, current_text),
                                            daemon=True
                                        ).start()
                            else:
                                pass
                    else:
                        # ─── Auto Mode Processing ───
                        is_live = False
                        target_ticks = 2
                        import string
                        text_no_punct = current_text.replace(" ", "").translate(str.maketrans('', '', string.punctuation))
                        if current_text != "" and (not text_no_punct or text_no_punct.isdigit()):
                            current_text = ""
                            
                        if current_text == "":
                            state.empty_ticks = getattr(state, "empty_ticks", 0) + 1
                        else:
                            state.empty_ticks = 0
                            
                        if current_text != state.last_auto_text:
                            state.last_auto_text = current_text
                            state.stable_ticks = 0
                        elif current_text != "":
                            state.stable_ticks += 1
                            
                        if state.stable_ticks >= target_ticks and current_text != "":
                            turkish_tr = getattr(state, "last_turkish_translation", "")
                            last_raw = getattr(state, "last_raw_ocr_text", "")
                            
                            similarity = difflib.SequenceMatcher(None, current_text, last_raw).ratio()
                            
                            if current_text == turkish_tr or current_text == state.last_translated_text:
                                pass # Feedback loop
                            elif similarity < 0.8:
                                state.last_raw_ocr_text = current_text
                                state.last_translated_text = current_text
                                threading.Thread(
                                    target=_do_bg_translation,
                                    args=(img.copy(), res, current_text),
                                    daemon=True
                                ).start()
                    if word_learning_ocr and current_text and not getattr(state, "word_pool", None) and not _bg_translation_active.is_set():
                        src_lang_fb = str(getattr(state, "source_lang", "en")).lower()
                        is_cjk_fb = src_lang_fb in ("ja", "zh", "ko", "japanese", "chinese", "korean")
                        fallback_src = getattr(state, "last_turkish_translation", "") if is_cjk_fb else current_text
                        if fallback_src:
                            _process_words_for_learning(fallback_src, force=True)
                elif word_learning_ocr:
                    if current_text:
                        src_lang = getattr(state, "source_lang", "en")
                        is_cjk_src = src_lang in ("ja", "zh", "ko", "japanese", "chinese", "korean")
                        has_latin = any(c.isascii() and c.isalpha() for c in current_text)
                        # Keep Stage 1 translated vocabulary when screen still shows the same CJK text after manual translate.
                        same_as_last_manual = (
                            is_cjk_src
                            and not has_latin
                            and bool(getattr(state, "word_pool", None))
                            and current_text == getattr(state, "last_translated_text", "")
                        )
                        if not same_as_last_manual:
                            _process_words_for_learning(current_text, force=True)
                    else:
                        _process_words_for_learning("", force=True)
            except Exception as e: 
                log_sys(f"[ERROR] Background worker error: {e}")
                
        if getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False):
            sleep_time = getattr(state, "live_ocr_interval", 0.1)
        elif state.bg_clean_enabled:
            sleep_time = state.bg_ocr_interval
        elif getattr(state, "cv2_cache_enabled", False):
            sleep_time = getattr(state, "cv2_cache_interval", 1.0)
        elif getattr(state, "word_learning_enabled", False) or getattr(state, "in_game_word_translate", False):
            sleep_time = getattr(state, "word_learning_interval", 5.0)
        else:
            sleep_time = 1.0
        _bg_worker_sleep(sleep_time)

# --- Translate Now: fully thread-safe with deadlock protection ---
_translate_lock = threading.Lock()
_translate_in_progress = False
_translate_start_time = 0.0
_TRANSLATE_TIMEOUT = 30.0  # seconds — auto-reset if stuck

def translate_now():
    global _translate_in_progress, _translate_start_time
    
    current_time = time.time()
    if current_time - state.last_translate_time < 0.5:
        log_sys("[WARN] [Manual] Request frequency high, operation limited.")
        return 
    
    # Deadlock protection: if a previous translation has been running for too long, force-reset
    if _translate_in_progress:
        elapsed = current_time - _translate_start_time
        if elapsed < _TRANSLATE_TIMEOUT:
            log_sys("[WARN] [Manual] Translation in progress, new request ignored.")
            return
        else:
            log_sys(f"[WARN] [Manual] Operation timed out ({elapsed:.0f}s), lock resetting.")
            _translate_in_progress = False
    
    state.last_translate_time = current_time
    
    # Run the actual translation in a dedicated thread so the caller is never blocked
    def _do_translate():
        global _translate_in_progress, _translate_start_time
        
        # Use a lock to ensure only one translate thread runs at a time
        if not _translate_lock.acquire(blocking=False):
            log_sys("[WARN] [Manual] Failed to acquire operation lock.")
            return
        
        _translate_in_progress = True
        _translate_start_time = time.time()
        
        try:
            # Intercept the next translate trigger when auto font detection is armed.
            from core import font_classify_service
            armed_target = font_classify_service.consume_armed_target()
            if armed_target is not None:
                ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
                if not ocr_region:
                    from locales import tr
                    err_msg = tr("msg_font_auto_no_region")
                    font_classify_service._emit("fonts.auto_status", {"phase": "error", "armed": False, "target": armed_target, "message": err_msg})
                    font_classify_service._show_toast(err_msg)
                    return

                img = capture_screen(region=ocr_region, force_mss=False, hide_overlays=False)
                if img is None:
                    from locales import tr
                    err_msg = tr("msg_font_auto_failed")
                    font_classify_service._emit("fonts.auto_status", {"phase": "error", "armed": False, "target": armed_target, "message": err_msg})
                    font_classify_service._show_toast(err_msg)
                    return

                res = perform_ocr(img)
                if not (res and res[0]) and get_last_capture_backend() == "mss" and is_foreground_fullscreen():
                    img_dxgi = capture_screen(region=ocr_region, prefer_dxgi=True, hide_overlays=False)
                    if img_dxgi is not None:
                        res_dxgi = perform_ocr(img_dxgi)
                        if res_dxgi and res_dxgi[0]:
                            img = img_dxgi
                            res = res_dxgi
                            mark_foreground_needs_dxgi()

                from locales import tr
                cap_msg = tr("msg_font_auto_capturing")
                font_classify_service._emit("fonts.auto_status", {"phase": "analyzing", "armed": False, "target": armed_target, "message": cap_msg})
                font_classify_service._show_toast(cap_msg)
                boxes = res[0] if (res and res[0]) else []
                threading.Thread(
                    target=font_classify_service.run_auto_detect_on_capture,
                    args=(img, boxes, armed_target, getattr(state, "target_lang", "tr")),
                    name="BabilFontClassify",
                    daemon=True,
                ).start()
                return

            # Reset OCR caches while keeping New Text (tsuki) baseline across manual translations
            reset_ocr_translation_caches(preserve_tsuki=bool(getattr(state, "live_sub_tsuki_mode", False)))

            ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
            if not ocr_region:
                log_sys("[ERROR] [Manual] Region not defined for the selected profile.")
                return

            img = capture_screen(region=ocr_region, force_mss=False, hide_overlays=False)
            if img is None:
                log_sys("[ERROR] [Capture] Failed to take screenshot.")
                return
                
            res = perform_ocr(img)
            if res and res[0]:
                img_h = img.shape[0]
                res[0] = apply_smart_bg_filter(res[0])

            # Retry once with DXGI when MSS captures stale desktop behind a fullscreen game.
            if not (res and res[0]) and get_last_capture_backend() == "mss" and is_foreground_fullscreen():
                img_dxgi = capture_screen(region=ocr_region, prefer_dxgi=True, hide_overlays=False)
                if img_dxgi is not None:
                    res_dxgi = perform_ocr(img_dxgi)
                    if res_dxgi and res_dxgi[0]:
                        res_dxgi[0] = apply_smart_bg_filter(res_dxgi[0])
                    if res_dxgi and res_dxgi[0]:
                        img = img_dxgi
                        res = res_dxgi
                        mark_foreground_needs_dxgi()
                        log_sys("[INFO] [Capture] Fullscreen capture switched to DXGI for active game.")
                
            if res and res[0]:
                raw_ocr_text = " ".join([box[1][0] for group in group_text_lines(res[0]) for box in group])
                state.last_translated_text = raw_ocr_text
                src_lang_pre = str(getattr(state, "source_lang", "ja")).lower()
                if src_lang_pre in ("ja", "zh", "ko", "japanese", "chinese", "korean"):
                    _process_words_for_learning("", force=True)
                else:
                    _process_words_for_learning(raw_ocr_text, force=True)
                
                # --- BoxTranslate Logic ---
                is_box = not getattr(state, "use_cv2_inpaint", True)
                
                if is_box:
                    state.is_box_translate = True
                    
                try:
                    t_img = process_translation_overlay(img, res)
                    src_lang = getattr(state, "source_lang", "ja")
                    tr_text = getattr(state, "last_turkish_translation", "") or state.last_translated_text
                    learning_src = tr_text if src_lang in ("ja", "zh", "ko", "japanese", "chinese", "korean") else raw_ocr_text
                    _process_words_for_learning(learning_src, force=True)
                finally:
                    if is_box:
                        state.is_box_translate = False
                        
                if t_img is not None and state.out_instance:
                    # Dynamic transparent color
                    trans_color = "#fe01fe" # Default (Inpaint uses this to avoid game blacks tearing)
                    if is_box and getattr(state, "live_sub_bg_mode", "Semi-Transparent") == "None":
                        # Use near-black key color for transparent background to avoid chromatic artifacts.
                        trans_color = "#010101"
                        
                    target_geom = [ocr_region[0], ocr_region[1], ocr_region[2] - ocr_region[0], ocr_region[3] - ocr_region[1]] if not is_box else None
                    state.ui_queue.put(lambda img=t_img, force=is_box, tc=trans_color, geom=target_geom: _route_show_overlay(img, force_box=force, trans_color=tc, custom_geom=geom))
                
                elapsed = time.time() - _translate_start_time
                log_sys(f"[Process] Translation complete ({elapsed:.2f}s).")
            else:
                backend = get_last_capture_backend()
                ih, iw = img.shape[:2] if img is not None else (0, 0)
                is_blank = _is_frame_blank(img)
                log_sys(f"[WARN] [Manual] No text found to process. (backend={backend}, size={iw}x{ih}, blank={is_blank})")
                state.tsuki_n = ""
                state.tsuki_tr = ""
                _process_words_for_learning("", force=True)
                state.ui_queue.put(lambda: _route_hide_overlay())
                if (state.bg_clean_enabled or getattr(state, "cv2_cache_enabled", False)) and not getattr(state, "live_subtitle_mode", False):
                    update_clean_background(img, None)
        except Exception as e:
            log_sys(f"[ERROR] Manual translation failed: {e}")
        finally:
            _translate_in_progress = False
            _translate_lock.release()
    
    threading.Thread(target=_do_translate, daemon=True).start()

def reset_ocr_translation_caches(preserve_tsuki=False, preserve_word_pool=False):
    """Resets OCR, stability, and background caches; clears New Text state unless preserved."""
    with getattr(state, "bg_clean_lock", __import__("contextlib").nullcontext()):
        state.acc_clean_bg = None
        state.acc_mask = None
    state.last_rendered_envelopes = None
    state.last_live_translation_data = None
    if not preserve_tsuki:
        state.last_turkish_translation = ""
        state.tsuki_n = ""
        state.tsuki_tr = ""
    state.last_raw_ocr_text = ""
    state.last_auto_text = ""
    state.last_translated_text = ""
    state.last_seen_text_clean = ""
    state.stable_ticks = 0
    state.empty_ticks = 0
    state.live_inpaint_empty_ticks = 0
    try:
        from core.live_inpaint_engine import clear_live_inpaint_cache
        clear_live_inpaint_cache()
    except Exception:
        pass
    if not preserve_word_pool:
        _process_words_for_learning("", force=True)
