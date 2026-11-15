# -*- coding: utf-8 -*-
"""
Tower of Babel - UI Styling and Dynamic QSS Generator
Provides theme resolution, log line colorization, dynamic QSS generation,
and safe-zone slider gradients.
"""

import os
import re
import html
import state
import theme


def get_current_theme_colors():
    """Resolves and returns the active theme color dictionary."""
    branch = getattr(state, "theme_branch", "dark")
    preset = getattr(state, "theme_preset", "default_dark")
    custom_map = getattr(
        state,
        "custom_dark_colors" if branch == "dark" else "custom_light_colors",
        {}
    )
    return theme.get_resolved_theme(branch, preset, custom_map)


# Dynamic theme colors cache
C = get_current_theme_colors()


def update_theme_colors(new_C=None):
    """Updates the cached theme colors dictionary."""
    global C
    if new_C is not None:
        C.clear()
        C.update(new_C)
    else:
        C.clear()
        C.update(get_current_theme_colors())
    return C


def colorize_log_line(line, theme_C=None):
    """Colorizes a raw log line into styled HTML according to log level and active theme."""
    if not line or not line.strip():
        return ""
    line_str = line.strip()
    ts_match = re.match(r'^(\[\d{2}:\d{2}:\d{2}\])\s*(.*)$', line_str)
    if ts_match:
        ts_part = ts_match.group(1)
        msg_part = ts_match.group(2)
    else:
        ts_part = ""
        msg_part = line_str

    upper_msg = msg_part.upper()
    branch = getattr(state, "theme_branch", "dark")
    is_light = (branch == "light")
    colors = theme_C if theme_C is not None else get_current_theme_colors()

    if any(k in upper_msg for k in ["[ERROR]", "[CRITICAL]", "ERROR:", "FAIL", "EXCEPTION", "[KEYBOARD ERROR]", "[KEYBOARD HOOK ERROR]"]):
        color = colors.get("red", "#dc2626" if is_light else "#f87171")
        icon = "✖"
    elif any(k in upper_msg for k in ["[WARN]", "[WARNING]", "WARN:", "WARNING:"]):
        color = colors.get("yellow", "#b45309" if is_light else "#fbbf24")
        icon = "⚠"
    else:
        color = colors.get("accent" if is_light else "accent_hover", "#2563eb" if is_light else "#7c9fff")
        icon = "›"

    escaped_ts = html.escape(ts_part)
    escaped_msg = html.escape(msg_part)
    ts_color = colors.get("text_muted", "#64748b" if is_light else "#475569")

    if ts_part:
        return f'<span style="color: {ts_color}; font-size: 11px;">{escaped_ts}</span> <span style="color: {color}; font-size: 12px;"> {icon} </span><span style="color: {color}; font-size: 12px;">{escaped_msg}</span>'
    else:
        return f'<span style="color: {color}; font-size: 12px;"> {icon} {escaped_msg}</span>'


