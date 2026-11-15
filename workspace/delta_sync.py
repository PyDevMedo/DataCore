import os
import time
import socket
import struct
import hashlib
import threading
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from config import USERS_WORKSPACE_DIR, MASTER_STORAGE_DIR, BUFFER_SIZE, PORT_SYNC
from core.logger import app_logger

# Ignored temporary and system junk files
IGNORED_FILE_NAMES = {
    "desktop.ini", "thumbs.db", ".ds_store", "$recycle.bin"
}

class FileChecksum:
    """Computes fast cryptographic hashes for file verification."""

    @staticmethod
    def compute_hash(path: Path) -> str:
        """Computes Blake2b (extremely fast, multi-GB/s) hash for delta detection."""
        hasher = hashlib.blake2b(digest_size=20)
        try:
            with open(path, "rb") as f:
                while chunk := f.read(128 * 1024):
                    hasher.update(chunk)
            return hasher.hexdigest()
        except Exception:
            return ""


class ManifestEngine:
    """Generates and compares file manifests for instantaneous LAN delta detection."""

    @staticmethod
    def is_ignored(name: str) -> bool:
        low = name.lower()
        if low in IGNORED_FILE_NAMES:
            return True
        if low.startswith(("~$", ".tmp", ".tmp_sync")):
            return True
        if low.endswith((".tmp", ".tmp_sync", ".bak", ".crdownload")):
            return True
        return False

    @staticmethod
    def generate_manifest(root_dir: Path) -> Dict[str, Dict[str, Any]]:
        """Walks root_dir and produces fast lightweight manifest {rel_path: {'size': int, 'mtime': float}}."""
        manifest = {}
        if not root_dir.exists():
            return manifest

        for entry in root_dir.rglob("*"):
            if entry.is_file() and not entry.is_symlink():
                if ManifestEngine.is_ignored(entry.name):
                    continue
                try:
                    rel_path = entry.relative_to(root_dir).as_posix()
                    stat = entry.stat()
                    manifest[rel_path] = {
                        "size": stat.st_size,
                        "mtime": round(stat.st_mtime, 2)
                    }
                except (OSError, PermissionError):
                    continue
        return manifest

    @staticmethod
    def calculate_delta(source_manifest: Dict[str, Dict[str, Any]], 
                        target_manifest: Dict[str, Dict[str, Any]]) -> List[str]:
        """Returns list of relative paths that are in source but missing or modified in target."""
        needed_files = []
        for rel_path, s_meta in source_manifest.items():
            if rel_path not in target_manifest:
                needed_files.append(rel_path)
            else:
                t_meta = target_manifest[rel_path]
                # Compare file size and modification time
                if s_meta["size"] != t_meta["size"] or abs(s_meta["mtime"] - t_meta["mtime"]) > 1.0:
                    needed_files.append(rel_path)
        return needed_files


