import os
import time
import threading
from PIL import Image
import numpy as np
from core.capture import capture_screen
import state
from core.logger import log_sys
from config import get_writable_dir

FMT_EXT_MAP = {
    "webp_lossy": "webp",
    "webp_lossless": "webp",
    "png": "png",
    "jxl_lossless": "jxl",
    "jxl_lossy": "jxl",
    "avif_lossless": "avif",
    "avif_lossy": "avif",
    "jpg": "jpg",
}

def save_screenshot_image(img, path, fmt_key, quality=95, effort_or_speed=None):
    """
    Saves a PIL Image based on format key, quality setting, and encoding effort/speed.
    Supported formats: WebP, PNG, JPEG XL, AVIF, and JPEG.
    """
    try:
        if fmt_key in ("webp_lossless", "webp_lossy"):
            method = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_webp_method", 6))
            method = max(0, min(6, method))
            if fmt_key == "webp_lossless":
                img.save(path, format="WEBP", lossless=True, method=method)
            else:
                img.save(path, format="WEBP", quality=int(quality), method=method)
            return True
        elif fmt_key == "png":
            compress_level = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_png_compress_level", 6))
            compress_level = max(0, min(9, compress_level))
            img.save(path, format="PNG", compress_level=compress_level)
            return True
        elif fmt_key in ("jxl_lossless", "jxl_lossy"):
            effort = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_jxl_effort", 7))
            effort = max(1, min(9, effort))
            try:
                import pillow_jxl
                if fmt_key == "jxl_lossless":
                    img.save(path, format="JXL", lossless=True, effort=effort)
                else:
                    img.save(path, format="JXL", quality=int(quality), effort=effort)
                return True
            except Exception as e:
                log_sys(f"[WARN] [Screenshot] JXL save failed ({e}), falling back to WebP.")
                alt_path = os.path.splitext(path)[0] + ".webp"
                fallback_method = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_webp_method", 6))
                fallback_method = max(0, min(6, fallback_method))
                if fmt_key == "jxl_lossless":
                    img.save(alt_path, format="WEBP", lossless=True, method=fallback_method)
                else:
                    img.save(alt_path, format="WEBP", quality=int(quality), method=fallback_method)
                return True
        elif fmt_key in ("avif_lossless", "avif_lossy"):
            speed = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_avif_speed", 8))
            speed = max(0, min(10, speed))
            try:
                if fmt_key == "avif_lossless":
                    img.save(path, format="AVIF", quality=100, subsampling="4:4:4", range="full", speed=speed)
                else:
                    img.save(path, format="AVIF", quality=int(quality), subsampling="4:4:4", range="full", speed=speed)
                return True
            except Exception as e:
                log_sys(f"[WARN] [Screenshot] AVIF save failed ({e}), falling back to WebP.")
                alt_path = os.path.splitext(path)[0] + ".webp"
                fallback_method = int(effort_or_speed) if effort_or_speed is not None else int(getattr(state, "screenshot_webp_method", 6))
                fallback_method = max(0, min(6, fallback_method))
                if fmt_key == "avif_lossless":
                    img.save(alt_path, format="WEBP", lossless=True, method=fallback_method)
                else:
                    img.save(alt_path, format="WEBP", quality=int(quality), method=fallback_method)
                return True
        elif fmt_key in ("jpg", "jpeg"):
            if img.mode in ("RGBA", "LA", "P"):
                rgb_img = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                rgb_img.paste(img, mask=img.split()[3] if len(img.split()) > 3 else None)
                rgb_img.save(path, format="JPEG", quality=int(quality), subsampling=0)
            elif img.mode not in ("RGB", "L"):
                img.convert("RGB").save(path, format="JPEG", quality=int(quality), subsampling=0)
            else:
                img.save(path, format="JPEG", quality=int(quality), subsampling=0)
            return True
        else:
            img.save(path)
            return True
    except Exception as e:
        log_sys(f"[ERROR] [Screenshot] Failed to save {path}: {e}")
        try:
            png_path = os.path.splitext(path)[0] + ".png"
            img.save(png_path, format="PNG")
        except Exception:
            pass
        return False

