import os
import sys
import socket
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QGridLayout, QScrollArea, QStackedWidget,
    QLineEdit, QProgressBar, QApplication, QTableWidget,
    QTableWidgetItem, QHeaderView, QDialog
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QPixmap, QColor, QFont, QPainter, QBrush, QPen, QPainterPath

from config import config, LOGO_PATH, MASTER_STORAGE_DIR, PORT_CONTROL, PORT_SYNC, PORT_STREAM
from core.database import db
from network.master_server import master_control, master_stream
from workspace.delta_sync import MasterSyncServer
from workspace.quota import QuotaManager
from ui.master.user_manager import UserManagerWidget
from ui.master.live_monitor import LiveMonitorDialog
from ui.master.charts import DonutChartWidget
from ui.widgets.password_edit import PasswordEdit
from ui.master.chat_window import MasterChatDialog
from ui.master.bulk_launcher import BulkLaunchAppDialog
from ui.master.annotation import ScreenAnnotationOverlay
from core.protocol import (
    CMD_REMOTE_LOCK, CMD_REMOTE_LOGOUT,
    CMD_BROADCAST_ANNOUNCEMENT, CMD_POWER_ACTION,
    CMD_TEACHER_BROADCAST_START, CMD_TEACHER_BROADCAST_STOP,
    CMD_REMOTE_INSTALL
)
from core.logger import app_logger

DATACORE_THEME = """
QMainWindow, QWidget#CentralCanvas {
    background-color: #0A0C13;
    color: #E2E8F0;
    font-family: "Segoe UI Variable Display", "Segoe UI", "Cairo", sans-serif;
}

/* Glassmorphism Cards */
QFrame#PanelCard {
    background-color: #121520;
    border: 1px solid #1C2234;
    border-radius: 12px;
}
QFrame#PanelCard:hover {
    border-color: #2A334E;
}

/* Search Bar */
QLineEdit#SearchBox {
    background-color: #161B29;
    border: 1px solid #242D42;
    border-radius: 18px;
    padding: 7px 18px;
    color: #F8FAFC;
    font-size: 13px;
    font-weight: 500;
}
QLineEdit#SearchBox:focus {
    border-color: #F97316;
    background-color: #1A2133;
}

/* Sidebar Navigation */
QPushButton#NavBtn {
    background-color: transparent;
    color: #8E9BAE;
    border: none;
    border-radius: 10px;
    padding: 12px 18px;
    text-align: right;
    font-size: 14px;
    font-weight: 600;
}
QPushButton#NavBtn:hover {
    background-color: #171C2B;
    color: #F8FAFC;
}
QPushButton#NavBtnActive {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 12px 18px;
    text-align: right;
    font-size: 14px;
    font-weight: 800;
}

/* Device Thumbnail Card */
QFrame#PCCard {
    background-color: #10131D;
    border: 1px solid #1E2538;
    border-radius: 10px;
}
QFrame#PCCard:hover {
    border-color: #F97316;
    background-color: #131724;
}

/* Scroll Area */
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
}
QScrollBar::handle:vertical {
    background: #232B40;
    border-radius: 3px;
}

/* Table */
QTableWidget {
    background-color: #0E111A;
    border: 1px solid #1C2234;
    border-radius: 10px;
    gridline-color: #1A2030;
    outline: none;
}
QHeaderView::section {
    background-color: #141824;
    color: #94A3B8;
    padding: 10px 12px;
    border: none;
    border-bottom: 1px solid #232B3E;
    font-weight: 700;
    font-size: 12px;
}
QTableWidget::item {
    padding: 10px 12px;
    border-bottom: 1px solid #171C28;
    color: #F1F5F9;
}
QTableWidget::item:selected {
    background-color: rgba(249, 115, 22, 0.2);
    color: #FB923C;
}
"""

