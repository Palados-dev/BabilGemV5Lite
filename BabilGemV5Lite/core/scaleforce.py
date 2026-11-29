"""ScaleForce CPU/OpenCV screenshot upscaler implementing BreadFish64's algorithm."""

import cv2
import numpy as np

# ITU-R BT.2020 luma and chroma scaling constants matching ScaleForce.hlsl
_BT2020_KR = np.float32(0.2627)
_BT2020_KG = np.float32(0.6780)
_BT2020_KB = np.float32(0.0593)
_SCALE_CB = np.float32(0.5 / (1.0 - 0.0593))
_SCALE_CR = np.float32(0.5 / (1.0 - 0.2627))


def _compute_color_distance(ref_f, nbr_f, ref_a=None, nbr_a=None):
    """Computes perceptual BT.2020 YCbCr distance (with optional alpha correction)."""
    diff = ref_f - nbr_f
    if diff.ndim == 2:
        dist = np.abs(diff)
    else:
        y = (
            diff[:, :, 0] * _BT2020_KR
            + diff[:, :, 1] * _BT2020_KG
            + diff[:, :, 2] * _BT2020_KB
        )
        cb = (diff[:, :, 2] - y) * _SCALE_CB
        cr = (diff[:, :, 0] - y) * _SCALE_CR
        d2 = y * y + cb * cb + cr * cr
        if ref_a is not None and nbr_a is not None:
            da = ref_a - nbr_a
            return np.sqrt(np.maximum(0.0, ref_a * nbr_a * d2 + da * da))
        dist = np.sqrt(np.maximum(0.0, d2))

    if ref_a is not None and nbr_a is not None:
        da = ref_a - nbr_a
        return np.sqrt(np.maximum(0.0, ref_a * nbr_a * dist * dist + da * da))
    return dist


def _sample_neighbor(src_rgb_f, src_a_f, map_x, map_y, dx, dy):
    """Samples bilinearly shifted neighbor pixels at integer texel offset (dx, dy)."""
    sx = map_x + np.float32(dx)
    sy = map_y + np.float32(dy)
    rgb = cv2.remap(src_rgb_f, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if src_a_f is not None:
        alpha = cv2.remap(src_a_f, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    else:
        alpha = None
    return rgb, alpha


def _apply_subtle_cas(img_np, sharpness):
    """Applies mild OpenCV unsharp contrast blending while preserving any alpha channel."""
    if img_np is None or img_np.size == 0 or sharpness <= 0.01:
        return img_np
    strength = max(0.0, min(0.85, float(sharpness) * 0.75))
    if img_np.ndim == 3 and img_np.shape[2] == 4:
        rgb = img_np[:, :, :3]
        blur = cv2.GaussianBlur(rgb, (0, 0), 0.9)
        sharp_rgb = cv2.addWeighted(rgb, 1.0 + strength, blur, -strength, 0)
        return np.dstack([sharp_rgb, img_np[:, :, 3]])
    blur = cv2.GaussianBlur(img_np, (0, 0), 0.9)
    return cv2.addWeighted(img_np, 1.0 + strength, blur, -strength, 0)


def upscale_scaleforce(img_np, target_w=1920, target_h=1080, fill_screen=True, cas_sharpness=0.0):
    """
    Upscales an image to target dimensions using the ScaleForce edge-adaptive filter.
    Supports 2D grayscale, 3-channel RGB, and 4-channel RGBA uint8 arrays.
    """
    if img_np is None or img_np.size == 0:
        return None

    nh, nw = img_np.shape[:2]
    if nh <= 0 or nw <= 0:
        return None

    if fill_screen:
        out_w, out_h = max(1, int(target_w)), max(1, int(target_h))
    else:
        scale = min(float(target_w) / float(nw), float(target_h) / float(nh))
        out_w = max(1, int(round(nw * scale)))
        out_h = max(1, int(round(nh * scale)))

    if nw == out_w and nh == out_h:
        return _apply_subtle_cas(img_np, cas_sharpness) if cas_sharpness > 0.01 else img_np

    # Normalize source pixel values to [0, 1] float32 before bilinear neighbor sampling
    if img_np.ndim == 2:
        src_rgb_f = img_np.astype(np.float32) * np.float32(1.0 / 255.0)
        src_a_f = None
    elif img_np.shape[2] == 4:
        src_rgb_f = img_np[:, :, :3].astype(np.float32) * np.float32(1.0 / 255.0)
        src_a_f = img_np[:, :, 3].astype(np.float32) * np.float32(1.0 / 255.0)
    else:
        src_rgb_f = img_np[:, :, :3].astype(np.float32) * np.float32(1.0 / 255.0)
        src_a_f = None

    # Pixel-center-aligned sampling grid matching GPU texture coordinates
    u = (np.arange(out_w, dtype=np.float32) + np.float32(0.5)) * np.float32(nw / float(out_w)) - np.float32(0.5)
    v = (np.arange(out_h, dtype=np.float32) + np.float32(0.5)) * np.float32(nh / float(out_h)) - np.float32(0.5)
    map_x, map_y = np.meshgrid(u, v)

    cc_rgb, cc_a = _sample_neighbor(src_rgb_f, src_a_f, map_x, map_y, 0, 0)

    def _dist_at(dx, dy):
        nbr_rgb, nbr_a = _sample_neighbor(src_rgb_f, src_a_f, map_x, map_y, dx, dy)
        return _compute_color_distance(cc_rgb, nbr_rgb, cc_a, nbr_a)

    d_tl = _dist_at(-1, 1)
    d_tc = _dist_at(0, 1)
    d_tr = _dist_at(1, 1)
    d_cr = _dist_at(1, 0)

    d_br = _dist_at(1, -1)
    d_bc = _dist_at(0, -1)
    d_bl = _dist_at(-1, -1)
    d_cl = _dist_at(-1, 0)

    total_dist = d_tl + d_tc + d_tr + d_cr + d_br + d_bc + d_bl + d_cl

    tmp_x = d_tl - d_br
    tmp_y = d_tc - d_bc
    tmp_z = d_tr - d_bl
    tmp_w = d_cr - d_cl

    ox = tmp_w + tmp_z - tmp_x
    oy = tmp_y + tmp_z + tmp_x

    valid = total_dist > np.float32(1e-6)
    safe_total = np.where(valid, total_dist, np.float32(1.0))
    clamp_val = np.hypot(ox, oy) / safe_total

    final_ox = np.where(valid, np.clip(ox, -clamp_val, clamp_val), np.float32(0.0))
    final_oy = np.where(valid, np.clip(oy, -clamp_val, clamp_val), np.float32(0.0))

    final_x = (map_x - final_ox).astype(np.float32)
    final_y = (map_y - final_oy).astype(np.float32)

    out = cv2.remap(img_np, final_x, final_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if cas_sharpness > 0.01:
        out = _apply_subtle_cas(out, cas_sharpness)
    return out
