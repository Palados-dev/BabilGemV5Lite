import os
import numpy as np
import cv2
import onnxruntime as ort
import traceback
from ui.logger import log_sys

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
            
            # [CRITICAL FIX]: Disable memory pattern optimization to prevent DirectML from 
            # crashing (Access Violation) when the input image shape changes dynamically 
            # (e.g. when the user changes the OCR region).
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

            return cv2.inpaint(img_inp, mask_inp, 5, cv2.INPAINT_TELEA)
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

            # 3. Pad H and W to multiples of 64 to fit model and prevent VRAM bloat. (DirectML Shader Caching Bloat Fix)
            STEP_SIZE = 64
            pad_h = (STEP_SIZE - origin_h % STEP_SIZE) % STEP_SIZE
            pad_w = (STEP_SIZE - origin_w % STEP_SIZE) % STEP_SIZE
            
            img_padded = cv2.copyMakeBorder(img_rgb, 0, pad_h, 0, pad_w, cv2.BORDER_REFLECT_101)
            mask_padded = cv2.copyMakeBorder(mask_bin, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)

            # 4. Normalization: Image -> [-1, 1], Mask -> [0, 1] float32 (1, C, H, W)
            img_float = (img_padded.astype(np.float32) / 127.5) - 1.0
            
            # CRITICAL: ONNX DmlExecutionProvider requires C-contiguous memory!
            img_tensor = np.ascontiguousarray(np.transpose(img_float, (2, 0, 1)))[None, ...]
            mask_float = np.ascontiguousarray(mask_padded > 127).astype(np.float32)[None, None, ...]
            
            # CRITICAL: Masked region must be 0.0
            img_tensor = img_tensor * (1.0 - mask_float)
            
            # 5. DirectML GPU Inference (NATIVE RESOLUTION!)
            outputs = self.sess.run(None, {'image': img_tensor, 'mask': mask_float})
            out = outputs[0][0] # (3, H, W)

            out_hwc = np.transpose(out, (1, 2, 0)) # (H, W, 3)
            out_uint8 = np.clip((out_hwc + 1.0) * 127.5, 0, 255).astype(np.uint8)

            # Convert to BGR format
            out_bgr = cv2.cvtColor(out_uint8, cv2.COLOR_RGB2BGR)
            
            # Crop padding to retrieve original size
            result = out_bgr[0:origin_h, 0:origin_w]
            return result

        except Exception as e:
            log_sys(f"[ERROR] [AOT-GAN] Inpainting error: {e}")
            return self._fallback_inpaint(orig_img, orig_mask)
