"""Windows process-tree containment and bounded output capture."""

import base64
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


CAPTURE_BYTES = 128 * 1024
KERNEL = c.WinDLL("kernel32", use_last_error=True)
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"
POWERSHELL = SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
PS_BOOTSTRAP = """
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'
$source = [Console]::In.ReadToEnd()
try { & ([scriptblock]::Create($source)); if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE } }
catch { [Console]::Error.WriteLine($_.ToString()); exit 1 }
"""


class BasicLimits(c.Structure):
    _fields_ = [
        ("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", w.DWORD),
        ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
        ("active_processes", w.DWORD), ("affinity", c.c_size_t),
        ("priority", w.DWORD), ("scheduling", w.DWORD),
    ]


class ExtendedLimits(c.Structure):
    _fields_ = [
        ("basic", BasicLimits), ("io_counters", c.c_uint64 * 6),
        ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
        ("peak_process", c.c_size_t), ("peak_job", c.c_size_t),
    ]


KERNEL.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
KERNEL.CreateJobObjectW.restype = w.HANDLE
KERNEL.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
KERNEL.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
KERNEL.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
KERNEL.OpenProcess.restype = w.HANDLE
KERNEL.CloseHandle.argtypes = [w.HANDLE]


class Job:
    def __enter__(self):
        self.handle = KERNEL.CreateJobObjectW(None, None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000 | 0x0008 | 0x0200
        limits.basic.active_processes = 12
        limits.job_memory = 512 * 1024 * 1024
        if not KERNEL.SetInformationJobObject(self.handle, 9, c.byref(limits), c.sizeof(limits)):
            error = c.WinError(c.get_last_error())
            KERNEL.CloseHandle(self.handle)
            raise error
        return self

    def assign(self, pid):
        process = KERNEL.OpenProcess(0x0100 | 0x0001, False, pid)
        if not process:
            raise c.WinError(c.get_last_error())
        try:
            if not KERNEL.AssignProcessToJobObject(self.handle, process):
                raise c.WinError(c.get_last_error())
        finally:
            KERNEL.CloseHandle(process)

    def __exit__(self, *_):
        KERNEL.CloseHandle(self.handle)


class Capture:
    def __init__(self):
        self.data = bytearray()
        self.truncated = False

    def drain(self, pipe):
        with pipe:
            while chunk := pipe.read(4096):
                room = CAPTURE_BYTES - len(self.data)
                self.data.extend(chunk[:room])
                self.truncated |= len(chunk) > room

    def decode(self):
        return self.data.decode("utf-8", errors="replace")


def run(language, source, cwd, temp, timeout, cancelled):
    safe_env = {
        "SystemRoot": os.environ["SystemRoot"],
        "WINDIR": os.environ["SystemRoot"],
        "PATH": os.environ.get("PATH", str(SYSTEM)),
        "TEMP": str(temp),
        "TMP": str(temp),
        "COMSPEC": str(SYSTEM / "cmd.exe"),
    }
    for name in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
                 "PROGRAMFILES(X86)", "HOMEDRIVE", "HOMEPATH", "PATHEXT", "PSModulePath"):
        if name in os.environ:
            safe_env[name] = os.environ[name]
    payload = json.dumps([language, source], ensure_ascii=True).encode("ascii")
    stdout, stderr = Capture(), Capture()
    readers = []
    process = None
    status = "finished"
    deadline = time.monotonic() + timeout
    try:
        with Job() as job:
            if cancelled():
                return "cancelled", None, stdout, stderr
            process = subprocess.Popen(
                [sys.executable, "-I", "-X", "utf8", str(Path(__file__).resolve())],
                cwd=cwd, env=safe_env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            # The bootstrap cannot see the requested code until the job owns it.
            job.assign(process.pid)
            for capture, pipe in [(stdout, process.stdout), (stderr, process.stderr)]:
                thread = threading.Thread(target=capture.drain, args=(pipe,), daemon=True)
                thread.start()
                readers.append(thread)
            if cancelled():
                status = "cancelled"
            else:
                def send_source():
                    try:
                        with process.stdin:
                            process.stdin.write(payload)
                    except OSError:
                        # Cancellation and early interpreter exit close the pipe.
                        pass

                feeder = threading.Thread(target=send_source, daemon=True)
                feeder.start()
                readers.append(feeder)
            while status == "finished" and process.poll() is None:
                if cancelled():
                    status = "cancelled"
                elif time.monotonic() >= deadline:
                    status = "timed_out"
                else:
                    time.sleep(0.05)
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            for thread in readers:
                thread.join()
            for pipe in (process.stdin, process.stdout, process.stderr):
                pipe.close()
    return status, process.returncode, stdout, stderr


def bootstrap():
    request = sys.stdin.buffer.read()
    if not request:
        return 1
    language, source = json.loads(request)
    if language == "powershell":
        encoded = base64.b64encode(PS_BOOTSTRAP.encode("utf-16-le")).decode("ascii")
        argv = [str(POWERSHELL), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    else:
        python = Path(sys.base_prefix) / "python.exe"
        argv = [str(python) if python.is_file() else sys.executable, "-X", "utf8", "-u", "-"]
    return subprocess.run(argv, input=source.encode("utf-8"), check=False).returncode


if __name__ == "__main__":
    sys.exit(bootstrap())
