"""Shared localhost-TCP transport for the Sonari daemon <-> clients.

A lockfile (JSON: host/port/token/pid, mode 0o600) advertises the daemon's
ephemeral port + a 256-bit token. Loopback TCP has no filesystem ACL, so the
token is MANDATORY: a connection must send the token as its first line before
any message is processed."""
from __future__ import annotations

import json
import os
import socket
import time

from sonari.atomicio import atomic_write_json

HOST = "127.0.0.1"


def write_lockfile(path, host, port, token, pid) -> None:
    data = {"host": host, "port": int(port), "token": token, "pid": int(pid)}
    atomic_write_json(path, data, indent=None, fsync=False, chmod=0o600)


def read_lockfile(path):
    try:
        with open(str(path), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def set_deadline_timeout(s, deadline):
    """Give the next socket operation only the exchange's remaining budget."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("daemon exchange deadline expired")
    s.settimeout(remaining)


def connect(path, timeout=2.0, *, deadline=None):
    """Return a connected, authenticated socket, or raise OSError."""
    if deadline is None:
        deadline = time.monotonic() + timeout
    info = read_lockfile(path)
    if not info:
        raise OSError("daemon lockfile missing")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        set_deadline_timeout(s, deadline)
        s.connect((info["host"], info["port"]))
        set_deadline_timeout(s, deadline)
        s.sendall((info["token"] + "\n").encode("utf-8"))   # token handshake first
        set_deadline_timeout(s, deadline)
        return s
    except BaseException:
        s.close()
        raise


def connectable(path) -> bool:
    try:
        s = connect(path, timeout=1.0)
    except OSError:
        return False
    try:
        s.close()
    except OSError:
        pass
    return True


def acquire_singleton(path):
    """Acquire an exclusive single-instance lock; return the held file object
    (keep a process-lifetime reference) or None if another process holds it.
    Uses fcntl.flock (content-independent). The OS releases the lock on process
    death, so a crash never sticks."""
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    fh = os.fdopen(fd, "r+")
    import fcntl
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    try:
        fh.seek(0); fh.write(str(os.getpid())); fh.flush(); fh.truncate()
    except OSError:
        pass
    return fh
