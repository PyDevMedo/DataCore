from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QWidget, QFrame, QCheckBox
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from core.database import db
from config import config
from ui.fluent_styles import DARK_THEME_QSS
from workspace.quota import QuotaManager
from ui.widgets.password_edit import PasswordEdit

class CreateUserDialog(QDialog):
    """Dialog for creating a new user with default password '0000' and quota."""

    user_created = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DataCore - إضافة مستخدم جديد")
        self.setFixedSize(460, 380)
        self.setStyleSheet(DARK_THEME_QSS)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(16)

        title = QLabel("➕ إضافة مستخدم جديد")
        title.setObjectName("HeaderTitle")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 18, 20, 18)
        c_layout.setSpacing(12)

        # Username
        c_layout.addWidget(QLabel("اسم المستخدم:"))
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("مثال: User_01")
        c_layout.addWidget(self.txt_username)

        # Default Password
        c_layout.addWidget(QLabel("كلمة المرور المبدئية:"))
        self.txt_password = PasswordEdit("0000")
        self.txt_password.setText("0000")
        c_layout.addWidget(self.txt_password)

        # Quota
        c_layout.addWidget(QLabel("سعة التخزين المحددة:"))
        self.cmb_quota = QComboBox()
        self.cmb_quota.addItem("2 جيجابايت", 2048)
        self.cmb_quota.addItem("3 جيجابايت", 3072)
        self.cmb_quota.addItem("4 جيجابايت - قياسي", 4096)
        self.cmb_quota.setCurrentIndex(2)
        c_layout.addWidget(self.cmb_quota)

        self.lbl_error = QLabel("")
        self.lbl_error.setAlignment(Qt.AlignCenter)
        self.lbl_error.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 700;")
        self.lbl_error.hide()
        c_layout.addWidget(self.lbl_error)

        layout.addWidget(card)

        # Buttons
        b_layout = QHBoxLayout()
        b_layout.addStretch()

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.clicked.connect(self.reject)
        b_layout.addWidget(btn_cancel)

        btn_save = QPushButton("إنشاء الحساب")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self._create_user)
        b_layout.addWidget(btn_save)

        layout.addLayout(b_layout)

    def _create_user(self):
        username = self.txt_username.text().strip()
        pwd = self.txt_password.text().strip() or "0000"
        quota_mb = self.cmb_quota.currentData()

        if not username:
            self.lbl_error.setText("⚠️ يرجى إدخال اسم المستخدم.")
            self.lbl_error.show()
            return

        success = db.create_user(username, pwd, quota_mb)
        if success:
            self.user_created.emit()
            self.accept()
        else:
            self.lbl_error.setText(f"❌ تعذر إنشاء المستخدم '{username}'. الاسم مستخدم مسبقاً.")
            self.lbl_error.show()


