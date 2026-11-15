# Ultra-Modern Windows 11 Fluent 2 Design System & Styling (EN / AR)

DARK_THEME_QSS = """
/* Global Window & Typography */
QWidget {
    background-color: #0c0e14;
    color: #F1F5F9;
    font-family: "Segoe UI Variable Display", "Segoe UI", "Cairo", "Inter", sans-serif;
    font-size: 13px;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}

/* Scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #2D3748;
    min-height: 30px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #4A5568;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    height: 0px;
}

/* Push Buttons (Default / Secondary) */
QPushButton {
    background-color: #171b26;
    color: #E2E8F0;
    border: 1px solid #283044;
    border-radius: 8px;
    padding: 8px 18px;
    font-weight: 600;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #222838;
    border-color: #3B82F6;
    color: #FFFFFF;
}
QPushButton:pressed {
    background-color: #12151E;
}
QPushButton:disabled {
    background-color: #10121A;
    color: #475569;
    border-color: #1E2330;
}

/* Primary Vibrant Action Button */
QPushButton#PrimaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2563EB, stop:1 #1D4ED8);
    border: 1px solid #3B82F6;
    color: #FFFFFF;
    font-weight: 700;
    border-radius: 8px;
    padding: 8px 20px;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #3B82F6, stop:1 #2563EB);
    border-color: #60A5FA;
}
QPushButton#PrimaryButton:pressed {
    background-color: #1E40AF;
}

/* Danger / Destructive Button */
QPushButton#DangerButton {
    background-color: rgba(225, 29, 72, 0.15);
    border: 1px solid rgba(244, 63, 94, 0.4);
    color: #FB7185;
    font-weight: 600;
    border-radius: 8px;
}
QPushButton#DangerButton:hover {
    background-color: #E11D48;
    color: #FFFFFF;
    border-color: #F43F5E;
}
QPushButton#DangerButton:pressed {
    background-color: #BE123C;
}

/* Success Button */
QPushButton#SuccessButton {
    background-color: rgba(16, 185, 129, 0.15);
    border: 1px solid rgba(16, 185, 129, 0.4);
    color: #34D399;
    font-weight: 600;
    border-radius: 8px;
}
QPushButton#SuccessButton:hover {
    background-color: #10B981;
    color: #FFFFFF;
}

/* Input Fields (Modern Rounded Floating) */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {
    background-color: #131722;
    border: 1px solid #232B3E;
    border-radius: 8px;
    padding: 10px 14px;
    color: #F8FAFC;
    font-size: 13px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1.5px solid #3B82F6;
    background-color: #161B29;
}
QLineEdit:hover, QComboBox:hover {
    border-color: #333F58;
}

/* Combo Box Dropdown */
QComboBox {
    padding-right: 25px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 25px;
    border-left: none;
}
QComboBox QAbstractItemView {
    background-color: #171b26;
    border: 1px solid #283044;
    border-radius: 8px;
    selection-background-color: #2563EB;
    color: #F1F5F9;
    padding: 4px;
}

/* Typography Hierarchy */
QLabel {
    background: transparent;
    color: #E2E8F0;
}
QLabel#HeaderTitle {
    font-size: 24px;
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: -0.5px;
}
QLabel#Subtitle {
    font-size: 13px;
    color: #94A3B8;
    line-height: 1.4;
}
QLabel#CardTitle {
    font-size: 15px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#PillBadge {
    background-color: rgba(59, 130, 246, 0.15);
    color: #60A5FA;
    border: 1px solid rgba(59, 130, 246, 0.3);
    border-radius: 12px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}

/* Glassmorphism Containers & Cards */
QFrame#Card {
    background-color: #131722;
    border: 1px solid #202738;
    border-radius: 14px;
}
QFrame#Card:hover {
    border-color: #2E3850;
}

QFrame#ElevatedCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #181D2C, stop:1 #131722);
    border: 1px solid #283248;
    border-radius: 16px;
}

/* Radio Buttons */
QRadioButton {
    spacing: 10px;
    color: #F1F5F9;
    font-weight: 600;
    font-size: 14px;
}
QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 9px;
    border: 2px solid #475569;
    background-color: #131722;
}
QRadioButton::indicator:hover {
    border-color: #3B82F6;
}
QRadioButton::indicator:checked {
    border: 5px solid #3B82F6;
    background-color: #FFFFFF;
}

/* Checkbox */
QCheckBox {
    spacing: 8px;
    color: #E2E8F0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1.5px solid #475569;
    background-color: #131722;
}
QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #3B82F6;
}

/* Table Widget */
QTableWidget {
    background-color: #10131B;
    border: 1px solid #1E2536;
    border-radius: 12px;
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
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
QTableWidget::item {
    padding: 10px 12px;
    border-bottom: 1px solid #171C28;
    color: #F1F5F9;
}
QTableWidget::item:selected {
    background-color: rgba(37, 99, 235, 0.25);
    color: #60A5FA;
}
QTableWidget::item:hover {
    background-color: #171C2A;
}

/* Tab Widget (Pill Navigation Style) */
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background-color: #141722;
    color: #94A3B8;
    border: 1px solid #222838;
    padding: 10px 22px;
    margin-right: 6px;
    border-radius: 10px;
    font-weight: 700;
    font-size: 13px;
}
QTabBar::tab:hover {
    background-color: #1C2232;
    color: #E2E8F0;
    border-color: #333F58;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2563EB, stop:1 #1D4ED8);
    color: #FFFFFF;
    border: 1px solid #3B82F6;
}

/* Dialogs */
QDialog {
    background-color: #0c0e14;
    border-radius: 16px;
}
"""

