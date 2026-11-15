import sys
import socket
import threading
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QRadioButton, QLineEdit, QCheckBox, QFrame, QApplication, QButtonGroup
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QPixmap, QFont, QColor
from config import config, LOGO_PATH
from ui.master.dashboard import make_circular_pixmap
from ui.widgets.password_edit import PasswordEdit
from core.security import Win32SecurityManager
from core.logger import app_logger

WIZARD_THEME = """
QDialog#SetupWizard {
    background-color: #0A0D16;
    color: #F8FAFC;
    font-family: "Segoe UI Variable Display", "Segoe UI", "Cairo", sans-serif;
}

QFrame#HeaderCard {
    background: transparent;
    border: none;
}

/* Selectable Role Cards */
QFrame#RoleCard {
    background-color: #121624;
    border: 2px solid #1E2638;
    border-radius: 12px;
}
QFrame#RoleCard:hover {
    background-color: #161C2E;
    border-color: #334155;
}
QFrame#RoleCard[selected="true"] {
    background-color: #161D30;
    border: 2px solid #F97316;
}

/* Radio Button Styling */
QRadioButton {
    font-size: 15px;
    font-weight: 800;
    spacing: 10px;
    background: transparent;
}
QRadioButton::indicator {
    width: 20px;
    height: 20px;
    border-radius: 10px;
    border: 2px solid #475569;
    background: #0B0E17;
}
QRadioButton::indicator:hover {
    border-color: #F97316;
}
QRadioButton::indicator:checked {
    border: 2px solid #F97316;
    background: #F97316;
}

/* Settings & Security Cards */
QFrame#ConfigCard {
    background-color: #111522;
    border: 1px solid #1E2638;
    border-radius: 12px;
}

/* Inputs */
QLineEdit {
    background-color: #161C2C;
    border: 1px solid #273248;
    border-radius: 8px;
    padding: 9px 14px;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
}
QLineEdit:focus {
    border-color: #F97316;
    background-color: #192135;
}

/* Primary Action Button */
QPushButton#PrimaryBtn {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
    border: none;
    border-radius: 9px;
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 800;
    padding: 10px 24px;
}
QPushButton#PrimaryBtn:hover {
    background: #F97316;
}
QPushButton#PrimaryBtn:pressed {
    background: #C2410C;
}

/* Language Toggle Pill */
QPushButton#LangPill {
    background-color: #161C2C;
    border: 1px solid #273248;
    border-radius: 14px;
    color: #CBD5E1;
    font-size: 12px;
    font-weight: 700;
    padding: 6px 14px;
}
QPushButton#LangPill:hover {
    background-color: #222C42;
    color: #FFFFFF;
    border-color: #F97316;
}

/* Buttons */
QPushButton#ActionBtn {
    background-color: #1E2638;
    border: 1px solid #334155;
    border-radius: 8px;
    color: #E2E8F0;
    font-size: 12px;
    font-weight: 700;
    padding: 8px 16px;
}
QPushButton#ActionBtn:hover {
    background-color: #28334A;
    border-color: #64748B;
}

/* Checkbox */
QCheckBox {
    font-size: 13px;
    font-weight: 600;
    color: #CBD5E1;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid #475569;
    background-color: #101420;
}
QCheckBox::indicator:checked {
    background-color: #F97316;
    border-color: #F97316;
}
"""

