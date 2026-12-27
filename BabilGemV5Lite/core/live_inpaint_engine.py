import time
import re
import difflib
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

import state
from core.text_utils import group_text_lines
from core.translation import google_js_translate
from core.logger import log_sys, log_ocr, log_trans

_live_inpaint_state = {
    "n_text": "",
    "tr_text": "",
    "last_raw_text": "",
    "layout_cache": None,
    "last_frame_img": None
}

def clear_live_inpaint_cache():
    """Completely flushes all cached Live Inpaint text, layout, and image states."""
    global _live_inpaint_state
    _live_inpaint_state["n_text"] = ""
    _live_inpaint_state["tr_text"] = ""
    _live_inpaint_state["last_raw_text"] = ""
    _live_inpaint_state["layout_cache"] = None
    _live_inpaint_state["last_frame_img"] = None
    state.live_inpaint_empty_ticks = 0
    state.accumulated_inpaint_canvas = None
    state.accumulated_envelopes = []
    state.last_rendered_envelopes = []

def create_tight_text_mask(img, text_boxes, pad=5):
    """
    Delegates to core.text_mask.build_text_mask for seed-anchored geodesic text masking
    while preserving the legacy text_boxes list interface.
    """
    from core.text_mask import build_text_mask
    if not text_boxes:
        if img is not None and hasattr(img, "shape") and len(img.shape) >= 2:
            return np.zeros(img.shape[:2], dtype=np.uint8)
        return np.zeros((0, 0), dtype=np.uint8)
    return build_text_mask(img, [text_boxes])

from PIL import Image, ImageDraw, ImageFont

_font_cache = {}

def get_pil_font(font_family, font_size, is_bold=False):
    key = (font_family, font_size, is_bold)
    if key in _font_cache:
        return _font_cache[key]
        
    candidates = []
    if is_bold:
        candidates += ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "tahomabd.ttf"]
    else:
        candidates += ["segoeui.ttf", "arial.ttf", "calibri.ttf", "tahoma.ttf"]
        
    loaded_font = None
    for cand in candidates:
        try:
            loaded_font = ImageFont.truetype(cand, font_size)
            break
        except Exception:
            try:
                import os
                win_path = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", cand)
                if os.path.exists(win_path):
                    loaded_font = ImageFont.truetype(win_path, font_size)
                    break
            except Exception:
                pass
                
    if loaded_font is None:
        try:
            loaded_font = ImageFont.load_default()
        except Exception:
            pass
            
    _font_cache[key] = loaded_font
    return loaded_font

