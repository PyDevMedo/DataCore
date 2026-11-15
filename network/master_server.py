import json
import time
import socket
import select
import threading
from datetime import datetime
from typing import Dict, Any, Optional, Callable, List
from config import PORT_CONTROL, PORT_STREAM, PORT_BROADCAST
from core.database import db
from core.protocol import (
    NetworkMessage, STATUS_SUCCESS, STATUS_ERROR,
    CMD_HEARTBEAT, CMD_LOGIN_REQ, CMD_LOGIN_RESP,
    CMD_CHANGE_PWD_REQ, CMD_CHANGE_PWD_RESP, CMD_PWD_CHANGED_ALERT,
    CMD_REMOTE_LOCK, CMD_REMOTE_LOGOUT, CMD_REMOTE_INPUT,
    CMD_SCREEN_STREAM_START, CMD_SCREEN_STREAM_STOP,
    CMD_RAISE_HAND, CMD_CHAT_MSG, CMD_USB_LOCK,
    CMD_PROCESS_LIST_REQ, CMD_PROCESS_LIST_RESP,
    CMD_PROCESS_KILL_REQ, CMD_PROCESS_KILL_RESP,
    CMD_LAUNCH_APP
)
from core.logger import app_logger
from network.screen_capture import ScreenCaptureEngine

