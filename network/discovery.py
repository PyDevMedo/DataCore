import os
import sys
import json
import time
import socket
import threading
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor

from config import PORT_DISCOVERY, PORT_CONTROL, PORT_SYNC, PORT_STREAM
from core.logger import app_logger

def get_local_ip() -> str:
    """Returns the primary LAN IPv4 address of this machine."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip

def get_broadcast_targets() -> List[str]:
    """Returns all IPv4 broadcast targets including 255.255.255.255 and subnet directed broadcasts."""
    targets = {'255.255.255.255', '<broadcast>', '127.0.0.1'}
    try:
        host = socket.gethostname()
        for ip in socket.gethostbyname_ex(host)[2]:
            parts = ip.split('.')
            if len(parts) == 4 and parts[0] != '127':
                targets.add('.'.join(parts[:3]) + '.255')
    except Exception:
        pass
    primary = get_local_ip()
    parts = primary.split('.')
    if len(parts) == 4 and parts[0] != '127':
        targets.add('.'.join(parts[:3]) + '.255')
    return list(targets)


class MasterDiscoveryBeacon:
    """Broadcasts and responds to UDP discovery probes on the LAN.
    
    Allows any client workstation in the lab to discover this Master automatically.
    """

    def __init__(self, master_name: Optional[str] = None):
        self.master_name = master_name or socket.gethostname()
        self.is_running = False
        self._thread: Optional[threading.Thread] = None
        self._sock: Optional[socket.socket] = None

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run_beacon, daemon=True, name="MasterBeacon")
        self._thread.start()
        app_logger.info(f"Master Discovery Beacon started on UDP port {PORT_DISCOVERY}.")

    def stop(self):
        self.is_running = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass

    def _run_beacon(self):
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._sock.bind(('', PORT_DISCOVERY))
            self._sock.settimeout(1.0)
        except Exception as e:
            app_logger.warning(f"Could not bind UDP beacon on port {PORT_DISCOVERY}: {e}")
            return

        local_ip = get_local_ip()
        app_logger.info(f"Master Beacon active at {local_ip}:{PORT_DISCOVERY}")

        # Periodic proactive broadcast announcement thread (every 2.5 seconds)
        def _periodic_announce():
            while self.is_running:
                try:
                    resp = {
                        "service": "DataCore_Master",
                        "name": self.master_name,
                        "ip": local_ip,
                        "control_port": PORT_CONTROL,
                        "sync_port": PORT_SYNC,
                        "stream_port": PORT_STREAM
                    }
                    resp_bytes = json.dumps(resp).encode("utf-8")
                    for target in get_broadcast_targets():
                        try:
                            self._sock.sendto(resp_bytes, (target, PORT_DISCOVERY))
                        except Exception:
                            pass
                except Exception:
                    pass
                time.sleep(2.5)

        threading.Thread(target=_periodic_announce, daemon=True, name="BeaconAnnounce").start()

        while self.is_running:
            try:
                data, addr = self._sock.recvfrom(1024)
                if not data:
                    continue

                try:
                    req = json.loads(data.decode("utf-8", errors="ignore"))
                except Exception:
                    req = {}

                if req.get("cmd") == "DISCOVER_DATACORE_MASTERS":
                    resp = {
                        "service": "DataCore_Master",
                        "name": self.master_name,
                        "ip": local_ip,
                        "control_port": PORT_CONTROL,
                        "sync_port": PORT_SYNC,
                        "stream_port": PORT_STREAM
                    }
                    resp_bytes = json.dumps(resp).encode("utf-8")
                    self._sock.sendto(resp_bytes, addr)
                    app_logger.debug(f"Responded to discovery probe from {addr[0]}")

            except socket.timeout:
                continue
            except Exception as e:
                if self.is_running:
                    app_logger.debug(f"Beacon socket error: {e}")
                time.sleep(0.5)


class LANScanner:
    """Fast auto-discovery engine that scans LAN to detect all active Master nodes."""

    @staticmethod
    def scan_for_masters(timeout: float = 2.5) -> List[Dict[str, str]]:
        """Scans LAN using UDP broadcast, with fast multi-threaded subnet TCP sweep fallback."""
        discovered = {}

        # 1. Primary Method: UDP Broadcast Probe
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(0.8)

            probe = json.dumps({"cmd": "DISCOVER_DATACORE_MASTERS"}).encode("utf-8")
            for target in get_broadcast_targets():
                try:
                    sock.sendto(probe, (target, PORT_DISCOVERY))
                except Exception:
                    pass

            start_t = time.time()
            while time.time() - start_t < 0.8:
                try:
                    data, addr = sock.recvfrom(2048)
                    info = json.loads(data.decode("utf-8", errors="ignore"))
                    if info.get("service") == "DataCore_Master":
                        ip = info.get("ip") or addr[0]
                        name = info.get("name") or f"Master-{ip}"
                        discovered[ip] = {
                            "ip": ip,
                            "name": name,
                            "port": info.get("control_port", PORT_CONTROL)
                        }
                except socket.timeout:
                    break
                except Exception:
                    continue
            sock.close()
        except Exception as e:
            app_logger.debug(f"UDP discovery error: {e}")

        # If UDP broadcast found masters, return them immediately!
        if discovered:
            return list(discovered.values())

        # 2. Smart Fallback: Fast Concurrent Subnet TCP Ping Sweep on PORT_CONTROL
        local_ip = get_local_ip()
        parts = local_ip.split(".")
        if len(parts) == 4 and parts[0] != "127":
            subnet_prefix = ".".join(parts[:3])
            targets = [f"{subnet_prefix}.{i}" for i in range(1, 255)]
        else:
            targets = ["127.0.0.1"]

        def check_target(ip: str):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.75)
                res = s.connect_ex((ip, PORT_CONTROL))
                s.close()
                if res == 0:
                    try:
                        name = socket.gethostbyaddr(ip)[0]
                    except Exception:
                        name = f"Master-{ip}"
                    return {"ip": ip, "name": name, "port": PORT_CONTROL}
            except Exception:
                pass
            return None

        with ThreadPoolExecutor(max_workers=100) as executor:
            results = executor.map(check_target, targets)
            for r in results:
                if r:
                    discovered[r["ip"]] = r

        return list(discovered.values())


# Global Singleton Beacon
master_beacon = MasterDiscoveryBeacon()
