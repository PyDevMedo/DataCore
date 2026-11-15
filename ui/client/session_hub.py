import socket
import struct
import threading
import time
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QApplication, QDialog, QLineEdit, QScrollArea
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPixmap
from config import config, LOGO_PATH
from core.logger import app_logger
from ui.client.change_password import UserChangePasswordDialog
from ui.master.dashboard import make_circular_pixmap

class AnnouncementBannerWidget(QWidget):
    """Urgent announcement toast from Master Admin sliding in at top-center."""

    def __init__(self, message: str, sender: str = "الإدارة", parent=None):
        super().__init__(parent)
        self.message = message
        self.sender = sender

        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(540, 110)
        self._init_ui()
        self._position_banner()

        # Play soft chime
        try:
            import ctypes
            ctypes.windll.user32.MessageBeep(0x40)
        except Exception:
            pass

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        card = QFrame()
        card.setObjectName("AnnounceCard")
        card.setStyleSheet("""
            QFrame#AnnounceCard {
                background-color: rgba(14, 18, 30, 0.96);
                border: 1.5px solid #F97316;
                border-radius: 20px;
            }
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 14, 20, 14)
        c_layout.setSpacing(8)

        top_h = QHBoxLayout()
        lbl_head = QLabel(f"📢 إشعار وتنبيه من {self.sender}")
        lbl_head.setStyleSheet("color: #F97316; font-size: 14px; font-weight: 800;")
        top_h.addWidget(lbl_head)
        top_h.addStretch()

        btn_close = QPushButton("إغلاق ✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.12);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 10px;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.25);
            }
        """)
        btn_close.clicked.connect(self.close)
        top_h.addWidget(btn_close)
        c_layout.addLayout(top_h)

        lbl_msg = QLabel(self.message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 600; line-height: 1.4;")
        c_layout.addWidget(lbl_msg)

        layout.addWidget(card)

    def _position_banner(self):
        geo = QApplication.primaryScreen().geometry()
        x = (geo.width() - self.width()) // 2
        y = 30
        self.move(x, y)


class TeacherBroadcastViewer(QWidget):
    """Full-screen viewer displaying the Master/Teacher's screen broadcast live."""

    frame_received = pyqtSignal(QPixmap)

    def __init__(self, master_ip: str, port: int = 48504, parent=None):
        super().__init__(parent)
        self.master_ip = master_ip
        self.port = port
        self.is_running = True
        self._thread: Optional[threading.Thread] = None

        self.setWindowTitle("DataCore - بث شاشة المحاضر المباشر")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setStyleSheet("background-color: #000000;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top overlay banner
        top_bar = QFrame()
        top_bar.setFixedHeight(40)
        top_bar.setStyleSheet("background-color: rgba(15, 20, 32, 0.88); border-bottom: 2px solid #F97316;")
        tb_h = QHBoxLayout(top_bar)
        tb_h.setContentsMargins(20, 0, 20, 0)
        
        lbl_status = QLabel("🔴 بث شاشة المحاضر المباشر (Teacher Mode) — اضغط Esc للخروج")
        lbl_status.setStyleSheet("color: #FFFFFF; font-weight: 700; font-size: 12px;")
        tb_h.addWidget(lbl_status)
        tb_h.addStretch()

        btn_exit = QPushButton("✕ خروج من البث")
        btn_exit.setCursor(Qt.PointingHandCursor)
        btn_exit.setStyleSheet("color: #F87171; background: transparent; border: none; font-weight: bold; font-size: 12px;")
        btn_exit.clicked.connect(self.close)
        tb_h.addWidget(btn_exit)
        layout.addWidget(top_bar)

        self.lbl_screen = QLabel("⏳ جاري الاتصال بشاشة المحاضر...")
        self.lbl_screen.setAlignment(Qt.AlignCenter)
        self.lbl_screen.setStyleSheet("background: #000000; color: #94A3B8; font-size: 15px; font-weight: bold;")
        layout.addWidget(self.lbl_screen, stretch=1)

        self.frame_received.connect(self.update_frame)

        # Background thread to receive live frames from teacher broadcaster
        self._thread = threading.Thread(target=self._receive_frames_loop, daemon=True, name="BroadcastViewerReceiver")
        self._thread.start()

    def _receive_frames_loop(self):
        retry_count = 0
        while self.is_running and retry_count < 8:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(4.0)
                sock.connect((self.master_ip, self.port))
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.settimeout(None)
                app_logger.info(f"Connected to Teacher screen broadcast on {self.master_ip}:{self.port}")

                while self.is_running:
                    raw_len = sock.recv(4)
                    if not raw_len or len(raw_len) < 4:
                        break
                    frame_len = struct.unpack("!I", raw_len)[0]

                    buffer = bytearray()
                    while len(buffer) < frame_len and self.is_running:
                        chunk = sock.recv(min(frame_len - len(buffer), 64 * 1024))
                        if not chunk:
                            break
                        buffer.extend(chunk)

                    if len(buffer) == frame_len:
                        pix = QPixmap()
                        pix.loadFromData(bytes(buffer), "JPEG")
                        if not pix.isNull():
                            self.frame_received.emit(pix)

                sock.close()
            except Exception as e:
                app_logger.debug(f"Teacher broadcast viewer receive error: {e}")
                retry_count += 1
                time.sleep(1.0)

    def update_frame(self, pixmap: QPixmap):
        if not pixmap.isNull():
            scaled = pixmap.scaled(self.lbl_screen.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_screen.setPixmap(scaled)

    def closeEvent(self, event):
        self.is_running = False
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

class WelcomeToastWidget(QWidget):
    """Sleek floating welcome banner appearing for 4 seconds upon login."""

    def __init__(self, username: str, parent=None):
        super().__init__(parent)
        self.username = username

        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(340, 68)
        self._init_ui()
        self._position_toast()

        # Auto-dismiss timer (4 seconds)
        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.timeout.connect(self.close)
        self.dismiss_timer.start(4000)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        card = QFrame()
        card.setObjectName("ToastCard")
        card.setStyleSheet("""
            QFrame#ToastCard {
                background-color: rgba(15, 20, 32, 0.94);
                border: 1px solid rgba(249, 115, 22, 0.5);
                border-radius: 16px;
            }
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(16, 8, 16, 8)
        c_layout.setSpacing(2)

        top_h = QHBoxLayout()
        lbl_welcome = QLabel(f"🎉 مرحباً بك، {self.username}!")
        lbl_welcome.setStyleSheet("font-size: 13px; font-weight: 800; color: #FFFFFF;")
        top_h.addWidget(lbl_welcome)
        top_h.addStretch()

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(18, 18)
        btn_close.setStyleSheet("background: transparent; color: #94A3B8; font-size: 10px; border: none;")
        btn_close.clicked.connect(self.close)
        top_h.addWidget(btn_close)
        c_layout.addLayout(top_h)

        lbl_info = QLabel("تم تسجيل الدخول بنجاح. نتمنى لك جلسة عمل موفقة!")
        lbl_info.setStyleSheet("color: #94A3B8; font-size: 11px;")
        c_layout.addWidget(lbl_info)

        layout.addWidget(card)

    def _position_toast(self):
        geo = QApplication.primaryScreen().geometry()
        # Bottom-right corner
        self.move(geo.width() - self.width() - 25, geo.height() - self.height() - 60)


class StudentChatDialog(QDialog):
    """Direct LAN Chat Window connecting the student with the Teacher / Admin."""

    def __init__(self, username: str, client_service=None, parent=None):
        super().__init__(parent)
        self.username = username
        self.service = client_service
        self.setWindowTitle("DataCore - محادثة المعمل مع الأستاذ")
        self.setFixedSize(380, 480)
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #0E121E;
                color: #FFFFFF;
            }
        """)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Header
        top_h = QHBoxLayout()
        lbl_head = QLabel("💬 محادثة مباشرة مع الأستاذ")
        lbl_head.setStyleSheet("font-size: 14px; font-weight: 800; color: #F97316;")
        top_h.addWidget(lbl_head)
        top_h.addStretch()
        layout.addLayout(top_h)

        # Chat scroll area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("background: transparent; border: 1px solid #1E2538; border-radius: 10px;")
        
        self.container = QWidget()
        self.chat_layout = QVBoxLayout(self.container)
        self.chat_layout.setContentsMargins(8, 8, 8, 8)
        self.chat_layout.setSpacing(8)
        self.chat_layout.addStretch()
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, stretch=1)

        # Input row
        inp_h = QHBoxLayout()
        inp_h.setSpacing(8)

        self.txt_msg = QLineEdit()
        self.txt_msg.setPlaceholderText("اكتب رسالتك هنا واضغط Enter...")
        self.txt_msg.setStyleSheet("""
            QLineEdit {
                background-color: #161B29;
                border: 1px solid #242D42;
                border-radius: 8px;
                padding: 8px 12px;
                color: #FFFFFF;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #F97316;
            }
        """)
        self.txt_msg.returnPressed.connect(self._send_message)
        inp_h.addWidget(self.txt_msg, stretch=1)

        self.btn_send = QPushButton("إرسال 📤")
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background-color: #F97316;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #EA580C;
            }
        """)
        self.btn_send.clicked.connect(self._send_message)
        inp_h.addWidget(self.btn_send)

        layout.addLayout(inp_h)

        # Load conversation history if any
        if self.service and hasattr(self.service, "chat_history"):
            for item in self.service.chat_history:
                self.add_bubble(item["sender"], item["message"], is_self=item.get("is_self", False), time_str=item.get("time", ""))

    def _send_message(self):
        text = self.txt_msg.text().strip()
        if not text:
            return
        if self.service:
            self.service.send_chat(text)
        self.add_bubble("أنت", text, is_self=True)
        self.txt_msg.clear()

    def add_bubble(self, sender: str, text: str, is_self: bool = False, time_str: str = ""):
        from datetime import datetime
        t_str = time_str or datetime.now().strftime("%H:%M")

        bubble = QFrame()
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(10, 6, 10, 6)
        b_layout.setSpacing(2)

        lbl_sender = QLabel(f"{sender} • {t_str}")
        lbl_msg = QLabel(text)
        lbl_msg.setWordWrap(True)

        if is_self:
            bubble.setStyleSheet("""
                QFrame {
                    background-color: #C2410C;
                    border-radius: 12px;
                    border-bottom-right-radius: 2px;
                }
            """)
            lbl_sender.setStyleSheet("color: #FED7AA; font-size: 9px; font-weight: 700;")
            lbl_msg.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 600;")
        else:
            bubble.setStyleSheet("""
                QFrame {
                    background-color: #1E293B;
                    border-radius: 12px;
                    border-bottom-left-radius: 2px;
                }
            """)
            lbl_sender.setStyleSheet("color: #38BDF8; font-size: 9px; font-weight: 700;")
            lbl_msg.setStyleSheet("color: #F8FAFC; font-size: 12px; font-weight: 600;")

        b_layout.addWidget(lbl_sender)
        b_layout.addWidget(lbl_msg)

        # Insert before stretch
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
        QTimer.singleShot(50, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def closeEvent(self, event):
        event.ignore()
        self.hide()


class WorkspaceDockWidget(QWidget):
    """Dynamic Island / Floating Glass Dock offering sleek user profile and session controls."""

    logout_requested = pyqtSignal()

    def __init__(self, username: str, client_service=None, parent=None):
        super().__init__(parent)
        self.username = username
        self.service = client_service
        self.is_collapsed = True
        self.chat_dialog = None

        if self.service:
            self.service.on_hand_lowered_cb = self._on_hand_lowered
            self.service.on_chat_received_cb = self._on_chat_received

        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._init_ui()
        self.reposition()

    def _init_ui(self):
        self.root_layout = QHBoxLayout(self)
        self.root_layout.setContentsMargins(0, 0, 0, 0)

        # 1. Expanded Dock Container
        self.dock_container = QFrame()
        self.dock_container.setObjectName("DockExpanded")
        self.dock_container.setStyleSheet("""
            QFrame#DockExpanded {
                background-color: rgba(12, 16, 26, 0.93);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-top: 1.5px solid rgba(249, 115, 22, 0.7);
                border-radius: 22px;
            }
        """)
        d_layout = QHBoxLayout(self.dock_container)
        d_layout.setContentsMargins(14, 5, 12, 5)
        d_layout.setSpacing(10)

        # Section A: Logo & User Name
        user_h = QHBoxLayout()
        user_h.setSpacing(8)
        lbl_avatar = QLabel()
        c_pix = make_circular_pixmap(LOGO_PATH, size=22)
        if not c_pix.isNull():
            lbl_avatar.setPixmap(c_pix)
        else:
            lbl_avatar.setText("👤")
            lbl_avatar.setStyleSheet("font-size: 14px; color: #F97316;")
        user_h.addWidget(lbl_avatar)

        self.lbl_uname = QLabel(self.username)
        self.lbl_uname.setStyleSheet("font-weight: 800; color: #FFFFFF; font-size: 13px;")
        user_h.addWidget(self.lbl_uname)
        d_layout.addLayout(user_h)

        # Divider
        d_layout.addWidget(self._make_divider())

        # Section B: Raise Hand Button
        self.btn_raise_hand = QPushButton("✋ طلب مساعدة")
        self.btn_raise_hand.setCursor(Qt.PointingHandCursor)
        self._update_raise_hand_btn(False)
        self.btn_raise_hand.clicked.connect(self._toggle_raise_hand)
        d_layout.addWidget(self.btn_raise_hand)

        # Section C: Chat Button
        self.btn_chat = QPushButton("💬 محادثة")
        self.btn_chat.setCursor(Qt.PointingHandCursor)
        self.btn_chat.setStyleSheet("""
            QPushButton {
                background-color: rgba(56, 189, 248, 0.15);
                color: #38BDF8;
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 10px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(56, 189, 248, 0.28);
                color: #FFFFFF;
            }
        """)
        self.btn_chat.clicked.connect(self._toggle_chat)
        d_layout.addWidget(self.btn_chat)

        # Divider
        d_layout.addWidget(self._make_divider())

        # Section D: Change Password Button
        self.btn_change_pwd = QPushButton("🔑 كلمة المرور")
        self.btn_change_pwd.setCursor(Qt.PointingHandCursor)
        self.btn_change_pwd.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #E2E8F0;
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 10px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.18);
                color: #FFFFFF;
            }
        """)
        self.btn_change_pwd.clicked.connect(self._open_change_password)
        d_layout.addWidget(self.btn_change_pwd)

        # Divider
        d_layout.addWidget(self._make_divider())

        # Section E: Logout Button
        self.btn_logout = QPushButton("خروج 🚪")
        self.btn_logout.setCursor(Qt.PointingHandCursor)
        self.btn_logout.setStyleSheet("""
            QPushButton {
                background-color: rgba(220, 38, 38, 0.85);
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 800;
            }
            QPushButton:hover {
                background-color: #DC2626;
            }
            QPushButton:pressed {
                background-color: #991B1B;
            }
        """)
        self.btn_logout.clicked.connect(self._confirm_logout)
        d_layout.addWidget(self.btn_logout)

        # Collapse Button
        self.btn_toggle = QPushButton("▲")
        self.btn_toggle.setFixedSize(22, 22)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94A3B8;
                border: none;
                font-size: 10px;
                font-weight: 800;
            }
            QPushButton:hover {
                color: #FFFFFF;
            }
        """)
        self.btn_toggle.clicked.connect(self.toggle_collapsed)
        d_layout.addWidget(self.btn_toggle)

        # 2. Compact Minimized Pill
        self.compact_container = QFrame()
        self.compact_container.setObjectName("DockCompact")
        self.compact_container.setStyleSheet("""
            QFrame#DockCompact {
                background-color: rgba(12, 16, 26, 0.94);
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 16px;
            }
        """)
        c_layout = QHBoxLayout(self.compact_container)
        c_layout.setContentsMargins(10, 3, 8, 3)
        c_layout.setSpacing(6)

        self.lbl_compact_info = QLabel(f"👤 {self.username}")
        self.lbl_compact_info.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 700;")
        c_layout.addWidget(self.lbl_compact_info)

        btn_expand = QPushButton("▼")
        btn_expand.setFixedSize(18, 18)
        btn_expand.setStyleSheet("background: transparent; color: #F97316; font-size: 10px; font-weight: 800; border: none;")
        btn_expand.clicked.connect(self.toggle_collapsed)
        c_layout.addWidget(btn_expand)

        self.dock_container.hide()
        self.compact_container.show()

        self.root_layout.addWidget(self.dock_container)
        self.root_layout.addWidget(self.compact_container)

    def _make_divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setStyleSheet("background-color: rgba(255, 255, 255, 0.15); width: 1px; margin: 4px 0;")
        return line

    def toggle_collapsed(self):
        self.is_collapsed = not self.is_collapsed
        if self.is_collapsed:
            self.dock_container.hide()
            self.compact_container.show()
            self.setFixedSize(140, 36)
        else:
            self.compact_container.hide()
            self.dock_container.show()
            self.setFixedSize(540, 48)
        self.reposition()

    def reposition(self):
        screen_geo = QApplication.primaryScreen().geometry()
        if not self.is_collapsed:
            self.setFixedSize(540, 48)
        else:
            self.setFixedSize(140, 36)
        # Perfectly centered at the top edge of screen
        x = (screen_geo.width() - self.width()) // 2
        y = 10
        self.move(x, y)

    def _update_raise_hand_btn(self, is_raised: bool):
        if is_raised:
            self.btn_raise_hand.setText("✋ تم طلب المساعدة...")
            self.btn_raise_hand.setStyleSheet("""
                QPushButton {
                    background-color: #D97706;
                    color: #FFFFFF;
                    border: 1px solid #F59E0B;
                    border-radius: 10px;
                    padding: 4px 10px;
                    font-size: 12px;
                    font-weight: 800;
                }
                QPushButton:hover {
                    background-color: #B45309;
                }
            """)
        else:
            self.btn_raise_hand.setText("✋ طلب مساعدة")
            self.btn_raise_hand.setStyleSheet("""
                QPushButton {
                    background-color: rgba(245, 158, 11, 0.15);
                    color: #FBBF24;
                    border: 1px solid rgba(245, 158, 11, 0.35);
                    border-radius: 10px;
                    padding: 4px 10px;
                    font-size: 12px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: rgba(245, 158, 11, 0.28);
                    color: #FFFFFF;
                }
            """)

    def _toggle_raise_hand(self):
        if not self.service:
            return
        new_state = not getattr(self.service, "is_hand_raised", False)
        self.service.raise_hand(new_state)
        self._update_raise_hand_btn(new_state)

    def _on_hand_lowered(self):
        self._update_raise_hand_btn(False)

    def _toggle_chat(self):
        if not self.chat_dialog:
            self.chat_dialog = StudentChatDialog(self.username, self.service, None)
        if self.chat_dialog.isVisible():
            self.chat_dialog.hide()
        else:
            self.chat_dialog.show()
            self.chat_dialog.raise_()
            self.chat_dialog.activateWindow()

    def _on_chat_received(self, sender: str, text: str, time_str: str):
        QTimer.singleShot(0, lambda: self._handle_chat_received_gui(sender, text, time_str))

    def _handle_chat_received_gui(self, sender: str, text: str, time_str: str):
        if not self.chat_dialog:
            self.chat_dialog = StudentChatDialog(self.username, self.service, None)
        self.chat_dialog.add_bubble(sender, text, is_self=False, time_str=time_str)
        if not self.chat_dialog.isVisible():
            self.chat_dialog.show()
        self.chat_dialog.raise_()
        self.chat_dialog.activateWindow()

        # Visual announcement popup banner right at the top of the student's screen
        try:
            self.announcement_banner = AnnouncementBannerWidget(f"💬 رسالة من {sender}:\n{text}", sender)
            self.announcement_banner.show()
        except Exception:
            pass

        # Beep notification
        try:
            import ctypes
            ctypes.windll.user32.MessageBeep(0x40)
        except Exception:
            pass

    def _open_change_password(self):
        if self.service:
            dlg = UserChangePasswordDialog(self.username, self.service, self)
            dlg.exec_()

    def _confirm_logout(self):
        from PyQt5.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
        dlg = QDialog(self)
        dlg.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        dlg.setAttribute(Qt.WA_TranslucentBackground, True)
        dlg.setFixedSize(340, 160)

        frame = QFrame(dlg)
        frame.setGeometry(0, 0, 340, 160)
        frame.setStyleSheet("""
            QFrame {
                background-color: #121624;
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 16px;
            }
        """)
        l = QVBoxLayout(frame)
        l.setContentsMargins(20, 20, 20, 18)
        l.setSpacing(14)

        lbl = QLabel("هل تريد بالتأكيد تسجيل الخروج؟\nسيتم حفظ ومزامنة كافة ملفاتك تلقائياً.")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700; line-height: 1.4;")
        l.addWidget(lbl)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(12)

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.setFixedHeight(36)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #334155;
                color: #F8FAFC;
                border: none;
                border-radius: 8px;
                font-weight: 700;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #475569; }
        """)
        btn_cancel.clicked.connect(dlg.reject)
        btn_box.addWidget(btn_cancel)

        btn_ok = QPushButton("تسجيل الخروج ➜")
        btn_ok.setFixedHeight(36)
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setStyleSheet("""
            QPushButton {
                background-color: #DC2626;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                font-weight: 800;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #EF4444; }
        """)
        btn_ok.clicked.connect(dlg.accept)
        btn_box.addWidget(btn_ok)

        l.addLayout(btn_box)

        if dlg.exec_() == QDialog.Accepted:
            self.logout_requested.emit()
