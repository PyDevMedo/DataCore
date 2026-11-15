import time
import socket
import struct
import threading
import subprocess
import ctypes
import os
import webbrowser
from typing import Optional, Dict, Any, Callable, List
from config import config, PORT_CONTROL, PORT_STREAM
from core.protocol import (
    NetworkMessage, STATUS_SUCCESS, STATUS_ERROR,
    CMD_HEARTBEAT, CMD_LOGIN_REQ, CMD_LOGIN_RESP,
    CMD_CHANGE_PWD_REQ, CMD_CHANGE_PWD_RESP,
    CMD_REMOTE_LOCK, CMD_REMOTE_LOGOUT, CMD_REMOTE_INPUT,
    CMD_SCREEN_STREAM_START, CMD_SCREEN_STREAM_STOP,
    CMD_BROADCAST_ANNOUNCEMENT, CMD_POWER_ACTION,
    CMD_TEACHER_BROADCAST_START, CMD_TEACHER_BROADCAST_STOP,
    CMD_REMOTE_INSTALL,
    CMD_RAISE_HAND, CMD_CHAT_MSG, CMD_USB_LOCK,
    CMD_PROCESS_LIST_REQ, CMD_PROCESS_LIST_RESP,
    CMD_PROCESS_KILL_REQ, CMD_PROCESS_KILL_RESP,
    CMD_LAUNCH_APP
)
from network.screen_capture import ScreenCaptureEngine
from network.remote_input import Win32RemoteInput
from workspace.isolation import workspace_isolation
from workspace.delta_sync import ClientSyncEngine
from core.logger import app_logger