def get_qss(theme_C=None, translucent_main=True):
    """Generates the complete application QSS stylesheet based on resolved theme colors."""
    C = theme_C if theme_C is not None else get_current_theme_colors()
    chk_icon_path = os.path.join(os.path.dirname(__file__), "assets", "checkmark.png").replace("\\", "/")
    main_bg = "transparent" if translucent_main else C["bg"]
    root_radius = "12px" if translucent_main else "0px"
    root_border = f"1px solid {C['border']}" if translucent_main else "none"
    sidebar_radius = "12px" if translucent_main else "0px"
    return f"""
        QPushButton, QToolButton, QCheckBox, QRadioButton, QComboBox,
        QLineEdit, QSpinBox, QDoubleSpinBox, QSlider, QTabBar::tab,
        QTextEdit, QListWidget, QTableWidget {{ outline: none; }}
        QMainWindow {{ background-color: {main_bg}; }}
        QDialog {{ background-color: transparent; }}

        /* Context Menus & Popups */
        QMenu {{
            background-color: {C["card"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 4px;
            color: {C["text"]};
        }}
        QMenu::item {{
            background-color: transparent;
            padding: 6px 20px 6px 12px;
            border-radius: 5px;
            color: {C["text"]};
            font-size: 12px;
        }}
        QMenu::item:selected {{
            background-color: {C["card_hover"]};
            color: {C["accent"]};
        }}
        QMenu::item:disabled {{
            color: {C["text_muted"]};
        }}
        QMenu::separator {{
            height: 1px;
            background-color: {C["border"]};
            margin: 4px 6px;
        }}
        QFrame#AppRootFrame, QFrame#DialogRootFrame {{
            background-color: {C["bg"]};
            border: {root_border};
            border-radius: {root_radius};
        }}
        QFrame#AppRootFrame[maximized="true"], QFrame#DialogRootFrame[maximized="true"] {{
            border: none;
            border-radius: 0px;
        }}
        QSizeGrip {{
            background: transparent;
            width: 16px;
            height: 16px;
        }}
        QWidget {{ color: {C["text"]}; font-family: 'Segoe UI', 'Cascadia Code', Arial, sans-serif; font-size: 13px; }}
        
        /* ═══════ Page & Header Labels ═══════ */
        QLabel#PageTitle {{
            font-size: 24px;
            font-weight: bold;
            color: {C["text"]};
            letter-spacing: 0.5px;
        }}
        QLabel#CardTitle {{
            color: {C["accent"]};
            font-weight: bold;
            font-size: 12px;
            letter-spacing: 0.3px;
        }}
        QLabel#CardIcon {{
            color: {C["text_muted"]};
            font-size: 13px;
        }}
        QLabel#LogOcrTitle {{
            color: {C["cyan"]};
            font-weight: 600;
            font-size: 14px;
        }}
        QLabel#LogTransTitle {{
            color: {C["green"]};
            font-weight: 600;
            font-size: 14px;
        }}
        QLabel#LogSysTitle {{
            color: {C["yellow"]};
            font-weight: 600;
            font-size: 14px;
        }}
        
        /* ═══════ Sidebar ═══════ */
        QFrame#Sidebar {{
            background-color: {C["sidebar"]};
            border-right: 1px solid {C["border"]};
            border-bottom-left-radius: {sidebar_radius};
        }}
        QFrame#Sidebar[maximized="true"] {{
            border-bottom-left-radius: 0px;
        }}

        /* ═══════ Cards ═══════ */
        QFrame#Card {{
            background-color: {C["card"]};
            border: 1px solid {C["border"]};
            border-radius: 14px;
        }}
        
        /* ═══════ Buttons ═══════ */
        QPushButton {{
            background-color: transparent;
            border: none;
            border-radius: 8px;
            color: {C["text_dim"]};
            padding: 6px 12px;
            font-size: 13px;
        }}
        QPushButton:hover {{ background-color: {C["card_hover"]}; color: {C["text"]}; }}
        QPushButton:pressed {{ background-color: {C["border"]}; }}
        
        /* ═══════ Sidebar Buttons ═══════ */
        QPushButton#SidebarBtn {{
            text-align: left;
            padding: 11px 16px;
            font-size: 13px;
            font-weight: 500;
            border-radius: 10px;
            margin: 1px 0px;
            color: {C["text_dim"]};
        }}
        QPushButton#SidebarBtn:hover {{
            background-color: {C["card"]};
            color: {C["text"]};
        }}
        QPushButton#SidebarBtn[active="true"] {{
            background-color: {C["accent_dim"]};
            color: {C["accent_hover"]};
            border-left: 3px solid {C["accent"]};
            font-weight: 600;
        }}
        QPushButton#SidebarBtn[active="true"]:hover {{
            background-color: {C["accent_dim"]};
        }}
        
        /* ═══════ Primary / Danger / Success Buttons ═══════ */
        QPushButton#PrimaryBtn, QPushButton#LiveEditBtn {{
            background-color: {C["accent"]};
            border: 1px solid {C["accent_hover"]};
            color: #ffffff;
            padding: 8px 18px;
            font-weight: 600;
            font-size: 12px;
            border-radius: 8px;
            min-height: 20px;
        }}
        QPushButton#PrimaryBtn:hover, QPushButton#LiveEditBtn:hover {{
            background-color: {C["accent_hover"]};
            border-color: {C["accent_hover"]};
        }}
        QPushButton#PrimaryBtn:pressed, QPushButton#LiveEditBtn:pressed {{
            background-color: {C["accent"]};
        }}
        
        QPushButton#Anime4kLaunchBtn {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C["accent"]}, stop:1 {C["accent_hover"]});
            color: #ffffff;
            font-weight: bold;
            font-size: 13px;
            padding: 10px 18px;
            border-radius: 8px;
            border: 1px solid {C["accent_hover"]};
            min-height: 20px;
        }}
        QPushButton#Anime4kLaunchBtn:hover {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C["accent_hover"]}, stop:1 {C["accent"]});
            border-color: {C["accent_hover"]};
        }}
        QPushButton#Anime4kLaunchBtn:pressed {{
            background: {C["accent"]};
        }}
                
        QPushButton#DangerBtn, QPushButton#LiveResetBtn {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["red"]};
            color: {C["red"]};
            padding: 8px 18px;
            font-weight: 600;
            font-size: 12px;
            border-radius: 8px;
            min-height: 20px;
        }}
        QPushButton#DangerBtn:hover, QPushButton#LiveResetBtn:hover {{
            background-color: {C["red"]};
            color: #ffffff;
            border-color: {C["red"]};
        }}
        QPushButton#DangerBtn:pressed, QPushButton#LiveResetBtn:pressed {{
            background-color: {C["red_hover"]};
        }}
        
        QPushButton#SuccessBtn {{
            background-color: {C["green"]};
            border: 1px solid {C["green"]};
            color: #ffffff;
            padding: 8px 18px;
            font-weight: 600;
            font-size: 12px;
            border-radius: 8px;
            min-height: 20px;
        }}
        QPushButton#SuccessBtn:hover {{
            background-color: {C["green"]};
            opacity: 0.9;
        }}
        
        /* ═══════ Profile Management Buttons (Symmetrical & Themed) ═══════ */
        QPushButton#ProfileAddBtn, QPushButton#ProfileRenameBtn, QPushButton#ProfileDelBtn {{
            min-width: 34px; max-width: 34px;
            min-height: 34px; max-height: 34px;
            border-radius: 8px;
            padding: 0px;
            font-weight: bold;
            text-align: center;
        }}
        QPushButton#ProfileAddBtn {{
            background-color: {C["green"]};
            color: #000000;
            font-size: 18px;
            border: 1px solid {C["green"]};
        }}
        QPushButton#ProfileAddBtn:hover {{
            background-color: {C["accent_hover"]};
            border-color: {C["accent_hover"]};
            color: #ffffff;
        }}
        QPushButton#ProfileRenameBtn {{
            background-color: {C["input_bg"]};
            color: {C["text"]};
            border: 1px solid {C["border"]};
            font-size: 15px;
        }}
        QPushButton#ProfileRenameBtn:hover {{
            background-color: {C["card_hover"]};
            border-color: {C["accent"]};
            color: {C["accent"]};
        }}
        QPushButton#ProfileDelBtn {{
            background-color: {C["red"]};
            color: #ffffff;
            font-size: 18px;
            border: 1px solid {C["red"]};
        }}
        QPushButton#ProfileDelBtn:hover {{
            background-color: {C["red_hover"]};
            border-color: {C["red_hover"]};
        }}
        
        /* ═══════ Keybind Clear Button ═══════ */
        QPushButton#KeyClearBtn {{
            background-color: {C["red"]};
            color: #ffffff;
            font-weight: bold;
            font-size: 13px;
            border-radius: 8px;
            padding: 0px;
            padding-bottom: 1px;
            border: none;
        }}
        QPushButton#KeyClearBtn:hover {{
            background-color: {C["red_hover"]};
        }}
        
        /* ═══════ Log Clear Button ═══════ */
        QPushButton#LogClearBtn {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 6px;
            color: {C["text_dim"]};
            padding: 2px 8px;
            font-size: 11px;
            font-weight: 500;
            min-width: 60px;
            min-height: 22px;
        }}
        QPushButton#LogClearBtn:hover {{
            background-color: {C["card_hover"]};
            border-color: {C["border_light"]};
            color: {C["text"]};
        }}
        
        /* ═══════ Semantic Labels ═══════ */
        QLabel#FieldLabel {{
            font-size: 15px;
            font-weight: 600;
            color: {C["text"]};
        }}
        QLabel#DescLabel {{
            font-size: 11px;
            color: {C["text_dim"]};
        }}
        QLabel#MutedLabel {{
            font-size: 11px;
            color: {C["text_muted"]};
        }}
        QLabel#OcrCountLabel {{
            color: {C["accent"]};
            font-size: 28px;
            font-weight: 700;
        }}
        QLabel#KeybindTitle {{
            font-weight: 600;
            font-size: 13px;
            color: {C["text"]};
        }}
        QLabel#KeybindDesc {{
            font-size: 11px;
            color: {C["text_dim"]};
        }}
        QLabel#KeybindChip {{
            background-color: {C["card"]};
            color: {C["accent"]};
            font-family: 'Segoe UI', monospace;
            font-weight: bold;
            font-size: 12px;
            border: 1px solid {C["border_light"]};
            border-radius: 6px;
            padding: 3px 8px;
        }}
        
        /* ═══════ Toggle Buttons ═══════ */
        QPushButton#ToggleBtn {{
            background-color: {C["card"]};
            border: 1px solid {C["border"]};
            font-size: 12px;
            border-radius: 8px;
            color: {C["text_dim"]};
            padding: 6px 12px;
        }}
        QPushButton#ToggleBtn:hover {{
            border-color: {C["border_light"]};
            color: {C["text"]};
            background-color: {C["card_hover"]};
        }}
        QPushButton#ToggleBtn[active="true"] {{
            background-color: {C["green_dim"]};
            color: {C["green"]};
            border: 1px solid {C["green"]};
            font-weight: 600;
        }}
        QPushButton#ToggleBtn[active="true"]:hover {{
            background-color: {C["green_dim"]};
        }}
        
        /* ═══════ LineEdit & SpinBox ═══════ */
        QLineEdit {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 6px 12px;
            color: {C["text"]};
            font-size: 13px;
        }}
        QLineEdit:hover {{ border-color: {C["border_light"]}; }}
        QLineEdit:focus {{ border-color: {C["accent"]}; }}
        
        QSpinBox {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 5px 10px;
            color: {C["text"]};
            font-size: 13px;
        }}
        QSpinBox:hover {{ border-color: {C["border_light"]}; }}
        
        /* ═══════ ComboBox ═══════ */
        QComboBox {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 7px 14px;
            color: {C["text"]};
            font-size: 13px;
        }}
        QComboBox:hover {{ border-color: {C["border_light"]}; }}
        QComboBox:focus {{ border-color: {C["accent"]}; }}
        QComboBox::drop-down {{ border: none; width: 24px; }}
        QComboBox::down-arrow {{ image: none; }}
        QComboBox QAbstractItemView {{
            background-color: {C["card"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 4px;
            selection-background-color: {C["accent_dim"]};
            selection-color: {C["accent_hover"]};
            outline: none;
        }}
        
        /* ═══════ Slider ═══════ */
        QSlider::groove:horizontal {{
            border-radius: 3px;
            height: 6px;
            margin: 0px;
            background-color: {C["border"]};
        }}
        QSlider::handle:horizontal {{
            background-color: {C["slider_handle"]};
            border: 2px solid {C["card"]};
            height: 18px;
            width: 18px;
            margin: -6px 0;
            border-radius: 9px;
        }}
        QSlider::handle:horizontal:hover {{
            background-color: {C["slider_handle_hover"]};
        }}
        QSlider::sub-page:horizontal {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {C["slider_grad"]});
            border-radius: 3px;
        }}
        
        /* ═══════ Modern CheckBox & RadioButton with Clean Subtle Style ═══════ */
        QCheckBox {{ spacing: 8px; font-size: 12.5px; color: {C["text"]}; }}
        QCheckBox::indicator {{
            width: 17px; height: 17px;
            border-radius: 4px;
            border: 1px solid {C["border_light"]};
            background-color: {C["input_bg"]};
        }}
        QCheckBox::indicator:hover {{ border-color: {C["accent"]}; }}
        QCheckBox::indicator:checked {{
            background-color: {C["accent"]};
            border: 1px solid {C["accent"]};
            image: url("{chk_icon_path}");
            padding: 2px;
        }}
        QCheckBox::indicator:checked:hover {{
            background-color: {C["accent_hover"]};
            border-color: {C["accent_hover"]};
        }}
        
        QRadioButton {{ spacing: 8px; font-size: 12.5px; color: {C["text"]}; }}
        QRadioButton::indicator {{
            width: 16px; height: 16px;
            border-radius: 8px;
            border: 1.5px solid {C["border_light"]};
            background-color: {C["input_bg"]};
        }}
        QRadioButton::indicator:hover {{ border-color: {C["accent"]}; }}
        QRadioButton::indicator:checked {{
            border: 1.5px solid {C["accent"]};
            background: qradialgradient(cx:0.5, cy:0.5, radius:0.4, fx:0.5, fy:0.5,
                stop:0 {C["accent"]}, stop:0.65 {C["accent"]}, stop:0.75 transparent, stop:1 transparent);
        }}
        
        /* ═══════ TextEdit ═══════ */
        QTextEdit {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 10px;
            padding: 10px 12px;
            color: {C["text"]};
            font-family: 'Cascadia Code', 'Consolas', monospace;
            font-size: 12px;
            selection-background-color: {C["accent_dim"]};
        }}
        
        /* ═══════ DoubleSpinBox ═══════ */
        QDoubleSpinBox {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 5px 10px;
            color: {C["text"]};
            font-size: 13px;
        }}
        QDoubleSpinBox:hover {{ border-color: {C["border_light"]}; }}
        
        /* ═══════ ListWidget ═══════ */
        QListWidget {{ background-color: transparent; border: none; outline: none; }}
        QListWidget::item {{
            background-color: {C["input_bg"]};
            border: 1px solid {C["border"]};
            border-radius: 8px;
            padding: 10px 14px;
            margin-bottom: 5px;
            color: {C["text"]};
        }}
        QListWidget::item:hover {{
            background-color: {C["card"]};
            border: 1px solid {C["border_light"]};
        }}
        QListWidget::item:selected {{
            background-color: {C["accent_dim"]};
            border: 1px solid rgba(124,92,252,0.3);
            color: {C["text"]};
        }}
        
        /* ═══════ ScrollBar ═══════ */
        QScrollBar:vertical {{
            border: none;
            background: transparent;
            width: 6px;
            margin: 4px 2px;
        }}
        QScrollBar::handle:vertical {{
            background: {C["border_light"]};
            border-radius: 3px;
            min-height: 30px;
        }}
        QScrollBar::handle:vertical:hover {{ background: {C["text_muted"]}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ border: none; background: none; height: 0px; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
        
        QScrollBar:horizontal {{
            border: none;
            background: transparent;
            height: 6px;
            margin: 2px 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {C["border_light"]};
            border-radius: 3px;
            min-width: 30px;
        }}
        QScrollBar::handle:horizontal:hover {{ background: {C["text_muted"]}; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ border: none; background: none; width: 0px; }}
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
        
        /* ═══════ ScrollArea ═══════ */
        QScrollArea {{ background: transparent; border: none; }}
        
        /* ═══════ Dialog ═══════ */
        QDialog {{ background-color: transparent; }}
    """



