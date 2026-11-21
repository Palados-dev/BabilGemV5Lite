import re

# 16 standard UI color tokens
TOKEN_KEYS = [
    "bg",           # Main Window Background
    "sidebar",      # Sidebar Background
    "card",         # Card / Panel Background
    "card_hover",   # Card Hover Background
    "border",       # Border / Separators
    "border_light", # Highlight / Focus Border
    "input_bg",     # Inputs, ComboBoxes, TextEdits
    "accent",       # Primary Accent Color
    "accent_hover", # Accent Hover Color
    "text",         # Primary Text
    "text_dim",     # Secondary / Dim Text
    "text_muted",   # Muted / Caption Text
    "green",        # Success / Active Status
    "red",          # Danger / Error Color
    "yellow",       # Warning / Alert Color
    "cyan",         # Info / Highlight / Live Accent
]

# Preset Palettes Definitions
THEME_PRESETS = {
    "dark": {
        "default_dark": {
            "name_key": "preset_default_dark",
            "desc_key": "preset_default_dark_desc",
            "slider_grad": "stop:0 #7c5cfc, stop:1 #38bdf8",
            "slider_handle": "#38bdf8",
            "slider_handle_hover": "#7dd3fc",
            "colors": {
                "bg":           "#0f1117",
                "sidebar":      "#0a0d14",
                "card":         "#161b26",
                "card_hover":   "#1e2536",
                "border":       "#1e293b",
                "border_light": "#2d3a4f",
                "input_bg":     "#0f1420",
                "accent":       "#7c5cfc",
                "accent_hover": "#9678ff",
                "text":         "#e2e8f0",
                "text_dim":     "#94a3b8",
                "text_muted":   "#475569",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#fbbf24",
                "cyan":         "#5eead4",
            }
        },
        "oled_dark": {
            "name_key": "preset_oled_dark",
            "desc_key": "preset_oled_dark_desc",
            "slider_grad": "stop:0 #4f46e5, stop:0.5 #0284c7, stop:1 #38bdf8",
            "slider_handle": "#38bdf8",
            "slider_handle_hover": "#7dd3fc",
            "colors": {
                "bg":           "#000000",
                "sidebar":      "#080808",
                "card":         "#121212",
                "card_hover":   "#1c1c1c",
                "border":       "#242424",
                "border_light": "#3a3a3a",
                "input_bg":     "#0a0a0a",
                "accent":       "#38bdf8",
                "accent_hover": "#7dd3fc",
                "text":         "#f8fafc",
                "text_dim":     "#94a3b8",
                "text_muted":   "#64748b",
                "green":        "#22c55e",
                "red":          "#ef4444",
                "yellow":       "#eab308",
                "cyan":         "#38bdf8",
            }
        },
        "orange_dark": {
            "name_key": "preset_orange_dark",
            "desc_key": "preset_orange_dark_desc",
            "slider_grad": "stop:0 #f97316, stop:1 #fdba74",
            "slider_handle": "#fdba74",
            "slider_handle_hover": "#fed7aa",
            "colors": {
                "bg":           "#0e0d0c",
                "sidebar":      "#090807",
                "card":         "#1a1614",
                "card_hover":   "#26201c",
                "border":       "#342820",
                "border_light": "#4e3c30",
                "input_bg":     "#14110f",
                "accent":       "#f97316",
                "accent_hover": "#fb923c",
                "text":         "#fef3c7",
                "text_dim":     "#d6c7b2",
                "text_muted":   "#8a7b6c",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#facc15",
                "cyan":         "#fdba74",
            }
        },
        "emerald_dark": {
            "name_key": "preset_emerald_dark",
            "desc_key": "preset_emerald_dark_desc",
            "slider_grad": "stop:0 #0284c7, stop:0.5 #10b981, stop:1 #34d399",
            "slider_handle": "#34d399",
            "slider_handle_hover": "#6ee7b7",
            "colors": {
                "bg":           "#0a1210",
                "sidebar":      "#060b09",
                "card":         "#111d1a",
                "card_hover":   "#192925",
                "border":       "#1d332d",
                "border_light": "#28473f",
                "input_bg":     "#0c1613",
                "accent":       "#10b981",
                "accent_hover": "#34d399",
                "text":         "#ecfdf5",
                "text_dim":     "#a7f3d0",
                "text_muted":   "#4ade80",
                "green":        "#10b981",
                "red":          "#f87171",
                "yellow":       "#fbbf24",
                "cyan":         "#2dd4bf",
            }
        },
        "ocean_dark": {
            "name_key": "preset_ocean_dark",
            "desc_key": "preset_ocean_dark_desc",
            "slider_grad": "stop:0 #6366f1, stop:0.5 #0284c7, stop:1 #38bdf8",
            "slider_handle": "#38bdf8",
            "slider_handle_hover": "#7dd3fc",
            "colors": {
                "bg":           "#0b1320",
                "sidebar":      "#070c14",
                "card":         "#131f33",
                "card_hover":   "#1b2b46",
                "border":       "#203759",
                "border_light": "#2d4d7c",
                "input_bg":     "#0e1828",
                "accent":       "#0284c7",
                "accent_hover": "#38bdf8",
                "text":         "#f0f9ff",
                "text_dim":     "#bae6fd",
                "text_muted":   "#7dd3fc",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#facc15",
                "cyan":         "#38bdf8",
            }
        },
        "rose_dark": {
            "name_key": "preset_rose_dark",
            "desc_key": "preset_rose_dark_desc",
            "slider_grad": "stop:0 #7c3aed, stop:0.5 #f43f5e, stop:1 #fb7185",
            "slider_handle": "#fb7185",
            "slider_handle_hover": "#fecdd3",
            "colors": {
                "bg":           "#120d16",
                "sidebar":      "#0c080f",
                "card":         "#1c1424",
                "card_hover":   "#281c33",
                "border":       "#362445",
                "border_light": "#4d3262",
                "input_bg":     "#150e1b",
                "accent":       "#f43f5e",
                "accent_hover": "#fb7185",
                "text":         "#fff1f2",
                "text_dim":     "#fecdd3",
                "text_muted":   "#fda4af",
                "green":        "#34d399",
                "red":          "#f43f5e",
                "yellow":       "#fbbf24",
                "cyan":         "#38bdf8",
            }
        },
        "amber_dark": {
            "name_key": "preset_amber_dark",
            "desc_key": "preset_amber_dark_desc",
            "slider_grad": "stop:0 #dc2626, stop:0.5 #ea580c, stop:1 #f59e0b",
            "slider_handle": "#f59e0b",
            "slider_handle_hover": "#fcd34d",
            "colors": {
                "bg":           "#14100c",
                "sidebar":      "#0d0a07",
                "card":         "#201a14",
                "card_hover":   "#2d251d",
                "border":       "#3d3227",
                "border_light": "#574738",
                "input_bg":     "#17130e",
                "accent":       "#f59e0b",
                "accent_hover": "#fbbf24",
                "text":         "#fef3c7",
                "text_dim":     "#fde68a",
                "text_muted":   "#fcd34d",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#f59e0b",
                "cyan":         "#38bdf8",
            }
        },
        "burgundy_dark": {
            "name_key": "preset_burgundy_dark",
            "desc_key": "preset_burgundy_dark_desc",
            "slider_grad": "stop:0 #9f1239, stop:1 #f43f5e",
            "slider_handle": "#e11d48",
            "slider_handle_hover": "#fb7185",
            "colors": {
                "bg":           "#11090c",
                "sidebar":      "#0c0508",
                "card":         "#1b0e13",
                "card_hover":   "#26141b",
                "border":       "#381924",
                "border_light": "#4c2231",
                "input_bg":     "#14090d",
                "accent":       "#be123c",
                "accent_hover": "#e11d48",
                "text":         "#f8e7ec",
                "text_dim":     "#c79da9",
                "text_muted":   "#78515d",
                "green":        "#34d399",
                "red":          "#fb7185",
                "yellow":       "#fbbf24",
                "cyan":         "#fda4af",
            }
        },
        "purple_dark": {
            "name_key": "preset_purple_dark",
            "desc_key": "preset_purple_dark_desc",
            "slider_grad": "stop:0 #6d28d9, stop:1 #c084fc",
            "slider_handle": "#9333ea",
            "slider_handle_hover": "#a855f7",
            "colors": {
                "bg":           "#0e0914",
                "sidebar":      "#09050e",
                "card":         "#171022",
                "card_hover":   "#211730",
                "border":       "#2e1f45",
                "border_light": "#422c63",
                "input_bg":     "#110b1a",
                "accent":       "#8b5cf6",
                "accent_hover": "#a78bfa",
                "text":         "#f1eafc",
                "text_dim":     "#b5a3d1",
                "text_muted":   "#695687",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#fbbf24",
                "cyan":         "#d8b4fe",
            }
        },
        "custom_dark": {
            "name_key": "preset_custom_dark",
            "desc_key": "preset_custom_dark_desc",
            "colors": {}
        }
    },
    "light": {
        "default_light": {
            "name_key": "preset_default_light",
            "desc_key": "preset_default_light_desc",
            "slider_grad": "stop:0 #a855f7, stop:0.5 #6366f1, stop:1 #3b82f6",
            "slider_handle": "#4f46e5",
            "slider_handle_hover": "#4338ca",
            "colors": {
                "bg":           "#f1f5f9",
                "sidebar":      "#e2e8f0",
                "card":         "#ffffff",
                "card_hover":   "#f8fafc",
                "border":       "#cbd5e1",
                "border_light": "#94a3b8",
                "input_bg":     "#f8fafc",
                "accent":       "#6366f1",
                "accent_hover": "#4f46e5",
                "text":         "#0f172a",
                "text_dim":     "#334155",
                "text_muted":   "#64748b",
                "green":        "#059669",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#0891b2",
            }
        },
        "minimal_light": {
            "name_key": "preset_minimal_light",
            "desc_key": "preset_minimal_light_desc",
            "slider_grad": "stop:0 #38bdf8, stop:0.5 #2563eb, stop:1 #1d4ed8",
            "slider_handle": "#1d4ed8",
            "slider_handle_hover": "#1e40af",
            "colors": {
                "bg":           "#fafafa",
                "sidebar":      "#f4f4f5",
                "card":         "#ffffff",
                "card_hover":   "#f4f4f5",
                "border":       "#e4e4e7",
                "border_light": "#d4d4d8",
                "input_bg":     "#ffffff",
                "accent":       "#2563eb",
                "accent_hover": "#1d4ed8",
                "text":         "#18181b",
                "text_dim":     "#3f3f46",
                "text_muted":   "#71717a",
                "green":        "#16a34a",
                "red":          "#e11d48",
                "yellow":       "#ca8a04",
                "cyan":         "#0284c7",
            }
        },
        "orange_light": {
            "name_key": "preset_orange_light",
            "desc_key": "preset_orange_light_desc",
            "slider_grad": "stop:0 #f87171, stop:0.5 #fb923c, stop:1 #ea580c",
            "slider_handle": "#ea580c",
            "slider_handle_hover": "#c2410c",
            "colors": {
                "bg":           "#fef7ee",
                "sidebar":      "#faecd8",
                "card":         "#ffffff",
                "card_hover":   "#fff3e0",
                "border":       "#eed9c4",
                "border_light": "#d9bfa4",
                "input_bg":     "#fffcf7",
                "accent":       "#ea580c",
                "accent_hover": "#c2410c",
                "text":         "#291809",
                "text_dim":     "#573c26",
                "text_muted":   "#876d58",
                "green":        "#15803d",
                "red":          "#dc2626",
                "yellow":       "#b45309",
                "cyan":         "#d97706",
            }
        },
        "emerald_light": {
            "name_key": "preset_emerald_light",
            "desc_key": "preset_emerald_light_desc",
            "slider_grad": "stop:0 #2dd4bf, stop:0.5 #10b981, stop:1 #059669",
            "slider_handle": "#059669",
            "slider_handle_hover": "#047857",
            "colors": {
                "bg":           "#f0fdf4",
                "sidebar":      "#dcfce7",
                "card":         "#ffffff",
                "card_hover":   "#f7fee7",
                "border":       "#bbf7d0",
                "border_light": "#86efac",
                "input_bg":     "#f0fdf4",
                "accent":       "#059669",
                "accent_hover": "#047857",
                "text":         "#064e3b",
                "text_dim":     "#065f46",
                "text_muted":   "#047857",
                "green":        "#059669",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#0d9488",
            }
        },
        "ocean_light": {
            "name_key": "preset_ocean_light",
            "desc_key": "preset_ocean_light_desc",
            "slider_grad": "stop:0 #38bdf8, stop:0.5 #0284c7, stop:1 #0369a1",
            "slider_handle": "#0284c7",
            "slider_handle_hover": "#0369a1",
            "colors": {
                "bg":           "#f0f9ff",
                "sidebar":      "#e0f2fe",
                "card":         "#ffffff",
                "card_hover":   "#f8fafc",
                "border":       "#bae6fd",
                "border_light": "#7dd3fc",
                "input_bg":     "#f0f9ff",
                "accent":       "#0284c7",
                "accent_hover": "#0369a1",
                "text":         "#082f49",
                "text_dim":     "#0c4a6e",
                "text_muted":   "#0369a1",
                "green":        "#059669",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#0284c7",
            }
        },
        "rose_light": {
            "name_key": "preset_rose_light",
            "desc_key": "preset_rose_light_desc",
            "slider_grad": "stop:0 #fda4af, stop:0.5 #f43f5e, stop:1 #be123c",
            "slider_handle": "#e11d48",
            "slider_handle_hover": "#be123c",
            "colors": {
                "bg":           "#fff1f2",
                "sidebar":      "#ffe4e6",
                "card":         "#ffffff",
                "card_hover":   "#fff5f5",
                "border":       "#fecdd3",
                "border_light": "#fda4af",
                "input_bg":     "#fff1f2",
                "accent":       "#e11d48",
                "accent_hover": "#be123c",
                "text":         "#881337",
                "text_dim":     "#9f1239",
                "text_muted":   "#be123c",
                "green":        "#059669",
                "red":          "#e11d48",
                "yellow":       "#d97706",
                "cyan":         "#0284c7",
            }
        },
        "amber_light": {
            "name_key": "preset_amber_light",
            "desc_key": "preset_amber_light_desc",
            "slider_grad": "stop:0 #fde047, stop:0.5 #f59e0b, stop:1 #b45309",
            "slider_handle": "#d97706",
            "slider_handle_hover": "#b45309",
            "colors": {
                "bg":           "#fffbeb",
                "sidebar":      "#fef3c7",
                "card":         "#ffffff",
                "card_hover":   "#fffdf5",
                "border":       "#fde68a",
                "border_light": "#fcd34d",
                "input_bg":     "#fffbeb",
                "accent":       "#d97706",
                "accent_hover": "#b45309",
                "text":         "#451a03",
                "text_dim":     "#78350f",
                "text_muted":   "#92400e",
                "green":        "#15803d",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#0284c7",
            }
        },
        "burgundy_light": {
            "name_key": "preset_burgundy_light",
            "desc_key": "preset_burgundy_light_desc",
            "slider_grad": "stop:0 #9f1239, stop:1 #e11d48",
            "slider_handle": "#be123c",
            "slider_handle_hover": "#e11d48",
            "colors": {
                "bg":           "#fdf6f8",
                "sidebar":      "#f8ebef",
                "card":         "#ffffff",
                "card_hover":   "#faeef2",
                "border":       "#ebd2da",
                "border_light": "#d8b4bf",
                "input_bg":     "#f5e4ea",
                "accent":       "#9f1239",
                "accent_hover": "#be123c",
                "text":         "#2b1118",
                "text_dim":     "#6e424e",
                "text_muted":   "#9e7480",
                "green":        "#059669",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#be123c",
            }
        },
        "purple_light": {
            "name_key": "preset_purple_light",
            "desc_key": "preset_purple_light_desc",
            "slider_grad": "stop:0 #6d28d9, stop:1 #9333ea",
            "slider_handle": "#7c3aed",
            "slider_handle_hover": "#8b5cf6",
            "colors": {
                "bg":           "#f8f5fd",
                "sidebar":      "#f0eaf9",
                "card":         "#ffffff",
                "card_hover":   "#f3ecfc",
                "border":       "#dfd1f4",
                "border_light": "#c8b0ea",
                "input_bg":     "#ede4f8",
                "accent":       "#6d28d9",
                "accent_hover": "#7c3aed",
                "text":         "#1e1130",
                "text_dim":     "#584175",
                "text_muted":   "#8a75a6",
                "green":        "#059669",
                "red":          "#dc2626",
                "yellow":       "#d97706",
                "cyan":         "#7c3aed",
            }
        },
        "custom_light": {
            "name_key": "preset_custom_light",
            "desc_key": "preset_custom_light_desc",
            "colors": {}
        }
    }
}

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    if len(hex_str) == 3:
        hex_str = ''.join([c*2 for c in hex_str])
    try:
        r = int(hex_str[0:2], 16)
        g = int(hex_str[2:4], 16)
        b = int(hex_str[4:6], 16)
        return r, g, b
    except Exception:
        return 124, 92, 252

