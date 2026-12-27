import threading

import cv2
import numpy as np

# Disable OpenCV OpenCL globally to avoid ICD conflicts with DirectML/Vulkan.
try:
    cv2.ocl.setUseOpenCL(False)
except Exception:
    pass

_cv2_inpaint_lock = threading.Lock()


def compute_outward_feather_alpha(mask, kernel_size=3):
    """
    Computes a float32 [0.0, 1.0] alpha mask that guarantees 1.0 everywhere inside
    the mask and feathers strictly outward by 1px to prevent original outline bleed-back.
    """
    if mask is None or not isinstance(mask, np.ndarray) or mask.size == 0 or mask.ndim not in (2, 3):
        return np.zeros((0, 0), dtype=np.float32)

    mask_2d = mask[:, :, 0] if mask.ndim == 3 else mask
    k = max(3, int(kernel_size) | 1)
    mask_bin = mask_2d > 0
    mask_u8 = np.ascontiguousarray(np.where(mask_bin, np.uint8(255), np.uint8(0)), dtype=np.uint8)
    k_cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (k, k))
    dilated = cv2.dilate(mask_u8, k_cross, iterations=1)
    feathered = cv2.GaussianBlur(dilated, (k, k), 0).astype(np.float32) / 255.0
    base = mask_bin.astype(np.float32)
    return np.maximum(base, feathered)


def _normalize_rgb(img):
    """Normalizes 2D grayscale, 3D RGB, or 4D RGBA arrays to C-contiguous 3-channel uint8 RGB."""
    if img is None or not isinstance(img, np.ndarray) or img.size == 0 or img.ndim not in (2, 3):
        return np.zeros((0, 0, 3), dtype=np.uint8)

    src_u8 = img if img.dtype == np.uint8 else np.clip(img, 0, 255).astype(np.uint8)
    if src_u8.ndim == 2:
        rgb = cv2.cvtColor(np.ascontiguousarray(src_u8, dtype=np.uint8), cv2.COLOR_GRAY2RGB)
    elif src_u8.shape[2] == 4:
        rgb = np.ascontiguousarray(src_u8[:, :, :3], dtype=np.uint8)
    elif src_u8.shape[2] == 3:
        rgb = np.ascontiguousarray(src_u8, dtype=np.uint8)
    elif src_u8.shape[2] >= 1:
        rgb = cv2.cvtColor(np.ascontiguousarray(src_u8[:, :, 0], dtype=np.uint8), cv2.COLOR_GRAY2RGB)
    else:
        return np.zeros((0, 0, 3), dtype=np.uint8)

    return np.ascontiguousarray(rgb, dtype=np.uint8)


def _geodesic_keep_connected(seed, cand):
    """Keeps only candidate pixels connected (8-way) to high-confidence seed pixels."""
    if cv2.countNonZero(seed) == 0:
        return np.zeros_like(seed)
    union = cv2.bitwise_or(seed, cand)
    num_labels, labels = cv2.connectedComponents(union, connectivity=8)
    if num_labels <= 1:
        return seed.copy()
    touched = np.unique(labels[seed > 0])
    touched = touched[touched > 0]
    if touched.size == 0:
        return seed.copy()
    lut = np.zeros(num_labels, dtype=np.uint8)
    lut[touched] = 255
    return lut[labels]


