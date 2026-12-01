from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame
)
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (
    QImage, QPixmap, QColor, QFont, QPainter, QPen, QBrush, QBitmap, QLinearGradient, QPolygonF, QPainterPath
)
import state
import theme
import ctypes
import numpy as np
from ui.logger import log_sys
from locales import tr

class NotificationCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.colors = {}
        self.is_light = False
        self.indicator_color = QColor("#7c5cfc")
        self.border_start = QColor("#7c5cfc")
        self.border_end = QColor("#38bdf8")
        self.bg_top = QColor(22, 27, 38, 235)
        self.bg_bottom = QColor(14, 18, 26, 248)
        
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(22, 10, 20, 10)
        self.layout.setSpacing(12)
        
        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(1)
        
        self.tag_label = QLabel(self)
        self.tag_label.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        self.tag_label.setStyleSheet("background: transparent; border: none; padding: 0px;")
        
        self.main_label = QLabel(self)
        self.main_label.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        self.main_label.setStyleSheet("background: transparent; border: none; padding: 0px;")
        self.main_label.setWordWrap(True)
        
        self.content_layout.addWidget(self.tag_label)
        self.content_layout.addWidget(self.main_label)
        self.layout.addLayout(self.content_layout)
        
        self.setMinimumWidth(180)
        self.setMaximumWidth(520)

    def set_theme_colors(self, C, is_light=False):
        self.colors = C
        self.is_light = is_light
        accent = C.get("accent", "#7c5cfc")
        cyan = C.get("cyan", "#38bdf8")
        card = C.get("card", "#161b26")
        bg = C.get("bg", "#0f1117")
        
        self.border_start = QColor(accent)
        self.border_end = QColor(cyan)
        
        if is_light:
            self.bg_top = QColor(255, 255, 255, 248)
            self.bg_bottom = QColor(241, 245, 249, 252)
            self.tag_label.setStyleSheet(f"color: {C.get('text_dim', '#475569')}; background: transparent; border: none;")
            self.main_label.setStyleSheet(f"color: {C.get('text', '#0f172a')}; background: transparent; border: none;")
        else:
            r1, g1, b1 = theme.hex_to_rgb(card)
            r2, g2, b2 = theme.hex_to_rgb(bg)
            self.bg_top = QColor(r1, g1, b1, 235)
            self.bg_bottom = QColor(r2, g2, b2, 248)
            self.tag_label.setStyleSheet(f"color: {C.get('text_dim', '#94a3b8')}; background: transparent; border: none;")
            self.main_label.setStyleSheet(f"color: {C.get('text', '#f8fafc')}; background: transparent; border: none;")
        self.update()

    def set_message(self, message):
        msg = str(message).strip()
        green_hex = self.colors.get("green", "#34d399")
        red_hex = self.colors.get("red", "#f87171")
        accent_hex = self.colors.get("accent", "#7c5cfc")
        text_hex = self.colors.get("text", "#f8fafc" if not self.is_light else "#0f172a")
        
        if " -> " in msg and msg.startswith("["):
            parts = msg.split(" -> ", 1)
            self.tag_label.setText(parts[0].strip())
            self.tag_label.setStyleSheet(f"color: {accent_hex}; font-weight: 700; background: transparent; border: none;")
            self.tag_label.show()
            self.main_label.setText(parts[1].strip())
            self.main_label.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
            self.main_label.setStyleSheet(f"color: {text_hex}; background: transparent; border: none;")
            self.indicator_color = QColor(accent_hex)
        elif ": " in msg:
            parts = msg.split(": ", 1)
            prefix = parts[0].strip().upper()
            val = parts[1].strip()
            self.tag_label.setText(prefix)
            self.tag_label.show()
            self.main_label.setText(val)
            self.main_label.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
            
            upper_val = val.upper()
            if upper_val in ("ON", "AÇIK", "TRUE", "ENABLED"):
                self.main_label.setStyleSheet(f"color: {green_hex}; background: transparent; border: none;")
                self.indicator_color = QColor(green_hex)
            elif upper_val in ("OFF", "KAPALI", "FALSE", "DISABLED"):
                self.main_label.setStyleSheet(f"color: {red_hex}; background: transparent; border: none;")
                self.indicator_color = QColor(red_hex)
            else:
                self.main_label.setStyleSheet(f"color: {text_hex}; background: transparent; border: none;")
                self.indicator_color = QColor(accent_hex)
        else:
            self.tag_label.hide()
            self.main_label.setText(msg)
            self.main_label.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
            lower_msg = msg.lower()
            if any(w in lower_msg for w in ("saved", "kaydedildi", "✓", "copied", "kopyalandı", "açık")):
                self.indicator_color = QColor(green_hex)
            elif any(w in lower_msg for w in ("cancelled", "iptal", "hata", "error", "kapalı")):
                self.indicator_color = QColor(red_hex)
            else:
                self.indicator_color = QColor(accent_hex)
            self.main_label.setStyleSheet(f"color: {text_hex}; background: transparent; border: none;")
        self.tag_label.adjustSize()
        self.main_label.adjustSize()
        self.content_layout.invalidate()
        self.layout.invalidate()
        self.content_layout.activate()
        self.layout.activate()
        self.updateGeometry()
        self.adjustSize()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        r = 13.0
        
        # 1. Background gradient
        bg_grad = QLinearGradient(0, 0, rect.width(), rect.height())
        bg_grad.setColorAt(0.0, self.bg_top)
        bg_grad.setColorAt(1.0, self.bg_bottom)
        painter.setBrush(QBrush(bg_grad))
        
        # 2. Border gradient
        border_grad = QLinearGradient(0, 0, rect.width(), rect.height())
        border_grad.setColorAt(0.0, self.border_start)
        border_grad.setColorAt(1.0, self.border_end)
        pen = QPen(QBrush(border_grad), 1.8)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, r, r)
        
        # 3. Glowing indicator pill on left
        ind_rect = QRectF(rect.x() + 8, rect.y() + 8, 4.0, rect.height() - 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(self.indicator_color))
        painter.drawRoundedRect(ind_rect, 2.0, 2.0)

