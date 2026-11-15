# DataCore - Unified LAN Workspace & Classroom Management System

An enterprise-grade Master/Client desktop management, roaming workspace, and classroom control solution for **Windows 10 and Windows 11** operating over Gigabit Local Area Networks (LAN) with zero external internet dependency.

---

## 1. System Architecture

```
                    ┌──────────────────────────────────────────────┐
                    │          MASTER NODE (CENTRAL SERVER)        │
                    │  - Master Control Server (Port: 48500)       │
                    │  - LAN Delta Sync Server (Port: 48501)       │
                    │  - Screen Stream Receiver (Port: 48502)      │
                    │  - UDP Auto-Discovery Beacon (Port: 48503)   │
                    │  - SQLite Database (master_storage.db)       │
                    │  - Central Vault (C:\SystemWorkspace\Vault)  │
                    │  - Protected by Master Admin Authentication  │
                    └──────────────────────┬───────────────────────┘
                                           │
                         Gigabit LAN (TCP / UDP Broadcast / No Cloud)
                                           │
          ┌─────────────────────────────────┴─────────────────────────────────┐
          ▼                                                                   ▼
┌───────────────────────────────┐                   ┌───────────────────────────────┐
│     CLIENT WORKSTATION 01     │                   │     CLIENT WORKSTATION 20     │
│ - Fullscreen Kiosk Lock       │       ...         │ - Fullscreen Kiosk Lock       │
│ - Taskbar & TaskMgr Intercept │                   │ - Taskbar & TaskMgr Intercept │
│ - Roaming Desktop Isolation   │                   │ - Roaming Desktop Isolation   │
│ - 60s Wallpaper Cross-fade    │                   │ - 60s Wallpaper Cross-fade    │
│ - Instant Broadcast & Chime   │                   │ - Instant Broadcast & Chime   │
│ - Live Screen Streamer & VNC  │                   │ - Live Screen Streamer & VNC  │
│ - LAN Master Auto-Discovery   │                   │ - LAN Master Auto-Discovery   │
└───────────────────────────────┘                   └───────────────────────────────┘
```

---

## 2. Directory Structure

```
DataCore/
│   main.py                     # Unified Single Entry Point & Failsafe Controller
│   config.py                   # Central Application Configuration (JSON & Security)
│   requirements.txt            # Python Dependencies (PyQt5, Pillow)
│   README.md                   # Complete Documentation & Operational Guide
│
├── core/
│   ├── database.py             # SQLite Master DB (Users, ClientNodes, ActivityLogs, Excel Export)
│   ├── security.py             # Windows Taskbar hiding, TaskMgr policy, PBKDF2 hashing
│   ├── protocol.py             # Framed Binary & JSON Network Protocol
│   └── logger.py               # Rotating file logging & UI activity streaming
│
├── workspace/
│   ├── isolation.py            # Windows Desktop/Documents redirection (NTFS Junctions & Shell Registry)
│   ├── delta_sync.py           # LAN Delta Synchronization Engine (Blake2b hashing & 64KB chunking)
│   └── quota.py                # User Storage Quota enforcement
│
├── network/
│   ├── discovery.py            # UDP Broadcast LAN Auto-Discovery Engine & Beacon
│   ├── master_server.py        # Master Control Server & Live Screen Receiver
│   ├── client_service.py       # Client Network Agent (Multi-Master, Streamer, Remote Exec)
│   ├── screen_capture.py       # High-speed Desktop Screen Capture & JPEG compression
│   └── remote_input.py         # Win32 SendInput (Mouse & Keyboard injection)
│
├── ui/
│   ├── fluent_styles.py        # Windows 11 Fluent 2 Dark Theme & i18n
│   ├── wizard.py               # Setup Wizard (Master vs Client exclusive role selector & Auto-Scan)
│   ├── widgets/
│   │   └── password_edit.py    # Reusable Password Input with Show/Hide Eye Toggle
│   ├── client/
│   │   ├── lock_screen.py      # Translucent Kiosk Lock Screen (Clock, Wallpaper rotation)
│   │   ├── session_hub.py      # Sleek Floating Top Dock, Raise Hand Button, & Announcement Banner
│   │   └── change_password.py  # Forced Password Change Dialog & Alert Dispatcher
│   └── master/
│       ├── admin_login.py      # Secure Master Node Authentication Portal
│       ├── dashboard.py        # Master 20-PC Grid Dashboard & Real-Time Alert Center
│       ├── live_monitor.py     # Screen Monitor, Remote Desktop Control, & USB / Process tools
│       ├── task_manager.py     # Remote Process Inspector & Task Killer
│       ├── chat_window.py      # LAN Chat Cockpit with Quick Presets & Workstation Filtering
│       ├── bulk_launcher.py    # Bulk Application & URL Launching Engine
│       ├── annotation.py       # On-Screen Drawing, Highlighter & Laser Pointer for Presentations
│       ├── user_manager.py     # User Provisioning (Default '0000' + Quotas + Plaintext Log)
│       └── charts.py           # Animated Donut Storage Chart
│
└── packaging/
    ├── build_exe.py            # PyInstaller Single-File Compilation Script
    └── setup.iss               # Inno Setup Enterprise Installer Script
```