def generate_slider_safe_zone_qss(obj_name, val_min, val_max, safe_min, safe_max, theme_C=None):
    """Generates a gradient track QSS stylesheet highlighting the recommended safe zone for sliders."""
    if theme_C is None:
        theme_C = get_current_theme_colors()
    span = max(1, val_max - val_min)
    p_start = max(0.0, min(1.0, (safe_min - val_min) / span))
    p_end = max(0.0, min(1.0, (safe_max - val_min) / span))
    if p_start > p_end:
        p_start, p_end = p_end, p_start

    accent = theme_C.get("accent", "#38bdf8")
    is_light = (getattr(state, "theme_branch", "dark") == "light")
    track_col = theme.hex_to_rgba_str(accent, 0.70)
    safe_col = theme_C.get("green", "#059669" if is_light else "#34d399")
    if accent.strip().lower() == safe_col.strip().lower():
        safe_col = "#34d399" if not is_light else "#059669"

    handle_col = theme_C.get("slider_handle", "#38bdf8")
    handle_hover = theme_C.get("slider_handle_hover", "#7dd3fc")
    card_col = theme_C.get("card", "#161b26")

    stops = []
    if p_start > 0.0:
        stops.append(f"stop:0.0 {track_col}")
        if p_start > 0.02:
            stops.append(f"stop:{p_start - 0.015:.3f} {track_col}")
        stops.append(f"stop:{p_start:.3f} {safe_col}")
    else:
        stops.append(f"stop:0.0 {safe_col}")

    if p_end < 1.0:
        stops.append(f"stop:{p_end:.3f} {safe_col}")
        if p_end < 0.98:
            stops.append(f"stop:{p_end + 0.015:.3f} {track_col}")
        stops.append(f"stop:1.0 {track_col}")
    else:
        stops.append(f"stop:1.0 {safe_col}")

    stops_str = ",\n        ".join(stops)
    return f"""
        QSlider#{obj_name}::groove:horizontal {{
            border-radius: 4px;
            height: 8px;
            margin: 0px;
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                {stops_str}
            );
        }}
        QSlider#{obj_name}::handle:horizontal {{
            background-color: {handle_col};
            border: 2px solid {card_col};
            height: 18px;
            width: 18px;
            margin: -5px 0;
            border-radius: 9px;
        }}
        QSlider#{obj_name}::handle:horizontal:hover {{
            background-color: {handle_hover};
        }}
        QSlider#{obj_name}::sub-page:horizontal {{
            background: transparent;
        }}
    """