def get_active_game_title():
    """
    Dynamically retrieves and sanitizes the active game window title.
    Priority:
    1. Active foreground window (if it is not Babil itself).
    2. Target window from Theater mode (state.anime4k_target_title).
    3. Window underneath the current OCR region (if Babil is currently foreground).
    4. Fallback: state.current_game_title or 'Babil'.
    """
    title = ""
    try:
        import ctypes
        import os
        u32 = ctypes.windll.user32
        my_pid = os.getpid()

        # 1. Check foreground window
        hwnd = u32.GetForegroundWindow()
        fg_pid = ctypes.c_ulong()
        if hwnd:
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(fg_pid))

        # If foreground is Babil itself or 0:
        if not hwnd or fg_pid.value == my_pid:
            # Check theater mode target title first
            theater_title = getattr(state, "anime4k_target_title", "")
            if theater_title and theater_title.lower() not in ("babil", "babil gemini", "babil v5", "babil lite"):
                title = theater_title
            else:
                # Inspect window under the center of OCR region
                ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
                if ocr_region:
                    cx = int((ocr_region[0] + ocr_region[2]) / 2)
                    cy = int((ocr_region[1] + ocr_region[3]) / 2)
                    class POINT(ctypes.Structure):
                        _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]
                    hwnd_pt = u32.WindowFromPoint(POINT(cx, cy))
                    if hwnd_pt:
                        root_pt = u32.GetAncestor(hwnd_pt, 2)  # GA_ROOT
                        if root_pt:
                            pt_pid = ctypes.c_ulong()
                            u32.GetWindowThreadProcessId(root_pt, ctypes.byref(pt_pid))
                            if pt_pid.value != my_pid:
                                hwnd = root_pt
        
        # If we have a valid non-Babil hwnd and no title yet, query GetWindowTextW
        if not title and hwnd:
            length = u32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                u32.GetWindowTextW(hwnd, buff, length + 1)
                if buff.value:
                    cand = buff.value.strip()
                    if cand.lower() not in ("babil", "babil gemini", "babil v5", "babil lite"):
                        title = cand
    except Exception as e:
        log_sys(f"[WARN] [Screenshot] Failed to get active window title: {e}")

    if not title:
        title = getattr(state, "current_game_title", "") or getattr(state, "anime4k_target_title", "") or "Babil"

    # Sanitize invalid Windows filesystem characters (<>:"/\|?* and control codes 0x00-0x1F)
    # Preserves spaces, parentheses, brackets, dots, dashes, and Unicode characters
    import re
    safe_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', title).strip('. ').strip()
    if not safe_title.strip('. _'):
        safe_title = "Babil"

    if safe_title != "Babil":
        setattr(state, "current_game_title", safe_title)

    return safe_title

def validate_directory_path(path_str):
    """
    Validates whether a given path string is a valid, absolute, accessible Windows directory path.
    Returns: (is_valid: bool, reason: str, normalized_path: str)
    """
    if not path_str or not isinstance(path_str, str) or not path_str.strip():
        return True, "empty", ""
    clean = os.path.normpath(path_str.strip())
    drive = os.path.splitdrive(clean)[0]
    if not os.path.isabs(clean) or not drive:
        return False, "not_absolute", clean
    if not os.path.exists(drive + "\\"):
        return False, "drive_not_found", clean
    rest = clean[len(drive):]
    if any(c in rest for c in '<>"|?*:'):
        return False, "invalid_chars", clean
    if os.path.exists(clean) and not os.path.isdir(clean):
        return False, "is_file", clean
    try:
        ancestor = clean
        while ancestor and not os.path.exists(ancestor):
            parent = os.path.dirname(ancestor)
            if parent == ancestor:
                break
            ancestor = parent
        if not os.path.exists(ancestor) or not os.path.isdir(ancestor):
            return False, "parent_not_found", clean
    except Exception:
        return False, "error", clean
    return True, "valid", clean

