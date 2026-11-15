import ctypes
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QFrame, QApplication
)
from PyQt5.QtCore import Qt, QPoint, QRect
from PyQt5.QtGui import QPainter, QPen, QColor, QBrush, QCursor


class ScreenAnnotationOverlay(QWidget):
    """Transparent full-screen glass canvas enabling on-screen drawing and annotations during broadcasts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.Window |
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        # Drawing State
        self.mode = "pen"  # Starts active in Pen mode
        self.color = QColor("#EF4444")
        self.pen_width = 4

        # Path storage: list of dicts: {"type": "path"|"rect"|"laser", "points": [...], "color": QColor, "width": int}
        self.drawings = []
        self.current_path = []
        self.start_point = None
        self.laser_pos = None

        # Size to primary screen
        geo = QApplication.primaryScreen().geometry()
        self.setGeometry(geo)
        self.setCursor(Qt.CrossCursor)

        # Floating Toolbar (Parented to overlay as an owned popup window so it ALWAYS stays on top)
        self.toolbar = AnnotationToolbar(self, parent=self)

    def show(self):
        super().show()
        if hasattr(self, 'toolbar') and self.toolbar:
            self.toolbar.show()
            self.toolbar.raise_()
            self.toolbar.activateWindow()

    def set_tool_mode(self, mode: str):
        self.mode = mode
        if mode == "mouse":
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._set_click_through(True)
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self._set_click_through(False)
            if mode == "laser":
                self.setCursor(Qt.BlankCursor)
            else:
                self.setCursor(Qt.CrossCursor)

        # Ensure toolbar is always above the canvas
        if hasattr(self, 'toolbar') and self.toolbar:
            self.toolbar.raise_()
        self.update()

    def _set_click_through(self, transparent: bool):
        """Toggles Win32 WS_EX_TRANSPARENT so mouse clicks can pass through to desktop apps in mouse mode."""
        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if transparent:
                ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT)
            else:
                ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style & ~WS_EX_TRANSPARENT)
        except Exception:
            pass

    def set_color(self, hex_color: str):
        self.color = QColor(hex_color)

    def clear_canvas(self):
        self.drawings.clear()
        self.current_path.clear()
        self.start_point = None
        self.laser_pos = None
        self.update()

    def undo_last(self):
        if self.drawings:
            self.drawings.pop()
            self.update()

    # --- Mouse Events for Drawing ---

    def mousePressEvent(self, event):
        # Ignore drawing if in mouse mode
        if self.mode == "mouse":
            return

        # Prevent drawing if click was inside floating toolbar rect
        if hasattr(self, 'toolbar') and self.toolbar and self.toolbar.isVisible():
            tb_geo = self.toolbar.geometry()
            if tb_geo.contains(event.pos()):
                self.toolbar.raise_()
                self.toolbar.activateWindow()
                return

        if event.button() == Qt.LeftButton:
            self.start_point = event.pos()
            if self.mode in ["pen", "highlighter"]:
                self.current_path = [event.pos()]
            elif self.mode == "laser":
                self.laser_pos = event.pos()
            self.update()

    def mouseMoveEvent(self, event):
        if self.mode == "mouse":
            return

        if hasattr(self, 'toolbar') and self.toolbar and self.toolbar.isVisible():
            if self.toolbar.geometry().contains(event.pos()):
                return

        if self.mode in ["pen", "highlighter"] and self.start_point:
            self.current_path.append(event.pos())
            self.update()
        elif self.mode == "rect" and self.start_point:
            self.update()
        elif self.mode == "laser":
            self.laser_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.mode == "mouse":
            return

        if hasattr(self, 'toolbar') and self.toolbar and self.toolbar.isVisible():
            if self.toolbar.geometry().contains(event.pos()):
                return

        if event.button() == Qt.LeftButton and self.start_point:
            if self.mode == "pen":
                self.drawings.append({
                    "type": "path",
                    "points": list(self.current_path),
                    "color": QColor(self.color),
                    "width": 4
                })
            elif self.mode == "highlighter":
                c = QColor(self.color)
                c.setAlpha(90)
                self.drawings.append({
                    "type": "path",
                    "points": list(self.current_path),
                    "color": c,
                    "width": 18
                })
            elif self.mode == "rect":
                self.drawings.append({
                    "type": "rect",
                    "rect": QRect(self.start_point, event.pos()).normalized(),
                    "color": QColor(self.color),
                    "width": 4
                })

            self.current_path.clear()
            self.start_point = None
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # In drawing modes (pen, highlighter, rect, laser):
        # Paint canvas with 1-alpha transparent color so Windows delivers mouse events to this canvas
        if self.mode != "mouse":
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        # Draw completed paths
        for d in self.drawings:
            width = d.get("width", 4)
            pen = QPen(d["color"], width)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)

            if d["type"] == "path":
                pts = d["points"]
                if len(pts) == 1:
                    painter.setBrush(QBrush(d["color"]))
                    painter.drawEllipse(pts[0], width // 2, width // 2)
                else:
                    for i in range(len(pts) - 1):
                        painter.drawLine(pts[i], pts[i + 1])
            elif d["type"] == "rect":
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(d["rect"])

        # Draw currently dragging stroke
        if self.current_path and self.mode in ["pen", "highlighter"]:
            width = 18 if self.mode == "highlighter" else 4
            c = QColor(self.color)
            if self.mode == "highlighter":
                c.setAlpha(90)
            pen = QPen(c, width)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            if len(self.current_path) == 1:
                painter.setBrush(QBrush(c))
                painter.drawEllipse(self.current_path[0], width // 2, width // 2)
            else:
                for i in range(len(self.current_path) - 1):
                    painter.drawLine(self.current_path[i], self.current_path[i + 1])

        # Draw currently dragging rectangle
        if self.mode == "rect" and self.start_point:
            pos = self.mapFromGlobal(QCursor.pos())
            pen = QPen(self.color, 3, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRect(self.start_point, pos).normalized())

        # Draw Laser Pointer
        if self.mode == "laser" and self.laser_pos:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(239, 68, 68, 90)))
            painter.drawEllipse(self.laser_pos, 20, 20)
            painter.setBrush(QBrush(QColor(255, 255, 255, 240)))
            painter.drawEllipse(self.laser_pos, 6, 6)

    def closeEvent(self, event):
        if hasattr(self, 'toolbar') and self.toolbar:
            self.toolbar.close()
        event.accept()


class AnnotationToolbar(QWidget):
    """Floating Glass Toolbar controlling pen, colors, laser pointer, undo, and clear."""

    def __init__(self, overlay: ScreenAnnotationOverlay, parent=None):
        super().__init__(parent)
        self.overlay = overlay
        self.setWindowFlags(
            Qt.Tool |
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedHeight(54)
        self._init_ui()
        self._position_toolbar()

    def _position_toolbar(self):
        geo = QApplication.primaryScreen().geometry()
        self.setFixedWidth(640)
        self.move((geo.width() - 640) // 2, 20)

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("ToolbarCard")
        card.setStyleSheet("""
            QFrame#ToolbarCard {
                background-color: rgba(14, 18, 30, 0.94);
                border: 1px solid rgba(249, 115, 22, 0.6);
                border-radius: 20px;
            }
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(249, 115, 22, 0.25);
                border-color: #F97316;
            }
        """)
        c_layout = QHBoxLayout(card)
        c_layout.setContentsMargins(14, 6, 14, 6)
        c_layout.setSpacing(8)

        # Mode buttons
        self.btn_mouse = QPushButton("🖱️ ماوس")
        self.btn_mouse.clicked.connect(lambda: self._select_mode("mouse", self.btn_mouse))
        c_layout.addWidget(self.btn_mouse)

        self.btn_pen = QPushButton("✏️ قلم")
        self.btn_pen.clicked.connect(lambda: self._select_mode("pen", self.btn_pen))
        c_layout.addWidget(self.btn_pen)

        self.btn_high = QPushButton("🖍️ تظليل")
        self.btn_high.clicked.connect(lambda: self._select_mode("highlighter", self.btn_high))
        c_layout.addWidget(self.btn_high)

        self.btn_rect = QPushButton("🔲 مستطيل")
        self.btn_rect.clicked.connect(lambda: self._select_mode("rect", self.btn_rect))
        c_layout.addWidget(self.btn_rect)

        self.btn_laser = QPushButton("🔴 ليزر")
        self.btn_laser.clicked.connect(lambda: self._select_mode("laser", self.btn_laser))
        c_layout.addWidget(self.btn_laser)

        # Color dots
        colors = [
            ("#EF4444", "أحمر"),
            ("#F97316", "برتقالي"),
            ("#FACC15", "أصفر"),
            ("#38BDF8", "أزرق"),
            ("#10B981", "أخضر")
        ]
        for hex_code, _ in colors:
            btn_col = QPushButton("●")
            btn_col.setFixedSize(24, 24)
            btn_col.setStyleSheet(f"background-color: {hex_code}; color: transparent; border-radius: 12px; border: 1.5px solid #FFFFFF;")
            btn_col.clicked.connect(lambda _, h=hex_code: self.overlay.set_color(h))
            c_layout.addWidget(btn_col)

        # Undo button
        btn_undo = QPushButton("↩️ تراجع")
        btn_undo.clicked.connect(self.overlay.undo_last)
        c_layout.addWidget(btn_undo)

        # Clear button
        btn_clear = QPushButton("🧹 مسح")
        btn_clear.clicked.connect(self.overlay.clear_canvas)
        c_layout.addWidget(btn_clear)

        # Close toolbar
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.setStyleSheet("background-color: #DC2626; color: #FFFFFF; border-radius: 12px; border: none; font-weight: 800;")
        btn_close.clicked.connect(self._close_all)
        c_layout.addWidget(btn_close)

        layout.addWidget(card)

        # Initial selection: PEN
        self._select_mode("pen", self.btn_pen)

    def _select_mode(self, mode: str, btn: QPushButton):
        self.overlay.set_tool_mode(mode)
        for b in [self.btn_mouse, self.btn_pen, self.btn_high, self.btn_rect, self.btn_laser]:
            b.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); color: #FFFFFF;")
        btn.setStyleSheet("background-color: #F97316; color: #FFFFFF; font-weight: 800; border-color: #FB923C;")

    def _close_all(self):
        self.overlay.close()
        self.close()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and hasattr(self, '_drag_pos'):
            self.move(event.globalPos() - self._drag_pos)
            event.accept()
