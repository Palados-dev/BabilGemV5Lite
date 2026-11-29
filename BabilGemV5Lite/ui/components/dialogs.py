# -*- coding: utf-8 -*-
"""
Tower of Babel - Dialog and Region Selection Components
Provides confirmation modals, screen region selector overlays, and region persistence handlers.
"""

import ctypes
from ctypes import wintypes
import time
import numpy as np
from PySide6 import QtCore
from PySide6.QtCore import Qt, QTimer, QRect, QRectF
from PySide6.QtGui import (
    QPainter, QPainterPath, QPen, QColor, QImage, QPixmap, QFont, QCursor
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QApplication
)
import state
import config
from locales import tr
from ui.logger import log_sys
from ui.titlebar import CustomDialog
from ui.styles import get_current_theme_colors, get_qss
from core.capture import (
    capture_screen,
    _is_frame_blank,
    _is_babil_hwnd,
    is_d3d_exclusive_fullscreen,
    is_foreground_fullscreen,
    should_prefer_dxgi_for_foreground,
)

_WS_EX_NOACTIVATE = 0x08000000
_WS_EX_TOPMOST = 0x00000008
_WS_EX_TOOLWINDOW = 0x00000080
_GWL_EXSTYLE = -20
_WM_MOUSEACTIVATE = 0x0021
_MA_NOACTIVATE = 3
_SW_SHOWNOACTIVATE = 4
_SW_RESTORE = 9
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_MONITOR_DEFAULTTONEAREST = 2
_SHELL_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd"})

_region_selector_active = False
_region_selector_last_end = 0.0
_REGION_REOPEN_COOLDOWN_S = 0.45


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", ctypes.c_wchar * 32),
    ]


def _resolve_non_babil_foreground_hwnd():
    """Returns active foreground HWND if it is not a Babil or desktop shell window."""
    try:
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or not user32.IsWindow(fg):
            return 0
        if _is_babil_hwnd(fg):
            return 0
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(fg, buf, 256)
        if buf.value in _SHELL_CLASSES:
            return 0
        return int(fg)
    except Exception:
        return 0


def _get_monitor_info_for_window_or_cursor(prev_fg_hwnd=0):
    """
    Resolves (screen_geom, phys_rect, dpr) for the target window's monitor,
    falling back to the monitor under the mouse cursor or primary screen.
    """
    user32 = ctypes.windll.user32
    phys_rect = None
    device_name = None

    try:
        hmon = 0
        if prev_fg_hwnd and user32.IsWindow(prev_fg_hwnd):
            hmon = user32.MonitorFromWindow(prev_fg_hwnd, _MONITOR_DEFAULTTONEAREST)
        if not hmon:
            pt = _POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            hmon = user32.MonitorFromPoint(pt, _MONITOR_DEFAULTTONEAREST)
        if hmon:
            mi = _MONITORINFOEXW()
            mi.cbSize = ctypes.sizeof(_MONITORINFOEXW)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcMonitor
                phys_rect = (int(r.left), int(r.top), int(r.right), int(r.bottom))
                device_name = mi.szDevice
    except Exception:
        pass

    target_screen = None
    screens = QApplication.screens()
    if device_name:
        for sc in screens:
            if sc.name() == device_name:
                target_screen = sc
                break
    if target_screen is None:
        target_screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()

    screen_geom = target_screen.geometry()
    dpr = float(target_screen.devicePixelRatio() or 1.0)
    if phys_rect is None:
        px = int(round(screen_geom.x() * dpr))
        py = int(round(screen_geom.y() * dpr))
        pw = int(round(screen_geom.width() * dpr))
        ph = int(round(screen_geom.height() * dpr))
        phys_rect = (px, py, px + pw, py + ph)

    return screen_geom, phys_rect, dpr