class MasterControlServer:
    """Multi-threaded LAN Control Server running on the Master Node.
    
    Handles Workstation Authentication, Real-Time '0000' Password Change Alerts,
    Heartbeats, and Administrative Remote Actions.
    """

    def __init__(self, host: str = "0.0.0.0", port: int = PORT_CONTROL):
        self.host = host
        self.port = port
        self.server_sock = None
        self.is_running = False
        self._thread = None
        
        # In-memory tracking of active clients: {pc_name: {"sock": socket, "ip": str, "last_seen": float, "user": str, "status": str}}
        self.active_clients: Dict[str, Dict[str, Any]] = {}
        self.hand_raises: Dict[str, Dict[str, Any]] = {}
        self.chat_history: List[Dict[str, Any]] = []
        self._clients_lock = threading.Lock()

        # UI Callbacks
        self.on_client_update_callbacks: List[Callable] = []
        self.on_password_alert_callbacks: List[Callable] = []
        self.on_activity_log_callbacks: List[Callable] = []
        self.on_hand_raise_callbacks: List[Callable] = []
        self.on_chat_callbacks: List[Callable] = []
        self.process_list_callbacks: Dict[str, Callable] = {}
        self.process_kill_callbacks: Dict[str, Callable] = {}

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run_server, daemon=True, name="MasterControlServer")
        self._thread.start()
        app_logger.info(f"Master Control Server running on {self.host}:{self.port}")

    def stop(self):
        self.is_running = False
        with self._clients_lock:
            for info in self.active_clients.values():
                try:
                    info["sock"].close()
                except Exception:
                    pass
            self.active_clients.clear()

        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass

    def register_client_update_callback(self, cb: Callable):
        self.on_client_update_callbacks.append(cb)

    def register_password_alert_callback(self, cb: Callable):
        self.on_password_alert_callbacks.append(cb)

    def register_activity_log_callback(self, cb: Callable):
        self.on_activity_log_callbacks.append(cb)

    def register_hand_raise_callback(self, cb: Callable):
        self.on_hand_raise_callbacks.append(cb)

    def register_chat_callback(self, cb: Callable):
        self.on_chat_callbacks.append(cb)

    def _notify_hand_raise(self, pc_name: str, user: str, raised: bool):
        for cb in self.on_hand_raise_callbacks:
            try:
                cb(pc_name, user, raised)
            except Exception as e:
                app_logger.error(f"Hand raise callback error: {e}")

    def _notify_chat(self, chat_data: Dict[str, Any]):
        for cb in self.on_chat_callbacks:
            try:
                cb(chat_data)
            except Exception as e:
                app_logger.error(f"Chat callback error: {e}")

    def _notify_client_update(self):
        for cb in self.on_client_update_callbacks:
            try:
                cb()
            except Exception as e:
                app_logger.error(f"Callback error: {e}")

    def _notify_password_alert(self, alert_data: Dict[str, Any]):
        for cb in self.on_password_alert_callbacks:
            try:
                cb(alert_data)
            except Exception as e:
                app_logger.error(f"Password alert callback error: {e}")

    def _notify_activity(self, log_entry: Dict[str, Any]):
        for cb in self.on_activity_log_callbacks:
            try:
                cb(log_entry)
            except Exception as e:
                app_logger.error(f"Activity callback error: {e}")

    def _run_server(self):
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        self.server_sock.listen(30)

        while self.is_running:
            try:
                client_sock, addr = self.server_sock.accept()
                threading.Thread(target=self._handle_client_connection, args=(client_sock, addr), daemon=True).start()
            except Exception:
                break

    def _handle_client_connection(self, sock: socket.socket, addr):
        client_ip = addr[0]
        pc_name = "Unknown"

        try:
            while self.is_running:
                msg = NetworkMessage.read_message(sock)
                if not msg:
                    break

                cmd = msg.get("cmd")
                data = msg.get("data", {})

                if cmd == CMD_HEARTBEAT:
                    pc_name = data.get("pc_name", pc_name)
                    current_user = data.get("current_user")
                    status = data.get("status", "ONLINE")

                    # Upsert DB
                    db.register_or_heartbeat_node(pc_name, client_ip, current_user, status)

                    with self._clients_lock:
                        self.active_clients[pc_name] = {
                            "sock": sock,
                            "ip": client_ip,
                            "last_seen": time.time(),
                            "user": current_user,
                            "status": status,
                            "pc_name": pc_name
                        }

                    resp = NetworkMessage.pack(CMD_HEARTBEAT, {"ack": True})
                    sock.sendall(resp)
                    self._notify_client_update()

                elif cmd == CMD_LOGIN_REQ:
                    username = data.get("username", "").strip()
                    password = data.get("password", "")
                    pc_name = data.get("pc_name", pc_name)

                    # Special rule for fallback user '1':
                    # Only allowed if there are NO real registered users in the system!
                    if username == "1":
                        real_count = db.count_registered_users()
                        if real_count > 0:
                            db.log_activity("LOGIN_BLOCKED", "1", pc_name, client_ip, "Guest user 1 blocked because registered users exist.")
                            sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, {}, STATUS_ERROR, "تم تعطيل حساب التجربة (1) لوجود مستخدمين مسجلين في النظام. يرجى تسجيل الدخول بحسابك الشخصي."))
                            continue
                        if password not in ("1", "0000"):
                            sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, {}, STATUS_ERROR, "كلمة المرور غير صحيحة."))
                            continue

                        db.update_last_login("1")
                        db.register_or_heartbeat_node(pc_name, client_ip, "1", "ACTIVE")
                        db.log_activity("LOGIN", "1", pc_name, client_ip, "Fallback user '1' logged in (ephemeral).")
                        resp_data = {
                            "username": "1",
                            "is_default_password": False,
                            "storage_quota_mb": 1024,
                            "storage_used_bytes": 0
                        }
                        sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, resp_data, STATUS_SUCCESS))
                        self._notify_client_update()
                        continue

                    user_record = db.get_user(username)
                    if not user_record or not user_record.get("is_active"):
                        db.log_activity("LOGIN_FAILED", username, pc_name, client_ip, "Username not registered.")
                        sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, {}, STATUS_ERROR, "اسم المستخدم غير مسجل في النظام. تواصل مع المسؤول."))
                    elif not CredentialManager.verify_password(password, user_record["password_hash"], user_record["salt"]):
                        db.log_activity("LOGIN_FAILED", username, pc_name, client_ip, "Incorrect password.")
                        sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, {}, STATUS_ERROR, "كلمة المرور غير صحيحة."))
                    else:
                        user = user_record
                        db.update_last_login(username)
                        db.register_or_heartbeat_node(pc_name, client_ip, username, "ACTIVE")
                        db.log_activity("LOGIN", username, pc_name, client_ip, f"User '{username}' logged in successfully.")

                        resp_data = {
                            "username": user["username"],
                            "is_default_password": bool(user["is_default_password"]),
                            "storage_quota_mb": user["storage_quota_mb"],
                            "storage_used_bytes": user["storage_used_bytes"]
                        }
                        sock.sendall(NetworkMessage.pack(CMD_LOGIN_RESP, resp_data, STATUS_SUCCESS))
                        self._notify_client_update()

                elif cmd == CMD_CHANGE_PWD_REQ:
                    # User was at default '0000', changing to new password
                    username = data.get("username", "").strip()
                    new_pwd = data.get("new_password", "")
                    pc_name = data.get("pc_name", pc_name)
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    if not new_pwd or len(new_pwd) < 4:
                        sock.sendall(NetworkMessage.pack(CMD_CHANGE_PWD_RESP, {}, STATUS_ERROR, "Password must be at least 4 characters."))
                        continue

                    # Update database (clears default flag, sets current_password plaintext mirror)
                    success = db.update_password(username, new_pwd, pc_name, client_ip)
                    if success:
                        sock.sendall(NetworkMessage.pack(CMD_CHANGE_PWD_RESP, {"message": "Password updated successfully."}, STATUS_SUCCESS))

                        # REAL-TIME MASTER NOTIFICATION OF NEW PASSWORD
                        alert_info = {
                            "username": username,
                            "new_password": new_pwd,
                            "pc_name": pc_name,
                            "ip": client_ip,
                            "timestamp": now_str
                        }
                        app_logger.warning(f"🚨 [CREDENTIAL ALERT] User '{username}' set new password: '{new_pwd}' on {pc_name} ({client_ip})")
                        self._notify_password_alert(alert_info)
                        self._notify_client_update()
                    else:
                        sock.sendall(NetworkMessage.pack(CMD_CHANGE_PWD_RESP, {}, STATUS_ERROR, "Failed to update password."))

                elif cmd == CMD_RAISE_HAND:
                    raised = bool(data.get("raised", True))
                    uname = data.get("user") or self.active_clients.get(pc_name, {}).get("user", "مستخدم")
                    now_str = datetime.now().strftime("%H:%M:%S")
                    if raised:
                        self.hand_raises[pc_name] = {
                            "pc_name": pc_name,
                            "user": uname,
                            "time": now_str
                        }
                        db.log_activity("HELP_REQUEST", uname, pc_name, client_ip, f"طلب مساعدة: المستخدم '{uname}' على الجهاز {pc_name}")
                    else:
                        self.hand_raises.pop(pc_name, None)
                    self._notify_hand_raise(pc_name, uname, raised)
                    self._notify_client_update()

                elif cmd == CMD_CHAT_MSG:
                    # Incoming message from student workstation
                    chat_packet = {
                        "sender": data.get("sender", pc_name),
                        "user": data.get("user", ""),
                        "pc_name": pc_name,
                        "ip": client_ip,
                        "target": data.get("target", "ALL"),
                        "message": data.get("message", ""),
                        "time": datetime.now().strftime("%H:%M:%S"),
                        "from_admin": False
                    }
                    self.chat_history.append(chat_packet)
                    db.log_activity("CHAT", chat_packet["user"] or pc_name, pc_name, client_ip, f"رسالة شات: {chat_packet['message'][:30]}")
                    self._notify_chat(chat_packet)

                elif cmd == CMD_PROCESS_LIST_RESP:
                    procs = data.get("processes", [])
                    cb = self.process_list_callbacks.pop(pc_name, None)
                    if cb:
                        try:
                            cb(procs)
                        except Exception as e:
                            app_logger.error(f"Process list callback error: {e}")

                elif cmd == CMD_PROCESS_KILL_RESP:
                    cb = self.process_kill_callbacks.pop(pc_name, None)
                    if cb:
                        try:
                            cb(data)
                        except Exception as e:
                            app_logger.error(f"Process kill callback error: {e}")

        except Exception as e:
            app_logger.debug(f"Connection ended for {pc_name} ({client_ip}): {e}")
        finally:
            with self._clients_lock:
                if pc_name in self.active_clients:
                    del self.active_clients[pc_name]
            self.hand_raises.pop(pc_name, None)
            db.register_or_heartbeat_node(pc_name, client_ip, None, "OFFLINE")
            try:
                sock.close()
            except Exception:
                pass
            self._notify_client_update()

    def send_command(self, pc_name: str, command: str, payload: Optional[Dict[str, Any]] = None) -> bool:
        """Sends an administrative command to a specific connected client workstation."""
        with self._clients_lock:
            client_info = self.active_clients.get(pc_name)
            if not client_info:
                # Case-insensitive search fallback
                for k, v in self.active_clients.items():
                    if k.lower() == pc_name.lower():
                        client_info = v
                        break
            if not client_info:
                app_logger.warning(f"send_command failed: Station '{pc_name}' not in active clients ({list(self.active_clients.keys())})")
                return False
            sock = client_info["sock"]

        try:
            msg = NetworkMessage.pack(command, payload or {})
            sock.sendall(msg)
            return True
        except Exception as e:
            app_logger.error(f"Failed to send command {command} to {pc_name}: {e}")
            return False

    def broadcast_command(self, command: str, payload: Optional[Dict[str, Any]] = None):
        """Broadcasts a command to all connected workstations."""
        with self._clients_lock:
            targets = list(self.active_clients.items())

        for name, info in targets:
            try:
                msg = NetworkMessage.pack(command, payload or {})
                info["sock"].sendall(msg)
            except Exception:
                pass

    def lower_hand(self, pc_name: str) -> bool:
        """Clears raised hand status for a workstation and notifies it."""
        self.hand_raises.pop(pc_name, None)
        success = self.send_command(pc_name, CMD_RAISE_HAND, {"raised": False})
        self._notify_hand_raise(pc_name, "", False)
        self._notify_client_update()
        return success

    def send_chat(self, target_pc: str, message: str, sender: str = "المدير") -> bool:
        """Sends a direct or broadcast chat message."""
        payload = {
            "sender": sender,
            "target": target_pc,
            "message": message,
            "time": datetime.now().strftime("%H:%M:%S"),
            "from_admin": True
        }
        self.chat_history.append(payload)
        if target_pc.upper() == "ALL":
            self.broadcast_command(CMD_CHAT_MSG, payload)
            return True
        else:
            return self.send_command(target_pc, CMD_CHAT_MSG, payload)

    def request_process_list(self, pc_name: str, callback: Callable) -> bool:
        """Requests real-time process list from workstation."""
        self.process_list_callbacks[pc_name] = callback
        return self.send_command(pc_name, CMD_PROCESS_LIST_REQ)

    def kill_process(self, pc_name: str, pid: int, proc_name: str = "", callback: Optional[Callable] = None) -> bool:
        """Instructs workstation to terminate a specific process."""
        if callback:
            self.process_kill_callbacks[pc_name] = callback
        return self.send_command(pc_name, CMD_PROCESS_KILL_REQ, {"pid": pid, "name": proc_name})

    def set_usb_lock(self, pc_name: str, lock: bool) -> bool:
        """Sets USB port block status on a specific workstation."""
        action = "lock" if lock else "unlock"
        return self.send_command(pc_name, CMD_USB_LOCK, {"action": action})

    def broadcast_usb_lock(self, lock: bool):
        """Broadcasts USB port block status to all workstations."""
        action = "lock" if lock else "unlock"
        self.broadcast_command(CMD_USB_LOCK, {"action": action})

    def launch_app(self, pc_name: str, command: str) -> bool:
        """Instructs a workstation to launch an application."""
        return self.send_command(pc_name, CMD_LAUNCH_APP, {"command": command})

    def broadcast_launch_app(self, command: str):
        """Instructs all workstations to launch an application simultaneously."""
        self.broadcast_command(CMD_LAUNCH_APP, {"command": command})


