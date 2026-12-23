"""Single-command launcher for the Sales Training Platform.
Starts all backend services and the v2 UI in the background, then opens the v2 UI
(http://127.0.0.1:8011) in your browser. The v2 UI is the only UI; the gateway on :8000
serves the API only. Pressing Ctrl+C stops everything.
"""
import os
import sys
import time
import signal
import socket
import subprocess
import webbrowser
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent

SERVICES = [
    ("core-auth-service", 8001, "microservices.core_auth_service.main:app"),
    ("pdf-service", 8002, "microservices.pdf_service.main:app"),
    ("mcq-gen-service", 8003, "microservices.mcq_gen_service.main:app"),
    ("video-gen-service", 8004, "microservices.video_gen_service.main:app"),
    ("assessment-engine", 8005, "microservices.assessment_engine.main:app"),
    ("roleplay-service", 8006, "microservices.roleplay_service.main:app"),
    ("analytics-service", 8007, "microservices.analytics_service.main:app"),
    ("monolith", 8010, "backend.main:app"),
]
GATEWAY = ("gateway", 8000, "microservices.gateway.main:app")
UI_PORT = 8011                                   # the v2 UI: the default page to open
UI_SERVER = ROOT_DIR / "frontend-v2" / "serve.py"
GATEWAY_URL = f"http://127.0.0.1:{GATEWAY[1]}"   # the API gateway the v2 UI forwards to