class ClientNetworkService:
    """Client-side background service handling Master synchronization, screen streaming, and remote execution."""

    def __init__(self, master_ip: Optional[str] = None):
        raw_ip = master_ip or config.master_ip or "auto"
        if raw_ip.strip().lower() == "auto":
            from network.discovery import LANScanner
            discovered = LANScanner.scan_for_masters(timeout=1.5)
            if discovered:
                self.master_ips = [d["ip"] for d in discovered]
            else:
                self.master_ips = ["127.0.0.1"]
        else:
            self.master_ips = [ip.strip() for ip in raw_ip.split(",") if ip.strip()]
            if not self.master_ips:
                self.master_ips = ["127.0.0.1"]

        self.pc_name = config.pc_name
        self.is_running = False
        self.control_sock: Optional[socket.socket] = None
        self.stream_sock: Optional[socket.socket] = None
        self.current_user: Optional[str] = None
        self.status = "LOCKED"

        self.screen_engine = ScreenCaptureEngine(default_quality=65)
        self.sync_engine = ClientSyncEngine(self.master_ips[0])
        self.master_ip = self.master_ips[0]

        # Callbacks for UI
        self.on_remote_lock_cb: Optional[Callable] = None
        self.on_remote_logout_cb: Optional[Callable] = None
        self.on_announcement_cb: Optional[Callable] = None
        self.on_teacher_broadcast_cb: Optional[Callable] = None
        self.on_hand_lowered_cb: Optional[Callable] = None
        self.on_chat_received_cb: Optional[Callable] = None

        self.is_hand_raised = False
        self.chat_history: List[Dict[str, Any]] = []

        self._heartbeat_thread = None
        self._listener_thread = None
        self._stream_thread = None
        self.streaming_active = True
        self.high_fps_mode = False

    @property
    def master_ip(self) -> str:
        return getattr(self, "_master_ip", "127.0.0.1")

    @master_ip.setter
    def master_ip(self, ip: str):
        self._master_ip = ip
        if hasattr(self, "sync_engine") and self.sync_engine:
            self.sync_engine.master_ip = ip

    def start(self):
        self.is_running = True
        self._connect_control()
        
        # Start Heartbeat & Command listener
        self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True, name="ClientHeartbeat")
        self._heartbeat_thread.start()

        self._listener_thread = threading.Thread(target=self._listen_commands, daemon=True, name="ClientCommandListener")
        self._listener_thread.start()

        # Start Screen Streamer
        self._stream_thread = threading.Thread(target=self._stream_loop, daemon=True, name="ClientStreamer")
        self._stream_thread.start()

        app_logger.info(f"Client Service started, target Master: {self.master_ip}")

    def stop(self):
        self.is_running = False
        self.streaming_active = False
        if self.control_sock:
            try:
                self.control_sock.close()
            except Exception:
                pass
        if self.stream_sock:
            try:
                self.stream_sock.close()
            except Exception:
                pass

    def _connect_control(self) -> bool:
        try:
            self.control_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.control_sock.settimeout(5.0)
            self.control_sock.connect((self.master_ip, PORT_CONTROL))
            self.control_sock.settimeout(None)
            app_logger.info(f"Connected to Master Control on {self.master_ip}:{PORT_CONTROL}")
            return True
        except Exception as e:
            app_logger.warning(f"Could not connect to Master Control: {e}")
            self.control_sock = None
            return False

    def _heartbeat_loop(self):
        fail_count = 0
        while self.is_running:
            if not self.control_sock:
                connected = self._connect_control()
                if not connected:
                    fail_count += 1
                    if fail_count >= 3:
                        # Auto-discover if Master IP changed on router DHCP
                        try:
                            from network.discovery import LANScanner
                            found = LANScanner.scan_for_masters(timeout=1.5)
                            if found:
                                self.master_ip = found[0]["ip"]
                                self.master_ips = [d["ip"] for d in found]
                                app_logger.info(f"Auto-rediscovered Master at: {self.master_ip}")
                        except Exception:
                            pass
                        fail_count = 0
                else:
                    fail_count = 0

            if self.control_sock:
                try:
                    payload = {
                        "pc_name": self.pc_name,
                        "current_user": self.current_user,
                        "status": self.status
                    }
                    msg = NetworkMessage.pack(CMD_HEARTBEAT, payload)
                    self.control_sock.sendall(msg)
                except Exception as e:
                    app_logger.warning(f"Heartbeat send failed: {e}")
                    try:
                        self.control_sock.close()
                    except Exception:
                        pass
                    self.control_sock = None

            time.sleep(3)

    def _listen_commands(self):
        while self.is_running:
            if not self.control_sock:
                time.sleep(1)
                continue

            try:
                msg = NetworkMessage.read_message(self.control_sock)
                if not msg:
                    time.sleep(1)
                    continue

                cmd = msg.get("cmd")
                data = msg.get("data", {})

                if cmd == CMD_REMOTE_LOCK:
                    app_logger.info("Received REMOTE_LOCK command from Master.")
                    self.status = "LOCKED"
                    if self.on_remote_lock_cb:
                        self.on_remote_lock_cb()

                elif cmd == CMD_REMOTE_LOGOUT:
                    app_logger.info("Received REMOTE_LOGOUT command from Master.")
                    self.perform_logout()
                    if self.on_remote_logout_cb:
                        self.on_remote_logout_cb()

                elif cmd == CMD_REMOTE_INPUT:
                    # Injects mouse or keyboard event
                    sub_cmd = data.get("type")
                    if sub_cmd == "mouse_move":
                        Win32RemoteInput.mouse_move(data.get("x", 0), data.get("y", 0))
                    elif sub_cmd == "mouse_click":
                        Win32RemoteInput.mouse_click(data.get("button", "left"), data.get("action", "click"))
                    elif sub_cmd == "key":
                        Win32RemoteInput.key_event(data.get("vk", 0), data.get("is_up", False))

                elif cmd == CMD_SCREEN_STREAM_START:
                    self.high_fps_mode = True

                elif cmd == CMD_SCREEN_STREAM_STOP:
                    self.high_fps_mode = False

                elif cmd == CMD_BROADCAST_ANNOUNCEMENT:
                    msg_text = data.get("message", "")
                    sender = data.get("sender", "الإدارة")
                    app_logger.info(f"Received broadcast announcement from {sender}: {msg_text}")
                    if self.on_announcement_cb:
                        self.on_announcement_cb(msg_text, sender)

                elif cmd == CMD_POWER_ACTION:
                    action = data.get("action", "")
                    app_logger.info(f"Received power management action: {action}")
                    if action == "shutdown":
                        subprocess.Popen(["shutdown", "/s", "/t", "5", "/c", "DataCore: إيقاف التشغيل بواسطة المدير"])
                    elif action == "restart":
                        subprocess.Popen(["shutdown", "/r", "/t", "5", "/c", "DataCore: إعادة التشغيل بواسطة المدير"])
                    elif action == "mute":
                        # Toggle system mute via Win32 VK_VOLUME_MUTE (0xAD)
                        try:
                            ctypes.windll.user32.keybd_event(0xAD, 0, 0, 0)
                            ctypes.windll.user32.keybd_event(0xAD, 0, 2, 0)
                        except Exception as e:
                            app_logger.warning(f"Mute toggle error: {e}")

                elif cmd == CMD_TEACHER_BROADCAST_START:
                    app_logger.info("Teacher screen broadcast mode activated.")
                    host = data.get("host", self.master_ip)
                    port = data.get("port", 48504)
                    if self.on_teacher_broadcast_cb:
                        self.on_teacher_broadcast_cb(True, host, port)

                elif cmd == CMD_TEACHER_BROADCAST_STOP:
                    app_logger.info("Teacher screen broadcast mode deactivated.")
                    if self.on_teacher_broadcast_cb:
                        self.on_teacher_broadcast_cb(False, self.master_ip, 48504)

                elif cmd == CMD_REMOTE_INSTALL:
                    install_cmd = data.get("command", "")
                    app_logger.info(f"Executing remote software deployment command: {install_cmd}")
                    if install_cmd:
                        subprocess.Popen(install_cmd, shell=True)

                elif cmd == CMD_RAISE_HAND:
                    # Master lowered the hand remotely
                    raised = bool(data.get("raised", False))
                    self.is_hand_raised = raised
                    if not raised and self.on_hand_lowered_cb:
                        self.on_hand_lowered_cb()

                elif cmd == CMD_CHAT_MSG:
                    sender = data.get("sender", "المدير")
                    text = data.get("message", "")
                    time_str = data.get("time", "")
                    app_logger.info(f"Received LAN chat from {sender}: {text}")
                    self.chat_history.append({"sender": sender, "message": text, "is_self": False, "time": time_str})
                    if self.on_chat_received_cb:
                        try:
                            self.on_chat_received_cb(sender, text, time_str)
                        except Exception as e:
                            app_logger.error(f"Chat callback error: {e}")

                elif cmd == CMD_USB_LOCK:
                    action = data.get("action", "lock")
                    block = (action == "lock")
                    self._set_usb_storage_blocked(block)

                elif cmd == CMD_PROCESS_LIST_REQ:
                    procs = self._get_running_processes()
                    if self.control_sock:
                        try:
                            msg_resp = NetworkMessage.pack(CMD_PROCESS_LIST_RESP, {"processes": procs})
                            self.control_sock.sendall(msg_resp)
                        except Exception as e:
                            app_logger.error(f"Failed to send process list: {e}")

                elif cmd == CMD_PROCESS_KILL_REQ:
                    pid = data.get("pid")
                    result = self._kill_process(pid)
                    if self.control_sock:
                        try:
                            msg_resp = NetworkMessage.pack(CMD_PROCESS_KILL_RESP, result)
                            self.control_sock.sendall(msg_resp)
                        except Exception as e:
                            app_logger.error(f"Failed to send process kill response: {e}")

                elif cmd == CMD_LAUNCH_APP:
                    command = data.get("command", "")
                    self._launch_app(command)

            except Exception as e:
                app_logger.debug(f"Command listener error: {e}")
                time.sleep(1)

    def _stream_loop(self):
        """Continuously streams screen captures to all configured Master nodes in the lab."""
        while self.is_running:
            sockets = []
            for ip in self.master_ips:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(2.0)
                    s.connect((ip, PORT_STREAM))
                    s.settimeout(None)
                    sockets.append(s)
                except Exception:
                    pass

            if not sockets:
                time.sleep(3)
                continue

            pc_name_bytes = self.pc_name.encode("utf-8")
            try:
                while self.is_running and self.streaming_active and sockets:
                    # Capture screen
                    if self.high_fps_mode:
                        frame_bytes = self.screen_engine.capture_frame(max_width=1280, quality=65)
                        sleep_interval = 0.06  # ~15 FPS
                    else:
                        frame_bytes = self.screen_engine.capture_thumbnail(width=320, height=180)
                        sleep_interval = 1.0   # 1 FPS thumbnail for low bandwidth

                    if frame_bytes:
                        header = struct.pack("!H", len(pc_name_bytes)) + pc_name_bytes + struct.pack("!I", len(frame_bytes))
                        packet = header + frame_bytes
                        dead_socks = []
                        for s in sockets:
                            try:
                                s.sendall(packet)
                            except Exception:
                                dead_socks.append(s)
                        for d in dead_socks:
                            try:
                                d.close()
                            except Exception:
                                pass
                            sockets.remove(d)

                    time.sleep(sleep_interval)
            except Exception:
                pass
            finally:
                for s in sockets:
                    try:
                        s.close()
                    except Exception:
                        pass
                time.sleep(2)

    # --- Synchronous Authentication & Password Management ---

    def authenticate(self, username: str, password: str) -> Dict[str, Any]:
        """Sends login request to available Master(s) and blocks for response."""
        last_error = "No Master servers reachable."
        for target_ip in self.master_ips:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1.5)
                sock.connect((target_ip, PORT_CONTROL))
                
                payload = {
                    "username": username,
                    "password": password,
                    "pc_name": self.pc_name
                }
                msg = NetworkMessage.pack(CMD_LOGIN_REQ, payload)
                sock.sendall(msg)

                resp = NetworkMessage.read_message(sock)
                sock.close()

                if resp and resp.get("status") == STATUS_SUCCESS:
                    data = resp.get("data", {})
                    self.master_ip = target_ip
                    return {
                        "success": True,
                        "username": data.get("username"),
                        "is_default_password": data.get("is_default_password", False),
                        "storage_quota_mb": data.get("storage_quota_mb", 3072)
                    }
                else:
                    err = resp.get("error") if resp else "تعذر الاتصال بمركز التحكم (Master)."
                    last_error = err
            except Exception as e:
                last_error = f"تعذر الاتصال بمركز التحكم ({target_ip}): {e}"

        # If connection failed, perform one quick LAN rediscovery attempt and retry
        if "تعذر الاتصال" in last_error or "no master" in last_error.lower():
            try:
                from network.discovery import LANScanner
                found = LANScanner.scan_for_masters(timeout=1.2)
                if found:
                    self.master_ips = [d["ip"] for d in found]
                    self.master_ip = self.master_ips[0]
                    for target_ip in self.master_ips:
                        try:
                            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                            sock.settimeout(3.5)
                            sock.connect((target_ip, PORT_CONTROL))
                            payload = {"username": username, "password": password, "pc_name": self.pc_name}
                            sock.sendall(NetworkMessage.pack(CMD_LOGIN_REQ, payload))
                            resp = NetworkMessage.read_message(sock)
                            sock.close()
                            if resp and resp.get("status") == STATUS_SUCCESS:
                                data = resp.get("data", {})
                                return {
                                    "success": True,
                                    "username": data.get("username"),
                                    "is_default_password": data.get("is_default_password", False),
                                    "storage_quota_mb": data.get("storage_quota_mb", 3072)
                                }
                            elif resp:
                                return {"success": False, "error": resp.get("error", "بيانات الدخول غير صحيحة.")}
                        except Exception:
                            pass
            except Exception:
                pass

        return {"success": False, "error": last_error}

    def change_password(self, username: str, new_password: str) -> Dict[str, Any]:
        """Dispatches password update to Master (and triggers Master plaintext alert)."""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5.0)
            sock.connect((self.master_ip, PORT_CONTROL))

            payload = {
                "username": username,
                "new_password": new_password,
                "pc_name": self.pc_name
            }
            msg = NetworkMessage.pack(CMD_CHANGE_PWD_REQ, payload)
            sock.sendall(msg)

            resp = NetworkMessage.read_message(sock)
            sock.close()

            if resp and resp.get("status") == STATUS_SUCCESS:
                return {"success": True}
            else:
                err = resp.get("error") if resp else "Failed to reach Master server."
                return {"success": False, "error": err}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # --- Workspace Session Workflow ---

    def perform_login(self, username: str, windowed: bool = False):
        """Called upon successful authentication:
        1. Mounts isolated desktop immediately so student enters in <0.1s.
        2. Delta-pulls roaming files in background thread.
        3. Updates status to ACTIVE.
        """
        app_logger.info(f"[Session] Initializing session for user '{username}' (windowed_test_mode={windowed})...")
        self.current_user = username
        self.status = "ACTIVE"

        # 1. Mount isolated desktop immediately
        if not windowed:
            workspace_isolation.activate_user_workspace(username)
        else:
            app_logger.info("[Session] Running in windowed test mode: desktop redirection bypassed.")

        # 2. Asynchronous Delta Sync Pull (Bypassed for ephemeral guest user '1')
        if username != "1":
            threading.Thread(target=self._async_pull_workspace, args=(username,), daemon=True, name="UserSyncPull").start()

    def _async_pull_workspace(self, username: str):
        try:
            self.sync_engine.pull_user_workspace(username)
            workspace_isolation.refresh_shell()
        except Exception as e:
            app_logger.error(f"Error during async pull: {e}")

    def perform_logout(self):
        """Called upon logout:
        1. Delta-pushes modified files to Master Vault.
        2. Unmounts isolated desktop junction.
        3. Reverts status to LOCKED.
        """
        if not self.current_user:
            return

        user = self.current_user
        app_logger.info(f"[Session] Logging out user '{user}'...")
        
        # 1. Delta Sync Push (Bypassed for ephemeral guest user '1' so files are not saved)
        if user != "1":
            self.sync_engine.push_user_workspace(user)

        # 2. Workspace Isolation Detach
        workspace_isolation.deactivate_user_workspace()
        self.current_user = None
        self.status = "LOCKED"
        self.is_hand_raised = False

    # --- Live Interaction & Management Methods ---

    def raise_hand(self, raised: bool = True) -> bool:
        """Sends a request to raise or lower hand to the Master."""
        self.is_hand_raised = raised
        if self.control_sock:
            try:
                payload = {
                    "raised": raised,
                    "user": self.current_user or "طالب",
                    "pc_name": self.pc_name
                }
                msg = NetworkMessage.pack(CMD_RAISE_HAND, payload)
                self.control_sock.sendall(msg)
                return True
            except Exception as e:
                app_logger.error(f"Failed to send raise hand command: {e}")
        return False

    def send_chat(self, message: str) -> bool:
        """Sends a text message to Master / Teacher."""
        if self.control_sock and message.strip():
            try:
                now_str = time.strftime("%H:%M")
                payload = {
                    "sender": self.pc_name,
                    "user": self.current_user or "طالب",
                    "message": message.strip(),
                    "target": "MASTER",
                    "time": now_str
                }
                msg = NetworkMessage.pack(CMD_CHAT_MSG, payload)
                self.control_sock.sendall(msg)
                self.chat_history.append({"sender": "أنت", "message": message.strip(), "is_self": True, "time": now_str})
                return True
            except Exception as e:
                app_logger.error(f"Failed to send chat message: {e}")
        return False

    def _set_usb_storage_blocked(self, blocked: bool):
        """Disables or enables USB Mass Storage via Windows Registry."""
        try:
            import winreg
            key_path = r"SYSTEM\CurrentControlSet\Services\USBSTOR"
            # 4 = Disabled (Blocked), 3 = Manual/Enabled (Normal)
            new_val = 4 if blocked else 3
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "Start", 0, winreg.REG_DWORD, new_val)
            state_str = "محظورة ومقفلة" if blocked else "مفعلة ومفتوحة"
            app_logger.warning(f"🔒 [USB Storage] منافذ الـ USB أصبحت الآن: {state_str}")
        except PermissionError:
            app_logger.error("USB storage block failed: Administrative privileges required.")
        except Exception as e:
            app_logger.error(f"Failed to set USB storage state: {e}")

    def _get_running_processes(self) -> List[Dict[str, Any]]:
        """Returns top running user and system processes formatted for remote inspection."""
        procs = []
        try:
            import psutil
            for p in psutil.process_iter(['pid', 'name', 'memory_info', 'cpu_percent', 'username']):
                try:
                    info = p.info
                    rss_bytes = info['memory_info'].rss if info.get('memory_info') else 0
                    mem_mb = round(rss_bytes / (1024 * 1024), 1)
                    name = info.get('name') or "Unknown"
                    procs.append({
                        "pid": info['pid'],
                        "name": name,
                        "memory_mb": mem_mb,
                        "cpu": info.get('cpu_percent') or 0.0,
                        "user": info.get('username') or ""
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            # Sort by memory usage descending and return top 75
            procs.sort(key=lambda x: x["memory_mb"], reverse=True)
            return procs[:75]
        except Exception as e:
            app_logger.error(f"Failed to gather running processes: {e}")
            return []

    def _kill_process(self, pid: int) -> Dict[str, Any]:
        """Terminates a process by PID."""
        try:
            import psutil
            if not pid:
                return {"success": False, "error": "Invalid PID"}
            p = psutil.Process(pid)
            proc_name = p.name()
            p.terminate()
            p.wait(timeout=2.0)
            return {"success": True, "pid": pid, "name": proc_name}
        except Exception as e:
            # Force kill fallback
            try:
                subprocess.Popen(["taskkill", "/F", "/PID", str(pid)], shell=True)
                return {"success": True, "pid": pid, "fallback": True}
            except Exception as e2:
                return {"success": False, "pid": pid, "error": str(e2)}

    def _launch_app(self, command: str):
        """Launches an application or URL."""
        if not command or not command.strip():
            return
        cmd = command.strip()
        app_logger.info(f"🚀 [Launch App] Executing: {cmd}")
        try:
            if cmd.startswith("http://") or cmd.startswith("https://"):
                webbrowser.open(cmd)
            else:
                subprocess.Popen(cmd, shell=True)
        except Exception as e:
            app_logger.error(f"Failed to launch application '{cmd}': {e}")
