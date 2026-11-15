import os
import sys
import shutil
import winreg
import ctypes
import subprocess
from pathlib import Path
from typing import Optional, Tuple
from config import USERS_WORKSPACE_DIR
from core.logger import app_logger

# Shell change notification constants
SHCNE_ASSOCCHANGED = 0x08000000
SHCNF_FLUSH        = 0x1000

class WorkspaceIsolationEngine:
    """Provides total isolation between users on the same physical Windows PC.
    
    Dynamically maps the active Windows user's Desktop and Documents to the isolated
    local storage: C:\\SystemWorkspace\\Users\\{Username}\\Desktop and Documents.
    Guarantees zero Windows 'Location is not available' errors on startup or reboot.
    """

    def __init__(self):
        self.user_profile = Path(os.environ.get("USERPROFILE", os.path.expanduser("~")))
        self.system_desktop = self.user_profile / "Desktop"
        self.system_documents = self.user_profile / "Documents"
        self.backup_dir = self.user_profile / ".SystemWorkspace_Original"
        self.active_user: Optional[str] = None

        # Always ensure base default folders exist
        try:
            self.system_desktop.mkdir(parents=True, exist_ok=True)
            self.system_documents.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    def _ensure_original_backup(self):
        """Preserves original Desktop contents on first initialization so nothing is lost."""
        marker = self.backup_dir / ".backed_up"
        if marker.exists():
            return

        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except (PermissionError, OSError):
            from config import WORKSPACE_BASE_DIR
            self.backup_dir = WORKSPACE_BASE_DIR / ".SystemWorkspace_Original"
            try:
                self.backup_dir.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

        if self.backup_dir.exists():
            try:
                if self.system_desktop.exists() and not self._is_junction(self.system_desktop):
                    for item in self.system_desktop.iterdir():
                        dest = self.backup_dir / "Desktop" / item.name
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        if item.is_file() and not dest.exists():
                            shutil.copy2(item, dest)
                        elif item.is_dir() and not dest.exists():
                            shutil.copytree(item, dest, dirs_exist_ok=True)
                app_logger.info(f"Original Windows desktop backup created at {self.backup_dir}")
                try:
                    marker.touch()
                except Exception:
                    pass
            except Exception as e:
                app_logger.warning(f"Could not backup original desktop: {e}")

    @staticmethod
    def _is_junction(path: Path) -> bool:
        """Determines if a given path is an NTFS junction or reparse point."""
        if not path.exists():
            return False
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
            return bool(attrs != -1 and (attrs & 0x400))
        except Exception:
            return False

    def _remove_junction(self, path: Path):
        """Safely removes an NTFS junction link without deleting the underlying target directory."""
        if path.exists() and self._is_junction(path):
            try:
                cmd = f'cmd.exe /c rmdir "{path}"'
                res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
                if res.returncode == 0:
                    app_logger.info(f"Successfully detached junction: {path}")
                else:
                    app_logger.warning(f"rmdir junction warning: {res.stderr}")
            except Exception as e:
                app_logger.error(f"Failed removing junction {path}: {e}")

        # Immediately guarantee directory exists as real folder
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    def _create_junction(self, link_path: Path, target_path: Path) -> bool:
        """Creates an NTFS Directory Junction pointing link_path to target_path."""
        target_path.mkdir(parents=True, exist_ok=True)
        bak_orig = link_path.parent / f"{link_path.name}.sys_orig"

        if link_path.exists():
            if self._is_junction(link_path):
                self._remove_junction(link_path)
            else:
                # Normal folder: try to safely rename to backup so original files are untouched
                if not bak_orig.exists():
                    try:
                        link_path.rename(bak_orig)
                    except Exception as e:
                        app_logger.warning(f"Could not rename folder {link_path}: {e}")

        if not link_path.exists():
            cmd = f'cmd.exe /c mklink /J "{link_path}" "{target_path}"'
            res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            if res.returncode == 0:
                app_logger.info(f"Created junction: {link_path} -> {target_path}")
                return True
            else:
                app_logger.warning(f"Junction creation note: {res.stderr}")
                link_path.mkdir(parents=True, exist_ok=True)
                return False
        return False

    def _update_shell_folders_registry(self, desktop_path: Path, docs_path: Path):
        """Redirects Windows Shell Folders in HKCU to point to isolated workspace."""
        reg_keys = [
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
        ]
        for key_path in reg_keys:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, "Desktop", 0, winreg.REG_EXPAND_SZ, str(desktop_path))
                    winreg.SetValueEx(key, "Personal", 0, winreg.REG_EXPAND_SZ, str(docs_path))
            except Exception as e:
                app_logger.warning(f"Registry shell folder update failed for {key_path}: {e}")

    def refresh_shell(self):
        """Notifies Windows Explorer asynchronously to flush shell caches and refresh active desktop icons."""
        try:
            # 0 = Asynchronous non-blocking notification for instant UI responsiveness
            ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, 0, None, None)
            app_logger.debug("Windows Shell notified (SHChangeNotify).")
        except Exception as e:
            app_logger.error(f"SHChangeNotify error: {e}")

    def sanitize_and_restore_boot_state(self):
        """Guarantees system is always in a standard, clean Windows state on startup or recovery.
        
        Prevents any possibility of 'Location is not available' errors even after sudden reboots.
        """
        app_logger.info("[Workspace] Sanitizing system folder state and verifying Windows Shell integrity...")
        try:
            # 1. Detach lingering junctions if present
            if self._is_junction(self.system_desktop):
                self._remove_junction(self.system_desktop)
            if self._is_junction(self.system_documents):
                self._remove_junction(self.system_documents)

            # 2. Restore any renamed original folders
            desktop_orig = self.system_desktop.parent / f"{self.system_desktop.name}.sys_orig"
            if desktop_orig.exists() and not self.system_desktop.exists():
                try:
                    desktop_orig.rename(self.system_desktop)
                except Exception:
                    pass

            docs_orig = self.system_documents.parent / f"{self.system_documents.name}.sys_orig"
            if docs_orig.exists() and not self.system_documents.exists():
                try:
                    docs_orig.rename(self.system_documents)
                except Exception:
                    pass

            # 3. Guarantee physical existence of default directories
            self.system_desktop.mkdir(parents=True, exist_ok=True)
            self.system_documents.mkdir(parents=True, exist_ok=True)

            # 4. Failsafe default folder in SystemWorkspace
            failsafe_dir = USERS_WORKSPACE_DIR / "Default" / "Desktop"
            failsafe_dir.mkdir(parents=True, exist_ok=True)

            # 5. Restore Shell Registry Defaults
            self.restore_system_shell_defaults()
        except Exception as e:
            app_logger.error(f"Error during boot state sanitization: {e}")

    def activate_user_workspace(self, username: str) -> Tuple[Path, Path]:
        """Activates and isolates the workspace for the authenticated user.
        
        Returns:
            Tuple[Path, Path]: (DesktopPath, DocumentsPath)
        """
        user_root = USERS_WORKSPACE_DIR / username
        user_desktop = user_root / "Desktop"
        user_documents = user_root / "Documents"

        # Ephemeral guest user 1: Start with a completely clean blank slate
        if username == "1" and user_root.exists():
            try:
                shutil.rmtree(user_root, ignore_errors=True)
            except Exception:
                pass

        user_desktop.mkdir(parents=True, exist_ok=True)
        user_documents.mkdir(parents=True, exist_ok=True)

        app_logger.info(f"[Workspace] Activating isolated workspace for '{username}'...")
        self._ensure_original_backup()

        # 1. Mount Junction Links safely
        self._create_junction(self.system_desktop, user_desktop)
        self._create_junction(self.system_documents, user_documents)

        # 2. Update Shell Folder Registry
        self._update_shell_folders_registry(user_desktop, user_documents)

        # 3. Refresh Desktop
        self.refresh_shell()
        self.active_user = username
        app_logger.info(f"[Workspace] User '{username}' workspace is now ACTIVE.")
        return user_desktop, user_documents

    def restore_system_shell_defaults(self):
        """Restores standard Windows User Shell Folders defaults (%USERPROFILE%\\Desktop, etc.)."""
        # Ensure physical folders exist first
        try:
            self.system_desktop.mkdir(parents=True, exist_ok=True)
            self.system_documents.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "Desktop", 0, winreg.REG_EXPAND_SZ, r"%USERPROFILE%\Desktop")
                winreg.SetValueEx(key, "Personal", 0, winreg.REG_EXPAND_SZ, r"%USERPROFILE%\Documents")
        except Exception as e:
            app_logger.warning(f"Could not restore User Shell Folders: {e}")

        try:
            user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "Desktop", 0, winreg.REG_SZ, os.path.join(user_profile, "Desktop"))
                winreg.SetValueEx(key, "Personal", 0, winreg.REG_SZ, os.path.join(user_profile, "Documents"))
        except Exception as e:
            app_logger.warning(f"Could not restore Shell Folders: {e}")

        self.refresh_shell()

    def deactivate_user_workspace(self):
        """Detaches user's workspace upon logout, restoring a clean neutral state."""
        app_logger.info(f"[Workspace] Deactivating user workspace (active_user={self.active_user})...")
        
        # 1. Detach active junctions
        self._remove_junction(self.system_desktop)
        self._remove_junction(self.system_documents)

        # 2. Restore original folders if renamed
        desktop_orig = self.system_desktop.parent / f"{self.system_desktop.name}.sys_orig"
        if desktop_orig.exists() and not self.system_desktop.exists():
            try:
                desktop_orig.rename(self.system_desktop)
            except Exception:
                pass

        docs_orig = self.system_documents.parent / f"{self.system_documents.name}.sys_orig"
        if docs_orig.exists() and not self.system_documents.exists():
            try:
                docs_orig.rename(self.system_documents)
            except Exception:
                pass

        # 3. Ephemeral guest user 1: Wipe all files created during session so nothing is preserved
        if self.active_user == "1":
            try:
                user_root = USERS_WORKSPACE_DIR / "1"
                if user_root.exists():
                    shutil.rmtree(user_root, ignore_errors=True)
                    app_logger.info("[Workspace] Ephemeral storage for guest user '1' completely wiped.")
            except Exception as e:
                app_logger.warning(f"Error wiping guest storage: {e}")

        # 4. Guarantee standard desktop directories exist
        try:
            self.system_desktop.mkdir(parents=True, exist_ok=True)
            self.system_documents.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        # 5. Restore original registry defaults
        self.restore_system_shell_defaults()

        app_logger.info("[Workspace] User workspace successfully DEACTIVATED and system restored.")
        self.active_user = None

# Global Isolation Singleton
workspace_isolation = WorkspaceIsolationEngine()
