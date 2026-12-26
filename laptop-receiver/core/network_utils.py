"""
Cross-platform network utilities for Aniket Universal Typer.
Provides IPv4 interface enumeration, UDP broadcast target calculation,
and safe TCP socket configuration for both Linux and Windows.
"""

import ipaddress
import logging
import socket
import sys
from typing import List, Optional

logger = logging.getLogger("UniversalTyper.NetworkUtils")


def get_primary_local_ip() -> str:
    """Retrieve the primary local LAN IPv4 address without sending network traffic."""
    probe_targets = ("8.8.8.8", "192.168.1.1", "10.0.0.1", "172.16.0.1")
    for target in probe_targets:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
        except OSError:
            pass
        finally:
            sock.close()

    # Fallback: enumerate host IPv4 addresses
    addresses = get_local_ipv4_addresses()
    if addresses:
        return addresses[0]
    return "127.0.0.1"


def get_local_ipv4_addresses() -> List[str]:
    """
    Enumerate unique usable local IPv4 addresses using stdlib only.
    Prefers non-loopback, non-link-local addresses.
    """
    preferred: List[str] = []
    link_local: List[str] = []

    # Include UDP route-probe result first so the active LAN IP leads the list
    for target in ("8.8.8.8", "192.168.1.1", "10.0.0.1"):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                if ip.startswith("169.254."):
                    if ip not in link_local:
                        link_local.append(ip)
                elif ip not in preferred:
                    preferred.append(ip)
                break
        except OSError:
            pass
        finally:
            sock.close()

    # Add addresses reported by OS name resolution
    try:
        hostname = socket.gethostname()
        infos = socket.getaddrinfo(hostname, None, socket.AF_INET, socket.SOCK_DGRAM)
        for info in infos:
            ip = info[4][0]
            if not ip or ip.startswith("127."):
                continue
            if ip.startswith("169.254."):
                if ip not in link_local:
                    link_local.append(ip)
            elif ip not in preferred:
                preferred.append(ip)
    except OSError as e:
        logger.debug("Could not enumerate IPv4 addresses via getaddrinfo: %s", e)

    return preferred if preferred else link_local


def get_broadcast_addresses(ips: Optional[List[str]] = None) -> List[str]:
    """
    Return UDP discovery broadcast destinations.

    Always includes '<broadcast>' (255.255.255.255). Also appends heuristic
    /24 directed broadcast addresses for private LAN IPv4 addresses so
    Windows multi-adapter hosts (Hyper-V/WSL/VPN) deliver beacons reliably
    across active local subnets using stdlib only.
    """
    targets: List[str] = ["<broadcast>"]
    if ips is None:
        ips = get_local_ipv4_addresses()

    for ip in ips:
        try:
            addr = ipaddress.IPv4Address(ip)
        except ValueError:
            continue
        if addr.is_loopback or addr.is_link_local or not addr.is_private:
            continue
        network = ipaddress.IPv4Network(f"{ip}/24", strict=False)
        bcast = str(network.broadcast_address)
        if bcast not in targets:
            targets.append(bcast)

    return targets


def configure_tcp_server_socket(sock: socket.socket) -> None:
    """
    Configure TCP listening socket safely for the current OS.

    On Windows, SO_REUSEADDR allows another process to hijack/bind the same
    port, so SO_EXCLUSIVEADDRUSE is used instead. On POSIX systems,
    SO_REUSEADDR enables rapid restart after TIME_WAIT.
    """
    if sys.platform == "win32":
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)


def configure_tcp_client_socket(
    sock: socket.socket,
    keepalive_idle_sec: int = 15,
    keepalive_interval_sec: int = 5,
    keepalive_count: int = 3,
) -> None:
    """
    Enable low-latency TCP_NODELAY and TCP keepalive probes so silently
    dropped mobile connections (Wi-Fi toggled off / out of range) are detected.
    """
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except (OSError, AttributeError):
        pass

    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except (OSError, AttributeError):
        return

    if sys.platform == "win32":
        sio = getattr(socket, "SIO_KEEPALIVE_VALS", None)
        if sio is not None and hasattr(sock, "ioctl"):
            try:
                sock.ioctl(sio, (1, keepalive_idle_sec * 1000, keepalive_interval_sec * 1000))
            except (OSError, ValueError):
                pass
    else:
        for opt_name, val in (
            ("TCP_KEEPIDLE", keepalive_idle_sec),
            ("TCP_KEEPINTVL", keepalive_interval_sec),
            ("TCP_KEEPCNT", keepalive_count),
        ):
            opt = getattr(socket, opt_name, None)
            if opt is not None:
                try:
                    sock.setsockopt(socket.IPPROTO_TCP, opt, val)
                except OSError:
                    pass
