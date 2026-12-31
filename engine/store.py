"""Everything the app remembers lives in the 'data' folder as plain files."""
import json
import os
import threading
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# DATA_DIR lets a cloud host point this at a permanent disk.
_BASE = os.environ.get("DATA_DIR") or ROOT
DATA = os.path.join(_BASE, "data")
OUTPUT = os.path.join(_BASE, "Daily Lead Sheets")
os.makedirs(DATA, exist_ok=True)
os.makedirs(OUTPUT, exist_ok=True)

LEADS = os.path.join(DATA, "all_leads.json")
EXISTING = os.path.join(DATA, "my_existing_emails.txt")
DNC = os.path.join(DATA, "do_not_contact.txt")
SETTINGS = os.path.join(DATA, "settings.json")
SEEN = os.path.join(DATA, "companies_already_checked.json")

_lock = threading.RLock()


def _read_json(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
    os.replace(tmp, p)


def _read_lines(p):
    try:
        with open(p, encoding="utf-8") as f:
            return [l.strip().lower() for l in f if l.strip()]
    except Exception:
        return []


def leads():
    with _lock:
        return _read_json(LEADS, [])


def save_leads(rows):
    with _lock:
        _write_json(LEADS, rows)


def add_leads(new_rows):
    with _lock:
        rows = leads()
        rows.extend(new_rows)
        save_leads(rows)


def update_lead(lead_id, fields):
    with _lock:
        rows = leads()
        for r in rows:
            if r.get("id") == lead_id:
                for k in ("last_contacted", "notes", "status"):
                    if k in fields:
                        r[k] = fields[k]
        save_leads(rows)


def existing_emails():
    return set(_read_lines(EXISTING))


def add_existing(emails):
    with _lock:
        cur = existing_emails()
        new = [e for e in emails if e not in cur]
        with open(EXISTING, "a", encoding="utf-8") as f:
            for e in new:
                f.write(e + "\n")
        return len(new), len(cur) + len(new)


def dnc():
    return _read_lines(DNC)


def set_dnc(entries):
    with _lock:
        with open(DNC, "w", encoding="utf-8") as f:
            for e in sorted(set(x.strip().lower() for x in entries if x.strip())):
                f.write(e + "\n")


def is_dnc(email, website, dnc_list):
    e = (email or "").lower()
    dom = e.split("@", 1)[1] if "@" in e else ""
    site = (website or "").lower()
    for d in dnc_list:
        if d == e or (d.startswith("@") and dom == d[1:]) or ("@" not in d and (dom == d or (site and d in site))):
            return True
    return False


def settings():
    return _read_json(SETTINGS, {"fmcsa_app_token": "", "per_day": 50})


def save_settings(s):
    with _lock:
        cur = settings()
        cur.update(s)
        _write_json(SETTINGS, cur)


def seen():
    return _read_json(SEEN, {})


def mark_seen(keys):
    with _lock:
        s = seen()
        today = date.today().isoformat()
        for k in keys:
            s[k] = today
        _write_json(SEEN, s)


def found_today():
    today = date.today().isoformat()
    return sum(1 for r in leads() if r.get("date_found") == today)