class DeltaTransferProtocol:
    """Binary wire protocol for low-latency file transmission over Gigabit LAN."""

    # Operation Codes
    OP_MANIFEST_REQ  = 1
    OP_MANIFEST_RESP = 2
    OP_PUSH_FILE     = 3
    OP_PULL_FILE     = 4
    OP_FILE_DATA     = 5
    OP_SYNC_DONE     = 6
    OP_ERROR         = 7

    @staticmethod
    def recv_all(sock: socket.socket, n_bytes: int) -> Optional[bytes]:
        """Reads exactly n_bytes from socket, preventing TCP fragmentation framing desync."""
        data = bytearray()
        while len(data) < n_bytes:
            try:
                packet = sock.recv(n_bytes - len(data))
                if not packet:
                    return None
                data.extend(packet)
            except (socket.timeout, ConnectionResetError, OSError):
                return None
        return bytes(data)

    @staticmethod
    def send_raw_bytes(sock: socket.socket, data: bytes):
        sock.sendall(struct.pack("!I", len(data)) + data)

    @staticmethod
    def recv_raw_bytes(sock: socket.socket) -> Optional[bytes]:
        try:
            raw_len = DeltaTransferProtocol.recv_all(sock, 4)
            if not raw_len or len(raw_len) < 4:
                return None
            length = struct.unpack("!I", raw_len)[0]
            return DeltaTransferProtocol.recv_all(sock, length)
        except Exception:
            return None

    @staticmethod
    def send_file(sock: socket.socket, file_path: Path, rel_path: str):
        """Streams a single file with exact modification timestamp preserved."""
        stat = file_path.stat()
        file_size = stat.st_size
        file_mtime = float(stat.st_mtime)
        rel_bytes = rel_path.encode("utf-8")
        
        # Header: [OpCode(1B)] + [RelPathLen(2B)] + [RelPath] + [FileSize(8B)] + [MTime(8B - double)]
        header = struct.pack("!BH", DeltaTransferProtocol.OP_FILE_DATA, len(rel_bytes)) + rel_bytes + struct.pack("!Qd", file_size, file_mtime)
        sock.sendall(header)

        # Transmit file chunks
        with open(file_path, "rb") as f:
            while chunk := f.read(BUFFER_SIZE):
                sock.sendall(chunk)

    @staticmethod
    def receive_file(sock: socket.socket, target_base_dir: Path) -> Optional[Path]:
        """Receives a chunked file stream, writes atomically, and restores original file mtime."""
        try:
            # Read RelPathLen
            # Read RelPathLen (2B)
            raw_header = DeltaTransferProtocol.recv_all(sock, 2)
            if not raw_header or len(raw_header) < 2:
                return None
            rel_len = struct.unpack("!H", raw_header)[0]
            rel_bytes = DeltaTransferProtocol.recv_all(sock, rel_len)
            if not rel_bytes or len(rel_bytes) < rel_len:
                return None
            rel_path = rel_bytes.decode("utf-8")

            # Read FileSize (8B) and MTime (8B)
            raw_meta = DeltaTransferProtocol.recv_all(sock, 16)
            if not raw_meta or len(raw_meta) < 16:
                return None
            file_size, file_mtime = struct.unpack("!Qd", raw_meta)
            dest_path = target_base_dir / rel_path
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = dest_path.with_suffix(".tmp_sync")

            bytes_received = 0
            with open(tmp_path, "wb") as f:
                while bytes_received < file_size:
                    chunk = sock.recv(min(file_size - bytes_received, BUFFER_SIZE))
                    if not chunk:
                        break
                    f.write(chunk)
                    bytes_received += len(chunk)

            if bytes_received == file_size:
                if dest_path.exists():
                    try:
                        dest_path.unlink()
                    except Exception:
                        pass
                tmp_path.rename(dest_path)
                try:
                    os.utime(dest_path, (file_mtime, file_mtime))
                except Exception:
                    pass
                return dest_path
            else:
                if tmp_path.exists():
                    tmp_path.unlink()
                return None
        except Exception as e:
            app_logger.error(f"Error receiving file: {e}")
            return None


class MasterSyncServer:
    """Runs on Master Node: Serves user vaults and sync requests."""

    def __init__(self, host: str = "0.0.0.0", port: int = PORT_SYNC):
        self.host = host
        self.port = port
        self.server_sock = None
        self.is_running = False
        self._thread = None

    def start(self):
        self.is_running = True
        self._thread = threading.Thread(target=self._run_server, daemon=True, name="MasterSyncServer")
        self._thread.start()
        app_logger.info(f"Master LAN Delta Sync Server listening on {self.host}:{self.port}")

    def stop(self):
        self.is_running = False
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass

    def _run_server(self):
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        self.server_sock.listen(25)

        while self.is_running:
            try:
                client_sock, addr = self.server_sock.accept()
                threading.Thread(target=self._handle_client, args=(client_sock, addr), daemon=True).start()
            except Exception:
                break

    def _handle_client(self, sock: socket.socket, addr):
        import json
        try:
            req_data = DeltaTransferProtocol.recv_raw_bytes(sock)
            if not req_data:
                sock.close()
                return

            req = json.loads(req_data.decode("utf-8"))
            op = req.get("op")
            username = req.get("username")
            user_vault = MASTER_STORAGE_DIR / username
            user_vault.mkdir(parents=True, exist_ok=True)

            if op == "GET_MANIFEST":
                manifest = ManifestEngine.generate_manifest(user_vault)
                DeltaTransferProtocol.send_raw_bytes(sock, json.dumps(manifest).encode("utf-8"))

            elif op == "PULL_FILES":
                files = req.get("files", [])
                for rel in files:
                    file_path = user_vault / rel
                    if file_path.exists() and file_path.is_file():
                        DeltaTransferProtocol.send_file(sock, file_path, rel)
                # Send Done byte
                sock.sendall(struct.pack("!B", DeltaTransferProtocol.OP_SYNC_DONE))

            elif op == "PUSH_FILES":
                count = req.get("count", 0)
                for _ in range(count):
                    raw_op = sock.recv(1)
                    if not raw_op:
                        break
                    op_code = struct.unpack("!B", raw_op)[0]
                    if op_code == DeltaTransferProtocol.OP_FILE_DATA:
                        DeltaTransferProtocol.receive_file(sock, user_vault)
                    elif op_code == DeltaTransferProtocol.OP_SYNC_DONE:
                        break
                DeltaTransferProtocol.send_raw_bytes(sock, b'{"status":"OK"}')

        except Exception as e:
            app_logger.error(f"[MasterSyncServer] Error handling client {addr}: {e}")
        finally:
            try:
                sock.close()
            except Exception:
                pass


