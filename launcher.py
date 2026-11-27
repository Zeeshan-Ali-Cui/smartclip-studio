import os
import sys
import time
import subprocess
import shutil
import urllib.request
import winreg
import socket
import ctypes

# Safe Unicode / GUI stream wrapper to prevent charmap UnicodeEncodeError on any Windows machine
class SafeStream:
    def __init__(self, target):
        self.target = target
    def write(self, s):
        try:
            if self.target:
                self.target.write(s)
        except Exception:
            try:
                if self.target and hasattr(self.target, 'buffer'):
                    self.target.buffer.write(str(s).encode('utf-8', errors='replace'))
            except Exception:
                pass
    def flush(self):
        try:
            if self.target:
                self.target.flush()
        except Exception:
            pass

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

sys.stdout = SafeStream(sys.stdout)
sys.stderr = SafeStream(sys.stderr)

def show_gui_error(title, message):
    try:
        ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x10)
    except Exception:
        pass

def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def find_free_port(start_port=8501, max_tries=20):
    """Finds an available local port starting from start_port."""
    for p in range(start_port, start_port + max_tries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                # If connect fails, port is free to bind
                if s.connect_ex(('127.0.0.1', p)) != 0:
                    return p
        except Exception:
            return p
    return start_port

def is_valid_python(path):
    r"""
    Strictly verifies that a given path points to an executable, functional Python interpreter.
    Explicitly rejects:
    - Non-existent files
    - WindowsApps Microsoft Store redirect stubs (e.g. %LOCALAPPDATA%\Microsoft\WindowsApps\python.exe)
    - Interpreters that fail `sys.version` execution
    """
    if not path or not os.path.exists(path):
        return False
    if "windowsapps" in path.lower():
        return False
    try:
        proc = subprocess.run(
            [path, "-c", "import sys; print(sys.version)"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3
        )
        return proc.returncode == 0 and len(proc.stdout.strip()) > 0
    except Exception:
        return False

def find_python():
    """Scans system PATH and common Windows installation paths for a functional python.exe"""
    # 1. First check direct standard installation paths (fast and reliable)
    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\python.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python311\python.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python310\python.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python313\python.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python314\python.exe"),
        r"C:\Program Files\Python312\python.exe",
        r"C:\Program Files\Python311\python.exe",
        r"C:\Program Files\Python310\python.exe",
        r"C:\Program Files\Python313\python.exe",
        r"C:\Program Files\Python314\python.exe",
        r"C:\Python312\python.exe",
        r"C:\Python311\python.exe",
        r"C:\Python310\python.exe",
    ]
    for c in candidates:
        if is_valid_python(c):
            return c

    # 2. Check Windows Registry
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"Software\Python\PythonCore") as key:
                num_subkeys = winreg.QueryInfoKey(key)[0]
                for i in range(num_subkeys):
                    ver = winreg.EnumKey(key, i)
                    try:
                        with winreg.OpenKey(root, rf"Software\Python\PythonCore\{ver}\InstallPath") as ip_key:
                            ip, _ = winreg.QueryValueEx(ip_key, "")
                            exe = os.path.join(ip, "python.exe")
                            if is_valid_python(exe):
                                return exe
                    except Exception:
                        continue
        except Exception:
            pass

    # 3. Check system PATH, rejecting fake WindowsApps aliases
    for cmd in ("python", "python3"):
        p = shutil.which(cmd)
        if is_valid_python(p):
            return p

    return None

def auto_install_python():
    """Automatically downloads and installs official Python if missing on the PC."""
    print("------------------------------------------------------------")
    print(" [!] Python was not found on this computer.")
    print(" [+] Automatically downloading official Python 3.12 installer...")
    print("     (Size: ~27 MB, please wait ~20-30 seconds)")
    print("------------------------------------------------------------")

    installer_url = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
    installer_path = os.path.join(os.environ.get("TEMP", "."), "python_setup.exe")

    try:
        def reporthook(blocknum, blocksize, totalsize):
            if totalsize > 0:
                percent = min(100, int(blocknum * blocksize * 100 / totalsize))
                sys.stdout.write(f"\r Downloading Python: {percent}%")
                sys.stdout.flush()

        urllib.request.urlretrieve(installer_url, installer_path, reporthook)
        print("\n [+] Download complete! Installing Python silently...")

        subprocess.run([
            installer_path,
            "/passive",
            "InstallAllUsers=0",
            "PrependPath=1",
            "Include_pip=1",
            "Include_test=0"
        ], check=True)

        print(" [+] Python installed successfully!")

        if os.path.exists(installer_path):
            try:
                os.remove(installer_path)
            except Exception:
                pass

        time.sleep(2)
        p = find_python()
        if p:
            return p

    except Exception as e:
        print(f"\n [!] Auto-installation failed: {e}")
        show_gui_error("SmartClip Studio Setup Error", f"Python auto-installation failed: {e}\nPlease install Python manually from https://www.python.org/downloads/")
        sys.exit(1)

    return None