class MasterStreamReceiver:
    """Receives live screen frames and thumbnails from connected workstations."""

    def __init__(self, host: str = "0.0.0.0", port: int = PORT_STREAM):
        self.host = host
        self.port = port
        self.server_sock = None
        self.is_running = False
        self._thread = None
        self.latest_frames: Dict[str, bytes] = {}  # {pc_name: jpeg_bytes}
        self.frame_callbacks: List[Callable] = []

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="MasterStreamReceiver")
        self._thread.start()
        app_logger.info(f"Master Screen Stream Receiver running on {self.host}:{self.port}")

    def stop(self):
        self.is_running = False
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass

    def register_frame_callback(self, cb: Callable):
        self.frame_callbacks.append(cb)

    def _run(self):
        import struct
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        self.server_sock.listen(30)

        while self.is_running:
            try:
                sock, _ = self.server_sock.accept()
                threading.Thread(target=self._handle_stream, args=(sock,), daemon=True).start()
            except Exception:
                break

    def _handle_stream(self, sock: socket.socket):
        import struct
        try:
            while self.is_running:
                # Format: [PC_Name_Len(2B)] + [PC_Name] + [Frame_Len(4B)] + [JPEG Bytes]
                raw_name_len = sock.recv(2)
                if not raw_name_len:
                    break
                name_len = struct.unpack("!H", raw_name_len)[0]
                pc_name = sock.recv(name_len).decode("utf-8")

                raw_frame_len = sock.recv(4)
                if not raw_frame_len:
                    break
                frame_len = struct.unpack("!I", raw_frame_len)[0]

                buffer = bytearray()
                while len(buffer) < frame_len:
                    chunk = sock.recv(min(frame_len - len(buffer), 64 * 1024))
                    if not chunk:
                        break
                    buffer.extend(chunk)

                if len(buffer) == frame_len:
                    self.latest_frames[pc_name] = bytes(buffer)
                    for cb in self.frame_callbacks:
                        try:
                            cb(pc_name, self.latest_frames[pc_name])
                        except Exception:
                            pass
        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass


