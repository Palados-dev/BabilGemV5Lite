import os
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QDialog, QFrame, QSizeGrip
from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QFont, QPixmap

class CustomTitleBar(QWidget):
    """
    Modern, sleek and theme-reactive Frameless Title Bar for Babil.
    Supports native Windows window dragging (startSystemMove), double-click maximize/restore,
    and responsive Minimize, Maximize/Restore, and Close buttons.
    """
    def __init__(self, parent_window, title="Tower of Babel", badge="v5.0 Lite", show_min=True, show_max=True, show_close=True):
        super().__init__(parent_window)
        self.parent_window = parent_window
        self.title_text = title
        self.badge_text = badge
        self.show_min = show_min
        self.show_max = show_max
        self.show_close = show_close
        self.setFixedHeight(38)
        self.setObjectName("CustomTitleBar")
        self._drag_pos = QPoint()
        
        self._build_ui()
        
    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 0, 0)
        layout.setSpacing(8)
        
        # 1. App Title & Subtitle
        self.title_lbl = QLabel(self.title_text)
        self.title_lbl.setFont(QFont("Segoe UI", 10, QFont.Bold))
        layout.addWidget(self.title_lbl)
        
        self.badge_lbl = QLabel(self.badge_text if self.badge_text else "")
        self.badge_lbl.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        layout.addWidget(self.badge_lbl)
        if not self.badge_text:
            self.badge_lbl.hide()
        
        # 2. Draggable spacer
        layout.addStretch()
        
        # 3. Window Control Buttons
        if self.show_min:
            self.btn_min = QPushButton("—")
            self.btn_min.setObjectName("TitleBtnMin")
            self.btn_min.setFixedSize(46, 38)
            self.btn_min.setCursor(Qt.PointingHandCursor)
            self.btn_min.clicked.connect(self._minimize_window)
            layout.addWidget(self.btn_min)
        else:
            self.btn_min = None
        
        if self.show_max:
            self.btn_max = QPushButton("⬜")
            self.btn_max.setObjectName("TitleBtnMax")
            self.btn_max.setFixedSize(46, 38)
            self.btn_max.setCursor(Qt.PointingHandCursor)
            self.btn_max.clicked.connect(self._toggle_maximize_window)
            layout.addWidget(self.btn_max)
        else:
            self.btn_max = None
        
        if self.show_close:
            self.btn_close = QPushButton("✕")
            self.btn_close.setObjectName("TitleBtnClose")
            self.btn_close.setFixedSize(46, 38)
            self.btn_close.setCursor(Qt.PointingHandCursor)
            self.btn_close.clicked.connect(self._close_window)
            layout.addWidget(self.btn_close)
        else:
            self.btn_close = None

    def set_title(self, text):
        self.title_text = text
        self.title_lbl.setText(text)

    def set_badge(self, text):
        self.badge_text = text
        self.badge_lbl.setText(text if text else "")
        self.badge_lbl.setVisible(bool(text))
        
    def _minimize_window(self):
        self.parent_window.showMinimized()
        
    def _toggle_maximize_window(self):
        if not self.show_max:
            return
        if self.parent_window.isMaximized():
            self.parent_window.showNormal()
        else:
            self.parent_window.showMaximized()
        self.update_maximize_button()
        
    def update_maximize_button(self):
        if not getattr(self, "btn_max", None):
            return
        if self.parent_window.isMaximized():
            self.btn_max.setText("❐")
            self.btn_max.setToolTip("Geri Yükle")
        else:
            self.btn_max.setText("⬜")
            self.btn_max.setToolTip("Ekranı Kapla")
            
    def _close_window(self):
        if hasattr(self.parent_window, "reject") and callable(self.parent_window.reject):
            self.parent_window.reject()
        else:
            self.parent_window.close()
        
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # Native Windows Aero-Snap & drag move via Qt6 WindowHandle
            handle = self.parent_window.windowHandle()
            if handle and hasattr(handle, "startSystemMove"):
                if handle.startSystemMove():
                    event.accept()
                    return
            # Fallback dragging
            self._drag_pos = event.globalPosition().toPoint() - self.parent_window.frameGeometry().topLeft()
            event.accept()
            
    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and not self._drag_pos.isNull():
            if not self.parent_window.isMaximized():
                self.parent_window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = QPoint()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and getattr(self, "show_max", False):
            self._toggle_maximize_window()
            event.accept()

    def apply_theme(self, C):
        """
        Dynamically recolors title bar background, borders, title text, and control buttons.
        """
        bg_col = C.get("sidebar", "#0a0d14")
        border_col = C.get("border", "#1e293b")
        text_col = C.get("text", "#e2e8f0")
        accent_col = C.get("accent", "#7c5cfc")
        dim_col = C.get("text_dim", "#94a3b8")
        hover_col = C.get("card_hover", "#1e2536")
        accent_dim = C.get("accent_dim", "rgba(124,92,252,0.15)")
        is_max = self.parent_window.isMaximized() if hasattr(self.parent_window, "isMaximized") else False
        top_radius = "0px" if is_max else "12px"
        
        self.setStyleSheet(f"""
            QWidget#CustomTitleBar {{
                background-color: {bg_col};
                border-top-left-radius: {top_radius};
                border-top-right-radius: {top_radius};
                border-bottom: 1px solid {border_col};
            }}
            QPushButton#TitleBtnMin, QPushButton#TitleBtnMax {{
                background-color: transparent;
                border: none;
                color: {dim_col};
                font-size: 13px;
                font-family: 'Segoe UI', Arial, sans-serif;
            }}
            QPushButton#TitleBtnMin:hover, QPushButton#TitleBtnMax:hover {{
                background-color: {hover_col};
                color: {text_col};
            }}
            QPushButton#TitleBtnClose {{
                background-color: transparent;
                border: none;
                border-top-right-radius: {top_radius};
                color: {dim_col};
                font-size: 14px;
                font-weight: 500;
                font-family: 'Segoe UI', Arial, sans-serif;
            }}
            QPushButton#TitleBtnClose:hover {{
                background-color: #ef4444;
                color: #ffffff;
            }}
            QPushButton#TitleBtnClose:pressed {{
                background-color: #dc2626;
                color: #ffffff;
            }}
        """)
        
        self.title_lbl.setStyleSheet(f"color: {text_col}; letter-spacing: 0.3px;")
        self.badge_lbl.setStyleSheet(f"color: {accent_col}; font-size: 11px; font-weight: 600; padding: 2px 6px; background-color: {accent_dim}; border-radius: 6px;")


