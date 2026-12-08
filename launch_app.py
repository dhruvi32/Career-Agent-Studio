#!/usr/bin/env python3
"""
Career Agent Studio — Cross-Platform Local App Launcher & Server Manager.
Supports Windows (10/11), macOS, and Linux using Python standard library only.
"""
import argparse
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

PORT_DEFAULT = 8765
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RUNTIME_BASE = os.path.abspath(os.environ.get("CAREER_AGENT_HOME") or BASE_DIR)
SERVER_SCRIPT = os.path.join(BASE_DIR, "server.py")
DATA_DIR = os.path.join(RUNTIME_BASE, "data")
PID_FILE = os.path.join(DATA_DIR, "server.pid")
STDOUT_LOG = os.path.join(DATA_DIR, "server.log")
STDERR_LOG = os.path.join(DATA_DIR, "server_error.log")

MAC_PLIST_LABEL = "com.careeragent.studio"
IS_WINDOWS = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _mac_plist_path() -> str:
    return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", f"{MAC_PLIST_LABEL}.plist")


def _windows_startup_vbs_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "CareerAgentStudio.vbs")


def _pythonw_executable() -> str:
    if IS_WINDOWS:
        exe_dir = os.path.dirname(sys.executable)
        pythonw = os.path.join(exe_dir, "pythonw.exe")
        if os.path.exists(pythonw):
            return pythonw
    return sys.executable


def check_health(port: int = PORT_DEFAULT, timeout: float = 1.5) -> dict | None:
    url = f"http://127.0.0.1:{port}/api/health"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return None