WIZARD_TEXTS = {
    "ar": {
        "win_title": "معالج إعداد دور النظام والشبكة - DataCore",
        "header_title": "DataCore - إعداد دور المحطة والشبكة",
        "subtitle": "حدد الدور التشغيلي لهذا الجهاز على الشبكة المحلية للبدء في تشغيل النظام:",
        "lang_btn": "🌐 English",
        "master_title": "المركز الرئيسي للتحكم",
        "master_desc": "لوحة تحكم إدارية مركزية لمراقبة شاشات الأجهزة، التخزين المركزي، بث الشاشة، وتوزيع الصلاحيات والتطبيقات.",
        "client_title": "محطة عمل المستخدم",
        "client_desc": "محطة مستخدم مؤمنة ومقفلة تلقائياً، مع عزل حقيقي لسطح المكتب وتزامن فوري للملفات عبر الشبكة المحلية.",
        
        # Master Security Strings
        "master_security_title": "🛡️ تعيين بيانات دخول مدير النظام:",
        "master_security_desc": "ستُستخدم هذه البيانات لحماية لوحة التحكم ومنع أي شخص غير مصرح له من فتح النظام.",
        "admin_username_label": "👤 اسم المستخدم للمدير (Username):",
        "admin_password_label": "🔒 كلمة مرور المدير (Password):",
        "admin_confirm_label": "🔒 تأكيد كلمة المرور:",
        "admin_pwd_empty": "⚠️ يرجى إدخال كلمة مرور لحماية حساب المدير.",
        "admin_pwd_mismatch": "❌ كلمتا المرور غير متطابقتين!",

        # Client Network Strings
        "master_ip_label": "🌐 عنوان خادم الماستر المركزي (IP Address):",
        "master_ip_placeholder": "مثال: 192.168.1.100 أو 127.0.0.1",
        "auto_scan_btn": "🔍 فحص واكتشاف تلقائي",
        "scanning_lan": "⏳ جاري فحص الشبكة المحلية بحثاً عن مراكز التحكم المتاحة...",
        "scan_found_single": "✅ تم اكتشاف مركز التحكم: {name} ({ip})",
        "scan_found_multi": "✅ تم اكتشاف {count} مراكز تحكم في المعمل: {details}",
        "scan_not_found": "⚠️ لم يتم العثور على ماستر نشط حالياً. تأكد من تشغيل جهاز الماستر أولاً أو أدخل الـ IP يدوياً.",
        "test_ping_btn": "⚡ فحص الاتصال",
        "ping_ok": "✅ الخادم متصل بنجاح",
        "ping_err": "❌ تعذر الوصول للخادم",
        "ping_connecting": "⏳ جاري الفحص...",
        "hostname_label": "💻 اسم هذا الجهاز على الشبكة (Workstation Name):",
        
        "autostart_label": "🚀 تشغيل التطبيق تلقائياً مع بدء تشغيل الويندوز",
        "save_btn": "حفظ وبدء التشغيل  ➜"
    },
    "en": {
        "win_title": "DataCore - System Architecture Setup Wizard",
        "header_title": "DataCore - System Architecture Setup",
        "subtitle": "Select this machine's operational role on your Local Area Network to begin:",
        "lang_btn": "🌐 العربية",
        "master_title": "Master Control Hub",
        "master_desc": "Centralized administrator cockpit monitoring workstations with live screen grid, central storage, and remote control.",
        "client_title": "Client Workstation Node",
        "client_desc": "Locked-down kiosk station featuring instant desktop isolation, NTFS roaming storage, and live telemetry.",
        
        # Master Security Strings
        "master_security_title": "🛡️ Master Administrator Credentials Setup:",
        "master_security_desc": "These credentials protect the Control Hub and prevent unauthorized access.",
        "admin_username_label": "👤 Administrator Username:",
        "admin_password_label": "🔒 Administrator Password:",
        "admin_confirm_label": "🔒 Confirm Password:",
        "admin_pwd_empty": "⚠️ Please enter an administrator password.",
        "admin_pwd_mismatch": "❌ Passwords do not match!",

        # Client Network Strings
        "master_ip_label": "🌐 Master Host IP Address (Target):",
        "master_ip_placeholder": "e.g. 192.168.1.100 or 127.0.0.1",
        "auto_scan_btn": "🔍 Auto-Scan LAN",
        "scanning_lan": "⏳ Scanning Local Network for Master Hubs...",
        "scan_found_single": "✅ Auto-Discovered Master: {name} ({ip})",
        "scan_found_multi": "✅ Discovered {count} Master Hubs: {details}",
        "scan_not_found": "⚠️ No active Master found on LAN yet. Ensure Master PC is running or enter IP manually.",
        "test_ping_btn": "⚡ Test Ping",
        "ping_ok": "✅ Master Connected",
        "ping_err": "❌ Master Unreachable",
        "ping_connecting": "⏳ Checking...",
        "hostname_label": "💻 Station Local Hostname:",

        "autostart_label": "🚀 Launch automatically on Windows startup (Elevated Service)",
        "save_btn": "Save & Launch DataCore  ➜"
    }
}


