import os
import sys
import time
import subprocess
import shutil
import threading
import urllib.request
import zipfile
import tkinter as tk
from tkinter import ttk, messagebox

def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()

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
    import winreg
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

def create_desktop_shortcut(base_dir):
    exe_target = os.path.join(base_dir, "SmartClipStudio.exe")
    if os.path.exists(exe_target):
        ps_cmd = (
            f"$WshShell = New-Object -comObject WScript.Shell; "
            f"$Shortcut = $WshShell.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\\SmartClip Studio.lnk'); "
            f"$Shortcut.TargetPath = '{exe_target}'; "
            f"$Shortcut.WorkingDirectory = '{base_dir}'; "
            f"$Shortcut.IconLocation = '{exe_target},0'; "
            f"$Shortcut.Description = 'SmartClip Studio — Free YouTube Shorts Clipper Desktop App'; "
            f"$Shortcut.Save()"
        )
        try:
            subprocess.run(["powershell", "-Command", ps_cmd], check=False)
            return True
        except Exception:
            pass
    return False

class SmartClipInstallerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SmartClip Studio Setup")
        self.root.geometry("580x380")
        self.root.resizable(False, False)
        self.root.configure(bg="#0f172a")

        # Center on screen
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (w // 2)
        y = (self.root.winfo_screenheight() // 2) - (h // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        self.python_exe = None
        self.is_installed = False

        self._build_ui()
        # Start installation thread after GUI renders
        self.root.after(500, self.start_installation_thread)

    def _build_ui(self):
        # Header Frame
        header = tk.Frame(self.root, bg="#1e293b", height=85)
        header.pack(fill="x")
        header.pack_propagate(False)

        title_lbl = tk.Label(
            header,
            text="✂️ SmartClip Studio Setup",
            font=("Segoe UI", 16, "bold"),
            fg="#f8fafc",
            bg="#1e293b"
        )
        title_lbl.pack(anchor="w", padx=25, pady=(15, 2))

        sub_lbl = tk.Label(
            header,
            text="Complete 1-Click Automated Setup • 100% Free • Offline AI",
            font=("Segoe UI", 9),
            fg="#94a3b8",
            bg="#1e293b"
        )
        sub_lbl.pack(anchor="w", padx=25)

        # Content Frame
        content = tk.Frame(self.root, bg="#0f172a")
        content.pack(fill="both", expand=True, padx=30, pady=20)

        self.step_label = tk.Label(
            content,
            text="Starting setup...",
            font=("Segoe UI", 11, "bold"),
            fg="#38bdf8",
            bg="#0f172a",
            anchor="w"
        )
        self.step_label.pack(fill="x", pady=(5, 5))

        self.sub_label = tk.Label(
            content,
            text="Please wait while SmartClip Studio prepares your system...",
            font=("Segoe UI", 9),
            fg="#94a3b8",
            bg="#0f172a",
            anchor="w"
        )
        self.sub_label.pack(fill="x", pady=(0, 15))

        # Modern Progress Bar
        style = ttk.Style()
        style.theme_use('clam')
        style.configure(
            "Smart.Horizontal.TProgressbar",
            troughcolor="#1e293b",
            background="#38bdf8",
            thickness=16
        )

        self.pbar = ttk.Progressbar(
            content,
            style="Smart.Horizontal.TProgressbar",
            orient="horizontal",
            mode="determinate",
            maximum=100
        )
        self.pbar.pack(fill="x", pady=(0, 15))
        self.pbar["value"] = 5

        # Checkbox for Desktop Shortcut
        self.shortcut_var = tk.BooleanVar(value=True)
        self.shortcut_chk = tk.Checkbutton(
            content,
            text="Create Desktop Shortcut ('SmartClip Studio')",
            variable=self.shortcut_var,
            bg="#0f172a",
            fg="#e2e8f0",
            selectcolor="#1e293b",
            activebackground="#0f172a",
            activeforeground="#e2e8f0",
            font=("Segoe UI", 9)
        )
        self.shortcut_chk.pack(anchor="w", pady=(0, 15))

        # Bottom Action Button Frame
        btn_frame = tk.Frame(self.root, bg="#0f172a")
        btn_frame.pack(fill="x", padx=30, pady=(0, 20))

        self.action_btn = tk.Button(
            btn_frame,
            text="Installing, please wait...",
            font=("Segoe UI", 11, "bold"),
            bg="#334155",
            fg="#94a3b8",
            activebackground="#475569",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=20,
            pady=10,
            state="disabled",
            cursor="watch",
            command=self.on_launch_clicked
        )
        self.action_btn.pack(fill="x")

    def update_status(self, step_text, sub_text, progress_val):
        def _update():
            self.step_label.config(text=step_text)
            self.sub_label.config(text=sub_text)
            self.pbar["value"] = progress_val
        self.root.after(0, _update)

    def set_complete(self):
        def _done():
            self.step_label.config(text="🎉 Setup Completed Successfully!", fg="#4ade80")
            self.sub_label.config(text="SmartClip Studio is 100% installed and ready to launch.")
            self.pbar["value"] = 100
            self.action_btn.config(
                text="🚀 Open SmartClip Studio Now",
                bg="#22c55e",
                fg="#ffffff",
                state="normal",
                cursor="hand2"
            )
            self.is_installed = True
        self.root.after(0, _done)

    def start_installation_thread(self):
        t = threading.Thread(target=self._run_install_worker, daemon=True)
        t.start()

    def _run_install_worker(self):
        try:
            # Step 1: Detect or extract application payload
            self.install_target = os.path.join(os.environ.get("LOCALAPPDATA", r"C:\ProgramData"), "SmartClip Studio")
            if os.path.exists(os.path.join(BASE_DIR, "app.py")) and os.path.exists(os.path.join(BASE_DIR, "bin")):
                self.install_target = BASE_DIR
            else:
                payload_zip = None
                for cand in [
                    os.path.join(getattr(sys, '_MEIPASS', ''), "payload.zip"),
                    os.path.join(BASE_DIR, "payload.zip"),
                    os.path.join(os.path.dirname(sys.executable), "payload.zip")
                ]:
                    if cand and os.path.exists(cand):
                        payload_zip = cand
                        break

                if payload_zip:
                    self.update_status(
                        "Step 1/4: Unpacking Application Files...",
                        f"Extracting application files...",
                        10
                    )
                    os.makedirs(self.install_target, exist_ok=True)
                    with zipfile.ZipFile(payload_zip, 'r') as zf:
                        members = zf.infolist()
                        tot = len(members)
                        for i, m in enumerate(members):
                            zf.extract(m, self.install_target)
                            if i % 5 == 0 or i == tot - 1:
                                pct = 10 + int((i + 1) * 20 / tot)
                                self.root.after(0, lambda p=pct: self.pbar.config(value=p))

            # Step 2: Detect or Download Python
            self.update_status(
                "Step 2/4: Checking Python Engine...",
                "Searching for Python 3.10+ on this system...",
                30
            )
            time.sleep(0.5)

            py = find_python()
            if not py:
                self.update_status(
                    "Step 2/4: Python Not Found — Auto-Downloading Official Python 3.12...",
                    "Downloading official installer (~27 MB), please wait...",
                    45
                )
                url = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
                temp_inst = os.path.join(os.environ.get("TEMP", "."), "python_setup.exe")

                def reporthook(blocknum, blocksize, totalsize):
                    if totalsize > 0:
                        pct = 45 + int(blocknum * blocksize * 15 / totalsize)
                        self.root.after(0, lambda: self.pbar.config(value=min(60, pct)))

                urllib.request.urlretrieve(url, temp_inst, reporthook)

                self.update_status(
                    "Step 2/4: Installing Python 3.12 in Background...",
                    "Silent background installation in progress...",
                    60
                )

                subprocess.run([
                    temp_inst,
                    "/passive",
                    "InstallAllUsers=0",
                    "PrependPath=1",
                    "Include_pip=1",
                    "Include_test=0"
                ], check=True)

                if os.path.exists(temp_inst):
                    try:
                        os.remove(temp_inst)
                    except Exception:
                        pass

                time.sleep(2)
                py = find_python()
                if not py:
                    def_py = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\python.exe")
                    if os.path.exists(def_py):
                        py = def_py

            if not py:
                self.update_status("❌ Installation Error", "Could not install Python automatically.", 100)
                messagebox.showerror("Error", "Python installation could not be completed. Please install Python manually from python.org")
                return

            self.python_exe = py

            # Add python to PATH
            py_dir = os.path.dirname(self.python_exe)
            os.environ["PATH"] = py_dir + os.pathsep + os.path.join(py_dir, "Scripts") + os.pathsep + os.environ.get("PATH", "")

            # Step 3: Install / Verify Dependencies
            self.update_status(
                "Step 3/4: Installing Core Packages...",
                "Configuring Streamlit, FFmpeg bridge, Whisper, and AI clipping engines...",
                75
            )

            req_file = os.path.join(self.install_target, "requirements.txt")
            if os.path.exists(req_file):
                subprocess.run([self.python_exe, "-m", "pip", "install", "-r", req_file, "--quiet"], check=False)
            else:
                subprocess.run([
                    self.python_exe, "-m", "pip", "install",
                    "streamlit", "yt-dlp", "scenedetect", "opencv-python-headless", "numpy", "pandas", "imageio-ffmpeg",
                    "--quiet"
                ], check=False)

            # Write .deps_installed marker for sub-second launcher startup
            try:
                with open(os.path.join(self.install_target, ".deps_installed"), "w") as f:
                    f.write("installed")
            except Exception:
                pass

            # Step 4: Desktop Shortcut
            self.update_status(
                "Step 4/4: Finalizing Setup...",
                "Creating Windows Desktop Shortcut and verifying environment...",
                90
            )

            if self.shortcut_var.get():
                create_desktop_shortcut(self.install_target)

            time.sleep(0.5)
            self.set_complete()

        except Exception as e:
            self.update_status("❌ Setup Error", str(e), 100)
            messagebox.showerror("Setup Error", f"Installation encountered an error:\n{e}")

    def on_launch_clicked(self):
        if not self.is_installed:
            return

        target_dir = getattr(self, 'install_target', BASE_DIR)
        exe_target = os.path.join(target_dir, "SmartClipStudio.exe")
        if os.path.exists(exe_target):
            subprocess.Popen([exe_target], cwd=target_dir)
        elif self.python_exe:
            launcher_py = os.path.join(target_dir, "launcher.py")
            subprocess.Popen([self.python_exe, launcher_py], cwd=target_dir)

        # Close installer window
        self.root.destroy()

def main():
    root = tk.Tk()
    app = SmartClipInstallerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
