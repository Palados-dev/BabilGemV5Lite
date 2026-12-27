import contextlib
import ctypes
import os

import cv2
import numpy as np
import onnxruntime as ort

from core.logger import log_sys

_LAMA_INPUT_SIZE = 512
_THREAD_PRIORITY_BELOW_NORMAL = -1


@contextlib.contextmanager
def _below_normal_thread_priority():
    """Temporarily lowers current Windows thread priority to avoid frame drops in foreground apps."""
    if os.name != "nt":
        yield
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetCurrentThread()
        prev_prio = kernel32.GetThreadPriority(handle)
        changed = bool(kernel32.SetThreadPriority(handle, _THREAD_PRIORITY_BELOW_NORMAL))
    except Exception:
        yield
        return
    try:
        yield
    finally:
        if changed:
            try:
                kernel32.SetThreadPriority(handle, prev_prio)
            except Exception:
                pass


class LaMaONNX:
    """DirectML-compatible ONNX Runtime wrapper for Carve/LaMa-ONNX (512x512 fixed input)."""

    def __init__(self, model_path=None):
        self.sess = None
        self.enabled = False

        from config import get_writable_dir

        base_dir = get_writable_dir()
        if model_path and not os.path.isabs(model_path) and not os.path.exists(os.path.join(base_dir, model_path)):
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        m_path = model_path if (model_path and os.path.exists(model_path)) else os.path.join(base_dir, model_path)

        if not os.path.exists(m_path):
            raise FileNotFoundError(m_path)

        if os.path.basename(m_path) == "lama_dml.onnx":
            opt_candidate = os.path.join(os.path.dirname(m_path), "lama_dml_opt.onnx")
            if (
                os.path.exists(opt_candidate)
                and os.path.getsize(opt_candidate) > 50 * 1024 * 1024
                and os.path.getmtime(opt_candidate) >= os.path.getmtime(m_path)
            ):
                m_path = opt_candidate

        providers = ["DmlExecutionProvider", "CPUExecutionProvider"]
        sess_options = ort.SessionOptions()
        sess_options.intra_op_num_threads = 2
        sess_options.inter_op_num_threads = 1
        sess_options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        sess_options.add_session_config_entry("session.inter_op.allow_spinning", "0")
        # DirectML requires sequential execution and disabled mem pattern to prevent 0xC0000005 crashes.
        sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        sess_options.enable_mem_pattern = False
        sess_options.enable_cpu_mem_arena = False

        self.sess = ort.InferenceSession(m_path, sess_options=sess_options, providers=providers)
        self.enabled = True

    def _fallback_inpaint(self, image, mask):
        """Falls back to OpenCV Telea inpainting if ONNX inference is unavailable."""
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

            orig_channels = 1 if len(image.shape) == 2 else image.shape[2]
            alpha_channel = None
            if len(image.shape) == 2:
                img_3ch = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
            elif image.shape[2] == 4:
                alpha_channel = image[:, :, 3]
                img_3ch = image[:, :, :3]
            else:
                img_3ch = image

            if len(mask.shape) == 3:
                mask_gray = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
            else:
                mask_gray = mask
            _, mask_bin = cv2.threshold(mask_gray, 127, 255, cv2.THRESH_BINARY)

            # Expand mask by 1px to cover anti-aliased glyph edges before LaMa sees them
            kernel_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            cond_mask = cv2.dilate(mask_bin, kernel_dil, iterations=1)

            downscaled = False
            if origin_h > _LAMA_INPUT_SIZE or origin_w > _LAMA_INPUT_SIZE:
                downscaled = True
                scale = float(_LAMA_INPUT_SIZE) / float(max(origin_h, origin_w))
                work_w = max(1, min(_LAMA_INPUT_SIZE, int(round(origin_w * scale))))
                work_h = max(1, min(_LAMA_INPUT_SIZE, int(round(origin_h * scale))))
                work_img = cv2.resize(img_3ch, (work_w, work_h), interpolation=cv2.INTER_AREA)
                # Preserve thin 1-2px strokes during downscaling using INTER_AREA + low threshold
                work_mask_soft = cv2.resize(cond_mask, (work_w, work_h), interpolation=cv2.INTER_AREA)
                _, work_mask = cv2.threshold(work_mask_soft, 10, 255, cv2.THRESH_BINARY)
                work_mask = cv2.dilate(work_mask, kernel_dil, iterations=1)
            else:
                work_h, work_w = origin_h, origin_w
                work_img = img_3ch
                work_mask = cond_mask

            pad_h = _LAMA_INPUT_SIZE - work_h
            pad_w = _LAMA_INPUT_SIZE - work_w
            top = pad_h // 2
            bottom = pad_h - top
            left = pad_w // 2
            right = pad_w - left

            can_reflect = (
                top < work_h and bottom < work_h and left < work_w and right < work_w
            )
            border_mode = cv2.BORDER_REFLECT_101 if can_reflect else cv2.BORDER_REPLICATE
            img_padded = cv2.copyMakeBorder(work_img, top, bottom, left, right, border_mode)
            mask_padded = cv2.copyMakeBorder(work_mask, top, bottom, left, right, cv2.BORDER_CONSTANT, value=0)

            img_float = img_padded.astype(np.float32) / 255.0
            img_tensor = np.ascontiguousarray(np.transpose(img_float, (2, 0, 1)))[None, ...]
            mask_tensor = np.ascontiguousarray((mask_padded > 127).astype(np.float32))[None, None, ...]

            with _below_normal_thread_priority():
                outputs = self.sess.run(None, {"image": img_tensor, "mask": mask_tensor})
            out = outputs[0][0]
            out_hwc = np.transpose(out, (1, 2, 0))
            out_uint8 = np.clip(np.rint(out_hwc), 0, 255).astype(np.uint8)

            result = out_uint8[top:top + work_h, left:left + work_w]
            if downscaled:
                result = cv2.resize(result, (origin_w, origin_h), interpolation=cv2.INTER_LANCZOS4)

            if orig_channels == 1:
                return cv2.cvtColor(result, cv2.COLOR_RGB2GRAY)
            if alpha_channel is not None:
                return np.dstack([result, alpha_channel])
            return result

        except Exception as e:
            log_sys(f"[ERROR] [LaMa] Inpainting error: {e}")
            return self._fallback_inpaint(orig_img, orig_mask)
