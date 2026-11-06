# -*- coding: utf-8 -*-
"""
Tower of Babel - Event Filter Components
Provides input event filters for smooth scrolling and widget interaction management.
"""

from PySide6.QtCore import QObject, QEvent
from PySide6.QtWidgets import (
    QComboBox, QSlider, QSpinBox, QDoubleSpinBox, QScrollArea
)
import state


class MouseWheelControlFilter(QObject):
    """
    Global event filter that prevents accidental value modifications in QComboBox,
    QSlider, QSpinBox, and QDoubleSpinBox when the user scrolls through settings pages.
    When state.enable_mouse_wheel_adjust is False (default), the wheel event is redirected
    to the enclosing QScrollArea for smooth, uninterrupted page scrolling.
    """

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel:
            if not getattr(state, "enable_mouse_wheel_adjust", False):
                if isinstance(obj, (QComboBox, QSlider, QSpinBox, QDoubleSpinBox)):
                    parent = obj.parentWidget()
                    while parent:
                        if isinstance(parent, QScrollArea):
                            parent.wheelEvent(event)
                            return True
                        parent = parent.parentWidget()
                    return True
        return super().eventFilter(obj, event)
