"""Freight Lead Engine: starts a small private web page on this computer only.

Run:  python3 app.py     (or double-click the Start file)
Then the page opens at http://127.0.0.1:8765 in your browser.
"""
import base64
import hmac
import json
import os
import sys
import threading
import time
import urllib.parse
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import store, run as runner  # noqa: E402
from engine.industries import INDUSTRIES, STATES  # noqa: E402
from engine.xlsx import emails_from_upload  # noqa: E402

# On a cloud host (e.g. Render) PORT is set for us; locally we keep 8765.
CLOUD = "PORT" in os.environ
PORT = int(os.environ.get("PORT", 8765))
HOST = "0.0.0.0" if CLOUD else "127.0.0.1"
# If APP_PASSWORD is set, the whole site asks for it (any username works).
PASSWORD = os.environ.get("APP_PASSWORD", "")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

JOB = {"running": False, "log": [], "file": None, "count": 0, "stop": False, "started": 0}
JOB_LOCK = threading.Lock()


def log(msg):
    with JOB_LOCK:
        JOB["log"].append(time.strftime("%H:%M:%S ") + msg)


def start_job(industry, state, count, include_risky):
    def work():
        try:
            leads, path = runner.run(industry, state, count, include_risky, log=log, stop=lambda: JOB["stop"])
            with JOB_LOCK:
                JOB["file"] = os.path.basename(path) if path else None
                JOB["count"] = len(leads)
        except Exception as e:
            log(f"Something went wrong: {e}")
        finally:
            with JOB_LOCK:
                JOB["running"] = False
    with JOB_LOCK:
        JOB.update(running=True, log=[], file=None, count=0, stop=False, started=time.time())
    threading.Thread(target=work, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        if not PASSWORD:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                _, _, pw = base64.b64decode(h[6:]).decode("utf-8", "replace").partition(":")
                if hmac.compare_digest(pw.encode(), PASSWORD.encode()):
                    return True
            except Exception:
                pass
        self._send(401, "Password required", "text/plain; charset=utf-8",
                   {"WWW-Authenticate": 'Basic realm="Freight Lead Engine", charset="UTF-8"'})
        return False

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        if not self._authorized():
            return
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(WEB, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/options":
            s = store.settings()
            return self._send(200, {
                "industries": list(INDUSTRIES), "states": STATES,
                "per_day": s.get("per_day", 50), "found_today": store.found_today(),
                "existing": len(store.existing_emails()), "dnc": store.dnc(),
                "total": len(store.leads()), "has_token": bool(s.get("fmcsa_app_token")),
            })
        if u.path == "/api/job":
            with JOB_LOCK:
                return self._send(200, {k: JOB[k] for k in ("running", "log", "file", "count")})
        if u.path == "/api/leads":
            rows = store.leads()
            rows.sort(key=lambda r: (r.get("date_found", ""), -r.get("tier", 9)), reverse=True)
            return self._send(200, rows)
        if u.path == "/api/download":
            name = os.path.basename(q.get("file", [""])[0])
            path = os.path.join(store.OUTPUT, name)
            if not name or not os.path.exists(path):
                return self._send(404, {"error": "not found"})
            with open(path, "rb") as f:
                return self._send(200, f.read(),
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
        if u.path == "/api/export-all":
            rows = [r for r in store.leads() if r.get("status") != "dnc"]
            name = f"All leads tracker {date.today().isoformat()}.xlsx"
            path = os.path.join(store.OUTPUT, name)
            runner.write_leads_file(path, rows)
            with open(path, "rb") as f:
                return self._send(200, f.read(),
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
        if u.path == "/api/open-folder":
            if CLOUD:  # no folder to open on a server; use the download buttons
                return self._send(200, {"ok": False})
            try:
                if sys.platform == "darwin":
                    os.system(f'open "{store.OUTPUT}"')
                elif os.name == "nt":
                    os.startfile(store.OUTPUT)  # type: ignore[attr-defined]
                else:
                    os.system(f'xdg-open "{store.OUTPUT}"')
            except Exception:
                pass
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._authorized():
            return
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/run":
            d = json.loads(self._body() or b"{}")
            if JOB["running"]:
                return self._send(409, {"error": "A search is already running."})
            count = max(1, min(int(d.get("count", 10)), 200))
            start_job(d.get("industry", "Any industry"), d.get("state", "TX"), count, bool(d.get("include_risky")))
            return self._send(200, {"ok": True})
        if u.path == "/api/stop":
            JOB["stop"] = True
            return self._send(200, {"ok": True})
        if u.path == "/api/upload-existing":
            name = urllib.parse.unquote(self.headers.get("X-Filename", "upload.csv"))
            try:
                emails = emails_from_upload(name, self._body())
            except Exception as e:
                return self._send(400, {"error": f"Couldn't read that file ({e}). Save it as .xlsx or .csv and try again."})
            added, total = store.add_existing(emails)
            return self._send(200, {"found": len(emails), "added": added, "total": total})
        if u.path == "/api/dnc":
            d = json.loads(self._body() or b"{}")
            store.set_dnc(d.get("entries", []))
            for r in store.leads():
                if store.is_dnc(r.get("email"), r.get("website"), store.dnc()):
                    store.update_lead(r["id"], {"status": "dnc"})
            return self._send(200, {"ok": True, "dnc": store.dnc()})
        if u.path == "/api/lead":
            d = json.loads(self._body() or b"{}")
            if d.get("status") == "dnc":
                lead = next((r for r in store.leads() if r["id"] == d["id"]), None)
                if lead:
                    store.set_dnc(store.dnc() + [lead["email"]])
            store.update_lead(d.get("id"), d)
            return self._send(200, {"ok": True})
        if u.path == "/api/settings":
            d = json.loads(self._body() or b"{}")
            store.save_settings({k: d[k] for k in ("fmcsa_app_token", "per_day") if k in d})
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


def main():
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        print("The app is already running. Opening it in your browser…")
        webbrowser.open(f"http://127.0.0.1:{PORT}")
        return
    url = f"http://127.0.0.1:{PORT}"
    if CLOUD:
        print(f"Freight Lead Engine running on {HOST}:{PORT}"
              + ("" if PASSWORD else "  (WARNING: no APP_PASSWORD set)"), flush=True)
        server.serve_forever()
        return
    print("=" * 60)
    print(" Freight Lead Engine is running.")
    print(f" Your browser should open {url}")
    print(" Keep this window open while you use it. Close it to quit.")
    print("=" * 60)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
