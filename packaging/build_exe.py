import os
import sys
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = BASE_DIR / "dist"
BUILD_DIR = BASE_DIR / "build"

def build():
    print("=============================================================")
    print("Building Unified Workspace System Single Executable (PyInstaller)")
    print("=============================================================")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=DataCore",
        "--onefile",
        "--windowed",
        "--uac-admin",  # Forces Windows UAC Prompt for Administrator privileges
        f"--icon={BASE_DIR / 'assets' / 'logo.ico'}",
        f"--paths={BASE_DIR}",
        f"--add-data={BASE_DIR / 'assets'};assets",
        "--hidden-import=PyQt5",
        "--hidden-import=PyQt5.QtCore",
        "--hidden-import=PyQt5.QtGui",
        "--hidden-import=PyQt5.QtWidgets",
        "--hidden-import=PIL",
        "--hidden-import=PIL.Image",
        "--hidden-import=PIL.ImageDraw",
        "--hidden-import=PIL.ImageFont",
        "--hidden-import=PIL.ImageGrab",
        "--hidden-import=sqlite3",
        "--hidden-import=ctypes",
        "--hidden-import=winreg",
        "--hidden-import=hashlib",
        "--hidden-import=socket",
        "--hidden-import=threading",
        "--hidden-import=psutil",
        "--hidden-import=concurrent.futures",
        "--clean",
        str(BASE_DIR / "main.py")
    ]

    print(f"Running command: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(BASE_DIR))
    if result.returncode == 0:
        print("\n[SUCCESS] Build completed successfully!")
        print(f"Executable output: {DIST_DIR / 'DataCore.exe'}")
    else:
        print("\n[ERROR] PyInstaller build failed with return code:", result.returncode)

if __name__ == "__main__":
    build()