class OverlayNotification(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(14, 14, 14, 14)
        
        self.card = NotificationCard(self)
        self.layout.addWidget(self.card)

        self._is_fading_out = False
        self._shadow_alpha = 165
        
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide_overlay)
        
        # Smooth Opacity Animations
        self.anim_fade_in = QPropertyAnimation(self, b"windowOpacity")
        self.anim_fade_in.setDuration(160)
        self.anim_fade_in.setStartValue(0.0)
        self.anim_fade_in.setEndValue(1.0)
        self.anim_fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        self.anim_fade_out = QPropertyAnimation(self, b"windowOpacity")
        self.anim_fade_out.setDuration(220)
        self.anim_fade_out.setStartValue(1.0)
        self.anim_fade_out.setEndValue(0.0)
        self.anim_fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self.anim_fade_out.finished.connect(self._on_fade_out_finished)
        
        self.apply_theme()

    def paintEvent(self, event):
        # Paint soft drop shadow directly to avoid QGraphicsDropShadowEffect pixmap caching.
        card_rect = QRectF(self.card.geometry())
        if card_rect.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        steps = 6
        base_alpha = self._shadow_alpha * 0.22
        for i in range(steps, 0, -1):
            spread = i * 1.4
            alpha = int(base_alpha * (1.0 - (i - 1) / steps) * 0.55)
            if alpha <= 0:
                continue
            shadow_rect = card_rect.adjusted(-spread, -spread + 3.0, spread, spread + 4.0)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(shadow_rect, 13.0 + spread * 0.4, 13.0 + spread * 0.4)
        
    def apply_theme(self, C=None):
        if not C:
            branch = getattr(state, "theme_branch", "dark")
            preset = getattr(state, "theme_preset", "default_dark")
            custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
            C = theme.get_resolved_theme(branch, preset, custom_map)
            
        branch = getattr(state, "theme_branch", "dark")
        is_light = (branch == "light")
        self.card.set_theme_colors(C, is_light=is_light)
        self._shadow_alpha = 90 if is_light else 165
        self.update()
            
    def show_message(self, message, duration_s=None):
        if duration_s is None:
            duration_s = float(getattr(state, "notification_overlay_delay", 1.5))

        self.hide_timer.stop()
        self.anim_fade_in.stop()
        self.anim_fade_out.stop()
        self._is_fading_out = False

        was_visible = self.isVisible()
        self.card.set_message(message)
        self.layout.invalidate()
        self.layout.activate()
        self.updateGeometry()
        self.resize(self.sizeHint())
        self.move(45, 45)

        if not was_visible:
            self.setWindowOpacity(0.0)
            self.show()
            try:
                hwnd = int(self.winId())
                ctypes.windll.user32.ShowWindow(hwnd, 8)
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                self.raise_()
            except Exception:
                hwnd = None
            self.anim_fade_in.setStartValue(0.0)
            self.anim_fade_in.setEndValue(1.0)
            self.anim_fade_in.start()
        else:
            curr_opacity = self.windowOpacity()
            if curr_opacity < 0.99:
                self.anim_fade_in.setStartValue(curr_opacity)
                self.anim_fade_in.setEndValue(1.0)
                self.anim_fade_in.start()
            else:
                self.setWindowOpacity(1.0)
            try:
                hwnd = int(self.winId())
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                self.raise_()
            except Exception:
                hwnd = None

        self.card.repaint()
        self.repaint()
        try:
            if hwnd:
                ctypes.windll.user32.UpdateWindow(hwnd)
        except Exception:
            pass

        self.hide_timer.start(max(100, int(float(duration_s) * 1000)))
        
    def hide_overlay(self):
        self._is_fading_out = True
        self.anim_fade_in.stop()
        self.anim_fade_out.stop()
        self.anim_fade_out.setStartValue(self.windowOpacity())
        self.anim_fade_out.setEndValue(0.0)
        self.anim_fade_out.start()
        
    def _on_fade_out_finished(self):
        if not self._is_fading_out:
            return
        self._is_fading_out = False
        super().hide()
        import state
        state.box_refresh_active = False

class MARGINS(ctypes.Structure):
    _fields_ = [
        ('cxLeftWidth', ctypes.c_int),
        ('cxRightWidth', ctypes.c_int),
        ('cyTopHeight', ctypes.c_int),
        ('cyBottomHeight', ctypes.c_int)
    ]

_DEFAULT_COLOR_KEY = 254 | (1 << 8) | (254 << 16)  # 0x00FE01FE Magenta


def _configure_layered_overlay_window(hwnd, click_through=True, color_key=_DEFAULT_COLOR_KEY, alpha=0):
    """Applies DWM frame extension, layered colorkey style, and capture exclusion."""
    margins = MARGINS(-1, -1, -1, -1)
    ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
    if click_through:
        new_style = ex_style | 0x80000 | 0x20
    else:
        new_style = (ex_style | 0x80000) & ~0x20
    ctypes.windll.user32.SetWindowLongW(hwnd, -20, new_style)
    ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, color_key, alpha, 3)
    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
    except Exception:
        pass


