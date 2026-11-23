# -*- coding: utf-8 -*-
import time
import os
import re
import html
import threading
import ctypes
import keyboard

import PySide6.QtCore as QtCore
from PySide6.QtCore import Qt, QTimer, QThread, Signal, Slot, QPoint, QRect, QEvent, QSize
from PySide6.QtGui import (
    QIcon, QFont, QColor, QPainter, QPen, QBrush, QImage, QPixmap, QCursor,
    QTextCursor, QTextCharFormat, QColorConstants, QFontDatabase, QPainterPath,
    QLinearGradient, QFontMetrics
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QLabel, QPushButton, QComboBox, QDoubleSpinBox,
    QScrollArea, QSlider, QCheckBox, QTextEdit, QStackedWidget,
    QGraphicsOpacityEffect, QFileDialog, QDialog, QGraphicsDropShadowEffect,
    QListWidget, QListWidgetItem, QColorDialog, QSpinBox, QLineEdit, QSizePolicy,
    QSizeGrip, QStyledItemDelegate, QStyleOptionComboBox, QStyle,
    QButtonGroup, QRadioButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QProgressBar
)

import state
import config
import theme
from locales import tr, STRINGS
from ui.logger import log_sys
from ui.overlays import OverlayNotification
from ui.titlebar import CustomTitleBar, CustomDialog
import core.input_sim as input_sim
import core.translation as trans_mod
from core.ocr_engine import process_translation_overlay, translate_now, toggle_ocr_engine
from ui.styles import (
    C, get_current_theme_colors, update_theme_colors, get_qss,
    colorize_log_line, generate_slider_safe_zone_qss
)
from ui.components import (
    BasePage, MinimapCanvas, FormatItemDelegate, FormatColorComboBox,
    get_format_colors, get_format_type_from_text, LunaGameDropZone,
    MouseWheelControlFilter, ModelDeleteConfirmDialog, RegionSelector,
    select_region, set_and_save_region,
    get_key_display_name, switch_profile_by_id, toggle_translation_engine,
    toggle_auto_hide, toggle_bg_clean, toggle_input_lock, toggle_auto_mode
)

"""
Tower of Babel - LogsPage
Logs and History page displaying system events, OCR scan records, and translation histories.
"""