class SetupWizard(QDialog):
    """Modern Executive System Architecture Setup Wizard with Reactive EN/AR Localization."""

    configured = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SetupWizard")
        self.setFixedSize(700, 720)
        self.setStyleSheet(WIZARD_THEME)
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.MSWindowsFixedSizeDialogHint)

        # Active Language ("ar" or "en")
        self.lang = config.language if config.language in ("ar", "en") else "ar"

        self._init_ui()
        self._apply_language(self.lang)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(28, 22, 28, 22)
        root_layout.setSpacing(14)

        # 1. Header Bar with Circular Logo & Language Toggle
        header_h = QHBoxLayout()
        header_h.setSpacing(12)

        self.lbl_logo = QLabel()
        circ_pix = make_circular_pixmap(LOGO_PATH, size=46)
        if not circ_pix.isNull():
            self.lbl_logo.setPixmap(circ_pix)
        else:
            self.lbl_logo.setText("⚡")
            self.lbl_logo.setStyleSheet("font-size: 26px;")
        header_h.addWidget(self.lbl_logo)

        v_head = QVBoxLayout()
        v_head.setSpacing(2)
        self.lbl_title = QLabel()
        self.lbl_title.setStyleSheet("font-size: 19px; font-weight: 900; color: #FFFFFF;")
        self.lbl_subtitle = QLabel()
        self.lbl_subtitle.setStyleSheet("font-size: 12px; color: #94A3B8;")
        v_head.addWidget(self.lbl_title)
        v_head.addWidget(self.lbl_subtitle)
        header_h.addLayout(v_head)

        header_h.addStretch()

        self.btn_lang = QPushButton()
        self.btn_lang.setObjectName("LangPill")
        self.btn_lang.setCursor(Qt.PointingHandCursor)
        self.btn_lang.clicked.connect(self._toggle_lang)
        header_h.addWidget(self.btn_lang)

        root_layout.addLayout(header_h)

        # 2. Selectable Exclusive Role Cards (Master OR Client)
        self.card_master = QFrame()
        self.card_master.setObjectName("RoleCard")
        self.card_master.setCursor(Qt.PointingHandCursor)
        layout_m = QVBoxLayout(self.card_master)
        layout_m.setContentsMargins(18, 14, 18, 14)
        layout_m.setSpacing(4)

        self.rb_master = QRadioButton()
        self.rb_master.setStyleSheet("color: #F97316; font-size: 15px; font-weight: 800;")
        self.lbl_master_desc = QLabel()
        self.lbl_master_desc.setWordWrap(True)
        self.lbl_master_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-right: 28px; line-height: 1.4;")
        layout_m.addWidget(self.rb_master)
        layout_m.addWidget(self.lbl_master_desc)
        root_layout.addWidget(self.card_master)

        self.card_client = QFrame()
        self.card_client.setObjectName("RoleCard")
        self.card_client.setCursor(Qt.PointingHandCursor)
        layout_c = QVBoxLayout(self.card_client)
        layout_c.setContentsMargins(18, 14, 18, 14)
        layout_c.setSpacing(4)

        self.rb_client = QRadioButton()
        self.rb_client.setStyleSheet("color: #38BDF8; font-size: 15px; font-weight: 800;")
        self.lbl_client_desc = QLabel()
        self.lbl_client_desc.setWordWrap(True)
        self.lbl_client_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-right: 28px; line-height: 1.4;")
        layout_c.addWidget(self.rb_client)
        layout_c.addWidget(self.lbl_client_desc)
        root_layout.addWidget(self.card_client)

        # Card clicks trigger mutual selection
        self.card_master.mousePressEvent = lambda e: self.rb_master.setChecked(True)
        self.card_client.mousePressEvent = lambda e: self.rb_client.setChecked(True)

        # 3A. Master Security Configuration Card (Displayed when Master selected)
        self.master_security_card = QFrame()
        self.master_security_card.setObjectName("ConfigCard")
        sec_layout = QVBoxLayout(self.master_security_card)
        sec_layout.setContentsMargins(18, 14, 18, 14)
        sec_layout.setSpacing(8)

        self.lbl_sec_title = QLabel()
        self.lbl_sec_title.setStyleSheet("color: #F97316; font-size: 13px; font-weight: 800;")
        self.lbl_sec_desc = QLabel()
        self.lbl_sec_desc.setStyleSheet("color: #94A3B8; font-size: 11px;")
        sec_layout.addWidget(self.lbl_sec_title)
        sec_layout.addWidget(self.lbl_sec_desc)

        # Admin username & passwords
        grid_sec = QHBoxLayout()
        grid_sec.setSpacing(12)

        v_u = QVBoxLayout()
        self.lbl_admin_u = QLabel()
        self.lbl_admin_u.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 700;")
        self.txt_admin_user = QLineEdit(config.admin_username or "admin")
        v_u.addWidget(self.lbl_admin_u)
        v_u.addWidget(self.txt_admin_user)
        grid_sec.addLayout(v_u)

        v_p1 = QVBoxLayout()
        self.lbl_admin_p1 = QLabel()
        self.lbl_admin_p1.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 700;")
        self.txt_admin_pwd = PasswordEdit()
        self.txt_admin_pwd.setPlaceholderText("••••••••")
        v_p1.addWidget(self.lbl_admin_p1)
        v_p1.addWidget(self.txt_admin_pwd)
        grid_sec.addLayout(v_p1)

        v_p2 = QVBoxLayout()
        self.lbl_admin_p2 = QLabel()
        self.lbl_admin_p2.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 700;")
        self.txt_admin_confirm = PasswordEdit()
        self.txt_admin_confirm.setPlaceholderText("••••••••")
        v_p2.addWidget(self.lbl_admin_p2)
        v_p2.addWidget(self.txt_admin_confirm)
        grid_sec.addLayout(v_p2)

        sec_layout.addLayout(grid_sec)

        self.lbl_master_err = QLabel()
        self.lbl_master_err.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 800;")
        self.lbl_master_err.hide()
        sec_layout.addWidget(self.lbl_master_err)

        root_layout.addWidget(self.master_security_card)

        # 3B. Client Configuration Card (Displayed when Client selected)
        self.settings_card = QFrame()
        self.settings_card.setObjectName("ConfigCard")
        settings_layout = QVBoxLayout(self.settings_card)
        settings_layout.setContentsMargins(18, 14, 18, 14)
        settings_layout.setSpacing(8)

        # Master IP Header with Auto-Scan Button
        ip_header_h = QHBoxLayout()
        self.lbl_master_ip = QLabel()
        self.lbl_master_ip.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        ip_header_h.addWidget(self.lbl_master_ip)
        ip_header_h.addStretch()

        self.btn_auto_scan = QPushButton()
        self.btn_auto_scan.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #0369A1);
                color: #FFFFFF;
                border: 1px solid #38BDF8;
                border-radius: 6px;
                padding: 4px 12px;
                font-size: 11px;
                font-weight: 800;
            }
            QPushButton:hover {
                background: #0284C7;
            }
        """)
        self.btn_auto_scan.setCursor(Qt.PointingHandCursor)
        self.btn_auto_scan.clicked.connect(self._run_auto_scan)
        ip_header_h.addWidget(self.btn_auto_scan)
        settings_layout.addLayout(ip_header_h)

        ip_h = QHBoxLayout()
        ip_h.setSpacing(8)
        self.txt_master_ip = QLineEdit(config.master_ip)
        self.btn_ping = QPushButton()
        self.btn_ping.setObjectName("ActionBtn")
        self.btn_ping.setCursor(Qt.PointingHandCursor)
        self.btn_ping.clicked.connect(self._test_connection)
        ip_h.addWidget(self.txt_master_ip, stretch=1)
        ip_h.addWidget(self.btn_ping)
        settings_layout.addLayout(ip_h)

        # Discovery Status Badge
        self.lbl_scan_status = QLabel()
        self.lbl_scan_status.setWordWrap(True)
        self.lbl_scan_status.hide()
        settings_layout.addWidget(self.lbl_scan_status)

        # Hostname
        self.lbl_hostname = QLabel()
        self.lbl_hostname.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 700;")
        settings_layout.addWidget(self.lbl_hostname)

        self.txt_pc_name = QLineEdit(config.pc_name)
        settings_layout.addWidget(self.txt_pc_name)

        root_layout.addWidget(self.settings_card)

        # 4. Auto-Start Checkbox
        self.chk_autostart = QCheckBox()
        self.chk_autostart.setChecked(config.auto_start)
        root_layout.addWidget(self.chk_autostart)

        root_layout.addStretch()

        # Mutually exclusive QButtonGroup ensuring ONLY ONE can ever be selected
        self.role_group = QButtonGroup(self)
        self.role_group.setExclusive(True)
        self.role_group.addButton(self.rb_master, 1)
        self.role_group.addButton(self.rb_client, 2)
        
        self.rb_master.toggled.connect(self._on_role_changed)
        self.rb_client.toggled.connect(self._on_role_changed)
        
        # Default to Client
        self.rb_client.setChecked(True)
        self._on_role_changed()

        # 5. Bottom Action Button
        btn_h = QHBoxLayout()
        btn_h.addStretch()
        self.btn_save = QPushButton()
        self.btn_save.setObjectName("PrimaryBtn")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(44)
        self.btn_save.clicked.connect(self._save_and_finish)
        btn_h.addWidget(self.btn_save)

        root_layout.addLayout(btn_h)

    def _apply_language(self, lang: str):
        """Re-applies all translated texts and sets layout direction (RTL for Arabic, LTR for English)."""
        self.lang = lang
        texts = WIZARD_TEXTS.get(lang, WIZARD_TEXTS["ar"])

        # Set Window Title
        self.setWindowTitle(texts["win_title"])

        # Set Layout Direction
        if lang == "ar":
            self.setLayoutDirection(Qt.RightToLeft)
            self.lbl_master_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-right: 28px; margin-left: 0px; line-height: 1.4;")
            self.lbl_client_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-right: 28px; margin-left: 0px; line-height: 1.4;")
        else:
            self.setLayoutDirection(Qt.LeftToRight)
            self.lbl_master_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-left: 28px; margin-right: 0px; line-height: 1.4;")
            self.lbl_client_desc.setStyleSheet("color: #94A3B8; font-size: 12px; margin-left: 28px; margin-right: 0px; line-height: 1.4;")

        # Apply Strings
        self.lbl_title.setText(texts["header_title"])
        self.lbl_subtitle.setText(texts["subtitle"])
        self.btn_lang.setText(texts["lang_btn"])

        self.rb_master.setText(texts["master_title"])
        self.lbl_master_desc.setText(texts["master_desc"])

        self.rb_client.setText(texts["client_title"])
        self.lbl_client_desc.setText(texts["client_desc"])

        # Master Security Card Strings
        self.lbl_sec_title.setText(texts["master_security_title"])
        self.lbl_sec_desc.setText(texts["master_security_desc"])
        self.lbl_admin_u.setText(texts["admin_username_label"])
        self.lbl_admin_p1.setText(texts["admin_password_label"])
        self.lbl_admin_p2.setText(texts["admin_confirm_label"])

        # Client Network Strings
        self.lbl_master_ip.setText(texts["master_ip_label"])
        self.btn_auto_scan.setText(texts["auto_scan_btn"])
        self.txt_master_ip.setPlaceholderText(texts["master_ip_placeholder"])
        self.btn_ping.setText(texts["test_ping_btn"])
        self.lbl_hostname.setText(texts["hostname_label"])

        self.chk_autostart.setText(texts["autostart_label"])
        self.btn_save.setText(texts["save_btn"])

    def _toggle_lang(self):
        new_lang = "ar" if self.lang == "en" else "en"
        config.language = new_lang
        config.save()
        self._apply_language(new_lang)

    def _on_role_changed(self):
        is_master = self.rb_master.isChecked()
        self.card_master.setProperty("selected", "true" if is_master else "false")
        self.card_client.setProperty("selected", "false" if is_master else "true")
        self.card_master.style().unpolish(self.card_master)
        self.card_master.style().polish(self.card_master)
        self.card_client.style().unpolish(self.card_client)
        self.card_client.style().polish(self.card_client)

        # Mutually exclusive: Show Master Security when Master selected; Show Client Settings when Client selected
        self.master_security_card.setVisible(is_master)
        self.settings_card.setVisible(not is_master)

    def _run_auto_scan(self):
        texts = WIZARD_TEXTS.get(self.lang, WIZARD_TEXTS["ar"])
        self.btn_auto_scan.setEnabled(False)
        self.lbl_scan_status.setText(texts["scanning_lan"])
        self.lbl_scan_status.setStyleSheet("color: #38BDF8; font-size: 11px; font-weight: 700; padding: 4px 0;")
        self.lbl_scan_status.show()

        def do_scan():
            from network.discovery import LANScanner
            masters = LANScanner.scan_for_masters(timeout=2.5)
            QTimer.singleShot(0, lambda: self._on_scan_finished(masters))

        threading.Thread(target=do_scan, daemon=True).start()

    def _on_scan_finished(self, masters: list):
        texts = WIZARD_TEXTS.get(self.lang, WIZARD_TEXTS["ar"])
        self.btn_auto_scan.setEnabled(True)

        if not masters:
            self.lbl_scan_status.setText(texts["scan_not_found"])
            self.lbl_scan_status.setStyleSheet("color: #F87171; font-size: 11px; font-weight: 700; padding: 4px 0;")
        elif len(masters) == 1:
            m = masters[0]
            self.txt_master_ip.setText(m["ip"])
            msg = texts["scan_found_single"].format(name=m["name"], ip=m["ip"])
            self.lbl_scan_status.setText(msg)
            self.lbl_scan_status.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 800; padding: 4px 0;")
        else:
            # Multiple Masters discovered in the same lab!
            ips = ", ".join([m["ip"] for m in masters])
            details = " + ".join([f"{m['name']} ({m['ip']})" for m in masters])
            self.txt_master_ip.setText(ips)
            msg = texts["scan_found_multi"].format(count=len(masters), details=details)
            self.lbl_scan_status.setText(msg)
            self.lbl_scan_status.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 800; padding: 4px 0;")

    def _test_connection(self):
        target_ip = self.txt_master_ip.text().strip()
        texts = WIZARD_TEXTS.get(self.lang, WIZARD_TEXTS["ar"])

        # In case multiple IPs were entered, test the first one
        if "," in target_ip:
            target_ip = target_ip.split(",")[0].strip()

        self.btn_ping.setText(texts["ping_connecting"])
        self.btn_ping.setEnabled(False)
        QApplication.processEvents()

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2.0)
            res = sock.connect_ex((target_ip, 48500))
            sock.close()
            if res == 0:
                self.btn_ping.setText(texts["ping_ok"])
                self.btn_ping.setStyleSheet("background-color: #065F46; color: #34D399; font-weight: bold; border: 1px solid #10B981;")
            else:
                self.btn_ping.setText(texts["ping_err"])
                self.btn_ping.setStyleSheet("background-color: #7F1D1D; color: #F87171; font-weight: bold; border: 1px solid #EF4444;")
        except Exception:
            self.btn_ping.setText(texts["ping_err"])
            self.btn_ping.setStyleSheet("background-color: #7F1D1D; color: #F87171; font-weight: bold; border: 1px solid #EF4444;")

        self.btn_ping.setEnabled(True)
        QTimer.singleShot(3500, lambda: self._reset_ping_btn())

    def _reset_ping_btn(self):
        texts = WIZARD_TEXTS.get(self.lang, WIZARD_TEXTS["ar"])
        self.btn_ping.setText(texts["test_ping_btn"])
        self.btn_ping.setStyleSheet("")

    def _save_and_finish(self):
        role = "MASTER" if self.rb_master.isChecked() else "CLIENT"
        texts = WIZARD_TEXTS.get(self.lang, WIZARD_TEXTS["ar"])

        if role == "MASTER":
            u = self.txt_admin_user.text().strip() or "admin"
            p1 = self.txt_admin_pwd.text().strip()
            p2 = self.txt_admin_confirm.text().strip()

            if not p1:
                self.lbl_master_err.setText(texts["admin_pwd_empty"])
                self.lbl_master_err.show()
                self.txt_admin_pwd.setFocus()
                return

            if p1 != p2:
                self.lbl_master_err.setText(texts["admin_pwd_mismatch"])
                self.lbl_master_err.show()
                self.txt_admin_confirm.setFocus()
                return

            self.lbl_master_err.hide()
            config.set_admin_credentials(u, p1)

        elif role == "CLIENT":
            ip_val = self.txt_master_ip.text().strip()
            pc_val = self.txt_pc_name.text().strip()
            if ip_val:
                config.master_ip = ip_val
            if pc_val:
                config.pc_name = pc_val

        config.node_role = role
        config.auto_start = self.chk_autostart.isChecked()
        config.save()

        if config.auto_start:
            exe_path = sys.executable if getattr(sys, 'frozen', False) else f'"{sys.executable}" "{sys.argv[0]}"'
            Win32SecurityManager.set_autostart("UnifiedWorkspaceSystem", exe_path, True)

        self.configured.emit(role)
        self.accept()