class EditUserDialog(QDialog):
    """Modal to edit user details (Username, Password, Quota, or Delete)."""

    user_updated = pyqtSignal()

    def __init__(self, user_data: dict, parent=None):
        super().__init__(parent)
        self.user_data = user_data
        self.setWindowTitle(f"تعديل بيانات المستخدم: {user_data.get('username')}")
        self.setFixedSize(480, 460)
        self.setStyleSheet(DARK_THEME_QSS)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 26)
        layout.setSpacing(14)

        title = QLabel(f"✏️ تعديل بيانات المستخدم: {self.user_data.get('username')}")
        title.setObjectName("HeaderTitle")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF;")
        layout.addWidget(title)

        card = QFrame()
        card.setObjectName("Card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(20, 16, 20, 16)
        c_layout.setSpacing(10)

        # Username
        c_layout.addWidget(QLabel("اسم المستخدم:"))
        self.txt_username = QLineEdit(self.user_data.get("username", ""))
        c_layout.addWidget(self.txt_username)

        # Password
        c_layout.addWidget(QLabel("كلمة المرور (اتركها فارغة للإبقاء على الحالية):"))
        self.txt_password = PasswordEdit(f"الحالية: {self.user_data.get('current_password', '')}")
        c_layout.addWidget(self.txt_password)

        # Reset to 0000 Checkbox
        self.chk_reset_0000 = QCheckBox("🔄 إعادة الضبط لكلمة المرور المبدئية '0000' (إجبار التغيير عند الدخول)")
        self.chk_reset_0000.toggled.connect(self._on_reset_0000_toggled)
        c_layout.addWidget(self.chk_reset_0000)

        # Quota
        c_layout.addWidget(QLabel("سعة التخزين المخصصة:"))
        self.cmb_quota = QComboBox()
        self.cmb_quota.addItem("2 جيجابايت", 2048)
        self.cmb_quota.addItem("3 جيجابايت", 3072)
        self.cmb_quota.addItem("4 جيجابايت", 4096)
        
        curr_quota = self.user_data.get("storage_quota_mb", 4096)
        idx = 0
        if curr_quota >= 4096:
            idx = 2
        elif curr_quota >= 3072:
            idx = 1
        self.cmb_quota.setCurrentIndex(idx)
        c_layout.addWidget(self.cmb_quota)

        self.lbl_error = QLabel("")
        self.lbl_error.setAlignment(Qt.AlignCenter)
        self.lbl_error.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 700;")
        self.lbl_error.hide()
        c_layout.addWidget(self.lbl_error)

        layout.addWidget(card)

        # Bottom Actions: Save, Delete, Cancel
        b_layout = QHBoxLayout()
        
        btn_delete = QPushButton("🗑️ حذف الحساب")
        btn_delete.setObjectName("DangerButton")
        btn_delete.setStyleSheet("padding: 8px 14px; font-weight: bold;")
        btn_delete.clicked.connect(self._handle_delete)
        b_layout.addWidget(btn_delete)

        b_layout.addStretch()

        btn_cancel = QPushButton("إلغاء")
        btn_cancel.clicked.connect(self.reject)
        b_layout.addWidget(btn_cancel)

        btn_save = QPushButton("💾 حفظ التعديلات")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self._handle_save)
        b_layout.addWidget(btn_save)

        layout.addLayout(b_layout)

    def _on_reset_0000_toggled(self, checked: bool):
        if checked:
            self.txt_password.setText("0000")
            self.txt_password.setEnabled(False)
        else:
            self.txt_password.clear()
            self.txt_password.setEnabled(True)

    def _handle_save(self):
        new_uname = self.txt_username.text().strip()
        new_pwd = self.txt_password.text().strip() if self.txt_password.text().strip() else None
        is_default = self.chk_reset_0000.isChecked() or (new_pwd == "0000")
        quota = self.cmb_quota.currentData()

        if not new_uname:
            self.lbl_error.setText("⚠️ اسم المستخدم لا يمكن أن يكون فارغاً.")
            self.lbl_error.show()
            return

        user_id = self.user_data["id"]
        success = db.update_user(user_id, new_uname, new_pwd, is_default, quota)
        if success:
            self.user_updated.emit()
            self.accept()
        else:
            self.lbl_error.setText("❌ تعذر حفظ التعديلات. الاسم مستخدم لحساب آخر.")
            self.lbl_error.show()

    def _handle_delete(self):
        uname = self.user_data.get("username", "")
        db.delete_user(uname)
        self.user_updated.emit()
        self.accept()


