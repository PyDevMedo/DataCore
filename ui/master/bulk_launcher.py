from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QFrame, QRadioButton, QButtonGroup
)
from PyQt5.QtCore import Qt
from network.master_server import master_control
from core.database import db

class BulkLaunchAppDialog(QDialog):
    """Cockpit to launch applications or web URLs simultaneously across the lab."""

    def __init__(self, target_pc: str = "ALL", parent=None):
        super().__init__(parent)
        self.target_pc = target_pc
        self.setWindowTitle("DataCore - تشغيل برنامج أو رابط جماعي")
        self.setFixedSize(480, 420)
        self.setStyleSheet("""
            QDialog {
                background-color: #0E121E;
                color: #FFFFFF;
                font-family: "Segoe UI", "Cairo", sans-serif;
            }
            QFrame#PresetCard {
                background-color: #141826;
                border: 1px solid #1F273D;
                border-radius: 8px;
            }
            QPushButton#PresetBtn {
                background-color: #192033;
                color: #E2E8F0;
                border: 1px solid #252F4A;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 11px;
                font-weight: 700;
                text-align: right;
            }
            QPushButton#PresetBtn:hover {
                background-color: #242E49;
                border-color: #F97316;
                color: #FFFFFF;
            }
        """)

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Title
        top_v = QVBoxLayout()
        lbl_title = QLabel("🚀 تشغيل برنامج أو موقع جماعي بضغطة واحدة")
        lbl_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #FFFFFF;")
        lbl_sub = QLabel("اختر برنامجاً من القائمة الجاهزة أو أدخل مسار أي تطبيق أو رابط موقع لفتحه فوراً على أجهزة المعمل.")
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("font-size: 11px; color: #94A3B8; line-height: 1.4;")
        top_v.addWidget(lbl_title)
        top_v.addWidget(lbl_sub)
        layout.addLayout(top_v)

        # Target Selector
        t_layout = QHBoxLayout()
        lbl_t = QLabel("الأجهزة المستهدفة:")
        lbl_t.setStyleSheet("font-size: 12px; font-weight: 700; color: #E2E8F0;")
        t_layout.addWidget(lbl_t)

        self.cb_target = QComboBox()
        self.cb_target.setStyleSheet("background-color: #161B29; border: 1px solid #242D42; border-radius: 6px; padding: 6px 12px; color: #FFFFFF; font-weight: bold;")
        self.cb_target.addItem("🌐 كافة المحطات المتصلة بالمعمل", "ALL")

        with master_control._clients_lock:
            for pc in master_control.active_clients:
                self.cb_target.addItem(f"💻 {pc}", pc)

        idx = self.cb_target.findData(self.target_pc)
        if idx >= 0:
            self.cb_target.setCurrentIndex(idx)

        t_layout.addWidget(self.cb_target, stretch=1)
        layout.addLayout(t_layout)

        # Quick Presets Frame
        card = QFrame()
        card.setObjectName("PresetCard")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(10, 10, 10, 10)
        c_layout.setSpacing(6)

        lbl_presets = QLabel("البرامج الشائعة (بنقرة واحدة):")
        lbl_presets.setStyleSheet("font-size: 11px; font-weight: 800; color: #F97316;")
        c_layout.addWidget(lbl_presets)

        presets = [
            ("🌐 متصفح الإنترنت (Google Chrome / Edge)", "start msedge || start chrome"),
            ("💻 محرر الأكواد البرمجية (Visual Studio Code)", "code"),
            ("📝 المفكرة النصية (Notepad)", "notepad.exe"),
            ("🧮 الآلة الحاسبة (Calculator)", "calc.exe"),
            ("📁 مستكشف ملفات ويندوز (File Explorer)", "explorer.exe")
        ]

        for title, cmd in presets:
            btn = QPushButton(title)
            btn.setObjectName("PresetBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, c=cmd: self.txt_cmd.setText(c))
            c_layout.addWidget(btn)

        layout.addWidget(card)

        # Custom Command Input
        lbl_custom = QLabel("أو أدخل مسار البرنامج / رابط الموقع:")
        lbl_custom.setStyleSheet("font-size: 11px; font-weight: 700; color: #94A3B8;")
        layout.addWidget(lbl_custom)

        self.txt_cmd = QLineEdit()
        self.txt_cmd.setPlaceholderText("مثال: https://google.com أو notepad.exe")
        self.txt_cmd.setStyleSheet("background-color: #141824; border: 1px solid #232B3E; border-radius: 8px; padding: 8px 12px; color: #FFFFFF; font-size: 12px;")
        layout.addWidget(self.txt_cmd)

        self.lbl_status = QLabel()
        self.lbl_status.setStyleSheet("font-size: 11px; font-weight: 700;")
        self.lbl_status.hide()
        layout.addWidget(self.lbl_status)

        # Action Buttons
        btn_h = QHBoxLayout()
        btn_h.addStretch()

        self.btn_cancel = QPushButton("إلغاء")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setStyleSheet("background: transparent; color: #94A3B8; border: none; font-weight: bold; padding: 8px 16px;")
        self.btn_cancel.clicked.connect(self.reject)
        btn_h.addWidget(self.btn_cancel)

        self.btn_launch = QPushButton("تشغيل فوراً 🚀")
        self.btn_launch.setCursor(Qt.PointingHandCursor)
        self.btn_launch.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F97316, stop:1 #EA580C);
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 9px 22px;
                font-weight: 800;
                font-size: 13px;
            }
            QPushButton:hover {
                background: #F97316;
            }
        """)
        self.btn_launch.clicked.connect(self._launch)
        btn_h.addWidget(self.btn_launch)

        layout.addLayout(btn_h)

    def _launch(self):
        cmd = self.txt_cmd.text().strip()
        if not cmd:
            self.lbl_status.setText("⚠️ يرجى اختيار أو إدخال أمر تشغيل.")
            self.lbl_status.setStyleSheet("color: #F59E0B; font-size: 11px; font-weight: 800;")
            self.lbl_status.show()
            return

        target = self.cb_target.currentData() or "ALL"
        if target == "ALL":
            master_control.broadcast_launch_app(cmd)
            db.log_activity("APP_LAUNCH", "المدير", "ALL", "LAN", f"تشغيل جماعي للتطبيق: {cmd}")
            self.lbl_status.setText("✅ تم إرسال أمر التشغيل لكافة محطات العمل بنجاح!")
        else:
            master_control.launch_app(target, cmd)
            db.log_activity("APP_LAUNCH", "المدير", target, "LAN", f"تشغيل تطبيق على {target}: {cmd}")
            self.lbl_status.setText(f"✅ تم إرسال أمر التشغيل للجهاز {target} بنجاح!")

        self.lbl_status.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 800;")
        self.lbl_status.show()
        self.btn_launch.setEnabled(False)