def _present_layered_widget(widget, label, pixmap, x, y, w, h, color_key=_DEFAULT_COLOR_KEY, click_through=True, force_setup=False):
    """
    Presents a colorkey-layered QWidget without flashing any stale DWM buffer.
    Keeps window alpha at 0 while showing/resizing until UpdateWindow finishes painting.
    """
    x, y, w, h = int(x), int(y), int(w), int(h)
    was_hidden = not widget.isVisible()
    geom = widget.geometry()
    geom_changed = (geom.x() != x or geom.y() != y or geom.width() != w or geom.height() != h)
    reveal_masked = was_hidden or geom_changed or force_setup

    try:
        hwnd = int(widget.winId())
        if force_setup:
            # Start at alpha=0 on initial or style-changed setup to keep unpainted surfaces hidden
            _configure_layered_overlay_window(
                hwnd,
                click_through=click_through,
                color_key=color_key,
                alpha=0 if reveal_masked else 255,
            )
            widget._flags_set = True
        elif reveal_masked and getattr(widget, "_flags_set", False):
            ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, color_key, 0, 3)
    except Exception:
        hwnd = None

    widget.setGeometry(x, y, w, h)
    label.setGeometry(0, 0, w, h)
    label.setPixmap(pixmap)

    if was_hidden:
        QWidget.show(widget)

    try:
        label.repaint()
        widget.repaint()
        if hwnd is not None:
            ctypes.windll.user32.UpdateWindow(hwnd)
            # Reposition topmost without SWP_SHOWWINDOW (0x0040) so painted pixels appear atomically
            ctypes.windll.user32.SetWindowPos(hwnd, -1, x, y, w, h, 0x0010)
            if reveal_masked:
                ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, color_key, 255, 3)
    except Exception:
        pass


def _pil_to_colorkey_pixmap(img_pil, trans_color="#fe01fe", is_box=False):
    """Converts a PIL image into a QPixmap masked cleanly for #fe01fe colorkey blending."""
    from PIL import Image
    from PIL.ImageQt import ImageQt

    if hasattr(img_pil, 'mode') and img_pil.mode == 'RGBA':
        bg = Image.new("RGB", img_pil.size, (254, 1, 254))
        alpha_mask = img_pil.split()[3]
        if is_box and getattr(state, "live_sub_bg_mode", "Semi-Transparent") == "None":
            binary_mask = alpha_mask.point(lambda p: 255 if p > 128 else 0)
            bg.paste(img_pil, mask=binary_mask)
        else:
            threshold = 0 if is_box else 128
            binary_mask = alpha_mask.point(lambda p: 255 if p > threshold else 0)
            bg.paste(img_pil.convert("RGB"), mask=binary_mask)
        qimg = ImageQt(bg).copy()
    else:
        qimg = ImageQt(img_pil).copy()
        if qimg.format() != QImage.Format_ARGB32:
            qimg = qimg.convertToFormat(QImage.Format_ARGB32)
        if trans_color and hasattr(img_pil, 'mode') and img_pil.mode != 'RGBA':
            mask = qimg.createMaskFromColor(QColor(trans_color).rgb(), Qt.MaskMode.MaskOutColor)
            qimg.setAlphaChannel(mask)
    return QPixmap.fromImage(qimg)


def _hide_layered_widget(widget, label, color_key=_DEFAULT_COLOR_KEY):
    """Masks alpha to 0 and clears the backing pixmap cleanly before hiding."""
    try:
        hwnd = int(widget.winId()) if getattr(widget, "_flags_set", False) else None
        if hwnd is not None:
            ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, color_key, 0, 3)
    except Exception:
        hwnd = None
    try:
        w, h = max(1, widget.width()), max(1, widget.height())
        blank = QPixmap(w, h)
        blank.fill(QColor(254, 1, 254))
        label.setPixmap(blank)
        if widget.isVisible():
            label.repaint()
            widget.repaint()
            if hwnd is not None:
                ctypes.windll.user32.UpdateWindow(hwnd)
    except Exception:
        pass
    QWidget.hide(widget)


