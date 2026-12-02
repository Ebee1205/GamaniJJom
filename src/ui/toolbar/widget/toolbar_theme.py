"""Toolbar theme contract.

A theme owns *shape only*: the cover outline, the slot geometry with its hit
testing, and the default painting built on them. Behaviour (click, drag,
expand/collapse, tool dispatch) lives in the cover/inner widgets, so switching
a theme never changes what the toolbar does. Colours come from the theme.qss
tokens through theme_color().

Add a theme: subclass ToolbarTheme, return your SlotLayout from create_layout(),
then register_theme('name', YourTheme). Select it with ToolbarWidget.set_theme()
or from QSS:  QWidget#toolbarWindow { qproperty-toolbarTheme: "name"; }
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen, QRegion

from src.ui.resources import icon, theme_color, theme_token, tinted_icon

ZONE_DEAD, ZONE_PRIMARY, ZONE_CHILD = 'dead', 'primary', 'child'

# Names that used to exist as renderer modes. 'bar' was the old rectangular toolbar.
THEME_ALIASES = {'bar': 'square'}


@dataclass(frozen=True)
class CoverState:
    """Everything a theme needs to paint the cover; built by the cover widget."""
    dock: str | None = None
    locked: bool = False
    hovered: bool = False
    primary_screen: bool = True
    busy: bool = False
    spin_angle: int = 0
    flashing: bool = False
    pressed: bool = False


class SlotLayout(ABC):
    """Geometry of one expanded menu: where slots/children are and what a point hits.

    Coordinates are in the inner window. `zone()` classifies a pointer position:
    ZONE_DEAD (over the cover: nothing selected), ZONE_PRIMARY (top-level slots)
    or ZONE_CHILD (the child area of the open submenu).
    """

    def __init__(self, tools, dock):
        self.tools = tools
        self.dock = dock
        self.submenu_parent = None

    @property
    @abstractmethod
    def size(self) -> QSize: ...

    @property
    @abstractmethod
    def center(self) -> QPointF:
        """Where the cover centre sits inside the inner window."""

    def window_origin(self, anchor: QPoint) -> QPoint:
        """Global top-left that puts the cover centre on `anchor`."""
        return anchor - self.center.toPoint()

    @property
    def child_tools(self):
        return self.tools[self.submenu_parent].children if self.submenu_parent is not None else ()

    def open_submenu(self, index) -> bool:
        """Open children of slot `index`. Return True if size/centre changed."""
        self.submenu_parent = index
        return False

    def close_submenu(self):
        self.submenu_parent = None

    @abstractmethod
    def zone(self, point: QPointF) -> str: ...

    @abstractmethod
    def slot_at(self, point: QPointF, previous=None): ...

    @abstractmethod
    def child_at(self, point: QPointF): ...

    @abstractmethod
    def slot_path(self, index) -> QPainterPath: ...

    @abstractmethod
    def slot_anchor(self, index) -> QPointF:
        """Centre for the slot icon."""

    @abstractmethod
    def child_path(self, index) -> QPainterPath: ...

    @abstractmethod
    def child_anchor(self, index) -> QPointF:
        """Centre for the child icon + label pair."""

    @abstractmethod
    def label_rect(self) -> QRectF:
        """Where the hovered tool's name is drawn."""


