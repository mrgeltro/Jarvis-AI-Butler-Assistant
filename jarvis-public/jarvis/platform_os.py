import sys
import subprocess
import os
from pathlib import Path

def is_windows():
    return sys.platform == "win32"

def is_mac():
    return sys.platform == "darwin"

def run_applescript(script):
    """Run one AppleScript line. Returns (ok, output). Used only on macOS."""
    if not is_mac():
        return False, "Not on macOS"
    try:
        proc = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return False, proc.stderr.strip()
        return True, proc.stdout.strip()
    except Exception as e:
        return False, str(e)

def run_powershell(command):
    """Run a PowerShell command and return (ok, output)."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return False, proc.stderr.strip()
        return True, proc.stdout.strip()
    except Exception as e:
        return False, str(e)

def get_project_root():
    """Read the project folder from the code's own location."""
    return Path(__file__).resolve().parent.parent

def open_browser(url):
    """Open Chrome (preferred) or default browser to the given URL."""
    if is_windows():
        # Try to find Chrome on Windows
        chrome_paths = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ]
        for path in chrome_paths:
            if os.path.exists(path):
                subprocess.Popen([path, url])
                return True
        # Fallback to start command which uses default browser
        os.system(f"start {url}")
    else:
        # macOS
        subprocess.run(["open", "-a", "Google Chrome", url], check=False) or \
        subprocess.run(["open", url], check=False)
    return True
