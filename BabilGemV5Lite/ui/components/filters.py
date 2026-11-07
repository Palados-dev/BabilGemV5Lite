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
    """Event filter redirecting mouse wheel events on controls to parent scroll areas when adjustments are disabled."""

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
