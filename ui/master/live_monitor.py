from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from network.master_server import master_control, master_stream
from core.protocol import CMD_REMOTE_LOCK, CMD_REMOTE_LOGOUT, CMD_REMOTE_INPUT, CMD_SCREEN_STREAM_START, CMD_SCREEN_STREAM_STOP
from ui.fluent_styles import DARK_THEME_QSS
from ui.master.task_manager import RemoteTaskManagerDialog
from ui.master.chat_window import MasterChatDialog
from core.logger import app_logger

class LiveMonitorDialog(QDialog):
    """High-Resolution Screen Viewer and Remote Control Window for a specific workstation."""

    def __init__(self, pc_name: str, parent=None):
        super().__init__(parent)
        self.pc_name = pc_name
        self.setWindowTitle(f"DataCore - التحكم والمراقبة المباشرة: {pc_name}")
        self.resize(1100, 720)
        self.setStyleSheet(DARK_THEME_QSS)
        self.remote_control_enabled = False

        # Request high FPS mode from client
        master_control.send_command(self.pc_name, CMD_SCREEN_STREAM_START)

        self._init_ui()

        # Frame poll timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_frame)
        self.timer.start(50)  # 20 FPS refresh

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Control Bar
        bar = QFrame()
        bar.setObjectName("ElevatedCard")
        b_layout = QHBoxLayout(bar)
        b_layout.setContentsMargins(15, 8, 15, 8)
        b_layout.setSpacing(12)

        lbl_info = QLabel(f"🖥️ <b>{self.pc_name}</b> (مراقبة حية)")
        lbl_info.setStyleSheet("font-size: 14px; color: #FFFFFF;")
        b_layout.addWidget(lbl_info)

        b_layout.addStretch()

        self.btn_control = QPushButton("🎮 تفعيل التحكم بالماوس والكيبورد")
        self.btn_control.setCheckable(True)
        self.btn_control.clicked.connect(self._toggle_remote_control)
        b_layout.addWidget(self.btn_control)

        self.btn_task_mgr = QPushButton("⚡ مدير المهام")
        self.btn_task_mgr.setCursor(Qt.PointingHandCursor)
        self.btn_task_mgr.clicked.connect(self._open_task_manager)
        b_layout.addWidget(self.btn_task_mgr)

        self.btn_chat = QPushButton("💬 محادثة")
        self.btn_chat.setCursor(Qt.PointingHandCursor)
        self.btn_chat.clicked.connect(self._open_chat)
        b_layout.addWidget(self.btn_chat)

        self.btn_usb = QPushButton("🔒 قفل USB")
        self.btn_usb.setCheckable(True)
        self.btn_usb.clicked.connect(self._toggle_usb)
        b_layout.addWidget(self.btn_usb)

        # Lower hand button if hand is raised
        self.btn_lower_hand = QPushButton("✋ إنزال اليد")
        self.btn_lower_hand.setStyleSheet("background-color: #D97706; color: #FFFFFF; font-weight: bold;")
        self.btn_lower_hand.clicked.connect(self._lower_hand_action)
        if self.pc_name not in master_control.hand_raises:
            self.btn_lower_hand.hide()
        b_layout.addWidget(self.btn_lower_hand)

        self.btn_lock = QPushButton("🔒 قفل المحطة")
        self.btn_lock.clicked.connect(self._remote_lock)
        b_layout.addWidget(self.btn_lock)

        self.btn_logout = QPushButton("🚪 تسجيل خروج")
        self.btn_logout.setObjectName("DangerButton")
        self.btn_logout.clicked.connect(self._remote_logout)
        b_layout.addWidget(self.btn_logout)

        layout.addWidget(bar)

        # Video Frame Display Area
        self.lbl_screen = QLabel()
        self.lbl_screen.setAlignment(Qt.AlignCenter)
        self.lbl_screen.setStyleSheet("background-color: #000000; border-radius: 8px;")
        self.lbl_screen.setMouseTracking(True)
        self.lbl_screen.mouseMoveEvent = self._on_mouse_move
        self.lbl_screen.mousePressEvent = self._on_mouse_press
        self.lbl_screen.mouseReleaseEvent = self._on_mouse_release
        layout.addWidget(self.lbl_screen, stretch=1)

    def _toggle_remote_control(self, enabled: bool):
        self.remote_control_enabled = enabled
        if enabled:
            self.btn_control.setText("🛑 إيقاف التحكم المباشر")
            self.btn_control.setObjectName("PrimaryButton")
        else:
            self.btn_control.setText("🎮 تفعيل التحكم بالماوس والكيبورد")
            self.btn_control.setObjectName("")
        self.btn_control.setStyleSheet(self.btn_control.styleSheet())

    def _update_frame(self):
        raw_bytes = master_stream.latest_frames.get(self.pc_name)
        if raw_bytes:
            pixmap = QPixmap()
            if pixmap.loadFromData(raw_bytes):
                scaled = pixmap.scaled(self.lbl_screen.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.lbl_screen.setPixmap(scaled)

    def _map_coordinates(self, event) -> tuple[int, int]:
        """Maps click position in label to client screen coordinate."""
        pixmap = self.lbl_screen.pixmap()
        if not pixmap:
            return 0, 0
        w = self.lbl_screen.width()
        h = self.lbl_screen.height()
        pw = pixmap.width()
        ph = pixmap.height()
        
        # Calculate padding
        x_offset = (w - pw) // 2
        y_offset = (h - ph) // 2

        click_x = event.x() - x_offset
        click_y = event.y() - y_offset

        if click_x < 0 or click_y < 0 or click_x > pw or click_y > ph:
            return 0, 0

        # Assume client resolution 1920x1080 standard
        norm_x = int((click_x / pw) * 1920)
        norm_y = int((click_y / ph) * 1080)
        return norm_x, norm_y

    def _on_mouse_move(self, event):
        if not self.remote_control_enabled:
            return
        rx, ry = self._map_coordinates(event)
        master_control.send_command(self.pc_name, CMD_REMOTE_INPUT, {"type": "mouse_move", "x": rx, "y": ry})

    def _on_mouse_press(self, event):
        if not self.remote_control_enabled:
            return
        rx, ry = self._map_coordinates(event)
        btn = "left" if event.button() == Qt.LeftButton else "right"
        master_control.send_command(self.pc_name, CMD_REMOTE_INPUT, {"type": "mouse_click", "button": btn, "action": "down"})

    def _on_mouse_release(self, event):
        if not self.remote_control_enabled:
            return
        btn = "left" if event.button() == Qt.LeftButton else "right"
        master_control.send_command(self.pc_name, CMD_REMOTE_INPUT, {"type": "mouse_click", "button": btn, "action": "up"})

    def _remote_lock(self):
        master_control.send_command(self.pc_name, CMD_REMOTE_LOCK)

    def _remote_logout(self):
        master_control.send_command(self.pc_name, CMD_REMOTE_LOGOUT)

    def _open_task_manager(self):
        dlg = RemoteTaskManagerDialog(self.pc_name, self)
        dlg.exec_()

    def _open_chat(self):
        dlg = MasterChatDialog(self.pc_name, self)
        dlg.exec_()

    def _toggle_usb(self, locked: bool):
        master_control.set_usb_lock(self.pc_name, locked)
        if locked:
            self.btn_usb.setText("🔓 فتح USB")
            self.btn_usb.setStyleSheet("background-color: #B91C1C; color: #FFFFFF;")
        else:
            self.btn_usb.setText("🔒 قفل USB")
            self.btn_usb.setStyleSheet("")

    def _lower_hand_action(self):
        master_control.lower_hand(self.pc_name)
        self.btn_lower_hand.hide()

    def closeEvent(self, event):
        self.timer.stop()
        # Revert to low FPS thumbnail streaming
        master_control.send_command(self.pc_name, CMD_SCREEN_STREAM_STOP)
        super().closeEvent(event)
