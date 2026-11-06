# -*- coding: utf-8 -*-
"""
Tower of Babel - Minimap Canvas Component
Renders the display minimap and visual indicator for the active screen OCR capture region.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget
from ui.styles import get_current_theme_colors


class MinimapCanvas(QWidget):
    """Visual minimap widget displaying the monitor aspect and OCR capture bounding box."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(50, 36)
        self.region = None
        self.screen_w = 0
        self.screen_h = 0
        self.theme_C = None

    def set_region(self, region, screen_w, screen_h):
        """Updates the active OCR region coordinates and screen dimensions."""
        self.region = region
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.update()

    def apply_theme(self, theme_C=None):
        """Updates the theme colors and requests a repaint."""
        self.theme_C = theme_C
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        C = self.theme_C or get_current_theme_colors()

        # Draw monitor stand
        stand_color = QColor(C.get("border_light", "#2d3a4f"))
        painter.setPen(QPen(stand_color, 3))
        painter.drawLine(25, 27, 25, 33)
        painter.setPen(QPen(stand_color, 2))
        painter.drawLine(16, 33, 34, 33)

        # Draw monitor bezel
        painter.setPen(QPen(QColor(C.get("border", "#1e293b")), 1))
        painter.setBrush(QColor(C.get("card", "#161b26")))
        painter.drawRoundedRect(1, 1, 47, 26, 3, 3)

        # Draw inner display
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(C.get("input_bg", "#0f1420")))
        painter.drawRect(3, 3, 43, 22)

        # Draw active region with theme accent color
        if self.region and getattr(self, "screen_w", 0) > 0 and getattr(self, "screen_h", 0) > 0:
            rx1 = self.region[0] / self.screen_w
            ry1 = self.region[1] / self.screen_h
            rx2 = self.region[2] / self.screen_w
            ry2 = self.region[3] / self.screen_h

            mx1 = 3 + rx1 * 43
            my1 = 3 + ry1 * 22
            mx2 = 3 + rx2 * 43
            my2 = 3 + ry2 * 22

            w = max(2, mx2 - mx1)
            h = max(2, my2 - my1)

            accent_col = QColor(C.get("accent", "#7c5cfc"))
            painter.setPen(QPen(accent_col, 1))
            fill_col = QColor(accent_col)
            fill_col.setAlpha(170)
            painter.setBrush(fill_col)
            painter.drawRect(int(mx1), int(my1), int(w), int(h))
