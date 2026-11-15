from PyQt5.QtWidgets import QLineEdit, QPushButton
from PyQt5.QtCore import Qt

class PasswordEdit(QLineEdit):
    """Modern password input field with embedded Show/Hide (eye toggle) button."""

    def __init__(self, placeholder="••••••••", parent=None):
        super().__init__(parent)
        self.setEchoMode(QLineEdit.Password)
        self.setPlaceholderText(placeholder)
        self.setTextMargins(10, 0, 36, 0)

        self.btn_eye = QPushButton("👁️", self)
        self.btn_eye.setCursor(Qt.PointingHandCursor)
        self.btn_eye.setFixedSize(28, 28)
        self.btn_eye.setToolTip("إظهار / إخفاء كلمة المرور")
        self.btn_eye.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 13px;
                padding: 0px;
                margin: 0px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.18);
                border-radius: 14px;
            }
        """)
        self.btn_eye.clicked.connect(self._toggle_echo)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Position button on the right inside the field
        self.btn_eye.move(self.width() - self.btn_eye.width() - 6, (self.height() - self.btn_eye.height()) // 2)

    def _toggle_echo(self):
        if self.echoMode() == QLineEdit.Password:
            self.setEchoMode(QLineEdit.Normal)
            self.btn_eye.setText("🔒")
            self.btn_eye.setToolTip("إخفاء كلمة المرور")
        else:
            self.setEchoMode(QLineEdit.Password)
            self.btn_eye.setText("👁️")
            self.btn_eye.setToolTip("إظهار كلمة المرور")
