"""Free email checker. No paid service, nothing to install.

Checks, in order:
 1. Format (typos, bad characters)
 2. Throwaway / disposable domains
 3. Domain can receive email (MX records, via free public DNS-over-HTTPS)
 4. Mailbox check by talking to the mail server (SMTP) - ONLY if this computer
    can reach port 25. Most home internet blocks it; then this step is skipped.
 5. Where the address came from (published on the company's own site/filing = strong)

Labels:
  verified      the company's mail server confirmed this exact mailbox exists (step 4)
  likely valid  domain receives mail AND the company itself published this address
  risky         catch-all domain, personal webmail (gmail…), or not confirmable
  invalid       bad format, disposable, or the domain cannot receive email
"""
import random
import smtplib
import socket
import string
from threading import Lock

from . import net
from .contacts import WEBMAIL, EMAIL_RE

DISPOSABLE = {"mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com", "temp-mail.org",
              "yopmail.com", "trashmail.com", "getnada.com", "sharklasers.com", "dispostable.com",
              "throwawaymail.com", "maildrop.cc", "fakeinbox.com", "mintemail.com", "mohmal.com",
              "emailondeck.com", "burnermail.io", "spamgourmet.com", "mailnesia.com", "tempr.email"}
COMMON_TYPOS = {"gmial.com": "gmail.com", "gmai.com": "gmail.com", "gmail.co": "gmail.com",
                "yaho.com": "yahoo.com", "yahooo.com": "yahoo.com", "hotmial.com": "hotmail.com",
                "outlok.com": "outlook.com", "aol.co": "aol.com"}

_mx_cache, _catchall_cache = {}, {}
_lock = Lock()
_port25 = None


def port25_open():
    global _port25
    if _port25 is None:
        try:
            s = socket.create_connection(("gmail-smtp-in.l.google.com", 25), timeout=6)
            s.close()
            _port25 = True
        except Exception:
            _port25 = False
    return _port25


def mx_records(domain):
    with _lock:
        if domain in _mx_cache:
            return _mx_cache[domain]
    hosts = None
    for url in ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve"):
        try:
            d = net.get_json(url, params={"name": domain, "type": "MX"},
                             headers={"Accept": "application/dns-json"}, timeout=10)
            if d.get("Status") == 3:  # NXDOMAIN: domain doesn't exist
                hosts = []
                break
            ans = [a["data"] for a in d.get("Answer", []) if a.get("type") == 15]
            hosts = sorted(((int(a.split()[0]), a.split()[1].rstrip(".")) for a in ans if len(a.split()) == 2))
            hosts = [h for _, h in hosts if h]
            if not hosts:  # no MX: mail falls back to the A record
                a = net.get_json(url, params={"name": domain, "type": "A"},
                                 headers={"Accept": "application/dns-json"}, timeout=10)
                if any(x.get("type") == 1 for x in a.get("Answer", [])):
                    hosts = [domain]
            break
        except Exception:
            continue
    with _lock:
        _mx_cache[domain] = hosts
    return hosts


def _smtp_rcpt(mx, addresses):
    """Return {address: code} from one SMTP conversation (no email is sent)."""
    codes = {}
    try:
        s = smtplib.SMTP(timeout=10)
        s.connect(mx, 25)
        s.helo("mail-check.local")
        s.mail("")
        for a in addresses:
            code, _ = s.rcpt(a)
            codes[a] = code
        s.quit()
    except Exception:
        pass
    return codes


def check(email, published_by_company=True):
    """Return (status, reason)."""
    e = (email or "").strip().lower()
    if not EMAIL_RE.fullmatch(e):
        return "invalid", "Bad email format"
    local, dom = e.split("@", 1)
    if dom in COMMON_TYPOS:
        return "invalid", f"Typo in domain (did they mean {COMMON_TYPOS[dom]}?)"
    if dom in DISPOSABLE:
        return "invalid", "Throwaway email domain"
    mx = mx_records(dom)
    if mx is None:
        return "risky", "Couldn't look up the domain right now"
    if not mx:
        return "invalid", "Domain can't receive email"
    if dom in WEBMAIL:
        return "risky", "Personal webmail address (gmail/yahoo etc.) - real but can't be confirmed"

    if port25_open():
        with _lock:
            ca = _catchall_cache.get(dom)
        fake = "".join(random.choice(string.ascii_lowercase) for _ in range(14)) + "@" + dom
        codes = _smtp_rcpt(mx[0], [e] if ca is not None else [e, fake])
        if ca is None and fake in codes:
            ca = codes[fake] == 250
            with _lock:
                _catchall_cache[dom] = ca
        c = codes.get(e)
        if c in (550, 551, 553):
            return "invalid", "Mail server says this mailbox doesn't exist"
        if c == 250 and ca is False:
            return "verified", "Mail server confirmed the mailbox"
        if c == 250 and ca:
            return "risky", "Catch-all domain (accepts any address) - can't confirm this one"
        # greylisted / blocked / unknown: fall through to source-based label

    if published_by_company:
        why = "Domain receives email and the company published this address"
        if not port25_open():
            why += " (mailbox not pinged: your internet blocks the check)"
        return "likely valid", why
    return "risky", "Domain receives email but the address couldn't be confirmed"
