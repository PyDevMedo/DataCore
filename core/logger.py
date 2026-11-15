import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from config import LOG_DIR

def setup_logger(name: str = "UnifiedWorkspace") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    
    # Format
    formatter = logging.Formatter(
        fmt="[%(asctime)s] [%(levelname)s] [%(threadName)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console Handler with safe UTF-8 / replacement handling for Windows cmd/powershell
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    # File Handler (5 MB per file, keep 5 backups)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_file = LOG_DIR / f"{name}.log"
        fh = RotatingFileHandler(str(log_file), maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    except Exception:
        try:
            # Fallback to local logs directory in current directory
            local_logs = Path(__file__).resolve().parent.parent / "logs"
            local_logs.mkdir(parents=True, exist_ok=True)
            log_file = local_logs / f"{name}.log"
            fh = RotatingFileHandler(str(log_file), maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
            fh.setLevel(logging.DEBUG)
            fh.setFormatter(formatter)
            logger.addHandler(fh)
        except Exception as e:
            logger.warning(f"Failed to initialize file log handler: {e}")

    return logger

app_logger = setup_logger("UnifiedSystem")
