import os
import numpy as np
import cv2
import onnxruntime as ort
import traceback
from core.logger import log_sys

# Fixed canonical buckets (multiples of 64) ordered by area so DirectML reuses GPU memory heaps.
_AOT_CANONICAL_BUCKETS = (
    (128, 256),
    (128, 512),
    (256, 512),
    (512, 512),
    (256, 1024),
    (768, 512),
    (512, 1024),
    (768, 1280),
)
_AOT_MAX_H = 768
_AOT_MAX_W = 1280


def _select_aot_bucket(h, w):
    """Selects the smallest-area canonical (H, W) bucket that fits (h, w)."""
    best = _AOT_CANONICAL_BUCKETS[-1]
    best_area = best[0] * best[1]
    for bh, bw in _AOT_CANONICAL_BUCKETS:
        if bh >= h and bw >= w:
            area = bh * bw
            if area < best_area:
                best = (bh, bw)
                best_area = area
    return best


class MangaAotONNX:
    def __init__(self, model_path=None):
        self.sess = None
        self.enabled = False
        
        from config import get_writable_dir
        base_dir = get_writable_dir()
        if not os.path.exists(os.path.join(base_dir, model_path)) and not os.path.isabs(model_path):
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        m_path = os.path.join(base_dir, model_path) if not os.path.exists(model_path) else model_path

        if not os.path.exists(m_path):
            raise FileNotFoundError(m_path)

        try:
            providers = ['DmlExecutionProvider', 'CPUExecutionProvider']
            sess_options = ort.SessionOptions()
            sess_options.add_session_config_entry('session.intra_op.allow_spinning', '0')
            sess_options.add_session_config_entry('session.inter_op.allow_spinning', '0')
            
            # DirectML requires sequential execution and disabled mem pattern to prevent 0xC0000005 crashes.
            sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_options.enable_mem_pattern = False
            sess_options.enable_cpu_mem_arena = False
            
            self.sess = ort.InferenceSession(m_path, sess_options=sess_options, providers=providers)
            self.enabled = True
        except Exception as e:
            raise e

    def _fallback_inpaint(self, image, mask):
        try:
            if image is None or mask is None or image.size == 0 or mask.size == 0:
                return image
            img_inp = image.copy()
            if len(img_inp.shape) == 2:
                img_inp = cv2.cvtColor(img_inp, cv2.COLOR_GRAY2BGR)
            elif img_inp.shape[2] == 4:
                img_inp = cv2.cvtColor(img_inp, cv2.COLOR_BGRA2BGR)

            mask_inp = mask.copy()
            if len(mask_inp.shape) == 3:
                mask_inp = cv2.cvtColor(mask_inp, cv2.COLOR_BGR2GRAY)

            from core.text_mask import inpaint_cv2_anti_poison
            return inpaint_cv2_anti_poison(
                np.ascontiguousarray(img_inp),
                np.ascontiguousarray(mask_inp),
                radius=5,
            )
        except Exception:
            return image

    def __call__(self, image, mask):
        if not self.enabled or self.sess is None:
            return self._fallback_inpaint(image, mask)

        if image is None or mask is None or image.size == 0 or mask.size == 0:
            return image

        orig_img = image.copy()
        orig_mask = mask.copy()

        try:
            origin_h, origin_w = orig_img.shape[:2]
            if origin_h < 1 or origin_w < 1:
                return orig_img

            if hasattr(image, "convert"):
                image = np.array(image.convert("RGB"))
            if hasattr(mask, "convert"):
                mask = np.array(mask.convert("L"))

            # 1. Color Format Setup (RGB 3-Channel)
            if len(image.shape) == 2:
                img_rgb = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
            elif image.shape[2] == 4:
                img_rgb = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
            else:
                img_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

            # 2. Mask Format Setup (Single channel)
            if len(mask.shape) == 3:
                mask_gray = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
            else:
                mask_gray = mask.copy()
            _, mask_bin = cv2.threshold(mask_gray, 127, 255, cv2.THRESH_BINARY)

            # Proportionally downscale oversized crops so inputs always fit canonical DirectML buckets.
            scale = 1.0
            if origin_h > _AOT_MAX_H or origin_w > _AOT_MAX_W:
                scale = min(_AOT_MAX_H / float(origin_h), _AOT_MAX_W / float(origin_w))
                work_w = max(1, int(round(origin_w * scale)))
                work_h = max(1, int(round(origin_h * scale)))
                work_img = cv2.resize(img_rgb, (work_w, work_h), interpolation=cv2.INTER_AREA)
                # Preserve thin 1-2px stroke masks during downscaling via area averaging + low threshold
                work_mask_soft = cv2.resize(mask_bin, (work_w, work_h), interpolation=cv2.INTER_AREA)
                _, work_mask = cv2.threshold(work_mask_soft, 10, 255, cv2.THRESH_BINARY)
            else:
                work_h, work_w = origin_h, origin_w
                work_img = img_rgb
                work_mask = mask_bin

            bucket_h, bucket_w = _select_aot_bucket(work_h, work_w)
            pad_h = bucket_h - work_h
            pad_w = bucket_w - work_w

            # Reflect-101 requires pad < source dimension; fall back to edge replication for tiny crops.
            border_mode = cv2.BORDER_REFLECT_101 if (pad_h < work_h and pad_w < work_w) else cv2.BORDER_REPLICATE
            img_padded = cv2.copyMakeBorder(work_img, 0, pad_h, 0, pad_w, border_mode)
            mask_padded = cv2.copyMakeBorder(work_mask, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)

            # 4. Normalization: Image -> [-1, 1], Mask -> [0, 1] float32 (1, C, H, W)
            img_float = (img_padded.astype(np.float32) / 127.5) - 1.0
            
            # DirectML execution provider requires C-contiguous memory.
            img_tensor = np.ascontiguousarray(np.transpose(img_float, (2, 0, 1)))[None, ...]
            mask_float = np.ascontiguousarray(mask_padded > 127).astype(np.float32)[None, None, ...]
            
            # Set masked region values to zero.
            img_tensor = img_tensor * (1.0 - mask_float)
            
            # DirectML GPU inference.
            outputs = self.sess.run(None, {'image': img_tensor, 'mask': mask_float})
            out = outputs[0][0] # (3, H, W)

            out_hwc = np.transpose(out, (1, 2, 0)) # (H, W, 3)
            out_uint8 = np.clip((out_hwc + 1.0) * 127.5, 0, 255).astype(np.uint8)

            # Convert to BGR format
            out_bgr = cv2.cvtColor(out_uint8, cv2.COLOR_RGB2BGR)
            
            # Crop bucket padding and restore original crop dimensions if downscaled
            result = out_bgr[0:work_h, 0:work_w]
            if scale < 1.0:
                result = cv2.resize(result, (origin_w, origin_h), interpolation=cv2.INTER_LINEAR)
            return result

        except Exception as e:
            log_sys(f"[ERROR] [AOT-GAN] Inpainting error: {e}")
            return self._fallback_inpaint(orig_img, orig_mask)
