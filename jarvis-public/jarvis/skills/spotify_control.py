# jarvis/skills/spotify_control.py
"""Spotify playback: search and play songs or albums, pause, resume, skip.
One-time setup:   python3 -m jarvis.skills.spotify_control setup
                  python3 -m jarvis.skills.spotify_control login
Tokens refresh automatically. Playback needs Spotify Premium and an open Spotify device."""
import base64
import getpass
import http.server
import json
import os
import re
import secrets
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from .. import settings

NAME = "spotify_control"
ORDER = 25
ABILITY = "search and play songs, albums, EPs, or playlists on Spotify"

API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
AUTH_URL = "https://accounts.spotify.com/authorize"
SCOPES = "user-modify-playback-state user-read-playback-state"
DEFAULT_REDIRECT = "http://127.0.0.1:8888/callback"

_ssl_ctx = []

_SAY = {
    "no_credentials": "Spotify is not set up yet, sir. Run the Spotify setup in Terminal first.",
    "not_logged_in": "Spotify is not connected yet, sir. Run the Spotify login in Terminal first.",
    "auth": "Spotify has refused my access, sir. Please run the Spotify login again.",
    "premium": "Spotify playback needs a Premium account, sir.",
    "denied": "Spotify will not allow that on this account, sir.",
    "no_device": "I can't see an active device, sir. Open Spotify, start anything, and ask again.",
    "network": "I can't reach Spotify just now, sir.",
    "rate_limited": "Spotify is asking me to slow down, sir. Give it a moment.",
    "config": "I could not read config.json safely, sir, so I have left it untouched.",
    "failed": "Spotify did not cooperate, sir. The Terminal window has the detail.",
}


class SpotifyError(Exception):
    def __init__(self, kind, message=""):
        Exception.__init__(self, message or kind)
        self.kind = kind


_PAUSE = re.compile(r"^pause(?:\s+(?:the\s+)?(?:music|song|track|playback|spotify))?$", re.IGNORECASE)
_NEXT = re.compile(r"^(?:skip(?:\s+(?:this|the))?\s+(?:song|track)|next\s+(?:song|track))$", re.IGNORECASE)
_ALBUM = re.compile(r"^play\s+(?:the\s+)?album\s+(.+?)(?:\s+by\s+(.+))?$", re.IGNORECASE)
_RESUME = re.compile(r"^play(?:\s+(?:some\s+)?(?:music|songs?|something|spotify))?$", re.IGNORECASE)
_TRACK_BY = re.compile(r"^play\s+(?:the\s+(?:song|track)\s+)?(.+)\s+by\s+(.+)$", re.IGNORECASE)
_PLAY_ANY = re.compile(r"^play\s+(.+)$", re.IGNORECASE)
_CONTAINER = re.compile(r"^play\s+(?:(?:the|my|a)\s+)?(album|ep|playlist)\s+(.+?)(?:\s+by\s+(.+))?$", re.IGNORECASE)
_CONTAINER_TAIL = re.compile(r"^play\s+(?:(?:the|my)\s+)?(.+?)\s+(album|ep|playlist)$", re.IGNORECASE)


def _container_cmd(word, query, artist):
    word = (word or "").lower()
    query = (query or "").strip()
    if not query:
        return None
    if word == "playlist":
        return {"action": "playlist", "query": query, "artist": ""}
    return {"action": "album", "query": query, "artist": (artist or "").strip()}


def _norm(text):
    t = (text or "").strip()
    t = re.sub(r"^(?:hey|hi|ok|okay|yo)[,\s]+jarvis[,\s]+", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^jarvis[,:]?\s+", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^(?:can|could|would|will)\s+you\s+", "", t, flags=re.IGNORECASE)
    t = re.sub(r"[\s,]+please$", "", t, flags=re.IGNORECASE)
    return re.sub(r"[\s.!?,]+$", "", t).strip()


def parse_command(text):
    t = _norm(text)
    if not t:
        return None
    if _PAUSE.match(t):
        return {"action": "pause"}
    if _NEXT.match(t):
        return {"action": "next"}
    m = _CONTAINER.match(t)
    if m:
        return _container_cmd(m.group(1), m.group(2), m.group(3))
    m = _CONTAINER_TAIL.match(t)
    if m:
        return _container_cmd(m.group(2), m.group(1), None)
    if _RESUME.match(t):
        return {"action": "resume"}
    m = _TRACK_BY.match(t)
    if m:
        return {"action": "track", "query": m.group(1).strip(), "artist": m.group(2).strip()}
    m = _PLAY_ANY.match(t)
    if m:
        return {"action": "track", "query": m.group(1).strip(), "artist": ""}
    return None