class ClientSyncEngine:
    """Runs on Client Workstations: Pulls roaming user data on login, pushes delta on logout."""

    def __init__(self, master_ip: str, port: int = PORT_SYNC):
        self.master_ip = master_ip
        self.port = port

    def pull_user_workspace(self, username: str) -> bool:
        """Pulls updated/missing files from Master Vault to Client local workspace."""
        import json
        local_user_dir = USERS_WORKSPACE_DIR / username
        local_user_dir.mkdir(parents=True, exist_ok=True)

        app_logger.info(f"[Sync] Checking delta from Master for user '{username}'...")
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((self.master_ip, self.port))

            # 1. Request Master's Manifest
            req = {"op": "GET_MANIFEST", "username": username}
            DeltaTransferProtocol.send_raw_bytes(sock, json.dumps(req).encode("utf-8"))
            
            resp = DeltaTransferProtocol.recv_raw_bytes(sock)
            if not resp:
                sock.close()
                return False
            master_manifest = json.loads(resp.decode("utf-8"))

            # 2. Generate Local Manifest
            local_manifest = ManifestEngine.generate_manifest(local_user_dir)

            # 3. Calculate delta
            needed_files = ManifestEngine.calculate_delta(master_manifest, local_manifest)
            app_logger.info(f"[Sync] {len(needed_files)} files require downloading for '{username}'.")

            if not needed_files:
                sock.close()
                return True

            # 4. Request PULL
            sock.close()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10.0)
            sock.connect((self.master_ip, self.port))
            pull_req = {"op": "PULL_FILES", "username": username, "files": needed_files}
            DeltaTransferProtocol.send_raw_bytes(sock, json.dumps(pull_req).encode("utf-8"))

            while True:
                raw_op = sock.recv(1)
                if not raw_op:
                    break
                op_code = struct.unpack("!B", raw_op)[0]
                if op_code == DeltaTransferProtocol.OP_SYNC_DONE:
                    break
                elif op_code == DeltaTransferProtocol.OP_FILE_DATA:
                    DeltaTransferProtocol.receive_file(sock, local_user_dir)

            sock.close()
            app_logger.info(f"[Sync] User '{username}' workspace download completed.")
            return True
        except Exception as e:
            app_logger.error(f"[Sync] Failed to pull workspace for {username}: {e}")
            return False

    def push_user_workspace(self, username: str) -> bool:
        """Pushes locally modified/created files to Master Vault."""
        import json
        local_user_dir = USERS_WORKSPACE_DIR / username
        if not local_user_dir.exists():
            return True

        app_logger.info(f"[Sync] Pushing local delta to Master Vault for '{username}'...")
        try:
            # 1. Get Master manifest to determine what changed
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((self.master_ip, self.port))

            req = {"op": "GET_MANIFEST", "username": username}
            DeltaTransferProtocol.send_raw_bytes(sock, json.dumps(req).encode("utf-8"))
            
            resp = DeltaTransferProtocol.recv_raw_bytes(sock)
            if not resp:
                sock.close()
                return False
            master_manifest = json.loads(resp.decode("utf-8"))
            sock.close()

            # 2. Local manifest
            local_manifest = ManifestEngine.generate_manifest(local_user_dir)
            files_to_push = ManifestEngine.calculate_delta(local_manifest, master_manifest)
            app_logger.info(f"[Sync] {len(files_to_push)} files modified locally to upload.")

            # Filter readable files to avoid crashes from applications holding lock
            readable_files = []
            for rel in files_to_push:
                f_path = local_user_dir / rel
                if f_path.exists() and f_path.is_file():
                    try:
                        with open(f_path, "rb") as test_f:
                            pass
                        readable_files.append(rel)
                    except (PermissionError, OSError) as e:
                        app_logger.warning(f"[Sync] File locked by another process, skipping: {rel} ({e})")

            if not readable_files:
                return True

            # 3. Connect and send files
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(15.0)
            sock.connect((self.master_ip, self.port))
            push_req = {"op": "PUSH_FILES", "username": username, "count": len(readable_files)}
            DeltaTransferProtocol.send_raw_bytes(sock, json.dumps(push_req).encode("utf-8"))

            for rel in readable_files:
                f_path = local_user_dir / rel
                if f_path.exists() and f_path.is_file():
                    DeltaTransferProtocol.send_file(sock, f_path, rel)

            sock.sendall(struct.pack("!B", DeltaTransferProtocol.OP_SYNC_DONE))
            sock.close()
            app_logger.info(f"[Sync] Successfully backed up '{username}' to Master Vault.")
            return True
        except Exception as e:
            app_logger.error(f"[Sync] Failed to push workspace for {username}: {e}")
            return False