class RegionSelector(QWidget):
    """Non-activating fullscreen overlay allowing interactive bounding box selection."""

    def __init__(self, screen_geom=None, phys_origin=(0, 0), dpr=1.0, snapshot_np=None):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setCursor(Qt.CrossCursor)

        if screen_geom is None:
            screen = QApplication.primaryScreen()
            screen_geom = screen.geometry()
            dpr = float(screen.devicePixelRatio() or 1.0)

        self._phys_origin = (int(phys_origin[0]), int(phys_origin[1]))
        self._dpr = float(dpr or 1.0)
        self._phys_size = (
            max(1, int(round(screen_geom.width() * self._dpr))),
            max(1, int(round(screen_geom.height() * self._dpr))),
        )

        self._bg_pixmap = None
        if snapshot_np is not None and not _is_frame_blank(snapshot_np):
            try:
                rgb = np.ascontiguousarray(snapshot_np[:, :, :3])
                sh, sw = rgb.shape[:2]
                qimg = QImage(rgb.data, sw, sh, sw * 3, QImage.Format_RGB888).copy()
                pix = QPixmap.fromImage(qimg)
                pix.setDevicePixelRatio(self._dpr)
                self._bg_pixmap = pix
            except Exception:
                self._bg_pixmap = None

        if self._bg_pixmap is None:
            self.setAttribute(Qt.WA_TranslucentBackground, True)

        self.setGeometry(screen_geom)

        self.start_pos = None
        self.end_pos = None
        self.result = None
        self._on_result_cb = None

        # Poll Escape asynchronously since WS_EX_NOACTIVATE prevents keyboard focus.
        try:
            self._esc_was_down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
        except Exception:
            self._esc_was_down = False
        self._esc_timer = QTimer(self)
        self._esc_timer.setInterval(25)
        self._esc_timer.timeout.connect(self._poll_escape)
        self._esc_timer.start()

        self._apply_noactivate_styles()
        self.show()
        self._present_noactivate()

    def _apply_noactivate_styles(self):
        """Enforces WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW on the native HWND."""
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            ex = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            new_ex = ex | _WS_EX_NOACTIVATE | _WS_EX_TOPMOST | _WS_EX_TOOLWINDOW
            if new_ex != ex:
                user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, new_ex)
        except Exception:
            pass

    def _present_noactivate(self):
        """Displays the overlay topmost without activating or stealing focus from games."""
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
            user32.SetWindowPos(
                hwnd,
                -1,  # HWND_TOPMOST
                self._phys_origin[0],
                self._phys_origin[1],
                self._phys_size[0],
                self._phys_size[1],
                _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
            )
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_noactivate_styles()
        self._present_noactivate()

    def nativeEvent(self, eventType, message):
        """Rejects mouse activation at the Win32 level to protect fullscreen games."""
        try:
            if bytes(eventType) == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == _WM_MOUSEACTIVATE:
                    return True, _MA_NOACTIVATE
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    def _poll_escape(self):
        try:
            is_down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
            if is_down and not self._esc_was_down:
                self.result = None
                self.close()
                return
            self._esc_was_down = is_down
        except Exception:
            pass

    def closeEvent(self, event):
        if hasattr(self, "_esc_timer") and self._esc_timer.isActive():
            self._esc_timer.stop()
        if callable(self._on_result_cb):
            try:
                self._on_result_cb(self.result)
            except Exception:
                pass
            self._on_result_cb = None
        super().closeEvent(event)

    def _local_point(self, event):
        if hasattr(event, "position"):
            return event.position().toPoint()
        return event.pos()

    def _local_rect_to_physical(self, rect):
        """Converts normalized widget-local QRect into clamped physical screen coordinates."""
        ox, oy = self._phys_origin
        pw, ph = self._phys_size
        lx1 = rect.left()
        ly1 = rect.top()
        lx2 = rect.left() + rect.width()
        ly2 = rect.top() + rect.height()
        px1 = ox + max(0, min(pw, int(round(lx1 * self._dpr))))
        py1 = oy + max(0, min(ph, int(round(ly1 * self._dpr))))
        px2 = ox + max(0, min(pw, int(round(lx2 * self._dpr))))
        py2 = oy + max(0, min(ph, int(round(ly2 * self._dpr))))
        return (px1, py1, px2, py2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        sel = None
        if self.start_pos is not None and self.end_pos is not None:
            sel = QRect(self.start_pos, self.end_pos).normalized()

        if self._bg_pixmap is not None:
            painter.drawPixmap(self.rect(), self._bg_pixmap)
            outer = QPainterPath()
            outer.addRect(QRectF(self.rect()))
            if sel is not None:
                inner = QPainterPath()
                inner.addRect(QRectF(sel))
                painter.fillPath(outer.subtracted(inner), QColor(0, 0, 0, 115))
            else:
                painter.fillPath(outer, QColor(0, 0, 0, 115))
        else:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 80))
            if sel is not None:
                painter.setCompositionMode(QPainter.CompositionMode_Clear)
                painter.fillRect(sel, Qt.transparent)
                painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

        if sel is not None:
            accent = QColor("#22c55e")
            painter.setPen(QPen(accent, 2))
            painter.drawRect(sel)

            phys_w = int(round(sel.width() * self._dpr))
            phys_h = int(round(sel.height() * self._dpr))
            dim_text = f"{phys_w} x {phys_h}"
            font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
            painter.setFont(font)
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(dim_text) + 14
            th = fm.height() + 8
            bx = max(8, min(self.width() - tw - 8, sel.left()))
            by = sel.top() - th - 6 if sel.top() >= th + 14 else min(self.height() - th - 8, sel.bottom() + 6)
            badge_rect = QRect(bx, by, tw, th)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(15, 17, 23, 220))
            painter.drawRoundedRect(badge_rect, 6, 6)
            painter.setPen(accent)
            painter.drawText(badge_rect, Qt.AlignCenter, dim_text)

        hint_text = "Drag to select  \u2022  Right-Click / ESC to cancel"
        hint_font = QFont("Segoe UI", 10, QFont.Weight.Medium)
        painter.setFont(hint_font)
        hfm = painter.fontMetrics()
        hw = hfm.horizontalAdvance(hint_text) + 24
        hh = hfm.height() + 10
        hx = max(8, (self.width() - hw) // 2)
        hint_rect = QRect(hx, 14, hw, hh)
        painter.setPen(QPen(QColor(255, 255, 255, 45), 1))
        painter.setBrush(QColor(15, 17, 23, 210))
        painter.drawRoundedRect(hint_rect, 8, 8)
        painter.setPen(QColor(241, 245, 249))
        painter.drawText(hint_rect, Qt.AlignCenter, hint_text)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.result = None
            self.close()
            return
        if event.button() == Qt.LeftButton:
            self.start_pos = self._local_point(event)
            self.end_pos = self.start_pos
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.result = None
            self.close()

    def mouseMoveEvent(self, event):
        if self.start_pos is not None:
            self.end_pos = self._local_point(event)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.start_pos is not None:
            self.end_pos = self._local_point(event)
            rect = QRect(self.start_pos, self.end_pos).normalized()
            if rect.width() >= 10 and rect.height() >= 10:
                self.result = self._local_rect_to_physical(rect)
            self.close()


def select_region(_="OCR"):
    """Launches interactive region selector and blocks until area is chosen or cancelled."""
    global _region_selector_active, _region_selector_last_end
    if _region_selector_active:
        return None

    _region_selector_active = True
    state._region_selecting = True
    user32 = ctypes.windll.user32
    prev_fg_hwnd = 0
    selected_result = [None]

    try:
        prev_fg_hwnd = _resolve_non_babil_foreground_hwnd()
        screen_geom, phys_rect, dpr = _get_monitor_info_for_window_or_cursor(prev_fg_hwnd)
        is_fs = is_d3d_exclusive_fullscreen() or is_foreground_fullscreen() or should_prefer_dxgi_for_foreground()
        snapshot_np = capture_screen(
            region=phys_rect,
            hide_overlays=True,
            restore_overlays=False,
            prefer_dxgi=is_fs,
        )

        selector = RegionSelector(
            screen_geom=screen_geom,
            phys_origin=(phys_rect[0], phys_rect[1]),
            dpr=dpr,
            snapshot_np=snapshot_np,
        )
        selector._on_result_cb = lambda res: selected_result.__setitem__(0, res)
        loop = QtCore.QEventLoop()
        selector.destroyed.connect(loop.quit)
        loop.exec()
        return selected_result[0]
    finally:
        _region_selector_last_end = time.monotonic()
        _region_selector_active = False
        state._region_selecting = False
        if prev_fg_hwnd:
            try:
                if user32.IsWindow(prev_fg_hwnd) and user32.IsIconic(prev_fg_hwnd):
                    user32.ShowWindow(prev_fg_hwnd, _SW_RESTORE)
                    user32.SetForegroundWindow(prev_fg_hwnd)
            except Exception:
                pass


def set_and_save_region():
    """Triggers region selection, saves coordinates to active profile, and resets OCR cache."""
    if _region_selector_active or (time.monotonic() - _region_selector_last_end) < _REGION_REOPEN_COOLDOWN_S:
        return
    new_region = select_region("OCR")
    if new_region:
        state.profiles[state.current_profile_id]["region"] = new_region
        config.save_config()
        from core.ocr_engine import reset_ocr_translation_caches
        reset_ocr_translation_caches()
        if getattr(state, "out_instance", None):
            state.ui_queue.put(lambda: state.out_instance.hide())
        log_sys(f"[INFO] [Region] New region saved: {new_region}")
        if getattr(state, "app_instance", None) and hasattr(state.app_instance, "refresh_dashboard"):
            state.ui_queue.put(lambda: state.app_instance.refresh_dashboard())
        if getattr(state, "overlay_instance", None):
            state.ui_queue.put(lambda: state.overlay_instance.show_message("Region Saved ✓"))
    else:
        if getattr(state, "overlay_instance", None):
            state.ui_queue.put(lambda: state.overlay_instance.show_message("Region Selection Cancelled"))


class ModelDeleteConfirmDialog(CustomDialog):
    """Confirmation modal for deleting local GGUF models with a 5-second delay timer."""

    def __init__(self, filename, filepath, filesize_str, parent=None):
        super().__init__(
            parent,
            title=tr("dialog_delete_model_title"),
            badge=tr("btn_delete_model"),
            show_min=False,
            show_max=False
        )
        self.filename = filename
        self.filepath = filepath
        self.filesize_str = filesize_str
        self.countdown = 5
        self.setFixedSize(480, 280)

        C = get_current_theme_colors()
        self.apply_dialog_theme(C, get_qss(C))

        layout = self.content_layout
        layout.setContentsMargins(20, 14, 20, 18)
        layout.setSpacing(10)

        # Header / Title row with warning
        hdr_lbl = QLabel(f"⚠️  {tr('dialog_delete_model_hdr')}")
        hdr_lbl.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {C.get('red', '#ff4d4f')}; background: transparent;")
        layout.addWidget(hdr_lbl)

        # Main prompt
        prompt_lbl = QLabel(tr("dialog_delete_model_msg", name=filename))
        prompt_lbl.setStyleSheet(f"font-size: 13px; color: {C['text']}; font-weight: 500; background: transparent;")
        prompt_lbl.setWordWrap(True)
        layout.addWidget(prompt_lbl)

        # Details box
        details_box = QFrame()
        details_box.setStyleSheet(f"background: {C.get('input_bg', '#1e1e1e')}; border: 1px solid {C['border']}; border-radius: 6px; padding: 6px 10px;")
        det_layout = QVBoxLayout(details_box)
        det_layout.setContentsMargins(8, 8, 8, 8)
        det_layout.setSpacing(4)

        path_lbl = QLabel(f"<b>{tr('dialog_delete_model_path')}:</b> <span style='color:{C['text_muted']}; font-size:11px;'>{filepath}</span>")
        path_lbl.setWordWrap(True)
        size_lbl = QLabel(f"<b>{tr('dialog_delete_model_size')}:</b> <span style='color:{C.get('accent', '#3b82f6')}; font-weight:bold;'>{filesize_str}</span>")
        det_layout.addWidget(path_lbl)
        det_layout.addWidget(size_lbl)
        layout.addWidget(details_box)

        # Warning alert
        warn_lbl = QLabel(f"⚠️ {tr('dialog_delete_model_warning')}")
        warn_lbl.setStyleSheet(f"color: {C.get('red', '#ff4d4f')}; font-size: 11px; font-weight: 600; background: transparent;")
        warn_lbl.setWordWrap(True)
        layout.addWidget(warn_lbl)

        layout.addStretch()

        # Button box: Cancel (active) & Delete (disabled for 5 seconds)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(12)
        btn_box.addStretch()

        self.cancel_btn = QPushButton(tr("btn_cancel"))
        self.cancel_btn.setStyleSheet(
            f"padding: 7px 18px; border-radius: 6px; font-size: 12px; font-weight: 600; "
            f"background-color: {C.get('input_bg', '#1e1e1e')}; border: 1px solid {C['border']}; color: {C['text']};"
        )
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(self.cancel_btn)

        self.confirm_btn = QPushButton(tr("btn_delete_countdown", sec=self.countdown))
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.setStyleSheet(
            f"padding: 7px 20px; border-radius: 6px; font-size: 12px; font-weight: bold; "
            f"background-color: {C.get('input_bg', '#1e1e1e')}; color: {C.get('text_muted', '#777777')}; border: 1px solid {C.get('border', '#333333')};"
        )
        self.confirm_btn.clicked.connect(self.accept)
        btn_box.addWidget(self.confirm_btn)

        layout.addLayout(btn_box)

        # 5-second safety timer
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()

    def _on_tick(self):
        self.countdown -= 1
        if self.countdown > 0:
            self.confirm_btn.setText(tr("btn_delete_countdown", sec=self.countdown))
        else:
            self.timer.stop()
            C = get_current_theme_colors()
            self.confirm_btn.setEnabled(True)
            self.confirm_btn.setText(tr("btn_delete_confirm"))
            self.confirm_btn.setStyleSheet(
                f"padding: 7px 20px; border-radius: 6px; font-size: 12px; font-weight: bold; "
                f"background-color: {C.get('red', '#ff4d4f')}; color: #ffffff; border: none;"
            )
            self.confirm_btn.setCursor(Qt.PointingHandCursor)