def install_requirements_once(python_exe, base_dir):
    """
    Checks dependencies once using a cached flag file (.deps_installed).
    Prevents running pip install on every startup for instant sub-second launch.
    """
    marker_file = os.path.join(base_dir, ".deps_installed")
    req_file = os.path.join(base_dir, "requirements.txt")

    if not os.path.exists(marker_file):
        if os.path.exists(req_file):
            print(" [+] First-time initialization: Verifying required packages...")
            try:
                subprocess.run([
                    python_exe, "-m", "pip", "install", "-r", req_file, "--quiet"
                ], check=False)
                with open(marker_file, "w") as f:
                    f.write("installed")
                print(" [+] Packages verified and cached!")
            except Exception as e:
                print(f" [!] Dependency check notice: {e}")
    else:
        # Fast path
        pass

def wait_for_server(url, timeout=45):
    """Wait until Streamlit server is responding to health checks."""
    start = time.time()
    health_url = f"{url}/_stcore/health"
    print(f" [*] Connecting to SmartClip engine on {url} ...")
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(health_url, timeout=1) as resp:
                if resp.status == 200:
                    print(" [+] SmartClip engine is ONLINE and READY!")
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False

def find_desktop_browser():
    """
    Locates Edge, Chrome, or any Chromium browser via Windows Registry & filesystem.
    """
    prog_ids = ['msedge.exe', 'chrome.exe', 'brave.exe', 'opera.exe']
    roots = [winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER]
    for prog in prog_ids:
        for root in roots:
            try:
                key = winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{prog}")
                val, _ = winreg.QueryValueEx(key, "")
                if val and os.path.exists(val):
                    return val
            except Exception:
                pass

    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c

    for name in ['msedge', 'chrome', 'brave']:
        p = shutil.which(name)
        if p and os.path.exists(p):
            return p

    return None

def launch_desktop_gui(url, base_dir):
    """
    Opens the app in Standalone Native Desktop App Mode:
    - NO Chrome profile selection popup ("Who is using Chrome?")
    - NO browser tabs or address bar
    - Dedicated desktop application window
    - Modern Chromium engine (Full React / WebSockets / Video support - NO blank screen)
    """
    browser_exe = find_desktop_browser()
    if browser_exe:
        print(f" [+] Launching Desktop Software Window via: {os.path.basename(browser_exe)}")
        profile_dir = os.path.join(base_dir, "temp", "desktop_app_profile")
        os.makedirs(profile_dir, exist_ok=True)
        cmd = [
            browser_exe,
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            "--window-size=1360,920",
            "--window-position=40,40",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-translate"
        ]
        proc = subprocess.Popen(cmd)
        proc.wait()
        return True

    # Fallback to default browser
    import webbrowser
    webbrowser.open(url)
    return True

def main():
    base_dir = get_base_dir()
    os.chdir(base_dir)

    print("============================================================")
    print("      [SmartClip Studio - Desktop App Edition]")
    print("      (Zero AI Tokens - 100% Free - Unlimited Video Processing)")
    print("============================================================")
    print()

    # 1. Ensure Python exists
    python_exe = find_python()
    if not python_exe:
        python_exe = auto_install_python()

    if not python_exe:
        print("[!] Error: Could not locate or install Python.")
        show_gui_error("SmartClip Studio Error", "Could not locate or install Python.\nPlease install Python 3.10+ from https://www.python.org/downloads/")
        sys.exit(1)

    print(f"[+] Python Engine: {python_exe}")

    # Add python directory to PATH for the current session
    py_dir = os.path.dirname(python_exe)
    py_scripts = os.path.join(py_dir, "Scripts")
    os.environ["PATH"] = py_dir + os.pathsep + py_scripts + os.pathsep + os.environ.get("PATH", "")

    # 2. Add bundled bin/ to PATH
    bin_dir = os.path.join(base_dir, "bin")
    if os.path.exists(bin_dir):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
        print(f"[+] Bundled FFmpeg: {bin_dir}")

    # 3. Check dependencies (One-time cached verification for sub-second launch)
    install_requirements_once(python_exe, base_dir)

    # 4. Check app.py
    app_py = os.path.join(base_dir, "app.py")
    if not os.path.exists(app_py):
        print(f"[!] Error: app.py not found in {base_dir}")
        show_gui_error("SmartClip Studio Error", f"app.py not found in {base_dir}")
        sys.exit(1)

    # 5. Dynamic Free Port Detection (Prevents Port Already in Use errors)
    port = find_free_port(start_port=8501)
    host = "127.0.0.1"
    url = f"http://{host}:{port}"

    print(f"\n[*] Launching SmartClip Studio Desktop Engine on port {port}...")

    creation_flags = 0
    if os.name == 'nt':
        creation_flags = subprocess.CREATE_NO_WINDOW

    cmd = [
        python_exe,
        "-m", "streamlit", "run",
        app_py,
        "--server.port", str(port),
        "--server.address", host,
        "--server.headless", "true",
        "--browser.serverAddress", host,
        "--client.toolbarMode", "minimal"
    ]

    try:
        proc = subprocess.Popen(cmd, creationflags=creation_flags)
    except Exception as e:
        print(f"[!] Failed to launch server: {e}")
        show_gui_error("SmartClip Studio Error", f"Failed to launch server: {e}")
        sys.exit(1)

    try:
        if wait_for_server(url, timeout=45):
            print("\n[+] Launching Desktop Window...")
            launch_desktop_gui(url, base_dir)
        else:
            print("[!] Server startup timed out.")
            show_gui_error("SmartClip Studio", "Server startup timed out.")
    finally:
        print("\nStopping SmartClip Studio engine...")
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            proc.kill()

if __name__ == "__main__":
    main()