class TeacherScreenBroadcaster:
    """Streams the Teacher / Master screen live to all connected student workstations on LAN."""

    def __init__(self, port: int = PORT_BROADCAST):
        self.port = port
        self.server_sock: Optional[socket.socket] = None
        self.is_broadcasting = False
        self.active_viewers: List[socket.socket] = []
        self._lock = threading.Lock()
        self._accept_thread: Optional[threading.Thread] = None
        self._capture_thread: Optional[threading.Thread] = None
        self.screen_engine = ScreenCaptureEngine(default_quality=65)

    def start_broadcast(self):
        if self.is_broadcasting:
            return
        self.is_broadcasting = True
        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_sock.bind(("0.0.0.0", self.port))
            self.server_sock.listen(35)
            self.server_sock.settimeout(1.0)
        except Exception as e:
            app_logger.error(f"Could not bind Teacher Broadcast server on port {self.port}: {e}")
            self.is_broadcasting = False
            return

        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True, name="TeacherBroadcastAccept")
        self._accept_thread.start()

        self._capture_thread = threading.Thread(target=self._capture_and_stream_loop, daemon=True, name="TeacherBroadcastStream")
        self._capture_thread.start()
        app_logger.info(f"Teacher Screen Broadcaster active on port {self.port}")

    def stop_broadcast(self):
        self.is_broadcasting = False
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass
            self.server_sock = None

        with self._lock:
            for s in self.active_viewers:
                try:
                    s.close()
                except Exception:
                    pass
            self.active_viewers.clear()
        app_logger.info("Teacher Screen Broadcaster stopped.")

    def _accept_loop(self):
        while self.is_broadcasting and self.server_sock:
            try:
                sock, addr = self.server_sock.accept()
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with self._lock:
                    self.active_viewers.append(sock)
                app_logger.info(f"Student viewer connected to Teacher Broadcast: {addr[0]}")
            except socket.timeout:
                continue
            except Exception:
                break

    def _capture_and_stream_loop(self):
        import struct
        while self.is_broadcasting:
            with self._lock:
                has_viewers = len(self.active_viewers) > 0

            if not has_viewers:
                time.sleep(0.15)
                continue

            try:
                frame_bytes = self.screen_engine.capture_frame(max_width=1366, quality=65)
                if frame_bytes:
                    packet = struct.pack("!I", len(frame_bytes)) + frame_bytes
                    dead = []
                    with self._lock:
                        for s in self.active_viewers:
                            try:
                                s.sendall(packet)
                            except Exception:
                                dead.append(s)

                        for s in dead:
                            if s in self.active_viewers:
                                self.active_viewers.remove(s)
                            try:
                                s.close()
                            except Exception:
                                pass
            except Exception as e:
                app_logger.debug(f"Teacher broadcast frame capture error: {e}")

            time.sleep(0.06)  # ~16 FPS smooth real-time stream


# Master Server Instances
master_control = MasterControlServer()
master_stream = MasterStreamReceiver()
teacher_broadcaster = TeacherScreenBroadcaster()