class Output(QWidget):
    def __init__(self):
        super().__init__()
        # Initial flags (Frameless TopMost Tool)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("background-color: #fe01fe;")
        self.setMouseTracking(True)
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        self.label = QLabel(self)
        self.label.setStyleSheet("background-color: #fe01fe;")
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.label.setMouseTracking(True)
        self.layout.addWidget(self.label)
        
        self.lock_timer = QTimer(self)
        self.lock_timer.setSingleShot(True)
        self.lock_timer.timeout.connect(self.auto_lock)
        
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide_overlay)
        
        self.drag_mode = None
        self.drag_start_pos = QPoint()
        self.start_geom = []
        
        self._last_lock = None
        self._flags_set = False

    def reset_lock_timer(self, duration_ms=15000):
        self.lock_timer.start(duration_ms)
        
    def enable_edit_mode(self):
        state.region_lock = False
        import config
        config.save_config()
        self.update_window_flags()
        self.show_placeholder()
        self.reset_lock_timer(15000)
        log_sys("[INFO] [Live] Live box edit mode activated.")
        if state.overlay_instance:
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_edit_mode_on"), 3.0))

    def auto_lock(self):
        state.region_lock = True
        self.update_window_flags()
        self.lock_timer.stop()
        self.drag_mode = None
        self.setCursor(Qt.ArrowCursor)
        import config
        config.save_config()
        log_sys("[INFO] [LiveSub] Subtitle area locked & saved.")
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()
        if not getattr(state, "live_subtitle_mode", False):
            self.hide()
        if state.overlay_instance:
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_sub_locked"), 2.0))

    def mouseDoubleClickEvent(self, event):
        if not getattr(state, "region_lock", True):
            self.auto_lock()
            event.accept()

    def _get_hit_mode(self, pos):
        w = self.width()
        h = self.height()
        ex, ey = pos.x(), pos.y()
        c_margin = 35 # Corner radius
        e_margin = 12 # Edge thickness
        
        # Corners
        if ex >= w - c_margin and ey >= h - c_margin: return "resize_br"
        if ex <= c_margin and ey >= h - c_margin: return "resize_bl"
        if ex >= w - c_margin and ey <= c_margin: return "resize_tr"
        if ex <= c_margin and ey <= c_margin: return "resize_tl"
        
        # Edges
        if ey >= h - e_margin: return "resize_b"
        if ex >= w - e_margin: return "resize_r"
        if ey <= e_margin: return "resize_t"
        if ex <= e_margin: return "resize_l"
        
        return "move"

    def mousePressEvent(self, event):
        if getattr(state, "region_lock", True):
            return
        if event.button() == Qt.RightButton:
            self.auto_lock()
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self.reset_lock_timer(15000)
            self.drag_start_pos = event.globalPos()
            geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
            self.start_geom = list(geom)
            self.drag_mode = self._get_hit_mode(event.pos())
            event.accept()

    def mouseMoveEvent(self, event):
        if getattr(state, "region_lock", True):
            return
            
        # Update cursor when hovering
        if not self.drag_mode:
            hit = self._get_hit_mode(event.pos())
            if hit in ("resize_br", "resize_tl"): self.setCursor(Qt.SizeFDiagCursor)
            elif hit in ("resize_bl", "resize_tr"): self.setCursor(Qt.SizeBDiagCursor)
            elif hit in ("resize_b", "resize_t"): self.setCursor(Qt.SizeVerCursor)
            elif hit in ("resize_r", "resize_l"): self.setCursor(Qt.SizeHorCursor)
            else: self.setCursor(Qt.SizeAllCursor)
            return
            
        self.reset_lock_timer(15000)
        dx = event.globalPos().x() - self.drag_start_pos.x()
        dy = event.globalPos().y() - self.drag_start_pos.y()
        geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
        sx, sy, sw, sh = self.start_geom
        
        if self.drag_mode == "move":
            geom[0] = sx + dx
            geom[1] = sy + dy
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_br":
            geom[2] = max(180, sw + dx)
            geom[3] = max(60, sh + dy)
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_bl":
            nw = max(180, sw - dx)
            geom[0] = sx + (sw - nw)
            geom[2] = nw
            geom[3] = max(60, sh + dy)
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_tr":
            geom[2] = max(180, sw + dx)
            nh = max(60, sh - dy)
            geom[1] = sy + (sh - nh)
            geom[3] = nh
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_tl":
            nw = max(180, sw - dx)
            nh = max(60, sh - dy)
            geom[0] = sx + (sw - nw)
            geom[1] = sy + (sh - nh)
            geom[2] = nw
            geom[3] = nh
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_b":
            geom[3] = max(60, sh + dy)
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        elif self.drag_mode == "resize_r":
            geom[2] = max(180, sw + dx)
            self.setGeometry(geom[0], geom[1], geom[2], geom[3])
            
        self.show_placeholder()
        event.accept()

    def mouseReleaseEvent(self, event):
        if not self.drag_mode:
            return
        self.drag_mode = None
        self.reset_lock_timer(15000)
        import config
        config.save_config()
        import core.ocr_engine as ocr_eng
        ocr_eng.trigger_live_sub_redraw()
        event.accept()

    def update_window_flags(self):
        hwnd = self.winId()
        ex_style = ctypes.windll.user32.GetWindowLongW(int(hwnd), -20)
        
        current_lock = getattr(state, "region_lock", True)
        if current_lock:
            # Click-through (0x20 = WS_EX_TRANSPARENT)
            ctypes.windll.user32.SetWindowLongW(int(hwnd), -20, ex_style | 0x80000 | 0x20)
            self.setCursor(Qt.ArrowCursor)
        else:
            # Clickable & interactive
            ctypes.windll.user32.SetWindowLongW(int(hwnd), -20, (ex_style | 0x80000) & ~0x20)
            self.show_placeholder()

    def show_placeholder(self):
        geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
        w, h = geom[2], geom[3]
        
        pixmap = QPixmap(w, h)
        pixmap.fill(QColor(15, 17, 23, 240)) # Dark Charcoal with slight opacity
        
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Border
        cyan_col = QColor(0, 230, 255)
        painter.setPen(QPen(cyan_col, 2))
        painter.drawRoundedRect(1, 1, w - 2, h - 2, 8, 8)
        
        # 4 Corner brackets for resizing
        painter.setPen(QPen(QColor(255, 255, 255), 4))
        c_len = 20
        # Top-Left
        painter.drawLine(4, 4, 4 + c_len, 4)
        painter.drawLine(4, 4, 4, 4 + c_len)
        # Top-Right
        painter.drawLine(w - 4, 4, w - 4 - c_len, 4)
        painter.drawLine(w - 4, 4, w - 4, 4 + c_len)
        # Bottom-Left
        painter.drawLine(4, h - 4, 4 + c_len, h - 4)
        painter.drawLine(4, h - 4, 4, h - 4 - c_len)
        # Bottom-Right
        painter.drawLine(w - 4, h - 4, w - 4 - c_len, h - 4)
        painter.drawLine(w - 4, h - 4, w - 4, h - 4 - c_len)
        
        # Title text
        font_title = QFont("Segoe UI", 13, QFont.Weight.Bold)
        painter.setFont(font_title)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(QRect(0, 10, w, 26), Qt.AlignmentFlag.AlignCenter, tr("babil_sub_area"))
        
        # Subtitle Hint text
        font_sub = QFont("Segoe UI", 10, QFont.Weight.Medium)
        painter.setFont(font_sub)
        painter.setPen(cyan_col)
        painter.drawText(QRect(0, 38, w, h - 44), Qt.AlignmentFlag.AlignCenter, tr("babil_sub_drag_hint"))
        
        painter.end()
        
        _present_layered_widget(
            self,
            self.label,
            pixmap,
            geom[0],
            geom[1],
            w,
            h,
            click_through=False,
            force_setup=(not self._flags_set or self._last_lock is not False),
        )
        self._last_lock = False

    def show_img(self, img_pil, force_box=False, trans_color="#fe01fe", custom_geom=None):
        from PIL.ImageQt import ImageQt
        from PIL import Image
        
        is_live_inpaint = getattr(state, "live_inpaint_mode", False)
        is_luna_inpaint = (getattr(state, "lunahook_mode", False) or getattr(state, "textractor_mode", False)) and getattr(state, "lunahook_render_mode", "box") == "inpaint"
        is_box = False if is_luna_inpaint else (force_box or (not is_live_inpaint and (getattr(state, "live_subtitle_mode", False) or getattr(state, "is_box_translate", False) or not getattr(state, "use_cv2_inpaint", True))))
        
        # 1. Resolve target geometry
        if custom_geom is not None:
            tx, ty, tw, th = int(custom_geom[0]), int(custom_geom[1]), int(custom_geom[2]), int(custom_geom[3])
        elif is_box:
            geom = getattr(state, "live_sub_geom", [560, 800, 800, 120])
            tx, ty, tw, th = int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3])
        else:
            ocr_region = state.profiles.get(state.current_profile_id, {}).get("region")
            if not ocr_region: return
            tx = int(ocr_region[0])
            ty = int(ocr_region[1])
            tw = int(ocr_region[2] - ocr_region[0])
            th = int(ocr_region[3] - ocr_region[1])

        # 2. Convert image cleanly for colorkey overlay rendering
        pixmap = _pil_to_colorkey_pixmap(img_pil, trans_color=trans_color, is_box=is_box)
        
        # 3. Present atomically (alpha=0 until UpdateWindow finishes painting new frame)
        current_lock = getattr(state, "region_lock", True)
        need_setup = (not self._flags_set) or (is_box and self._last_lock != current_lock)
        click_through = bool(current_lock or not is_box)
        _present_layered_widget(
            self,
            self.label,
            pixmap,
            tx,
            ty,
            tw,
            th,
            color_key=_DEFAULT_COLOR_KEY,
            click_through=click_through,
            force_setup=need_setup,
        )
        if need_setup:
            self._last_lock = current_lock

        if state.auto_hide_enabled and not (getattr(state, "live_subtitle_mode", False) or getattr(state, "live_inpaint_mode", False)):
            self.hide_timer.start(int(state.auto_hide_delay * 1000))
        else:
            self.hide_timer.stop()
            
    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            margins = MARGINS(-1, -1, -1, -1)
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
        except Exception:
            pass

    def hide(self):
        if hasattr(state, "last_live_translation_data"):
            state.last_live_translation_data = None
        state.lunahook_inpaint_visible = False
        _hide_layered_widget(self, self.label)

    def hide_overlay(self):
        state.box_refresh_active = False
        if hasattr(state, "last_live_translation_data"):
            state.last_live_translation_data = None
        self.hide()
        
    def show(self, *args, **kwargs):
        if len(args) > 0 and not isinstance(args[0], bool):
            self.show_img(*args, **kwargs)
        else:
            super().show()
            try:
                hwnd = int(self.winId())
                margins = MARGINS(-1, -1, -1, -1)
                ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
                ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                if getattr(self, "_flags_set", False):
                    ctypes.windll.user32.UpdateWindow(hwnd)
                    ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, _DEFAULT_COLOR_KEY, 255, 3)
            except Exception:
                pass