TRANSLATIONS = {
    "en": {
        "app_title": "Unified Workspace & Classroom Management",
        "master_mode": "Master Control Hub",
        "client_mode": "Client Workstation Node",
        "master_desc": "Centralized cockpit monitoring up to 20 workstations with live screen grid, credential alerts, and roaming LAN storage.",
        "client_desc": "Locked-down kiosk station featuring instant desktop isolation, NTFS roaming storage, and live telemetry.",
        "login": "Unlock Workspace",
        "username": "Username",
        "password": "Password",
        "welcome": "Welcome back",
        "enter_credentials": "Authenticate to access your private roaming workspace",
        "change_pwd_title": "Set Personal Password",
        "change_pwd_desc": "Your account was initialized with default password '0000'. Please establish your personal credentials to unlock your workspace.",
        "new_password": "New Password",
        "confirm_password": "Confirm New Password",
        "save_password": "Save Credentials & Launch",
        "pwd_mismatch": "Passwords do not match!",
        "pwd_too_short": "Password must contain at least 4 characters.",
        "live_monitoring": "Live Screen Monitoring",
        "users": "User Workspaces",
        "alerts": "Credential Alerts",
        "logs": "Audit Activity Logs",
        "create_user": "Provision User",
        "remote_control": "Remote View / Control",
        "remote_lock": "Lock Station",
        "remote_logout": "Log Out User",
        "status_online": "Online",
        "status_offline": "Offline",
        "status_active": "Session Active",
        "quota": "Storage Quota",
        "setup_wizard": "System Architecture Setup",
        "save_and_start": "Save & Launch Node"
    },
    "ar": {
        "app_title": "نظام إدارة مساحات العمل والمختبرات الموحد",
        "master_mode": "المركز الرئيسي للتحكم (Master Node)",
        "client_mode": "محطة عمل المستخدم (Client Node)",
        "master_desc": "لوحة تحكم مركزية لمراقبة حتى 20 جهازاً مع شبكة شاشات حية، وتنبيهات فورية لكلمات المرور، ومخزن مركزي.",
        "client_desc": "محطة عمل مؤمّنة ومقفلة مع عزل فوري لمساحة سطح المكتب، ومزامنة متفاضلة للملفات.",
        "login": "تسجيل الدخول وفتح المساحة",
        "username": "اسم المستخدم",
        "password": "كلمة المرور",
        "welcome": "مرحباً بك",
        "enter_credentials": "أدخل بياناتك لفك القفل والوصول لملفاتك الخاصة",
        "change_pwd_title": "تعيين كلمة المرور الشخصية",
        "change_pwd_desc": "تم إنشاء حسابك بكلمة المرور المبدئية '0000'. يجب تعيين كلمة مرور شخصية جديدة لفتح مساحة عملك.",
        "new_password": "كلمة المرور الجديدة",
        "confirm_password": "تأكيد كلمة المرور",
        "save_password": "حفظ واعتماد الحساب",
        "pwd_mismatch": "كلمتا المرور غير متطابقتين!",
        "pwd_too_short": "يجب ألا تقل كلمة المرور عن 4 أحرف.",
        "live_monitoring": "مراقبة الشاشات الحية",
        "users": "حسابات المستخدمين",
        "alerts": "تنبيهات كلمات المرور",
        "logs": "سجلات النشاط الميداني",
        "create_user": "إنشاء مستخدم جديد",
        "remote_control": "تحكم ومراقبة مباشرة",
        "remote_lock": "قفل المحطة",
        "remote_logout": "تسجيل خروج",
        "status_online": "متصل",
        "status_offline": "غير متصل",
        "status_active": "جلسة نشطة",
        "quota": "سعة التخزين",
        "setup_wizard": "إعداد دور المحطة والشبكة",
        "save_and_start": "حفظ وبدء التشغيل"
    }
}

def tr(key: str, lang: str = "en") -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, key)