def matches(text):
    return parse_command(text) is not None


def _ssl_context():
    if not _ssl_ctx:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:
            pass
        _ssl_ctx.append(ctx)
    return _ssl_ctx[0]


def _send(method, url, headers=None, data=None, timeout=10.0):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        try:
            body = err.read()
        except Exception:
            body = b""
        return err.code, body
    except (urllib.error.URLError, OSError, ValueError) as err:
        raise SpotifyError("network", str(err))


def _json(raw):
    try:
        data = json.loads((raw or b"{}").decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        raise SpotifyError("failed", "bad JSON from Spotify")
    return data if isinstance(data, dict) else {}


def _basic(sp):
    raw = ("%s:%s" % (sp.get("client_id", ""), sp.get("client_secret", ""))).encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _save_spotify(updates):
    path = Path(settings.CONFIG_PATH)
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise SpotifyError("config", "config.json could not be read")
        if not isinstance(data, dict):
            raise SpotifyError("config", "config.json is not an object")
    section = data.get("spotify") if isinstance(data.get("spotify"), dict) else {}
    section.update(updates)
    data["spotify"] = section
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass
    return section


def _ensure_token(cfg, force=False):
    sp = cfg.get("spotify") or {}
    if not sp.get("client_id") or not sp.get("client_secret"):
        raise SpotifyError("no_credentials")
    fresh = float(sp.get("expires_at") or 0) > time.time() + 60
    if sp.get("access_token") and fresh and not force:
        return sp["access_token"]
    if not sp.get("refresh_token"):
        raise SpotifyError("not_logged_in")
    body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": sp["refresh_token"]})
    status, raw = _send("POST", TOKEN_URL, {
        "Authorization": _basic(sp),
        "Content-Type": "application/x-www-form-urlencoded",
    }, body.encode("utf-8"))
    if status != 200:
        raise SpotifyError("auth", "token refresh failed (HTTP %s)" % status)
    tok = _json(raw)
    if not tok.get("access_token"):
        raise SpotifyError("auth", "no access token returned")
    updates = {"access_token": tok["access_token"],
               "expires_at": time.time() + int(tok.get("expires_in", 3600))}
    if tok.get("refresh_token"):
        updates["refresh_token"] = tok["refresh_token"]
    sp.update(updates)
    _save_spotify(updates)
    return sp["access_token"]


def _api(cfg, method, path, params=None, body=None, _retry=True):
    token = _ensure_token(cfg)
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Authorization": "Bearer " + token}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    status, raw = _send(method, url, headers, data)
    if status == 401 and _retry:
        _ensure_token(cfg, force=True)
        return _api(cfg, method, path, params, body, _retry=False)
    return status, raw


def _raise_for(status, raw):
    text = (raw or b"").decode("utf-8", "replace")
    upper = text.upper()
    if status == 401:
        raise SpotifyError("auth", text[:200])
    if status == 403:
        raise SpotifyError("premium" if "PREMIUM" in upper else "denied", text[:200])
    if status == 404 and ("DEVICE" in upper):
        raise SpotifyError("no_device", text[:200])
    if status == 429:
        raise SpotifyError("rate_limited", text[:200])
    raise SpotifyError("failed", "HTTP %s %s" % (status, text[:200]))


def _ok_or_raise(status, raw):
    if status not in (200, 202, 204):
        _raise_for(status, raw)


def _device_id(cfg):
    status, raw = _api(cfg, "GET", "/me/player/devices")
    if status != 200:
        _raise_for(status, raw)
    devices = [d for d in (_json(raw).get("devices") or []) if isinstance(d, dict) and d.get("id")]
    sp = (cfg.get("spotify") or {})
    # First, use configured device_id if set
    configured = sp.get("device_id")
    if configured:
        for d in devices:
            if d.get("id") == configured:
                return d["id"]
    # Then look for active device
    for d in devices:
        if d.get("is_active"):
            return d["id"]
    # Then try to match by device_name in config
    wanted_name = sp.get("device_name")
    if not wanted_name:
        wanted_name = socket.gethostname()
    for d in devices:
        if d.get("name") == wanted_name:
            return d["id"]
    return None


def _q(s):
    return re.sub(r"\s+", " ", (s or "").replace('"', " ")).strip()


def _search(cfg, kind, cmd):
    artist = cmd.get("artist", "")
    attempts = []
    if kind == "album":
        q = 'album:"%s"' % _q(cmd["query"])
        if artist:
            q += ' artist:"%s"' % _q(artist)
        attempts.append(q)
    elif artist and kind == "track":
        attempts.append('track:"%s" artist:"%s"' % (_q(cmd["query"]), _q(artist)))
    attempts.append(" ".join(x for x in (cmd["query"], artist) if x))
    for q in attempts:
        status, raw = _api(cfg, "GET", "/search", params={"q": q, "type": kind, "limit": 5})
        if status != 200:
            _raise_for(status, raw)
        items = (_json(raw).get(kind + "s") or {}).get("items") or []
        items = [i for i in items if isinstance(i, dict) and i.get("uri")]
        if items:
            return items[0]
    return None


def _names(item):
    return ", ".join(a.get("name", "") for a in (item.get("artists") or [])
                     if isinstance(a, dict) and a.get("name"))


def _spoken_play(kind, item):
    name = item.get("name") or "that"
    if kind == "playlist":
        return "Playing the playlist %s, sir." % name
    artist = _names(item)
    by = " by %s" % artist if artist else ""
    if kind == "album":
        return "Playing the album %s%s, sir." % (name, by)
    return "Playing %s%s, sir." % (name, by)


def _now_playing(kind, item):
    if kind == "playlist":
        images = item.get("images") or []
        album = ""
        artist = ((item.get("owner") or {}).get("display_name")) or "Playlist"
    elif kind == "album":
        images = item.get("images") or []
        album = ""
        artist = _names(item)
    else:
        album = (item.get("album") or {}).get("name") or ""
        images = (item.get("album") or {}).get("images") or []
        artist = _names(item)
    image = ""
    if images and isinstance(images[0], dict):
        image = images[0].get("url") or ""
    return {"state": "playing", "title": item.get("name") or "", "artist": artist,
            "album": album, "image": image, "kind": kind}


def _result(answer, now_playing=None, error_kind=None):
    out = {"answer": answer, "key_points": [], "sources": [], "nodes": [],
           "is_note_query": False, "now_playing": now_playing}
    if error_kind:
        out["error_kind"] = error_kind
    return out


def _fetch_live_playing(cfg, initial_now=None):
    now = initial_now or {"state": "playing", "title": "", "artist": "", "album": "", "image": ""}
    try:
        # Give Spotify a moment to update its current track
        time.sleep(0.6)
        status, raw = _api(cfg, "GET", "/me/player/currently-playing")
        if status == 200:
            data = _json(raw)
            track = data.get("item")
            if isinstance(track, dict) and track.get("name"):
                now["title"] = track.get("name")
                artists = ", ".join(a.get("name", "") for a in (track.get("artists") or [])
                                   if isinstance(a, dict) and a.get("name"))
                if artists:
                    now["artist"] = artists
                alb = (track.get("album") or {}).get("name")
                if alb:
                    now["album"] = alb
                imgs = (track.get("album") or {}).get("images") or []
                if imgs and isinstance(imgs[0], dict) and imgs[0].get("url"):
                    now["image"] = imgs[0].get("url")
    except SpotifyError:
        pass
    return now


def _run(cfg, cmd):
    action = cmd["action"]
    if action == "pause":
        status, raw = _api(cfg, "PUT", "/me/player/pause")
        _ok_or_raise(status, raw)
        return _result("Paused, sir.", {"state": "paused"})
    if action == "next":
        status, raw = _api(cfg, "POST", "/me/player/next")
        _ok_or_raise(status, raw)
        return _result("Next track, sir.", _fetch_live_playing(cfg))
    if action == "resume":
        device = _device_id(cfg)
        if device is None:
            return _result("Spotify is not open on this computer, sir.")
        status, raw = _api(cfg, "PUT", "/me/player/play", params={"device_id": device})
        _ok_or_raise(status, raw)
        return _result("Resuming the music, sir.", _fetch_live_playing(cfg))
    kind = action if action in ("album", "playlist") else "track"
    item = _search(cfg, kind, cmd)
    if item is None:
        return _result("I could not find %s on Spotify, sir. Shall we try different words?" % cmd["query"])
    device = _device_id(cfg)
    if device is None:
        return _result("Spotify is not open on this computer, sir.")
    body = {"context_uri": item["uri"]} if kind in ("album", "playlist") else {"uris": [item["uri"]]}
    status, raw = _api(cfg, "PUT", "/me/player/play", params={"device_id": device}, body=body)
    _ok_or_raise(status, raw)
    now = _now_playing(kind, item)
    if kind in ("album", "playlist"):
        now = _fetch_live_playing(cfg, now)
    return _result(_spoken_play(kind, item), now)


def handle(ctx):
    cmd = parse_command(ctx.text)
    if cmd is None:
        return _result("I did not catch which music you meant, sir.")
    try:
        return _run(ctx.cfg or {}, cmd)
    except SpotifyError as err:
        print("[spotify] %s: %s" % (err.kind, err))
        return _result(_SAY.get(err.kind, _SAY["failed"]), error_kind=err.kind)


def _setup():
    print("Spotify setup. Paste the values from developer.spotify.com. The secret is typed hidden.")
    client_id = input("Client ID: ").strip()
    secret = getpass.getpass("Client secret (hidden): ").strip()
    redirect = input("Redirect URI [%s]: " % DEFAULT_REDIRECT).strip() or DEFAULT_REDIRECT
    if not client_id or not secret:
        print("Nothing saved: the Client ID and secret are both needed.")
        return 1
    _save_spotify({"client_id": client_id, "client_secret": secret, "redirect_uri": redirect})
    print("Saved to config.json. Next: python3 -m jarvis.skills.spotify_control login")
    return 0


def _login():
    cfg = settings.load_config()
    sp = cfg.get("spotify") or {}
    if not sp.get("client_id") or not sp.get("client_secret"):
        print("Run setup first: python3 -m jarvis.skills.spotify_control setup")
        return 1
    redirect = sp.get("redirect_uri") or DEFAULT_REDIRECT
    parts = urllib.parse.urlparse(redirect)
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost") or not parts.port:
        print("redirect_uri must look like http://127.0.0.1:8888/callback")
        return 1
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": sp["client_id"], "response_type": "code", "redirect_uri": redirect,
        "scope": SCOPES, "state": state, "show_dialog": "true"})
    got = {}

    class Callback(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            req = urllib.parse.urlparse(self.path)
            if req.path == parts.path:
                got.update({k: v[0] for k, v in urllib.parse.parse_qs(req.query).items()})
            msg = ("Jarvis is connected to Spotify. You can close this window." if got.get("code")
                   else "Spotify login was not completed. Return to Terminal.")
            data = ("<html><body style='font-family:-apple-system;background:#04070e;color:#e8f1f8'>"
                    "<p>%s</p></body></html>" % msg).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", parts.port), Callback)
    server.timeout = 1
    print("Opening Spotify login in your browser. If nothing opens, visit:")
    print(url)
    webbrowser.open(url)
    deadline = time.time() + 180
    try:
        while not got and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()

    if not got:
        print("No answer from Spotify within 3 minutes. Run login again.")
        return 1
    if got.get("error"):
        print("Spotify said no: %s" % got["error"])
        return 1
    if got.get("state") != state or not got.get("code"):
        print("The login did not match this request. Run login again.")
        return 1
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": got["code"],
                                   "redirect_uri": redirect})
    status, raw = _send("POST", TOKEN_URL, {
        "Authorization": _basic(sp),
        "Content-Type": "application/x-www-form-urlencoded",
    }, body.encode("utf-8"))
    if status != 200:
        print("Spotify refused the login code (HTTP %s)." % status)
        return 1
    tok = _json(raw)
    if not tok.get("access_token") or not tok.get("refresh_token"):
        print("Spotify did not return tokens. Run login again.")
        return 1
    _save_spotify({"access_token": tok["access_token"], "refresh_token": tok["refresh_token"],
                   "expires_at": time.time() + int(tok.get("expires_in", 3600))})
    print("Spotify is connected. Jarvis can now play music.")
    return 0


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    command = args[0] if args else ""
    try:
        if command == "setup":
            return _setup()
        if command == "login":
            return _login()
    except SpotifyError as err:
        print("Spotify: %s" % _SAY.get(err.kind, str(err)))
        return 1
    print("Usage: python3 -m jarvis.skills.spotify_control setup | login")
    return 1


if __name__ == "__main__":
    sys.exit(main())