def hex_to_rgba_str(hex_str, alpha):
    r, g, b = hex_to_rgb(hex_str)
    return f"rgba({r},{g},{b},{alpha})"

def derive_theme_colors(base_colors):
    res = dict(base_colors)
    accent = res.get("accent", "#7c5cfc")
    accent_hover = res.get("accent_hover", "#9678ff")
    green = res.get("green", "#34d399")
    red = res.get("red", "#f87171")
    cyan = res.get("cyan", "#5eead4")
    
    res["accent_dim"] = hex_to_rgba_str(accent, 0.14)
    res["green_dim"] = hex_to_rgba_str(green, 0.15)
    res["glow"] = hex_to_rgba_str(accent, 0.08)
    
    # Red hover
    if "red_hover" not in res:
        res["red_hover"] = "#fca5a5"
        
    # Default dynamic slider gradient if not explicitly overridden by preset
    if "slider_grad" not in res:
        res["slider_grad"] = f"stop:0 {accent}, stop:0.5 {accent_hover}, stop:1 {cyan}"
    if "slider_handle" not in res:
        res["slider_handle"] = cyan
    if "slider_handle_hover" not in res:
        res["slider_handle_hover"] = accent_hover
        
    return res

def get_default_branch_colors(branch="dark"):
    if branch == "light":
        return dict(THEME_PRESETS["light"]["default_light"]["colors"])
    return dict(THEME_PRESETS["dark"]["default_dark"]["colors"])