class LogsPage(BasePage):
    """Logs and History page displaying system events, OCR scan records, and translation histories."""

    def __init__(self, main_window=None, parent=None):
        super().__init__(main_window=main_window, parent=parent)
        self._build_ui()

    def _build_ui(self):
        page = self
        layout = QGridLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)
        
        self.logs_title_lbl = QLabel(tr("logs_title"))
        self.logs_title_lbl.setObjectName("PageTitle")
        layout.addWidget(self.logs_title_lbl, 0, 0, 1, 3)
        
        # OCR Log
        self.card_ocr_log = self._card(page)
        hl1 = QHBoxLayout()
        self.lbl_ocr_title = QLabel(tr("lbl_ocr_logs", count=state.ocr_counter))
        self.lbl_ocr_title.setObjectName("LogOcrTitle")
        self.lbl_ocr_title.setCursor(Qt.PointingHandCursor)
        self.lbl_ocr_title.setToolTip(tr("ocr_history_tooltip"))
        self.lbl_ocr_title.mousePressEvent = lambda e: self.show_ocr_history_modal()
        self.btn_c1 = QPushButton(tr("btn_clear"))
        self.btn_c1.setObjectName("LogClearBtn")
        self.btn_c1.setFixedHeight(24)
        self.btn_c1.setMinimumWidth(64)
        self.btn_c1.setCursor(Qt.PointingHandCursor)
        self.btn_c1.clicked.connect(lambda: self.ocr_log.clear())
        hl1.addWidget(self.lbl_ocr_title)
        hl1.addStretch()
        hl1.addWidget(self.btn_c1)
        self.card_ocr_log.body_layout.addLayout(hl1)
        self.ocr_log = QTextEdit()
        self.ocr_log.setReadOnly(True)
        self.ocr_log.document().setMaximumBlockCount(400)
        txt_col = C.get("text", "#e2e8f0")
        border_col = C.get("border", "#1e293b")
        muted_col = C.get("text_muted", "#475569")
        cyan_col = C.get("cyan", "#5eead4")
        for ts, lines in getattr(self, "raw_ocr_logs", []):
            escaped_lines = [html.escape(l) for l in lines]
            content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
            entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {cyan_col}; font-size: 11px;">🔍</span> {content}</div>'
            self.ocr_log.append(entry)
        self.card_ocr_log.body_layout.addWidget(self.ocr_log)
        layout.addWidget(self.card_ocr_log, 1, 0)
        
        # Trans Log
        self.card_trans_log = self._card(page)
        hl2 = QHBoxLayout()
        self.lbl_trans_title = QLabel(tr("lbl_trans_logs", count=state.trans_counter))
        self.lbl_trans_title.setObjectName("LogTransTitle")
        self.lbl_trans_title.setCursor(Qt.PointingHandCursor)
        self.lbl_trans_title.setToolTip(tr("mod_trans_sub", count=state.trans_counter))
        self.lbl_trans_title.mousePressEvent = lambda e: self.show_trans_history_modal()
        self.btn_c2 = QPushButton(tr("btn_clear"))
        self.btn_c2.setObjectName("LogClearBtn")
        self.btn_c2.setFixedHeight(24)
        self.btn_c2.setMinimumWidth(64)
        self.btn_c2.setCursor(Qt.PointingHandCursor)
        self.btn_c2.clicked.connect(lambda: self.trans_log.clear())
        hl2.addWidget(self.lbl_trans_title)
        hl2.addStretch()
        hl2.addWidget(self.btn_c2)
        self.card_trans_log.body_layout.addLayout(hl2)
        
        self.trans_log = QTextEdit()
        self.trans_log.setReadOnly(True)
        self.trans_log.document().setMaximumBlockCount(400)
        green_col = C.get("green", "#34d399")
        for ts, lines in getattr(self, "raw_trans_logs", []):
            escaped_lines = [html.escape(l) for l in lines]
            content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
            entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {green_col}; font-size: 11px;">🌐</span> {content}</div>'
            self.trans_log.append(entry)
        self.card_trans_log.body_layout.addWidget(self.trans_log)
        layout.addWidget(self.card_trans_log, 1, 1)
        
        # System Log
        self.card_sys_log = self._card(page)
        hl3 = QHBoxLayout()
        self.lbl_sys_title = QLabel(tr("lbl_sys_logs"))
        self.lbl_sys_title.setObjectName("LogSysTitle")
        self.btn_c3 = QPushButton(tr("btn_clear"))
        self.btn_c3.setObjectName("LogClearBtn")
        self.btn_c3.setFixedHeight(24)
        self.btn_c3.setMinimumWidth(64)
        self.btn_c3.setCursor(Qt.PointingHandCursor)
        self.btn_c3.clicked.connect(lambda: self.sys_log.clear())
        hl3.addWidget(self.lbl_sys_title)
        hl3.addStretch()
        hl3.addWidget(self.btn_c3)
        self.card_sys_log.body_layout.addLayout(hl3)
        
        self.sys_log = QTextEdit()
        self.sys_log.setReadOnly(True)
        self.sys_log.document().setMaximumBlockCount(400)
        for line in getattr(self, "raw_sys_logs", []):
            fmt = colorize_log_line(line)
            if fmt:
                self.sys_log.append(fmt)
        self.card_sys_log.body_layout.addWidget(self.sys_log)
        layout.addWidget(self.card_sys_log, 1, 2)
        
        layout.setRowStretch(1, 1)

    def _build_logs(self):
        """Backward compatible alias for page setup."""
        return self

    def retranslate_ui(self):
        """Retranslates all text strings for LogsPage."""
        # 6. Logs Page
        if hasattr(self, "logs_title_lbl"): self.logs_title_lbl.setText(tr("logs_title"))
        if hasattr(self, "lbl_ocr_title"):
            self.lbl_ocr_title.setText(tr("lbl_ocr_logs", count=state.ocr_counter))
            self.lbl_ocr_title.setToolTip(tr("ocr_history_tooltip"))
        if hasattr(self, "btn_c1"):
            self.btn_c1.setText(tr("btn_clear"))
            self.btn_c1.setToolTip(tr("tt_logs_clear"))
        if hasattr(self, "lbl_trans_title"):
            self.lbl_trans_title.setText(tr("lbl_trans_logs", count=state.trans_counter))
            self.lbl_trans_title.setToolTip(tr("mod_trans_sub", count=state.trans_counter))
        if hasattr(self, "btn_c2"):
            self.btn_c2.setText(tr("btn_clear"))
            self.btn_c2.setToolTip(tr("tt_logs_clear"))
        if hasattr(self, "lbl_sys_title"): self.lbl_sys_title.setText(tr("lbl_sys_logs"))
        if hasattr(self, "btn_c3"):
            self.btn_c3.setText(tr("btn_clear"))
            self.btn_c3.setToolTip(tr("tt_logs_clear"))


    def apply_theme(self, theme_C=None):
        """Applies dynamic theme styling updates to LogsPage."""
        if theme_C is None and self.main_window is not None:
            return self.main_window.apply_theme()
        C = theme_C or get_current_theme_colors()
        pass

    def copy_log_item(self, item):
        raw_text = item.data(Qt.UserRole)
        if raw_text:
            QApplication.clipboard().setText(raw_text)
            
            # Deselect row item after copying
            lw = item.listWidget()
            if lw: lw.clearSelection()
            
            state.ui_queue.put(lambda: state.overlay_instance.show_message("Copied!"))

    def append_sys(self, text):
        if not text: return
        try:
            lines = text.splitlines()
            for line in lines:
                if not line.strip():
                    continue
                if not hasattr(self, "raw_sys_logs"):
                    self.raw_sys_logs = []
                self.raw_sys_logs.append(line)
                if len(self.raw_sys_logs) > 300:
                    self.raw_sys_logs.pop(0)
                formatted_html = colorize_log_line(line)
                if formatted_html:
                    if hasattr(self, 'dash_log') and self.dash_log:
                        try:
                            self.dash_log.append(formatted_html)
                            sb = self.dash_log.verticalScrollBar()
                            if sb: sb.setValue(sb.maximum())
                        except Exception: pass
                    if hasattr(self, 'sys_log') and self.sys_log:
                        try:
                            self.sys_log.append(formatted_html)
                            sb = self.sys_log.verticalScrollBar()
                            if sb: sb.setValue(sb.maximum())
                        except Exception: pass
        except Exception:
            pass

    def append_ocr(self, text):
        if not text: return
        try:
            from datetime import datetime
            ts = datetime.now().strftime("%H:%M:%S")
            lines = text.strip().splitlines()
            if not lines: return
            if not hasattr(self, "raw_ocr_logs"):
                self.raw_ocr_logs = []
            self.raw_ocr_logs.append((ts, lines))
            if len(self.raw_ocr_logs) > 300:
                self.raw_ocr_logs.pop(0)
            escaped_lines = [html.escape(l) for l in lines]
            txt_col = C.get("text", "#e2e8f0")
            border_col = C.get("border", "#1e293b")
            muted_col = C.get("text_muted", "#475569")
            cyan_col = C.get("cyan", "#5eead4")
            content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
            entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {cyan_col}; font-size: 11px;">🔍</span> {content}</div>'
            if hasattr(self, 'ocr_log') and self.ocr_log:
                try:
                    self.ocr_log.append(entry)
                    sb = self.ocr_log.verticalScrollBar()
                    if sb: sb.setValue(sb.maximum())
                except Exception: pass
        except Exception:
            pass

    def show_ocr_history_modal(self):
        if hasattr(self, 'ocr_history_dialog') and self.ocr_history_dialog and self.ocr_history_dialog.isVisible():
            if self.ocr_history_dialog.isMinimized():
                self.ocr_history_dialog.showNormal()
            self.ocr_history_dialog.raise_()
            self.ocr_history_dialog.activateWindow()
            return

        dialog = CustomDialog(self, title=tr("mod_ocr_title"), badge="v5.0 Lite", show_min=True, show_max=True)
        self.ocr_history_dialog = dialog
        dialog.setWindowTitle(tr("mod_ocr_title"))
        dialog.resize(600, 650)
        dialog.setMinimumSize(480, 480)
        dialog.apply_dialog_theme(C, get_qss())
        
        main_layout = dialog.content_layout
        
        # Header
        hdr_layout = QHBoxLayout()
        title_lbl = QLabel(tr("mod_ocr_title"))
        title_lbl.setStyleSheet(f"color: {C['cyan']}; font-weight: 700; font-size: 18px; letter-spacing: 0.5px; background: transparent;")
        hdr_layout.addWidget(title_lbl)
        hdr_layout.addStretch()
        main_layout.addLayout(hdr_layout)
        
        # Subtitle / Stats & Status Toast
        sub_layout = QHBoxLayout()
        self.ocr_modal_subtitle = QLabel(tr("mod_ocr_sub", count=len(state.ocr_history)))
        self.ocr_modal_subtitle.setStyleSheet(f"color: {C['text_dim']}; font-size: 12px; background: transparent;")
        sub_layout.addWidget(self.ocr_modal_subtitle)
        sub_layout.addStretch()
        
        self.ocr_modal_status = QLabel("")
        self.ocr_modal_status.setStyleSheet(f"color: {C['green']}; font-weight: 600; font-size: 12px; background: transparent;")
        sub_layout.addWidget(self.ocr_modal_status)
        main_layout.addLayout(sub_layout)
        
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {C['border']}; margin: 2px 0px;")
        main_layout.addWidget(sep)
        
        # Controls (Search & Action Buttons)
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(8)
        
        search_input = QLineEdit()
        search_input.setPlaceholderText(tr("ph_search_ocr"))
        search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {C['input_bg']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                padding: 6px 12px;
                color: {C['text']};
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border-color: {C['accent']};
            }}
        """)
        ctrl_layout.addWidget(search_input, 1)
        
        copy_all_btn = QPushButton(tr("btn_copy_all"))
        copy_all_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['card']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                color: {C['text']};
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {C['card_hover']};
                border-color: {C['accent']};
                color: {C['cyan']};
            }}
        """)
        def copy_all():
            if state.ocr_history:
                all_text = "\n\n".join([f"[{item['id']}] {item['text']}" for item in state.ocr_history])
                QApplication.clipboard().setText(all_text)
                self.ocr_modal_status.setText(tr("status_all_copied"))
                QTimer.singleShot(2500, lambda: self.ocr_modal_status.setText(""))
        copy_all_btn.clicked.connect(copy_all)
        ctrl_layout.addWidget(copy_all_btn)

        clear_btn = QPushButton(tr("btn_clear"))
        clear_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['card']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                color: {C['red']};
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {C['card_hover']};
                border-color: {C['red']};
            }}
        """)
        def clear_history():
            state.ocr_history.clear()
            state.ocr_counter = 0
            self.refresh_dashboard()
            dialog.refresh_history()
            self.ocr_modal_status.setText(tr("status_cleared"))
            QTimer.singleShot(2000, lambda: self.ocr_modal_status.setText(""))
        clear_btn.clicked.connect(clear_history)
        ctrl_layout.addWidget(clear_btn)
        
        main_layout.addLayout(ctrl_layout)

        # Scroll Area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(f"background-color: {C['bg']}; border: none;")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet(f"background-color: {C['bg']};")
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 4, 4, 4)
        scroll_layout.setSpacing(8)
        
        item_widgets = []

        def build_history_items():
            while scroll_layout.count():
                child = scroll_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            item_widgets.clear()
            
            self.ocr_modal_subtitle.setText(tr("mod_ocr_sub", count=len(state.ocr_history)))
            
            if not state.ocr_history:
                empty_lbl = QLabel(tr("empty_ocr_history"))
                empty_lbl.setAlignment(Qt.AlignCenter)
                empty_lbl.setStyleSheet(f"color: {C['text_dim']}; font-size: 13px; margin-top: 50px; background: transparent;")
                scroll_layout.addWidget(empty_lbl)
                scroll_layout.addStretch()
                return

            for item in state.ocr_history:
                item_id = item["id"]
                item_time = item.get("time", "")
                item_text = item.get("text", "")
                
                card = QFrame()
                card.setObjectName("Card")
                card.setCursor(Qt.PointingHandCursor)
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(12, 10, 12, 10)
                card_layout.setSpacing(6)
                
                header_row = QHBoxLayout()
                header_row.setContentsMargins(0, 0, 0, 0)
                
                badge = QLabel(f"#{item_id}")
                badge.setStyleSheet(f"background-color: {C['accent_dim']}; color: {C['cyan']}; font-weight: bold; font-size: 11px; border-radius: 4px; padding: 2px 8px;")
                header_row.addWidget(badge)
                
                if item_time:
                    time_lbl = QLabel(f"[{item_time}]")
                    time_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; background: transparent;")
                    header_row.addWidget(time_lbl)
                    
                header_row.addStretch()
                
                copy_lbl = QLabel(tr("lbl_copy"))
                copy_lbl.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; font-weight: 500; background: transparent;")
                header_row.addWidget(copy_lbl)
                
                card_layout.addLayout(header_row)
                
                body_lbl = QLabel(item_text)
                body_lbl.setWordWrap(True)
                body_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
                body_lbl.setStyleSheet(f"color: {C['text']}; font-size: 13px; line-height: 1.3; background: transparent;")
                card_layout.addWidget(body_lbl)
                
                def make_copy_handler(t_str, c_btn, idx):
                    def copy_action(event=None):
                        QApplication.clipboard().setText(t_str)
                        c_btn.setText(tr("lbl_copied"))
                        c_btn.setStyleSheet(f"color: {C['green']}; font-size: 11px; font-weight: bold; background: transparent;")
                        self.ocr_modal_status.setText(tr("status_item_copied", id=idx))
                        QTimer.singleShot(1500, lambda: (c_btn.setText(tr("lbl_copy")), c_btn.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; font-weight: 500; background: transparent;")))
                        QTimer.singleShot(2500, lambda: self.ocr_modal_status.setText(""))
                    return copy_action

                # Strip metadata tags so only clean translation text is copied
                clean_card_text = re.sub(r"^(?:\[LunaHook[^\]]*\]\s*)+(?:\[[^\]]+\]\s*)*", "", item_text, flags=re.IGNORECASE)
                clean_card_text = re.sub(r"\s*\[\d+(?:\.\d+)?s\]$", "", clean_card_text).strip() or item_text
                copy_fn = make_copy_handler(clean_card_text, copy_lbl, item_id)
                card.mousePressEvent = copy_fn
                
                scroll_layout.addWidget(card)
                item_widgets.append((card, item_text))

            scroll_layout.addStretch()
            if search_input.text():
                filter_scans(search_input.text())

        build_history_items()
        dialog.refresh_history = build_history_items
        
        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll, 1)
        
        def filter_scans(text):
            q = text.lower().strip()
            for card, text_str in item_widgets:
                if not q or q in text_str.lower():
                    card.show()
                else:
                    card.hide()
                    
        search_input.textChanged.connect(filter_scans)

        def apply_ocr_modal_theme(current_C):
            dialog.apply_dialog_theme(current_C, get_qss())
            title_lbl.setStyleSheet(f"color: {current_C['cyan']}; font-weight: 700; font-size: 18px; letter-spacing: 0.5px; background: transparent;")
            if hasattr(self, 'ocr_modal_subtitle') and self.ocr_modal_subtitle:
                self.ocr_modal_subtitle.setStyleSheet(f"color: {current_C['text_dim']}; font-size: 12px; background: transparent;")
            if hasattr(self, 'ocr_modal_status') and self.ocr_modal_status:
                self.ocr_modal_status.setStyleSheet(f"color: {current_C['green']}; font-weight: 600; font-size: 12px; background: transparent;")
            sep.setStyleSheet(f"background-color: {current_C['border']}; margin: 2px 0px;")
            scroll.setStyleSheet(f"background-color: {current_C['bg']}; border: none;")
            scroll_content.setStyleSheet(f"background-color: {current_C['bg']};")
            build_history_items()
        dialog.apply_theme = apply_ocr_modal_theme

        dialog.show()

    def show_trans_history_modal(self):
        if hasattr(self, 'trans_history_dialog') and self.trans_history_dialog and self.trans_history_dialog.isVisible():
            if self.trans_history_dialog.isMinimized():
                self.trans_history_dialog.showNormal()
            self.trans_history_dialog.raise_()
            self.trans_history_dialog.activateWindow()
            return

        dialog = CustomDialog(self, title=tr("mod_trans_title"), badge="v5.0 Lite", show_min=True, show_max=True)
        self.trans_history_dialog = dialog
        dialog.setWindowTitle(tr("mod_trans_title"))
        dialog.resize(600, 650)
        dialog.setMinimumSize(480, 480)
        dialog.apply_dialog_theme(C, get_qss())
        
        main_layout = dialog.content_layout
        
        # Header
        hdr_layout = QHBoxLayout()
        title_lbl = QLabel(tr("mod_trans_title"))
        title_lbl.setStyleSheet(f"color: {C['green']}; font-weight: 700; font-size: 18px; letter-spacing: 0.5px; background: transparent;")
        hdr_layout.addWidget(title_lbl)
        hdr_layout.addStretch()
        main_layout.addLayout(hdr_layout)
        
        # Subtitle / Stats & Status Toast
        sub_layout = QHBoxLayout()
        self.trans_modal_subtitle = QLabel(tr("mod_trans_sub", count=len(state.trans_history)))
        self.trans_modal_subtitle.setStyleSheet(f"color: {C['text_dim']}; font-size: 12px; background: transparent;")
        sub_layout.addWidget(self.trans_modal_subtitle)
        sub_layout.addStretch()
        
        self.trans_modal_status = QLabel("")
        self.trans_modal_status.setStyleSheet(f"color: {C['green']}; font-weight: 600; font-size: 12px; background: transparent;")
        sub_layout.addWidget(self.trans_modal_status)
        main_layout.addLayout(sub_layout)
        
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {C['border']}; margin: 2px 0px;")
        main_layout.addWidget(sep)
        
        # Controls (Search & Action Buttons)
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(8)
        
        search_input = QLineEdit()
        search_input.setPlaceholderText(tr("ph_search_trans"))
        search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {C['input_bg']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                padding: 6px 12px;
                color: {C['text']};
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border-color: {C['accent']};
            }}
        """)
        ctrl_layout.addWidget(search_input, 1)
        
        copy_all_btn = QPushButton(tr("btn_copy_all"))
        copy_all_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['card']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                color: {C['text']};
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {C['card_hover']};
                border-color: {C['green']};
                color: {C['green']};
            }}
        """)
        def copy_all():
            if state.trans_history:
                def _strip_tags(txt):
                    cleaned = re.sub(r"^(?:\[LunaHook[^\]]*\]\s*)+(?:\[[^\]]+\]\s*)*", "", txt, flags=re.IGNORECASE)
                    return re.sub(r"\s*\[\d+(?:\.\d+)?s\]$", "", cleaned).strip() or txt
                all_text = "\n\n".join([f"[{item['id']}] {_strip_tags(item['text'])}" for item in state.trans_history])
                QApplication.clipboard().setText(all_text)
                self.trans_modal_status.setText(tr("status_all_copied"))
                QTimer.singleShot(2500, lambda: self.trans_modal_status.setText(""))
        copy_all_btn.clicked.connect(copy_all)
        ctrl_layout.addWidget(copy_all_btn)

        clear_btn = QPushButton(tr("btn_clear"))
        clear_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {C['card']};
                border: 1px solid {C['border']};
                border-radius: 8px;
                color: {C['red']};
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {C['card_hover']};
                border-color: {C['red']};
            }}
        """)
        def clear_history():
            state.trans_history.clear()
            state.trans_counter = 0
            self.update_trans_count(0)
            dialog.refresh_history()
            self.trans_modal_status.setText(tr("status_cleared"))
            QTimer.singleShot(2000, lambda: self.trans_modal_status.setText(""))
        clear_btn.clicked.connect(clear_history)
        ctrl_layout.addWidget(clear_btn)
        
        main_layout.addLayout(ctrl_layout)

        # Scroll Area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(f"background-color: {C['bg']}; border: none;")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet(f"background-color: {C['bg']};")
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 4, 4, 4)
        scroll_layout.setSpacing(8)
        
        item_widgets = []

        def build_history_items():
            while scroll_layout.count():
                child = scroll_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            item_widgets.clear()
            
            self.trans_modal_subtitle.setText(tr("mod_trans_sub", count=len(state.trans_history)))
            
            if not state.trans_history:
                empty_lbl = QLabel(tr("empty_trans_history"))
                empty_lbl.setAlignment(Qt.AlignCenter)
                empty_lbl.setStyleSheet(f"color: {C['text_dim']}; font-size: 13px; margin-top: 50px; background: transparent;")
                scroll_layout.addWidget(empty_lbl)
                scroll_layout.addStretch()
                return

            for item in state.trans_history:
                item_id = item["id"]
                item_time = item.get("time", "")
                item_text = item.get("text", "")
                
                card = QFrame()
                card.setObjectName("Card")
                card.setCursor(Qt.PointingHandCursor)
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(12, 10, 12, 10)
                card_layout.setSpacing(6)
                
                header_row = QHBoxLayout()
                header_row.setContentsMargins(0, 0, 0, 0)
                
                badge = QLabel(f"#{item_id}")
                badge.setStyleSheet(f"background-color: {C['green_dim']}; color: {C['green']}; font-weight: bold; font-size: 11px; border-radius: 4px; padding: 2px 8px;")
                header_row.addWidget(badge)
                
                if item_time:
                    time_lbl = QLabel(f"[{item_time}]")
                    time_lbl.setStyleSheet(f"color: {C['text_muted']}; font-size: 11px; background: transparent;")
                    header_row.addWidget(time_lbl)
                    
                header_row.addStretch()
                
                copy_lbl = QLabel(tr("lbl_copy"))
                copy_lbl.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; font-weight: 500; background: transparent;")
                header_row.addWidget(copy_lbl)
                
                card_layout.addLayout(header_row)
                
                body_lbl = QLabel(item_text)
                body_lbl.setWordWrap(True)
                body_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
                body_lbl.setStyleSheet(f"color: {C['text']}; font-size: 13px; line-height: 1.3; background: transparent;")
                card_layout.addWidget(body_lbl)
                
                def make_copy_handler(t_str, c_btn, idx):
                    def copy_action(event=None):
                        QApplication.clipboard().setText(t_str)
                        c_btn.setText(tr("lbl_copied"))
                        c_btn.setStyleSheet(f"color: {C['green']}; font-size: 11px; font-weight: bold; background: transparent;")
                        self.trans_modal_status.setText(tr("status_item_copied", id=idx))
                        QTimer.singleShot(1500, lambda: (c_btn.setText(tr("lbl_copy")), c_btn.setStyleSheet(f"color: {C['text_dim']}; font-size: 11px; font-weight: 500; background: transparent;")))
                        QTimer.singleShot(2500, lambda: self.trans_modal_status.setText(""))
                    return copy_action

                copy_fn = make_copy_handler(item_text, copy_lbl, item_id)
                card.mousePressEvent = copy_fn
                
                scroll_layout.addWidget(card)
                item_widgets.append((card, item_text))

            scroll_layout.addStretch()
            if search_input.text():
                filter_scans(search_input.text())

        build_history_items()
        dialog.refresh_history = build_history_items
        
        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll, 1)
        
        def filter_scans(text):
            q = text.lower().strip()
            for card, text_str in item_widgets:
                if not q or q in text_str.lower():
                    card.show()
                else:
                    card.hide()
                    
        search_input.textChanged.connect(filter_scans)

        def apply_trans_modal_theme(current_C):
            dialog.apply_dialog_theme(current_C, get_qss())
            title_lbl.setStyleSheet(f"color: {current_C['green']}; font-weight: 700; font-size: 18px; letter-spacing: 0.5px; background: transparent;")
            if hasattr(self, 'trans_modal_subtitle') and self.trans_modal_subtitle:
                self.trans_modal_subtitle.setStyleSheet(f"color: {current_C['text_dim']}; font-size: 12px; background: transparent;")
            if hasattr(self, 'trans_modal_status') and self.trans_modal_status:
                self.trans_modal_status.setStyleSheet(f"color: {current_C['green']}; font-weight: 600; font-size: 12px; background: transparent;")
            sep.setStyleSheet(f"background-color: {current_C['border']}; margin: 2px 0px;")
            scroll.setStyleSheet(f"background-color: {current_C['bg']}; border: none;")
            scroll_content.setStyleSheet(f"background-color: {current_C['bg']};")
            build_history_items()
        dialog.apply_theme = apply_trans_modal_theme

        dialog.show()

    def update_ocr_count(self, count):
        if hasattr(self, 'lbl_ocr_title') and self.lbl_ocr_title:
            self.lbl_ocr_title.setText(tr("lbl_ocr_logs", count=count))
        if hasattr(self, 'dash_ocr_count') and self.dash_ocr_count:
            self.dash_ocr_count.setText(str(count))
        if hasattr(self, 'ocr_history_dialog') and self.ocr_history_dialog and self.ocr_history_dialog.isVisible():
            if hasattr(self.ocr_history_dialog, 'refresh_history'):
                self.ocr_history_dialog.refresh_history()

    def update_trans_count(self, count):
        if hasattr(self, 'lbl_trans_title') and self.lbl_trans_title:
            self.lbl_trans_title.setText(tr("lbl_trans_logs", count=count))
        if hasattr(self, 'trans_history_dialog') and self.trans_history_dialog and self.trans_history_dialog.isVisible():
            if hasattr(self.trans_history_dialog, 'refresh_history'):
                self.trans_history_dialog.refresh_history()

    def append_trans(self, text):
        if not text: return
        try:
            from datetime import datetime
            ts = datetime.now().strftime("%H:%M:%S")
            lines = text.strip().splitlines()
            if not lines: return
            if not hasattr(self, "raw_trans_logs"):
                self.raw_trans_logs = []
            self.raw_trans_logs.append((ts, lines))
            if len(self.raw_trans_logs) > 300:
                self.raw_trans_logs.pop(0)
            escaped_lines = [html.escape(l) for l in lines]
            txt_col = C.get("text", "#e2e8f0")
            border_col = C.get("border", "#1e293b")
            muted_col = C.get("text_muted", "#475569")
            green_col = C.get("green", "#34d399")
            content = '<br>'.join(f'<span style="color: {txt_col}; font-size: 13px;">{l}</span>' for l in escaped_lines)
            entry = f'<div style="margin-bottom: 6px; padding: 4px 0; border-bottom: 1px solid {border_col};"><span style="color: {muted_col}; font-size: 11px;">[{ts}]</span> <span style="color: {green_col}; font-size: 11px;">🌐</span> {content}</div>'
            if hasattr(self, 'trans_log') and self.trans_log:
                try:
                    self.trans_log.append(entry)
                    sb = self.trans_log.verticalScrollBar()
                    if sb: sb.setValue(sb.maximum())
                except Exception: pass
        except Exception:
            pass

    def trigger_auto(self):
        toggle_auto_mode()
        state.ui_queue.put(self.update_status)

    def trigger_input_lock(self):
        toggle_input_lock()
        if threading.current_thread() is threading.main_thread():
            if hasattr(self, "refresh_dashboard"):
                self.refresh_dashboard()
        else:
            state.ui_queue.put(self.update_status)

