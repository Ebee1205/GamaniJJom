"""Icon buttons whose monochrome artwork follows the shared theme states."""
from PySide6.QtWidgets import QStyle, QStyleOptionToolButton, QStylePainter, QToolButton

from src.ui.resources import theme_color, tinted_icon


class ThemedToolButton(QToolButton):
    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        if not self.isEnabled():
            token = 'color-text-disabled'
        elif self.isDown():
            token = 'color-text-pressed'
        elif self.isChecked():
            token = 'color-text-checked'
        elif self.objectName() == 'captureRegionButton':
            token = 'color-text-primary'
        elif self.underMouse():
            token = 'color-text-hover'
        else:
            token = 'color-text'
        # Leave the original icon intact, including toggle-specific artwork.
        source, color = self.icon(), theme_color(token)
        key = (source.cacheKey(), color.rgba())
        if getattr(self, '_tinted_key', None) != key:
            self._tinted_key = key
            self._tinted_icon = tinted_icon(source, color)
        option.icon = self._tinted_icon
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