---

## 3. Core Capabilities

1. **Zero-Configuration LAN Auto-Discovery:**
   - Client workstations automatically scan the local network via UDP port `48503` to detect active Master Control Centers in under a second.
   - Supports **Multi-Master labs** (e.g. primary teacher + assistant workstation) simultaneously monitoring the same lab.

2. **Master Control Hub Security:**
   - Master node is protected by encrypted Administrator credentials (PBKDF2-HMAC-SHA256).
   - Requires login upon application launch to prevent unauthorized classroom access.
   - Administrator password can be modified anytime from the Settings page.

3. **Strict Kiosk Security & Roaming Desktop:**
   - Fullscreen kiosk lockout with suppression of Task Manager, Taskbar, `Alt+Tab`, `Win`, and `Alt+F4`.
   - Windows Desktop and Documents dynamically mapped to the student's isolated roaming profile upon login.
   - Clean detachment and registry restoration on logout or application exit.

4. **Multi-Action Power & Teaching Suite:**
   - **Raise Hand & Live Help (طلب مساعدة ورفع اليد):** Student triggers a hand-raise from their floating dock; Master receives immediate badge notification and can open live monitor, chat, or lower the hand upon assistance.
   - **LAN Chat (المحادثة المباشرة):** Instant, encrypted bidirectional messaging between Teacher and individual workstations or broadcast to the entire lab.
   - **USB Port Blocker (قفل منافذ الـ USB):** Admin-only toggle on Windows Registry to lock mass storage devices across the lab or on specific workstations.
   - **Remote Task Manager (مدير المهام عن بُعد):** Inspect running processes (CPU, RAM, PID) on any workstation and terminate rogue tasks with a single click.
   - **Bulk Launch Application (تشغيل برنامج جماعي):** Launch applications (e.g. VS Code, Browser, Calculator) or web URLs across all machines simultaneously.
   - **Screen Annotation & Drawing (قلم وملاحظات الشاشة):** Floating transparent overlay allowing the teacher to draw with pen, highlighter, laser pointer, and shapes directly on the broadcasted screen.
   - **Remote Power Management:** Remote bulk power controls (Shutdown All, Restart All, Mute All).
   - **Silent Software Deployment:** Silent command and installer distribution across the fleet.
   - One-click Arabic-compatible Excel audit report export.

---

## 4. How to Run

### Prerequisites
* Python 3.10+ on Windows 10/11
* Install dependencies:
  ```bash
  pip install -r requirements.txt
  ```

### Launch
```bash
python main.py
```
* On first launch, the Setup Wizard opens. Choose either **المركز الرئيسي للتحكم (Master Node)** or **محطة عمل المستخدم (Client Workstation)**.
* To launch directly as Master: `python main.py --master`
* To launch directly as Client: `python main.py --client`
* Emergency Windows restoration: `python main.py --restore-system`