def render_inpaint_patch_text(crop_pil, tr_text, original_boxes, rel_x_offset=0, rel_y_offset=0):
    """
    Renders translated text onto the inpainted crop using thread-safe PIL ImageDraw.
    """
    img_w, img_h = crop_pil.width, crop_pil.height
    result_img = crop_pil.copy()
    draw = ImageDraw.Draw(result_img)
    
    font_family = getattr(state, "text_font_family", "Default")
    is_bold = getattr(state, "text_font_bold", False)
    
    heights = [abs(b[0][3][1] - b[0][0][1]) for b in original_boxes]
    median_h = int(np.median(heights)) if heights else 24
    is_auto_font = getattr(state, "inpaint_font_size_auto", True)
    user_font_size = int(getattr(state, "inpaint_font_size", 22) or 22)
    if not is_auto_font and user_font_size >= 8:
        font_size = user_font_size
    else:
        font_size = max(13, min(42, int(median_h * 0.90)))
    
    outline_enabled = getattr(state, "trans_font_stroke", True)
    outline_width = getattr(state, "trans_stroke_width", 2) if outline_enabled else 0
    outline_color = getattr(state, "trans_stroke_color", "#0a0a0a")
    text_color = getattr(state, "trans_text_color", "#ffffff")
    
    words = tr_text.split()
    target_width = max(20, img_w - 16)
    
    while font_size >= 8:
        font = get_pil_font(font_family, font_size, is_bold)
        wrapped_lines = []
        current_line = []
        max_line_w = 0
        for word in words:
            test_line = ' '.join(current_line + [word]) if current_line else word
            bbox = font.getbbox(test_line)
            w = (bbox[2] - bbox[0]) if bbox else len(test_line) * font_size * 0.6
            if w <= target_width:
                current_line.append(word)
            else:
                if current_line:
                    joined = ' '.join(current_line)
                    jb = font.getbbox(joined)
                    max_line_w = max(max_line_w, (jb[2] - jb[0]) if jb else len(joined) * font_size * 0.6)
                    wrapped_lines.append(joined)
                    current_line = [word]
                else:
                    wb = font.getbbox(word)
                    max_line_w = max(max_line_w, (wb[2] - wb[0]) if wb else len(word) * font_size * 0.6)
                    wrapped_lines.append(word)
        if current_line:
            joined = ' '.join(current_line)
            jb = font.getbbox(joined)
            max_line_w = max(max_line_w, (jb[2] - jb[0]) if jb else len(joined) * font_size * 0.6)
            wrapped_lines.append(joined)
            
        line_height = int(font_size * 1.3)
        total_text_h = len(wrapped_lines) * line_height
        if (total_text_h > (img_h - 6) or max_line_w > target_width) and font_size > 8:
            font_size -= 1
        else:
            break
            
    font = get_pil_font(font_family, font_size, is_bold)
    line_height = int(font_size * 1.3)
    total_text_h = len(wrapped_lines) * line_height
    curr_y = max(2, int((img_h - total_text_h) / 2))
    
    for line in wrapped_lines:
        bbox = font.getbbox(line)
        line_w = (bbox[2] - bbox[0]) if bbox else len(line) * font_size * 0.6
        line_x = max(4, min(int((img_w - line_w) / 2), max(4, img_w - line_w - 4)))
        
        if outline_enabled and outline_width > 0:
            draw.text(
                (line_x, curr_y),
                line,
                font=font,
                fill=text_color,
                stroke_width=outline_width,
                stroke_fill=outline_color
            )
        else:
            draw.text(
                (line_x, curr_y),
                line,
                font=font,
                fill=text_color
            )
        curr_y += line_height
        
    return result_img

