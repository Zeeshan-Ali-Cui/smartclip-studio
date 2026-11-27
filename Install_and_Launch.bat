@echo off
title SmartClip Studio — 1-Click Installer and Launcher
cd /d "%~dp0"
echo ============================================================
echo      ✂️ SmartClip Studio — Universal Installer & Launcher
echo ============================================================
echo.
echo [1/4] Checking Python on this computer...

:: Check if python command works and is not the WindowsApps stub
set "PY_CMD="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
) else if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" (
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
) else if exist "C:\Program Files\Python312\python.exe" (
    set "PY_CMD=C:\Program Files\Python312\python.exe"
) else (
    for /f "tokens=*" %%i in ('where python 2^>nul') do (
        echo "%%i" | findstr /i /c:"WindowsApps" >nul
        if errorlevel 1 (
            "%%i" -c "import sys; print(sys.version)" >nul 2>&1
            if not errorlevel 1 (
                if not defined PY_CMD set "PY_CMD=%%i"
            )
        )
    )
)

if not defined PY_CMD (
    echo [!] Functional Python is not installed.
    echo [+] Downloading official Python 3.12 installer from python.org...
    echo     (Please wait ~20-30 seconds)...
    
    :: Try curl first (Windows 10/11 built-in)
    curl.exe -L -o "%TEMP%\python_setup.exe" "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" >nul 2>&1
    if not exist "%TEMP%\python_setup.exe" (
        :: Fallback to PowerShell
        powershell -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile '%TEMP%\python_setup.exe' -UseBasicParsing"
    )

    if not exist "%TEMP%\python_setup.exe" (
        echo [X] Download failed. Please download Python from https://www.python.org/downloads/
        pause
        exit /b 1
    )

    echo [+] Installing Python silently...
    "%TEMP%\python_setup.exe" /passive InstallAllUsers=0 PrependPath=1 Include_pip=1
    del "%TEMP%\python_setup.exe" >nul 2>&1
    
    :: Set installed Python path
    set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
    echo [+] Python installed successfully!
) else (
    echo [+] Python verified: %PY_CMD%
)

echo.
echo [2/4] Verifying and installing required packages...
"%PY_CMD%" -m pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [!] Installing core dependencies...
    "%PY_CMD%" -m pip install streamlit yt-dlp scenedetect opencv-python-headless numpy pandas imageio-ffmpeg --quiet
)
echo [+] All dependencies are installed and ready!

echo.
echo [3/4] Creating Windows Desktop Shortcut...
powershell -Command "$WshShell = New-Object -comObject WScript.Shell; $Shortcut = $WshShell.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\SmartClip Studio.lnk'); $Shortcut.TargetPath = '%~dp0SmartClipStudio.exe'; $Shortcut.WorkingDirectory = '%~dp0'; $Shortcut.Description = 'SmartClip Studio — Free YouTube Shorts Clipper'; $Shortcut.Save()"
echo [+] Desktop Shortcut created on your Desktop!

echo.
echo [4/4] Launching SmartClip Studio...
echo ============================================================
start "" "%~dp0SmartClipStudio.exe"
exit
