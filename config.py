import os
import sys
import json
import socket
from pathlib import Path

# Base Paths
APP_NAME = "DataCore"
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"
LOGO_PATH = ASSETS_DIR / "logo.png"
WALLPAPERS_DIR = ASSETS_DIR / "wallpapers"
WALLPAPERS_DIR.mkdir(parents=True, exist_ok=True)

def _resolve_app_data_dir() -> Path:
    # 1. Try ProgramData (Standard for elevated Windows service/app)
    try:
        prog_data = Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData")) / APP_NAME
        prog_data.mkdir(parents=True, exist_ok=True)
        test_file = prog_data / ".write_test"
        test_file.write_text("ok")
        test_file.unlink()
        return prog_data
    except Exception:
        pass

    # 2. Try LocalAppData
    try:
        local_app = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))) / APP_NAME
        local_app.mkdir(parents=True, exist_ok=True)
        test_file = local_app / ".write_test"
        test_file.write_text("ok")
        test_file.unlink()
        return local_app
    except Exception:
        pass

    # 3. Fallback to local workspace / portable directory
    portable = Path(__file__).resolve().parent / ".workspace_data" / "AppData"
    portable.mkdir(parents=True, exist_ok=True)
    return portable

def _resolve_workspace_dir() -> Path:
    # 1. Try C:\SystemWorkspace
    try:
        drive = os.environ.get("SYSTEMDRIVE", "C:")
        if not drive.endswith(("\\", "/")):
            drive += "\\"
        system_ws = Path(drive) / "SystemWorkspace"
        system_ws.mkdir(parents=True, exist_ok=True)
        test_file = system_ws / ".write_test"
        test_file.write_text("ok")
        test_file.unlink()
        return system_ws
    except Exception:
        pass

    # 2. Try UserProfile
    try:
        user_ws = Path(os.path.expanduser("~")) / "SystemWorkspace"
        user_ws.mkdir(parents=True, exist_ok=True)
        test_file = user_ws / ".write_test"
        test_file.write_text("ok")
        test_file.unlink()
        return user_ws
    except Exception:
        pass

    # 3. Fallback to local workspace / portable directory
    portable_ws = Path(__file__).resolve().parent / ".workspace_data" / "SystemWorkspace"
    portable_ws.mkdir(parents=True, exist_ok=True)
    return portable_ws

APP_DATA_DIR = _resolve_app_data_dir()
CONFIG_FILE = APP_DATA_DIR / "config.json"
WORKSPACE_BASE_DIR = _resolve_workspace_dir()
USERS_WORKSPACE_DIR = WORKSPACE_BASE_DIR / "Users"
MASTER_STORAGE_DIR = WORKSPACE_BASE_DIR / "MasterVault"
LOG_DIR = APP_DATA_DIR / "Logs"

# Default Ports
PORT_CONTROL = 48500      # Heartbeats, Auth, Commands, Password alerts
PORT_SYNC = 48501         # Delta File Sync Engine
PORT_STREAM = 48502       # Live Screen Streaming & Remote Input
PORT_DISCOVERY = 48503    # UDP Broadcast Auto-Discovery across LAN
PORT_BROADCAST = 48504    # Real-Time Teacher Screen Broadcast to Students

DEFAULT_QUOTA_MB = 3072   # 3 GB Default per user (between 2GB - 4GB)
BUFFER_SIZE = 64 * 1024   # 64 KB network buffer chunk

class AppConfig:
    """Manages application configuration, node role (Master vs Client), and network discovery."""
    
    def __init__(self):
        self.node_role = None          # "MASTER" or "CLIENT"
        self.master_ip = "127.0.0.1"   # IP of the Master node (for clients)
        self.pc_name = socket.gethostname()
        self.auth_token = None
        self.auto_start = True
        self.fullscreen_kiosk = True
        self.quota_mb = DEFAULT_QUOTA_MB
        self.language = "ar"           # Default to Arabic ("ar" or "en")
        self.theme = "dark"            # "dark" or "light"
        self.admin_username = "admin"
        self.admin_password_hash = None
        self.admin_salt = None
        self._ensure_dirs()
        self.load()

    def _ensure_dirs(self):
        try:
            APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
            WORKSPACE_BASE_DIR.mkdir(parents=True, exist_ok=True)
            USERS_WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
            MASTER_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
            LOG_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            print(f"[Config] Warning creating dirs: {e}")

    def is_configured(self) -> bool:
        return self.node_role in ("MASTER", "CLIENT")

    def is_master(self) -> bool:
        return self.node_role == "MASTER"

    def is_client(self) -> bool:
        return self.node_role == "CLIENT"

    def load(self):
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.node_role = data.get("node_role")
                    self.master_ip = data.get("master_ip", "127.0.0.1")
                    self.pc_name = data.get("pc_name", socket.gethostname())
                    self.auth_token = data.get("auth_token")
                    self.auto_start = data.get("auto_start", True)
                    self.fullscreen_kiosk = data.get("fullscreen_kiosk", True)
                    self.quota_mb = data.get("quota_mb", DEFAULT_QUOTA_MB)
                    self.language = data.get("language", "ar")
                    self.theme = data.get("theme", "dark")
                    self.admin_username = data.get("admin_username", "admin")
                    self.admin_password_hash = data.get("admin_password_hash")
                    self.admin_salt = data.get("admin_salt")
            except Exception as e:
                print(f"[Config] Error loading config: {e}")

    def save(self):
        data = {
            "node_role": self.node_role,
            "master_ip": self.master_ip,
            "pc_name": self.pc_name,
            "auth_token": self.auth_token,
            "auto_start": self.auto_start,
            "fullscreen_kiosk": self.fullscreen_kiosk,
            "quota_mb": self.quota_mb,
            "language": self.language,
            "theme": self.theme,
            "admin_username": self.admin_username,
            "admin_password_hash": self.admin_password_hash,
            "admin_salt": self.admin_salt
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

    def set_admin_credentials(self, username: str, password: str):
        from core.security import CredentialManager
        pwd_hash, salt = CredentialManager.hash_password(password)
        self.admin_username = username.strip() or "admin"
        self.admin_password_hash = pwd_hash
        self.admin_salt = salt
        self.save()

    def has_admin_credentials(self) -> bool:
        return bool(self.admin_password_hash and self.admin_salt)

    def verify_admin_credentials(self, username: str, password: str) -> bool:
        from core.security import CredentialManager
        if not self.has_admin_credentials():
            # Initial factory default is admin / admin if unconfigured
            return username.strip() == (self.admin_username or "admin") and password == "admin"
        if username.strip() != self.admin_username:
            return False
        return CredentialManager.verify_password(password, self.admin_password_hash, self.admin_salt)

    def reset_role(self):
        self.node_role = None
        self.save()

# Global singleton
config = AppConfig()
