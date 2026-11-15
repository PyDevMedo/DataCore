from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QProgressBar
)
from PyQt5.QtCore import Qt, QTimer
from core.logger import app_logger
from ui.widgets.password_edit import PasswordEdit

class ForcedChangePasswordDialog(QDialog):
    """Compact translucent modal dialog forcing user to set their personal password upon first login."""

    def __init__(self, username: str, client_service, parent=None):
        super().__init__(parent)
        self.username = username
        self.client_service = client_service
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(360, 330)
        self._init_ui()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        # Transparent Frosted Glass Card
        card = QFrame()
        card.setObjectName("CompactGlassCard")
        card.setStyleSheet("""
            QFrame#CompactGlassCard {
                background-color: rgba(10, 14, 24, 0.60);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-top: 1.5px solid rgba(249, 115, 22, 0.7);
                border-radius: 20px;
            }
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(22, 18, 22, 18)
        c_layout.setSpacing(10)

        # Header Title
        title_h = QHBoxLayout()
        title_h.setAlignment(Qt.AlignCenter)
        lbl_icon = QLabel("🔐")
        lbl_icon.setStyleSheet("font-size: 16px; background: transparent;")
        title_h.addWidget(lbl_icon)

        title = QLabel("تعيين كلمة المرور")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF; background: transparent;")
        title_h.addWidget(title)
        c_layout.addLayout(title_h)

        desc = QLabel("يرجى تعيين كلمة مرور جديدة لحسابك للدخول:")
        desc.setAlignment(Qt.AlignCenter)
        desc.setStyleSheet("color: rgba(255, 255, 255, 0.75); font-size: 11px; background: transparent;")
        c_layout.addWidget(desc)

        # Input 1: New Password
        self.txt_p1 = PasswordEdit("كلمة المرور الجديدة")
        self.txt_p1.setFixedHeight(40)
        self.txt_p1.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 12px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid rgba(255, 255, 255, 0.6);
                background-color: rgba(255, 255, 255, 0.15);
            }
        """)
        self.txt_p1.textChanged.connect(self._validate_inputs)
        self.txt_p1.returnPressed.connect(self._on_p1_enter)
        c_layout.addWidget(self.txt_p1)

        # Input 2: Confirm Password
        self.txt_p2 = PasswordEdit("تأكيد كلمة المرور")
        self.txt_p2.setFixedHeight(40)
        self.txt_p2.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 12px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid rgba(255, 255, 255, 0.6);
                background-color: rgba(255, 255, 255, 0.15);
            }
        """)
        self.txt_p2.textChanged.connect(self._validate_inputs)
        self.txt_p2.returnPressed.connect(self._handle_submit)
        c_layout.addWidget(self.txt_p2)

        # Status / Validation Message
        self.lbl_msg = QLabel("")
        self.lbl_msg.setAlignment(Qt.AlignCenter)
        self.lbl_msg.setStyleSheet("color: #F87171; font-size: 11px; font-weight: 700; background: transparent;")
        self.lbl_msg.hide()
        c_layout.addWidget(self.lbl_msg)

        # Animated Progress bar
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(2)
        self.progress.setStyleSheet("QProgressBar::chunk { background-color: rgba(255, 255, 255, 0.8); }")
        self.progress.hide()
        c_layout.addWidget(self.progress)

        # Submit Button
        self.btn_submit = QPushButton("حفظ ومتابعة  ➜")
        self.btn_submit.setCursor(Qt.PointingHandCursor)
        self.btn_submit.setFixedHeight(40)
        self.btn_submit.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.16);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.28);
                border-radius: 12px;
                font-size: 13px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.26);
                border: 1px solid rgba(255, 255, 255, 0.5);
            }
            QPushButton:pressed {
                background-color: rgba(255, 255, 255, 0.12);
            }
            QPushButton:disabled {
                background-color: rgba(255, 255, 255, 0.05);
                color: rgba(255, 255, 255, 0.3);
            }
        """)
        self.btn_submit.clicked.connect(self._handle_submit)
        c_layout.addWidget(self.btn_submit)

        root_layout.addWidget(card)

    def _validate_inputs(self):
        p1 = self.txt_p1.text().strip()
        p2 = self.txt_p2.text().strip()

        if not p1 and not p2:
            self.lbl_msg.hide()
            return

        if len(p1) < 4:
            self.lbl_msg.setText("● يجب ألا تقل عن 4 خانات.")
            self.lbl_msg.setStyleSheet("color: #F87171; font-size: 10px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()
            return

        if p1 == "0000":
            self.lbl_msg.setText("● لا يمكن استخدام كلمة 0000 الافتراضية.")
            self.lbl_msg.setStyleSheet("color: #F87171; font-size: 10px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()
            return

        if p2 and p1 != p2:
            self.lbl_msg.setText("● كلمتا المرور غير متطابقتين.")
            self.lbl_msg.setStyleSheet("color: #F87171; font-size: 10px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()
            return

        if p1 == p2 and len(p1) >= 4:
            self.lbl_msg.setText("✅ كلمة المرور صالحة ومتطابقة.")
            self.lbl_msg.setStyleSheet("color: #34D399; font-size: 10px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()
        else:
            self.lbl_msg.hide()

    def _on_p1_enter(self):
        p1 = self.txt_p1.text().strip()
        p2 = self.txt_p2.text().strip()
        if not p2:
            self.txt_p2.setFocus()
            self.txt_p2.selectAll()
        else:
            self._handle_submit()

    def _handle_submit(self):
        p1 = self.txt_p1.text().strip()
        p2 = self.txt_p2.text().strip()

        if len(p1) < 4 or p1 != p2 or p1 == "0000":
            self._validate_inputs()
            return

        self.btn_submit.setEnabled(False)
        self.progress.show()
        self.lbl_msg.setText("جار الحفظ...")
        self.lbl_msg.setStyleSheet("color: rgba(255, 255, 255, 0.8); font-size: 11px; font-weight: 700; background: transparent;")
        self.lbl_msg.show()

        res = self.client_service.change_password(self.username, p1)
        if res.get("success"):
            self.progress.hide()
            self.lbl_msg.setText("✅ تم الحفظ بنجاح! جار الدخول...")
            self.lbl_msg.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 800; background: transparent;")
            QTimer.singleShot(800, self.accept)
        else:
            self.progress.hide()
            self.btn_submit.setEnabled(True)
            err = res.get("error", "فشل الاتصال بالخادم.")
            self.lbl_msg.setText(f"❌ {err}")
            self.lbl_msg.setStyleSheet("color: #EF4444; font-size: 10px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()

    def reject(self):
        # Prevent escaping via Esc
        pass


class UserChangePasswordDialog(QDialog):
    """Compact translucent voluntary password change dialog invoked from User Workspace Dock."""

    def __init__(self, username: str, client_service, parent=None):
        super().__init__(parent)
        self.username = username
        self.client_service = client_service
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(350, 310)
        self._init_ui()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        card = QFrame()
        card.setObjectName("UserChangeCard")
        card.setStyleSheet("""
            QFrame#UserChangeCard {
                background-color: rgba(10, 14, 24, 0.70);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-top: 1.5px solid rgba(56, 189, 248, 0.7);
                border-radius: 20px;
            }
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(22, 16, 22, 16)
        c_layout.setSpacing(10)

        # Header with close button
        top_h = QHBoxLayout()
        lbl_title = QLabel("🔑 تغيير كلمة المرور")
        lbl_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #FFFFFF; background: transparent;")
        top_h.addWidget(lbl_title)
        top_h.addStretch()

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(22, 22)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("background: transparent; color: #94A3B8; font-size: 12px; font-weight: 800; border: none;")
        btn_close.clicked.connect(self.reject)
        top_h.addWidget(btn_close)
        c_layout.addLayout(top_h)

        # Inputs
        self.txt_p1 = PasswordEdit("كلمة المرور الجديدة")
        self.txt_p1.setFixedHeight(38)
        self.txt_p1.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 10px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid #38BDF8;
                background-color: rgba(255, 255, 255, 0.14);
            }
        """)
        self.txt_p1.returnPressed.connect(self._on_p1_enter)
        c_layout.addWidget(self.txt_p1)

        self.txt_p2 = PasswordEdit("تأكيد كلمة المرور")
        self.txt_p2.setFixedHeight(38)
        self.txt_p2.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 10px;
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid #38BDF8;
                background-color: rgba(255, 255, 255, 0.14);
            }
        """)
        self.txt_p2.returnPressed.connect(self._handle_save)
        c_layout.addWidget(self.txt_p2)

        self.lbl_msg = QLabel("")
        self.lbl_msg.setAlignment(Qt.AlignCenter)
        self.lbl_msg.setStyleSheet("color: #F87171; font-size: 10px; font-weight: 700; background: transparent;")
        self.lbl_msg.hide()
        c_layout.addWidget(self.lbl_msg)

        btn_save = QPushButton("💾 تحديث كلمة المرور")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setFixedHeight(38)
        btn_save.setStyleSheet("""
            QPushButton {
                background-color: rgba(56, 189, 248, 0.25);
                color: #FFFFFF;
                border: 1px solid rgba(56, 189, 248, 0.5);
                border-radius: 10px;
                font-weight: 700;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #0284C7;
            }
        """)
        btn_save.clicked.connect(self._handle_save)
        c_layout.addWidget(btn_save)

        root_layout.addWidget(card)

    def _on_p1_enter(self):
        p1 = self.txt_p1.text().strip()
        p2 = self.txt_p2.text().strip()
        if not p2:
            self.txt_p2.setFocus()
            self.txt_p2.selectAll()
        else:
            self._handle_save()

    def _handle_save(self):
        p1 = self.txt_p1.text().strip()
        p2 = self.txt_p2.text().strip()

        if len(p1) < 4:
            self.lbl_msg.setText("يجب ألا تقل عن 4 خانات.")
            self.lbl_msg.show()
            return
        if p1 != p2:
            self.lbl_msg.setText("كلمتا المرور غير متطابقتين.")
            self.lbl_msg.show()
            return

        res = self.client_service.change_password(self.username, p1)
        if res.get("success"):
            self.lbl_msg.setText("✅ تم تحديث كلمة المرور بنجاح.")
            self.lbl_msg.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 700; background: transparent;")
            self.lbl_msg.show()
            QTimer.singleShot(800, self.accept)
        else:
            self.lbl_msg.setText(f"❌ {res.get('error', 'تعذر التحديث')}")
            self.lbl_msg.show()
