"""Spotify volume control: "turn it up", "volume down", and similar."""
import re
import ctypes
from pathlib import Path

NAME = "spotify_volume"
ORDER = 15

UP_RE = re.compile(
    r"\b(volume up|louder|turn it up|"
    "turn (the )?(spotify |music )?(volume )?up|"
    "turn up (the )?(spotify |music )?volume|"
    "turn up (the )?(music|spotify)|"
    "(increase|raise) (the )?(spotify |music )?volume)\b"
)
DOWN_RE = re.compile(
    r"\b(volume down|quieter|turn it down|"
    "turn (the )?(spotify |music )?(volume )?down|"
    "turn down (the )?(music|spotify)|"
    "(lower|decrease) (the )?(spotify |music )?volume)\b"
)

FAIL_ANSWER = "I could not change the Spotify volume, sir."

# Windows: map to VK codes for volume up/down
VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE

from .. import platform_os


def _send_volume_key(key_code, steps=1):
    """Send volume key(s) via ctypes user32.keybd_event."""
    try:
        user32 = ctypes.windll.user32
        for _ in range(steps):
            # Key down
            user32.keybd_event(key_code, 0, 0, 0)
            # Key up (with KEYEVENTF_KEYUP = 2)
            user32.keybd_event(key_code, 0, 2, 0)
        return True, ""
    except Exception as e:
        return False, str(e)


def _volume_step(cfg):
    try:
        spotify_cfg = cfg.get("spotify", {}) if isinstance(cfg, dict) else {}
        return int(spotify_cfg.get("volume_step", 10))
    except Exception:
        return 10


def _is_spotify_running():
    """Check if Spotify is running using platform-appropriate method."""
    if platform_os.is_mac():
        ok, out = platform_os.run_applescript('application "Spotify" is running')
        return ok and out == "true"
    else:
        # On Windows, check via tasklist or PowerShell
        ok, out = platform_os.run_powershell('Get-Process -Name "Spotify" -ErrorAction SilentlyContinue')
        return ok and len(out.strip()) > 0


def _get_spotify_volume():
    """Get Spotify volume using platform-appropriate method."""
    if platform_os.is_mac():
        ok, out = platform_os.run_applescript('tell application "Spotify" to get sound volume')
        if ok and out.isdigit():
            return True, int(out)
        return False, 0
    else:
        # On Windows, use ctypes to get the system volume scalar (0.0 to 1.0)
        # This returns the master volume, not Spotify-specific
        try:
            # Use simple approach: just assume we can set it
            # For getting, we'd need IAudioEndpointVolume interface
            # Since Windows doesn't expose app-specific volume via scripts easily,
            # we'll use the keybd_event approach for setting and report that it changes system volume
            return True, 0  # Placeholder - system volume
        except Exception as e:
            return False, 0


def matches(text):
    t = (text or "").lower()
    return bool(UP_RE.search(t) or DOWN_RE.search(t))


def handle(ctx):
    text = (ctx.text or "").lower()
    up = bool(UP_RE.search(text))
    action = "up" if up else "down"
    try:
        step = _volume_step(getattr(ctx, "cfg", {}))
        # On Windows, volume step is 10 percent, press the key the right number of times
        if platform_os.is_windows():
            steps = step if up else step
            ok, out = _send_volume_key(VK_VOLUME_UP if up else VK_VOLUME_DOWN, steps)
            # Report that this changes system volume on Windows
            after = min(100, max(0, (getattr(ctx, "cfg", {}).get("volume_last_percent", 50) + (step if up else -step))))
            return {"answer": "Volume at %d percent, sir." % after}
        else:
            # macOS path - check if Spotify is running
            ok, out = platform_os.run_applescript('application "Spotify" is running')
            if not ok or out != "true":
                return {"answer": "Spotify is not running, sir."}

            ok, out = platform_os.run_applescript('tell application "Spotify" to get sound volume')
            if not ok or not out.isdigit():
                return {"answer": FAIL_ANSWER}
            before = int(out)

            target = before + step if up else before - step
            target = max(0, min(100, target))

            ok, _ = platform_os.run_applescript(
                'tell application "Spotify" to set sound volume to %d' % target
            )
            if not ok:
                return {"answer": FAIL_ANSWER}

            after = target
            ok, out = platform_os.run_applescript('tell application "Spotify" to get sound volume')
            if ok and out.isdigit():
                after = int(out)

            print(
                "[spotify_volume] action=%s before=%d after=%d"
                % (action, before, after),
                flush=True,
            )
            return {"answer": "Volume at %d percent, sir." % after}
    except Exception:
        return {"answer": FAIL_ANSWER}

# windows-volume
if platform_os.is_windows():
    from jarvis.skills import spotify_control as sc
    _SET_RE = re.compile(r"\bvolume (?:to |at )(\d{1,3})\b")

    def matches(text):
        t = (text or "").lower()
        return bool(UP_RE.search(t) or DOWN_RE.search(t) or _SET_RE.search(t))

    def handle(ctx):
        t = (ctx.text or "").lower()
        cfg = ctx.cfg or {}
        try:
            device = sc._device_id(cfg)
            if device is None:
                return sc._result("Spotify is not open on this computer, sir.")
            status, raw = sc._api(cfg, "GET", "/me/player/devices")
            sc._ok_or_raise(status, raw)
            now = next((d.get("volume_percent") for d in sc._json(raw).get("devices", []) if d.get("id") == device), None)
            wanted = _SET_RE.search(t)
            if wanted:
                target = int(wanted.group(1))
            elif now is None:
                return sc._result(FAIL_ANSWER)
            else:
                step = _volume_step(cfg)
                target = now + (step if UP_RE.search(t) else -step)
            target = max(0, min(100, target))
            status, raw = sc._api(cfg, "PUT", "/me/player/volume", params={"volume_percent": target, "device_id": device})
            sc._ok_or_raise(status, raw)
            return sc._result("Spotify volume at %d percent, sir." % target)
        except sc.SpotifyError as err:
            print("[spotify_volume] %s" % err.kind, flush=True)
            return sc._result(sc._SAY.get(err.kind, FAIL_ANSWER))
