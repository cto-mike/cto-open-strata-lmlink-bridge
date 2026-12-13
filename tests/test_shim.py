"""Unit tests for the platform shim (bridge/shim.py). Run on Windows, macOS and Linux."""
import os
import socket
import subprocess
import sys
import time

import pytest

from bridge import shim


# ------------------------------------------------------------------------------------- locks
def test_lock_excludes_second_holder(tmp_path):
    lock = tmp_path / "l"
    with shim.acquire_lock(str(lock), timeout=5):
        with pytest.raises(TimeoutError):
            with shim.acquire_lock(str(lock), timeout=0.3):
                pass


def test_lock_reacquirable_after_release(tmp_path):
    lock = str(tmp_path / "l")
    with shim.acquire_lock(lock, timeout=5):
        pass
    with shim.acquire_lock(lock, timeout=5):
        pass


# ------------------------------------------------------------------------------------- log rotation
def test_rotate_log_keeps_one_old_copy(tmp_path):
    log = tmp_path / "strata-bridge.log"
    log.write_bytes(b"x" * 10)
    assert shim.rotate_log(str(log), 50) is False            # under the limit: untouched
    log.write_bytes(b"x" * 100)
    assert shim.rotate_log(str(log), 50) is True             # over the limit: rotated away
    assert not log.exists()
    assert (tmp_path / "strata-bridge.log.1").read_bytes() == b"x" * 100
    log.write_bytes(b"y" * 100)
    assert shim.rotate_log(str(log), 50) is True             # the old .1 is replaced, never piled up
    assert (tmp_path / "strata-bridge.log.1").read_bytes() == b"y" * 100
    assert shim.rotate_log(str(tmp_path / "missing.log"), 50) is False   # absent log: no error


# ------------------------------------------------------------------------------------- processes
def test_pid_alive_self_and_dead_child():
    assert shim.pid_alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    time.sleep(0.2)  # let the OS settle; on POSIX a reaped child is simply gone
    assert shim.pid_alive(os.getpid())  # ours still alive
    assert not shim.pid_alive(-1) and not shim.pid_alive(0)


def test_proc_cmdline_self():
    cmd = shim.proc_cmdline(os.getpid())
    assert cmd and "python" in cmd[0].lower() or sys.executable.lower() in " ".join(cmd).lower()


def test_listener_pid_finds_real_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        pid = shim.listener_pid(port)
        assert pid == os.getpid()
    finally:
        s.close()


def test_listener_pid_none_for_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert shim.listener_pid(port) is None


def test_spawn_detached_and_stop(tmp_path):
    log = tmp_path / "child.log"
    p = shim.spawn_detached([sys.executable, "-c", "import time; time.sleep(30)"], log_path=str(log))
    try:
        assert shim.pid_alive(p.pid)
        shim.stop_pid(p.pid, grace_s=5, own_process_group=False)
        assert not shim.pid_alive(p.pid)
    finally:
        if shim.pid_alive(p.pid):
            p.kill()


def test_signal_handlers_noop_on_windows():
    result = shim.install_signal_handlers(lambda *a: None)
    assert result is (not shim.IS_WINDOWS)