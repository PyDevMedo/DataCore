import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from config import APP_DATA_DIR, DEFAULT_QUOTA_MB
from core.logger import app_logger
from core.security import CredentialManager

DB_PATH = APP_DATA_DIR / "master_storage.db"

class DatabaseManager:
    """Thread-safe SQLite Database Manager for Master Node."""
    
    _local = threading.local()

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def get_connection(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            try:
                self._local.conn = sqlite3.connect(
                    str(self.db_path),
                    timeout=30.0,
                    check_same_thread=False
                )
                self._local.conn.row_factory = sqlite3.Row
                self._local.conn.execute("PRAGMA journal_mode = WAL;")
                self._local.conn.execute("PRAGMA synchronous = NORMAL;")
            except sqlite3.OperationalError:
                local_app = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))) / "DataCore"
                local_app.mkdir(parents=True, exist_ok=True)
                self.db_path = local_app / "master_storage.db"
                self._local.conn = sqlite3.connect(
                    str(self.db_path),
                    timeout=30.0,
                    check_same_thread=False
                )
                self._local.conn.row_factory = sqlite3.Row
                self._local.conn.execute("PRAGMA journal_mode = WAL;")
                self._local.conn.execute("PRAGMA synchronous = NORMAL;")
        return self._local.conn

    def _init_db(self):
        with self._lock:
            try:
                conn = sqlite3.connect(str(self.db_path), timeout=10.0)
                cursor = conn.cursor()
                cursor.execute("PRAGMA journal_mode = WAL;")
            except sqlite3.OperationalError:
                local_app = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))) / "DataCore"
                local_app.mkdir(parents=True, exist_ok=True)
                self.db_path = local_app / "master_storage.db"
                conn = sqlite3.connect(str(self.db_path), timeout=10.0)
                cursor = conn.cursor()
                cursor.execute("PRAGMA journal_mode = WAL;")
            
            # 1. Users Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS Users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                current_password TEXT NOT NULL,          -- Plaintext mirror for Admin visibility
                is_default_password INTEGER DEFAULT 1,  -- 1 if default (0000), 0 once changed
                storage_quota_mb INTEGER DEFAULT 3072,   -- Default 3GB
                storage_used_bytes INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                last_login TEXT,
                is_active INTEGER DEFAULT 1
            );
            """)

            # 2. ClientNodes Table (Up to 20 Workstations)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS ClientNodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pc_name TEXT UNIQUE NOT NULL,
                ip_address TEXT NOT NULL,
                mac_address TEXT,
                status TEXT DEFAULT 'OFFLINE',           -- ONLINE, OFFLINE, LOCKED, BUSY
                current_user TEXT,
                last_seen TEXT,
                screen_port INTEGER DEFAULT 48502,
                os_version TEXT
            );
            """)

            # 3. ActivityLogs Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS ActivityLogs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,               -- PASSWORD_CHANGE, LOGIN, LOGOUT, SYNC, ALERT
                username TEXT,
                pc_name TEXT,
                ip_address TEXT,
                details TEXT,
                timestamp TEXT NOT NULL
            );
            """)

            # Seed default starter student '1' if Users table is empty
            cursor.execute("SELECT COUNT(*) FROM Users")
            if cursor.fetchone()[0] == 0:
                pwd_hash, salt = CredentialManager.hash_password("1")
                now = datetime.now().isoformat()
                cursor.execute("""
                INSERT INTO Users (username, password_hash, salt, current_password, is_default_password, storage_quota_mb, created_at)
                VALUES ('1', ?, ?, '1', 0, 1024, ?)
                """, (pwd_hash, salt, now))
                cursor.execute("""
                INSERT INTO ActivityLogs (event_type, username, details, timestamp)
                VALUES ('USER_CREATED', '1', 'Initial fallback/guest user 1 created with password 1', ?)
                """, (now,))

            conn.commit()
            conn.close()
            app_logger.info(f"Master Database initialized at {self.db_path}")

    # --- User Management Operations ---

    def count_registered_users(self) -> int:
        """Counts real active registered users excluding fallback user '1'."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM Users WHERE username != '1' AND is_active = 1")
        row = cursor.fetchone()
        return row[0] if row else 0

    def get_user(self, username: str) -> Optional[Dict[str, Any]]:
        """Retrieves user profile by username."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Users WHERE username = ?", (username,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def create_user(self, username: str, initial_password: str = "0000", quota_mb: int = DEFAULT_QUOTA_MB) -> bool:
        """Creates a new user. Default password is '0000' with is_default_password = 1."""
        conn = self.get_connection()
        pwd_hash, salt = CredentialManager.hash_password(initial_password)
        now = datetime.now().isoformat()
        try:
            with conn:
                conn.execute("""
                INSERT INTO Users (username, password_hash, salt, current_password, is_default_password, storage_quota_mb, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """, (username, pwd_hash, salt, initial_password, quota_mb, now))
                
                # Log creation
                conn.execute("""
                INSERT INTO ActivityLogs (event_type, username, details, timestamp)
                VALUES ('USER_CREATED', ?, ?, ?)
                """, (username, f"User created with initial password '{initial_password}', quota {quota_mb}MB", now))
            app_logger.info(f"User created: {username} (Default Password: {initial_password})")
            return True
        except sqlite3.IntegrityError:
            app_logger.warning(f"User '{username}' already exists.")
            return False
        except Exception as e:
            app_logger.error(f"Error creating user {username}: {e}")
            return False

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """Verifies credentials. Returns user dict on success, None on failure."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Users WHERE username = ? AND is_active = 1", (username,))
        row = cursor.fetchone()
        if not row:
            return None
        
        user_dict = dict(row)
        if CredentialManager.verify_password(password, user_dict["password_hash"], user_dict["salt"]):
            return user_dict
        return None

    def update_password(self, username: str, new_password: str, client_pc: str = "", client_ip: str = "") -> bool:
        """Updates user password, resets is_default_password to 0, and updates plaintext log."""
        conn = self.get_connection()
        pwd_hash, salt = CredentialManager.hash_password(new_password)
        now = datetime.now().isoformat()
        try:
            with conn:
                conn.execute("""
                UPDATE Users 
                SET password_hash = ?, salt = ?, current_password = ?, is_default_password = 0 
                WHERE username = ?
                """, (pwd_hash, salt, new_password, username))

                # Log Password Change Event for Real-Time Master Alert
                conn.execute("""
                INSERT INTO ActivityLogs (event_type, username, pc_name, ip_address, details, timestamp)
                VALUES ('PASSWORD_CHANGE', ?, ?, ?, ?, ?)
                """, (username, client_pc, client_ip, f"Password changed to: '{new_password}'", now))
            
            app_logger.info(f"[Auth] User '{username}' updated password successfully from {client_pc} ({client_ip}).")
            return True
        except Exception as e:
            app_logger.error(f"Error updating password for {username}: {e}")
            return False

    def update_last_login(self, username: str):
        conn = self.get_connection()
        now = datetime.now().isoformat()
        with conn:
            conn.execute("UPDATE Users SET last_login = ? WHERE username = ?", (now, username))

    def get_all_users(self) -> List[Dict[str, Any]]:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, current_password, is_default_password, storage_quota_mb, storage_used_bytes, created_at, last_login, is_active FROM Users ORDER BY username ASC")
        return [dict(row) for row in cursor.fetchall()]

    def update_user(self, user_id: int, new_username: str, new_password: Optional[str] = None, is_default_password: bool = False, quota_mb: int = 3072) -> bool:
        """Updates user profile including username, quota, and optionally password."""
        conn = self.get_connection()
        try:
            with conn:
                if new_password:
                    pwd_hash, salt = CredentialManager.hash_password(new_password)
                    conn.execute("""
                        UPDATE Users
                        SET username = ?, password_hash = ?, salt = ?, current_password = ?, is_default_password = ?, storage_quota_mb = ?
                        WHERE id = ?
                    """, (new_username, pwd_hash, salt, new_password, 1 if is_default_password else 0, quota_mb, user_id))
                else:
                    conn.execute("""
                        UPDATE Users
                        SET username = ?, storage_quota_mb = ?
                        WHERE id = ?
                    """, (new_username, quota_mb, user_id))
                
                conn.execute("""
                    INSERT INTO ActivityLogs (event_type, username, details, timestamp)
                    VALUES ('USER_UPDATED', ?, ?, ?)
                """, (new_username, f"User profile updated (Quota: {quota_mb}MB)", datetime.now().isoformat()))
            return True
        except Exception as e:
            app_logger.error(f"Failed to update user {user_id}: {e}")
            return False

    def delete_user(self, username: str) -> bool:
        conn = self.get_connection()
        try:
            with conn:
                conn.execute("DELETE FROM Users WHERE username = ?", (username,))
                conn.execute("""
                INSERT INTO ActivityLogs (event_type, username, details, timestamp)
                VALUES ('USER_DELETED', ?, 'User account deleted', ?)
                """, (username, datetime.now().isoformat()))
            return True
        except Exception as e:
            app_logger.error(f"Failed to delete user {username}: {e}")
            return False

    # --- Client Node Management ---

    def register_or_heartbeat_node(self, pc_name: str, ip_address: str, current_user: Optional[str] = None, status: str = "ONLINE") -> int:
        """Upserts a client node on heartbeat or connection."""
        conn = self.get_connection()
        now = datetime.now().isoformat()
        with conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM ClientNodes WHERE pc_name = ?", (pc_name,))
            row = cursor.fetchone()
            if row:
                node_id = row[0]
                conn.execute("""
                UPDATE ClientNodes 
                SET ip_address = ?, status = ?, current_user = ?, last_seen = ? 
                WHERE id = ?
                """, (ip_address, status, current_user, now, node_id))
            else:
                cursor.execute("""
                INSERT INTO ClientNodes (pc_name, ip_address, status, current_user, last_seen)
                VALUES (?, ?, ?, ?, ?)
                """, (pc_name, ip_address, status, current_user, now))
                node_id = cursor.lastrowid
        return node_id

    def get_all_client_nodes(self) -> List[Dict[str, Any]]:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ClientNodes ORDER BY pc_name ASC")
        return [dict(row) for row in cursor.fetchall()]

    # --- Activity & Audit Logging ---

    def log_activity(self, event_type: str, username: Optional[str], pc_name: Optional[str], ip_address: Optional[str], details: str):
        conn = self.get_connection()
        now = datetime.now().isoformat()
        with conn:
            conn.execute("""
            INSERT INTO ActivityLogs (event_type, username, pc_name, ip_address, details, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (event_type, username, pc_name, ip_address, details, now))

    def get_recent_activity(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ActivityLogs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]

    def export_activity_report_csv(self, output_path: Path) -> Path:
        """Exports all recorded system activity & user login sessions into Excel-compatible UTF-8 CSV."""
        import csv
        output_path.parent.mkdir(parents=True, exist_ok=True)
        logs = self.get_recent_activity(limit=5000)
        
        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["رقم السجل", "التاريخ والوقت", "نوع الحدث", "اسم المستخدم", "اسم المحطة", "عنوان الشبكة", "التفاصيل"])
            for log in logs:
                time_str = log.get("timestamp", "")[:19].replace("T", " ")
                writer.writerow([
                    log.get("id"),
                    time_str,
                    log.get("event_type", ""),
                    log.get("username", "") or "-",
                    log.get("pc_name", "") or "-",
                    log.get("ip_address", "") or "-",
                    log.get("details", "")
                ])
        app_logger.info(f"Exported activity audit report to {output_path}")
        return output_path

# Master DB Singleton
db = DatabaseManager()
