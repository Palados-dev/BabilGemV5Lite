# -*- coding: utf-8 -*-
"""
Tower of Babel - Format Delegates and Combobox Components
Custom item delegates and comboboxes rendering colored badges and gradients for screenshot formats.
"""

from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtGui import (
    QPainter, QPen, QBrush, QColor, QFont, QFontMetrics,
    QLinearGradient
)
from PySide6.QtWidgets import (
    QComboBox, QStyledItemDelegate, QStyleOptionComboBox, QStyle
)
import state
from ui.styles import get_current_theme_colors


def get_format_colors(is_light=False):
    """Returns color mappings for screenshot format tags."""
    return {
        "jpg": QColor("#ea580c" if is_light else "#fb923c"),  # Orange
        "avif": QColor("#dc2626" if is_light else "#f87171"),  # Red
        "png": QColor("#0284c7" if is_light else "#38bdf8"),   # Light Blue
        "webp": QColor("#475e7a" if is_light else "#889cb5"),  # Grayish Slate Blue
        "jxl_start": QColor("#ea580c" if is_light else "#fb923c"),  # JXL Gradient Start
        "jxl_end": QColor("#16a34a" if is_light else "#34d399"),    # JXL Gradient End
    }


def get_format_type_from_text(text):
    """Identifies the image format token from a descriptive display string."""
    t = (text or "").upper()
    if "JPEG XL" in t or "JXL" in t:
        return "jxl"
    if "AVIF" in t:
        return "avif"
    if "PNG" in t:
        return "png"
    if "WEBP" in t:
        return "webp"
    if "JPEG" in t or "JPG" in t:
        return "jpg"
    return "normal"


class FormatItemDelegate(QStyledItemDelegate):
    """Custom item delegate drawing format color accents and gradient labels."""

    def __init__(self, parent=None, theme_C=None):
        super().__init__(parent)
        self.theme_C = theme_C

    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        return QSize(sz.width(), max(sz.height(), 32))

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        C = self.theme_C or get_current_theme_colors()
        is_selected = bool(option.state & QStyle.State_Selected)
        bg_col = QColor(C.get("accent_dim", "#232b3e")) if is_selected else QColor(C.get("card", "#161b26"))
        painter.fillRect(option.rect, bg_col)

        if is_selected:
            indicator_rect = QRect(option.rect.left() + 2, option.rect.top() + 4, 3, option.rect.height() - 8)
            painter.fillRect(indicator_rect, QColor(C.get("accent", "#7c5cfc")))

        text = index.data(Qt.DisplayRole) or ""
        rect = option.rect.adjusted(12, 0, -10, 0)

        is_light = (getattr(state, "theme_branch", "dark") == "light")
        fc = get_format_colors(is_light)
        ftype = get_format_type_from_text(text)

        font = option.font
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        fm = QFontMetrics(font)

        if ftype == "jxl":
            tw = max(10, fm.horizontalAdvance(text))
            grad = QLinearGradient(rect.left(), 0, rect.left() + tw, 0)
            grad.setColorAt(0.0, fc["jxl_start"])
            grad.setColorAt(1.0, fc["jxl_end"])
            painter.setPen(QPen(QBrush(grad), 1))
        elif ftype == "avif":
            painter.setPen(fc["avif"])
        elif ftype == "png":
            painter.setPen(fc["png"])
        elif ftype == "webp":
            painter.setPen(fc["webp"])
        elif ftype == "jpg":
            painter.setPen(fc["jpg"])
        else:
            painter.setPen(QColor(C.get("text", "#e2e8f0")))

        painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()


class FormatColorComboBox(QComboBox):
    """Combobox using FormatItemDelegate for distinct screenshot format styling."""

    def __init__(self, parent=None, theme_C=None):
        super().__init__(parent)
        self.theme_C = theme_C
        self.setItemDelegate(FormatItemDelegate(self, theme_C=self.theme_C))
        self.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.setMinimumWidth(240)

    def sizeHint(self):
        sz = super().sizeHint()
        f = self.font()
        f.setWeight(QFont.DemiBold)
        fm = QFontMetrics(f)
        max_w = 0
        for i in range(self.count()):
            max_w = max(max_w, fm.horizontalAdvance(self.itemText(i)))
        ideal_w = max(sz.width(), max_w + 75, 240)
        return QSize(ideal_w, max(sz.height(), 34))

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        opt.currentText = ""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        self.style().drawComplexControl(QStyle.CC_ComboBox, opt, painter, self)
        self.style().drawControl(QStyle.CE_ComboBoxLabel, opt, painter, self)

        text = self.currentText()
        if text:
            rect = self.style().subControlRect(QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxEditField, self)
            rect = rect.adjusted(3, 0, -3, 0)
            painter.save()

            is_light = (getattr(state, "theme_branch", "dark") == "light")
            fc = get_format_colors(is_light)
            ftype = get_format_type_from_text(text)

            f = self.font()
            f.setWeight(QFont.DemiBold)
            painter.setFont(f)
            fm = QFontMetrics(f)

            C = self.theme_C or get_current_theme_colors()

            if ftype == "jxl":
                tw = max(10, fm.horizontalAdvance(text))
                grad = QLinearGradient(rect.left(), 0, rect.left() + tw, 0)
                grad.setColorAt(0.0, fc["jxl_start"])
                grad.setColorAt(1.0, fc["jxl_end"])
                painter.setPen(QPen(QBrush(grad), 1))
            elif ftype == "avif":
                painter.setPen(fc["avif"])
            elif ftype == "png":
                painter.setPen(fc["png"])
            elif ftype == "webp":
                painter.setPen(fc["webp"])
            elif ftype == "jpg":
                painter.setPen(fc["jpg"])
            else:
                painter.setPen(QColor(C.get("text", "#e2e8f0")))

            painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, text)
            painter.restore()
