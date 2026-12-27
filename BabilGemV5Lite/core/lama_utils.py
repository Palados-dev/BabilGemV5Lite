import hashlib
import os
import threading

import state
from core.logger import log_sys

LAMA_MODEL_FILENAME = "lama_dml_opt.onnx"
LAMA_OPT_MODEL_FILENAME = "lama_dml_opt.onnx"
LAMA_FP32_URL = "https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx?download=true"
LAMA_DML_FALLBACK_URL = "https://github.com/mschneider85/silberkorn/releases/download/lama-dml-1/lama_dml.onnx"
LAMA_DML_EXPECTED_SHA256 = "10be5108153a7dccfff7cab8a266d4716099570c0a62c16c5552e9bbd78b9a95"


def _sha256_file(path):
    """Computes SHA-256 hex digest of a file in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def patch_lama_for_directml(src_path, dst_path):
    """
    Rewrites rank-5 Fourier MatMul nodes in Carve/LaMa-ONNX (lama_fp32.onnx) into
    4-D x 2-D MatMul + Unsqueeze so DirectML GEMM executes the full graph on GPU.
    """
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper, shape_inference

    model = onnx.load(src_path)
    graph = model.graph
    inferred = shape_inference.infer_shapes(model)
    rank = {
        v.name: len(v.type.tensor_type.shape.dim)
        for v in list(inferred.graph.value_info) + list(graph.input)
    }
    producer = {out: node for node in graph.node for out in node.output}
    consts = {init.name: numpy_helper.to_array(init) for init in graph.initializer}

    def _const_value(name):
        if name in consts:
            return consts[name]
        prod = producer.get(name)
        if prod is not None and prod.op_type == "Constant" and prod.attribute:
            return numpy_helper.to_array(prod.attribute[0].t)
        return None

    axes_name = "lama_fix_axes_minus1"
    if axes_name not in consts:
        graph.initializer.append(
            numpy_helper.from_array(np.array([-1], dtype=np.int64), axes_name)
        )

    new_nodes = []
    rewritten = 0
    for node in graph.node:
        if (
            node.op_type == "MatMul"
            and rank.get(node.input[0]) == 2
            and rank.get(node.input[1]) == 5
        ):
            unsqueezed = producer.get(node.input[1])
            axes = (
                _const_value(unsqueezed.input[1])
                if unsqueezed is not None
                and unsqueezed.op_type == "Unsqueeze"
                and len(unsqueezed.input) > 1
                else None
            )
            if axes is not None and [int(a) for a in axes.ravel()] in ([-1], [4]):
                mat_a, tensor_x, out_name = node.input[0], unsqueezed.input[0], node.output[0]
                at_name = f"{node.name}/fix_At"
                mm_name = f"{node.name}/fix_mm"
                new_nodes.extend([
                    helper.make_node("Transpose", [mat_a], [at_name], name=f"{node.name}/fix_T", perm=[1, 0]),
                    helper.make_node("MatMul", [tensor_x, at_name], [mm_name], name=f"{node.name}/fix_MatMul"),
                    helper.make_node("Unsqueeze", [mm_name, axes_name], [out_name], name=f"{node.name}/fix_Unsqueeze"),
                ])
                rewritten += 1
                continue
        new_nodes.append(node)

    del graph.node[:]
    graph.node.extend(new_nodes)

    onnx.checker.check_model(model)
    tmp_dst = dst_path + ".tmp"
    onnx.save(model, tmp_dst)
    if os.path.exists(dst_path):
        os.remove(dst_path)
    os.rename(tmp_dst, dst_path)
    return rewritten


def resolve_lama_model_path():
    """Returns candidate path for lama_dml.onnx inside writable or project models directory."""
    from config import get_writable_dir

    writable_path = os.path.join(get_writable_dir(), "models", LAMA_MODEL_FILENAME)
    if os.path.exists(writable_path):
        return writable_path
    proj_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", LAMA_MODEL_FILENAME)
    if os.path.exists(proj_path):
        return proj_path
    return writable_path


def ensure_lama_model(models_dir=None):
    """Ensures models/lama_dml_opt.onnx exists on disk, downloading and patching if necessary."""
    target_path = (
        os.path.join(models_dir, LAMA_MODEL_FILENAME)
        if models_dir
        else resolve_lama_model_path()
    )
    if os.path.exists(target_path) and os.path.getsize(target_path) > 50 * 1024 * 1024:
        return target_path

    models_dir = os.path.dirname(target_path)
    os.makedirs(models_dir, exist_ok=True)
    from core.bootstrap import HF_BASE_URL, download_file_with_progress

    min_lama_bytes = 50 * 1024 * 1024

    # First try downloading the pre-patched model from the official release repo
    primary_url = f"{HF_BASE_URL}/{LAMA_MODEL_FILENAME}?download=true"
    log_sys(f"[INFO] [LaMa] Downloading {LAMA_MODEL_FILENAME} from official model repository...")
    if download_file_with_progress(
        primary_url,
        target_path,
        LAMA_MODEL_FILENAME,
        log_cb=log_sys,
        min_bytes=min_lama_bytes,
    ):
        if os.path.exists(target_path) and os.path.getsize(target_path) > min_lama_bytes:
            return target_path

    # Prefer patching official Carve/LaMa-ONNX when onnx is installed
    try:
        import onnx  # noqa: F401
        has_onnx = True
    except ImportError:
        has_onnx = False

    if has_onnx:
        try:
            raw_fp32_path = os.path.join(models_dir, "lama_fp32.onnx")
            if not os.path.exists(raw_fp32_path) or os.path.getsize(raw_fp32_path) < min_lama_bytes:
                log_sys("[INFO] [LaMa] Downloading Carve/LaMa-ONNX (lama_fp32.onnx)...")
                if not download_file_with_progress(
                    LAMA_FP32_URL,
                    raw_fp32_path,
                    "Carve/LaMa-ONNX",
                    log_cb=log_sys,
                    min_bytes=min_lama_bytes,
                ):
                    raise RuntimeError("Failed to download lama_fp32.onnx from Hugging Face")

            log_sys("[INFO] [LaMa] Patching rank-5 MatMul nodes for DirectML compatibility...")
            rewritten = patch_lama_for_directml(raw_fp32_path, target_path)
            log_sys(f"[INFO] [LaMa] DirectML patch applied ({rewritten} MatMul nodes rewritten).")
            try:
                os.remove(raw_fp32_path)
            except Exception:
                pass
            return target_path
        except Exception as e:
            log_sys(f"[WARN] [LaMa] Carve/LaMa-ONNX patch path failed ({e}); falling back to pre-patched release...")

    # Fallback when Carve/LaMa-ONNX or onnx fails: fetch pre-patched model and verify SHA-256
    log_sys("[INFO] [LaMa] Downloading DirectML-patched lama_dml.onnx...")
    if not download_file_with_progress(
        LAMA_DML_FALLBACK_URL,
        target_path,
        LAMA_MODEL_FILENAME,
        log_cb=log_sys,
        min_bytes=min_lama_bytes,
    ):
        raise RuntimeError("Failed to download pre-patched lama_dml.onnx")
    actual_sha = _sha256_file(target_path)
    if actual_sha.lower() != LAMA_DML_EXPECTED_SHA256:
        try:
            os.remove(target_path)
        except Exception:
            pass
        raise RuntimeError(f"SHA-256 mismatch for lama_dml.onnx: {actual_sha}")
    return target_path


def ensure_static_opt_lama_model(src_path):
    """
    Creates or reuses a static batch=1 constant-folded cache (lama_dml_opt.onnx)
    to eliminate CPU-bound shape ops and CPU<->GPU Memcpy sync barriers in DirectML.
    Falls back to src_path if optimization fails or dependencies are missing.
    """
    if not src_path or not os.path.exists(src_path):
        return src_path

    opt_path = os.path.join(os.path.dirname(src_path), LAMA_OPT_MODEL_FILENAME)
    try:
        if (
            os.path.exists(opt_path)
            and os.path.getsize(opt_path) > 50 * 1024 * 1024
            and os.path.getmtime(opt_path) >= os.path.getmtime(src_path)
        ):
            return opt_path

        if os.path.getsize(src_path) <= 50 * 1024 * 1024:
            return src_path

        import onnx
        import onnxruntime as ort

        model = onnx.load(src_path)
        for inp in model.graph.input:
            if inp.type.tensor_type.shape.dim:
                inp.type.tensor_type.shape.dim[0].dim_value = 1
                inp.type.tensor_type.shape.dim[0].ClearField("dim_param")
        for out in model.graph.output:
            if out.type.tensor_type.shape.dim:
                out.type.tensor_type.shape.dim[0].dim_value = 1
                out.type.tensor_type.shape.dim[0].ClearField("dim_param")

        tmp_static = opt_path + ".static.tmp"
        tmp_opt = opt_path + ".opt.tmp"
        try:
            onnx.save(model, tmp_static)
            so = ort.SessionOptions()
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            so.optimized_model_filepath = tmp_opt
            so.add_session_config_entry("session.intra_op.allow_spinning", "0")
            so.add_session_config_entry("session.inter_op.allow_spinning", "0")
            _ = ort.InferenceSession(tmp_static, sess_options=so, providers=["CPUExecutionProvider"])

            if os.path.exists(tmp_opt) and os.path.getsize(tmp_opt) > 50 * 1024 * 1024:
                os.replace(tmp_opt, opt_path)
                log_sys(f"[INFO] [LaMa] Built static batch=1 DirectML cache: {LAMA_OPT_MODEL_FILENAME}")
                return opt_path
        finally:
            for tmp_file in (tmp_static, tmp_opt):
                if os.path.exists(tmp_file):
                    try:
                        os.remove(tmp_file)
                    except Exception:
                        pass
    except Exception as e:
        log_sys(f"[WARNING] [LaMa] Static model optimization skipped: {e}")
    return src_path


def unload_lama():
    """Releases only the LaMa ONNX session from RAM/VRAM without unloading OCR."""
    import gc

    with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
        inst = getattr(state, "lama_inpaint", None)
        if inst is not None:
            try:
                if hasattr(inst, "sess"):
                    inst.sess = None
                if hasattr(inst, "enabled"):
                    inst.enabled = False
            except Exception:
                pass
            state.lama_inpaint = None
        state.lama_loading = False
        gc.collect()


def load_lama():
    """Asynchronously loads the DirectML-patched LaMa inpainter into state.lama_inpaint."""
    if getattr(state, "lama_inpaint", None) is not None or getattr(state, "lama_loading", False):
        return

    state.lama_loading = True

    def _worker():
        try:
            from core.lama_onnx import LaMaONNX

            model_path = ensure_static_opt_lama_model(ensure_lama_model())
            with getattr(state, "onnx_lock", __import__("contextlib").nullcontext()):
                model = LaMaONNX(model_path)
                # Run a 1x dummy pass in background so DirectML JIT compiles before first translation
                if model.enabled and model.sess is not None:
                    import numpy as np

                    dummy_img = np.zeros((1, 3, 512, 512), dtype=np.float32)
                    dummy_mask = np.zeros((1, 1, 512, 512), dtype=np.float32)
                    model.sess.run(None, {"image": dummy_img, "mask": dummy_mask})
                if model.enabled:
                    state.lama_inpaint = model
                    log_sys("[INFO] [LaMa] DirectML model ready.")
        except Exception as e:
            log_sys(f"[ERROR] [LaMa] Failed to load model: {e}")
        finally:
            state.lama_loading = False

    threading.Thread(target=_worker, daemon=True).start()
