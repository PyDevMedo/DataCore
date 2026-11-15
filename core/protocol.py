import json
import struct
import socket
from typing import Optional, Dict, Any

# Protocol Command Identifiers
CMD_HEARTBEAT           = "HEARTBEAT"
CMD_LOGIN_REQ           = "LOGIN_REQ"
CMD_LOGIN_RESP          = "LOGIN_RESP"
CMD_CHANGE_PWD_REQ      = "CHANGE_PWD_REQ"
CMD_CHANGE_PWD_RESP     = "CHANGE_PWD_RESP"
CMD_PWD_CHANGED_ALERT   = "PWD_CHANGED_ALERT"
CMD_SYNC_MANIFEST_REQ   = "SYNC_MANIFEST_REQ"
CMD_SYNC_MANIFEST_RESP  = "SYNC_MANIFEST_RESP"
CMD_SYNC_PULL_FILE      = "SYNC_PULL_FILE"
CMD_SYNC_PUSH_FILE      = "SYNC_PUSH_FILE"
CMD_REMOTE_LOCK         = "REMOTE_LOCK"
CMD_REMOTE_UNLOCK       = "REMOTE_UNLOCK"
CMD_REMOTE_LOGOUT       = "REMOTE_LOGOUT"
CMD_REMOTE_INPUT        = "REMOTE_INPUT"
CMD_SCREEN_STREAM_START = "SCREEN_STREAM_START"
CMD_SCREEN_STREAM_STOP  = "SCREEN_STREAM_STOP"
CMD_BROADCAST_ANNOUNCEMENT = "BROADCAST_ANNOUNCEMENT"
CMD_POWER_ACTION           = "POWER_ACTION"
CMD_TEACHER_BROADCAST_START= "TEACHER_BROADCAST_START"
CMD_TEACHER_BROADCAST_STOP = "TEACHER_BROADCAST_STOP"
CMD_REMOTE_INSTALL         = "REMOTE_INSTALL"
CMD_RAISE_HAND             = "RAISE_HAND"
CMD_CHAT_MSG               = "CHAT_MSG"
CMD_USB_LOCK               = "USB_LOCK"
CMD_PROCESS_LIST_REQ       = "PROCESS_LIST_REQ"
CMD_PROCESS_LIST_RESP      = "PROCESS_LIST_RESP"
CMD_PROCESS_KILL_REQ       = "PROCESS_KILL_REQ"
CMD_PROCESS_KILL_RESP      = "PROCESS_KILL_RESP"
CMD_LAUNCH_APP             = "LAUNCH_APP"

# Status Constants
STATUS_SUCCESS = "SUCCESS"
STATUS_ERROR   = "ERROR"

class NetworkMessage:
    """Standard framed TCP message parser and serializer.
    Format: [4 Bytes Big-Endian Length] + [UTF-8 JSON Payload]
    """

    @staticmethod
    def pack(command: str, payload: Optional[Dict[str, Any]] = None, status: str = STATUS_SUCCESS, error: str = "") -> bytes:
        data = {
            "cmd": command,
            "status": status,
            "error": error,
            "data": payload or {}
        }
        encoded = json.dumps(data, ensure_ascii=False).encode("utf-8")
        header = struct.pack("!I", len(encoded))
        return header + encoded

    @staticmethod
    def read_message(sock: socket.socket) -> Optional[Dict[str, Any]]:
        """Reads exactly one complete framed message from socket."""
        try:
            # Read 4-byte header
            raw_len = NetworkMessage._recv_all(sock, 4)
            if not raw_len:
                return None
            msg_len = struct.unpack("!I", raw_len)[0]
            
            # Sanity limit: max 32 MB for json payload
            if msg_len > 32 * 1024 * 1024:
                raise ValueError(f"Payload size exceeded limit: {msg_len}")

            raw_payload = NetworkMessage._recv_all(sock, msg_len)
            if not raw_payload:
                return None

            return json.loads(raw_payload.decode("utf-8"))
        except (socket.timeout, ConnectionResetError, BrokenPipeError):
            return None
        except Exception:
            return None

    @staticmethod
    def _recv_all(sock: socket.socket, n_bytes: int) -> Optional[bytes]:
        data = bytearray()
        while len(data) < n_bytes:
            packet = sock.recv(n_bytes - len(data))
            if not packet:
                return None
            data.extend(packet)
        return bytes(data)
