"""Platform shim: every OS-specific primitive the bridge needs, behind one interface.

POSIX keeps the upstream implementations (flock, /proc, signals). Windows uses psutil and
msvcrt; there are no signals there, so `install_signal_handlers` is a no-op and cleanup of a
managed upstream relies on stale-managed reaping at the next start (see bridge.core).
"""
import os
import signal
import subprocess
import sys
import time

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import msvcrt
    try:
        import psutil
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "psutil is required on Windows but is not installed for this Python. "
            "Easiest fix: run .\\wizard.ps1 or .\\install.ps1 - they create .venv and "
            'install it automatically. Or: python -m pip install "psutil>=5.9"'
        ) from exc
else:
    import fcntl


# ------------------------------------------------------------------------------------- file locks
class FileLock:
    """Blocking exclusive lock on a file (one swap at a time across engines).

    POSIX: flock(LOCK_EX). Windows: msvcrt non-blocking lock retried in a loop (msvcrt has no
    blocking variant with sane timeout semantics).
    """

    def __init__(self, path, timeout=None):
        self.path = path
        self.timeout = timeout
        self._f = None

    def __enter__(self):
        self._f = open(self.path, "a+")
        if IS_WINDOWS:
            deadline = None if self.timeout is None else time.time() + self.timeout
            while True:
                try:
                    self._f.seek(0)
                    msvcrt.locking(self._f.fileno(), msvcrt.LK_NBLCK, 1)
                    return self
                except OSError:
                    if deadline is not None and time.time() > deadline:
                        self._f.close()
                        raise TimeoutError(f"could not acquire lock {self.path} within {self.timeout}s")
                    time.sleep(0.05)
        else:
            fcntl.flock(self._f, fcntl.LOCK_EX)
            return self

    def __exit__(self, *exc):
        try:
            if IS_WINDOWS:
                self._f.seek(0)
                msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(self._f, fcntl.LOCK_UN)
        finally:
            self._f.close()


def acquire_lock(path, timeout=None):
    return FileLock(path, timeout)


def rotate_log(path, max_bytes):
    """Keep at most one old copy of an append-only log: once it grows past max_bytes, rename it to
    <path>.1 (replacing any older copy). Returns True when a rotation happened."""
    try:
        if os.path.getsize(path) <= max_bytes:
            return False
        os.replace(path, path + ".1")
        return True
    except OSError:
        return False


# ------------------------------------------------------------------------------------- processes
def pid_alive(pid):
    """True when pid names a running, non-zombie process."""
    pid = int(pid)
    if pid <= 0:
        return False
    if IS_WINDOWS:
        return psutil.pid_exists(pid)
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def proc_cmdline(pid):
    """Command line of pid as a list of strings ([] when unknown)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return []
    if IS_WINDOWS:
        try:
            return psutil.Process(pid).cmdline()
        except (psutil.Error, OSError):
            return []
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
    except OSError:
        return []


def listener_pid(port, host=None):
    """The pid listening on 127.0.0.1/0.0.0.0:<port> (any local address), or None."""
    if IS_WINDOWS:
        try:
            conns = psutil.net_connections(kind="inet")
        except (psutil.AccessDenied, OSError):
            return None
        for c in conns:
            if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port:
                if c.laddr.ip in ("127.0.0.1", "0.0.0.0", "::1", "::", ""):
                    return c.pid
        return None
    inodes = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(f) as fh:
                for line in fh.readlines()[1:]:
                    x = line.split()
                    if x[3] == "0A" and int(x[1].rsplit(":", 1)[1], 16) == port:
                        inodes.add(f"socket:[{x[9]}]")
        except OSError:
            pass
    if not inodes:
        return None
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if any(os.readlink(f"/proc/{pid}/fd/{fd}") in inodes for fd in os.listdir(f"/proc/{pid}/fd")):
                return int(pid)
        except OSError:
            continue
    return None


def spawn_detached(argv, cwd=None, log_path=None, env=None):
    """Start a process that outlives the caller. POSIX: its own session. Windows: new process group
    (Windows has no session-kill semantics; the child survives parent exit on its own).
    Returns the Popen."""
    out = open(log_path, "ab") if log_path else subprocess.DEVNULL
    kwargs = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env)
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(argv, **kwargs)


def stop_pid(pid, grace_s=60, own_process_group=True):
    """Stop a process the way closing its window does: graceful signal, then hard kill after grace_s.

    POSIX: SIGTERM (process group when own_process_group), SIGKILL after grace_s — upstream behaviour.
    Windows: terminate() (TerminateProcess — there are no user signals), no grace wait needed
    beyond polling; a hard kill is the only tool.
    """
    pid = int(pid)
    log_note = None
    if IS_WINDOWS:
        try:
            p = psutil.Process(pid)
            p.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            return
        deadline = time.time() + grace_s
        while time.time() < deadline:
            if not pid_alive(pid):
                return
            time.sleep(0.1)
        try:
            psutil.Process(pid).kill()
        except (psutil.Error, OSError):
            pass
        return
    try:
        if own_process_group:
            os.killpg(pid, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    for _ in range(int(grace_s * 10)):
        if not pid_alive(pid):
            break
        time.sleep(0.1)
    else:
        log_note = "hard-killed"
        try:
            if own_process_group:
                os.killpg(pid, signal.SIGKILL)
            else:
                os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return log_note


# ------------------------------------------------------------------------------------- signals
def install_signal_handlers(handler):
    """Call handler on SIGTERM/SIGINT/SIGHUP (POSIX). No-op on Windows: LM Studio hard-terminates
    engines there (Phase 0 finding F16), so no graceful-unload hook exists; managed-upstream
    cleanup falls back to stale-managed reaping on the next engine start."""
    if IS_WINDOWS:
        return False
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        try:
            signal.signal(s, handler)
        except (ValueError, OSError):
            pass
    return True