import os
import sys
import random
from pathlib import Path
from datetime import datetime
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QApplication, QProgressBar
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPixmap, QPainter, QRadialGradient
from config import config, WALLPAPERS_DIR, LOGO_PATH
from core.security import Win32SecurityManager
from ui.master.dashboard import make_circular_pixmap
from ui.client.change_password import ForcedChangePasswordDialog
from ui.client.session_hub import WorkspaceDockWidget, WelcomeToastWidget, AnnouncementBannerWidget, TeacherBroadcastViewer
from ui.widgets.password_edit import PasswordEdit
from ui.widgets.mond_clock import MondClockWidget
from network.client_service import ClientNetworkService
from workspace.quota import QuotaManager
from core.logger import app_logger

class ClientLockScreen(QWidget):
    """Calm, translucent minimalist lock screen rotating wallpapers every 1 minute with a live clock."""

    def __init__(self, client_service: ClientNetworkService, windowed: bool = False):
        super().__init__()
        self.service = client_service
        self.windowed = windowed
        self.dock: WorkspaceDockWidget = None
        self.toast: WelcomeToastWidget = None
        
        # Wallpaper animation & rotation state
        self.current_wallpaper: QPixmap = None
        self.target_wallpaper: QPixmap = None
        self.current_wallpaper_path: Path = None
        self.fade_progress: float = 1.0  # 1.0 means fully on current

        # Register remote triggers
        self.service.on_remote_lock_cb = self._on_remote_lock
        self.service.on_remote_logout_cb = self._on_remote_logout
        self.service.on_announcement_cb = self._on_announcement
        self.service.on_teacher_broadcast_cb = self._on_teacher_broadcast

        # Initial wallpaper
        self._pick_initial_wallpaper()
        self._init_ui()
        self.lock_workstation()

        # Wallpaper Rotation Timer: changes every 60 seconds (1 minute)
        self.rotation_timer = QTimer(self)
        self.rotation_timer.timeout.connect(self._rotate_wallpaper)
        self.rotation_timer.start(60000)

        # Cross-fade Transition Timer (smooth 15-step fade)
        self.fade_timer = QTimer(self)
        self.fade_timer.timeout.connect(self._on_fade_step)

    def _get_available_wallpapers(self) -> list:
        wallpapers = []
        if WALLPAPERS_DIR.exists():
            for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
                wallpapers.extend([
                    f for f in WALLPAPERS_DIR.glob(ext)
                    if not f.name.startswith("preview_")
                ])
        return wallpapers

    def _pick_initial_wallpaper(self):
        wallpapers = self._get_available_wallpapers()
        if wallpapers:
            chosen = random.choice(wallpapers)
            self.current_wallpaper_path = chosen
            self.current_wallpaper = QPixmap(str(chosen))
        else:
            self.current_wallpaper = None

    def _rotate_wallpaper(self):
        """Picks the next random wallpaper from assets/wallpapers and triggers smooth cross-fade."""
        wallpapers = self._get_available_wallpapers()
        if not wallpapers:
            return

        # Pick a different wallpaper if more than 1 exists
        candidates = [w for w in wallpapers if w != self.current_wallpaper_path]
        chosen = random.choice(candidates) if candidates else wallpapers[0]

        new_pix = QPixmap(str(chosen))
        if new_pix.isNull():
            return

        self.target_wallpaper = new_pix
        self.current_wallpaper_path = chosen
        self.fade_progress = 0.0
        self.fade_timer.start(30)  # 30ms * 15 steps ≈ 0.45s smooth fade
        app_logger.info(f"Rotating wallpaper to: {chosen.name}")

    def _on_fade_step(self):
        self.fade_progress += 0.067
        if self.fade_progress >= 1.0:
            self.fade_progress = 1.0
            self.current_wallpaper = self.target_wallpaper
            self.target_wallpaper = None
            self.fade_timer.stop()
        self.update()

    def paintEvent(self, event):
        """Draws wallpapers with smooth cross-fade and an ultra-light, gentle backdrop overlay."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        rect = self.rect()

        if self.current_wallpaper and not self.current_wallpaper.isNull():
            scaled_curr = self.current_wallpaper.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            x_curr = (self.width() - scaled_curr.width()) // 2
            y_curr = (self.height() - scaled_curr.height()) // 2

            if self.target_wallpaper and not self.target_wallpaper.isNull() and self.fade_progress < 1.0:
                # 1. Draw old wallpaper with decreasing opacity
                painter.setOpacity(1.0 - self.fade_progress)
                painter.drawPixmap(x_curr, y_curr, scaled_curr)

                # 2. Draw new wallpaper with increasing opacity
                scaled_next = self.target_wallpaper.scaled(
                    self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                )
                x_next = (self.width() - scaled_next.width()) // 2
                y_next = (self.height() - scaled_next.height()) // 2
                painter.setOpacity(self.fade_progress)
                painter.drawPixmap(x_next, y_next, scaled_next)
                painter.setOpacity(1.0)
            else:
                painter.drawPixmap(x_curr, y_curr, scaled_curr)

            # Very gentle, light translucent dark veil for crisp readability without hiding wallpaper beauty
            painter.fillRect(rect, QColor(0, 0, 0, 55))
        else:
            grad = QRadialGradient(rect.center(), max(self.width(), self.height()) / 1.5)
            grad.setColorAt(0.0, QColor("#161B26"))
            grad.setColorAt(1.0, QColor("#080B10"))
            painter.fillRect(rect, grad)

    def _init_ui(self):
        if not self.windowed:
            self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowTitle(f"DataCore - {config.pc_name} [وضع التجربة]")
            self.resize(1100, 720)

        self.setAttribute(Qt.WA_DeleteOnClose, False)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addStretch(2)

        # 1. Top-Center Authentic Mond Rainmeter Clock Widget (Anurati & Quicksand fonts)
        clock_container = QHBoxLayout()
        clock_container.setAlignment(Qt.AlignCenter)
        self.mond_clock = MondClockWidget()
        clock_container.addWidget(self.mond_clock)
        root_layout.addLayout(clock_container)
        root_layout.addSpacing(24)

        # 2. Quiet, Translucent Frosted Glass Login Box (Calm & Minimalist)
        center_h = QHBoxLayout()
        center_h.setAlignment(Qt.AlignCenter)

        login_frame = QFrame()
        login_frame.setObjectName("TransparentLoginFrame")
        login_frame.setFixedWidth(380)
        login_frame.setStyleSheet("""
            QFrame#TransparentLoginFrame {
                background-color: rgba(10, 14, 24, 0.42);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 22px;
            }
        """)
        f_layout = QVBoxLayout(login_frame)
        f_layout.setContentsMargins(26, 26, 26, 26)
        f_layout.setSpacing(12)

        # Student Lock Screen Brand Header
        brand_h = QHBoxLayout()
        brand_h.setAlignment(Qt.AlignCenter)
        brand_h.setSpacing(10)

        lbl_logo = QLabel()
        logo_pix = make_circular_pixmap(LOGO_PATH, size=38)
        if not logo_pix.isNull():
            lbl_logo.setPixmap(logo_pix)
        else:
            lbl_logo.setText("⚡")
            lbl_logo.setStyleSheet("font-size: 18px; color: #F97316;")
        brand_h.addWidget(lbl_logo)

        lbl_brand = QLabel('<div style="text-align: right;"><span style="color: #FFFFFF; font-weight: 900; font-size: 14px;">Data</span><span style="color: #F97316; font-weight: 900; font-size: 14px;">Core</span> <span style="background-color: rgba(255, 255, 255, 0.12); color: #E2E8F0; border-radius: 4px; padding: 1px 5px; font-size: 9px; font-weight: 800;">STUDENT</span><br><span style="color: #94A3B8; font-size: 10px; font-weight: 700;">تسجيل دخول محطة العمل</span></div>')
        brand_h.addWidget(lbl_brand)
        f_layout.addLayout(brand_h)
        f_layout.addSpacing(4)

        # Username Field
        self.txt_username = QLineEdit()
        self.txt_username.setPlaceholderText("اسم المستخدم")
        self.txt_username.setAlignment(Qt.AlignCenter)
        self.txt_username.setFixedHeight(44)
        self.txt_username.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 14px;
                padding: 0 16px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid rgba(255, 255, 255, 0.65);
                background-color: rgba(255, 255, 255, 0.16);
            }
        """)
        self.txt_username.returnPressed.connect(self._on_username_enter)
        f_layout.addWidget(self.txt_username)

        # Password Field
        self.txt_password = PasswordEdit("كلمة المرور")
        self.txt_password.setAlignment(Qt.AlignCenter)
        self.txt_password.setFixedHeight(44)
        self.txt_password.setStyleSheet("""
            QLineEdit {
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 14px;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 600;
            }
            QLineEdit:focus {
                border: 1.5px solid rgba(255, 255, 255, 0.65);
                background-color: rgba(255, 255, 255, 0.16);
            }
        """)
        self.txt_password.returnPressed.connect(self._handle_login)
        f_layout.addWidget(self.txt_password)

        # Status / Error Label
        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setStyleSheet("color: #F87171; font-size: 12px; font-weight: 700; background: transparent;")
        self.lbl_status.hide()
        f_layout.addWidget(self.lbl_status)

        # Subtle Progress Bar
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(2)
        self.progress.setStyleSheet("QProgressBar::chunk { background-color: rgba(255, 255, 255, 0.7); }")
        self.progress.hide()
        f_layout.addWidget(self.progress)

        # Calm Sign-in Button
        self.btn_login = QPushButton("تسجيل الدخول  ➜")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setFixedHeight(44)
        self.btn_login.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.15);
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.25);
                border-radius: 14px;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.28);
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
        self.btn_login.clicked.connect(self._handle_login)
        f_layout.addWidget(self.btn_login)

        center_h.addWidget(login_frame)
        root_layout.addLayout(center_h)

        root_layout.addStretch(3)

        # Real-time Clock Timer (1 sec)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000)
        self._update_clock()

        # Watchdog guard for full kiosk enforcement
        self.guard_timer = QTimer(self)
        self.guard_timer.timeout.connect(self._guard_kiosk_focus)
        self.guard_timer.start(1000)

    def _update_clock(self):
        """Updates the authentic Mond Rainmeter clock widget in real-time."""
        if hasattr(self, 'mond_clock') and self.mond_clock:
            self.mond_clock.update_clock()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.activateWindow()
        if not self.txt_username.text().strip():
            self.txt_username.setFocus()
        elif not self.txt_password.text().strip():
            self.txt_password.setFocus()

    def _guard_kiosk_focus(self):
        """Ensures the lock screen cannot lose focus or get hidden in locked kiosk mode."""
        if not self.windowed and self.isVisible():
            if not self.isActiveWindow():
                self.raise_()
                self.activateWindow()
            if not self.txt_username.hasFocus() and not self.txt_password.hasFocus():
                if not self.txt_username.text().strip():
                    self.txt_username.setFocus()
                elif not self.txt_password.text().strip():
                    self.txt_password.setFocus()

    def lock_workstation(self):
        """Locks the workstation completely, suppressing system keys and taskbar."""
        if not self.windowed:
            Win32SecurityManager.set_taskbar_visible(False)
            Win32SecurityManager.set_taskmanager_disabled(True)
            Win32SecurityManager.set_system_keys_blocked(True)
            geo = QApplication.primaryScreen().geometry()
            self.setGeometry(geo)
            self.showFullScreen()
        else:
            self.show()

        self.raise_()
        self.activateWindow()

        if self.dock:
            self.dock.hide()
            self.dock = None

        if self.toast:
            self.toast.hide()
            self.toast = None

        self.txt_username.clear()
        self.txt_password.clear()
        self.lbl_status.hide()
        self.progress.hide()
        self.btn_login.setEnabled(True)
        self.service.status = "LOCKED"
        QTimer.singleShot(150, self._ensure_initial_focus)
        app_logger.info("Workstation locked.")

    def _ensure_initial_focus(self):
        self.raise_()
        self.activateWindow()
        self.txt_username.setFocus()

    def unlock_workstation(self, username: str, quota_mb: int = 4096):
        """Unlocks desktop, restores taskbar, and shows the floating Dynamic Island Dock & Welcome toast."""
        if not self.windowed:
            Win32SecurityManager.set_system_keys_blocked(False)
            Win32SecurityManager.set_taskbar_visible(True)
            Win32SecurityManager.set_taskmanager_disabled(False)
        self.hide()

        # 1. Floating Dynamic Island / Top Dock
        self.dock = WorkspaceDockWidget(username, client_service=self.service)
        self.dock.logout_requested.connect(self._handle_logout)
        self.dock.show()
        self.dock.reposition()

        # 2. Welcome Toast Notification in corner
        self.toast = WelcomeToastWidget(username)
        self.toast.show()

        app_logger.info(f"Workstation unlocked for user: {username}")

    def _on_username_enter(self):
        u = self.txt_username.text().strip()
        p = self.txt_password.text().strip()
        if not u:
            self.txt_username.setFocus()
            return
        if not p:
            self.txt_password.setFocus()
            self.txt_password.selectAll()
        else:
            self._handle_login()

    def _handle_login(self):
        username = self.txt_username.text().strip()
        password = self.txt_password.text().strip()

        if not username:
            self.lbl_status.setText("⚠️ يرجى إدخال اسم المستخدم.")
            self.lbl_status.show()
            self.txt_username.setFocus()
            return

        if not password:
            self.lbl_status.setText("⚠️ يرجى إدخال كلمة المرور.")
            self.lbl_status.show()
            self.txt_password.setFocus()
            return

        self.lbl_status.hide()
        self.btn_login.setEnabled(False)
        self.progress.show()

        res = self.service.authenticate(username, password)
        if not res.get("success"):
            # Special Rule: If user is '1', allow login when unlinked/offline from Admin
            if username == "1" and password in ("1", "0000"):
                err_text = res.get("error", "").lower()
                if "تعذر الاتصال" in err_text or "connection" in err_text or "no master" in err_text:
                    app_logger.info("Workstation not linked to Admin: Allowing local ephemeral session for user '1'.")
                    self.service.current_user = "1"
                    self.service.status = "ACTIVE"
                    if not self.windowed:
                        from workspace.isolation import workspace_isolation
                        workspace_isolation.activate_user_workspace("1")
                    self.unlock_workstation("1", 1024)
                    return

            self.progress.hide()
            self.btn_login.setEnabled(True)
            err = res.get("error", "بيانات الدخول غير صحيحة.")
            self.lbl_status.setText(f"❌ {err}")
            self.lbl_status.show()
            return

        if res.get("is_default_password") and username != "1":
            app_logger.info(f"First-time login detected for '{username}'. Launching forced password change dialog...")
            pwd_dialog = ForcedChangePasswordDialog(username, self.service, self)
            if pwd_dialog.exec_() != ForcedChangePasswordDialog.Accepted:
                self.progress.hide()
                self.btn_login.setEnabled(True)
                return

        self.service.perform_login(username, windowed=self.windowed)
        self.unlock_workstation(username, res.get("storage_quota_mb", 4096))

    def _on_announcement(self, message: str, sender: str):
        def show():
            self.announcement_banner = AnnouncementBannerWidget(message, sender)
            self.announcement_banner.show()
        QTimer.singleShot(0, show)

    def _on_teacher_broadcast(self, active: bool, host: str, port: int = 48504):
        def handle():
            if active:
                if not hasattr(self, 'teacher_viewer') or not self.teacher_viewer:
                    self.teacher_viewer = TeacherBroadcastViewer(host, port)
                self.teacher_viewer.showFullScreen()
            else:
                if hasattr(self, 'teacher_viewer') and self.teacher_viewer:
                    self.teacher_viewer.close()
                    self.teacher_viewer = None
        QTimer.singleShot(0, handle)

    def _handle_logout(self):
        self.service.perform_logout()
        self.lock_workstation()

    def _on_remote_lock(self):
        QTimer.singleShot(0, self.lock_workstation)

    def _on_remote_logout(self):
        QTimer.singleShot(0, self._handle_logout)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            event.ignore()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        if not self.windowed:
            event.ignore()
        else:
            event.accept()

    def changeEvent(self, event):
        if not self.windowed and self.isMinimized():
            self.setWindowState(Qt.WindowFullScreen)
        super().changeEvent(event)
