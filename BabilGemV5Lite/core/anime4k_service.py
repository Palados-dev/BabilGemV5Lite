import os
import sys
import time
import json
import ctypes
from ctypes import wintypes
import subprocess
import psutil

import state
import config
from core.logger import log_sys
from core.pyanime4k_service import (
    upscale_image,
    get_window_list,
    get_processor
)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Virtual key codes
VK_MENU = 0x12       # Alt
VK_SHIFT = 0x10      # Shift
VK_CONTROL = 0x11    # Ctrl
VK_LWIN = 0x5B       # Win
VK_A = 0x41          # A
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

# CuNNy v1 HLSL shaders archived in Magpie v0.12.1 (omitted from v0.13.0 zip).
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

UPSCALE_FAMILIES = ("anime4k", "cunny2", "cunny", "fsrcnnx", "scaleforce")
UPSCALE_PROFILES = ("best", "good", "medium", "low", "manual")
UPSCALE_ENGINE_MODES = ("auto", "cunny2", "cunny", "anime4k", "fsrcnnx", "scaleforce")

GLOBAL_UPSCALE_PRESETS = {
    "best": {"model": "cunny2-8x32", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "good": {"model": "cunny2-4x24", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "medium": {"model": "cunny2-4x12", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "low": {"model": "fsrcnnx-lineart", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
}

FAMILY_UPSCALE_PRESETS = {
    "cunny2": {
        "best": {"model": "cunny2-8x32", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "good": {"model": "cunny2-4x32", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "medium": {"model": "cunny2-4x16", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        # Uses Bicubic Catmull-Rom instead of Jinc2 so the Low tier stays lighter than Medium without ringing.
        "low": {"model": "cunny2-fast", "resampler": "bicubic", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    },
    "cunny": {
        "best": {"model": "cunny-16x16", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "good": {"model": "cunny-8x16", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "medium": {"model": "cunny-8x8", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "low": {"model": "cunny-4x8", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    },
    "anime4k": {
        "best": {"model": "anime4k-ul", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "good": {"model": "anime4k-vl", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "medium": {"model": "anime4k-l", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "low": {"model": "anime4k-s", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    },
    "fsrcnnx": {
        "best": {"model": "fsrcnnx-lineart", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "good": {"model": "fsrcnnx-lineart", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "medium": {"model": "fsrcnnx", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
        "low": {"model": "fsrcnnx", "resampler": "bicubic", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    },
    "scaleforce": {
        "best": {"model": "scaleforce-cas", "resampler": "lanczos", "cas_enabled": True, "cas_sharpness": 0.35, "use_2x_scaleforce": True},
        "good": {"model": "scaleforce", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": True},
        "medium": {"model": "scaleforce", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": True},
        # Single-pass ScaleForce directly targets display bounds instead of redundant 2x + Bilinear passes.
        "low": {"model": "scaleforce", "resampler": "bilinear", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    },
}

CUNNY_DENOISE_PRESETS = {
    "best": {"model": "cunny-16x16-dn", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "good": {"model": "cunny-8x16-dn", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "medium": {"model": "cunny-8x8-dn", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "low": {"model": "cunny-4x8-dn", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
}

ANIME4K_480P_PRESETS = {
    "best": {"model": "anime4k-gan-l", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "good": {"model": "anime4k-gan-m", "resampler": "lanczos", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    "medium": {"model": "anime4k-gan-s", "resampler": "jinc", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
    # Pairs GAN x2 Small with lighter Bicubic Catmull-Rom so Low tier stays faster than Medium.
    "low": {"model": "anime4k-gan-s", "resampler": "bicubic", "cas_enabled": False, "cas_sharpness": 0.35, "use_2x_scaleforce": False},
}

UPSCALE_MODEL_CATALOG = [
    # Anime4K family
    {
        "key": "anime4k-s",
        "family": "anime4k",
        "magpie_name": "Anime4K (Small)",
        "locale_key": "anime4k_model_s",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_S"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "anime4k-soft",
        "family": "anime4k",
        "magpie_name": "Anime4K (Soft Restore)",
        "locale_key": "anime4k_model_soft",
        "effects": [
            {"name": "Anime4K\\Anime4K_Restore_Soft_L"},
            {"name": "Anime4K\\Anime4K_Upscale_L"},
        ],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "anime4k-l",
        "family": "anime4k",
        "magpie_name": "Anime4K (Large)",
        "locale_key": "anime4k_model_l",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_L"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "anime4k-vl",
        "family": "anime4k",
        "magpie_name": "Anime4K (Very Large)",
        "locale_key": "anime4k_model_vl",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_VL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "anime4k-ul",
        "family": "anime4k",
        "magpie_name": "Anime4K (Ultra)",
        "locale_key": "anime4k_model_ul",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_UL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "anime4k-gan-s",
        "family": "anime4k",
        "magpie_name": "Anime4K (GAN x2 S)",
        "locale_key": "anime4k_model_gan_s",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_GAN_x2_S"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "anime4k-gan-m",
        "family": "anime4k",
        "magpie_name": "Anime4K (GAN x2 M)",
        "locale_key": "anime4k_model_gan_m",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_GAN_x2_M"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "anime4k-gan-l",
        "family": "anime4k",
        "magpie_name": "Anime4K (GAN x3 L)",
        "locale_key": "anime4k_model_gan_l",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_GAN_x3_L"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "ultra",
    },
    {
        "key": "anime4k-denoise-l",
        "family": "anime4k",
        "magpie_name": "Anime4K (Denoise L)",
        "locale_key": "anime4k_model_denoise_l",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_Denoise_L"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "anime4k-denoise-vl",
        "family": "anime4k",
        "magpie_name": "Anime4K (Denoise VL)",
        "locale_key": "anime4k_model_denoise_vl",
        "effects": [{"name": "Anime4K\\Anime4K_Upscale_Denoise_VL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    # CuNNy2 family
    {
        "key": "cunny2-veryfast",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (VeryFast NVL)",
        "locale_key": "upscale_model_cunny2_veryfast",
        "effects": [{"name": "CuNNy2\\CuNNy-veryfast-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "cunny2-faster",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (Faster NVL)",
        "locale_key": "upscale_model_cunny2_faster",
        "effects": [{"name": "CuNNy2\\CuNNy-faster-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "cunny2-fast",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (Fast NVL)",
        "locale_key": "upscale_model_cunny2_fast",
        "effects": [{"name": "CuNNy2\\CuNNy-fast-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "cunny2-3x12",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (3x12 NVL)",
        "locale_key": "upscale_model_cunny2_3x12",
        "effects": [{"name": "CuNNy2\\CuNNy-3x12-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny2-4x12",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (4x12 NVL)",
        "locale_key": "upscale_model_cunny2_4x12",
        "effects": [{"name": "CuNNy2\\CuNNy-4x12-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny2-4x16",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (4x16 NVL)",
        "locale_key": "upscale_model_cunny2_4x16",
        "effects": [{"name": "CuNNy2\\CuNNy-4x16-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny2-4x24",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (4x24 NVL)",
        "locale_key": "upscale_model_cunny2_4x24",
        "effects": [{"name": "CuNNy2\\CuNNy-4x24-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "cunny2-4x32",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (4x32 NVL)",
        "locale_key": "upscale_model_cunny2_4x32",
        "effects": [{"name": "CuNNy2\\CuNNy-4x32-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "ultra",
    },
    {
        "key": "cunny2-8x32",
        "family": "cunny2",
        "magpie_name": "CuNNy2 (8x32 NVL)",
        "locale_key": "upscale_model_cunny2_8x32",
        "effects": [{"name": "CuNNy2\\CuNNy-8x32-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "ultra",
    },
    # CuNNy (v1) family
    {
        "key": "cunny-4x8",
        "family": "cunny",
        "magpie_name": "CuNNy (4x8C NVL)",
        "locale_key": "upscale_model_cunny_4x8",
        "effects": [{"name": "CuNNy\\CuNNy-4x8C-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "cunny-4x16",
        "family": "cunny",
        "magpie_name": "CuNNy (4x16C NVL)",
        "locale_key": "upscale_model_cunny_4x16",
        "effects": [{"name": "CuNNy\\CuNNy-4x16C-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny-8x8",
        "family": "cunny",
        "magpie_name": "CuNNy (8x8C NVL)",
        "locale_key": "upscale_model_cunny_8x8",
        "effects": [{"name": "CuNNy\\CuNNy-8x8C-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny-8x16",
        "family": "cunny",
        "magpie_name": "CuNNy (8x16C NVL)",
        "locale_key": "upscale_model_cunny_8x16",
        "effects": [{"name": "CuNNy\\CuNNy-8x16C-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "cunny-16x16",
        "family": "cunny",
        "magpie_name": "CuNNy (16x16C NVL)",
        "locale_key": "upscale_model_cunny_16x16",
        "effects": [{"name": "CuNNy\\CuNNy-16x16C-NVL"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "ultra",
    },
    {
        "key": "cunny-4x8-dn",
        "family": "cunny",
        "magpie_name": "CuNNy (4x8C NVL-DN)",
        "locale_key": "upscale_model_cunny_4x8_dn",
        "effects": [{"name": "CuNNy\\CuNNy-4x8C-NVL-DN"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "cunny-4x16-dn",
        "family": "cunny",
        "magpie_name": "CuNNy (4x16C NVL-DN)",
        "locale_key": "upscale_model_cunny_4x16_dn",
        "effects": [{"name": "CuNNy\\CuNNy-4x16C-NVL-DN"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny-8x8-dn",
        "family": "cunny",
        "magpie_name": "CuNNy (8x8C NVL-DN)",
        "locale_key": "upscale_model_cunny_8x8_dn",
        "effects": [{"name": "CuNNy\\CuNNy-8x8C-NVL-DN"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "cunny-8x16-dn",
        "family": "cunny",
        "magpie_name": "CuNNy (8x16C NVL-DN)",
        "locale_key": "upscale_model_cunny_8x16_dn",
        "effects": [{"name": "CuNNy\\CuNNy-8x16C-NVL-DN"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "high",
    },
    {
        "key": "cunny-16x16-dn",
        "family": "cunny",
        "magpie_name": "CuNNy (16x16C NVL-DN)",
        "locale_key": "upscale_model_cunny_16x16_dn",
        "effects": [{"name": "CuNNy\\CuNNy-16x16C-NVL-DN"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "ultra",
    },
    # FSRCNNX family
    {
        "key": "fsrcnnx",
        "family": "fsrcnnx",
        "magpie_name": "FSRCNNX",
        "locale_key": "upscale_model_fsrcnnx",
        "effects": [{"name": "FSRCNNX\\FSRCNNX"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    {
        "key": "fsrcnnx-lineart",
        "family": "fsrcnnx",
        "magpie_name": "FSRCNNX (LineArt)",
        "locale_key": "upscale_model_fsrcnnx_lineart",
        "effects": [{"name": "FSRCNNX\\FSRCNNX_LineArt"}],
        "direct_scale": False,
        "force_cas": False,
        "gpu_tier": "medium",
    },
    # ScaleForce family
    {
        "key": "scaleforce",
        "family": "scaleforce",
        "magpie_name": "ScaleForce",
        "locale_key": "upscale_model_scaleforce",
        "effects": [{"name": "ScaleForce"}],
        "direct_scale": True,
        "force_cas": False,
        "gpu_tier": "low",
    },
    {
        "key": "scaleforce-cas",
        "family": "scaleforce",
        "magpie_name": "ScaleForce (CAS)",
        "locale_key": "upscale_model_scaleforce_cas",
        "effects": [{"name": "ScaleForce"}],
        "direct_scale": True,
        "force_cas": True,
        "gpu_tier": "low",
    },
]

_CATALOG_BY_KEY = {entry["key"]: entry for entry in UPSCALE_MODEL_CATALOG}
_CATALOG_BY_MAGPIE_NAME = {entry["magpie_name"]: entry for entry in UPSCALE_MODEL_CATALOG}

_LEGACY_KEY_ALIASES = {
    "lossless-large": "anime4k-l",
    "acnet-gan": "anime4k-l",
    "acnet-hdn0": "anime4k-l",
    "acnet-hdn1": "anime4k-vl",
    "acnet-hdn2": "anime4k-ul",
    "acnet-hdn3": "anime4k-ul",
    "arnet-hdn": "anime4k-soft",
    "Anime4K (S)": "anime4k-s",
    "Anime4K (M)": "anime4k-l",
    "Anime4K (L)": "anime4k-l",
    "Anime4K (VL)": "anime4k-vl",
    "Anime4K (UL)": "anime4k-ul",
}

_DEFAULT_FAMILY_MODEL = {
    "anime4k": "anime4k-l",
    "cunny2": "cunny2-4x24",
    "cunny": "cunny-8x16",
    "fsrcnnx": "fsrcnnx-lineart",
    "scaleforce": "scaleforce",
}

# Preserve ANIME4K_BASE_EFFECTS and DIRECT_SCALE_EFFECTS for callers/tests inspecting module dicts.
ANIME4K_BASE_EFFECTS = {
    entry["magpie_name"]: [dict(e) for e in entry["effects"]]
    for entry in UPSCALE_MODEL_CATALOG
    if not entry["direct_scale"]
}
ANIME4K_BASE_EFFECTS.update({
    "Anime4K (L)": [{"name": "Anime4K\\Anime4K_Upscale_L"}],
    "Anime4K (VL)": [{"name": "Anime4K\\Anime4K_Upscale_VL"}],
    "Anime4K (UL)": [{"name": "Anime4K\\Anime4K_Upscale_UL"}],
    "Anime4K (S)": [{"name": "Anime4K\\Anime4K_Upscale_S"}],
    "Anime4K (M)": [{"name": "Anime4K\\Anime4K_Upscale_L"}],
})

DIRECT_SCALE_EFFECTS = {
    entry["magpie_name"]: [dict(e) for e in entry["effects"]]
    for entry in UPSCALE_MODEL_CATALOG
    if entry["direct_scale"]
}

SCALEFORCE_HLSL = """// ScaleForce upscaling shader
// Ported from BreadFish64/ScaleFish (MIT License) to MagpieFX v4

//!MAGPIE EFFECT
//!VERSION 4

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
Texture2D OUTPUT;

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!PASS 1
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

float ColorDist1(float3 a, float3 b) {
\t// ITU-R BT.2020 YCbCr conversion
\tconst float3 K = float3(0.2627, 0.6780, 0.0593);
\tconst float scaleB = 0.5 / (1.0 - K.b);
\tconst float scaleR = 0.5 / (1.0 - K.r);

\tfloat3 diff = a - b;
\tfloat Y = dot(diff, K);
\tfloat Cb = scaleB * (diff.b - Y);
\tfloat Cr = scaleR * (diff.r - Y);
\treturn length(float3(Y, Cb, Cr));
}

float4 ColorDist(float3 ref, float3 A, float3 B, float3 C, float3 D) {
\treturn float4(
\t\tColorDist1(ref, A),
\t\tColorDist1(ref, B),
\t\tColorDist1(ref, C),
\t\tColorDist1(ref, D)
\t);
}

float4 Pass1(float2 pos) {
\tfloat3 bl = INPUT.SampleLevel(sam, pos, 0, int2(-1, -1)).rgb;
\tfloat3 bc = INPUT.SampleLevel(sam, pos, 0, int2(0, -1)).rgb;
\tfloat3 br = INPUT.SampleLevel(sam, pos, 0, int2(1, -1)).rgb;
\tfloat3 cl = INPUT.SampleLevel(sam, pos, 0, int2(-1, 0)).rgb;
\tfloat3 cc = INPUT.SampleLevel(sam, pos, 0).rgb;
\tfloat3 cr = INPUT.SampleLevel(sam, pos, 0, int2(1, 0)).rgb;
\tfloat3 tl = INPUT.SampleLevel(sam, pos, 0, int2(-1, 1)).rgb;
\tfloat3 tc = INPUT.SampleLevel(sam, pos, 0, int2(0, 1)).rgb;
\tfloat3 tr = INPUT.SampleLevel(sam, pos, 0, int2(1, 1)).rgb;

\tfloat4 offset_tl = ColorDist(cc, tl, tc, tr, cr);
\tfloat4 offset_br = ColorDist(cc, br, bc, bl, cl);

\tfloat total_dist = dot(offset_tl + offset_br, float4(1.0, 1.0, 1.0, 1.0));
\tif (total_dist <= 1e-6) {
\t\treturn float4(cc, 1.0);
\t}

\tfloat4 tmp = offset_tl - offset_br;
\tfloat2 total_offset = tmp.wy + (tmp.zz + float2(-tmp.x, tmp.x));
\tfloat clamp_val = length(total_offset) / total_dist;
\tfloat2 final_offset = clamp(total_offset, -clamp_val, clamp_val) * GetInputPt();

\treturn float4(INPUT.SampleLevel(sam, pos - final_offset, 0).rgb, 1.0);
}
"""

MODEL_TO_MAGPIE_MODE_NAME = {
    entry["key"]: entry["magpie_name"] for entry in UPSCALE_MODEL_CATALOG
}
MODEL_TO_MAGPIE_MODE_NAME.update({
    entry["magpie_name"]: entry["magpie_name"] for entry in UPSCALE_MODEL_CATALOG
})
MODEL_TO_MAGPIE_MODE_NAME.update({
    alias: _CATALOG_BY_KEY[target]["magpie_name"]
    for alias, target in _LEGACY_KEY_ALIASES.items()
    if target in _CATALOG_BY_KEY
})


def get_upscale_families():
    """Returns ordered tuple of supported upscale engine families."""
    return UPSCALE_FAMILIES


def get_upscale_profiles():
    """Returns ordered tuple of quality profile preset keys."""
    return UPSCALE_PROFILES


def get_upscale_engine_modes(include_auto=True):
    """Returns ordered tuple of engine choices, optionally prefixed with auto mode."""
    return UPSCALE_ENGINE_MODES if include_auto else UPSCALE_FAMILIES


def resolve_upscale_preset(profile, engine_mode="auto", cunny_denoise=False, anime4k_480p=False):
    """Resolves a quality profile and engine selection into shader parameters, or None in manual mode."""
    prof = str(profile or "good").strip().lower()
    if prof == "manual":
        return None
    if prof not in GLOBAL_UPSCALE_PRESETS:
        prof = "good"

    eng = str(engine_mode or "auto").strip().lower()
    if eng not in UPSCALE_ENGINE_MODES:
        eng = "auto"

    if eng == "auto":
        return dict(GLOBAL_UPSCALE_PRESETS[prof])
    if eng == "cunny" and cunny_denoise:
        return dict(CUNNY_DENOISE_PRESETS[prof])
    if eng == "anime4k" and anime4k_480p:
        return dict(ANIME4K_480P_PRESETS[prof])
    return dict(FAMILY_UPSCALE_PRESETS[eng][prof])


def normalize_model_key(model_name):
    """Normalizes legacy or Magpie-name model identifiers to canonical catalog keys."""
    if not model_name:
        return "anime4k-l"
    if model_name in _CATALOG_BY_KEY:
        return model_name
    if model_name in _LEGACY_KEY_ALIASES:
        return _LEGACY_KEY_ALIASES[model_name]
    if model_name in _CATALOG_BY_MAGPIE_NAME:
        return _CATALOG_BY_MAGPIE_NAME[model_name]["key"]
    return "anime4k-l"


def get_model_entry(model_key):
    """Returns the catalog metadata dict for model_key, defaulting to anime4k-l."""
    canonical = normalize_model_key(model_key)
    return _CATALOG_BY_KEY.get(canonical, _CATALOG_BY_KEY["anime4k-l"])


def get_models_for_family(family):
    """Returns ordered list of catalog model entries belonging to family."""
    return [entry for entry in UPSCALE_MODEL_CATALOG if entry["family"] == family]


def get_family_for_model(model_key):
    """Returns the engine family name associated with model_key."""
    return get_model_entry(model_key)["family"]


def get_default_model_for_family(family):
    """Returns the recommended default model key for an engine family."""
    if family in _DEFAULT_FAMILY_MODEL:
        return _DEFAULT_FAMILY_MODEL[family]
    models = get_models_for_family(family)
    return models[0]["key"] if models else "anime4k-l"


def build_resampler_effect(resampler, scale_type):
    """Builds the Magpie v4 final resampling effect dict for the given filter and scalingType."""
    key = str(resampler or "bicubic").strip().lower()
    if key == "lanczos":
        return {
            "name": "Lanczos",
            "scalingType": scale_type,
            "parameters": {"ARStrength": 0.5},
        }
    if key == "jinc":
        return {
            "name": "Jinc",
            "scalingType": scale_type,
            "parameters": {"windowSinc": 0.5, "sinc": 0.825, "ARStrength": 0.5},
        }
    if key == "bilinear":
        return {
            "name": "Bilinear",
            "scalingType": scale_type,
        }
    return {
        "name": "Bicubic",
        "scalingType": scale_type,
        "parameters": {"paramB": 0.0, "paramC": 0.5},
    }


def get_model_pipeline_summary(
    model_key,
    resampler="bicubic",
    cas_enabled=True,
    cas_sharpness=0.35,
    scaleforce_2x=False,
):
    """Formats a concise shader chain summary string for the given model and post-processing."""
    entry = get_model_entry(model_key)
    sharp_pct = int(round(max(0.0, min(1.0, float(cas_sharpness))) * 100))
    res_labels = {
        "bicubic": "Bicubic",
        "lanczos": "Lanczos",
        "jinc": "Jinc",
        "bilinear": "Bilinear",
    }
    res_label = res_labels.get(str(resampler or "bicubic").strip().lower(), "Bicubic")

    if entry["direct_scale"]:
        if scaleforce_2x:
            parts = ["ScaleForce (2x)", res_label]
            if entry["force_cas"] or cas_enabled:
                parts.append(f"CAS ({sharp_pct}%)")
            return " → ".join(parts)
        if entry["force_cas"]:
            return f"ScaleForce → CAS ({sharp_pct}%)"
        return "ScaleForce"

    base_names = " + ".join(e["name"].split("\\")[-1] for e in entry["effects"])
    parts = [base_names, res_label]
    if cas_enabled:
        parts.append(f"CAS ({sharp_pct}%)")
    return " → ".join(parts)

# Shortcut code in Magpie: 'A' (65) + Win (256) + Alt (1024) = 1345 (Win + Alt + A)
MAGPIE_SCALE_SHORTCUT_CODE = 1345

_active_config_sig = None
_magpie_proc = None

def get_best_device():
    """
    Returns GPU acceleration engine for the UI badge.
    Magpie uses Direct3D 11 HLSL shaders (DirectX / DirectML GPU).
    """
    return "directx"

def get_magpie_dir():
    base_dir = config.get_writable_dir()
    cand = os.path.join(base_dir, "tools", "magpie")
    if os.path.exists(cand):
        return cand
    fallback = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "magpie")
    return fallback if os.path.exists(fallback) else cand

def get_magpie_exe():
    return os.path.join(get_magpie_dir(), "Magpie.exe")

def get_magpie_config_path():
    return os.path.expandvars(r"%LOCALAPPDATA%\Magpie\config\v4\config.json")

def is_magpie_running():
    if _magpie_proc is not None and _magpie_proc.poll() is None:
        return True
    for proc in psutil.process_iter(['name']):
        try:
            name = (proc.info.get('name') or '').lower()
            if 'magpie' in name:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False

def stop_magpie():
    """Stops Magpie background process, using a fast Win32 check to skip scanning when not running."""
    global _magpie_proc
    stopped = False
    proc_ref = _magpie_proc
    _magpie_proc = None
    if proc_ref is not None and proc_ref.poll() is None:
        try:
            proc_ref.kill()
            stopped = True
        except Exception:
            pass

    has_magpie_window = False
    try:
        has_magpie_window = bool(
            user32.FindWindowW("Magpie_Main", None)
            or get_magpie_hotkey_hwnd()
            or is_magpie_scaling()
        )
    except Exception:
        has_magpie_window = True

    if not stopped and not has_magpie_window:
        return

    for proc in psutil.process_iter(['name']):
        try:
            name = (proc.info.get('name') or '').lower()
            if 'magpie' in name:
                proc.kill()
                stopped = True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        except Exception:
            pass
    if stopped:
        log_sys("[INFO] [Magpie] Scaling engine stopped.")

def hide_magpie_window():
    """Hides any visible Magpie window so it operates completely headless."""
    try:
        hwnd = user32.FindWindowW("Magpie_Main", None)
        if hwnd and user32.IsWindow(hwnd):
            user32.ShowWindow(hwnd, 0)  # 0 = SW_HIDE
            return True
    except Exception:
        pass
    return False

def get_magpie_hotkey_hwnd():
    """Finds the message-only hotkey window registered by Magpie."""
    try:
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowExW.restype = wintypes.HWND
        return user32.FindWindowExW(wintypes.HWND(-3), None, "Magpie_Hotkey", None)
    except Exception:
        return None

def is_magpie_scaling():
    """Returns True if Magpie is currently upscaling a window in fullscreen."""
    try:
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        hwnd = user32.FindWindowW("Window_Magpie_967EB565-6F73-4E94-AE53-00CC42592A22", None)
        return bool(hwnd and user32.IsWindow(hwnd))
    except Exception:
        return False

def ensure_magpie_running(restart_if_needed=False):
    """Ensures Magpie is active in background in 100% headless mode."""
    if is_magpie_running():
        if not restart_if_needed:
            hide_magpie_window()
            return True
        stop_magpie()
        time.sleep(0.3)

    exe = get_magpie_exe()
    if not os.path.exists(exe):
        try:
            from core.bootstrap import check_and_download_magpie
            log_sys("[INFO] [Magpie] Magpie binary not found. Downloading...")
            check_and_download_magpie()
        except Exception as e:
            log_sys(f"[WARN] [Magpie] Auto-download failed: {e}")
    if not os.path.exists(exe):
        log_sys(f"[ERROR] [Magpie] Magpie.exe not found at: {exe}")
        return False

    try:
        # Start completely hidden without showing on taskbar or screen
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE

        flags = 0
        if hasattr(subprocess, 'CREATE_NO_WINDOW'):
            flags |= subprocess.CREATE_NO_WINDOW

        p = subprocess.Popen(
            [exe, "-t"],
            cwd=get_magpie_dir(),
            startupinfo=si,
            creationflags=flags
        )
        global _magpie_proc
        _magpie_proc = p
        # Wait up to 3.5s for Magpie to compile shaders & register hotkey window
        for _ in range(35):
            time.sleep(0.1)
            if get_magpie_hotkey_hwnd():
                break

        hide_magpie_window()
        log_sys(f"[INFO] [Magpie] Started Magpie DirectX scaling engine (PID: {p.pid}, Headless)")
        return True
    except Exception as e:
        log_sys(f"[ERROR] [Magpie] Failed to start Magpie: {e}")
        return False

def ensure_scaleforce_shader():
    """Ensures ScaleForce.hlsl exists inside Magpie's effects directory."""
    shader_path = os.path.join(get_magpie_dir(), "effects", "ScaleForce.hlsl")
    if os.path.exists(shader_path):
        return True
    try:
        os.makedirs(os.path.dirname(shader_path), exist_ok=True)
        with open(shader_path, "w", encoding="utf-8") as f:
            f.write(SCALEFORCE_HLSL)
        return True
    except Exception as e:
        log_sys(f"[WARN] [Magpie] Failed to write ScaleForce shader: {e}")
        return False


def configure_magpie(
    model_name=None,
    fill_screen=None,
    fps_limit=None,
    resampler=None,
    cas_enabled=None,
    cas_sharpness=None,
    scaleforce_2x=None,
):
    """
    Configures Magpie v4 config.json with Anime4K, CuNNy2, CuNNy, FSRCNNX, and ScaleForce shaders,
    DirectX / DirectML GPU pipeline, Win+Alt+A hotkey, 0-second instant scaling,
    configurable final resampler and CAS sharpening, FPS limiter, and Fill/Fit scaling mode.
    """
    global _active_config_sig

    ensure_scaleforce_shader()

    cfg_path = get_magpie_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)

    cfg = {}
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    # 1. Shortcuts: Win + Alt + A (1345)
    cfg.setdefault("shortcuts", {})
    cfg["shortcuts"]["scale"] = MAGPIE_SCALE_SHORTCUT_CODE
    cfg["shortcuts"]["windowedModeScale"] = 3153

    # 2. Instant scaling (no countdown), off-screen headless window position
    cfg["countdownSeconds"] = 0
    cfg["showNotifyIcon"] = False
    cfg["simulateExclusiveFullscreen"] = False
    cfg["allowScalingMaximized"] = True
    cfg["windowPos"] = {
        "centerX": -5000.0,
        "centerY": -5000.0,
        "width": 980.0,
        "height": 690.0,
        "maximized": False
    }

    # 3. Determine target mode name, fill setting, FPS limit, resampler & CAS
    if model_name is None and resampler is None and cas_enabled is None and scaleforce_2x is None:
        preset = resolve_upscale_preset(
            getattr(state, "upscale_profile", "good"),
            getattr(state, "upscale_engine_mode", "auto"),
            cunny_denoise=getattr(state, "upscale_cunny_denoise", False),
            anime4k_480p=getattr(state, "upscale_anime4k_480p", False),
        )
        if preset is not None:
            model_name = preset["model"]
            resampler = preset["resampler"]
            cas_enabled = preset["cas_enabled"]
            scaleforce_2x = preset["use_2x_scaleforce"]
            if cas_sharpness is None:
                cas_sharpness = preset["cas_sharpness"]

    chosen_model = model_name or getattr(state, "anime4k_model", "anime4k-l")
    target_mode_name = MODEL_TO_MAGPIE_MODE_NAME.get(chosen_model, "Anime4K (Large)")
    if fill_screen is None:
        fill_screen = getattr(state, "anime4k_fill_screen", True)
    if fps_limit is None:
        fps_limit = getattr(state, "anime4k_fps_limit", 0)
    if resampler is None:
        resampler = getattr(state, "upscale_resampler", "bicubic")
    if cas_enabled is None:
        cas_enabled = getattr(state, "upscale_cas_enabled", True)
    if cas_sharpness is None:
        cas_sharpness = getattr(state, "upscale_cas_sharpness", 0.35)
    if scaleforce_2x is None:
        scaleforce_2x = getattr(state, "upscale_scaleforce_2x", False)

    try:
        chosen_fps = int(fps_limit)
    except Exception:
        chosen_fps = 0

    chosen_resampler = str(resampler or "bicubic").strip().lower()
    if chosen_resampler not in ("bicubic", "lanczos", "jinc", "bilinear"):
        chosen_resampler = "bicubic"
    chosen_cas_enabled = bool(cas_enabled)
    chosen_sf_2x = bool(scaleforce_2x)
    try:
        chosen_cas_sharpness = max(0.0, min(1.0, float(cas_sharpness)))
    except Exception:
        chosen_cas_sharpness = 0.35
    sharp_rounded = round(chosen_cas_sharpness, 2)

    sig = (
        target_mode_name,
        fill_screen,
        chosen_fps,
        chosen_resampler,
        chosen_cas_enabled,
        sharp_rounded,
        chosen_sf_2x,
    )

    # 4. Configure scalingModes list in config
    if "scalingModes" not in cfg or not isinstance(cfg["scalingModes"], list):
        cfg["scalingModes"] = []

    # Map existing mode names to their index
    modes_by_name = {m.get("name"): m for m in cfg["scalingModes"] if isinstance(m, dict)}

    # scalingType 3 = Fill (stretch to fill monitor with zero black bars)
    # scalingType 1 = Fit (keep aspect ratio)
    scale_type = 3 if fill_screen else 1
    resampler_effect = build_resampler_effect(chosen_resampler, scale_type)

    def _upsert_mode(mode_name, chain):
        if mode_name in modes_by_name:
            modes_by_name[mode_name]["effects"] = chain
        else:
            new_mode = {"name": mode_name, "effects": chain}
            cfg["scalingModes"].append(new_mode)
            modes_by_name[mode_name] = new_mode

    for mode_name, base_chain in ANIME4K_BASE_EFFECTS.items():
        chain = [dict(e) for e in base_chain]
        chain.append(dict(resampler_effect))
        if chosen_cas_enabled:
            chain.append({
                "name": "CAS\\CAS",
                "parameters": {"sharpness": sharp_rounded},
            })
        _upsert_mode(mode_name, chain)

    # Spatial shaders run directly at output size unless 2x ScaleForce + final resampler is requested.
    for entry in UPSCALE_MODEL_CATALOG:
        if not entry["direct_scale"]:
            continue
        if chosen_sf_2x:
            chain = [
                {"name": e["name"], "scalingType": 0, "scale": {"x": 2.0, "y": 2.0}}
                for e in entry["effects"]
            ]
            chain.append(dict(resampler_effect))
        else:
            chain = [{"name": e["name"], "scalingType": scale_type} for e in entry["effects"]]
        if entry["force_cas"]:
            chain.append({
                "name": "CAS\\CAS",
                "parameters": {"sharpness": sharp_rounded},
            })
        _upsert_mode(entry["magpie_name"], chain)

    # Find the target mode index dynamically
    target_mode_idx = 0
    for idx, m in enumerate(cfg["scalingModes"]):
        if m.get("name") == target_mode_name:
            target_mode_idx = idx
            break

    # 5. Profile settings (DirectX GPU, low latency, native cursor speed, FPS limit)
    if "profiles" not in cfg or not cfg["profiles"]:
        cfg["profiles"] = [{}]

    for profile in cfg["profiles"]:
        profile["scalingMode"] = target_mode_idx
        profile["captureMethod"] = 0        # 0 = WinRT Graphics Capture (Direct3D 11 GPU)
        profile["adjustCursorSpeed"] = True # Adjust cursor speed to match scaled resolution.
        profile["cursorScaling"] = 2        # Auto-scale cursor to match resolution
        profile["disableDirectFlip"] = True
        profile["captureTitleBar"] = False  # Borderless clean view
        profile["3DGameMode"] = False
        profile["croppingEnabled"] = False

        # Frame Rate Limiter (Throttle render loop to save GPU power)
        if chosen_fps > 0:
            profile["frameRateLimiterEnabled"] = True
            profile["maxFrameRate"] = float(chosen_fps)
        else:
            profile["frameRateLimiterEnabled"] = False
            profile["maxFrameRate"] = 60.0

    try:
        with open(cfg_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=4)
        
        needs_restart = (_active_config_sig is None or _active_config_sig != sig)
        _active_config_sig = sig

        fill_txt = "Full Screen Stretch (No Black Bars)" if fill_screen else "Aspect Ratio Preserved"
        fps_txt = f"{chosen_fps} FPS Locked" if chosen_fps > 0 else "Unlimited FPS"
        log_sys(f"[INFO] [Magpie] Configured Upscale: {target_mode_name} (Mode #{target_mode_idx}, {fill_txt}, {fps_txt}, Win+Alt+A)")

        if needs_restart and is_magpie_running():
            ensure_magpie_running(restart_if_needed=True)

        return True
    except Exception as e:
        log_sys(f"[ERROR] [Magpie] Failed to save config: {e}")
        return False

def force_foreground_window(hwnd):
    """Robustly brings a target window to foreground without focus lock issues."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    try:
        # Unlock Windows foreground lock timeout so the target can become foreground immediately
        user32.SystemParametersInfoW(0x2001, 0, 0, 0x0002)  # SPI_SETFOREGROUNDLOCKTIMEOUT
        user32.AllowSetForegroundWindow(-1)                 # ASFW_ANY

        cur_tid = kernel32.GetCurrentThreadId()
        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd == hwnd:
            return True

        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
        target_tid = user32.GetWindowThreadProcessId(hwnd, None)

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, True)

        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)

        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if target_tid and target_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, target_tid, False)

        for _ in range(8):
            if user32.GetForegroundWindow() == hwnd:
                break
            time.sleep(0.03)

        return True
    except Exception as e:
        log_sys(f"[WARN] [Magpie] force_foreground_window failed: {e}")
        return False

_last_toggle_time = 0.0

def toggle_magpie_scale(target_hwnd=None):
    """
    Triggers Upscale fullscreen scaling on the target game window on-demand.
    - When scaling is active: Stops scaling and terminates Magpie to release all RAM (0 MB).
    - When scaling is inactive: Starts Magpie headless on-demand, focuses target window, and scales.
    Includes debouncing to prevent double-triggering.
    """
    global _last_toggle_time
    now = time.time()
    if now - _last_toggle_time < 0.7:
        return
    _last_toggle_time = now

    scaling_now = is_magpie_scaling()

    if scaling_now or (is_magpie_running() and not (target_hwnd and user32.IsWindow(target_hwnd))):
        # Exit scale (Unscale) -> Signal Magpie to stop scaling, then terminate process completely
        hwnd_hotkey = get_magpie_hotkey_hwnd()
        if hwnd_hotkey:
            user32.PostMessageW(hwnd_hotkey, 0x0312, 0, 0)
            time.sleep(0.15)
        stop_magpie()
        log_sys("[INFO] [Magpie] Upscale stopped and background engine terminated (0 MB RAM).")
        return

    # Enter scale -> Start Magpie on-demand only now
    configure_magpie()
    if not ensure_magpie_running():
        log_sys("[ERROR] [Magpie] Failed to start scaling engine on demand.")
        return

    # Bring target game window to foreground
    if target_hwnd and user32.IsWindow(target_hwnd):
        force_foreground_window(target_hwnd)
        time.sleep(0.12)

    # Primary method: Direct PostMessage to Magpie's Hotkey window
    hwnd_hotkey = get_magpie_hotkey_hwnd()
    if hwnd_hotkey:
        user32.PostMessageW(hwnd_hotkey, 0x0312, 0, 0)
    else:
        # Fallback method: Synthetic Win + Alt + A (WH_KEYBOARD_LL hook)
        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_MENU, 0x38, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_SHIFT, 0x2A, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0x1D, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)

        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_MENU, 0x38, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_A, 0x1E, 0, 0)
        time.sleep(0.06)
        user32.keybd_event(VK_A, 0x1E, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_MENU, 0x38, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
        user32.keybd_event(VK_LWIN, 0x5B, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)

    log_sys("[INFO] [Magpie] Upscale started (Scale to Fullscreen).")