def ui_ready(port: int = UI_PORT) -> bool:
    """True when the v2 UI answers on its port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def is_port_in_use(port: int) -> bool:
    """True when something is listening on the port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def check_already_running(port: int = 8000) -> bool:
    """True when the gateway is already up and healthy."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/gateway/health", timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def free_ports_on_windows(ports):
    """Clean up any orphan uvicorn processes from previous runs."""
    if sys.platform != "win32":
        return
    for port in ports:
        try:
            cmd = f'powershell -Command "Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess"'
            output = subprocess.check_output(cmd, shell=True, text=True).strip()
            for pid_str in output.splitlines():
                pid = pid_str.strip()
                if pid and pid.isdigit() and int(pid) > 0 and int(pid) != os.getpid():
                    subprocess.run(f"taskkill /F /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


def main():
    """Start every service and the v2 UI, open the browser, and stop them all on Ctrl+C."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    print("\n" + "=" * 58, flush=True)
    print("  CANARA HSBC LIFE - Sales Training Platform", flush=True)
    print("=" * 58, flush=True)

    # If services are already running and healthy, simply open the browser
    if check_already_running(GATEWAY[1]):
        url = f"http://127.0.0.1:{UI_PORT}"
        print(f"\n[INFO] Platform services are already running and healthy. UI: {url}", flush=True)
        if not ui_ready():
            print(f"[WARNING] The v2 UI is not answering on :{UI_PORT}. Start it with: python frontend-v2/serve.py", flush=True)
        print("\n  Demo Credentials:", flush=True)
        print("    Admin / Trainer : admin@gmail.com / Hsbc@123", flush=True)
        print("    Sales Learner   : aarav.sales@example.com / sales123", flush=True)
        print("\n  Opening browser automatically...", flush=True)
        print("  (Close the other start.py window or stop processes if you wish to restart)\n", flush=True)
        webbrowser.open(url)
        return

    print("\n[1/3] Checking and clearing ports...", flush=True)

    all_ports = [port for _, port, _ in SERVICES] + [GATEWAY[1], UI_PORT]
    free_ports_on_windows(all_ports)
    for _ in range(10):
        if not any(is_port_in_use(p) for p in all_ports):
            break
        time.sleep(0.5)

    processes = []

    def cleanup(*_):
        """Stop every started service (politely first, then forcibly) and exit."""
        print("\n\nShutting down all background services...")
        for name, proc in reversed(processes):
            try:
                proc.terminate()
            except Exception:
                pass
        time.sleep(1)
        for name, proc in reversed(processes):
            try:
                proc.kill()
            except Exception:
                pass
        print("All services stopped.")
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    LOGS_DIR = ROOT_DIR / "logs"
    LOGS_DIR.mkdir(exist_ok=True)

    log_handles = []

    def cleanup(*_):
        """Stop every started service (politely first, then forcibly) and exit."""
        print("\n\nShutting down all background services...")
        for name, proc in reversed(processes):
            try:
                proc.terminate()
            except Exception:
                pass
        time.sleep(1)
        for name, proc in reversed(processes):
            try:
                proc.kill()
            except Exception:
                pass
        for handle in log_handles:
            try:
                handle.close()
            except Exception:
                pass
        print("All services stopped.")
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    print("[2/3] Starting backend services in background (logs saved to logs/)...")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW

    python_exe = sys.executable

    # Start all microservices
    for name, port, app_target in SERVICES:
        cmd = [python_exe, "-m", "uvicorn", app_target, "--host", "127.0.0.1", "--port", str(port)]
        log_f = open(LOGS_DIR / f"{name}.log", "a", encoding="utf-8")
        log_handles.append(log_f)
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT_DIR),
            stdout=log_f,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        processes.append((name, proc))

    # Give microservices a short moment to initialize before starting gateway
    time.sleep(2)

    # Start gateway
    gw_name, gw_port, gw_app = GATEWAY
    gw_cmd = [python_exe, "-m", "uvicorn", gw_app, "--host", "127.0.0.1", "--port", str(gw_port)]
    gw_log = open(LOGS_DIR / "gateway.log", "a", encoding="utf-8")
    log_handles.append(gw_log)
    gw_proc = subprocess.Popen(
        gw_cmd,
        cwd=str(ROOT_DIR),
        stdout=gw_log,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )
    processes.append((gw_name, gw_proc))

    # Start the v2 UI; it passes /api, /generated, /uploads and /static to the gateway
    ui_cmd = [python_exe, str(UI_SERVER)]
    ui_log = open(LOGS_DIR / "frontend-v2.log", "a", encoding="utf-8")
    log_handles.append(ui_log)
    ui_proc = None
    if UI_SERVER.is_file():
        ui_env = {**os.environ, "V2_PORT": str(UI_PORT), "GATEWAY_URL": GATEWAY_URL}
        ui_proc = subprocess.Popen(ui_cmd, cwd=str(ROOT_DIR), stdout=ui_log, stderr=subprocess.STDOUT,
                                   creationflags=flags, env=ui_env)
        processes.append(("frontend-v2", ui_proc))

    # Wait for gateway to become responsive
    gw_url = f"http://127.0.0.1:{gw_port}"
    print(f"[3/3] Waiting for the gateway at {gw_url} and the UI on :{UI_PORT}...")
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{gw_url}/gateway/health", timeout=1.0) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.5)

    url = f"http://127.0.0.1:{UI_PORT}"
    ui_up = False
    for _ in range(10):
        if ui_proc and ui_ready():
            ui_up = True
            break
        time.sleep(0.5)

    print("\n" + "=" * 58)
    print(f"  [SUCCESS] UI is running at: {url}")
    if not ui_up:
        print(f"  (the v2 UI did not answer on :{UI_PORT} yet; see logs/frontend-v2.log)")
    print("=" * 58)
    print("\n  Demo Credentials:")
    print("    Admin / Trainer : admin@gmail.com / Hsbc@123")
    print("    Sales Learner   : aarav.sales@example.com / sales123")
    print("\n  Opening browser automatically...")
    print("  (Press Ctrl+C at any time to stop everything)\n")

    webbrowser.open(url)

    # Keep running until Ctrl+C, auto-restarting gateway if it glitches
    restart_count = 0
    try:
        while True:
            time.sleep(1)
            if ui_proc and ui_proc.poll() is not None and restart_count <= 5:
                restart_count += 1
                print(f"\n[WARNING] v2 UI exited with code {ui_proc.poll()}; restarting it.")
                processes.remove(("frontend-v2", ui_proc))
                ui_proc = subprocess.Popen(ui_cmd, cwd=str(ROOT_DIR), stdout=ui_log, stderr=subprocess.STDOUT,
                                           creationflags=flags, env=ui_env)
                processes.append(("frontend-v2", ui_proc))
            if gw_proc.poll() is not None:
                ret = gw_proc.poll()
                restart_count += 1
                print(f"\n[WARNING] Gateway process exited with code {ret}. (Restart attempt {restart_count}/5)")
                try:
                    with open(LOGS_DIR / "gateway.log", "r", encoding="utf-8", errors="replace") as f:
                        lines = f.readlines()[-10:]
                        print("Last gateway logs:\n" + "".join(lines))
                except Exception:
                    pass
                if restart_count > 5:
                    print("[ERROR] Gateway failed repeatedly. Shutting down...")
                    break
                time.sleep(1)
                gw_proc = subprocess.Popen(
                    gw_cmd,
                    cwd=str(ROOT_DIR),
                    stdout=gw_log,
                    stderr=subprocess.STDOUT,
                    creationflags=flags,
                )
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    main()