class CustomDialog(QDialog):
    """
    Modern, frameless, theme-reactive Dialog container with CustomTitleBar,
    rounded border, smooth resizing (QSizeGrip), and theme reactivity.
    """
    def __init__(self, parent=None, title="Dialog", badge=None, show_min=False, show_max=False):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._last_c = None
        self._last_qss = None
        
        # Outer dialog layout with 0 margins so DialogRootFrame fits perfectly
        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.setSpacing(0)
        
        # Root Frame with border and rounded corners
        self.root_frame = QFrame(self)
        self.root_frame.setObjectName("DialogRootFrame")
        self._outer_layout.addWidget(self.root_frame)
        
        self.frame_layout = QVBoxLayout(self.root_frame)
        self.frame_layout.setContentsMargins(0, 0, 0, 0)
        self.frame_layout.setSpacing(0)
        
        # Custom Title Bar
        self.title_bar = CustomTitleBar(self, title=title, badge=badge, show_min=show_min, show_max=show_max, show_close=True)
        self.frame_layout.addWidget(self.title_bar)
        
        # Content Container
        self.content_widget = QWidget(self.root_frame)
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(18, 16, 18, 18)
        self.content_layout.setSpacing(10)
        self.frame_layout.addWidget(self.content_widget, 1)
        
        # Size grip (if resizable / show_max)
        self.show_max = show_max
        if show_max:
            self.size_grip = QSizeGrip(self.root_frame)
            self.size_grip.setFixedSize(16, 16)
        else:
            self.size_grip = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "size_grip", None):
            self.size_grip.move(self.width() - 18, self.height() - 18)
            self.size_grip.setVisible(not self.isMaximized())
            self.size_grip.raise_()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            if hasattr(self, "title_bar") and self.title_bar:
                self.title_bar.update_maximize_button()
                self._reapply_titlebar_theme()
            self._update_frame_style()
            if getattr(self, "size_grip", None):
                self.size_grip.setVisible(not self.isMaximized())
        super().changeEvent(event)

    def _reapply_titlebar_theme(self):
        if hasattr(self, "_last_c") and self._last_c:
            self.title_bar.apply_theme(self._last_c)

    def _update_frame_style(self):
        if hasattr(self, "root_frame") and self.root_frame:
            is_max = self.isMaximized()
            self.root_frame.setProperty("maximized", "true" if is_max else "false")
            self.root_frame.style().unpolish(self.root_frame)
            self.root_frame.style().polish(self.root_frame)

    def apply_dialog_theme(self, C, qss):
        self._last_c = C
        self._last_qss = qss
        self.setStyleSheet(qss)
        if hasattr(self, "title_bar") and self.title_bar:
            self.title_bar.apply_theme(C)
        self._update_frame_style()
