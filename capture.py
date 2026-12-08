"""Screen capture utilities: full active monitor capture & stealth region snipping."""

from __future__ import annotations

from PyQt6.QtCore import QBuffer, QIODevice, QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from stealth import apply_stealth


def pixmap_to_png_bytes(pixmap: QPixmap, max_width: int = 1920) -> bytes:
    """Convert QPixmap to PNG bytes, optionally downscaling huge 4K full-screen captures."""
    if pixmap.width() > max_width:
        pixmap = pixmap.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def capture_active_screen() -> bytes:
    """Capture the full screen where the mouse cursor is currently located."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    if screen is None:
        raise RuntimeError("No active screen detected.")
    pixmap = screen.grabWindow(0)
    return pixmap_to_png_bytes(pixmap, max_width=1920)


class RegionSelector(QWidget):
    """Full-screen translucent overlay for dragging a snip rectangle.

    Also applies WDA_EXCLUDEFROMCAPTURE so the snipping UI never appears in screen shares.
    """

    region_captured = pyqtSignal(bytes)
    cancelled = pyqtSignal()

    def __init__(self, stealth_enabled: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._stealth_enabled = stealth_enabled
        self._origin = QPoint()
        self._current = QPoint()
        self._selecting = False
        self._target_screen = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def start_selection(self) -> None:
        """Show the snipping overlay on the monitor containing the cursor."""
        self._target_screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if self._target_screen is None:
            self.cancelled.emit()
            return
        self._origin = QPoint()
        self._current = QPoint()
        self._selecting = False
        self.setGeometry(self._target_screen.geometry())
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        apply_stealth(self, self._stealth_enabled)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        full_rect = self.rect()
        overlay_color = QColor(10, 12, 18, 105)

        if self._selecting and not self._origin.isNull():
            sel_rect = QRect(self._origin, self._current).normalized()

            # Darken everything outside the selection rectangle
            path = QPainterPath()
            path.addRect(full_rect.toRectF())
            cutout = QPainterPath()
            cutout.addRect(sel_rect.toRectF())
            painter.fillPath(path.subtracted(cutout), overlay_color)

            # Crisp accent border around selection
            pen = QPen(QColor(88, 166, 255), 2)
            painter.setPen(pen)
            painter.drawRect(sel_rect)

            # Dimensions badge
            label = f"{sel_rect.width()} × {sel_rect.height()} px"
            badge_x = sel_rect.left()
            badge_y = max(8, sel_rect.top() - 26)
            badge_rect = QRect(badge_x, badge_y, 120, 22)
            painter.fillRect(badge_rect, QColor(18, 22, 30, 220))
            painter.setPen(QColor(235, 240, 250))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, label)
        else:
            painter.fillRect(full_rect, overlay_color)
            hint = "Drag to select question area  •  Esc or Right-Click to cancel"
            hint_rect = QRect(0, 28, full_rect.width(), 34)
            painter.setPen(QColor(235, 240, 250))
            painter.drawText(hint_rect, Qt.AlignmentFlag.AlignCenter, hint)

        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.pos()
            self._current = event.pos()
            self._selecting = True
            self.update()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._selecting:
            self._current = event.pos()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._selecting:
            self._selecting = False
            sel_rect = QRect(self._origin, event.pos()).normalized()
            self.hide()

            if sel_rect.width() < 12 or sel_rect.height() < 12:
                self.cancelled.emit()
                return

            # Wait briefly so the translucent overlay is completely gone before grabbing
            QTimer.singleShot(45, lambda r=sel_rect: self._grab_rect(r))

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()

    def _cancel(self) -> None:
        self._selecting = False
        self.hide()
        self.cancelled.emit()

    def _grab_rect(self, sel_rect: QRect) -> None:
        if self._target_screen is None:
            self.cancelled.emit()
            return
        pixmap = self._target_screen.grabWindow(
            0,
            sel_rect.x(),
            sel_rect.y(),
            sel_rect.width(),
            sel_rect.height(),
        )
        png_bytes = pixmap_to_png_bytes(pixmap, max_width=2400)
        self.region_captured.emit(png_bytes)
