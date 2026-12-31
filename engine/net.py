"""Small HTTP helpers (standard library only, so nothing needs installing)."""
import gzip
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from threading import Lock

USER_AGENT = "FreightLeadEngine/1.0 (B2B shipper research; respects robots.txt)"
BROWSER_UA = USER_AGENT

_ctx = ssl.create_default_context()
_ctx_loose = ssl.create_default_context()
_ctx_loose.check_hostname = False
_ctx_loose.verify_mode = ssl.CERT_NONE


def _open(url, data=None, headers=None, timeout=20, loose=False):
    h = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    resp = urllib.request.urlopen(req, timeout=timeout, context=_ctx_loose if loose else _ctx)
    raw = resp.read(2_000_000)
    if resp.headers.get("Content-Encoding") == "gzip":
        try:
            raw = gzip.decompress(raw)
        except Exception:
            pass
    return resp, raw


def get_json(url, params=None, headers=None, timeout=30, data=None):
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    try:
        _, raw = _open(url, data=data, headers=h, timeout=timeout)
    except urllib.error.URLError as e:
        # Some Python installs (python.org on Mac) ship without certificates; public read-only data, so retry.
        if isinstance(getattr(e, "reason", None), ssl.SSLError):
            _, raw = _open(url, data=data, headers=h, timeout=timeout, loose=True)
        else:
            raise
    return json.loads(raw.decode("utf-8", "replace"))


def get_html(url, timeout=12):
    """Return (final_url, html_text) or (None, None). Tries https then http."""
    for loose in (False, True):
        try:
            resp, raw = _open(url, headers={"Accept": "text/html,*/*"}, timeout=timeout, loose=loose)
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype and "text" not in ctype and ctype:
                return None, None
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.geturl(), raw.decode(charset, "replace")
        except ssl.SSLError:
            continue
        except urllib.error.URLError as e:
            if isinstance(getattr(e, "reason", None), ssl.SSLError):
                continue
            return None, None
        except Exception:
            return None, None
    return None, None


_robots = {}
_robots_lock = Lock()


def allowed_by_robots(url):
    """True if robots.txt lets us fetch this URL (missing robots.txt = allowed)."""
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    with _robots_lock:
        rp = _robots.get(base)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        try:
            _, raw = _open(base + "/robots.txt", timeout=8, loose=True)
            rp.parse(raw.decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as e:
            # RFC 9309: a 4xx robots.txt means "no rules" (allowed); a 5xx means "stay out"
            rp.parse(["User-agent: *", "Disallow: /"] if e.code >= 500 else [])
        except Exception:
            rp.parse([])
        with _robots_lock:
            _robots[base] = rp
    try:
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True
