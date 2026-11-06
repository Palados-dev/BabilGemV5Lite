# -*- coding: utf-8 -*-
"""
Tower of Babel - Dialog and Region Selection Components
Provides confirmation modals, screen region selector overlays, and region persistence handlers.
"""

from PySide6 import QtCore
from PySide6.QtCore import Qt, QTimer, QRect
from PySide6.QtGui import QPainter, QPen, QColor, QColorConstants
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QApplication
)
import state
import config
from locales import tr
from ui.logger import log_sys
from ui.titlebar import CustomDialog
from ui.styles import get_current_theme_colors, get_qss


class RegionSelector(QWidget):
    """Fullscreen semi-transparent overlay allowing interactive bounding box selection."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setCursor(Qt.CrossCursor)
        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(screen)

        self.start_pos = None
        self.end_pos = None
        self.result = None
        self.show()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 80))

        if self.start_pos and self.end_pos:
            rect = QRect(self.start_pos, self.end_pos).normalized()
            painter.setCompositionMode(QPainter.CompositionMode_Clear)
            painter.fillRect(rect, Qt.transparent)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            painter.setPen(QPen(QColorConstants.Green, 2))
            painter.drawRect(rect)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.result = None
            self.close()
            return
        if event.button() == Qt.LeftButton:
            self.start_pos = event.globalPos()
            self.end_pos = self.start_pos
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.result = None
            self.close()

    def mouseMoveEvent(self, event):
        if self.start_pos:
            self.end_pos = event.globalPos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.start_pos:
            self.end_pos = event.globalPos()
            rect = QRect(self.start_pos, self.end_pos).normalized()
            if rect.width() >= 10 and rect.height() >= 10:
                self.result = (rect.left(), rect.top(), rect.right(), rect.bottom())
            self.close()


def select_region(_="OCR"):
    """Launches interactive region selector and blocks until area is chosen or cancelled."""
    selector = RegionSelector()
    loop = QtCore.QEventLoop()
    selector.destroyed.connect(loop.quit)
    loop.exec()
    return selector.result


def set_and_save_region():
    """Triggers region selection, saves coordinates to active profile, and resets OCR cache."""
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
    """
    Modern confirmation modal for safely deleting local GGUF models.
    Enforces a strict 5-second countdown timer before the delete button can be clicked.
    """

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
