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
            "slider_grad": "stop:0 #3b82f6, stop:0.5 #60a5fa, stop:1 #93c5fd",
            "slider_handle": "#7dd3fc",
            "slider_handle_hover": "#bae6fd",
            "colors": {
                "bg":           "#08090c",
                "sidebar":      "#050608",
                "card":         "#111318",
                "card_hover":   "#191c24",
                "border":       "#232732",
                "border_light": "#343a4a",
                "input_bg":     "#0b0d12",
                "accent":       "#60a5fa",
                "accent_hover": "#93c5fd",
                "text":         "#e8ecf4",
                "text_dim":     "#9aa4b6",
                "text_muted":   "#5d6678",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#facc15",
                "cyan":         "#7dd3fc",
            }
        },
        "orange_dark": {
            "name_key": "preset_orange_dark",
            "desc_key": "preset_orange_dark_desc",
            "slider_grad": "stop:0 #dc2626, stop:0.5 #f97316, stop:1 #fbbf24",
            "slider_handle": "#fb923c",
            "slider_handle_hover": "#fdba74",
            "colors": {
                "bg":           "#110d0b",
                "sidebar":      "#0b0807",
                "card":         "#1c1512",
                "card_hover":   "#271e19",
                "border":       "#382a22",
                "border_light": "#523d31",
                "input_bg":     "#15100d",
                "accent":       "#f97316",
                "accent_hover": "#fb923c",
                "text":         "#faefe3",
                "text_dim":     "#c9b5a3",
                "text_muted":   "#7d6858",
                "green":        "#4ade80",
                "red":          "#fb7185",
                "yellow":       "#fbbf24",
                "cyan":         "#fdba74",
            }
        },
        "emerald_dark": {
            "name_key": "preset_emerald_dark",
            "desc_key": "preset_emerald_dark_desc",
            "slider_grad": "stop:0 #059669, stop:0.5 #10b981, stop:1 #5eead4",
            "slider_handle": "#34d399",
            "slider_handle_hover": "#6ee7b7",
            "colors": {
                "bg":           "#0a1210",
                "sidebar":      "#070d0b",
                "card":         "#121e1b",
                "card_hover":   "#1a2a26",
                "border":       "#223832",
                "border_light": "#315047",
                "input_bg":     "#0d1714",
                "accent":       "#10b981",
                "accent_hover": "#34d399",
                "text":         "#e6f5ef",
                "text_dim":     "#9bc4b5",
                "text_muted":   "#587d70",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#e9c46a",
                "cyan":         "#5eead4",
            }
        },
        "ocean_dark": {
            "name_key": "preset_ocean_dark",
            "desc_key": "preset_ocean_dark_desc",
            "slider_grad": "stop:0 #2563eb, stop:0.5 #0ea5e9, stop:1 #38bdf8",
            "slider_handle": "#38bdf8",
            "slider_handle_hover": "#7dd3fc",
            "colors": {
                "bg":           "#0b1220",
                "sidebar":      "#070c16",
                "card":         "#121e33",
                "card_hover":   "#1a2a46",
                "border":       "#223659",
                "border_light": "#304b7a",
                "input_bg":     "#0d1729",
                "accent":       "#0ea5e9",
                "accent_hover": "#38bdf8",
                "text":         "#e8f3fc",
                "text_dim":     "#9ab8d6",
                "text_muted":   "#587596",
                "green":        "#2dd4bf",
                "red":          "#fb7185",
                "yellow":       "#fbbf24",
                "cyan":         "#67e8f9",
            }
        },
        "rose_dark": {
            "name_key": "preset_rose_dark",
            "desc_key": "preset_rose_dark_desc",
            "slider_grad": "stop:0 #be185d, stop:0.5 #f43f5e, stop:1 #f9a8d4",
            "slider_handle": "#fb7185",
            "slider_handle_hover": "#fda4af",
            "colors": {
                "bg":           "#130c15",
                "sidebar":      "#0c070e",
                "card":         "#1d1321",
                "card_hover":   "#291b2e",
                "border":       "#3a2542",
                "border_light": "#54365e",
                "input_bg":     "#160e19",
                "accent":       "#f43f5e",
                "accent_hover": "#fb7185",
                "text":         "#faeef2",
                "text_dim":     "#cbb0bc",
                "text_muted":   "#7f6270",
                "green":        "#4ade80",
                "red":          "#fb7185",
                "yellow":       "#fcd34d",
                "cyan":         "#f0abfc",
            }
        },
        "amber_dark": {
            "name_key": "preset_amber_dark",
            "desc_key": "preset_amber_dark_desc",
            "slider_grad": "stop:0 #b45309, stop:0.5 #f59e0b, stop:1 #fde68a",
            "slider_handle": "#fbbf24",
            "slider_handle_hover": "#fde68a",
            "colors": {
                "bg":           "#130f0b",
                "sidebar":      "#0c0907",
                "card":         "#1f1913",
                "card_hover":   "#2b221a",
                "border":       "#3d3126",
                "border_light": "#574636",
                "input_bg":     "#17120d",
                "accent":       "#f59e0b",
                "accent_hover": "#fbbf24",
                "text":         "#f7eedc",
                "text_dim":     "#c9b99d",
                "text_muted":   "#7e6d56",
                "green":        "#84cc16",
                "red":          "#f87171",
                "yellow":       "#fbbf24",
                "cyan":         "#fcd34d",
            }
        },
        "burgundy_dark": {
            "name_key": "preset_burgundy_dark",
            "desc_key": "preset_burgundy_dark_desc",
            "slider_grad": "stop:0 #881337, stop:0.5 #e11d48, stop:1 #fb7185",
            "slider_handle": "#fb7185",
            "slider_handle_hover": "#fda4af",
            "colors": {
                "bg":           "#12090c",
                "sidebar":      "#0b0507",
                "card":         "#1c0f14",
                "card_hover":   "#28161d",
                "border":       "#3c1e29",
                "border_light": "#562b3b",
                "input_bg":     "#160b0f",
                "accent":       "#e11d48",
                "accent_hover": "#fb7185",
                "text":         "#f6e7ec",
                "text_dim":     "#c59eab",
                "text_muted":   "#7a5562",
                "green":        "#34d399",
                "red":          "#fda4af",
                "yellow":       "#fbbf24",
                "cyan":         "#f9a8d4",
            }
        },
        "purple_dark": {
            "name_key": "preset_purple_dark",
            "desc_key": "preset_purple_dark_desc",
            "slider_grad": "stop:0 #6d28d9, stop:0.5 #8b5cf6, stop:1 #c4b5fd",
            "slider_handle": "#a78bfa",
            "slider_handle_hover": "#ddd6fe",
            "colors": {
                "bg":           "#0f0a16",
                "sidebar":      "#0a0610",
                "card":         "#181124",
                "card_hover":   "#231934",
                "border":       "#31234a",
                "border_light": "#473369",
                "input_bg":     "#120c1c",
                "accent":       "#8b5cf6",
                "accent_hover": "#a78bfa",
                "text":         "#f0eafc",
                "text_dim":     "#b4a3d1",
                "text_muted":   "#6c5b8c",
                "green":        "#34d399",
                "red":          "#f87171",
                "yellow":       "#fbbf24",
                "cyan":         "#c4b5fd",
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
            "slider_grad": "stop:0 #4f46e5, stop:0.5 #5b7cfa, stop:1 #0b96b8",
            "slider_handle": "#464ad1",
            "slider_handle_hover": "#5b7cfa",
            "colors": {
                "bg":           "#e9eef5",
                "sidebar":      "#dde4ef",
                "card":         "#f4f7fb",
                "card_hover":   "#ebf0f7",
                "border":       "#cbd5e1",
                "border_light": "#a5b4c8",
                "input_bg":     "#eef2f8",
                "accent":       "#5b5fe6",
                "accent_hover": "#464ad1",
                "text":         "#162033",
                "text_dim":     "#42526b",
                "text_muted":   "#6b7c93",
                "green":        "#0d8a5e",
                "red":          "#c92a3a",
                "yellow":       "#b86e00",
                "cyan":         "#0b7ea1",
            }
        },
        "minimal_light": {
            "name_key": "preset_minimal_light",
            "desc_key": "preset_minimal_light_desc",
            "slider_grad": "stop:0 #2b4bc8, stop:0.5 #3b5bdb, stop:1 #228be6",
            "slider_handle": "#3b5bdb",
            "slider_handle_hover": "#4c6ef5",
            "colors": {
                "bg":           "#ecece9",
                "sidebar":      "#e3e3df",
                "card":         "#f5f5f2",
                "card_hover":   "#ededeb",
                "border":       "#d4d4cf",
                "border_light": "#b8b8b0",
                "input_bg":     "#efefe9",
                "accent":       "#3b5bdb",
                "accent_hover": "#2b4bc8",
                "text":         "#1c1d21",
                "text_dim":     "#4b4e57",
                "text_muted":   "#767a85",
                "green":        "#1b8a4b",
                "red":          "#c92a42",
                "yellow":       "#a87200",
                "cyan":         "#1971a8",
            }
        },
        "orange_light": {
            "name_key": "preset_orange_light",
            "desc_key": "preset_orange_light_desc",
            "slider_grad": "stop:0 #b8420c, stop:0.5 #d95314, stop:1 #e58e1a",
            "slider_handle": "#d95314",
            "slider_handle_hover": "#ea6f28",
            "colors": {
                "bg":           "#f6ede2",
                "sidebar":      "#ede0cf",
                "card":         "#faf4ec",
                "card_hover":   "#f3e8da",
                "border":       "#e0ccb6",
                "border_light": "#c9ae92",
                "input_bg":     "#f4eadc",
                "accent":       "#d95314",
                "accent_hover": "#b8420c",
                "text":         "#2c1a0d",
                "text_dim":     "#5e422e",
                "text_muted":   "#8a6d57",
                "green":        "#227d43",
                "red":          "#c82c2c",
                "yellow":       "#a85e06",
                "cyan":         "#c46a10",
            }
        },
        "emerald_light": {
            "name_key": "preset_emerald_light",
            "desc_key": "preset_emerald_light_desc",
            "slider_grad": "stop:0 #0a6e4e, stop:0.5 #0f8a62, stop:1 #14998b",
            "slider_handle": "#0f8a62",
            "slider_handle_hover": "#17a577",
            "colors": {
                "bg":           "#e7f2ec",
                "sidebar":      "#daeae1",
                "card":         "#f2f8f4",
                "card_hover":   "#e7f2eb",
                "border":       "#bddbc9",
                "border_light": "#96c4aa",
                "input_bg":     "#eaf4ee",
                "accent":       "#0f8a62",
                "accent_hover": "#0a6e4e",
                "text":         "#0f3025",
                "text_dim":     "#32594a",
                "text_muted":   "#5b8272",
                "green":        "#0f8a62",
                "red":          "#c6303c",
                "yellow":       "#a86b08",
                "cyan":         "#0e7d78",
            }
        },
        "ocean_light": {
            "name_key": "preset_ocean_light",
            "desc_key": "preset_ocean_light_desc",
            "slider_grad": "stop:0 #1d5bbf, stop:0.5 #0c74b0, stop:1 #0ea5b7",
            "slider_handle": "#0c74b0",
            "slider_handle_hover": "#1492d4",
            "colors": {
                "bg":           "#e6f0f8",
                "sidebar":      "#d8e7f4",
                "card":         "#f2f7fc",
                "card_hover":   "#e7f1fa",
                "border":       "#bdd6eb",
                "border_light": "#92bce0",
                "input_bg":     "#ebf3fa",
                "accent":       "#0c74b0",
                "accent_hover": "#085c8f",
                "text":         "#102a42",
                "text_dim":     "#355470",
                "text_muted":   "#5d7c99",
                "green":        "#0e8565",
                "red":          "#c6303c",
                "yellow":       "#a86b08",
                "cyan":         "#0c74b0",
            }
        },
        "rose_light": {
            "name_key": "preset_rose_light",
            "desc_key": "preset_rose_light_desc",
            "slider_grad": "stop:0 #9d174d, stop:0.5 #c92652, stop:1 #e05a84",
            "slider_handle": "#c92652",
            "slider_handle_hover": "#e1416c",
            "colors": {
                "bg":           "#f6e9ec",
                "sidebar":      "#eedce1",
                "card":         "#fbf3f5",
                "card_hover":   "#f4e6ea",
                "border":       "#e3c4cc",
                "border_light": "#cea0ad",
                "input_bg":     "#f5e8eb",
                "accent":       "#c92652",
                "accent_hover": "#a61b41",
                "text":         "#381520",
                "text_dim":     "#6e3d4c",
                "text_muted":   "#996978",
                "green":        "#1b8255",
                "red":          "#c92652",
                "yellow":       "#a86b08",
                "cyan":         "#a83c72",
            }
        },
        "amber_light": {
            "name_key": "preset_amber_light",
            "desc_key": "preset_amber_light_desc",
            "slider_grad": "stop:0 #965006, stop:0.5 #b8660a, stop:1 #d98c1c",
            "slider_handle": "#b8660a",
            "slider_handle_hover": "#d97b14",
            "colors": {
                "bg":           "#f5efe0",
                "sidebar":      "#ece3cc",
                "card":         "#faf6eb",
                "card_hover":   "#f2ead8",
                "border":       "#dfd1b0",
                "border_light": "#c7b286",
                "input_bg":     "#f3ecdc",
                "accent":       "#b8660a",
                "accent_hover": "#965006",
                "text":         "#2e1d0a",
                "text_dim":     "#61482c",
                "text_muted":   "#8c7253",
                "green":        "#2d7a36",
                "red":          "#c4322b",
                "yellow":       "#b8660a",
                "cyan":         "#9e5814",
            }
        },
        "burgundy_light": {
            "name_key": "preset_burgundy_light",
            "desc_key": "preset_burgundy_light_desc",
            "slider_grad": "stop:0 #7a102e, stop:0.5 #9f1b3f, stop:1 #c93b60",
            "slider_handle": "#9f1b3f",
            "slider_handle_hover": "#c22750",
            "colors": {
                "bg":           "#f5eaed",
                "sidebar":      "#ecdee2",
                "card":         "#faf3f5",
                "card_hover":   "#f2e5e9",
                "border":       "#dfc5cd",
                "border_light": "#c8a2ae",
                "input_bg":     "#f2e4e8",
                "accent":       "#9f1b3f",
                "accent_hover": "#821331",
                "text":         "#2d131a",
                "text_dim":     "#663f4a",
                "text_muted":   "#946c77",
                "green":        "#1b8255",
                "red":          "#c42838",
                "yellow":       "#a86b08",
                "cyan":         "#9f1b3f",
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
    """Return currently resolved theme colors dictionary based on state (including saved custom themes)."""
    import state
    branch = getattr(state, "theme_branch", "dark")
    preset = getattr(state, "theme_preset", "default_dark") or "default_dark"
    if isinstance(preset, str) and preset.startswith("saved_"):
        saved_list = getattr(state, "saved_custom_themes", []) or []
        for item in saved_list:
            if isinstance(item, dict) and str(item.get("id", "")).lower() == preset.lower():
                saved_branch = item.get("branch", branch)
                saved_colors = item.get("colors", {})
                if isinstance(saved_colors, dict):
                    return get_resolved_theme(saved_branch, f"custom_{saved_branch}", saved_colors)
    custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
    return get_resolved_theme(branch, preset, custom_map)