def get_screenshot_raw_save_dir(game_title=None):
    """
    Returns the target directory for saving RAW screenshots.
    If a custom directory is specified, uses that.
    Otherwise defaults to self-contained portable directory:
    <AppDir>/Screenshots/<GameTitle>/
    """
    custom_dir = getattr(state, "screenshot_raw_save_dir", "") or getattr(state, "screenshot_save_dir", "")
    valid, _, clean = validate_directory_path(custom_dir)
    if valid and clean:
        try:
            if not os.path.exists(clean):
                os.makedirs(clean, exist_ok=True)
            if os.path.isdir(clean):
                return clean
        except Exception as e:
            log_sys(f"[WARN] [Screenshot] Raw directory creation failed ({clean}): {e}")

    safe_title = game_title or get_active_game_title()
    default_dir = os.path.join(get_writable_dir(), "Screenshots", safe_title)
    try:
        os.makedirs(default_dir, exist_ok=True)
    except Exception as e:
        log_sys(f"[WARN] [Screenshot] Default Screenshots directory creation failed: {e}")
        default_dir = os.path.join(get_writable_dir(), "Screenshots")
        os.makedirs(default_dir, exist_ok=True)
    return default_dir

def get_screenshot_processed_save_dir(game_title=None):
    """
    Returns the target directory for saving PROCESSED screenshots.
    If a custom directory is specified, uses that.
    Otherwise defaults to:
    <AppDir>/Screenshots/<GameTitle>/Processed/
    """
    custom_dir = getattr(state, "screenshot_processed_save_dir", "")
    valid, _, clean = validate_directory_path(custom_dir)
    if valid and clean:
        try:
            if not os.path.exists(clean):
                os.makedirs(clean, exist_ok=True)
            if os.path.isdir(clean):
                return clean
        except Exception as e:
            log_sys(f"[WARN] [Screenshot] Processed directory creation failed ({clean}): {e}")

    safe_title = game_title or get_active_game_title()
    raw_dir = get_screenshot_raw_save_dir(safe_title)
    proc_dir = os.path.join(raw_dir, "Processed")
    try:
        os.makedirs(proc_dir, exist_ok=True)
    except Exception as e:
        log_sys(f"[WARN] [Screenshot] Default Processed directory creation failed: {e}")
        proc_dir = raw_dir
    return proc_dir

def get_screenshot_save_dir():
    """Backward compatibility alias."""
    return get_screenshot_raw_save_dir()

_last_screenshot_time = 0

