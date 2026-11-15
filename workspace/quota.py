from pathlib import Path
from typing import Dict, Any
from config import USERS_WORKSPACE_DIR, DEFAULT_QUOTA_MB
from core.logger import app_logger

class QuotaManager:
    """Monitors and enforces workspace storage quotas (2GB - 4GB per user)."""

    @staticmethod
    def get_directory_size(path: Path) -> int:
        """Returns total size in bytes of all files in directory tree."""
        if not path.exists():
            return 0
        total = 0
        try:
            for entry in path.rglob("*"):
                if entry.is_file() and not entry.is_symlink():
                    try:
                        total += entry.stat().st_size
                    except (OSError, PermissionError):
                        continue
        except Exception as e:
            app_logger.warning(f"Error calculating size for {path}: {e}")
        return total

    @staticmethod
    def check_user_storage(username: str, quota_mb: int = DEFAULT_QUOTA_MB) -> Dict[str, Any]:
        """Calculates current storage usage and checks if quota exceeded."""
        user_root = USERS_WORKSPACE_DIR / username
        total_bytes = QuotaManager.get_directory_size(user_root)
        quota_bytes = quota_mb * 1024 * 1024
        percentage = (total_bytes / quota_bytes * 100) if quota_bytes > 0 else 0
        
        return {
            "used_bytes": total_bytes,
            "quota_bytes": quota_bytes,
            "quota_mb": quota_mb,
            "used_mb": round(total_bytes / (1024 * 1024), 2),
            "percentage": round(percentage, 1),
            "is_exceeded": total_bytes > quota_bytes,
            "formatted_used": QuotaManager.format_bytes(total_bytes),
            "formatted_quota": f"{quota_mb} MB"
        }

    @staticmethod
    def format_bytes(bytes_val: int) -> str:
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if bytes_val < 1024.0:
                return f"{bytes_val:.2f} {unit}"
            bytes_val /= 1024.0
        return f"{bytes_val:.2f} PB"
