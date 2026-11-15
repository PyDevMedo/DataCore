import os
import hashlib
import secrets
import winreg
import ctypes
from ctypes import wintypes
from typing import Optional
from core.logger import app_logger

# Windows API Constants
SW_HIDE = 0
SW_SHOW = 5

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_ulong),
    ]

_hook_handle = None
_hook_proc_ref = None

user32 = ctypes.windll.user32
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_longlong
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK

def _low_level_keyboard_proc(nCode, wParam, lParam):
    if nCode >= 0:
        try:
            kb = KBDLLHOOKSTRUCT.from_address(lParam)
            is_alt = (kb.flags & 0x20) != 0  # LLKHF_ALTDOWN
            # Block Windows Keys (0x5B, 0x5C)
            if kb.vkCode in (0x5B, 0x5C):
                return 1
            # Block Alt+Tab (0x09), Alt+Esc (0x1B), Alt+F4 (0x73), Alt+Space (0x20)
            if is_alt and kb.vkCode in (0x09, 0x1B, 0x73, 0x20):
                return 1
            # Block Ctrl+Esc (0x1B with VK_CONTROL 0x11 down) or Ctrl+Shift+Esc
            if kb.vkCode == 0x1B and (ctypes.windll.user32.GetAsyncKeyState(0x11) & 0x8000):
                return 1
            # Block F1 (0x70 - Help popups)
            if kb.vkCode == 0x70:
                return 1
        except Exception:
            pass
    return user32.CallNextHookEx(_hook_handle, nCode, wParam, lParam)

class Win32SecurityManager:
    """Provides low-level Windows Desktop lockdown, taskbar suppression, and auto-start management."""

    @staticmethod
    def ensure_firewall_rules():
        """Ensures Windows Firewall permits DataCore LAN ports (TCP 48500, 48501, 48502 and UDP 48503)."""
        import subprocess
        rules = [
            ("DataCore Control", "TCP", "48500"),
            ("DataCore Sync", "TCP", "48501"),
            ("DataCore Stream", "TCP", "48502"),
            ("DataCore Discovery", "UDP", "48503"),
            ("DataCore Broadcast", "TCP", "48504")
        ]
        for name, proto, port in rules:
            try:
                cmd = f'netsh advfirewall firewall add rule name="{name}" dir=in action=allow protocol={proto} localport={port}'
                subprocess.run(cmd, shell=True, capture_output=True, timeout=3)
            except Exception as e:
                app_logger.debug(f"Firewall rule error for {name}: {e}")

    @staticmethod
    def set_system_keys_blocked(block: bool):
        """Installs or removes a WH_KEYBOARD_LL hook to intercept Windows/Alt+Tab/Alt+F4 keys."""
        global _hook_handle, _hook_proc_ref
        try:
            if block:
                if _hook_handle is None:
                    _hook_proc_ref = HOOKPROC(_low_level_keyboard_proc)
                    _hook_handle = user32.SetWindowsHookExW(13, _hook_proc_ref, None, 0)
                    app_logger.debug(f"Kiosk keyboard hook installed: {_hook_handle}")
            else:
                if _hook_handle is not None:
                    user32.UnhookWindowsHookEx(_hook_handle)
                    _hook_handle = None
                    _hook_proc_ref = None
                    app_logger.debug("Kiosk keyboard hook uninstalled.")
        except Exception as e:
            app_logger.warning(f"Error managing keyboard hook: {e}")

    @staticmethod
    def set_taskbar_visible(visible: bool):
        """Shows or hides the Windows Taskbar and Start button."""
        try:
            user32 = ctypes.windll.user32
            # Main taskbar
            hwnd_tray = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd_tray:
                user32.ShowWindow(hwnd_tray, SW_SHOW if visible else SW_HIDE)

            # Secondary monitor taskbars
            hwnd_secondary = user32.FindWindowW("Shell_SecondaryTrayWnd", None)
            if hwnd_secondary:
                user32.ShowWindow(hwnd_secondary, SW_SHOW if visible else SW_HIDE)
                
            app_logger.debug(f"Taskbar visibility set to: {visible}")
        except Exception as e:
            app_logger.error(f"Error toggling taskbar visibility: {e}")

    @staticmethod
    def set_taskmanager_disabled(disabled: bool):
        """Enables or disables Windows Task Manager, Lock Workstation, and Change Password via registry policy."""
        try:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Policies\System"
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if disabled:
                    winreg.SetValueEx(key, "DisableTaskMgr", 0, winreg.REG_DWORD, 1)
                    winreg.SetValueEx(key, "DisableLockWorkstation", 0, winreg.REG_DWORD, 1)
                    winreg.SetValueEx(key, "DisableChangePassword", 0, winreg.REG_DWORD, 1)
                else:
                    for val in ("DisableTaskMgr", "DisableLockWorkstation", "DisableChangePassword"):
                        try:
                            winreg.DeleteValue(key, val)
                        except FileNotFoundError:
                            pass
            app_logger.debug(f"Task Manager & System policies set to disabled={disabled}")
        except Exception as e:
            app_logger.error(f"Error setting Task Manager policy: {e}")

    @staticmethod
    def set_autostart(app_name: str, exe_path: str, enable: bool = True) -> bool:
        """Registers the application to launch automatically at Windows boot."""
        try:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enable:
                    winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, f'"{exe_path}"')
                    app_logger.info(f"Registered {app_name} for auto-start: {exe_path}")
                else:
                    try:
                        winreg.DeleteValue(key, app_name)
                        app_logger.info(f"Unregistered {app_name} from auto-start.")
                    except FileNotFoundError:
                        pass
            return True
        except Exception as e:
            app_logger.error(f"Failed to update auto-start registry: {e}")
            return False

    @staticmethod
    def block_input(block: bool):
        """Temporarily blocks or unblocks mouse/keyboard input."""
        try:
            ctypes.windll.user32.BlockInput(block)
        except Exception as e:
            app_logger.warning(f"BlockInput failed: {e}")


class CredentialManager:
    """Handles secure password hashing, verification, and session token generation."""

    @staticmethod
    def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
        """Returns (hex_hash, salt). Uses PBKDF2-HMAC-SHA256 with 100,000 iterations."""
        if not salt:
            salt = secrets.token_hex(16)
        pwd_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            100000
        ).hex()
        return pwd_hash, salt

    @staticmethod
    def verify_password(password: str, stored_hash: str, salt: str) -> bool:
        calculated_hash, _ = CredentialManager.hash_password(password, salt)
        return secrets.compare_digest(calculated_hash, stored_hash)

    @staticmethod
    def generate_token(length: int = 32) -> str:
        return secrets.token_urlsafe(length)