def take_dual_screenshot():
    global _last_screenshot_time
    now = time.time()
    if now - _last_screenshot_time < 1.0:
        return
    _last_screenshot_time = now

    # Capture active game window title immediately at trigger time
    active_title = get_active_game_title()

    def _run():
        try:
            import ctypes
            import re
            
            # 1. Capture the raw screen
            use_mss = getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False)
            raw_img_np = capture_screen(force_mss=use_mss)
                
            if raw_img_np is None:
                raise ValueError("Failed to take screenshot.")
                
            # OpenCV inpaint requires 1 or 3 channel images. If 4 channels (RGBA/BGRA), convert to RGB.
            if len(raw_img_np.shape) == 3 and raw_img_np.shape[2] == 4:
                import cv2
                raw_img_np = cv2.cvtColor(raw_img_np, cv2.COLOR_RGBA2RGB)
            
            # Create PIL raw image
            raw_img = Image.fromarray(raw_img_np)
            
            # 2. Get Region and Run OCR
            from core.ocr_engine import perform_ocr, apply_smart_bg_filter, process_translation_overlay
            
            ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
            res = None
            cropped_img = None
            crop_bounds = None
            
            if ocr_region:
                x1, y1, x2, y2 = ocr_region
                h, w = raw_img_np.shape[:2]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                if x2 > x1 and y2 > y1:
                    crop_bounds = (x1, y1, x2, y2)
                    cropped_img = raw_img_np[y1:y2, x1:x2]
                    res = perform_ocr(cropped_img)
                else:
                    res = perform_ocr(raw_img_np)
            else:
                res = perform_ocr(raw_img_np)

            if res and res[0]:
                res[0] = apply_smart_bg_filter(res[0])
                
            # Determine if text is detected
            has_text = False
            total_chars = 0
            has_cjk = False
            from core.text_utils import is_cjk_char
            if res and res[0]:
                img_h = raw_img_np.shape[0]
                cleaned_boxes = res[0]
                valid_boxes = []
                for box in cleaned_boxes:
                    pts, (text, conf) = box
                    txt = text.strip()
                    clean = "".join(c for c in txt if c.isalnum() or is_cjk_char(c))
                    if clean and (conf is None or conf >= 0.25):
                        valid_boxes.append(box)
                        total_chars += len(clean)
                        if any(is_cjk_char(c) for c in clean):
                            has_cjk = True
                res[0] = valid_boxes
                has_text = len(valid_boxes) > 0

            safe_title = active_title or get_active_game_title()
            raw_dir = get_screenshot_raw_save_dir(safe_title)
            proc_dir = get_screenshot_processed_save_dir(safe_title)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            from locales import tr

            cg_enabled = getattr(state, "screenshot_cg_mode_enabled", True)
            min_chars = getattr(state, "screenshot_cg_min_chars", 10)
            # In Japanese/CJK texts, sentences are information-dense; if genuine CJK characters are detected, treat as dialogue.
            is_cg = cg_enabled and (not has_text or (total_chars < min_chars and not has_cjk))

            if is_cg:
                # CG Mode: Save raw image without overlay processing when text count is below threshold.
                cg_fmt = getattr(state, "screenshot_cg_format", "webp_lossless")
                fmt_key = cg_fmt
                is_lossless = fmt_key in ("webp_lossless", "png", "jxl_lossless", "avif_lossless")
                quality = 100 if is_lossless else getattr(state, "screenshot_cg_quality", 90)
                ext = FMT_EXT_MAP.get(fmt_key, "webp")
                
                raw_path = os.path.join(raw_dir, f"{safe_title}_raw_{timestamp}.{ext}")
                
                # Check Upscale for CG Mode
                if getattr(state, "anime4k_enabled", False) or getattr(state, "anime4k_screenshot_upscale", False):
                    try:
                        import core.pyanime4k_service as py4k
                        import ctypes
                        u32 = ctypes.windll.user32
                        target_w = max(1920, u32.GetSystemMetrics(0))
                        target_h = max(1080, u32.GetSystemMetrics(1))
                        model = getattr(state, "anime4k_model", "anime4k-l")
                        fill = getattr(state, "anime4k_fill_screen", True)
                        if raw_img_np.shape[1] < target_w or raw_img_np.shape[0] < target_h:
                            raw_up = py4k.upscale_image(raw_img_np, target_w, target_h, model=model, fill_screen=fill)
                            raw_img = Image.fromarray(raw_up)
                            log_sys(f"[INFO] [Screenshot] CG Upscale applied ({target_w}x{target_h}, {model}).")
                    except Exception as e:
                        log_sys(f"[WARN] [Screenshot] CG upscale failed: {e}")

                # Resolve CG effort/speed based on chosen format
                if "webp" in fmt_key:
                    cg_effort = getattr(state, "screenshot_cg_webp_method", 6)
                elif "avif" in fmt_key:
                    cg_effort = getattr(state, "screenshot_cg_avif_speed", 8)
                elif "jxl" in fmt_key:
                    cg_effort = getattr(state, "screenshot_cg_jxl_effort", 7)
                elif fmt_key == "png":
                    cg_effort = getattr(state, "screenshot_cg_png_compress_level", 6)
                else:
                    cg_effort = None

                # Save single raw capture in CG mode.
                save_screenshot_image(raw_img, raw_path, fmt_key, quality, effort_or_speed=cg_effort)
                
                msg = tr("msg_screenshot_cg_saved", fmt=ext.upper())
                log_sys(f"[INFO] [Capture] CG Mode ({total_chars} chars < {min_chars}) -> Saved clean CG (duplicate processed skipped): {raw_path}")
            else:
                # Process standard dual capture with translation overlay.
                if has_text:
                    orig_live = getattr(state, "live_subtitle_mode", False)
                    orig_bg_clean = getattr(state, "bg_clean_enabled", False)
                    orig_cv2_cache = getattr(state, "cv2_cache_enabled", False)
                    orig_is_box = getattr(state, "is_box_translate", False)
                    orig_use_cv2 = getattr(state, "use_cv2_inpaint", True)
                    
                    state.live_subtitle_mode = False
                    state.bg_clean_enabled = False
                    state.cv2_cache_enabled = False
                    
                    if orig_bg_clean or orig_cv2_cache:
                        state.use_cv2_inpaint = True
                        
                    if not getattr(state, "use_cv2_inpaint", True):
                        state.is_box_translate = True
                    
                    try:
                        if cropped_img is not None and crop_bounds is not None and not getattr(state, "is_box_translate", False):
                            processed_crop = process_translation_overlay(cropped_img.copy(), res)
                            if processed_crop is not None:
                                processed_full = raw_img.copy()
                                crop_pil = processed_crop if isinstance(processed_crop, Image.Image) else Image.fromarray(processed_crop)
                                rx1, ry1, _, _ = crop_bounds
                                if crop_pil.mode == "RGBA":
                                    processed_full.paste(crop_pil.convert("RGB"), (rx1, ry1), crop_pil.split()[3])
                                else:
                                    processed_full.paste(crop_pil.convert("RGB"), (rx1, ry1))
                                processed_img = processed_full
                            else:
                                processed_img = None
                        else:
                            processed_img = process_translation_overlay(raw_img_np.copy(), res)
                    except Exception as e:
                        log_sys(f"[ERROR] [Screenshot] Translation overlay processing failed: {e}")
                        processed_img = None
                    finally:
                        state.live_subtitle_mode = orig_live
                        state.bg_clean_enabled = orig_bg_clean
                        state.cv2_cache_enabled = orig_cv2_cache
                        state.is_box_translate = orig_is_box
                        state.use_cv2_inpaint = orig_use_cv2
                else:
                    processed_img = raw_img
                
                if processed_img is None:
                    processed_img = raw_img

                # Check Upscale for Screenshots
                if getattr(state, "anime4k_enabled", False) or getattr(state, "anime4k_screenshot_upscale", False):
                    try:
                        import core.pyanime4k_service as py4k
                        import ctypes
                        u32 = ctypes.windll.user32
                        target_w = max(1920, u32.GetSystemMetrics(0))
                        target_h = max(1080, u32.GetSystemMetrics(1))
                        model = getattr(state, "anime4k_model", "anime4k-l")
                        fill = getattr(state, "anime4k_fill_screen", True)
                        if raw_img_np.shape[1] < target_w or raw_img_np.shape[0] < target_h:
                            raw_up = py4k.upscale_image(raw_img_np, target_w, target_h, model=model, fill_screen=fill)
                            raw_img = Image.fromarray(raw_up)
                            if isinstance(processed_img, np.ndarray):
                                proc_up = py4k.upscale_image(processed_img, target_w, target_h, model=model, fill_screen=fill)
                                processed_img = Image.fromarray(proc_up)
                            elif isinstance(processed_img, Image.Image):
                                proc_np = np.array(processed_img)
                                proc_up = py4k.upscale_image(proc_np, target_w, target_h, model=model, fill_screen=fill)
                                processed_img = Image.fromarray(proc_up)
                            log_sys(f"[INFO] [Screenshot] Upscale applied ({target_w}x{target_h}, {model}).")
                    except Exception as e:
                        log_sys(f"[WARN] [Screenshot] Upscale failed: {e}")
                
                fmt_key = getattr(state, "screenshot_format", "webp_lossless")
                quality = getattr(state, "screenshot_quality", 95)
                ext = FMT_EXT_MAP.get(fmt_key, "webp")

                if "webp" in fmt_key:
                    std_effort = getattr(state, "screenshot_webp_method", 6)
                elif "avif" in fmt_key:
                    std_effort = getattr(state, "screenshot_avif_speed", 8)
                elif "jxl" in fmt_key:
                    std_effort = getattr(state, "screenshot_jxl_effort", 7)
                elif fmt_key == "png":
                    std_effort = getattr(state, "screenshot_png_compress_level", 6)
                else:
                    std_effort = None

                processed_path = os.path.join(proc_dir, f"{safe_title}_processed_{timestamp}.{ext}")
                raw_path = os.path.join(raw_dir, f"{safe_title}_raw_{timestamp}.{ext}")
                
                save_screenshot_image(processed_img, processed_path, fmt_key, quality, effort_or_speed=std_effort)
                save_screenshot_image(raw_img, raw_path, fmt_key, quality, effort_or_speed=std_effort)
                
                msg = tr("msg_screenshot_saved", fmt=ext.upper())
                log_sys(f"[INFO] [Capture] Dual screenshots saved ({ext.upper()} Q={quality}): {processed_path}")
            
            if state.overlay_instance:
                state.ui_queue.put(lambda: state.overlay_instance.show_message(msg))
                
        except Exception as e:
            import traceback
            log_sys(f"[ERROR] [Screenshot] Failed to save image: {e}")
            traceback.print_exc()

    threading.Thread(target=_run, daemon=True).start()
