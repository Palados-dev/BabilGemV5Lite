# -*- coding: utf-8 -*-
"""
Tower of Babel - Luna Game Drop Zone Component
Provides drag-and-drop target for selecting and clearing executable files.
"""

import os
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QSizePolicy
)
import theme
from locales import tr
from ui.styles import get_current_theme_colors


class LunaGameDropZone(QFrame):
    """Interactive drag-and-drop zone for launching games with LunaHook/Textractor."""

    fileDropped = Signal(str)
    clicked = Signal()
    cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LunaGameDropZone")
        self.setAcceptDrops(True)
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self._is_drag_over = False
        self._exe_name = ""
        self._exe_path = ""
        self._arch = ""

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(8)

        self.icon_lbl = QLabel("🎯")
        self.icon_lbl.setStyleSheet("font-size: 18px; background: transparent; border: none;")
        layout.addWidget(self.icon_lbl)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(1)

        self.title_lbl = QLabel(tr("lunahook_drop_title"))
        self.title_lbl.setStyleSheet("font-weight: bold; font-size: 11px; background: transparent; border: none;")
        text_layout.addWidget(self.title_lbl)

        self.sub_lbl = QLabel(tr("lunahook_drop_sub"))
        self.sub_lbl.setStyleSheet("color: #888888; font-size: 9px; background: transparent; border: none;")
        text_layout.addWidget(self.sub_lbl)

        layout.addLayout(text_layout, 1)

        self.arch_badge = QLabel("")
        self.arch_badge.setStyleSheet(
            "padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold; "
            "background-color: #1e293b; border: 1px solid #334155; color: #38bdf8;"
        )
        self.arch_badge.hide()
        layout.addWidget(self.arch_badge)

        self.clear_btn = QPushButton("✕")
        self.clear_btn.setToolTip(tr("lunahook_clear_game"))
        self.clear_btn.setFixedSize(22, 22)
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background: rgba(239, 68, 68, 0.15);
                color: #f87171;
                border: 1px solid rgba(239, 68, 68, 0.35);
                border-radius: 11px;
                font-size: 11px;
                font-weight: bold;
                padding: 0;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.4);
                color: #ffffff;
            }
        """)
        self.clear_btn.clicked.connect(self._on_clear_clicked)
        self.clear_btn.hide()
        layout.addWidget(self.clear_btn)

        self._update_style()

    def sizeHint(self):
        return QSize(260, 54)

    def minimumSizeHint(self):
        return QSize(180, 54)

    def _update_style(self):
        tc = get_current_theme_colors()
        if self._is_drag_over:
            self.setStyleSheet(f"""
                #LunaGameDropZone {{
                    background-color: rgba(56, 189, 248, 0.15);
                    border: 2px dashed {tc.get('cyan', '#38bdf8')};
                    border-radius: 6px;
                }}
            """)
        elif self._exe_path:
            self.setStyleSheet(f"""
                #LunaGameDropZone {{
                    background-color: rgba(52, 211, 153, 0.08);
                    border: 1px solid {tc.get('green', '#34d399')};
                    border-radius: 6px;
                }}
                #LunaGameDropZone:hover {{
                    background-color: rgba(52, 211, 153, 0.14);
                }}
            """)
        else:
            self.setStyleSheet(f"""
                #LunaGameDropZone {{
                    background-color: {tc.get('input_bg', '#131722')};
                    border: 2px dashed {tc.get('accent', '#7c5cfc')};
                    border-radius: 6px;
                }}
                #LunaGameDropZone:hover {{
                    background-color: {tc.get('card', '#1a202c')};
                    border-color: {tc.get('cyan', '#38bdf8')};
                }}
            """)

    def _on_clear_clicked(self):
        self.set_game("")
        self.cleared.emit()

    def set_game(self, exe_path, arch=None):
        """Sets the active game executable and updates UI labels and badges."""
        if exe_path:
            self._exe_path = exe_path
            self._exe_name = os.path.basename(exe_path)
            self.icon_lbl.setText("🎮")
            self.title_lbl.setText(f"{tr('lunahook_lbl_selected_game')} {self._exe_name}")
            disp_path = exe_path if len(exe_path) <= 40 else exe_path[:16] + "..." + exe_path[-20:]
            self.sub_lbl.setText(disp_path)
            if arch:
                self._arch = arch
                self.arch_badge.setText(f"⚡ {arch}")
                self.arch_badge.show()
            else:
                self.arch_badge.hide()
            if hasattr(self, 'clear_btn'):
                self.clear_btn.show()
        else:
            self._exe_path = ""
            self._exe_name = ""
            self._arch = ""
            self.icon_lbl.setText("🎯")
            self.title_lbl.setText(tr("lunahook_drop_title"))
            self.sub_lbl.setText(tr("lunahook_drop_sub"))
            self.arch_badge.hide()
            if hasattr(self, 'clear_btn'):
                self.clear_btn.hide()
        self._update_style()

    def update_texts(self):
        """Refreshes translated header and sub-labels."""
        if not self._exe_path:
            self.title_lbl.setText(tr("lunahook_drop_title"))
            self.sub_lbl.setText(tr("lunahook_drop_sub"))
        else:
            self.title_lbl.setText(f"{tr('lunahook_lbl_selected_game')} {self._exe_name}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                f = url.toLocalFile().lower()
                if f.endswith('.exe') or f.endswith('.lnk'):
                    event.acceptProposedAction()
                    self._is_drag_over = True
                    self._update_style()
                    return
        event.ignore()

    def dragLeaveEvent(self, event):
        self._is_drag_over = False
        self._update_style()
        event.accept()

    def dropEvent(self, event):
        self._is_drag_over = False
        self._update_style()
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                f = url.toLocalFile()
                if f.lower().endswith('.exe') or f.lower().endswith('.lnk'):
                    event.acceptProposedAction()
                    self.fileDropped.emit(f)
                    return
        event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