def _sample_clean_band(rgb, global_occ, y_a, y_b, sx1, sx2, bh):
    """Samples smoothed and raw horizontal background profiles excluding neighboring OCR text."""
    if y_b <= y_a or sx2 <= sx1:
        return None, None, None

    strip = rgb[y_a:y_b, sx1:sx2].astype(np.float32)
    occ = global_occ[y_a:y_b, sx1:sx2] > 0
    sw = sx2 - sx1

    if not np.any(occ):
        raw_col = np.median(strip, axis=0)
        diffs = np.linalg.norm(strip - raw_col[None, :, :], axis=2).ravel()
    else:
        valid = ~occ
        valid_counts = valid.sum(axis=0)
        col_ok = valid_counts > 0
        if not np.any(col_ok):
            return None, None, None
        w_valid = valid[:, :, None].astype(np.float32)
        col_sum = (strip * w_valid).sum(axis=0)
        raw_col = np.zeros((sw, 3), dtype=np.float32)
        raw_col[col_ok] = col_sum[col_ok] / valid_counts[col_ok, None]
        if not np.all(col_ok):
            xs = np.arange(sw)
            for c_idx in range(3):
                raw_col[:, c_idx] = np.interp(xs, xs[col_ok], raw_col[col_ok, c_idx])
        diffs = np.linalg.norm(strip - raw_col[None, :, :], axis=2)[valid]

    win = max(5, min(21, (bh // 2) * 2 + 1))
    if sw >= win:
        smooth_col = cv2.blur(raw_col[None, :, :], (win, 1), borderType=cv2.BORDER_REPLICATE)[0]
    else:
        smooth_col = raw_col.copy()
    return smooth_col, raw_col, diffs


def _estimate_local_background(rgb, global_occ, sx1, sy1, sx2, sy2, bh):
    """
    Estimates a 3-channel spatially interpolated background field BG_hat(y, x),
    robust noise floor sigma_bg (MAD), per-column uncertainty, and scene complexity flag.
    """
    img_h, _ = rgb.shape[:2]
    sh, sw = sy2 - sy1, sx2 - sx1
    band_h = max(4, min(10, int(round(bh * 0.25))))

    top_prof, top_raw, top_diffs = _sample_clean_band(rgb, global_occ, max(0, sy1 - band_h), sy1, sx1, sx2, bh)
    bot_prof, bot_raw, bot_diffs = _sample_clean_band(rgb, global_occ, sy2, min(img_h, sy2 + band_h), sx1, sx2, bh)

    if top_prof is None and bot_prof is None:
        perim_pts = [
            (rgb[sy1, sx1:sx2], global_occ[sy1, sx1:sx2] > 0),
            (rgb[sy2 - 1, sx1:sx2], global_occ[sy2 - 1, sx1:sx2] > 0),
            (rgb[sy1:sy2, sx1], global_occ[sy1:sy2, sx1] > 0),
            (rgb[sy1:sy2, sx2 - 1], global_occ[sy1:sy2, sx2 - 1] > 0),
        ]
        all_perim = np.concatenate([p for p, _ in perim_pts], axis=0).astype(np.float32)
        all_occ = np.concatenate([o for _, o in perim_pts], axis=0)
        clean_px = all_perim[~all_occ]
        if clean_px.shape[0] < 4:
            clean_px = all_perim
        med_col = np.median(clean_px, axis=0)
        bg_hat = np.broadcast_to(med_col, (sh, sw, 3)).copy()
        col_bg_diff = np.zeros(sw, dtype=np.float32)
        all_d = np.linalg.norm(clean_px - med_col[None, :], axis=1)
    elif top_prof is None:
        bg_hat = np.broadcast_to(bot_prof[None, :, :], (sh, sw, 3)).copy()
        col_bg_diff = np.zeros(sw, dtype=np.float32)
        all_d = bot_diffs
    elif bot_prof is None:
        bg_hat = np.broadcast_to(top_prof[None, :, :], (sh, sw, 3)).copy()
        col_bg_diff = np.zeros(sw, dtype=np.float32)
        all_d = top_diffs
    else:
        t_vec = np.linspace(0.0, 1.0, sh, dtype=np.float32)[:, None, None]
        bg_hat = top_prof[None, :, :] * (1.0 - t_vec) + bot_prof[None, :, :] * t_vec
        col_bg_diff = np.linalg.norm(top_prof - bot_prof, axis=1)
        all_d = np.concatenate([top_diffs, bot_diffs])

    sigma_bg = float(np.median(all_d) * 1.4826) if (all_d is not None and all_d.size > 0) else 3.0
    sigma_bg = max(1.5, min(35.0, sigma_bg))

    raw_horiz = 0.0
    raw_std = 0.0
    for rp in (top_raw, bot_raw):
        if rp is not None and sw > 4:
            hv = float(np.percentile(np.linalg.norm(np.diff(rp, axis=0), axis=1), 98))
            if hv > raw_horiz:
                raw_horiz = hv
            rs = float(np.mean(np.std(rp, axis=0)))
            if rs > raw_std:
                raw_std = rs

    missing_band = (top_prof is None) or (bot_prof is None)
    p75_diff = float(np.percentile(col_bg_diff, 75)) if col_bg_diff.size > 0 else 0.0
    bg_is_complex = (
        (sigma_bg > 6.5)
        or (p75_diff > 20.0)
        or (raw_horiz > 6.0)
        or (raw_std > 8.5)
        or (missing_band and (raw_std > 6.0 or sigma_bg > 4.0))
    )
    return bg_hat, sigma_bg, col_bg_diff, bg_is_complex


def _extract_complex_mask_roi(rgb, gray, grad, pts, k3_rect, k3_cross):
    """
    Extracts a tight stroke-hugging mask on complex/textured backgrounds using local median
    background estimation and foreground polarity gating to preserve underlying artwork.
    """
    if rgb is None or rgb.size == 0 or rgb.ndim != 3:
        return 0, 0, 0, 0, None

    img_h, img_w = rgb.shape[:2]
    bx, by, bw, bh = cv2.boundingRect(pts)
    pad_c = 4
    cx1 = max(0, bx - pad_c)
    cy1 = max(0, by - pad_c)
    cx2 = min(img_w, bx + bw + pad_c)
    cy2 = min(img_h, by + bh + pad_c)
    ch, cw = cy2 - cy1, cx2 - cx1
    if ch < 4 or cw < 4:
        return cx1, cy1, cx2, cy2, None

    c_rgb = np.ascontiguousarray(rgb[cy1:cy2, cx1:cx2], dtype=np.uint8)
    c_gray = gray[cy1:cy2, cx1:cx2].astype(np.float32)
    c_grad = np.ascontiguousarray(grad[cy1:cy2, cx1:cx2], dtype=np.uint8)

    mk = max(9, min(15, int(round(bh * 0.45)) | 1))
    loc_bg = cv2.medianBlur(c_rgb, mk).astype(np.float32)
    loc_gray = 0.299 * loc_bg[:, :, 0] + 0.587 * loc_bg[:, :, 1] + 0.114 * loc_bg[:, :, 2]
    loc_dist = np.linalg.norm(c_rgb.astype(np.float32) - loc_bg, axis=2)
    signed_lum = c_gray - loc_gray

    poly = np.zeros((ch, cw), dtype=np.uint8)
    cv2.fillPoly(poly, [pts - np.array([cx1, cy1], dtype=np.int32)], 255)
    k5_ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    poly_tight = cv2.dilate(poly, k5_ell, iterations=1)

    strong_pos = int(((signed_lum >= 22.0) & (poly > 0)).sum())
    strong_neg = int(((signed_lum <= -22.0) & (poly > 0)).sum())

    g_vals = np.ascontiguousarray(c_grad[poly > 0], dtype=np.uint8)
    if g_vals.size > 0:
        otsu, _ = cv2.threshold(g_vals, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        g_th = max(28, min(60, int(otsu * 0.72)))
    else:
        g_th = 40

    # Edge proximity gate keeps solid portrait scleras and background shapes out of seed_mask
    edge_mask = ((c_grad >= g_th) & (poly > 0)).astype(np.uint8) * 255
    near_stroke = cv2.dilate(edge_mask, k5_ell, iterations=1)

    if strong_pos >= strong_neg * 1.4 and strong_pos >= 20:
        core_fg = ((signed_lum >= 22.0) | ((loc_dist >= 38.0) & (signed_lum >= -5.0))) & (near_stroke > 0)
        seed = (core_fg & (poly > 0)).astype(np.uint8) * 255
        zone = cv2.dilate(seed, k5_ell, iterations=1)
        halo = (((signed_lum <= -14.0) | (c_grad >= g_th) | (loc_dist >= 26.0)) & (zone > 0) & (poly_tight > 0)).astype(np.uint8) * 255
    elif strong_neg >= strong_pos * 1.4 and strong_neg >= 20:
        core_fg = ((signed_lum <= -22.0) | ((loc_dist >= 38.0) & (signed_lum <= 5.0))) & (near_stroke > 0)
        seed = (core_fg & (poly > 0)).astype(np.uint8) * 255
        zone = cv2.dilate(seed, k5_ell, iterations=1)
        halo = (((signed_lum >= 14.0) | (c_grad >= g_th) | (loc_dist >= 26.0)) & (zone > 0) & (poly_tight > 0)).astype(np.uint8) * 255
    else:
        seed = (((c_grad >= g_th) | (loc_dist >= 38.0)) & (near_stroke > 0) & (poly > 0)).astype(np.uint8) * 255
        zone = cv2.dilate(seed, k5_ell, iterations=1)
        halo = (((loc_dist >= 24.0) | (c_grad >= max(20, g_th - 8))) & (zone > 0) & (poly_tight > 0)).astype(np.uint8) * 255

    if cv2.countNonZero(seed) == 0:
        return cx1, cy1, cx2, cy2, None

    m_box = np.ascontiguousarray(_geodesic_keep_connected(seed, halo), dtype=np.uint8)

    # Fill only tiny enclosed counter holes (<= 5x5) to avoid smearing background faces/eyes
    cnts, hier = cv2.findContours(m_box, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is not None and len(cnts) > 0:
        for idx, c in enumerate(cnts):
            if hier[0][idx][3] != -1:
                hx, hy, hw, hh = cv2.boundingRect(c)
                if hw <= 5 and hh <= 5:
                    cv2.drawContours(m_box, [c], -1, 255, -1)

    m_box = cv2.dilate(m_box, k3_cross, iterations=1)
    m_box = cv2.bitwise_and(m_box, poly_tight)
    return cx1, cy1, cx2, cy2, m_box


def _extract_geodesic_mask_roi(
    rgb,
    gray,
    grad,
    global_occ,
    sx1,
    sy1,
    sx2,
    sy2,
    bh,
    core_poly,
    search_poly,
    k3_rect,
    k3_ell,
    k3_cross,
    bg_estimate=None,
):
    """
    Runs seed-anchored geodesic foreground/outline/shadow segmentation and
    iterative boundary ring scrubbing inside a search ROI.
    """
    sh, sw = sy2 - sy1, sx2 - sx1
    if rgb is None or rgb.size == 0 or sh < 4 or sw < 4:
        return None

    if bg_estimate is None:
        bg_hat, sigma_bg, col_bg_diff, bg_is_complex = _estimate_local_background(
            rgb, global_occ, sx1, sy1, sx2, sy2, bh
        )
    else:
        bg_hat, sigma_bg, col_bg_diff, bg_is_complex = bg_estimate

    roi_rgb = rgb[sy1:sy2, sx1:sx2].astype(np.float32)
    roi_grad = np.ascontiguousarray(grad[sy1:sy2, sx1:sx2], dtype=np.uint8)
    roi_gray = gray[sy1:sy2, sx1:sx2].astype(np.float32)
    bg_gray = 0.299 * bg_hat[:, :, 0] + 0.587 * bg_hat[:, :, 1] + 0.114 * bg_hat[:, :, 2]

    color_dist = np.linalg.norm(roi_rgb - bg_hat, axis=2)
    col_uncertainty = np.clip(col_bg_diff * 0.5, 0.0, 50.0)[None, :]

    core_grad_vals = np.ascontiguousarray(roi_grad[core_poly > 0], dtype=np.uint8)
    if core_grad_vals.size > 0:
        otsu, _ = cv2.threshold(core_grad_vals, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        seed_grad_th = max(24, min(60, int(otsu * 0.60)))
    else:
        seed_grad_th = 30

    seed_grad = ((roi_grad >= seed_grad_th) & (core_poly > 0)).astype(np.uint8) * 255
    stroke_half_w = max(3, min(7, int(round(bh * 0.16))))
    near_stroke = cv2.dilate(
        seed_grad,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * stroke_half_w + 1, 2 * stroke_half_w + 1)),
        iterations=1,
    )

    seed_color_th = np.maximum(30.0, 5.0 * sigma_bg) + col_uncertainty
    seed_color_raw = (color_dist >= seed_color_th) & (core_poly > 0) & (near_stroke > 0)
    seed_mask = cv2.bitwise_or(seed_grad, seed_color_raw.astype(np.uint8) * 255)

    # Fallback for ultra-soft text with weak edges where gradient seeds did not fire
    if cv2.countNonZero(seed_mask) == 0:
        seed_mask = ((color_dist >= seed_color_th) & (core_poly > 0)).astype(np.uint8) * 255
        if cv2.countNonZero(seed_mask) == 0:
            return None

    r_halo = max(3, min(7, int(round(bh * 0.22)))) if not bg_is_complex else max(2, min(4, int(round(bh * 0.14))))
    k_rad = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_halo + 1, 2 * r_halo + 1))
    seed_zone = cv2.dilate(seed_mask, k_rad, iterations=1)
    if not bg_is_complex:
        shift_m = np.float32([[1, 0, 2], [0, 1, 2]])
        seed_zone = cv2.bitwise_or(seed_zone, cv2.warpAffine(seed_zone, shift_m, (sw, sh)))

    halo_color_th = np.maximum(9.0, np.minimum(26.0, 3.2 * sigma_bg)) + col_uncertainty
    weber_dark_shadow = (
        (bg_gray >= 8.0)
        & (roi_gray < bg_gray * 0.72)
        & ((bg_gray - roi_gray) >= max(4.5, 1.5 * sigma_bg))
        & (col_uncertainty < 14.0)
    )
    weber_light_glow = (
        (bg_gray <= 245.0)
        & ((roi_gray - bg_gray) >= max(10.0, 3.0 * sigma_bg))
        & (col_uncertainty < 14.0)
    )
    halo_grad_th = max(14, min(32, int(round(max(14.0, 3.8 * sigma_bg)))))

    if bg_is_complex:
        outline_extreme = (roi_gray <= 32.0) | (roi_gray >= 225.0)
        halo_cond = (
            (roi_grad >= halo_grad_th)
            | outline_extreme
            | ((color_dist >= halo_color_th) & (col_uncertainty < 10.0) & weber_dark_shadow)
        )
    else:
        halo_cond = (
            (color_dist >= halo_color_th)
            | weber_dark_shadow
            | weber_light_glow
            | (roi_grad >= halo_grad_th)
        )

    halo_raw = np.ascontiguousarray((halo_cond & (seed_zone > 0) & (search_poly > 0)).astype(np.uint8) * 255, dtype=np.uint8)
    anchored = np.ascontiguousarray(_geodesic_keep_connected(seed_mask, halo_raw), dtype=np.uint8)

    # Fill enclosed glyph counter loops (e.g. o, e, a, d, p) without flooding open background bays
    cnts, hier = cv2.findContours(anchored, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.ascontiguousarray(anchored.copy(), dtype=np.uint8)
    if hier is not None and len(cnts) > 0:
        line_ref = max(bh, 10)
        for idx, c in enumerate(cnts):
            if hier[0][idx][3] != -1:
                hx, hy, hw, hh = cv2.boundingRect(c)
                if hw <= line_ref * 0.55 and hh <= line_ref * 0.55:
                    if hw <= 8 and hh <= 8:
                        cv2.drawContours(filled, [c], -1, 255, -1)
                    else:
                        hole_m = np.zeros((hh, hw), np.uint8)
                        cv2.drawContours(hole_m, [c - np.array([hx, hy])], -1, 255, -1)
                        hole_vals = color_dist[hy:hy + hh, hx:hx + hw][hole_m > 0]
                        if hole_vals.size > 0 and float(np.median(hole_vals)) >= max(7.0, 2.2 * sigma_bg):
                            cv2.drawContours(filled, [c], -1, 255, -1)

    # Iterative boundary ring scrubbing: peel remaining AA/shadow fringes so Telea seeds on clean bg
    cur = cv2.morphologyEx(filled, cv2.MORPH_CLOSE, k3_rect)
    ring_th = np.maximum(6.0, np.minimum(18.0, 2.2 * sigma_bg)) + col_uncertainty * 0.7
    for _ in range(3):
        ring = cv2.subtract(cv2.dilate(cur, k3_ell, iterations=1), cur)
        if bg_is_complex:
            dirty_ring = (
                (ring > 0)
                & (search_poly > 0)
                & (seed_zone > 0)
                & (outline_extreme | weber_dark_shadow)
            )
        else:
            dirty_ring = (
                (ring > 0)
                & (search_poly > 0)
                & (seed_zone > 0)
                & ((color_dist >= ring_th) | weber_dark_shadow)
            )
        if not np.any(dirty_ring):
            break
        cur[dirty_ring] = 255

    # 1px cross-kernel safety rim (4-neighbor) prevents corner bloat on non-text background
    cur = cv2.dilate(cur, k3_cross, iterations=1)
    return cv2.bitwise_and(cur, search_poly)


def _scan_adjacent_punctuation(
    rgb,
    gray,
    grad,
    global_occ,
    final_mask,
    rx,
    ry,
    rw,
    rh,
    line_h,
    k3_rect,
    k3_ell,
    k3_cross,
):
    """
    Scans immediately left (leading quotes) and right (trailing quotes/punctuation) of a text row
    using local clean background modeling and rejects tall background edges spanning the full band.
    """
    img_h, img_w = rgb.shape[:2]
    step = max(3, int(line_h * 0.12))
    max_gap = max(12, int(line_h * 0.35))
    pad_t = max(4, min(10, int(round(line_h * 0.24))))
    pad_b = max(6, min(14, int(round(line_h * 0.34))))
    sy1 = max(0, ry - pad_t)
    sy2 = min(img_h, ry + rh + pad_b)
    sh = sy2 - sy1
    if sh < 4:
        return

    y_core_a = max(0, ry - 2)
    y_core_b = min(img_h, ry + rh + 2)

    scans = [
        ("right", rx + rw, min(img_w, rx + rw + int(line_h * 1.2))),
        ("left", rx, max(0, rx - int(line_h * 0.75))),
    ]

    for direction, start_x, limit_x in scans:
        if direction == "right" and limit_x <= start_x:
            continue
        if direction == "left" and start_x <= limit_x:
            continue

        seg_x1 = start_x if direction == "right" else limit_x
        seg_x2 = limit_x if direction == "right" else start_x
        bg_hat, sigma_bg, col_bg_diff, strip_complex = _estimate_local_background(
            rgb, global_occ, seg_x1, sy1, seg_x2, sy2, line_h
        )
        seg_rgb = rgb[y_core_a:y_core_b, seg_x1:seg_x2].astype(np.float32)
        sub_y0 = y_core_a - sy1
        sub_y1 = y_core_b - sy1
        if strip_complex:
            mk = max(9, min(15, int(round(line_h * 0.45)) | 1))
            mb_x1 = max(0, seg_x1 - 8)
            mb_x2 = min(img_w, seg_x2 + 8)
            mb_slice = np.ascontiguousarray(rgb[sy1:sy2, mb_x1:mb_x2], dtype=np.uint8)
            if mb_slice.size == 0:
                continue
            loc_bg = cv2.medianBlur(mb_slice, mk).astype(np.float32)
            loc_core = loc_bg[sub_y0:sub_y1, (seg_x1 - mb_x1):(seg_x2 - mb_x1)]
            seg_dist = np.linalg.norm(seg_rgb - loc_core, axis=2)
            dist_th = 28.0
        else:
            seg_dist = np.linalg.norm(seg_rgb - bg_hat[sub_y0:sub_y1, :, :], axis=2)
            dist_th = max(22.0, 4.2 * sigma_bg)
        seg_grad = grad[y_core_a:y_core_b, seg_x1:seg_x2]

        gap = 0
        ext_end = start_x

        if direction == "right":
            for sx in range(start_x, limit_x, step):
                sx_end = min(limit_x, sx + step)
                rel_a, rel_b = sx - seg_x1, sx_end - seg_x1
                s_grad = seg_grad[:, rel_a:rel_b]
                s_dist = seg_dist[:, rel_a:rel_b]
                active = (s_grad >= 24) | (s_dist >= dist_th)
                if s_grad.size > 0 and active.sum() >= 3 and (s_grad.max() >= 28 or s_dist.max() >= dist_th):
                    s_ys = np.where(active)[0]
                    span_ok = (s_ys.max() - s_ys.min()) <= int(line_h * 0.92)
                    touches_both = (s_ys.min() == 0 and s_ys.max() == active.shape[0] - 1)
                    if span_ok and not touches_both:
                        ext_end = min(img_w, sx_end + 4)
                        gap = 0
                    else:
                        gap += step
                else:
                    gap += step
                    if gap >= max_gap:
                        break
            cand_x1, cand_x2 = start_x, ext_end
        else:
            for sx in range(start_x, limit_x, -step):
                sx_start = max(limit_x, sx - step)
                rel_a, rel_b = sx_start - seg_x1, sx - seg_x1
                s_grad = seg_grad[:, rel_a:rel_b]
                s_dist = seg_dist[:, rel_a:rel_b]
                active = (s_grad >= 24) | (s_dist >= dist_th)
                if s_grad.size > 0 and active.sum() >= 3 and (s_grad.max() >= 28 or s_dist.max() >= dist_th):
                    s_ys = np.where(active)[0]
                    span_ok = (s_ys.max() - s_ys.min()) <= int(line_h * 0.92)
                    touches_both = (s_ys.min() == 0 and s_ys.max() == active.shape[0] - 1)
                    if span_ok and not touches_both:
                        ext_end = max(0, sx_start - 4)
                        gap = 0
                    else:
                        gap += step
                else:
                    gap += step
                    if gap >= max_gap:
                        break
            cand_x1, cand_x2 = ext_end, start_x

        if cand_x2 - cand_x1 < 4:
            continue

        if strip_complex:
            cand_pts = np.array(
                [[cand_x1, y_core_a], [cand_x2, y_core_a], [cand_x2, y_core_b], [cand_x1, y_core_b]],
                dtype=np.int32,
            )
            roi_x1, m_sy1, roi_x2, m_sy2, strip_mask = _extract_complex_mask_roi(
                rgb, gray, grad, cand_pts, k3_rect, k3_cross
            )
        else:
            # Expand horizontal search margin slightly on the outer side to catch full glyph + outline
            if direction == "right":
                roi_x1 = max(0, cand_x1 - 2)
                roi_x2 = min(img_w, cand_x2 + 6)
            else:
                roi_x1 = max(0, cand_x1 - 6)
                roi_x2 = min(img_w, cand_x2 + 2)
            roi_w = roi_x2 - roi_x1
            if roi_w < 4:
                continue

            core_poly = np.zeros((sh, roi_w), dtype=np.uint8)
            cx_a = max(0, cand_x1 - roi_x1)
            cx_b = min(roi_w, cand_x2 - roi_x1)
            core_poly[sub_y0:sub_y1, cx_a:cx_b] = 255
            search_poly = np.full((sh, roi_w), 255, dtype=np.uint8)
            m_sy1, m_sy2 = sy1, sy2

            strip_mask = _extract_geodesic_mask_roi(
                rgb,
                gray,
                grad,
                global_occ,
                roi_x1,
                sy1,
                roi_x2,
                sy2,
                line_h,
                core_poly,
                search_poly,
                k3_rect,
                k3_ell,
                k3_cross,
            )
        if strip_mask is None or cv2.countNonZero(strip_mask) == 0:
            continue

        strip_mask = np.ascontiguousarray(strip_mask, dtype=np.uint8)
        m_sh = m_sy2 - m_sy1
        # Reject background edges that span continuously through both top and bottom of the ROI
        num_cc, labels, stats, _ = cv2.connectedComponentsWithStats(strip_mask, connectivity=8)
        valid_strip = np.zeros_like(strip_mask)
        for lbl in range(1, num_cc):
            top_y = int(stats[lbl, cv2.CC_STAT_TOP])
            comp_h = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            if comp_h <= int(m_sh * 0.90) and not (top_y == 0 and top_y + comp_h >= m_sh):
                valid_strip[labels == lbl] = 255

        if cv2.countNonZero(valid_strip) > 0:
            roi_dst = np.ascontiguousarray(final_mask[m_sy1:m_sy2, roi_x1:roi_x2], dtype=np.uint8)
            final_mask[m_sy1:m_sy2, roi_x1:roi_x2] = cv2.bitwise_or(roi_dst, valid_strip)


def _bridge_dots_row(
    rgb,
    gray,
    grad,
    global_occ,
    final_mask,
    group,
    ry,
    rh,
    line_h,
    k3_rect,
    k3_ell,
    k3_cross,
):
    """Bridges inter-box gaps within dot/ellipsis rows using local clean background segmentation."""
    img_h, img_w = rgb.shape[:2]
    boxes_sorted = sorted(group, key=lambda b: min(pt[0] for pt in b[0]))
    pad_t = max(4, min(10, int(round(line_h * 0.24))))
    pad_b = max(6, min(14, int(round(line_h * 0.34))))
    sy1 = max(0, ry - pad_t)
    sy2 = min(img_h, ry + rh + pad_b)
    sh = sy2 - sy1
    if sh < 4:
        return

    sub_y0 = max(0, ry - 2) - sy1
    sub_y1 = min(img_h, ry + rh + 2) - sy1

    for i in range(len(boxes_sorted) - 1):
        b1 = boxes_sorted[i]
        b2 = boxes_sorted[i + 1]
        b1_right = int(max(pt[0] for pt in b1[0]))
        b2_left = int(min(pt[0] for pt in b2[0]))
        if b2_left > b1_right and (b2_left - b1_right) <= line_h * 3.5:
            sx1 = max(0, b1_right - 2)
            sx2 = min(img_w, b2_left + 2)
            sw = sx2 - sx1
            if sw < 4:
                continue
            core_poly = np.zeros((sh, sw), dtype=np.uint8)
            core_poly[sub_y0:sub_y1, :] = 255
            search_poly = np.full((sh, sw), 255, dtype=np.uint8)

            bridge_mask = _extract_geodesic_mask_roi(
                rgb,
                gray,
                grad,
                global_occ,
                sx1,
                sy1,
                sx2,
                sy2,
                line_h,
                core_poly,
                search_poly,
                k3_rect,
                k3_ell,
                k3_cross,
            )
            if bridge_mask is not None and cv2.countNonZero(bridge_mask) > 0:
                final_mask[sy1:sy2, sx1:sx2] = cv2.bitwise_or(
                    final_mask[sy1:sy2, sx1:sx2], bridge_mask
                )


def build_text_mask(img, text_groups, is_only_dots=False):
    """
    Builds a tight, anti-poisoning text mask across strokes, outlines, drop shadows,
    and adjacent punctuation without bloating non-text background pixels.
    """
    if img is None or not isinstance(img, np.ndarray) or img.size == 0 or img.ndim not in (2, 3):
        if isinstance(img, np.ndarray) and img.ndim >= 2:
            return np.zeros(img.shape[:2], dtype=np.uint8)
        return np.zeros((0, 0), dtype=np.uint8)

    img_h, img_w = img.shape[:2]
    if img_h < 1 or img_w < 1 or not text_groups:
        return np.zeros((img_h, img_w), dtype=np.uint8)

    rgb = _normalize_rgb(img)
    if rgb.size == 0:
        return np.zeros((img_h, img_w), dtype=np.uint8)
    gray = np.ascontiguousarray(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), dtype=np.uint8)
    blurred = np.ascontiguousarray(cv2.GaussianBlur(rgb, (3, 3), 0.7), dtype=np.uint8)

    k3_rect = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    k3_ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k3_cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))

    ch0, ch1, ch2 = cv2.split(blurred)
    grad_0 = cv2.morphologyEx(ch0, cv2.MORPH_GRADIENT, k3_rect)
    grad_1 = cv2.morphologyEx(ch1, cv2.MORPH_GRADIENT, k3_rect)
    grad_2 = cv2.morphologyEx(ch2, cv2.MORPH_GRADIENT, k3_rect)
    grad = np.ascontiguousarray(np.maximum(np.maximum(grad_0, grad_1), grad_2), dtype=np.uint8)

    # Pre-collect valid boxes and build global occupancy map to exclude neighbor lines from bg sampling
    parsed_groups = []
    global_occ = np.zeros((img_h, img_w), dtype=np.uint8)
    for group in text_groups:
        if not group:
            continue
        parsed_row = []
        for box in group:
            if not box or len(box) == 0:
                continue
            pts = np.array(box[0], dtype=np.int32).reshape(-1, 2)
            if pts.shape[0] < 3:
                continue
            bx, by, bw, bh = cv2.boundingRect(pts)
            if bw < 4 or bh < 4:
                continue
            cv2.fillPoly(global_occ, [pts], 255)
            parsed_row.append((box, pts, bx, by, bw, bh))
        if parsed_row:
            parsed_groups.append((group, parsed_row))

    if not parsed_groups:
        return np.zeros((img_h, img_w), dtype=np.uint8)

    # Compact dilation preserves 6-8px inter-line gaps as clean background sampling rows
    global_occ = cv2.dilate(global_occ, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5)), iterations=1)

    final_mask = np.zeros((img_h, img_w), dtype=np.uint8)

    for group, parsed_row in parsed_groups:
        row_pts = []
        for _, pts, bx, by, bw, bh in parsed_row:
            pad_t = max(4, min(10, int(round(bh * 0.24))))
            pad_b = max(6, min(14, int(round(bh * 0.34))))
            pad_l = max(4, min(10, int(round(bh * 0.24))))
            pad_r = max(6, min(14, int(round(bh * 0.34))))

            sx1 = max(0, bx - pad_l)
            sy1 = max(0, by - pad_t)
            sx2 = min(img_w, bx + bw + pad_r)
            sy2 = min(img_h, by + bh + pad_b)
            sh, sw = sy2 - sy1, sx2 - sx1
            if sh < 4 or sw < 4:
                continue

            bg_estimate = _estimate_local_background(rgb, global_occ, sx1, sy1, sx2, sy2, bh)
            if bg_estimate[3]:
                cx1, cy1, cx2, cy2, c_mask = _extract_complex_mask_roi(
                    rgb, gray, grad, pts, k3_rect, k3_cross
                )
                if c_mask is not None:
                    final_mask[cy1:cy2, cx1:cx2] = cv2.bitwise_or(final_mask[cy1:cy2, cx1:cx2], c_mask)
            else:
                local_pts = pts - np.array([sx1, sy1], dtype=np.int32)
                core_poly = np.zeros((sh, sw), dtype=np.uint8)
                cv2.fillPoly(core_poly, [local_pts], 255)
                core_poly = cv2.dilate(core_poly, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)), iterations=1)

                search_poly = np.zeros((sh, sw), dtype=np.uint8)
                cv2.fillPoly(search_poly, [local_pts], 255)
                kx = max(3, (pad_l + pad_r) | 1)
                ky = max(3, (pad_t + pad_b) | 1)
                search_poly = cv2.dilate(search_poly, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kx, ky)), iterations=1)

                box_mask = _extract_geodesic_mask_roi(
                    rgb,
                    gray,
                    grad,
                    global_occ,
                    sx1,
                    sy1,
                    sx2,
                    sy2,
                    bh,
                    core_poly,
                    search_poly,
                    k3_rect,
                    k3_ell,
                    k3_cross,
                    bg_estimate=bg_estimate,
                )
                if box_mask is not None:
                    final_mask[sy1:sy2, sx1:sx2] = cv2.bitwise_or(final_mask[sy1:sy2, sx1:sx2], box_mask)
            row_pts.append(pts)

        if not row_pts:
            continue

        all_pts = np.concatenate(row_pts, axis=0)
        rx, ry, rw, rh = cv2.boundingRect(all_pts)
        line_h = max(10, rh)

        if rw >= int(line_h * 1.5):
            _scan_adjacent_punctuation(
                rgb,
                gray,
                grad,
                global_occ,
                final_mask,
                rx,
                ry,
                rw,
                rh,
                line_h,
                k3_rect,
                k3_ell,
                k3_cross,
            )

        if is_only_dots and len(group) > 1:
            _bridge_dots_row(
                rgb,
                gray,
                grad,
                global_occ,
                final_mask,
                group,
                ry,
                rh,
                line_h,
                k3_rect,
                k3_ell,
                k3_cross,
            )

    return final_mask


