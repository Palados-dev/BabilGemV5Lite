"""
BabilGemV5Lite Preflight Bootstrap & Asset Manager.
Verifies and downloads required AI models from Hugging Face and tools (LunaHook, Magpie),
while isolating caches strictly inside the project root for portable execution.
"""

import os
import sys
import shutil
import urllib.request
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# 1. Cache directory configuration.
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
MODELS_DIR = os.path.join(ROOT_DIR, "models")
TOOLS_DIR = os.path.join(ROOT_DIR, "tools")
CACHE_DIR = os.path.join(MODELS_DIR, ".cache")

os.environ["HF_HOME"] = os.path.join(CACHE_DIR, "huggingface")
os.environ["TORCH_HOME"] = os.path.join(CACHE_DIR, "torch")
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

# 2. Asset Manifests
HF_MODELS_REPO = "Maverick21125/BabilGemV5Lite-Models"
HF_BASE_URL = f"https://huggingface.co/{HF_MODELS_REPO}/resolve/main"

REQUIRED_MODELS = [
    "aot.onnx",
    "lama_dml_opt.onnx",
    "PP-OCRv6_keys.txt",
    "PP-OCRv6_medium_det_infer.onnx",
    "PP-OCRv6_medium_rec_infer.onnx",
    "PP-OCRv6_small_det_infer.onnx",
    "PP-OCRv6_small_rec_infer.onnx",
    "PP-OCRv6_tiny_det_infer.onnx",
    "PP-OCRv6_tiny_keys.txt",
    "PP-OCRv6_tiny_rec_infer.onnx",
]

MAGPIE_RELEASE_URL = "https://github.com/Blinue/Magpie/releases/download/v0.13.0/Magpie-v0.13.0-x64.zip"
MAGPIE_V12_CUNNY_BASE_URL = "https://raw.githubusercontent.com/Blinue/Magpie/v0.12.1/src/Effects/CuNNy"
MAGPIE_V13_EFFECTS_BASE_URL = "https://raw.githubusercontent.com/Blinue/Magpie/v0.13.0/src/Effects"


def ensure_directories():
    """Creates local directory structure within the project folder."""
    for folder in [
        MODELS_DIR,
        TOOLS_DIR,
        CACHE_DIR,
        os.path.join(ROOT_DIR, "Screenshots"),
        os.path.join(ROOT_DIR, ".cache", "tmp"),
    ]:
        os.makedirs(folder, exist_ok=True)


def download_file_with_progress(url: str, dest_path: str, label: str):
    """
    Downloads a remote file with progress reporting.
    Saves to a temporary file first to prevent corruption.
    """
    temp_path = dest_path + ".tmp"
    headers = {"User-Agent": "BabilGemV5Lite-Bootstrap/1.0"}
    req = urllib.request.Request(url, headers=headers)

    print(f"[BOOTSTRAP] Downloading {label}...")
    try:
        with urllib.request.urlopen(req, timeout=30) as response, open(temp_path, "wb") as out_file:
            total_size = int(response.headers.get("content-length", 0))
            downloaded = 0
            block_size = 64 * 1024

            while True:
                buffer = response.read(block_size)
                if not buffer:
                    break
                downloaded += len(buffer)
                out_file.write(buffer)

                if total_size > 0:
                    percent = int(downloaded * 100 / total_size)
                    mb_cur = downloaded / (1024 * 1024)
                    mb_tot = total_size / (1024 * 1024)
                    sys.stdout.write(f"\r  -> [{percent:3d}%] {mb_cur:.1f} MB / {mb_tot:.1f} MB")
                    sys.stdout.flush()

        print("\n  -> Download complete. Finalizing...")
        if os.path.exists(dest_path):
            os.remove(dest_path)
        os.rename(temp_path, dest_path)
        return True
    except Exception as e:
        print(f"\n[ERROR] Failed downloading {label}: {e}")
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        return False


def check_and_download_models():
    """Verifies all Hugging Face AI models and downloads missing ones."""
    ensure_directories()
    missing = [m for m in REQUIRED_MODELS if not os.path.exists(os.path.join(MODELS_DIR, m))]

    if not missing:
        print("[BOOTSTRAP] All AI models are verified and present in models/")
        return True

    print(f"[BOOTSTRAP] Found {len(missing)} missing models. Fetching from Hugging Face ({HF_MODELS_REPO})...")
    for model_name in missing:
        dest_path = os.path.join(MODELS_DIR, model_name)
        url = f"{HF_BASE_URL}/{model_name}?download=true"
        success = download_file_with_progress(url, dest_path, model_name)
        if not success:
            print(f"[ERROR] Could not download critical model {model_name}!")
            return False
    return True


def check_and_download_lunahook():
    """Verifies LunaHook binaries; downloads via range extraction if missing."""
    from core.lunahook_service import is_lunahook_installed, download_and_extract_lunahook

    if is_lunahook_installed():
        print("[BOOTSTRAP] LunaHook binaries verified in tools/lunahook/")
        return True

    print("[BOOTSTRAP] LunaHook not found. Downloading binaries from LunaTranslator release...")
    try:
        def _progress(pct):
            sys.stdout.write(f"\r  -> [LunaHook] Extracting binaries: {pct}%")
            sys.stdout.flush()

        res = download_and_extract_lunahook(progress_cb=_progress)
        print()
        if isinstance(res, tuple):
            ok, msg = bool(res[0]), str(res[1])
        else:
            ok, msg = bool(res), ""

        if ok and is_lunahook_installed():
            print("[BOOTSTRAP] LunaHook binaries verified successfully.")
            return True

        print(f"[ERROR] LunaHook extraction failed: {msg or 'Required binaries still missing.'}")
        return False
    except Exception as e:
        print(f"\n[ERROR] Failed extracting LunaHook automatically: {e}")
        return False