def _find_port_pids(port: int) -> list[int]:
    pids: list[int] = []
    try:
        if IS_WINDOWS:
            out = subprocess.check_output(["netstat", "-ano", "-p", "TCP"], text=True, stderr=subprocess.DEVNULL)
            target = f":{port}"
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and target in parts[1] and "LISTENING" in parts[3].upper():
                    if parts[4].isdigit():
                        pids.append(int(parts[4]))
        else:
            out = subprocess.check_output(["lsof", "-Pi", f":{port}", "-sTCP:LISTEN", "-t"], text=True, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                val = line.strip()
                if val.isdigit():
                    pids.append(int(val))
    except Exception:
        pass
    return list(dict.fromkeys(pids))


def read_pid() -> int | None:
    if not os.path.exists(PID_FILE):
        return None
    try:
        with open(PID_FILE, "r", encoding="utf-8") as f:
            val = f.read().strip()
            return int(val) if val.isdigit() else None
    except Exception:
        return None


def start_server_bg(port: int = PORT_DEFAULT) -> bool:
    if check_health(port):
        print(f"⚡ Career Agent Studio is already online at http://localhost:{port}")
        return True

    os.makedirs(DATA_DIR, exist_ok=True)
    py_exe = _pythonw_executable()

    print(f"🚀 Starting Career Agent Studio on {platform.system()}...")
    stdout_f = open(STDOUT_LOG, "a", encoding="utf-8")
    stderr_f = open(STDERR_LOG, "a", encoding="utf-8")

    try:
        if IS_WINDOWS:
            flags = (
                getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
            subprocess.Popen(
                [py_exe, SERVER_SCRIPT, str(port)],
                cwd=BASE_DIR,
                stdin=subprocess.DEVNULL,
                stdout=stdout_f,
                stderr=stderr_f,
                creationflags=flags,
                close_fds=True,
            )
        else:
            subprocess.Popen(
                [sys.executable, SERVER_SCRIPT, str(port)],
                cwd=BASE_DIR,
                stdin=subprocess.DEVNULL,
                stdout=stdout_f,
                stderr=stderr_f,
                start_new_session=True,
                close_fds=True,
            )
    finally:
        stdout_f.close()
        stderr_f.close()

    deadline = time.time() + 6.0
    while time.time() < deadline:
        info = check_health(port, timeout=0.6)
        if info:
            print(f"✅ Online at http://localhost:{port} (PID: {info.get('pid')})")
            return True
        time.sleep(0.25)

    print(f"❌ Server did not respond within 6s. Check log: {STDERR_LOG}")
    return False


def stop_server_bg(port: int = PORT_DEFAULT) -> bool:
    print("🛑 Stopping Career Agent Studio...")
    if IS_MAC:
        plist = _mac_plist_path()
        if os.path.exists(plist):
            subprocess.run(["launchctl", "unload", plist], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    health = check_health(port, timeout=1.0)
    candidate_pids: list[int] = []
    if health and health.get("pid"):
        candidate_pids.append(int(health["pid"]))
    file_pid = read_pid()
    if file_pid:
        candidate_pids.append(file_pid)
    candidate_pids.extend(_find_port_pids(port))

    for pid in dict.fromkeys(candidate_pids):
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            try:
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.4)
                os.kill(pid, signal.SIGKILL)
            except Exception:
                pass

    if os.path.exists(PID_FILE):
        try:
            os.remove(PID_FILE)
        except Exception:
            pass

    print("✓ Server stopped.")
    return True


def _find_app_browser() -> str | None:
    candidates: list[str] = []
    if IS_WINDOWS:
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        prog86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates.extend([
            os.path.join(prog, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(prog86, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(prog86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(prog, "Microsoft", "Edge", "Application", "msedge.exe"),
        ])
    elif IS_MAC:
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Arc.app/Contents/MacOS/Arc",
        ])
    else:
        for cmd in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(cmd)
            if found:
                candidates.append(found)

    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def open_app_window(port: int = PORT_DEFAULT):
    if not start_server_bg(port):
        return

    url = f"http://localhost:{port}"
    browser_exe = _find_app_browser()

    if browser_exe:
        print(f"🪟 Opening Desktop App Window: {url}")
        try:
            if IS_WINDOWS:
                flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                subprocess.Popen([browser_exe, f"--app={url}"], creationflags=flags, close_fds=True)
            else:
                subprocess.Popen(
                    [browser_exe, f"--app={url}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            return
        except Exception:
            pass

    print(f"🌐 Opening in default browser: {url}")
    webbrowser.open(url)


def install_autostart(port: int = PORT_DEFAULT):
    if IS_MAC:
        plist_path = _mac_plist_path()
        os.makedirs(os.path.dirname(plist_path), exist_ok=True)
        os.makedirs(DATA_DIR, exist_ok=True)
        plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{MAC_PLIST_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>{SERVER_SCRIPT}</string>
        <string>{port}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{BASE_DIR}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{STDOUT_LOG}</string>
    <key>StandardErrorPath</key>
    <string>{STDERR_LOG}</string>
</dict>
</plist>
"""
        with open(plist_path, "w", encoding="utf-8") as f:
            f.write(plist_content)
        subprocess.run(["launchctl", "unload", plist_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["launchctl", "load", "-w", plist_path], check=False)
        print(f"✅ macOS background auto-start installed: {plist_path}")
        start_server_bg(port)
    elif IS_WINDOWS:
        vbs_path = _windows_startup_vbs_path()
        os.makedirs(os.path.dirname(vbs_path), exist_ok=True)
        py_exe = _pythonw_executable()
        launch_script = os.path.abspath(__file__)
        vbs_content = (
            'Set WshShell = CreateObject("WScript.Shell")\n'
            f'WshShell.Run """{py_exe}"" ""{launch_script}"" start --port {port}", 0, False\n'
        )
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(vbs_content)
        print(f"✅ Windows silent login auto-start installed: {vbs_path}")
        start_server_bg(port)
    else:
        print("ℹ️ Auto-start installer supports macOS & Windows. On Linux, use systemd or @reboot.")


def uninstall_autostart(port: int = PORT_DEFAULT):
    stop_server_bg(port)
    if IS_MAC:
        plist_path = _mac_plist_path()
        if os.path.exists(plist_path):
            os.remove(plist_path)
            print(f"✓ Removed macOS LaunchAgent: {plist_path}")
    elif IS_WINDOWS:
        vbs_path = _windows_startup_vbs_path()
        if os.path.exists(vbs_path):
            os.remove(vbs_path)
            print(f"✓ Removed Windows Startup launcher: {vbs_path}")


def print_status(port: int = PORT_DEFAULT):
    health = check_health(port)
    autostart_installed = (
        os.path.exists(_mac_plist_path()) if IS_MAC
        else (os.path.exists(_windows_startup_vbs_path()) if IS_WINDOWS else False)
    )
    print("===========================================================")
    print(f"📊 Career Agent Studio — Local App Status ({platform.system()})")
    print("===========================================================")
    if health:
        print("● State:      🟢 ONLINE & ACTIVE")
        print(f"● URL:        http://localhost:{port}")
        print(f"● PID:        {health.get('pid')}")
    else:
        print("● State:      🔴 OFFLINE")
        print(f"● URL:        http://localhost:{port}")
    print(f"● Auto-Start: {'Enabled on Login' if autostart_installed else 'Not installed'}")
    print(f"● Data Dir:   {DATA_DIR}")
    print("===========================================================")


def main():
    parser = argparse.ArgumentParser(description="Career Agent Studio Cross-Platform Launcher")
    parser.add_argument(
        "action",
        nargs="?",
        default="open",
        choices=["open", "start", "stop", "restart", "status", "install", "uninstall"],
        help="Action to perform (default: open)",
    )
    parser.add_argument("--port", type=int, default=PORT_DEFAULT, help="Local port (default: 8765)")
    args = parser.parse_args()

    if args.action == "open":
        open_app_window(args.port)
    elif args.action == "start":
        start_server_bg(args.port)
    elif args.action == "stop":
        stop_server_bg(args.port)
    elif args.action == "restart":
        stop_server_bg(args.port)
        time.sleep(0.5)
        start_server_bg(args.port)
    elif args.action == "status":
        print_status(args.port)
    elif args.action == "install":
        install_autostart(args.port)
    elif args.action == "uninstall":
        uninstall_autostart(args.port)


if __name__ == "__main__":
    main()