class UserManagerWidget(QWidget):
    """Panel listing all users with clean 'Edit' button for modifying user credentials & quotas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self.refresh_users()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Top Bar
        top_h = QHBoxLayout()
        v_title = QVBoxLayout()
        title = QLabel("إدارة حسابات المستخدمين")
        title.setObjectName("HeaderTitle")
        title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF;")
        subtitle = QLabel("إدارة الحسابات، الحصص التخزينية، وتعيين كلمات المرور.")
        subtitle.setStyleSheet("color: #94A3B8; font-size: 12px;")
        v_title.addWidget(title)
        v_title.addWidget(subtitle)
        top_h.addLayout(v_title)

        top_h.addStretch()

        self.btn_create = QPushButton("➕ إضافة مستخدم جديد")
        self.btn_create.setObjectName("PrimaryButton")
        self.btn_create.setStyleSheet("padding: 8px 18px; font-weight: bold; font-size: 13px;")
        self.btn_create.clicked.connect(self._open_create_dialog)
        top_h.addWidget(self.btn_create)

        self.btn_refresh = QPushButton("🔄 تحديث")
        self.btn_refresh.clicked.connect(self.refresh_users)
        top_h.addWidget(self.btn_refresh)

        layout.addLayout(top_h)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "اسم المستخدم", "كلمة المرور الحالية", "حالة كلمة المرور",
            "سعة التخزين", "آخر تسجيل دخول", "الإجراءات"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(52)
        layout.addWidget(self.table)

    def _open_create_dialog(self):
        dlg = CreateUserDialog(self)
        dlg.user_created.connect(self.refresh_users)
        dlg.exec_()

    def _open_edit_dialog(self, user_dict: dict):
        dlg = EditUserDialog(user_dict, self)
        dlg.user_updated.connect(self.refresh_users)
        dlg.exec_()

    def refresh_users(self):
        users = db.get_all_users()
        self.table.setRowCount(len(users))

        for row, u in enumerate(users):
            self.table.setRowHeight(row, 52)
            username = u["username"]
            pwd = u["current_password"]
            if username == "1":
                is_active_guest = (len(users) == 1)
                is_def = "⚡ تجريبي مؤقت (نشط)" if is_active_guest else "🚫 معطل تلقائياً (لوجود طلاب)"
            else:
                is_def = "⚠️ مبدئية (0000)" if u["is_default_password"] else "✅ تم التخصيص"
            quota_gb = u['storage_quota_mb'] // 1024
            quota = f"{quota_gb} جيجابايت"
            last_login = u["last_login"][:19].replace("T", " ") if u["last_login"] else "لم يسجل بعد"

            item_user = QTableWidgetItem(f"👤 {username}")
            item_pwd = QTableWidgetItem(f"🔑 {pwd}")
            item_def = QTableWidgetItem(is_def)
            item_quota = QTableWidgetItem(f"💾 {quota}")
            item_last = QTableWidgetItem(last_login)

            for item in (item_user, item_pwd, item_def, item_quota, item_last):
                item.setTextAlignment(Qt.AlignCenter)

            if username == "1":
                if len(users) == 1:
                    item_def.setForeground(QColor("#38BDF8"))
                else:
                    item_def.setForeground(QColor("#94A3B8"))
            elif u["is_default_password"]:
                item_def.setForeground(Qt.yellow)
            else:
                item_def.setForeground(Qt.green)

            self.table.setItem(row, 0, item_user)
            self.table.setItem(row, 1, item_pwd)
            self.table.setItem(row, 2, item_def)
            self.table.setItem(row, 3, item_quota)
            self.table.setItem(row, 4, item_last)

            # Action Edit Button
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(6, 4, 6, 4)
            action_layout.setAlignment(Qt.AlignCenter)

            btn_edit = QPushButton("✏️ تعديل البيانات")
            btn_edit.setCursor(Qt.PointingHandCursor)
            btn_edit.setFixedHeight(34)
            btn_edit.setMinimumWidth(130)
            btn_edit.setStyleSheet("""
                QPushButton {
                    background-color: #1E293B;
                    color: #60A5FA;
                    border: 1px solid #3B82F6;
                    border-radius: 6px;
                    padding: 4px 14px;
                    font-size: 12px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: #2563EB;
                    color: #FFFFFF;
                    border: 1px solid #60A5FA;
                }
                QPushButton:pressed {
                    background-color: #1D4ED8;
                }
            """)
            btn_edit.clicked.connect(lambda _, u_dict=u: self._open_edit_dialog(u_dict))
            action_layout.addWidget(btn_edit)

            self.table.setCellWidget(row, 5, action_widget)
