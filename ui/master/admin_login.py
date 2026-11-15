import sys
import random
import subprocess
from pathlib import Path
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFrame, QApplication
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QColor, QPixmap, QPainter, QRadialGradient
from config import config, WALLPAPERS_DIR, LOGO_PATH
from core.security import Win32SecurityManager
from core.logger import app_logger
from ui.widgets.password_edit import PasswordEdit
from ui.widgets.mond_clock import MondClockWidget


class AdminLoginDialog(QDialog):
    """
    Sleek, impenetrable executive lock screen for the Master Node,
    sharing the exact security hardening and visual identity as the Student workstation
    (full-screen kiosk, system keys blocked, taskbar hidden, Task Manager disabled,
    Mond Clock, rotating wallpapers, frosted glass card).
    """

    def __init__(self, windowed: bool = False, parent=None):
        super().__init__(parent)
        self.windowed = windowed
        self.setObjectName("AdminLoginDialog")
        self.setWindowTitle("DataCore - مركز التحكم الرئيسي [شاشة قفل الإدارة]")

        if config.language == "ar":
            self.setLayoutDirection(Qt.RightToLeft)
        else:
            self.setLayoutDirection(Qt.LeftToRight)

        # Wallpaper rotation & animation state
        self.current_wallpaper: QPixmap = None
        self.target_wallpaper: QPixmap = None
        self.current_wallpaper_path: Path = None
        self.fade_progress: float = 1.0

        self._pick_initial_wallpaper()
        self._init_ui()

        # Wallpaper Rotation Timer: changes every 60 seconds
        self.rotation_timer = QTimer(self)
        self.rotation_timer.timeout.connect(self._rotate_wallpaper)
        self.rotation_timer.start(60000)

        # Cross-fade Transition Timer (30ms * 15 steps ≈ 0.45s)
        self.fade_timer = QTimer(self)
        self.fade_timer.timeout.connect(self._on_fade_step)

        # Real-time Clock Timer (1 second)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000)

        # Watchdog guard for full kiosk enforcement
        self.guard_timer = QTimer(self)
        self.guard_timer.timeout.connect(self._guard_kiosk_focus)
        self.guard_timer.start(1000)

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
        wallpapers = self._get_available_wallpapers()
        if not wallpapers:
            return
        candidates = [w for w in wallpapers if w != self.current_wallpaper_path]
        chosen = random.choice(candidates) if candidates else wallpapers[0]
        new_pix = QPixmap(str(chosen))
        if new_pix.isNull():
            return
        self.target_wallpaper = new_pix
        self.current_wallpaper_path = chosen
        self.fade_progress = 0.0
        self.fade_timer.start(30)

    def _on_fade_step(self):
        self.fade_progress += 0.067
        if self.fade_progress >= 1.0:
            self.fade_progress = 1.0
            self.current_wallpaper = self.target_wallpaper
            self.target_wallpaper = None
            self.fade_timer.stop()
        self.update()

    def paintEvent(self, event):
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
                painter.setOpacity(1.0 - self.fade_progress)
                painter.drawPixmap(x_curr, y_curr, scaled_curr)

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

            # Gentle translucent dark veil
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
            self.resize(1100, 720)

        self.setAttribute(Qt.WA_DeleteOnClose, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addStretch(2)

        # 1. Top-Center Authentic Mond Rainmeter Clock
        clock_container = QHBoxLayout()
        clock_container.setAlignment(Qt.AlignCenter)
        self.mond_clock = MondClockWidget()
        clock_container.addWidget(self.mond_clock)
        root.addLayout(clock_container)
        root.addSpacing(20)

        # 2. Quiet, Translucent Frosted Glass Login Box (Matching student login)
        center_h = QHBoxLayout()
        center_h.setAlignment(Qt.AlignCenter)

        login_frame = QFrame()
        login_frame.setObjectName("TransparentLoginFrame")
        login_frame.setFixedWidth(400)
        login_frame.setStyleSheet("""
            QFrame#TransparentLoginFrame {
                background-color: rgba(10, 14, 24, 0.46);
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-top: 2px solid rgba(249, 115, 22, 0.85);
                border-radius: 22px;
            }
        """)
        f_layout = QVBoxLayout(login_frame)
        f_layout.setContentsMargins(28, 24, 28, 26)
        f_layout.setSpacing(12)

        # Master Badge / Title with Circular Logo
        head_h = QHBoxLayout()
        head_h.setAlignment(Qt.AlignCenter)
        head_h.setSpacing(10)

        lbl_logo = QLabel()
        from ui.master.dashboard import make_circular_pixmap
        logo_pix = make_circular_pixmap(LOGO_PATH, size=40)
        if not logo_pix.isNull():
            lbl_logo.setPixmap(logo_pix)
        else:
            lbl_logo.setText("⚡")
            lbl_logo.setStyleSheet("font-size: 20px; color: #F97316;")
        head_h.addWidget(lbl_logo)

        lbl_title = QLabel('<div style="text-align: right;"><span style="color: #FFFFFF; font-weight: 900; font-size: 15px;">Data</span><span style="color: #F97316; font-weight: 900; font-size: 15px;">Core</span> <span style="background-color: rgba(249, 115, 22, 0.25); color: #F97316; border-radius: 4px; padding: 1px 5px; font-size: 9px; font-weight: 900;">ENTERPRISE</span><br><span style="color: #94A3B8; font-size: 11px; font-weight: 700;">مركز التحكم الرئيسي • إدارة المعمل</span></div>')
        head_h.addWidget(lbl_title)
        f_layout.addLayout(head_h)
        f_layout.addSpacing(6)

        # Username Field
        self.txt_username = QLineEdit(config.admin_username or "admin")
        self.txt_username.setPlaceholderText("اسم مدير النظام")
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
                border: 1.5px solid rgba(249, 115, 22, 0.8);
                background-color: rgba(255, 255, 255, 0.16);
            }
        """)
        self.txt_username.returnPressed.connect(self._on_username_enter)
        f_layout.addWidget(self.txt_username)

        # Password Field
        self.txt_password = PasswordEdit("كلمة مرور المدير")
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
                border: 1.5px solid rgba(249, 115, 22, 0.8);
                background-color: rgba(255, 255, 255, 0.16);
            }
        """)
        self.txt_password.returnPressed.connect(self._handle_login)
        f_layout.addWidget(self.txt_password)

        # Status / Error Label
        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setStyleSheet("color: #F87171; font-size: 11px; font-weight: 700; background: transparent; padding: 2px;")
        self.lbl_status.hide()
        f_layout.addWidget(self.lbl_status)

        # Login Button
        self.btn_login = QPushButton("تسجيل الدخول  ➜")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setFixedHeight(44)
        self.btn_login.setStyleSheet("""
            QPushButton {
                background-color: rgba(249, 115, 22, 0.85);
                color: #FFFFFF;
                border: 1px solid rgba(249, 115, 22, 0.95);
                border-radius: 14px;
                font-size: 14px;
                font-weight: 800;
            }
            QPushButton:hover {
                background-color: #EA580C;
                border: 1px solid #F97316;
            }
            QPushButton:pressed {
                background-color: #C2410C;
            }
        """)
        self.btn_login.clicked.connect(self._handle_login)
        f_layout.addWidget(self.btn_login)

        center_h.addWidget(login_frame)
        root.addLayout(center_h)

        root.addStretch(3)

        # Bottom Bar: Power options and Status badge
        bottom_h = QHBoxLayout()
        bottom_h.setContentsMargins(30, 0, 30, 20)

        # Power Options (Shutdown / Restart)
        btn_power_box = QHBoxLayout()
        btn_power_box.setSpacing(8)

        btn_restart = QPushButton("🔄 إعادة التشغيل")
        btn_restart.setCursor(Qt.PointingHandCursor)
        btn_restart.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.08);
                color: #CBD5E1;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 10px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.16);
                color: #FFFFFF;
            }
        """)
        btn_restart.clicked.connect(self._action_restart)
        btn_power_box.addWidget(btn_restart)

        btn_shutdown = QPushButton("⏻ إيقاف التشغيل")
        btn_shutdown.setCursor(Qt.PointingHandCursor)
        btn_shutdown.setStyleSheet("""
            QPushButton {
                background-color: rgba(220, 38, 38, 0.15);
                color: #F87171;
                border: 1px solid rgba(220, 38, 38, 0.35);
                border-radius: 10px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(220, 38, 38, 0.35);
                color: #FFFFFF;
            }
        """)
        btn_shutdown.clicked.connect(self._action_shutdown)
        btn_power_box.addWidget(btn_shutdown)

        bottom_h.addLayout(btn_power_box)
        bottom_h.addStretch()

        lbl_badge = QLabel("DataCore v2.0 • وضع مركز التحكم Master")
        lbl_badge.setStyleSheet("color: rgba(255, 255, 255, 0.4); font-size: 11px; font-weight: 600;")
        bottom_h.addWidget(lbl_badge)

        root.addLayout(bottom_h)

        # Smart initial focus
        if self.txt_username.text().strip():
            QTimer.singleShot(150, self.txt_password.setFocus)
        else:
            QTimer.singleShot(150, self.txt_username.setFocus)

    def _guard_kiosk_focus(self):
        """Ensures the admin lock screen cannot lose focus or get minimized in kiosk mode."""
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
        """Locks the Master PC completely: hides taskbar, blocks system keys, disables TaskMgr."""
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
        self.txt_password.clear()
        self.lbl_status.hide()
        QTimer.singleShot(150, self._ensure_focus)
        app_logger.info("[Master] Master Control Hub locked.")

    def _ensure_focus(self):
        self.raise_()
        self.activateWindow()
        if self.txt_username.text().strip():
            self.txt_password.setFocus()
        else:
            self.txt_username.setFocus()

    def unlock_workstation(self):
        """Restores Windows taskbar, system keys, and policies upon successful authentication."""
        if not self.windowed:
            Win32SecurityManager.set_system_keys_blocked(False)
            Win32SecurityManager.set_taskbar_visible(True)
            Win32SecurityManager.set_taskmanager_disabled(False)
        self.hide()
        app_logger.info("[Master] Master Control Hub unlocked by administrator.")

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.activateWindow()
        if not self.txt_username.text().strip():
            self.txt_username.setFocus()
        elif not self.txt_password.text().strip():
            self.txt_password.setFocus()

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

    def _action_restart(self):
        subprocess.Popen(["shutdown", "/r", "/t", "0"])

    def _action_shutdown(self):
        subprocess.Popen(["shutdown", "/s", "/t", "0"])

    def _update_clock(self):
        if hasattr(self, 'mond_clock') and self.mond_clock:
            self.mond_clock.update_clock()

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
        u = self.txt_username.text().strip()
        p = self.txt_password.text().strip()

        if not u:
            self.lbl_status.setText("⚠️ يرجى إدخال اسم المستخدم.")
            self.lbl_status.show()
            self.txt_username.setFocus()
            return

        if not p:
            self.lbl_status.setText("⚠️ يرجى إدخال كلمة المرور.")
            self.lbl_status.show()
            self.txt_password.setFocus()
            return

        if config.verify_admin_credentials(u, p):
            self.unlock_workstation()
            self.accept()
        else:
            self.lbl_status.setText("❌ اسم المستخدم أو كلمة المرور غير صحيحة.")
            self.lbl_status.show()
            self.txt_password.selectAll()
            self.txt_password.setFocus()