def _fallback_box_fill(work_img, work_mask, radius):
    """Fills masked pixels via weighted neighborhood box filter if cv2.inpaint raises cv2.error."""
    k = max(3, min(31, (int(radius) * 2 + 1) | 1))
    valid_f = np.ascontiguousarray((work_mask == 0), dtype=np.float32)
    w_sum = cv2.boxFilter(valid_f, -1, (k, k), normalize=True, borderType=cv2.BORDER_REPLICATE)
    img_f = work_img.astype(np.float32)
    weighted = np.ascontiguousarray(img_f * valid_f[:, :, None], dtype=np.float32)
    num = cv2.boxFilter(weighted, -1, (k, k), normalize=True, borderType=cv2.BORDER_REPLICATE)
    blurred = cv2.GaussianBlur(work_img, (k, k), 0).astype(np.float32)
    has_ref = (w_sum > 1e-4)[:, :, None]
    fill = np.where(has_ref, num / np.maximum(w_sum[:, :, None], 1e-4), blurred)
    mask_bool = (work_mask > 0)[:, :, None]
    out = np.where(mask_bool, fill, img_f)
    return np.ascontiguousarray(np.clip(out, 0, 255), dtype=np.uint8)


def inpaint_cv2_anti_poison(crop_img, crop_mask, radius=4, max_scrub_iters=5):
    """
    CV2-only anti-poisoning Telea inpainter.
    Peels stray dark outline, drop-shadow, and bright halo pixels sitting along
    the outer 1-5px mask rim via O(1) boxFilter background estimation and plugs
    tiny enclosed pockets before cv2.INPAINT_TELEA, then applies an outward 3x3
    feather blend to preserve crisp background pixels.
    """
    if (
        crop_img is None
        or crop_mask is None
        or not isinstance(crop_img, np.ndarray)
        or not isinstance(crop_mask, np.ndarray)
        or crop_img.size == 0
        or crop_mask.size == 0
        or crop_img.ndim not in (2, 3)
        or crop_mask.ndim not in (2, 3)
    ):
        return crop_img

    h, w = crop_img.shape[:2]
    if h < 1 or w < 1:
        return crop_img

    orig_ndim = crop_img.ndim
    orig_channels = 1 if orig_ndim == 2 else crop_img.shape[2]
    if orig_ndim == 3 and orig_channels < 1:
        return crop_img

    src_u8 = crop_img if crop_img.dtype == np.uint8 else np.clip(crop_img, 0, 255).astype(np.uint8)
    alpha_channel = None
    if orig_ndim == 2:
        work_img = cv2.cvtColor(np.ascontiguousarray(src_u8, dtype=np.uint8), cv2.COLOR_GRAY2BGR)
    elif orig_channels == 4:
        alpha_channel = np.ascontiguousarray(src_u8[:, :, 3], dtype=np.uint8)
        work_img = np.ascontiguousarray(src_u8[:, :, :3], dtype=np.uint8)
    elif orig_channels == 3:
        work_img = np.ascontiguousarray(src_u8, dtype=np.uint8)
    elif orig_channels > 4:
        work_img = np.ascontiguousarray(src_u8[:, :, :3], dtype=np.uint8)
    else:
        work_img = cv2.cvtColor(np.ascontiguousarray(src_u8[:, :, 0], dtype=np.uint8), cv2.COLOR_GRAY2BGR)
    work_img = np.ascontiguousarray(work_img, dtype=np.uint8)

    mask_2d = crop_mask[:, :, 0] if crop_mask.ndim == 3 else crop_mask
    if mask_2d.shape[:2] != (h, w):
        if mask_2d.shape[0] < 1 or mask_2d.shape[1] < 1:
            return crop_img
        mask_u8_raw = mask_2d if mask_2d.dtype == np.uint8 else np.where(mask_2d > 0, np.uint8(255), np.uint8(0))
        mask_2d = cv2.resize(
            np.ascontiguousarray(mask_u8_raw, dtype=np.uint8),
            (w, h),
            interpolation=cv2.INTER_NEAREST,
        )

    work_mask = np.ascontiguousarray(np.where(mask_2d > 0, np.uint8(255), np.uint8(0)), dtype=np.uint8)
    if cv2.countNonZero(work_mask) == 0:
        return crop_img

    # Mean luminance is channel-order-invariant across RGB and BGR frames.
    gray = np.ascontiguousarray(work_img.astype(np.float32).mean(axis=2), dtype=np.float32)
    k3_ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    k3_cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    # Cap rim expansion within 5px of original mask to prevent textured background flooding.
    k_cap = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    max_zone = cv2.dilate(work_mask, k_cap, iterations=1)

    for _ in range(max(0, int(max_scrub_iters))):
        ring = cv2.bitwise_and(
            cv2.subtract(cv2.dilate(work_mask, k3_ell, iterations=1), work_mask),
            max_zone,
        )
        if cv2.countNonZero(ring) == 0:
            break

        valid_f = np.ascontiguousarray((work_mask == 0) & (ring == 0), dtype=np.float32)
        gray_valid = np.ascontiguousarray(gray * valid_f, dtype=np.float32)
        w_sum = cv2.boxFilter(valid_f, -1, (11, 11), normalize=True, borderType=cv2.BORDER_REPLICATE)
        has_ref = w_sum > 0.08
        ref_gray = (
            cv2.boxFilter(gray_valid, -1, (11, 11), normalize=True, borderType=cv2.BORDER_REPLICATE)
            / np.maximum(w_sum, 1e-5)
        )

        lum_diff = gray - ref_gray
        dark_poison = (lum_diff <= -16.0) & (gray < 95.0)
        deep_dark = (lum_diff <= -8.0) & (gray < 52.0)
        weber_shadow = (ref_gray >= 25.0) & (gray < ref_gray * 0.72) & (lum_diff <= -12.0)
        bright_poison = (lum_diff >= 24.0) & (gray > 205.0)

        poison = (ring > 0) & has_ref & (dark_poison | deep_dark | weber_shadow | bright_poison)
        if not np.any(poison):
            break
        work_mask[poison] = 255

    # Final 1px 4-connected AA-fringe check catches soft outer transitions around dark outlines.
    ring_aa = cv2.bitwise_and(
        cv2.subtract(cv2.dilate(work_mask, k3_cross, iterations=1), work_mask),
        max_zone,
    )
    if cv2.countNonZero(ring_aa) > 0:
        valid_f = np.ascontiguousarray((work_mask == 0) & (ring_aa == 0), dtype=np.float32)
        gray_valid = np.ascontiguousarray(gray * valid_f, dtype=np.float32)
        w_sum = cv2.boxFilter(valid_f, -1, (9, 9), normalize=True, borderType=cv2.BORDER_REPLICATE)
        has_ref = w_sum > 0.08
        ref_gray = (
            cv2.boxFilter(gray_valid, -1, (9, 9), normalize=True, borderType=cv2.BORDER_REPLICATE)
            / np.maximum(w_sum, 1e-5)
        )
        aa_fringe = (ring_aa > 0) & has_ref & ((gray - ref_gray) <= -10.0) & (gray < ref_gray * 0.85)
        work_mask[aa_fringe] = 255

    # Plug tiny enclosed pockets (<= 10x10) trapped inside the mask where outline specks can seed Telea.
    work_mask = np.ascontiguousarray(work_mask, dtype=np.uint8)
    cnts, hier = cv2.findContours(work_mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is not None and len(cnts) > 0:
        for idx, c in enumerate(cnts):
            if hier[0][idx][3] != -1:
                _, _, hw, hh = cv2.boundingRect(c)
                if hw <= 10 and hh <= 10:
                    cv2.drawContours(work_mask, [c], -1, 255, -1)

    # Pad with replicated border and zero-masked ring to prevent 1px OOB (OpenCV #31514) and 100%-masked crashes.
    safe_radius = max(1, min(15, int(radius)))
    pad = max(2, min(safe_radius, 4))
    padded_img = np.ascontiguousarray(
        cv2.copyMakeBorder(work_img, pad, pad, pad, pad, cv2.BORDER_REPLICATE),
        dtype=np.uint8,
    )
    padded_mask = np.ascontiguousarray(
        cv2.copyMakeBorder(work_mask, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0),
        dtype=np.uint8,
    )
    try:
        with _cv2_inpaint_lock:
            inpainted_padded = cv2.inpaint(padded_img, padded_mask, safe_radius, cv2.INPAINT_TELEA)
        inpainted = np.ascontiguousarray(inpainted_padded[pad:pad + h, pad:pad + w], dtype=np.uint8)
    except cv2.error:
        inpainted = _fallback_box_fill(work_img, work_mask, safe_radius)

    alpha = compute_outward_feather_alpha(work_mask, kernel_size=3)[:, :, None]
    blended = np.ascontiguousarray(
        np.clip(
            inpainted.astype(np.float32) * alpha + work_img.astype(np.float32) * (1.0 - alpha),
            0,
            255,
        ),
        dtype=np.uint8,
    )

    if orig_ndim == 2:
        return cv2.cvtColor(blended, cv2.COLOR_BGR2GRAY)
    if orig_channels == 1:
        return cv2.cvtColor(blended, cv2.COLOR_BGR2GRAY)[:, :, None]
    if alpha_channel is not None:
        return np.dstack([blended, alpha_channel])
    return blended