class LiveInpaintOutput(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("background-color: #fe01fe;")
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        self.label = QLabel(self)
        self.label.setStyleSheet("background-color: #fe01fe;")
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.layout.addWidget(self.label)
        
        self._flags_set = False

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            margins = MARGINS(-1, -1, -1, -1)
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
        except Exception:
            pass

    def show_img(self, img_pil, x, y, w, h, trans_color="#fe01fe"):
        pixmap = _pil_to_colorkey_pixmap(img_pil, trans_color=trans_color, is_box=False)
        _present_layered_widget(
            self,
            self.label,
            pixmap,
            x,
            y,
            w,
            h,
            color_key=_DEFAULT_COLOR_KEY,
            click_through=True,
            force_setup=(not self._flags_set),
        )

    def hide(self):
        _hide_layered_widget(self, self.label)

    def hide_overlay(self):
        self.hide()

    def show(self, *args, **kwargs):
        if len(args) > 0 and not isinstance(args[0], bool):
            self.show_img(*args, **kwargs)
        else:
            super().show()
            try:
                hwnd = int(self.winId())
                margins = MARGINS(-1, -1, -1, -1)
                ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
                ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                if getattr(self, "_flags_set", False):
                    ctypes.windll.user32.UpdateWindow(hwnd)
                    ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, _DEFAULT_COLOR_KEY, 255, 3)
            except Exception:
                pass