class ToolbarTheme(ABC):
    name = ''
    cover_extent = 60  # side of the square that bounds the cover

    @property
    def cover_size(self) -> QSize:
        return QSize(self.cover_extent, self.cover_extent)

    # ---- Shape: the parts a theme must provide --------------------------------------
    @abstractmethod
    def cover_path(self, rect: QRectF) -> QPainterPath:
        """Outline of the cover inside `rect`."""

    @abstractmethod
    def create_layout(self, tools, dock, anchor: QPoint, bounds: QRect | None) -> SlotLayout:
        """Layout for one expansion. `anchor` is the global cover centre and
        `bounds` the available screen area (themes may use it to choose a side)."""

    # ---- Shape: overridable defaults ------------------------------------------------
    def cover_contains(self, point) -> bool:
        s = self.cover_extent
        return self.cover_path(QRectF(0, 0, s, s)).contains(QPointF(point))

    @staticmethod
    def visible_rect(rect: QRectF, dock) -> QRectF:
        """The half of `rect` that stays visible when docked to an edge."""
        if dock is None:
            return rect
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        return {'right': QRectF(x + w / 2, y, w / 2, h), 'left': QRectF(x, y, w / 2, h),
                'top': QRectF(x, y, w, h / 2), 'bottom': QRectF(x, y + h / 2, w, h / 2)}[dock]

    def clip_to_dock(self, region: QRegion, dock) -> QRegion:
        if dock is None:
            return region
        s = self.cover_extent
        return region.intersected(QRegion(self.visible_rect(QRectF(0, 0, s, s), dock).toRect()))

    def cover_mask(self, dock) -> QRegion | None:
        """Window mask (click-through outside the shape); None clears the mask."""
        s = self.cover_extent
        region = QRegion(self.cover_path(QRectF(0, 0, s, s)).toFillPolygon().toPolygon())
        return self.clip_to_dock(region, dock)

    def outline_pen(self):
        # Use the same outline token and thickness as all QSS surfaces and controls.
        return QPen(theme_color('border-surface'),
                    float(theme_token('border-width').removesuffix('px')))

    # ---- Painting: default implementation built on the shape ------------------------
    def paint_cover(self, painter: QPainter, center: QPointF, state: CoverState):
        s = self.cover_extent
        rect = QRectF(center.x() - s / 2, center.y() - s / 2, s, s)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if state.dock:
            painter.setClipRect(self.visible_rect(rect, state.dock))
        fill = ('bg-tool-pressed' if state.pressed else
                'bg-tool-hover' if state.hovered else 'bg-surface')
        foreground = ('color-text-pressed' if state.pressed else
                      'color-text-hover' if state.hovered else 'color-text')
        painter.setBrush(theme_color(fill))
        painter.setPen(self.outline_pen()
                       if self.name == 'circle' else Qt.PenStyle.NoPen)
        painter.drawPath(self.cover_path(rect))
        tinted_icon(icon('monitor' if state.primary_screen else 'camera'),
                    theme_color(foreground)).paint(
            painter, int(center.x() - 13), int(center.y() - 13), 26, 26)
        if state.locked:
            self.paint_badge(painter, center + QPointF(18, 18), 'lock')
        if state.busy:
            self.paint_busy(painter, rect, state.spin_angle)
        if state.flashing:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme_color('bg-capture-flash'))
            painter.drawPath(self.cover_path(rect))
        painter.restore()

    def paint_busy(self, painter: QPainter, rect: QRectF, angle: int):
        """Spinner: a short arc that travels along the cover outline."""
        path = self.cover_path(rect.adjusted(3, 3, -3, -3))
        start = (angle % 360) / 360
        points = [path.pointAtPercent((start + 110 / 360 * i / 24) % 1.0) for i in range(25)]
        painter.setPen(QPen(theme_color('color-capture-progress'), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(points)

    @staticmethod
    def paint_badge(painter, center, icon_name):
        painter.setPen(QPen(theme_color('border-toolbar-badge'), 1))
        painter.setBrush(theme_color('bg-toolbar-badge'))
        painter.drawEllipse(center, 8, 8)
        tinted_icon(icon(icon_name), theme_color('color-toolbar-badge')).paint(
            painter, int(center.x() - 5), int(center.y() - 5), 10, 10)

    def paint_inner(self, painter: QPainter, layout: SlotLayout, view):
        """Paint an expanded menu. `view` is the inner widget (tools, selected,
        child_selected, progress, toolbar)."""
        toolbar, center, progress = view.toolbar, layout.center, view.progress
        painter.save()
        painter.translate(center)
        scale = .45 + .55 * progress
        painter.scale(scale, scale)
        painter.translate(-center)
        for index, tool in enumerate(view.tools):
            enabled = bool(tool.children) or toolbar.tool_enabled(tool.id)
            active = toolbar.tool_checked(tool.id)
            hovered = index == view.selected
            fill = (('bg-primary-hover' if hovered else 'bg-tool-checked') if active
                    else 'bg-tool-hover' if hovered else 'bg-surface')
            if not enabled:
                fill = 'bg-disabled'
            foreground = ('color-text-disabled' if not enabled else 'color-text-checked' if active
                          else 'color-text-hover' if hovered else 'color-text')
            painter.setBrush(theme_color(fill))
            painter.setPen(self.outline_pen()
                           if self.name == 'circle' else Qt.PenStyle.NoPen)
            painter.setOpacity(progress)
            painter.drawPath(layout.slot_path(index))
            anchor = layout.slot_anchor(index)
            icon_name = 'lock_filled' if tool.id == 'lock' else tool.icon
            tinted_icon(icon(icon_name), theme_color(foreground)).paint(
                painter, int(anchor.x() - 11), int(anchor.y() - 11), 22, 22)
        painter.restore()

        self.paint_cover(painter, center, toolbar.cover_state())

        for index, tool in enumerate(layout.child_tools):
            hovered = index == view.child_selected
            checked = toolbar.tool_checked(tool.id)
            enabled = toolbar.tool_enabled(tool.id)
            fill = ('bg-disabled' if not enabled else
                    ('bg-primary-hover' if hovered else 'bg-tool-checked') if checked else
                    'bg-tool-hover' if hovered else 'bg-surface')
            foreground = ('color-text-disabled' if not enabled else 'color-text-checked' if checked
                          else 'color-text-hover' if hovered else 'color-text')
            painter.setOpacity(1)
            painter.setBrush(theme_color(fill))
            painter.setPen(self.outline_pen()
                           if self.name == 'circle' else Qt.PenStyle.NoPen)
            painter.drawPath(layout.child_path(index))
            anchor = layout.child_anchor(index)
            icon_name = 'unlock' if tool.id == 'lock' and not checked else tool.icon
            tinted_icon(icon(icon_name), theme_color(foreground)).paint(
                painter, round(anchor.x() - 9), round(anchor.y() - 20), 18, 18)
            painter.setPen(theme_color(foreground))
            painter.drawText(QRectF(anchor.x() - 36, anchor.y() + 1, 72, 20), Qt.AlignmentFlag.AlignCenter, tool.label)

        painter.setOpacity(1)
        label = (layout.child_tools[view.child_selected].label if view.child_selected is not None
                 else view.tools[view.selected].label if view.selected is not None else '')
        painter.setPen(theme_color('color-text-muted'))
        painter.drawText(layout.label_rect(), Qt.AlignmentFlag.AlignCenter, label)


# ---- Registry ---------------------------------------------------------------------
_THEMES: dict[str, Callable[[], ToolbarTheme]] = {}


def register_theme(name: str, factory: Callable[[], ToolbarTheme]):
    _THEMES[name] = factory


def available_themes() -> tuple[str, ...]:
    return tuple(_THEMES)


def create_theme(name: str) -> ToolbarTheme:
    factory = _THEMES.get(THEME_ALIASES.get(name, name))
    if factory is None:
        raise ValueError(f'Unknown toolbar theme {name!r}; available: {", ".join(_THEMES) or "none"}')
    return factory()
