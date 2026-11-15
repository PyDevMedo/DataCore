import math
from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QPainterPath, QFont

class DonutChartWidget(QWidget):
    """Modern glowing Donut Chart widget for storage allocation visualization."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(120, 120)
        # Slices: (label, percent, color_hex)
        self.slices = [
            ("User_1", 25, "#EC4899"),  # Pink
            ("User_2", 20, "#06B6D4"),  # Cyan
            ("User_3", 20, "#10B981"),  # Emerald Green
            ("User_4", 18, "#3B82F6"),  # Blue
            ("User_5", 17, "#F97316"),  # Orange
        ]

    def set_data(self, data):
        self.slices = data
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        size = min(w, h) - 16
        rect = QRectF((w - size) / 2, (h - size) / 2, size, size)

        start_angle = 90.0 * 16
        total = sum(s[1] for s in self.slices)

        if not self.slices or total == 0:
            # Draw subtle empty ring
            painter.setPen(QPen(QColor("#232A3B"), 12))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(rect)
        else:
            for label, val, color_hex in self.slices:
                if total <= 0:
                    continue
                span_angle = -(val / total) * 360.0 * 16
                color = QColor(color_hex)
                painter.setPen(QPen(QColor("#151821"), 3))
                painter.setBrush(QBrush(color))
                painter.drawPie(rect, int(start_angle), int(span_angle))
                start_angle += span_angle

        # Inner cutout hole for donut effect
        hole_ratio = 0.58
        hole_size = size * hole_ratio
        hole_rect = QRectF((w - hole_size) / 2, (h - hole_size) / 2, hole_size, hole_size)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#161A26")))
        painter.drawEllipse(hole_rect)


class WaveChartWidget(QWidget):
    """High-tech Dual-Curve LAN Activity Spline Chart with glowing gradients."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(220, 110)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        padding_left = 32
        padding_right = 14
        padding_top = 10
        padding_bottom = 22

        plot_w = w - padding_left - padding_right
        plot_h = h - padding_top - padding_bottom

        # Grid lines and Y-axis labels
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#64748B"))
        y_labels = ["400", "300", "200", "100"]
        for i, val in enumerate(y_labels):
            y_pos = padding_top + (i * plot_h / 3)
            painter.drawText(0, int(y_pos + 4), padding_left - 6, 12, Qt.AlignRight, val)
            
            # Subtle grid line
            painter.setPen(QPen(QColor(255, 255, 255, 12), 1, Qt.DotLine))
            painter.drawLine(int(padding_left), int(y_pos), int(w - padding_right), int(y_pos))
            painter.setPen(QColor("#64748B"))

        # X-axis timeline labels
        x_labels = ["10h", "20h", "30h", "10h", "20h", "30h", "80b"]
        for i, lbl in enumerate(x_labels):
            x_pos = padding_left + (i * plot_w / (len(x_labels) - 1))
            painter.drawText(int(x_pos - 12), int(h - padding_bottom + 5), 26, 14, Qt.AlignCenter, lbl)

        # Wave Points 1 (Cyan Curve)
        pts1 = [
            (0.0, 0.90),
            (0.18, 0.45),
            (0.35, 0.50),
            (0.52, 0.75),
            (0.70, 0.25),
            (0.85, 0.38),
            (1.0, 0.15)
        ]

        # Wave Points 2 (Purple Curve)
        pts2 = [
            (0.0, 0.95),
            (0.20, 0.85),
            (0.40, 0.70),
            (0.55, 0.85),
            (0.72, 0.40),
            (0.88, 0.30),
            (1.0, 0.60)
        ]

        def create_path(pts):
            path = QPainterPath()
            coords = []
            for rx, ry in pts:
                px = padding_left + rx * plot_w
                py = padding_top + ry * plot_h
                coords.append(QPointF(px, py))

            path.moveTo(coords[0])
            for i in range(len(coords) - 1):
                p0 = coords[i]
                p1 = coords[i + 1]
                cpx1 = p0.x() + (p1.x() - p0.x()) / 2
                cpy1 = p0.y()
                cpx2 = p0.x() + (p1.x() - p0.x()) / 2
                cpy2 = p1.y()
                path.cubicTo(cpx1, cpy1, cpx2, cpy2, p1.x(), p1.y())
            return path, coords

        # Draw Curve 2 (Purple) with gradient fill
        path2, coords2 = create_path(pts2)
        fill2 = QPainterPath(path2)
        fill2.lineTo(padding_left + plot_w, padding_top + plot_h)
        fill2.lineTo(padding_left, padding_top + plot_h)
        fill2.closeSubpath()

        grad2 = QLinearGradient(0, padding_top, 0, padding_top + plot_h)
        grad2.setColorAt(0.0, QColor(217, 70, 239, 90))
        grad2.setColorAt(1.0, QColor(217, 70, 239, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad2))
        painter.drawPath(fill2)

        painter.setPen(QPen(QColor("#D946EF"), 2.2))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path2)

        # Draw Curve 1 (Cyan) with gradient fill
        path1, coords1 = create_path(pts1)
        fill1 = QPainterPath(path1)
        fill1.lineTo(padding_left + plot_w, padding_top + plot_h)
        fill1.lineTo(padding_left, padding_top + plot_h)
        fill1.closeSubpath()

        grad1 = QLinearGradient(0, padding_top, 0, padding_top + plot_h)
        grad1.setColorAt(0.0, QColor(6, 182, 212, 100))
        grad1.setColorAt(1.0, QColor(6, 182, 212, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad1))
        painter.drawPath(fill1)

        painter.setPen(QPen(QColor("#06B6D4"), 2.2))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path1)
