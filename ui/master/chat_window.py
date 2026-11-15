from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QScrollArea, QComboBox, QFrame, QWidget
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QFont
from network.master_server import master_control
from datetime import datetime

class MasterChatDialog(QDialog):
    """Central LAN Chat Cockpit for Teacher and System Administrator."""

    def __init__(self, target_pc: str = "ALL", parent=None):
        super().__init__(parent)
        self.target_pc = target_pc
        self.setWindowTitle("DataCore - محادثة المعمل المباشرة مع الطلاب")
        self.resize(500, 600)
        self.setStyleSheet("""
            QDialog {
                background-color: #0C101A;
                color: #FFFFFF;
                font-family: "Segoe UI", "Cairo", sans-serif;
            }
            QComboBox {
                background-color: #161B29;
                border: 1px solid #242D42;
                border-radius: 8px;
                padding: 6px 12px;
                color: #FFFFFF;
                font-weight: 700;
            }
            QComboBox::drop-down {
                border: none;
            }
            QScrollArea {
                background: transparent;
                border: 1px solid #1C2337;
                border-radius: 10px;
            }
        """)

        self._init_ui()
        self._reload_history()
        master_control.register_chat_callback(self._on_incoming_chat)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # Header with Recipient Selector
        top_h = QHBoxLayout()
        lbl_to = QLabel("المستلم:")
        lbl_to.setStyleSheet("font-size: 13px; font-weight: 800; color: #94A3B8;")
        top_h.addWidget(lbl_to)

        self.cb_targets = QComboBox()
        self.cb_targets.addItem("الكل (بث جماعي لكافة الأجهزة)", "ALL")
        
        # Populate active workstations
        with master_control._clients_lock:
            for pc, info in master_control.active_clients.items():
                u = info.get("user") or "جاهز"
                self.cb_targets.addItem(f"💻 {pc} ({u})", pc)

        # If target_pc is specified but not in active clients list yet, add it
        if self.target_pc and self.target_pc != "ALL":
            idx = self.cb_targets.findData(self.target_pc)
            if idx < 0:
                self.cb_targets.addItem(f"💻 {self.target_pc}", self.target_pc)
                idx = self.cb_targets.findData(self.target_pc)
            self.cb_targets.setCurrentIndex(idx)

        self.cb_targets.currentIndexChanged.connect(self._reload_history)
        top_h.addWidget(self.cb_targets, stretch=1)
        layout.addLayout(top_h)

        # Notification banner inside dialog when message arrives from another student
        self.lbl_switch_alert = QLabel()
        self.lbl_switch_alert.setStyleSheet("""
            background-color: rgba(245, 158, 11, 0.2);
            color: #FBBF24;
            border: 1px solid #F59E0B;
            border-radius: 8px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 700;
        """)
        self.lbl_switch_alert.setCursor(Qt.PointingHandCursor)
        self.lbl_switch_alert.mousePressEvent = self._on_switch_alert_clicked
        self.lbl_switch_alert.hide()
        layout.addWidget(self.lbl_switch_alert)

        # Chat Bubble History
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.chat_layout = QVBoxLayout(self.container)
        self.chat_layout.setContentsMargins(10, 10, 10, 10)
        self.chat_layout.setSpacing(10)
        self.chat_layout.addStretch()
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, stretch=1)

        # Quick Messages Chips
        chips_h = QHBoxLayout()
        chips_h.setSpacing(6)
        chips = [
            "📢 انتبهوا للشاشة",
            "🚀 ابدأوا التمرين الآن",
            "⏳ تبقت 5 دقائق فقط",
            "👏 أحسنتم عملاً"
        ]
        for chip in chips:
            btn = QPushButton(chip)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #171E30;
                    color: #94A3B8;
                    border: 1px solid #232D48;
                    border-radius: 12px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    color: #FFFFFF;
                    border-color: #F97316;
                    background-color: #242E48;
                }
            """)
            btn.clicked.connect(lambda _, text=chip: self._quick_send(text))
            chips_h.addWidget(btn)
        chips_h.addStretch()
        layout.addLayout(chips_h)

        # Input Row
        inp_h = QHBoxLayout()
        inp_h.setSpacing(8)

        self.txt_msg = QLineEdit()
        self.txt_msg.setPlaceholderText("اكتب ردك هنا واضغط Enter للإرسال...")
        self.txt_msg.setStyleSheet("""
            QLineEdit {
                background-color: #141824;
                border: 1px solid #232B3E;
                border-radius: 8px;
                padding: 10px 14px;
                color: #FFFFFF;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #F97316;
                background-color: #1A2133;
            }
        """)
        self.txt_msg.returnPressed.connect(self._send_message)
        inp_h.addWidget(self.txt_msg, stretch=1)

        self.btn_send = QPushButton("إرسال 📤")
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #F97316;
            }
        """)
        self.btn_send.clicked.connect(self._send_message)
        inp_h.addWidget(self.btn_send)

        layout.addLayout(inp_h)

    def _reload_history(self):
        """Clears and re-renders messages from master_control.chat_history matching selected target."""
        # Clear existing bubbles (all except last stretch)
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        selected_target = self.cb_targets.currentData() or "ALL"

        for item in master_control.chat_history:
            msg_pc = item.get("pc_name") or item.get("target") or "ALL"
            msg_target = item.get("target") or "ALL"
            is_self = bool(item.get("from_admin", False))

            # Include message if matches current filter
            show = False
            if selected_target == "ALL":
                show = True
            elif msg_pc == selected_target or msg_target == selected_target or msg_target == "ALL":
                show = True

            if show:
                sender_label = "أنت" if is_self else f"👤 {item.get('user', 'طالب')} ({msg_pc})"
                self.add_bubble(sender_label, item.get("message", ""), is_self=is_self, time_str=item.get("time", ""))

    def _quick_send(self, text: str):
        self.txt_msg.setText(text)
        self._send_message()

    def _send_message(self):
        text = self.txt_msg.text().strip()
        if not text:
            return

        target = self.cb_targets.currentData() or "ALL"
        master_control.send_chat(target, text, sender="المدير")
        
        target_label = self.cb_targets.currentText()
        self.add_bubble(f"أنت ⬅️ {target_label}", text, is_self=True)
        self.txt_msg.clear()
        self.txt_msg.setFocus()

    def add_bubble(self, sender: str, text: str, is_self: bool = False, time_str: str = ""):
        t_str = time_str or datetime.now().strftime("%H:%M")

        bubble = QFrame()
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(12, 8, 12, 8)
        b_layout.setSpacing(3)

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
            lbl_sender.setStyleSheet("color: #FED7AA; font-size: 10px; font-weight: 700;")
            lbl_msg.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 600;")
        else:
            bubble.setStyleSheet("""
                QFrame {
                    background-color: #1E293B;
                    border: 1px solid #334155;
                    border-radius: 12px;
                    border-bottom-left-radius: 2px;
                }
            """)
            lbl_sender.setStyleSheet("color: #38BDF8; font-size: 10px; font-weight: 700;")
            lbl_msg.setStyleSheet("color: #F8FAFC; font-size: 12px; font-weight: 600;")

        b_layout.addWidget(lbl_sender)
        b_layout.addWidget(lbl_msg)

        # Insert before stretch at bottom
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
        QTimer.singleShot(50, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def _on_incoming_chat(self, chat_data: dict):
        """Thread-safe entry point from network thread."""
        QTimer.singleShot(0, lambda: self._handle_incoming_gui(chat_data))

    def _handle_incoming_gui(self, chat_data: dict):
        pc = chat_data.get("pc_name", "")
        user = chat_data.get("user", "طالب")
        msg = chat_data.get("message", "")
        time_str = chat_data.get("time", "")

        # Ensure pc is in cb_targets
        if pc and self.cb_targets.findData(pc) < 0:
            self.cb_targets.addItem(f"💻 {pc} ({user})", pc)

        curr_target = self.cb_targets.currentData() or "ALL"

        if curr_target in ("ALL", pc):
            sender_label = f"👤 {user} ({pc})"
            self.add_bubble(sender_label, msg, is_self=False, time_str=time_str)
            self.lbl_switch_alert.hide()
        else:
            # Alert teacher that another student sent a message with one-click switch
            self.pending_switch_pc = pc
            self.lbl_switch_alert.setText(f"💬 رسالة جديدة من {user} ({pc}): \"{msg[:35]}...\" — اضغط هنا للانتقال لمحادثته")
            self.lbl_switch_alert.show()

        # Play sound beep
        try:
            import ctypes
            ctypes.windll.user32.MessageBeep(0x40)
        except Exception:
            pass

    def _on_switch_alert_clicked(self, event):
        target_pc = getattr(self, "pending_switch_pc", None)
        if target_pc:
            idx = self.cb_targets.findData(target_pc)
            if idx >= 0:
                self.cb_targets.setCurrentIndex(idx)
        self.lbl_switch_alert.hide()
