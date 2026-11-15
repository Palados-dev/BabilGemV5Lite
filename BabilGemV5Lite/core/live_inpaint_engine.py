import time
import re
import difflib
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

import state
from core.text_utils import group_text_lines
from core.translation import google_js_translate
from ui.logger import log_sys, log_ocr, log_trans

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
    Creates a multi-channel color-aware character stroke mask strictly bound within text polygons.
    Captures colored texts (red, green, orange, cyan, etc.) and fills glyph bodies cleanly.
    """
    img_h, img_w = img.shape[:2]
    mask = np.zeros((img_h, img_w), np.uint8)
    
    is_color = (len(img.shape) == 3 and img.shape[2] == 3)
    if not is_color:
        gray = img if len(img.shape) == 2 else cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        
    kernel_poly = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    kernel_grad = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    kernel_close = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    kernel_dilate = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    
    for box in text_boxes:
        pts = np.array(box[0], np.int32)
        poly_mask = np.zeros((img_h, img_w), np.uint8)
        cv2.fillPoly(poly_mask, [pts], 255)
        
        poly_mask_dilated = cv2.dilate(poly_mask, kernel_poly, iterations=1)
        
        x, y, w, h = cv2.boundingRect(pts)
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(img_w, x + w + pad)
        y2 = min(img_h, y + h + pad)
        
        roi_poly = poly_mask_dilated[y1:y2, x1:x2]
        if roi_poly.size == 0:
            continue
            
        if is_color:
            roi = img[y1:y2, x1:x2]
            # Multi-channel color gradient captures chromatic transitions regardless of text color
            grad_0 = cv2.morphologyEx(roi[:, :, 0], cv2.MORPH_GRADIENT, kernel_grad)
            grad_1 = cv2.morphologyEx(roi[:, :, 1], cv2.MORPH_GRADIENT, kernel_grad)
            grad_2 = cv2.morphologyEx(roi[:, :, 2], cv2.MORPH_GRADIENT, kernel_grad)
            grad = np.maximum(np.maximum(grad_0, grad_1), grad_2)
        else:
            roi_gray = gray[y1:y2, x1:x2]
            grad = cv2.morphologyEx(roi_gray, cv2.MORPH_GRADIENT, kernel_grad)
            
        # Low threshold (15) reliably catches dark shadows, colored strokes and gray text
        _, thresh = cv2.threshold(grad, 15, 255, cv2.THRESH_BINARY)
        
        # Fill interior voids within character masks.
        padded = cv2.copyMakeBorder(thresh, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
        pad_h, pad_w = padded.shape[:2]
        flood_mask = np.zeros((pad_h + 2, pad_w + 2), np.uint8)
        flood_filled = padded.copy()
        cv2.floodFill(flood_filled, flood_mask, (0, 0), 255)
        flood_inv = cv2.bitwise_not(flood_filled)
        filled = cv2.bitwise_or(padded, flood_inv)[1:-1, 1:-1]
        
        # Close remaining small character gaps & stroke transitions
        thresh_closed = cv2.morphologyEx(filled, cv2.MORPH_CLOSE, kernel_close)
        thresh_dilated = cv2.dilate(thresh_closed, kernel_dilate, iterations=1)
        
        # Constrain mask strictly inside the text polygon boundary to protect background artwork
        thresh_constrained = cv2.bitwise_and(thresh_dilated, roi_poly)
        
        mask[y1:y2, x1:x2] = cv2.bitwise_or(mask[y1:y2, x1:x2], thresh_constrained)
        
    kernel_final = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    return cv2.dilate(mask, kernel_final, iterations=1)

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
        
    # 3. Create tight mask & perform fast Telea Inpainting (~2ms)
    mask = create_tight_text_mask(frame, flat_boxes, pad=5)
    crop_img = frame[c_y1:c_y2, c_x1:c_x2]
    crop_mask = mask[c_y1:c_y2, c_x1:c_x2]
    
    cleaned_crop = cv2.inpaint(crop_img, crop_mask, 3, cv2.INPAINT_TELEA)
    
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