class LunaHookOutput(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self.setMouseTracking(True)

        self.lock_timer = QTimer(self)
        self.lock_timer.setSingleShot(True)
        self.lock_timer.timeout.connect(self.auto_lock)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide_overlay)

        self.is_edit_mode = False
        self.current_text = ""
        self.drag_mode = None
        self.drag_start_pos = QPoint()
        self.start_geom = []
        self._flags_set = False

    def reset_lock_timer(self, duration_ms=15000):
        self.lock_timer.start(duration_ms)

    def enable_edit_mode(self):
        self.is_edit_mode = True
        self.update_window_flags()
        geom = getattr(state, "lunahook_box_geom", [560, 800, 800, 130])
        self.setGeometry(int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3]))
        self.show()
        self.update()
        self.reset_lock_timer(15000)
        log_sys("[INFO] [LunaHook] LunaHook subtitle box edit mode activated.")
        if state.overlay_instance:
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_edit_mode_on"), 3.0))

    def auto_lock(self):
        self.is_edit_mode = False
        self.update_window_flags()
        self.lock_timer.stop()
        self.drag_mode = None
        self.setCursor(Qt.ArrowCursor)
        import config
        config.save_config()
        log_sys("[INFO] [LunaHook] LunaHook subtitle box locked & saved.")
        if state.overlay_instance:
            state.ui_queue.put(lambda: state.overlay_instance.show_message(tr("msg_sub_locked"), 2.0))
        if self.current_text:
            self.update()
        else:
            self.hide()

    def update_window_flags(self):
        try:
            hwnd = int(self.winId())
            margins = MARGINS(-1, -1, -1, -1)
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
            ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            if not self.is_edit_mode:
                # Click-through: WS_EX_TRANSPARENT (0x20)
                ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x80000 | 0x20)
                self.setCursor(Qt.ArrowCursor)
            else:
                # Interactive for drag/resize
                ctypes.windll.user32.SetWindowLongW(hwnd, -20, (ex_style | 0x80000) & ~0x20)
            try:
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
            except Exception:
                pass
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self.update_window_flags()

    def show_text(self, text):
        if not text or not text.strip():
            self.hide_overlay()
            return
        self.is_edit_mode = False
        self.current_text = text.strip()
        geom = getattr(state, "lunahook_box_geom", [560, 800, 800, 130])
        tx, ty, tw, th = int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3])
        self.setGeometry(tx, ty, tw, th)
        self.update_window_flags()

        # Synchronously repaint text buffer before displaying window
        try:
            self.repaint()
        except Exception:
            pass

        try:
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowPos(hwnd, -1, tx, ty, tw, th, 0x0050)
        except Exception:
            pass
        self.show()
        self.update()

        if getattr(state, "auto_hide_enabled", False):
            self.hide_timer.start(int(getattr(state, "auto_hide_delay", 3.0) * 1000))
        else:
            self.hide_timer.stop()

    def hide(self):
        self.current_text = ""
        try:
            self.update()
        except Exception:
            pass
        state.lunahook_box_visible = False
        super().hide()

    def hide_overlay(self):
        self.current_text = ""
        try:
            self.update()
        except Exception:
            pass
        state.lunahook_box_visible = False
        self.hide()

    def _get_hit_mode(self, pos):
        w = self.width()
        h = self.height()
        ex, ey = pos.x(), pos.y()
        c_margin = 35
        e_margin = 12
        if ex >= w - c_margin and ey >= h - c_margin: return "resize_br"
        if ex <= c_margin and ey >= h - c_margin: return "resize_bl"
        if ex >= w - c_margin and ey <= c_margin: return "resize_tr"
        if ex <= c_margin and ey <= c_margin: return "resize_tl"
        if ey >= h - e_margin: return "resize_b"
        if ex >= w - e_margin: return "resize_r"
        if ey <= e_margin: return "resize_t"
        if ex <= e_margin: return "resize_l"
        return "move"

    def mouseDoubleClickEvent(self, event):
        if self.is_edit_mode:
            self.auto_lock()
            event.accept()

    def mousePressEvent(self, event):
        if not self.is_edit_mode:
            return
        if event.button() == Qt.RightButton:
            self.auto_lock()
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self.reset_lock_timer(15000)
            self.drag_start_pos = event.globalPos()
            geom = getattr(state, "lunahook_box_geom", [560, 800, 800, 130])
            self.start_geom = list(geom)
            self.drag_mode = self._get_hit_mode(event.pos())
            event.accept()

    def mouseMoveEvent(self, event):
        if not self.is_edit_mode:
            return
        if not self.drag_mode:
            hit = self._get_hit_mode(event.pos())
            if hit in ("resize_br", "resize_tl"): self.setCursor(Qt.SizeFDiagCursor)
            elif hit in ("resize_bl", "resize_tr"): self.setCursor(Qt.SizeBDiagCursor)
            elif hit in ("resize_b", "resize_t"): self.setCursor(Qt.SizeVerCursor)
            elif hit in ("resize_r", "resize_l"): self.setCursor(Qt.SizeHorCursor)
            else: self.setCursor(Qt.SizeAllCursor)
            return

        self.reset_lock_timer(15000)
        dx = event.globalPos().x() - self.drag_start_pos.x()
        dy = event.globalPos().y() - self.drag_start_pos.y()
        geom = getattr(state, "lunahook_box_geom", [560, 800, 800, 130])
        sx, sy, sw, sh = self.start_geom

        if self.drag_mode == "move":
            geom[0] = sx + dx
            geom[1] = sy + dy
        elif self.drag_mode == "resize_br":
            geom[2] = max(200, sw + dx)
            geom[3] = max(60, sh + dy)
        elif self.drag_mode == "resize_bl":
            nw = max(200, sw - dx)
            geom[0] = sx + (sw - nw)
            geom[2] = nw
            geom[3] = max(60, sh + dy)
        elif self.drag_mode == "resize_tr":
            geom[2] = max(200, sw + dx)
            nh = max(60, sh - dy)
            geom[1] = sy + (sh - nh)
            geom[3] = nh
        elif self.drag_mode == "resize_tl":
            nw = max(200, sw - dx)
            nh = max(60, sh - dy)
            geom[0] = sx + (sw - nw)
            geom[1] = sy + (sh - nh)
            geom[2] = nw
            geom[3] = nh
        elif self.drag_mode == "resize_b":
            geom[3] = max(60, sh + dy)
        elif self.drag_mode == "resize_r":
            geom[2] = max(200, sw + dx)

        self.setGeometry(geom[0], geom[1], geom[2], geom[3])
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if not self.drag_mode:
            return
        self.drag_mode = None
        self.reset_lock_timer(15000)
        import config
        config.save_config()
        self.update()
        event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        w, h = self.width(), self.height()

        if self.is_edit_mode:
            # Edit mode placeholder box
            bg_brush = QBrush(QColor(15, 17, 26, 235))
            p.setBrush(bg_brush)
            border_pen = QPen(QColor(0, 230, 255, 230), 2)
            p.setPen(border_pen)
            p.drawRoundedRect(2, 2, w - 4, h - 4, 12, 12)

            # Resize corner brackets
            p.setPen(QPen(QColor(255, 255, 255, 240), 4))
            c_len = 22
            p.drawLine(6, 6, 6 + c_len, 6)
            p.drawLine(6, 6, 6, 6 + c_len)
            p.drawLine(w - 6, 6, w - 6 - c_len, 6)
            p.drawLine(w - 6, 6, w - 6, 6 + c_len)
            p.drawLine(6, h - 6, 6 + c_len, h - 6)
            p.drawLine(6, h - 6, 6, h - 6 - c_len)
            p.drawLine(w - 6, h - 6, w - 6 - c_len, h - 6)
            p.drawLine(w - 6, h - 6, w - 6, h - 6 - c_len)

            font_t = QFont("Segoe UI", 13, QFont.Weight.Bold)
            p.setFont(font_t)
            p.setPen(QColor(0, 230, 255))
            p.drawText(QRect(0, 16, w, 28), Qt.AlignmentFlag.AlignCenter, "🌙 LunaHook Altyazı Alanı (Yarı Saydam)")

            font_s = QFont("Segoe UI", 10, QFont.Weight.Medium)
            p.setFont(font_s)
            p.setPen(QColor(220, 230, 245))
            p.drawText(QRect(0, 48, w, h - 56), Qt.AlignmentFlag.AlignCenter, "Taşımak için sürükleyin, köşelerden boyutlandırın.\nSabitlemek için çift tıklayın.")
            return

        if not self.current_text:
            return

        opacity_pct = getattr(state, "lunahook_box_opacity", 78)
        alpha = int(max(20, min(100, opacity_pct)) * 2.55)
        style = getattr(state, "lunahook_box_style", "Obsidian").lower()
        accent_hex = getattr(state, "lunahook_box_accent", "#00e5ff")

        def parse_hex_color(h, a=255):
            if not h or str(h).lower() in ["none", "transparent"]:
                return QColor(0, 0, 0, 0)
            try:
                qc = QColor(h)
                qc.setAlpha(a)
                return qc
            except Exception:
                return QColor(0, 230, 255, a)

        accent_color = parse_hex_color(accent_hex, min(240, int(alpha * 1.1)))

        # Render Background Style
        if "cyber" in style:
            # Cyber HUD: Dual Chamfered polygon
            cut = 14
            poly = QPolygonF([
                QPointF(cut, 0), QPointF(w - 1, 0),
                QPointF(w - 1, h - 1 - cut), QPointF(w - 1 - cut, h - 1),
                QPointF(0, h - 1), QPointF(0, cut)
            ])
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor(10, 24, 38, alpha))
            grad.setColorAt(1.0, QColor(6, 14, 24, alpha))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(accent_color, 1.5))
            p.drawPolygon(poly)
            # Tech accent lines
            p.setPen(QPen(accent_color, 2.5))
            p.drawLine(QPointF(0, cut), QPointF(cut, 0))
            p.drawLine(QPointF(w - 1, h - 1 - cut), QPointF(w - 1 - cut, h - 1))
            p.drawLine(QPointF(24, 0), QPointF(40, 0))
            p.drawLine(QPointF(w - 40, h - 1), QPointF(w - 24, h - 1))

        elif "twilight" in style:
            # Velvet Twilight: Amethyst aura pill/rounded
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor(38, 16, 52, alpha))
            grad.setColorAt(1.0, QColor(16, 10, 28, alpha))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(accent_color, 1.5))
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 16, 16)

        elif "cinematic" in style:
            # Cinematic Horizon: Widescreen bars top and bottom
            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0.0, QColor(8, 10, 16, alpha))
            grad.setColorAt(1.0, QColor(14, 18, 26, alpha))
            p.setBrush(QBrush(grad))
            p.setPen(Qt.NoPen)
            p.drawRect(QRectF(0, 0, w, h))
            if accent_color.alpha() > 0:
                p.setPen(QPen(accent_color, 2.5))
                p.drawLine(QPointF(0, 1), QPointF(w, 1))
                p.drawLine(QPointF(0, h - 1), QPointF(w, h - 1))

        elif "emerald" in style:
            # Aurora Emerald: Deep teal/emerald glass
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor(12, 34, 28, alpha))
            grad.setColorAt(1.0, QColor(6, 20, 16, alpha))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(accent_color, 1.5))
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 11, 11)

        elif "minimal" in style:
            # Minimal Pure Glass
            p.setBrush(QBrush(QColor(14, 16, 22, int(alpha * 0.85))))
            p.setPen(QPen(accent_color if accent_color.alpha() > 0 else QColor(255, 255, 255, 40), 1))
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)

        else:
            # Default: Frosted Obsidian
            grad = QLinearGradient(0, 0, 0, h)
            grad.setColorAt(0.0, QColor(22, 26, 36, alpha))
            grad.setColorAt(1.0, QColor(12, 14, 20, alpha))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(accent_color, 1.5))
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 12, 12)
            # Inset top light reflection line
            p.setPen(QPen(QColor(255, 255, 255, min(60, int(alpha * 0.35))), 1))
            p.drawLine(QPointF(14, 2), QPointF(w - 14, 2))

        # Typography rendering
        font_size = getattr(state, "lunahook_box_font_size", 22)
        font_family = getattr(state, "text_font_family", "Default")
        if not font_family or font_family == "Default":
            font = QFont("Segoe UI")
        else:
            font = QFont(font_family)
        font.setPixelSize(font_size)
        font.setBold(getattr(state, "text_font_bold", False))
        font.setStyleStrategy(QFont.PreferAntialias)
        p.setFont(font)

        # Word wrap calculation
        pad_x = 24
        pad_y = 12
        avail_w = max(50, w - (pad_x * 2))
        avail_h = max(20, h - (pad_y * 2))

        fm = p.fontMetrics()
        words = self.current_text.split()
        wrapped_lines = []

        while font_size >= 12:
            font.setPixelSize(font_size)
            p.setFont(font)
            fm = p.fontMetrics()
            wrapped_lines = []
            curr_line = []
            for word in words:
                test = (" ".join(curr_line + [word])) if curr_line else word
                if fm.horizontalAdvance(test) <= avail_w:
                    curr_line.append(word)
                else:
                    if curr_line:
                        wrapped_lines.append(" ".join(curr_line))
                        curr_line = [word]
                    else:
                        wrapped_lines.append(word)
            if curr_line:
                wrapped_lines.append(" ".join(curr_line))

            total_h = len(wrapped_lines) * (fm.height() + 4)
            if total_h > avail_h:
                font_size -= 1
            else:
                break

        total_text_h = len(wrapped_lines) * (fm.height() + 4)
        curr_y = max(pad_y + fm.ascent(), (h - total_text_h) / 2 + fm.ascent())
        mid_x = w / 2

        # Text colors & strokes
        col_name = str(getattr(state, "lunahook_box_text_color", "White")).lower()
        color_map = {
            "white": QColor(255, 255, 255),
            "yellow": QColor(255, 230, 80),
            "cyan": QColor(0, 240, 255),
            "green": QColor(70, 245, 120),
            "red": QColor(255, 80, 95),
            "orange": QColor(255, 160, 50)
        }
        fill_qcolor = color_map.get(col_name, None)
        if fill_qcolor is None or col_name == "white":
            trans_c = getattr(state, "trans_text_color", "#ffffff")
            try:
                qc = QColor(trans_c)
                if qc.isValid():
                    fill_qcolor = qc
                else:
                    fill_qcolor = QColor(255, 255, 255)
            except Exception:
                fill_qcolor = QColor(255, 255, 255)
        fill_brush = QBrush(fill_qcolor)
        stroke_enabled = getattr(state, "lunahook_box_font_stroke", True) and getattr(state, "trans_font_stroke", True)
        stroke_w = max(1.0, float(getattr(state, "trans_stroke_width", 2)))
        stroke_c = getattr(state, "trans_stroke_color", "#050508")
        try:
            stroke_qcolor = QColor(stroke_c)
            if not stroke_qcolor.isValid(): stroke_qcolor = QColor(5, 5, 8, 250)
        except Exception:
            stroke_qcolor = QColor(5, 5, 8, 250)

        pen_stroke = QPen(stroke_qcolor, stroke_w + 1.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        pen_shadow = QPen(QColor(0, 0, 0, 225), stroke_w + 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        for line in wrapped_lines:
            lw = fm.horizontalAdvance(line)
            line_x = mid_x - (lw / 2)

            path = QPainterPath()
            path.addText(line_x, curr_y, font, line)

            # Drop shadow
            if stroke_enabled:
                p.save()
                p.translate(1, 2)
                p.strokePath(path, pen_shadow)
                p.restore()
                p.strokePath(path, pen_stroke)

            p.fillPath(path, fill_brush)
            curr_y += fm.height() + 4

