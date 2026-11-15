import os
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QGraphicsDropShadowEffect, QFrame
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor, QPixmap

import state
import theme
from locales import tr

class BabilSplashScreen(QWidget):
    """Splash screen displaying startup progress and localized status messages."""
    def __init__(self):
        super().__init__()
        
        # Window attributes for frameless, translucent rounded window
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SubWindow)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(460, 230)
        
        # Resolve active theme colors
        branch = getattr(state, "theme_branch", "dark")
        preset = getattr(state, "theme_preset", "default_dark")
        custom_map = getattr(state, "custom_dark_colors" if branch == "dark" else "custom_light_colors", {})
        self.C = theme.get_resolved_theme(branch, preset, custom_map)
        
        self._build_ui()
        self._center_on_screen()
        
    def _center_on_screen(self):
        from PySide6.QtGui import QGuiApplication
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.geometry()
            x = (geo.width() - self.width()) // 2
            y = (geo.height() - self.height()) // 2
            self.move(x, y)

    def _build_ui(self):
        # Outer layout for drop shadow padding
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(15, 15, 15, 15)
        
        # Main card container
        self.container = QFrame(self)
        self.container.setObjectName("SplashContainer")
        
        # Rounded border & card styling
        c_bg = self.C.get("card", "#161b26")
        c_border = self.C.get("border_light", "#2d3a4f")
        c_accent = self.C.get("accent", "#7c5cfc")
        c_text = self.C.get("text", "#e2e8f0")
        c_dim = self.C.get("text_dim", "#94a3b8")
        c_input = self.C.get("input_bg", "#0f1420")
        
        self.container.setStyleSheet(f"""
            QFrame#SplashContainer {{
                background-color: {c_bg};
                border: 1px solid {c_border};
                border-radius: 16px;
            }}
        """)
        
        # Drop shadow effect
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 8)
        self.container.setGraphicsEffect(shadow)
        
        # Layout inside container
        card_layout = QVBoxLayout(self.container)
        card_layout.setContentsMargins(26, 22, 26, 22)
        card_layout.setSpacing(14)
        
        # Top Header (Logo + Title + Version Badge)
        header_layout = QHBoxLayout()
        header_layout.setSpacing(14)
        
        # Logo Icon
        logo_label = QLabel()
        from config import get_writable_dir
        logo_path = os.path.join(get_writable_dir(), "Logo.ico")
        if not os.path.exists(logo_path):
            logo_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Logo.ico")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path).scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_label.setPixmap(pixmap)
        else:
            logo_label.setText("🏛️")
            logo_label.setFont(QFont("Segoe UI", 24))
        header_layout.addWidget(logo_label)
        
        # Title & Subtitle / Version
        title_vbox = QVBoxLayout()
        title_vbox.setSpacing(2)
        
        title_lbl = QLabel(tr("splash_title"))
        title_lbl.setFont(QFont("Segoe UI", 15, QFont.Bold))
        title_lbl.setStyleSheet(f"color: {c_text}; letter-spacing: 0.5px;")
        
        badge_hbox = QHBoxLayout()
        badge_hbox.setSpacing(8)
        
        version_lbl = QLabel(tr("splash_version"))
        version_lbl.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        version_lbl.setStyleSheet(f"color: {c_accent}; letter-spacing: 1px;")
        
        tag_lbl = QLabel("DirectML GPU • Fast Engine")
        tag_lbl.setFont(QFont("Segoe UI", 9))
        tag_lbl.setStyleSheet(f"color: {c_dim};")
        
        badge_hbox.addWidget(version_lbl)
        badge_hbox.addWidget(tag_lbl)
        badge_hbox.addStretch()
        
        title_vbox.addWidget(title_lbl)
        title_vbox.addLayout(badge_hbox)
        header_layout.addLayout(title_vbox)
        header_layout.addStretch()
        
        card_layout.addLayout(header_layout)
        card_layout.addStretch()
        
        # Status Message Label
        self.status_lbl = QLabel(tr("splash_starting"))
        self.status_lbl.setFont(QFont("Segoe UI", 10))
        self.status_lbl.setStyleSheet(f"color: {c_dim};")
        self.status_lbl.setWordWrap(True)
        card_layout.addWidget(self.status_lbl)

        # Optional secondary detail line for active step diagnostics
        self.detail_lbl = QLabel("")
        self.detail_lbl.setFont(QFont("Segoe UI", 8))
        self.detail_lbl.setStyleSheet(f"color: {c_dim};")
        self.detail_lbl.setVisible(False)
        card_layout.addWidget(self.detail_lbl)
        
        # Progress Bar
        self.pbar = QProgressBar()
        self.pbar.setFixedHeight(6)
        self.pbar.setTextVisible(False)
        self.pbar.setRange(0, 100)
        self.pbar.setValue(10)
        self.pbar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {c_input};
                border: none;
                border-radius: 3px;
            }}
            QProgressBar::chunk {{
                background-color: {c_accent};
                border-radius: 3px;
            }}
        """)
        card_layout.addWidget(self.pbar)
        
        outer_layout.addWidget(self.container)

    def set_status(self, text_or_key, progress=None, detail=None):
        """Update status message, optional detail subtext, and progress percentage (0-100)."""
        msg = tr(text_or_key)
        self.status_lbl.setText(msg)
        if detail:
            self.detail_lbl.setText(str(detail))
            self.detail_lbl.setVisible(True)
        else:
            self.detail_lbl.setVisible(False)
        if progress is not None:
            self.pbar.setValue(int(progress))
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app:
            app.processEvents()

    def finish(self, main_window):
        """Close splash screen and present main window."""
        self.set_status("splash_ready", 100)
        QTimer.singleShot(120, lambda: self._do_finish(main_window))

    def _do_finish(self, main_window):
        self.close()
        if main_window:
            main_window.show()
            main_window.raise_()
            main_window.activateWindow()
