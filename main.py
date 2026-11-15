import sys
import os
import ctypes
import argparse
import atexit
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from config import config
from core.logger import app_logger
from core.security import Win32SecurityManager
from workspace.isolation import workspace_isolation
from ui.fluent_styles import DARK_THEME_QSS
from ui.wizard import SetupWizard
from ui.master.dashboard import MasterDashboard
from ui.client.lock_screen import ClientLockScreen
from network.client_service import ClientNetworkService

def main():
    parser = argparse.ArgumentParser(description="Unified LAN Workspace & Classroom Management")
    parser.add_argument("--master", "-m", action="store_true", help="Launch directly in Master Node mode")
    parser.add_argument("--client", "-c", action="store_true", help="Launch directly in Client Workstation mode")
    parser.add_argument("--windowed", "-w", action="store_true", help="Run Client in windowed test mode (does not lock entire screen)")
    parser.add_argument("--host", default=None, help="Master IP address to connect to (default: 127.0.0.1)")
    parser.add_argument("--pc-name", default=None, help="Custom workstation name for test node")
    parser.add_argument("--restore-system", action="store_true", help="Instantly restore all Windows shell folders, taskbar, and security settings to default")
    args, unknown = parser.parse_known_args()

    # Immediate system recovery flag
    if args.restore_system:
        print("[Recovery] Restoring standard Windows shell folders and taskbar...")
        workspace_isolation.sanitize_and_restore_boot_state()
        Win32SecurityManager.set_taskbar_visible(True)
        Win32SecurityManager.set_taskmanager_disabled(False)
        Win32SecurityManager.set_system_keys_blocked(False)
        print("[Recovery] Windows defaults restored successfully.")
        sys.exit(0)

    # Sanitize and guarantee clean Windows shell state on application launch
    workspace_isolation.sanitize_and_restore_boot_state()

    # 1. Windows DPI & OpenGL Attributes
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("UnifiedWorkspaceSystem")
    app.setStyleSheet(DARK_THEME_QSS)
    app.setQuitOnLastWindowClosed(False)

    # Register emergency failsafe cleanup when application exits or closes
    def _emergency_cleanup():
        try:
            workspace_isolation.deactivate_user_workspace()
            Win32SecurityManager.set_taskbar_visible(True)
            Win32SecurityManager.set_taskmanager_disabled(False)
            Win32SecurityManager.set_system_keys_blocked(False)
        except Exception:
            pass

    atexit.register(_emergency_cleanup)
    app.aboutToQuit.connect(_emergency_cleanup)

    # Override role or parameters if command line flags provided
    if args.pc_name:
        config.pc_name = args.pc_name
    if args.host:
        config.master_ip = args.host

    target_role = None
    if args.master:
        target_role = "MASTER"
    elif args.client:
        target_role = "CLIENT"
        if not args.host and not config.master_ip:
            config.master_ip = "127.0.0.1"

    # 2. Check First-Run Configuration Wizard if role not specified and not configured
    if not target_role and not config.is_configured():
        app_logger.info("Application unconfigured. Presenting First-Run Role Selection Wizard...")
        wizard = SetupWizard()
        if wizard.exec_() != SetupWizard.Accepted:
            app_logger.info("Setup wizard cancelled. Exiting.")
            sys.exit(0)
        target_role = config.node_role
    elif not target_role:
        target_role = config.node_role

    # 3. Dispatch based on configured Role
    if target_role == "MASTER":
        # Ensure Windows Firewall rules are active for LAN clients
        try:
            Win32SecurityManager.ensure_firewall_rules()
        except Exception as e:
            app_logger.debug(f"Firewall setup notice: {e}")

        # Always require Admin Credentials to unlock the Master Control Hub (Full Kiosk Protection)
        from ui.master.admin_login import AdminLoginDialog
        login_dlg = AdminLoginDialog(windowed=args.windowed)
        login_dlg.lock_workstation()
        if login_dlg.exec_() != AdminLoginDialog.Accepted:
            app_logger.info("Admin authentication cancelled. Exiting.")
            sys.exit(0)

        app_logger.info("Initializing in MASTER NODE mode...")
        window = MasterDashboard(windowed=args.windowed)
        window.showMaximized()
    elif target_role == "CLIENT":
        app_logger.info(f"Initializing in CLIENT WORKSTATION mode (Target Master: {config.master_ip})...")
        client_service = ClientNetworkService(config.master_ip)
        client_service.start()
        window = ClientLockScreen(client_service, windowed=args.windowed)
        window.show()
    else:
        app_logger.error(f"Unknown configuration role: {target_role}")
        sys.exit(1)

    # 4. Main Event Loop
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