def make_circular_pixmap(image_path: Path, size: int = 44) -> QPixmap:
    """Clips the logo into a straight, perfectly centered antialiased circle."""
    if not image_path.exists():
        return QPixmap()

    src = QPixmap(str(image_path))
    if src.isNull():
        return QPixmap()

    out = QPixmap(size, size)
    out.fill(Qt.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    clip_path = QPainterPath()
    clip_path.addEllipse(1, 1, size - 2, size - 2)
    painter.setClipPath(clip_path)

    # Scale maintaining square aspect ratio
    scaled = src.scaled(size - 2, size - 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    x = (size - scaled.width()) // 2
    y = (size - scaled.height()) // 2
    painter.drawPixmap(x, y, scaled)

    # Outer border ring
    painter.setClipping(False)
    painter.setPen(QPen(QColor("#F97316"), 2))
    painter.drawEllipse(1, 1, size - 2, size - 2)
    painter.end()

    return out


class MiniPCCard(QFrame):
    """Clean Workstation Card representing a real connected or registered workstation."""

    clicked = pyqtSignal(str)

    def __init__(self, pc_name: str, ip: str = "", current_user: str = "", is_online: bool = False, parent=None):
        super().__init__(parent)
        self.pc_name = pc_name
        self.ip = ip
        self.current_user = current_user
        self.is_online = is_online
        self.setObjectName("PCCard")
        self.setFixedSize(120, 105)
        self.setCursor(Qt.PointingHandCursor)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Status Pill: متصل / غير متصل
        self.lbl_badge = QLabel("متصل" if self.is_online else "غير متصل")
        self.lbl_badge.setAlignment(Qt.AlignCenter)
        self.lbl_badge.setFixedHeight(18)
        self._update_badge_style()
        layout.addWidget(self.lbl_badge)

        # Screen Preview Box
        self.lbl_thumb = QLabel()
        self.lbl_thumb.setFixedHeight(50)
        self.lbl_thumb.setAlignment(Qt.AlignCenter)
        self._set_default_preview()
        layout.addWidget(self.lbl_thumb)

        # Hostname Label
        self.lbl_name = QLabel(self.pc_name)
        self.lbl_name.setAlignment(Qt.AlignCenter)
        self.lbl_name.setStyleSheet("color: #FFFFFF; font-size: 11px; font-weight: 700;")
        layout.addWidget(self.lbl_name)

    def _update_badge_style(self):
        is_hand_raised = self.pc_name in master_control.hand_raises
        if is_hand_raised:
            self.lbl_badge.setText("✋ يطلب مساعدة!")
            self.lbl_badge.setStyleSheet("""
                background-color: #D97706;
                color: #FFFFFF;
                border: 1px solid #F59E0B;
                border-radius: 6px;
                font-size: 10px;
                font-weight: 800;
            """)
            self.setStyleSheet("QFrame#PCCard { border: 2px solid #F59E0B; background-color: #171E2E; border-radius: 10px; }")
        elif self.is_online:
            self.lbl_badge.setStyleSheet("""
                background-color: rgba(16, 185, 129, 0.18);
                color: #34D399;
                border: 1px solid rgba(16, 185, 129, 0.35);
                border-radius: 6px;
                font-size: 10px;
                font-weight: 800;
            """)
            self.setStyleSheet("")
        else:
            self.lbl_badge.setStyleSheet("""
                background-color: rgba(100, 116, 139, 0.15);
                color: #94A3B8;
                border: 1px solid rgba(100, 116, 139, 0.3);
                border-radius: 6px;
                font-size: 10px;
                font-weight: 700;
            """)
            self.setStyleSheet("")

    def _set_default_preview(self):
        if self.is_online:
            self.lbl_thumb.setStyleSheet("""
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E3A8A, stop:1 #065F46);
                border-radius: 6px;
            """)
            txt = self.current_user if self.current_user else "جاهز للاستخدام"
            self.lbl_thumb.setText(f"👤 {txt}")
            self.lbl_thumb.setStyleSheet(self.lbl_thumb.styleSheet() + "color: #FFFFFF; font-size: 10px; font-weight: 600;")
        else:
            self.lbl_thumb.setStyleSheet("""
                background-color: #0B0E16;
                border-radius: 6px;
                color: #475569;
                font-size: 10px;
            """)
            self.lbl_thumb.setText("غير متصل")

    def update_data(self, is_online: bool, user: str, ip: str, thumb_bytes: bytes = None):
        self.is_online = is_online
        self.current_user = user or ""
        self.ip = ip or ""
        self.lbl_badge.setText("متصل" if is_online else "غير متصل")
        self._update_badge_style()

        if thumb_bytes:
            pix = QPixmap()
            if pix.loadFromData(thumb_bytes):
                self.lbl_thumb.setPixmap(pix.scaled(self.lbl_thumb.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.lbl_thumb.setText("")
        else:
            self._set_default_preview()

    def mousePressEvent(self, event):
        self.clicked.emit(self.pc_name)
        super().mousePressEvent(event)


class CentralVaultPage(QWidget):
    """Full-featured Central Storage Management Page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Header with Prominent "فتح التخزين" Button
        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        title = QLabel("التخزين المركزي")
        title.setStyleSheet("font-size: 20px; font-weight: 900; color: #FFFFFF;")
        subtitle = QLabel("إدارة الخزينة المركزية ومساحات تخزين سطح المكتب والمستندات للمستخدمين عبر الشبكة.")
        subtitle.setStyleSheet("color: #94A3B8; font-size: 12px;")
        v_title.addWidget(title)
        v_title.addWidget(subtitle)
        top_h.addLayout(v_title)

        top_h.addStretch()

        self.btn_open_storage = QPushButton("📁 فتح التخزين")
        self.btn_open_storage.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 9px 20px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #F97316;
            }
        """)
        self.btn_open_storage.clicked.connect(self._open_vault_folder)
        top_h.addWidget(self.btn_open_storage)

        layout.addLayout(top_h)

        # Overview Stats Row
        stats_h = QHBoxLayout()
        stats_h.setSpacing(12)

        self.card_size = self._create_stat_box("المساحة الإجمالية المستخدمة", "0 MB")
        self.card_users_count = self._create_stat_box("عدد مجلدات المستخدمين", "0 مجلد")
        self.card_path = self._create_stat_box("مسار التخزين على الجهاز", str(MASTER_STORAGE_DIR))

        stats_h.addWidget(self.card_size)
        stats_h.addWidget(self.card_users_count)
        stats_h.addWidget(self.card_path)
        layout.addLayout(stats_h)

        # Users Storage Breakdown Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "المستخدم", "المساحة المستهلكة", "السعة المخصصة", "نسبة الاستهلاك", "فتح مجلد المستخدم"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(52)
        layout.addWidget(self.table)

    def _create_stat_box(self, title: str, val: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("PanelCard")
        v = QVBoxLayout(frame)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(4)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700;")
        lbl_v = QLabel(val)
        lbl_v.setStyleSheet("color: #F8FAFC; font-size: 14px; font-weight: 800;")
        lbl_v.setObjectName("StatVal")
        v.addWidget(lbl_t)
        v.addWidget(lbl_v)
        return frame

    def _open_vault_folder(self):
        try:
            MASTER_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["explorer.exe", str(MASTER_STORAGE_DIR.resolve())])
        except Exception as e:
            app_logger.warning(f"تعذر فتح المجلد: {e}")

    def _open_user_folder(self, username: str):
        u_path = MASTER_STORAGE_DIR / username
        u_path.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(["explorer.exe", str(u_path.resolve())])
        except Exception as e:
            app_logger.warning(f"تعذر فتح مجلد المستخدم: {e}")

    def refresh_data(self):
        total_vault_bytes = QuotaManager.get_directory_size(MASTER_STORAGE_DIR)
        formatted_storage = QuotaManager.format_bytes(total_vault_bytes)
        self.card_size.findChild(QLabel, "StatVal").setText(formatted_storage)

        users = db.get_all_users()
        self.card_users_count.findChild(QLabel, "StatVal").setText(f"{len(users)} مستخدم")

        self.table.setRowCount(len(users))
        for row, u in enumerate(users):
            self.table.setRowHeight(row, 52)
            uname = u["username"]
            u_vault = MASTER_STORAGE_DIR / uname
            u_bytes = QuotaManager.get_directory_size(u_vault)
            u_formatted = QuotaManager.format_bytes(u_bytes)

            quota_mb = u.get("storage_quota_mb", 4096)
            quota_bytes = quota_mb * 1024 * 1024
            pct = int((u_bytes / quota_bytes) * 100) if quota_bytes > 0 else 0
            pct = min(pct, 100)

            item_user = QTableWidgetItem(f"👤 {uname}")
            item_used = QTableWidgetItem(u_formatted)
            item_quota = QTableWidgetItem(f"{quota_mb // 1024} جيجابايت")

            for item in (item_user, item_used, item_quota):
                item.setTextAlignment(Qt.AlignCenter)

            self.table.setItem(row, 0, item_user)
            self.table.setItem(row, 1, item_used)
            self.table.setItem(row, 2, item_quota)

            # Progress Bar Cell
            p_widget = QWidget()
            p_layout = QHBoxLayout(p_widget)
            p_layout.setContentsMargins(10, 8, 10, 8)
            p_bar = QProgressBar()
            p_bar.setRange(0, 100)
            p_bar.setValue(pct)
            p_bar.setTextVisible(True)
            p_bar.setFormat(f"%p%")
            p_bar.setFixedHeight(18)
            p_bar.setStyleSheet("""
                QProgressBar {
                    background-color: #161A24;
                    border: 1px solid #232A3B;
                    border-radius: 9px;
                    text-align: center;
                    color: #FFFFFF;
                    font-size: 11px;
                    font-weight: 700;
                }
                QProgressBar::chunk {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
                    border-radius: 8px;
                }
            """)
            p_layout.addWidget(p_bar)
            self.table.setCellWidget(row, 3, p_widget)

            # Open User Folder Button
            f_widget = QWidget()
            f_layout = QHBoxLayout(f_widget)
            f_layout.setContentsMargins(6, 4, 6, 4)
            f_layout.setAlignment(Qt.AlignCenter)

            btn_folder = QPushButton("📂 فتح مجلد الملفات")
            btn_folder.setCursor(Qt.PointingHandCursor)
            btn_folder.setFixedHeight(34)
            btn_folder.setMinimumWidth(140)
            btn_folder.setStyleSheet("""
                QPushButton {
                    background-color: #1E293B;
                    color: #FDBA74;
                    border: 1px solid #EA580C;
                    border-radius: 6px;
                    padding: 4px 14px;
                    font-size: 12px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: #EA580C;
                    color: #FFFFFF;
                    border: 1px solid #F97316;
                }
                QPushButton:pressed {
                    background-color: #C2410C;
                }
            """)
            btn_folder.clicked.connect(lambda _, name=uname: self._open_user_folder(name))
            f_layout.addWidget(btn_folder)
            self.table.setCellWidget(row, 4, f_widget)


class SendAnnouncementDialog(QDialog):
    """Admin modal to compose and broadcast an instant announcement to workstations."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DataCore - إرسال تنبيه جماعي للمحطات")
        self.setFixedSize(480, 260)
        self.setStyleSheet(DATACORE_THEME)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("📢 إرسال تنبيه أو إعلان للمحطات")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        sub = QLabel("سيظهر هذا الإشعار كشريط زجاجي عائم في قمة شاشات المستخدمين فوراً:")
        sub.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(sub)

        self.txt_msg = QLineEdit()
        self.txt_msg.setPlaceholderText("اكتب نص التنبيه هنا (مثال: يرجى حفظ أعمالكم، سيتم الإغلاق بعد قليل)...")
        self.txt_msg.setFixedHeight(44)
        self.txt_msg.setStyleSheet("background-color: #141824; border: 1px solid #232B3E; border-radius: 10px; color: #FFFFFF; padding: 0 14px; font-size: 13px;")
        layout.addWidget(self.txt_msg)

        b_layout = QHBoxLayout()
        b_layout.addStretch()

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.clicked.connect(self.reject)
        b_layout.addWidget(btn_cancel)

        btn_send = QPushButton("إرسال للجميع  ➜")
        btn_send.setCursor(Qt.PointingHandCursor)
        btn_send.setStyleSheet("background-color: #F97316; color: #FFFFFF; border-radius: 10px; padding: 8px 18px; font-weight: 800;")
        btn_send.clicked.connect(self._send)
        b_layout.addWidget(btn_send)

        layout.addLayout(b_layout)

    def _send(self):
        msg = self.txt_msg.text().strip()
        if not msg:
            return
        master_control.broadcast_command(CMD_BROADCAST_ANNOUNCEMENT, {"message": msg, "sender": "الإدارة"})
        self.accept()


class RemoteDeployDialog(QDialog):
    """Admin modal to remotely trigger silent application installation on workstations."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DataCore - تثبيت تطبيق عن بعد")
        self.setFixedSize(500, 300)
        self.setStyleSheet(DATACORE_THEME)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("📦 تثبيت وتوزيع تطبيق عن بعد (Silent Deployment)")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        sub = QLabel("أدخل مسار برنامج التثبيت أو الأمر الصامت لتنفيذه في خلفية أجهزة الشبكة:")
        sub.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(sub)

        self.txt_cmd = QLineEdit()
        self.txt_cmd.setPlaceholderText('مثال: "\\\\server\\share\\setup.exe" /quiet /norestart')
        self.txt_cmd.setFixedHeight(44)
        self.txt_cmd.setStyleSheet("background-color: #141824; border: 1px solid #232B3E; border-radius: 10px; color: #FFFFFF; padding: 0 14px; font-size: 13px; font-family: Consolas;")
        layout.addWidget(self.txt_cmd)

        note = QLabel("● يدعم ملفات .msi و .exe مع مفاتيح التثبيت الصامت (/S أو /quiet أو /qn).")
        note.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(note)

        b_layout = QHBoxLayout()
        b_layout.addStretch()

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.clicked.connect(self.reject)
        b_layout.addWidget(btn_cancel)

        btn_deploy = QPushButton("بدء التثبيت عن بعد  ➜")
        btn_deploy.setCursor(Qt.PointingHandCursor)
        btn_deploy.setStyleSheet("background-color: #0284C7; color: #FFFFFF; border-radius: 10px; padding: 8px 18px; font-weight: 800;")
        btn_deploy.clicked.connect(self._deploy)
        b_layout.addWidget(btn_deploy)

        layout.addLayout(b_layout)

    def _deploy(self):
        cmd = self.txt_cmd.text().strip()
        if not cmd:
            return
        master_control.broadcast_command(CMD_REMOTE_INSTALL, {"command": cmd})
        self.accept()


class AlertsHistoryDialog(QDialog):
    """Modal displaying full log of captured credential updates."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DataCore - سجل تنبيهات تغيير كلمات المرور")
        self.resize(760, 480)
        self.setStyleSheet(DATACORE_THEME)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)

        title = QLabel("🚨 سجل تنبيهات تغيير كلمات المرور")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        desc = QLabel("يسجل هذا الجدول كافة العمليات التي قام فيها المستخدمون بتغيير كلمة المرور المبدئية '0000' إلى كلمات مرور شخصية جديدة.")
        desc.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(desc)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["التوقيت", "اسم المستخدم", "كلمة المرور الجديدة", "اسم الجهاز", "عنوان الشبكة"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        layout.addWidget(self.table)

        self._load_alerts()

        btn_close = QPushButton("إغلاق")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close, alignment=Qt.AlignRight)

    def _load_alerts(self):
        logs = db.get_recent_activity(limit=100)
        alerts = [l for l in logs if l["event_type"] == "PASSWORD_CHANGE"]
        self.table.setRowCount(len(alerts))

        for row, a in enumerate(alerts):
            self.table.setRowHeight(row, 46)
            details = a["details"]
            new_pwd = details.split("'")[1] if "'" in details else details
            time_str = a["timestamp"][:19].replace("T", " ")

            item_time = QTableWidgetItem(time_str)
            item_user = QTableWidgetItem(a["username"] or "")
            item_pwd = QTableWidgetItem(new_pwd)
            item_pwd.setForeground(QColor("#F97316"))
            item_pwd.setFont(QFont("Consolas", 11, QFont.Bold))
            item_pc = QTableWidgetItem(a["pc_name"] or "")
            item_ip = QTableWidgetItem(a["ip_address"] or "")

            for item in (item_time, item_user, item_pwd, item_pc, item_ip):
                item.setTextAlignment(Qt.AlignCenter)

            self.table.setItem(row, 0, item_time)
            self.table.setItem(row, 1, item_user)
            self.table.setItem(row, 2, item_pwd)
            self.table.setItem(row, 3, item_pc)
            self.table.setItem(row, 4, item_ip)

            self.table.setItem(row, 3, QTableWidgetItem(a["pc_name"] or ""))
            self.table.setItem(row, 4, QTableWidgetItem(a["ip_address"] or ""))


class SettingsWidget(QWidget):
    """Comprehensive settings panel for system network, admin security, and role configuration."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(14)

        title = QLabel("⚙️ إعدادات النظام والأمان")
        title.setStyleSheet("font-size: 19px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(0, 0, 10, 0)
        c_layout.setSpacing(14)

        # 1. Admin Security Management Card
        card_sec = QFrame()
        card_sec.setObjectName("PanelCard")
        sec_layout = QVBoxLayout(card_sec)
        sec_layout.setContentsMargins(20, 18, 20, 18)
        sec_layout.setSpacing(12)

        sec_title = QLabel("🛡️ حساب وأمان مدير النظام (Master Admin Credentials)")
        sec_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #F97316;")
        sec_desc = QLabel("تغيير اسم المستخدم أو كلمة مرور مدير النظام المطلوبة لفتح لوحة التحكم.")
        sec_desc.setStyleSheet("color: #94A3B8; font-size: 11px;")
        sec_layout.addWidget(sec_title)
        sec_layout.addWidget(sec_desc)

        sec_grid = QGridLayout()
        sec_grid.setSpacing(10)

        lbl_u = QLabel("اسم المدير:")
        lbl_u.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        self.txt_admin_user = QLineEdit(config.admin_username or "admin")
        self.txt_admin_user.setFixedHeight(38)
        sec_grid.addWidget(lbl_u, 0, 0)
        sec_grid.addWidget(self.txt_admin_user, 0, 1)

        lbl_curr_p = QLabel("كلمة المرور الحالية:")
        lbl_curr_p.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        self.txt_curr_pwd = PasswordEdit()
        self.txt_curr_pwd.setPlaceholderText("أدخل كلمة المرور الحالية للتأكيد")
        self.txt_curr_pwd.setFixedHeight(38)
        sec_grid.addWidget(lbl_curr_p, 1, 0)
        sec_grid.addWidget(self.txt_curr_pwd, 1, 1)

        lbl_new_p = QLabel("كلمة المرور الجديدة:")
        lbl_new_p.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        self.txt_new_pwd = PasswordEdit()
        self.txt_new_pwd.setPlaceholderText("••••••••")
        self.txt_new_pwd.setFixedHeight(38)
        sec_grid.addWidget(lbl_new_p, 2, 0)
        sec_grid.addWidget(self.txt_new_pwd, 2, 1)

        lbl_conf_p = QLabel("تأكيد كلمة المرور الجديدة:")
        lbl_conf_p.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        self.txt_conf_pwd = PasswordEdit()
        self.txt_conf_pwd.setPlaceholderText("••••••••")
        self.txt_conf_pwd.setFixedHeight(38)
        sec_grid.addWidget(lbl_conf_p, 3, 0)
        sec_grid.addWidget(self.txt_conf_pwd, 3, 1)

        sec_layout.addLayout(sec_grid)

        btn_sec_h = QHBoxLayout()
        self.lbl_sec_status = QLabel()
        self.lbl_sec_status.setStyleSheet("font-size: 11px; font-weight: 800;")
        self.lbl_sec_status.hide()
        btn_sec_h.addWidget(self.lbl_sec_status)
        btn_sec_h.addStretch()

        self.btn_save_admin = QPushButton("💾 حفظ بيانات المدير الجديدة")
        self.btn_save_admin.setCursor(Qt.PointingHandCursor)
        self.btn_save_admin.setStyleSheet("background-color: #F97316; color: #FFFFFF; border-radius: 8px; padding: 8px 18px; font-weight: 800;")
        self.btn_save_admin.clicked.connect(self._save_admin_credentials)
        btn_sec_h.addWidget(self.btn_save_admin)
        sec_layout.addLayout(btn_sec_h)

        c_layout.addWidget(card_sec)

        # 2. Network & Storage Card
        card_net = QFrame()
        card_net.setObjectName("PanelCard")
        net_layout = QVBoxLayout(card_net)
        net_layout.setContentsMargins(20, 18, 20, 18)
        net_layout.setSpacing(12)

        lbl_ip = QLabel(f"🌐 عنوان خادم الماستر المحلي: {socket.gethostbyname(socket.gethostname())}")
        lbl_ip.setStyleSheet("font-size: 14px; font-weight: 800; color: #34D399;")
        net_layout.addWidget(lbl_ip)

        lbl_ports = QLabel(f"🔌 منافذ الشبكة المستخدمة:\n • منفذ التحكم والمصادقة: {PORT_CONTROL}\n • منفذ مزامنة الملفات: {PORT_SYNC}\n • منفذ بث الشاشات الحية: {PORT_STREAM}\n • منفذ الاكتشاف التلقائي: 48503 (UDP)")
        lbl_ports.setStyleSheet("color: #E2E8F0; font-size: 12px; line-height: 1.6;")
        net_layout.addWidget(lbl_ports)

        lbl_vault = QLabel(f"📂 مسار التخزين المركزي: {MASTER_STORAGE_DIR}")
        lbl_vault.setStyleSheet("color: #94A3B8; font-size: 12px;")
        net_layout.addWidget(lbl_vault)

        btn_open = QPushButton("📁 فتح مجلد التخزين المركزي في Explorer")
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setStyleSheet("padding: 7px 14px; border-radius: 6px;")
        btn_open.clicked.connect(self._open_vault)
        net_layout.addWidget(btn_open)

        c_layout.addWidget(card_net)

        # 3. Node Role Management (Switch PC from Master to Workstation)
        card_role = QFrame()
        card_role.setObjectName("PanelCard")
        role_layout = QVBoxLayout(card_role)
        role_layout.setContentsMargins(20, 18, 20, 18)
        role_layout.setSpacing(10)

        role_title = QLabel("🔄 دور هذا الجهاز وإعادة التهيئه (Node Role)")
        role_title.setStyleSheet("font-size: 13px; font-weight: 800; color: #38BDF8;")
        role_sub = QLabel("هذا الجهاز يعمل حالياً كـ: [مركز تحكم رئيسي - Master Node]. يمكنك إعادة ضبط الدور للتحويل إلى محطة عمل عميل.")
        role_sub.setStyleSheet("color: #94A3B8; font-size: 11px;")
        role_layout.addWidget(role_title)
        role_layout.addWidget(role_sub)

        role_btn_h = QHBoxLayout()
        self.lbl_role_status = QLabel()
        self.lbl_role_status.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 700;")
        self.lbl_role_status.hide()
        role_btn_h.addWidget(self.lbl_role_status)
        role_btn_h.addStretch()

        btn_reset_role = QPushButton("🔄 إعادة ضبط الدور (للتحويل لمحطة عمل)")
        btn_reset_role.setCursor(Qt.PointingHandCursor)
        btn_reset_role.setStyleSheet("background-color: #334155; color: #CBD5E1; border: 1px solid #475569; border-radius: 6px; padding: 7px 14px; font-weight: 700;")
        btn_reset_role.clicked.connect(self._reset_role_action)
        role_btn_h.addWidget(btn_reset_role)
        role_layout.addLayout(role_btn_h)

        c_layout.addWidget(card_role)
        c_layout.addStretch()

        scroll.setWidget(container)
        layout.addWidget(scroll)

    def _open_vault(self):
        try:
            MASTER_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["explorer.exe", str(MASTER_STORAGE_DIR.resolve())])
        except Exception as e:
            app_logger.warning(f"تعذر فتح المجلد: {e}")

    def _save_admin_credentials(self):
        new_u = self.txt_admin_user.text().strip() or "admin"
        curr_p = self.txt_curr_pwd.text().strip()
        new_p = self.txt_new_pwd.text().strip()
        conf_p = self.txt_conf_pwd.text().strip()

        # Check current password if already configured
        if config.has_admin_credentials():
            if not config.verify_admin_credentials(config.admin_username, curr_p):
                self.lbl_sec_status.setText("❌ كلمة المرور الحالية غير صحيحة!")
                self.lbl_sec_status.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 800;")
                self.lbl_sec_status.show()
                return

        if not new_p:
            self.lbl_sec_status.setText("⚠️ يرجى إدخال كلمة المرور الجديدة.")
            self.lbl_sec_status.setStyleSheet("color: #F59E0B; font-size: 11px; font-weight: 800;")
            self.lbl_sec_status.show()
            return

        if new_p != conf_p:
            self.lbl_sec_status.setText("❌ كلمتا المرور الجديدتان غير متطابقتين!")
            self.lbl_sec_status.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 800;")
            self.lbl_sec_status.show()
            return

        config.set_admin_credentials(new_u, new_p)
        self.txt_curr_pwd.clear()
        self.txt_new_pwd.clear()
        self.txt_conf_pwd.clear()

        self.lbl_sec_status.setText("✅ تم تحديث بيانات وحساب المدير بنجاح!")
        self.lbl_sec_status.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 800;")
        self.lbl_sec_status.show()

    def _reset_role_action(self):
        config.reset_role()
        self.lbl_role_status.setText("✅ تم مسح الدور. عند إعادة تشغيل التطبيق سيظهر معالج الإعداد لاختيار الدور مجدداً.")
        self.lbl_role_status.show()


class MasterDashboard(QMainWindow):
    """Production Master Node Dashboard for DataCore with high-end executive layout."""

    def __init__(self, windowed: bool = False):
        super().__init__()
        self.windowed = windowed
        self.setWindowTitle("DataCore - لوحة التحكم المركزية")
        self.resize(1280, 820)
        self.setStyleSheet(DATACORE_THEME)

        # Ensure Windows Firewall rules allow incoming LAN traffic
        try:
            from core.security import Win32SecurityManager
            Win32SecurityManager.ensure_firewall_rules()
        except Exception as e:
            app_logger.debug(f"Could not auto-configure firewall: {e}")

        # Start LAN Background Servers
        self.sync_server = MasterSyncServer()
        self.sync_server.start()
        master_control.start()
        master_stream.start()

        # Start UDP Auto-Discovery Beacon for Workstations
        from network.discovery import master_beacon
        master_beacon.start()

        # Connect Password Alert Event
        master_control.register_password_alert_callback(self._on_password_alert_received)
        # Connect LAN Chat Notification Event
        master_control.register_chat_callback(self._on_dashboard_chat_received)

        self.pc_cards = {}
        self._init_ui()

        # Refresh Timer (1.5 seconds)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._refresh_realtime_data)
        self.refresh_timer.start(1500)
        self._refresh_realtime_data()

    def _init_ui(self):
        central = QWidget()
        central.setObjectName("CentralCanvas")
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(18, 14, 18, 16)
        root_layout.setSpacing(12)

        # 1. Top Header Bar
        top_bar = self._create_top_bar()
        root_layout.addLayout(top_bar)

        # 2. Main Body Split
        body_layout = QHBoxLayout()
        body_layout.setSpacing(14)

        # Sidebar Navigation
        sidebar = self._create_sidebar()
        body_layout.addWidget(sidebar)

        # Stacked Pages
        self.stack = QStackedWidget()
        self.page_dashboard = self._create_dashboard_page()
        self.page_users = UserManagerWidget()
        self.page_devices = self._create_devices_page()
        self.page_vault = CentralVaultPage()
        self.page_settings = SettingsWidget()

        self.stack.addWidget(self.page_dashboard)   # 0: الرئيسية
        self.stack.addWidget(self.page_users)       # 1: المستخدمين
        self.stack.addWidget(self.page_devices)     # 2: الأجهزة
        self.stack.addWidget(self.page_vault)       # 3: التخزين المركزي
        self.stack.addWidget(self.page_settings)    # 4: الإعدادات

        body_layout.addWidget(self.stack, stretch=1)
        root_layout.addLayout(body_layout)

    def _create_top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(14)

        # Circular Brand Logo + DataCore Enterprise Typography
        logo_box = QHBoxLayout()
        logo_box.setSpacing(12)

        self.lbl_logo_img = QLabel()
        circ_pix = make_circular_pixmap(LOGO_PATH, size=46)
        if not circ_pix.isNull():
            self.lbl_logo_img.setPixmap(circ_pix)
        else:
            self.lbl_logo_img.setText("⚡")
            self.lbl_logo_img.setStyleSheet("font-size: 24px;")

        name_v = QVBoxLayout()
        name_v.setSpacing(1)

        title_h = QHBoxLayout()
        title_h.setSpacing(6)
        lbl_brand = QLabel('<span style="color: #FFFFFF; font-weight: 900; font-size: 20px; letter-spacing: 0.5px;">Data</span><span style="color: #F97316; font-weight: 900; font-size: 20px; letter-spacing: 0.5px;">Core</span>')
        lbl_badge = QLabel("ENTERPRISE")
        lbl_badge.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(249, 115, 22, 0.25), stop:1 rgba(234, 88, 12, 0.15));
            color: #FB923C;
            border: 1px solid rgba(249, 115, 22, 0.45);
            border-radius: 6px;
            padding: 1px 7px;
            font-size: 9px;
            font-weight: 900;
            letter-spacing: 1px;
        """)
        title_h.addWidget(lbl_brand)
        title_h.addWidget(lbl_badge)
        title_h.addStretch()

        lbl_sub = QLabel("نظام إدارة المعامل ومساحات العمل الذكية • الإصدار الموحد")
        lbl_sub.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 700;")

        name_v.addLayout(title_h)
        name_v.addWidget(lbl_sub)

        logo_box.addWidget(self.lbl_logo_img)
        logo_box.addLayout(name_v)
        bar.addLayout(logo_box)

        # Search Bar
        search_container = QHBoxLayout()
        search_container.setSpacing(4)
        
        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("SearchBox")
        self.txt_search.setPlaceholderText("🔍  ابحث عن جهاز أو مستخدم...")
        self.txt_search.setFixedWidth(300)
        self.txt_search.textChanged.connect(self._on_search_query_changed)
        search_container.addWidget(self.txt_search)

        self.btn_clear_search = QPushButton("✕")
        self.btn_clear_search.setStyleSheet("background: transparent; color: #64748B; font-weight: bold; font-size: 12px; border: none;")
        self.btn_clear_search.clicked.connect(lambda: self.txt_search.clear())
        search_container.addWidget(self.btn_clear_search)

        bar.addLayout(search_container)
        bar.addStretch()

        # Raised Hands Alert Badge
        self.btn_hands_badge = QPushButton("✋ 0 طلب مساعدة")
        self.btn_hands_badge.setCursor(Qt.PointingHandCursor)
        self.btn_hands_badge.setStyleSheet("""
            QPushButton {
                background-color: #D97706;
                color: #FFFFFF;
                border: 1px solid #F59E0B;
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 800;
            }
            QPushButton:hover {
                background-color: #B45309;
            }
        """)
        self.btn_hands_badge.clicked.connect(lambda: self._open_chat_dialog("ALL"))
        self.btn_hands_badge.hide()
        bar.addWidget(self.btn_hands_badge)

        # Classroom Chat Button
        self.btn_top_chat = QPushButton("💬 محادثة المعمل")
        self.btn_top_chat.setCursor(Qt.PointingHandCursor)
        self.btn_top_chat.setStyleSheet("""
            QPushButton {
                background-color: #161B29;
                color: #38BDF8;
                border: 1px solid #0284C7;
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(56, 189, 248, 0.2);
            }
        """)
        self.btn_top_chat.clicked.connect(lambda: self._open_chat_dialog("ALL"))
        bar.addWidget(self.btn_top_chat)

        # Notification Bell
        self.btn_bell = QPushButton("🔔")
        self.btn_bell.setStyleSheet("""
            QPushButton {
                background-color: #161B29;
                border: 1px solid #242D42;
                border-radius: 16px;
                padding: 6px 12px;
                font-size: 14px;
            }
            QPushButton:hover {
                border-color: #F97316;
            }
        """)
        self.btn_bell.clicked.connect(self._open_alerts_dialog)
        bar.addWidget(self.btn_bell)

        # Admin Profile & Lock Dashboard Button
        lbl_admin = QLabel("👤 المدير")
        lbl_admin.setStyleSheet("background-color: #141824; color: #CBD5E1; border: 1px solid #232B3E; border-radius: 14px; padding: 6px 16px; font-size: 13px; font-weight: 700;")
        bar.addWidget(lbl_admin)

        self.btn_lock_dashboard = QPushButton("🔒 قفل اللوحة")
        self.btn_lock_dashboard.setCursor(Qt.PointingHandCursor)
        self.btn_lock_dashboard.setStyleSheet("""
            QPushButton {
                background-color: rgba(220, 38, 38, 0.15);
                color: #F87171;
                border: 1px solid rgba(220, 38, 38, 0.35);
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 800;
            }
            QPushButton:hover {
                background-color: #DC2626;
                color: #FFFFFF;
            }
        """)
        self.btn_lock_dashboard.clicked.connect(self._lock_master_dashboard)
        bar.addWidget(self.btn_lock_dashboard)

        return bar

    def _lock_master_dashboard(self):
        """Locks the Master PC in full-screen secure kiosk mode until Admin re-authenticates."""
        self.hide()
        from ui.master.admin_login import AdminLoginDialog
        login_dlg = AdminLoginDialog(windowed=getattr(self, "windowed", False), parent=None)
        login_dlg.lock_workstation()
        if login_dlg.exec_() == AdminLoginDialog.Accepted:
            self.showMaximized()
            self.raise_()
            self.activateWindow()
        else:
            sys.exit(0)

    def _create_sidebar(self) -> QFrame:
        frame = QFrame()
        frame.setFixedWidth(180)
        frame.setStyleSheet("background-color: transparent;")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)

        self.btn_nav_dash = QPushButton("🏠  الرئيسية")
        self.btn_nav_dash.setObjectName("NavBtnActive")
        self.btn_nav_dash.clicked.connect(lambda: self._switch_nav(0, self.btn_nav_dash))
        layout.addWidget(self.btn_nav_dash)

        self.btn_nav_users = QPushButton("👥  المستخدمين")
        self.btn_nav_users.setObjectName("NavBtn")
        self.btn_nav_users.clicked.connect(lambda: self._switch_nav(1, self.btn_nav_users))
        layout.addWidget(self.btn_nav_users)

        self.btn_nav_devices = QPushButton("💻  الأجهزة")
        self.btn_nav_devices.setObjectName("NavBtn")
        self.btn_nav_devices.clicked.connect(lambda: self._switch_nav(2, self.btn_nav_devices))
        layout.addWidget(self.btn_nav_devices)

        self.btn_nav_storage = QPushButton("🗄️  التخزين المركزي")
        self.btn_nav_storage.setObjectName("NavBtn")
        self.btn_nav_storage.clicked.connect(lambda: self._switch_nav(3, self.btn_nav_storage))
        layout.addWidget(self.btn_nav_storage)

        layout.addStretch()

        self.btn_nav_settings = QPushButton("⚙️  الإعدادات")
        self.btn_nav_settings.setObjectName("NavBtn")
        self.btn_nav_settings.clicked.connect(lambda: self._switch_nav(4, self.btn_nav_settings))
        layout.addWidget(self.btn_nav_settings)

        return frame

    def _switch_nav(self, index: int, active_btn: QPushButton):
        self.stack.setCurrentIndex(index)
        for btn in [self.btn_nav_dash, self.btn_nav_users, self.btn_nav_devices, self.btn_nav_storage, self.btn_nav_settings]:
            btn.setObjectName("NavBtn")
            btn.setStyleSheet(btn.styleSheet())
        active_btn.setObjectName("NavBtnActive")
        active_btn.setStyleSheet(active_btn.styleSheet())

        if index == 3:
            self.page_vault.refresh_data()

    def _create_dashboard_page(self) -> QWidget:
        page = QWidget()
        v_layout = QVBoxLayout(page)
        v_layout.setContentsMargins(0, 0, 0, 0)
        v_layout.setSpacing(12)

        # 1. KPI Top Row
        kpi_row = self._create_kpi_row()
        v_layout.addLayout(kpi_row)

        # 2. Main Area Split
        main_split = QHBoxLayout()
        main_split.setSpacing(12)

        # Left / Center Area (Workstations Grid + Storage Allocations)
        left_v = QVBoxLayout()
        left_v.setSpacing(12)

        self.card_devices = self._create_workstations_grid_card()
        left_v.addWidget(self.card_devices, stretch=5)

        self.card_storage_alloc = self._create_storage_allocations_card()
        left_v.addWidget(self.card_storage_alloc, stretch=4)

        main_split.addLayout(left_v, stretch=6)

        # Right Panel (Only Dedicated Clean Activity Logs - Removed Vault tools from here as requested!)
        self.card_activity = self._create_activity_card()
        main_split.addWidget(self.card_activity, stretch=4)

        v_layout.addLayout(main_split)
        return page

    def _create_kpi_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        # KPI 1: Active Users
        c1 = QFrame()
        c1.setObjectName("PanelCard")
        v1 = QVBoxLayout(c1)
        v1.setContentsMargins(14, 12, 14, 12)
        v1.setSpacing(4)
        lbl1_title = QLabel("👥  المستخدمين النشطين")
        lbl1_title.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700;")
        self.lbl_kpi_users = QLabel("0 نشط / 0 حساب")
        self.lbl_kpi_users.setStyleSheet("color: #34D399; font-size: 16px; font-weight: 900;")
        v1.addWidget(lbl1_title)
        v1.addWidget(self.lbl_kpi_users)
        row.addWidget(c1)

        # KPI 2: Storage
        c2 = QFrame()
        c2.setObjectName("PanelCard")
        v2 = QVBoxLayout(c2)
        v2.setContentsMargins(14, 12, 14, 12)
        v2.setSpacing(5)
        lbl2_title = QLabel("🗄️  سعة التخزين المركزي")
        lbl2_title.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700;")
        self.prog_storage = QProgressBar()
        self.prog_storage.setRange(0, 100)
        self.prog_storage.setValue(10)
        self.prog_storage.setFixedHeight(4)
        self.prog_storage.setTextVisible(False)
        self.prog_storage.setStyleSheet("QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C); border-radius: 2px; }")
        self.lbl_kpi_storage = QLabel("0 MB مستخدم")
        self.lbl_kpi_storage.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        v2.addWidget(lbl2_title)
        v2.addWidget(self.prog_storage)
        v2.addWidget(self.lbl_kpi_storage)
        row.addWidget(c2)

        # KPI 3: Devices
        c3 = QFrame()
        c3.setObjectName("PanelCard")
        v3 = QVBoxLayout(c3)
        v3.setContentsMargins(14, 12, 14, 12)
        v3.setSpacing(3)
        lbl3_title = QLabel("💻  حالة الأجهزة")
        lbl3_title.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700;")
        self.lbl_kpi_devices_online = QLabel("● متصل: 0")
        self.lbl_kpi_devices_online.setStyleSheet("color: #34D399; font-size: 12px; font-weight: 800;")
        self.lbl_kpi_devices_offline = QLabel("● غير متصل: 0")
        self.lbl_kpi_devices_offline.setStyleSheet("color: #94A3B8; font-size: 12px; font-weight: 700;")
        v3.addWidget(lbl3_title)
        v3.addWidget(self.lbl_kpi_devices_online)
        v3.addWidget(self.lbl_kpi_devices_offline)
        row.addWidget(c3)

        # KPI 4: Server Status
        c4 = QFrame()
        c4.setObjectName("PanelCard")
        v4 = QVBoxLayout(c4)
        v4.setContentsMargins(14, 12, 14, 12)
        v4.setSpacing(3)
        lbl4_title = QLabel("⚡  حالة الخادم المحلي")
        lbl4_title.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700;")
        lbl4_speed = QLabel("الشبكة المحلية جاهزة")
        lbl4_speed.setStyleSheet("color: #38BDF8; font-size: 13px; font-weight: 800;")
        lbl4_ports = QLabel(f"المنافذ النشطة: {PORT_CONTROL} | {PORT_SYNC} | {PORT_STREAM}")
        lbl4_ports.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 600;")
        v4.addWidget(lbl4_title)
        v4.addWidget(lbl4_speed)
        v4.addWidget(lbl4_ports)
        row.addWidget(c4)

        return row

    def _create_workstations_grid_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("PanelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("💻  محطات العمل")
        lbl_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #FFFFFF;")
        self.lbl_search_count = QLabel("عرض المحطات المتصلة والمسجلة بالشبكة")
        self.lbl_search_count.setStyleSheet("font-size: 11px; color: #64748B;")
        v_title.addWidget(lbl_title)
        v_title.addWidget(self.lbl_search_count)
        top_h.addLayout(v_title)
        top_h.addStretch()

        btn_refresh = QPushButton("🔄 تحديث")
        btn_refresh.setStyleSheet("padding: 5px 12px; font-size: 11px; border-radius: 6px; font-weight: 700;")
        btn_refresh.clicked.connect(self._refresh_realtime_data)
        top_h.addWidget(btn_refresh)
        layout.addLayout(top_h)

        self.devices_scroll = QScrollArea()
        self.devices_scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setSpacing(10)
        self.grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.devices_scroll.setWidget(self.grid_container)
        layout.addWidget(self.devices_scroll)

        self.lbl_empty_devices = QLabel("📡 لا توجد محطات عمل متصلة حالياً.\nشغّل تطبيق العميل على أي جهاز في الشبكة، أو شغّل ملف run_test_both.bat للمحاكاة الفورية.")
        self.lbl_empty_devices.setAlignment(Qt.AlignCenter)
        self.lbl_empty_devices.setStyleSheet("color: #64748B; font-size: 12px; padding: 25px; line-height: 1.6;")
        layout.addWidget(self.lbl_empty_devices)

        return card

    def _create_storage_allocations_card(self) -> QFrame:
        """Storage Allocations Panel."""
        card = QFrame()
        card.setObjectName("PanelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        lbl_title = QLabel("🗄️  مساحات التخزين وحصص المستخدمين")
        lbl_title.setStyleSheet("font-size: 13px; font-weight: 800; color: #FFFFFF;")
        lbl_sub = QLabel("توزيع سعات التخزين المعزولة للمستخدمين")
        lbl_sub.setStyleSheet("font-size: 11px; color: #64748B;")
        v_title.addWidget(lbl_title)
        v_title.addWidget(lbl_sub)
        top_h.addLayout(v_title)
        top_h.addStretch()

        btn_manage_users = QPushButton("إدارة المستخدمين")
        btn_manage_users.setStyleSheet("padding: 4px 10px; font-size: 11px; border-radius: 6px;")
        btn_manage_users.clicked.connect(lambda: self._switch_nav(1, self.btn_nav_users))
        top_h.addWidget(btn_manage_users)
        layout.addLayout(top_h)

        content_h = QHBoxLayout()
        content_h.setSpacing(16)

        self.donut_chart = DonutChartWidget()
        self.donut_chart.setFixedSize(130, 130)
        content_h.addWidget(self.donut_chart)

        self.storage_progress_v = QVBoxLayout()
        self.storage_progress_v.setSpacing(6)
        content_h.addLayout(self.storage_progress_v, stretch=1)

        layout.addLayout(content_h)
        return card

    def _create_activity_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("PanelCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        top_h = QHBoxLayout()
        lbl_title = QLabel("⚡  سجل العمليات الأخير")
        lbl_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #FFFFFF;")
        top_h.addWidget(lbl_title)
        top_h.addStretch()

        btn_all = QPushButton("سجل التنبيهات 🚨")
        btn_all.setStyleSheet("padding: 4px 10px; font-size: 11px; border-radius: 6px;")
        btn_all.clicked.connect(self._open_alerts_dialog)
        top_h.addWidget(btn_all)

        btn_export = QPushButton("📊 تصدير Excel")
        btn_export.setCursor(Qt.PointingHandCursor)
        btn_export.setStyleSheet("background-color: #065F46; color: #34D399; border: 1px solid #10B981; border-radius: 6px; padding: 4px 10px; font-size: 11px; font-weight: bold;")
        btn_export.clicked.connect(self._export_report_csv)
        top_h.addWidget(btn_export)
        layout.addLayout(top_h)

        self.recent_events_v = QVBoxLayout()
        self.recent_events_v.setSpacing(10)
        layout.addLayout(self.recent_events_v)
        layout.addStretch()

        return card

    def _create_devices_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        title = QLabel("إدارة محطات العمل")
        title.setStyleSheet("font-size: 20px; font-weight: 900; color: #FFFFFF;")
        sub = QLabel("مراقبة الأجهزة، التحكم بالماوس والكيبورد عن بُعد، القفل وتسجيل الخروج الجماعي.")
        sub.setStyleSheet("color: #94A3B8; font-size: 12px;")
        v_title.addWidget(title)
        v_title.addWidget(sub)
        top_h.addLayout(v_title)
        top_h.addStretch()

        btn_lock_all = QPushButton("🔒 قفل كافة الأجهزة")
        btn_lock_all.clicked.connect(self._lock_all_stations)
        top_h.addWidget(btn_lock_all)

        btn_logout_all = QPushButton("🚪 تسجيل خروج الكل")
        btn_logout_all.setStyleSheet("background-color: #991B1B; color: #FFFFFF; border: 1px solid #DC2626; border-radius: 6px; padding: 6px 14px; font-weight: bold;")
        btn_logout_all.clicked.connect(self._logout_all_users)
        top_h.addWidget(btn_logout_all)

        layout.addLayout(top_h)

        # Quick Multi-Device Operations Toolbar
        toolbar_h = QHBoxLayout()
        toolbar_h.setSpacing(10)

        self.btn_announce = QPushButton("📢 إرسال إشعار للمحطات")
        self.btn_announce.setCursor(Qt.PointingHandCursor)
        self.btn_announce.setStyleSheet("background-color: #D97706; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_announce.clicked.connect(self._open_announcement_dialog)
        toolbar_h.addWidget(self.btn_announce)

        self.btn_teacher = QPushButton("🎥 بث شاشتي للجميع")
        self.btn_teacher.setCursor(Qt.PointingHandCursor)
        self.btn_teacher.setStyleSheet("background-color: #7C3AED; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_teacher.clicked.connect(self._toggle_teacher_broadcast)
        toolbar_h.addWidget(self.btn_teacher)

        self.btn_deploy = QPushButton("📦 تثبيت تطبيق عن بعد")
        self.btn_deploy.setCursor(Qt.PointingHandCursor)
        self.btn_deploy.setStyleSheet("background-color: #0284C7; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_deploy.clicked.connect(self._open_remote_deploy_dialog)
        toolbar_h.addWidget(self.btn_deploy)

        self.btn_bulk_launch = QPushButton("🚀 تشغيل برنامج جماعي")
        self.btn_bulk_launch.setCursor(Qt.PointingHandCursor)
        self.btn_bulk_launch.setStyleSheet("background-color: #059669; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_bulk_launch.clicked.connect(self._open_bulk_launch_dialog)
        toolbar_h.addWidget(self.btn_bulk_launch)

        self.btn_bulk_usb = QPushButton("🔒 قفل USB للكل")
        self.btn_bulk_usb.setCheckable(True)
        self.btn_bulk_usb.setCursor(Qt.PointingHandCursor)
        self.btn_bulk_usb.setStyleSheet("background-color: #334155; color: #E2E8F0; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_bulk_usb.clicked.connect(self._toggle_bulk_usb)
        toolbar_h.addWidget(self.btn_bulk_usb)

        self.btn_pen_draw = QPushButton("✏️ قلم الشاشة")
        self.btn_pen_draw.setCursor(Qt.PointingHandCursor)
        self.btn_pen_draw.setStyleSheet("background-color: #EA580C; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        self.btn_pen_draw.clicked.connect(self._toggle_annotation)
        toolbar_h.addWidget(self.btn_pen_draw)

        toolbar_h.addStretch()

        btn_mute = QPushButton("🔇 كتم الصوت للكل")
        btn_mute.setCursor(Qt.PointingHandCursor)
        btn_mute.setStyleSheet("background-color: #334155; color: #E2E8F0; border-radius: 6px; padding: 7px 12px; font-weight: bold; font-size: 12px;")
        btn_mute.clicked.connect(self._power_mute_all)
        toolbar_h.addWidget(btn_mute)

        btn_restart = QPushButton("🔄 إعادة تشغيل الكل")
        btn_restart.setCursor(Qt.PointingHandCursor)
        btn_restart.setStyleSheet("background-color: #475569; color: #F1F5F9; border-radius: 6px; padding: 7px 12px; font-weight: bold; font-size: 12px;")
        btn_restart.clicked.connect(self._power_restart_all)
        toolbar_h.addWidget(btn_restart)

        btn_shutdown = QPushButton("⚡ إطفاء كافة الأجهزة")
        btn_shutdown.setCursor(Qt.PointingHandCursor)
        btn_shutdown.setStyleSheet("background-color: #B91C1C; color: #FFFFFF; border-radius: 6px; padding: 7px 12px; font-weight: bold; font-size: 12px;")
        btn_shutdown.clicked.connect(self._power_shutdown_all)
        toolbar_h.addWidget(btn_shutdown)

        layout.addLayout(toolbar_h)

        self.tbl_devices = QTableWidget()
        self.tbl_devices.setColumnCount(6)
        self.tbl_devices.setHorizontalHeaderLabels([
            "اسم الجهاز", "عنوان الشبكة", "الحالة",
            "المستخدم الحالي", "آخر ظهور", "التحكم المباشر"
        ])
        self.tbl_devices.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_devices.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_devices.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_devices.verticalHeader().setVisible(False)
        self.tbl_devices.verticalHeader().setDefaultSectionSize(52)
        layout.addWidget(self.tbl_devices)

        return page

    # --- Real-Time Business Logic & Data Sync ---

    def _open_alerts_dialog(self):
        dlg = AlertsHistoryDialog(self)
        dlg.exec_()

    def _on_search_query_changed(self, text: str):
        self._refresh_realtime_data()

    def _on_password_alert_received(self, alert_data: dict):
        QTimer.singleShot(0, self._refresh_realtime_data)

    def _refresh_realtime_data(self):
        # 1. Real Devices
        db_nodes = db.get_all_client_nodes()
        nodes_dict = {n["pc_name"]: n for n in db_nodes}

        with master_control._clients_lock:
            for pc, info in master_control.active_clients.items():
                if pc in nodes_dict:
                    nodes_dict[pc]["status"] = info.get("status", "ONLINE")
                    nodes_dict[pc]["ip_address"] = info.get("ip", nodes_dict[pc]["ip_address"])
                    nodes_dict[pc]["current_user"] = info.get("user", nodes_dict[pc].get("current_user"))
                else:
                    nodes_dict[pc] = {
                        "pc_name": pc,
                        "ip_address": info.get("ip", "127.0.0.1"),
                        "status": info.get("status", "ONLINE"),
                        "current_user": info.get("user"),
                        "last_seen": datetime.now().isoformat()
                    }

        online_count = sum(1 for n in nodes_dict.values() if n.get("status") in ("ONLINE", "ACTIVE"))
        total_devices = len(nodes_dict)
        offline_count = max(total_devices - online_count, 0)

        self.lbl_kpi_devices_online.setText(f"● متصل: {online_count}")
        self.lbl_kpi_devices_offline.setText(f"● غير متصل: {offline_count}")

        # Update Raised Hands Alert Badge in Top Bar
        hands_count = len(master_control.hand_raises)
        if hands_count > 0:
            self.btn_hands_badge.setText(f"✋ {hands_count} طلب مساعدة!")
            self.btn_hands_badge.show()
        else:
            self.btn_hands_badge.hide()

        # 2. Search & Devices Grid
        query = self.txt_search.text().strip().lower()
        matching_count = 0

        if total_devices == 0:
            self.lbl_empty_devices.show()
            self.devices_scroll.hide()
        else:
            self.lbl_empty_devices.hide()
            self.devices_scroll.show()

            for idx, (pc_name, node_info) in enumerate(nodes_dict.items()):
                user = str(node_info.get("current_user") or "").lower()
                ip = str(node_info.get("ip_address") or "").lower()

                if query and (query not in pc_name.lower()) and (query not in user) and (query not in ip):
                    if pc_name in self.pc_cards:
                        self.pc_cards[pc_name].hide()
                    continue

                matching_count += 1
                is_on = node_info.get("status") in ("ONLINE", "ACTIVE")
                thumb = master_stream.latest_frames.get(pc_name)

                if pc_name not in self.pc_cards:
                    card = MiniPCCard(pc_name, ip=node_info.get("ip_address", ""), current_user=node_info.get("current_user", ""), is_online=is_on)
                    card.clicked.connect(self._open_remote_view)
                    row = idx // 4
                    col = idx % 4
                    self.grid_layout.addWidget(card, row, col)
                    self.pc_cards[pc_name] = card
                else:
                    self.pc_cards[pc_name].show()
                    self.pc_cards[pc_name].update_data(is_on, node_info.get("current_user", ""), node_info.get("ip_address", ""), thumb)

            if query:
                self.lbl_search_count.setText(f"نتائج البحث: تم العثور على {matching_count} من {total_devices}")
            else:
                self.lbl_search_count.setText(f"إجمالي الأجهزة: {total_devices} (المتصلة: {online_count})")

        # 3. Update Devices Table
        self.tbl_devices.setRowCount(len(nodes_dict))
        for row, (pc_name, n) in enumerate(nodes_dict.items()):
            self.tbl_devices.setRowHeight(row, 52)
            status = n.get("status", "OFFLINE")
            is_on = status in ("ONLINE", "ACTIVE")
            user = n.get("current_user") or "جاهز"
            ip = n.get("ip_address") or ""
            last_seen = n.get("last_seen", "")[:19].replace("T", " ") if n.get("last_seen") else "-"

            item_pc = QTableWidgetItem(f"💻 {pc_name}")
            item_ip = QTableWidgetItem(ip)
            item_st = QTableWidgetItem("● متصل" if is_on else "● غير متصل")
            item_st.setForeground(QColor("#34D399") if is_on else QColor("#94A3B8"))
            item_user = QTableWidgetItem(f"👤 {user}")
            item_seen = QTableWidgetItem(last_seen)

            for item in (item_pc, item_ip, item_st, item_user, item_seen):
                item.setTextAlignment(Qt.AlignCenter)

            self.tbl_devices.setItem(row, 0, item_pc)
            self.tbl_devices.setItem(row, 1, item_ip)
            self.tbl_devices.setItem(row, 2, item_st)
            self.tbl_devices.setItem(row, 3, item_user)
            self.tbl_devices.setItem(row, 4, item_seen)

            # Action button cell
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(6, 4, 6, 4)
            action_layout.setAlignment(Qt.AlignCenter)

            btn_view = QPushButton("🖥️ مراقبة وتحكم")
            btn_view.setCursor(Qt.PointingHandCursor)
            btn_view.setFixedHeight(34)
            btn_view.setMinimumWidth(130)
            btn_view.setStyleSheet("""
                QPushButton {
                    background-color: #1E293B;
                    color: #38BDF8;
                    border: 1px solid #0284C7;
                    border-radius: 6px;
                    padding: 4px 14px;
                    font-size: 12px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: #0284C7;
                    color: #FFFFFF;
                    border: 1px solid #38BDF8;
                }
                QPushButton:pressed {
                    background-color: #0369A1;
                }
            """)
            btn_view.clicked.connect(lambda _, p=pc_name: self._open_remote_view(p))
            action_layout.addWidget(btn_view)
            self.tbl_devices.setCellWidget(row, 5, action_widget)

        # 4. Update Users Stats & Storage Progress Bars
        users = db.get_all_users()
        active_sessions_count = sum(1 for n in nodes_dict.values() if n.get("current_user"))
        self.lbl_kpi_users.setText(f"{active_sessions_count} نشط / {len(users)} حساب")

        total_vault_bytes = QuotaManager.get_directory_size(MASTER_STORAGE_DIR)
        formatted_storage = QuotaManager.format_bytes(total_vault_bytes)
        self.lbl_kpi_storage.setText(f"{formatted_storage} مستخدم")

        # Update Donut Chart
        palette = ["#EC4899", "#06B6D4", "#10B981", "#3B82F6", "#F97316", "#A855F7", "#EAB308"]
        donut_slices = []
        for i, u in enumerate(users[:6]):
            uname = u["username"]
            quota = u.get("storage_quota_mb", 4096)
            donut_slices.append((uname, quota, palette[i % len(palette)]))

        self.donut_chart.set_data(donut_slices)

        # Populate Storage Progress Breakdown per User
        while self.storage_progress_v.count():
            item = self.storage_progress_v.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if users:
            for i, u in enumerate(users[:4]):
                uname = u["username"]
                quota_mb = u.get("storage_quota_mb", 4096)
                color_hex = palette[i % len(palette)]

                u_box = QVBoxLayout()
                u_box.setSpacing(2)

                top_info = QHBoxLayout()
                lbl_u_name = QLabel(f"👤 {uname}")
                lbl_u_name.setStyleSheet(f"color: {color_hex}; font-weight: 700; font-size: 11px;")
                lbl_u_quota = QLabel(f"{quota_mb // 1024} جيجابايت")
                lbl_u_quota.setStyleSheet("color: #64748B; font-size: 10px;")
                top_info.addWidget(lbl_u_name)
                top_info.addStretch()
                top_info.addWidget(lbl_u_quota)
                u_box.addLayout(top_info)

                pbar = QProgressBar()
                pbar.setRange(0, 100)
                pbar.setValue(15 + (i * 12))
                pbar.setFixedHeight(4)
                pbar.setTextVisible(False)
                pbar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {color_hex}; border-radius: 2px; }}")
                u_box.addWidget(pbar)

                u_widget = QWidget()
                u_widget.setLayout(u_box)
                self.storage_progress_v.addWidget(u_widget)
        else:
            lbl_no_u = QLabel("لا يوجد مستخدمون مسجلون بعد. أنشئ مستخدماً من تبويب 'المستخدمين'.")
            lbl_no_u.setStyleSheet("color: #64748B; font-size: 11px;")
            self.storage_progress_v.addWidget(lbl_no_u)

        # 5. Update Activity Log Items
        recent_logs = db.get_recent_activity(limit=5)
        while self.recent_events_v.count():
            item = self.recent_events_v.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if recent_logs:
            for log in recent_logs:
                evt = log.get("event_type", "")
                details = log.get("details", "")
                time_str = log.get("timestamp", "")[:19].replace("T", " ")

                color = "#34D399"
                if "PASSWORD" in evt or "ALERT" in evt:
                    color = "#F97316"
                elif "DELETE" in evt:
                    color = "#EF4444"

                item_v = QVBoxLayout()
                item_v.setSpacing(1)

                lbl_det = QLabel(f"● {details}")
                lbl_det.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 700;")
                lbl_det.setWordWrap(True)

                lbl_time = QLabel(time_str)
                lbl_time.setStyleSheet("color: #64748B; font-size: 9px; margin-right: 12px;")

                item_v.addWidget(lbl_det)
                item_v.addWidget(lbl_time)

                w = QWidget()
                w.setLayout(item_v)
                self.recent_events_v.addWidget(w)
        else:
            lbl_no_ev = QLabel("لا توجد أحداث جديدة في السجل")
            lbl_no_ev.setStyleSheet("color: #64748B; font-size: 11px;")
            self.recent_events_v.addWidget(lbl_no_ev)

    def _open_remote_view(self, pc_name: str):
        dlg = LiveMonitorDialog(pc_name, self)
        dlg.exec_()

    def _lock_all_stations(self):
        master_control.broadcast_command(CMD_REMOTE_LOCK)

    def _logout_all_users(self):
        master_control.broadcast_command(CMD_REMOTE_LOGOUT)

    def _open_announcement_dialog(self):
        dlg = SendAnnouncementDialog(self)
        dlg.exec_()

    def _open_remote_deploy_dialog(self):
        dlg = RemoteDeployDialog(self)
        dlg.exec_()

    def _power_shutdown_all(self):
        master_control.broadcast_command(CMD_POWER_ACTION, {"action": "shutdown"})

    def _power_restart_all(self):
        master_control.broadcast_command(CMD_POWER_ACTION, {"action": "restart"})

    def _power_mute_all(self):
        master_control.broadcast_command(CMD_POWER_ACTION, {"action": "mute"})

    def _toggle_teacher_broadcast(self):
        self._is_teacher_broadcasting = getattr(self, "_is_teacher_broadcasting", False)
        if not self._is_teacher_broadcasting:
            self._is_teacher_broadcasting = True
            self.btn_teacher.setText("⏹️ إيقاف بث الشاشة")
            self.btn_teacher.setStyleSheet("background-color: #DC2626; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
            from network.discovery import get_local_ip
            from config import PORT_BROADCAST
            from network.master_server import teacher_broadcaster
            host_ip = get_local_ip()
            teacher_broadcaster.start_broadcast()
            master_control.broadcast_command(CMD_TEACHER_BROADCAST_START, {"host": host_ip, "port": PORT_BROADCAST})
            # Also open annotation overlay to assist teacher
            if not getattr(self, "annotation_overlay", None) or not self.annotation_overlay.isVisible():
                self.annotation_overlay = ScreenAnnotationOverlay(None)
                self.annotation_overlay.show()
        else:
            self._is_teacher_broadcasting = False
            self.btn_teacher.setText("🎥 بث شاشتي للجميع")
            self.btn_teacher.setStyleSheet("background-color: #7C3AED; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
            from network.master_server import teacher_broadcaster
            teacher_broadcaster.stop_broadcast()
            master_control.broadcast_command(CMD_TEACHER_BROADCAST_STOP)
            if getattr(self, "annotation_overlay", None):
                self.annotation_overlay.toolbar.close()
                self.annotation_overlay.close()
                self.annotation_overlay = None

    def _on_dashboard_chat_received(self, chat_data: dict):
        QTimer.singleShot(0, lambda: self._handle_dashboard_chat_gui(chat_data))

    def _handle_dashboard_chat_gui(self, chat_data: dict):
        pc = chat_data.get("pc_name", "")
        user = chat_data.get("user", "طالب")
        msg = chat_data.get("message", "")

        self.last_chatting_pc = pc
        self.btn_top_chat.setText(f"💬 رسالة من {user} ({pc}) 🔔")
        self.btn_top_chat.setStyleSheet("""
            QPushButton {
                background-color: #D97706;
                color: #FFFFFF;
                border: 1px solid #F59E0B;
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 800;
            }
            QPushButton:hover {
                background-color: #B45309;
            }
        """)

        try:
            import ctypes
            ctypes.windll.user32.MessageBeep(0x40)
        except Exception:
            pass

    def _open_chat_dialog(self, target_pc: str = None):
        target = target_pc
        if not target or target == "ALL":
            target = getattr(self, "last_chatting_pc", None) or "ALL"

        # Reset button appearance
        self.btn_top_chat.setText("💬 محادثة المعمل")
        self.btn_top_chat.setStyleSheet("""
            QPushButton {
                background-color: #161B29;
                color: #38BDF8;
                border: 1px solid #0284C7;
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(56, 189, 248, 0.2);
            }
        """)

        dlg = MasterChatDialog(target, self)
        dlg.exec_()

    def _open_bulk_launch_dialog(self):
        dlg = BulkLaunchAppDialog("ALL", self)
        dlg.exec_()

    def _toggle_bulk_usb(self, locked: bool):
        master_control.broadcast_usb_lock(locked)
        action_name = "قفل وحظر" if locked else "إلغاء قفل وفتح"
        db.log_activity("USB_CONTROL", "المدير", "ALL", "LAN", f"{action_name} منافذ الـ USB لكافة الأجهزة")
        if locked:
            self.btn_bulk_usb.setText("🔓 فتح USB للكل")
            self.btn_bulk_usb.setStyleSheet("background-color: #B91C1C; color: #FFFFFF; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")
        else:
            self.btn_bulk_usb.setText("🔒 قفل USB للكل")
            self.btn_bulk_usb.setStyleSheet("background-color: #334155; color: #E2E8F0; border-radius: 6px; padding: 7px 14px; font-weight: bold; font-size: 12px;")

    def _toggle_annotation(self):
        if not getattr(self, "annotation_overlay", None) or not self.annotation_overlay.isVisible():
            self.annotation_overlay = ScreenAnnotationOverlay(None)
            self.annotation_overlay.show()
        else:
            self.annotation_overlay.toolbar.close()
            self.annotation_overlay.close()
            self.annotation_overlay = None

    def _export_report_csv(self):
        try:
            from config import DATA_DIR
            reports_dir = DATA_DIR / "reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            report_file = reports_dir / f"datacore_activity_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            db.export_activity_report_csv(report_file)
            try:
                os.startfile(str(report_file))
            except Exception:
                subprocess.Popen(["explorer.exe", f"/select,{str(report_file.resolve())}"])
        except Exception as e:
            app_logger.error(f"Failed to export activity report: {e}")

    def closeEvent(self, event):
        if getattr(self, "annotation_overlay", None):
            try:
                self.annotation_overlay.toolbar.close()
                self.annotation_overlay.close()
            except Exception:
                pass
        from network.discovery import master_beacon
        from network.master_server import teacher_broadcaster
        teacher_broadcaster.stop_broadcast()
        master_beacon.stop()
        master_control.stop()
        master_stream.stop()
        self.sync_server.stop()
        super().closeEvent(event)