def ensure_magpie_extra_shaders():
    """Ensures ScaleForce, CuNNy v1, CuNNy2, and FSRCNNX HLSL shaders exist in tools/magpie/effects."""
    effects_dir = os.path.join(TOOLS_DIR, "magpie", "effects")
    os.makedirs(effects_dir, exist_ok=True)
    ok_all = True

    # 1. Ensure ScaleForce.hlsl is written on disk.
    sf_path = os.path.join(effects_dir, "ScaleForce.hlsl")
    if not os.path.exists(sf_path):
        try:
            from core.anime4k_service import SCALEFORCE_HLSL, ensure_scaleforce_shader
            ensure_scaleforce_shader()
            if not os.path.exists(sf_path):
                with open(sf_path, "w", encoding="utf-8") as f:
                    f.write(SCALEFORCE_HLSL)
        except Exception as e:
            print(f"[ERROR] Failed provisioning ScaleForce.hlsl: {e}")
            ok_all = False

    # 2. Fetch CuNNy v1 shaders from Magpie v0.12.1 if missing from Magpie v0.13.0 zip.
    try:
        from core.anime4k_service import REQUIRED_CUNNY_V1_SHADERS
    except Exception:
        REQUIRED_CUNNY_V1_SHADERS = (
            "CuNNy-4x8C-NVL.hlsl",
            "CuNNy-4x16C-NVL.hlsl",
            "CuNNy-8x8C-NVL.hlsl",
            "CuNNy-8x16C-NVL.hlsl",
            "CuNNy-16x16C-NVL.hlsl",
            "CuNNy-4x8C-NVL-DN.hlsl",
            "CuNNy-4x16C-NVL-DN.hlsl",
            "CuNNy-8x8C-NVL-DN.hlsl",
            "CuNNy-8x16C-NVL-DN.hlsl",
            "CuNNy-16x16C-NVL-DN.hlsl",
        )

    cunny_dir = os.path.join(effects_dir, "CuNNy")
    os.makedirs(cunny_dir, exist_ok=True)
    for shader_name in REQUIRED_CUNNY_V1_SHADERS:
        dest = os.path.join(cunny_dir, shader_name)
        if not os.path.exists(dest):
            url = f"{MAGPIE_V12_CUNNY_BASE_URL}/{shader_name}"
            if not download_file_with_progress(url, dest, f"CuNNy/{shader_name}"):
                ok_all = False

    # 3. Verify critical Magpie v0.13.0 bundled shaders (repair partial/older installs).
    for rel_path in ("CuNNy2/CuNNy-8x32-NVL.hlsl", "FSRCNNX/FSRCNNX_LineArt.hlsl"):
        dest = os.path.join(effects_dir, *rel_path.split("/"))
        if not os.path.exists(dest):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            url = f"{MAGPIE_V13_EFFECTS_BASE_URL}/{rel_path}"
            if not download_file_with_progress(url, dest, rel_path):
                ok_all = False

    return ok_all and os.path.exists(sf_path)


def check_and_download_magpie():
    """Verifies Magpie upscaler and extra shaders; downloads official release if missing."""
    magpie_dir = os.path.join(TOOLS_DIR, "magpie")
    magpie_exe = os.path.join(magpie_dir, "Magpie.exe")
    if os.path.exists(magpie_exe):
        print("[BOOTSTRAP] Magpie verified in tools/magpie/")
        return ensure_magpie_extra_shaders()

    print("[BOOTSTRAP] Magpie not found. Downloading official Magpie v0.13.0 release...")
    os.makedirs(magpie_dir, exist_ok=True)
    temp_zip = os.path.join(TOOLS_DIR, "magpie_temp.zip")

    if download_file_with_progress(MAGPIE_RELEASE_URL, temp_zip, "Magpie v0.13.0"):
        print("[BOOTSTRAP] Extracting Magpie...")
        try:
            with zipfile.ZipFile(temp_zip, "r") as z:
                z.extractall(magpie_dir)
            if os.path.exists(temp_zip):
                os.remove(temp_zip)
            if os.path.exists(magpie_exe):
                print("[BOOTSTRAP] Magpie verified successfully.")
                return ensure_magpie_extra_shaders()
            print(f"[ERROR] Magpie.exe missing after extraction at {magpie_exe}")
            return False
        except Exception as e:
            print(f"[ERROR] Failed extracting Magpie: {e}")
            return False
    print("[ERROR] Failed downloading Magpie archive.")
    return False


def run_bootstrap():
    """Runs full preflight check for models and tools."""
    ensure_directories()
    ok_models = check_and_download_models()
    ok_luna = check_and_download_lunahook()
    ok_magpie = check_and_download_magpie()
    return ok_models and ok_luna and ok_magpie


if __name__ == "__main__":
    print("=" * 65)
    print("     BabilGemV5Lite Preflight Setup & Asset Verifier       ")
    print("=" * 65)
    success = run_bootstrap()
    if success:
        print("[BOOTSTRAP] System environment and assets are ready.")
        sys.exit(0)
    else:
        print("[ERROR] Preflight verification failed! One or more required assets could not be downloaded.")
        sys.exit(1)