def process_live_inpaint_frame(frame, ocr_data):
    """
    Main Live Inpaint processing pipeline:
    1. Checks text presence and delta.
    2. Groups dialogue lines according to placement_mode.
    3. Builds bounding box envelope.
    4. Runs fast Telea inpaint (~2ms) and feathers edges.
    5. Typeset translated text and return transparent RGBA canvas.
    """
    global _live_inpaint_state
    
    if frame is None or not ocr_data or not ocr_data[0]:
        return None
        
    img_h, img_w = frame.shape[:2]
    all_boxes = ocr_data[0]
    
    # 1. Clean raw text & cursor noise (💧, cursors, trailing symbols)
    text_groups = group_text_lines(all_boxes)
    if not text_groups:
        return None
        
    group_texts = [" ".join([box[1][0] for box in g]) for g in text_groups]
    full_current_text = " ".join([gt.strip() for gt in group_texts if gt.strip()])
    full_current_text = re.sub(r'([\s\.\?!,;:\-\]\)]+)[^IaA\.\?!'"'"'”’\w]\s*$', r'\1', full_current_text).strip()
    
    clean_curr = re.sub(r'[^\w]', '', full_current_text.lower())
    if not clean_curr or clean_curr.isdigit():
        return None
        
    N = _live_inpaint_state["n_text"]
    clean_n = re.sub(r'[^\w]', '', N.lower())
    
    # OCR Dropout protection: if read is temporarily shorter by 1-2 chars but subset of N, preserve N
    if len(clean_curr) > 0 and len(clean_curr) < len(clean_n) - 2:
        if clean_curr in clean_n:
            full_current_text = N
            clean_curr = clean_n
            
    text_changed = (clean_curr != clean_n)
    
    # SequenceMatcher typo guard: if text is 90%+ identical and length delta <= 2 chars, it's OCR flicker
    if text_changed and len(clean_curr) > 0 and len(clean_n) > 0:
        if abs(len(clean_curr) - len(clean_n)) <= 2:
            if difflib.SequenceMatcher(None, clean_n, clean_curr).ratio() > 0.90:
                text_changed = False
                
    if text_changed:
        log_ocr(full_current_text, is_raw=True)
        tr = str(google_js_translate(full_current_text) or "").strip()
        if tr and not tr.startswith("[Sistem]") and not tr.startswith("[System]"):
            _live_inpaint_state["tr_text"] = tr
            _live_inpaint_state["n_text"] = full_current_text
            log_trans(tr)
        else:
            return _live_inpaint_state.get("last_frame_img")
            
    tr_text = _live_inpaint_state.get("tr_text", "")
    if not tr_text:
        return None
        
    # 2. Extract bounding envelope of the active dialogue text group
    all_pts = []
    flat_boxes = [box for group in text_groups for box in group]
    for box in flat_boxes:
        all_pts.append(np.array(box[0]))
        
    if not all_pts:
        return None
        
    all_pts = np.vstack(all_pts)
    g_min_x, g_max_x = int(np.min(all_pts[:, 0])), int(np.max(all_pts[:, 0]))
    g_min_y, g_max_y = int(np.min(all_pts[:, 1])), int(np.max(all_pts[:, 1]))
    
    # 10px generous padding to safely encompass shadow/glow and descenders
    pad_x, pad_y = 12, 8
    c_x1 = max(0, g_min_x - pad_x)
    c_y1 = max(0, g_min_y - pad_y)
    c_x2 = min(img_w, g_max_x + pad_x)
    c_y2 = min(img_h, g_max_y + pad_y)
    
    crop_w = c_x2 - c_x1
    crop_h = c_y2 - c_y1
    if crop_w < 10 or crop_h < 10:
        return None
        
    # 3. Create tight mask & perform anti-poisoning Telea Inpainting
    mask = create_tight_text_mask(frame, flat_boxes, pad=5)
    crop_img = np.ascontiguousarray(frame[c_y1:c_y2, c_x1:c_x2])
    crop_mask = np.ascontiguousarray(mask[c_y1:c_y2, c_x1:c_x2])

    from core.text_mask import inpaint_cv2_anti_poison
    cleaned_crop = inpaint_cv2_anti_poison(crop_img, crop_mask, radius=4)
    
    # 4. Seamless 2D Edge Alpha Ramp (Feathering 5px boundary)
    ramp_y = np.minimum(np.arange(crop_h), np.arange(crop_h)[::-1]).clip(0, 5) / 5.0
    ramp_x = np.minimum(np.arange(crop_w), np.arange(crop_w)[::-1]).clip(0, 5) / 5.0
    edge_alpha = np.outer(ramp_y, ramp_x).astype(np.float32)
    
    crop_pil = Image.fromarray(cleaned_crop).convert("RGBA")
    
    # Typeset translated text onto image patch.
    patched_crop_pil = render_inpaint_patch_text(crop_pil, tr_text, flat_boxes)
    
    # Apply alpha ramp to blended patch
    patch_arr = np.array(patched_crop_pil)
    patch_arr[:, :, 3] = (patch_arr[:, :, 3].astype(np.float32) * edge_alpha).astype(np.uint8)
    final_patch = Image.fromarray(patch_arr, "RGBA")
    
    # 6. Composite onto full transparent RGBA canvas matching ocr_region
    full_canvas = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
    full_canvas.paste(final_patch, (c_x1, c_y1), mask=final_patch)
    
    _live_inpaint_state["last_frame_img"] = full_canvas
    return full_canvas