def get_resolved_theme(branch, preset_id, custom_colors_dict=None):
    branch_data = THEME_PRESETS.get(branch, THEME_PRESETS["dark"])
    
    slider_grad = None
    slider_handle = None
    slider_handle_hover = None
    
    if preset_id.startswith("custom_"):
        base = get_default_branch_colors(branch)
        if custom_colors_dict:
            base.update(custom_colors_dict)
    elif preset_id in branch_data:
        p_obj = branch_data[preset_id]
        base = dict(p_obj.get("colors", {}))
        slider_grad = p_obj.get("slider_grad")
        slider_handle = p_obj.get("slider_handle")
        slider_handle_hover = p_obj.get("slider_handle_hover")
    else:
        default_preset = "default_light" if branch == "light" else "default_dark"
        p_obj = branch_data.get(default_preset, {})
        base = dict(p_obj.get("colors", {}))
        slider_grad = p_obj.get("slider_grad")
        slider_handle = p_obj.get("slider_handle")
        slider_handle_hover = p_obj.get("slider_handle_hover")
        
    resolved = derive_theme_colors(base)
    if slider_grad:
        resolved["slider_grad"] = slider_grad
    if slider_handle:
        resolved["slider_handle"] = slider_handle
    if slider_handle_hover:
        resolved["slider_handle_hover"] = slider_handle_hover
        
    return resolved

def get_colors():
    """Returns currently resolved theme colors dictionary based on state."""
    import state
    branch = getattr(state, "theme_branch", "dark")
    preset = getattr(state, "theme_preset", "default_dark")
    custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
    return get_resolved_theme(branch, preset, custom_map)
