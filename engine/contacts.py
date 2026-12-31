"""Find the best contact for a company from its OWN public website (robots.txt respected).

Priority (as requested):
  Tier 1  shipping / logistics / traffic / warehouse / distribution person (or shipping@ inbox)
  Tier 2  purchasing / procurement / operations / supply chain person
  Tier 3  another named person at the company (owner, GM, office manager…)
  Tier 4  general company inbox (info@, sales@, office@…)
We never invent or guess an email address. Every email comes from the company's
own website or its own FMCSA registration, and the source is written next to it.
"""
import html as htmlmod
import re
import time
import urllib.parse

from . import net

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
TIER1 = ["shipping", "logistics", "traffic", "warehouse", "distribution", "dispatch", "transportation",
         "freight", "receiving", "fulfillment", "fleet", "delivery manager", "routing"]
TIER2 = ["purchasing", "procurement", "buyer", "operations", "supply chain", "plant manager", "materials",
         "sourcing", "production manager", "inventory", "general manager", "coo"]
TIER3_TITLES = ["owner", "president", "ceo", "founder", "vice president", "vp", "manager", "director",
                "office manager", "controller", "partner", "principal", "sales"]
ROLE_T1 = ["shipping", "logistics", "traffic", "warehouse", "dispatch", "receiving", "freight",
           "transportation", "fleet", "orders", "fulfillment"]
ROLE_T2 = ["purchasing", "procurement", "operations", "ops", "buyer", "supplychain"]
ROLE_GENERAL = ["ecomm", "info", "sales", "office", "contact", "admin", "hello", "inquiries", "inquiry", "service",
                "customerservice", "cs", "support", "mail", "team", "general", "frontdesk", "reception",
                "orders", "help", "marketing", "accounting", "ar", "ap", "billing", "hr", "jobs", "careers"]
BAD_LOCAL = ["noreply", "no-reply", "donotreply", "example", "your", "name", "email", "user", "test",
             "privacy", "abuse", "postmaster", "webmaster", "jobs", "careers", "hr", "resume", "apply",
             "unsubscribe"]
VENDOR_DOMAINS = ["sentry", "wixpress", "wix.com", "godaddy", "squarespace", "example", "domain.com",
                  "email.com", "yourdomain", "sentry.io", "mysite", "website.com", "company.com",
                  "schema.org", "w3.org", "googleapis", "cloudflare"]
WEBMAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "icloud.com", "live.com",
           "msn.com", "comcast.net", "att.net", "sbcglobal.net", "bellsouth.net", "verizon.net",
           "charter.net", "cox.net", "earthlink.net", "ymail.com", "me.com", "mac.com", "protonmail.com",
           "windstream.net", "frontier.com", "centurylink.net", "embarqmail.com", "suddenlink.net",
           "rocketmail.com", "gmx.com", "mail.com", "zoho.com", "q.com", "optonline.net", "juno.com",
           "netzero.net", "roadrunner.com", "twc.com", "rr.com", "mchsi.com", "hughes.net", "aim.com"}
LINK_WORDS = ["contact", "about", "team", "staff", "leadership", "people", "management", "directory",
              "our-company", "who-we-are", "locations", "shipping", "logistics", "employees", "meet"]
NAME_STOP = {"Contact", "Us", "About", "Our", "Team", "Sales", "Manager", "Phone", "Email", "Fax", "Office",
             "Shipping", "Logistics", "Director", "President", "Vice", "General", "Customer", "Service",
             "Address", "Street", "Suite", "Road", "Texas", "Click", "Here", "Read", "More", "Home",
             "Purchasing", "Operations", "Warehouse", "Department", "Main", "Hours", "Monday", "Friday",
             "Inc", "LLC", "Company", "The", "And", "Of", "For", "Get", "Directions", "Call", "Send",
             "Message", "Request", "Quote", "Privacy", "Policy", "Terms", "Copyright", "All", "Rights",
             "Reserved", "Mobile", "Direct", "Cell", "Tel", "Toll", "Free", "Corporate", "Headquarters",
             "Plant", "Supply", "Chain", "Traffic", "Purchasing", "Owner", "Founder", "Account", "Accounts",
             "Executive", "Senior", "Assistant", "Coordinator", "Supervisor", "Specialist", "Representative"}


def domain_of(url_or_email):
    s = (url_or_email or "").strip().lower()
    if "@" in s and "/" not in s:
        d = s.split("@", 1)[1]
    else:
        if not s.startswith("http"):
            s = "http://" + s
        d = urllib.parse.urlparse(s).netloc
    d = d.split(":")[0]
    return d[4:] if d.startswith("www.") else d


def is_webmail(email_or_domain):
    return domain_of(email_or_domain) in WEBMAIL


def html_to_text(h):
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h[1-6]|td|section|article)>", "\n", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = htmlmod.unescape(h)
    h = re.sub(r"[ \t\r\f\v]+", " ", h)
    return re.sub(r"\n\s*\n+", "\n", h)


def deobfuscate(text):
    t = re.sub(r"\s*[\[\(\{]\s*at\s*[\]\)\}]\s*", "@", text, flags=re.I)
    t = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", t, flags=re.I)
    return t


def clean_email(e):
    e = e.strip().strip(".,;:'\"()<>[]").lower()
    e = urllib.parse.unquote(e)
    if e.startswith("mailto:"):
        e = e[7:]
    e = e.split("?")[0]
    if not EMAIL_RE.fullmatch(e):
        return None
    local, dom = e.split("@", 1)
    if re.search(r"\.(png|jpe?g|gif|svg|webp|css|js)$", dom) or any(v in dom for v in VENDOR_DOMAINS):
        return None
    if any(local == b or local.startswith(b) for b in BAD_LOCAL[:5]) or local in BAD_LOCAL:
        return None
    if len(local) > 40 or re.fullmatch(r"[0-9a-f]{16,}", local):
        return None
    return e


def classify_local(local):
    l = re.sub(r"[^a-z]", "", local.lower())
    for w in ROLE_T1:
        if l.startswith(w) or l.endswith(w):
            return "role1"
    for w in ROLE_T2:
        if l.startswith(w) or l.endswith(w):
            return "role2"
    if l in ROLE_GENERAL or any(l.startswith(w) for w in ("info", "sales", "office", "contact", "admin")) \
            or any(l.endswith(w) for w in ("ecomm", "sales", "info", "office", "orders", "quotes", "service")):
        return "general"
    return "person"


def name_from_local(local):
    """john.smith / john_smith -> John Smith (only when clearly first.last)."""
    parts = re.split(r"[._-]", local)
    if len(parts) == 2 and all(p.isalpha() and 2 <= len(p) <= 15 and p.lower() not in NOT_NAMES
                               and p.lower() not in STATE_CODES for p in parts):
        return " ".join(p.capitalize() for p in parts)
    return ""


def name_matches_local(name, local):
    if not name:
        return False
    toks = [t.lower() for t in re.findall(r"[A-Za-z]+", name)]
    l = local.lower()
    if len(toks) < 2:
        return False
    first, last = toks[0], toks[-1]
    return (last in l and (first in l or l.startswith(first[0]))) or (first in l and len(first) > 3)


ROLE_WORDS = ["manager", "director", "coordinator", "supervisor", "lead", "head", "vp", "vice president",
              "specialist", "buyer", "agent", "clerk", "dispatcher", "planner", "analyst", "superintendent",
              "department", "dept", "officer", "owner", "president", "ceo", "coo", "founder", "partner",
              "principal", "controller", "foreman", "administrator", "executive", "representative", "rep"]


def find_title(window):
    """Only accept a real job-title line (short, has a role word) near the email."""
    best = ("", 0)
    for line in window.split("\n"):
        line = EMAIL_RE.sub("", line)
        line = re.sub(r"[\d()+\-./:|]{7,}", "", line).strip(" -–|:,•")
        low = line.lower()
        if not (3 <= len(line) <= 55) or len(line.split()) > 7:
            continue
        if not any(re.search(r"\b" + re.escape(r) + r"\b", low) for r in ROLE_WORDS):
            continue
        tier = 0
        if any(re.search(r"\b" + re.escape(k), low) for k in TIER1):
            tier = 1
        elif any(re.search(r"\b" + re.escape(k) + r"\b", low) for k in TIER2):
            tier = 2
        elif any(re.search(r"\b" + re.escape(k) + r"\b", low) for k in TIER3_TITLES):
            tier = 3
        if tier and (not best[1] or tier < best[1]):
            best = (line, tier)
    return best


NOT_NAMES = {"atl", "ecomm", "ecom", "web", "shop", "store", "cust", "svc", "acct", "hq", "corp", "main", "plant",
             "ship", "recv", "mfg", "ops", "mktg", "dept", "east", "west", "north", "south", "usa", "sales", "info",
             "office", "team", "admin", "orders", "service", "support", "parts", "quotes", "quote", "estimating",
             "accounts", "payable", "receivable", "customer", "branch", "yard", "mill", "warehouse", "front", "desk"}
STATE_CODES = {"al","ak","az","ar","ca","co","ct","de","fl","ga","hi","id","il","in","ia","ks","ky","la","me","md",
               "ma","mi","mn","ms","mo","mt","ne","nv","nh","nj","nm","ny","nc","nd","oh","ok","or","pa","ri","sc",
               "sd","tn","tx","ut","vt","va","wa","wv","wi","wy","hou","dal","indy","slc","chi","nyc","la"}


def find_name(window, local):
    cands = re.findall(r"\b([A-Z][a-z]{1,14}(?:\s+[A-Z]\.)?\s+(?:[A-Z][a-z]+-)?[A-Z][a-zA-Z']{1,16})\b", window)
    good = [c for c in cands if not any(w.strip(".") in NAME_STOP for w in c.split())]
    for c in reversed(good):  # nearest to the email first
        if name_matches_local(c, local):
            return c, True
    return (good[-1], False) if good else ("", False)


def crawl_site(website, log=None, max_pages=6):
    """Return dict(emails=[{email,name,title,tier,page}], phones=[], homepage_text, final_url)."""
    out = {"emails": [], "phones": [], "homepage_text": "", "final_url": "", "blocked": False}
    if not website:
        return out
    url = website if website.startswith("http") else "https://" + website
    if not net.allowed_by_robots(url):
        out["blocked"] = True
        return out
    final, html = net.get_html(url)
    if not html and url.startswith("https://"):
        final, html = net.get_html("http://" + url[8:])
    if not html:
        return out
    out["final_url"] = final
    site_dom = domain_of(final)
    pages = [(final, html)]
    links = []
    for href, label in re.findall(r'(?is)<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html):
        full = urllib.parse.urljoin(final, href.strip())
        if domain_of(full) != site_dom or full in links or full.rstrip("/") == final.rstrip("/"):
            continue
        txt = (href + " " + re.sub(r"<[^>]+>", " ", label)).lower()
        if any(w in txt for w in LINK_WORDS) and not re.search(r"\.(pdf|jpg|png|zip|docx?)$", full.lower()):
            links.append(full)
    links.sort(key=lambda u: 0 if "contact" in u.lower() else 1 if any(w in u.lower() for w in ("team", "staff", "leader", "people")) else 2)
    t_start = time.time()
    for link in links[: max_pages - 1]:
        if time.time() - t_start > 25:  # slow site: stop reading more pages
            break
        if not net.allowed_by_robots(link):
            continue
        f, h = net.get_html(link)
        if h:
            pages.append((f, h))

    out["homepage_text"] = html_to_text(html)[:4000]
    found = {}
    for page_url, h in pages:
        text = deobfuscate(html_to_text(h))
        raw_emails = [m for m in re.findall(r'(?i)mailto:([^"\'?>\s]+)', h)]
        raw_emails += EMAIL_RE.findall(text)
        for tel in re.findall(r'(?i)href=["\']tel:([^"\']+)', h):
            out["phones"].append(tel)
        for raw in raw_emails:
            e = clean_email(raw)
            if not e:
                continue
            dom = e.split("@", 1)[1]
            if dom != site_dom and not dom.endswith("." + site_dom) and dom not in WEBMAIL and not similar_domains(dom, site_dom):
                continue
            local = e.split("@", 1)[0]
            pos = text.lower().find(e)
            window = text[max(0, pos - 260): pos + 120] if pos >= 0 else ""
            kind = classify_local(local)
            if kind in ("general", "role1", "role2"):
                # an inbox like info@ / shipping@: never borrow a nearby person's name or title
                name, title = "", {"general": "General inbox", "role1": "Shipping/logistics inbox",
                                   "role2": "Purchasing/operations inbox"}[kind]
                tier = {"general": 4, "role1": 1, "role2": 2}[kind]
            else:
                name, strong = find_name(window, local) if window else ("", False)
                if not strong:
                    name = name_from_local(local)
                    strong = bool(name)
                title, ttier = find_title(window) if (window and strong) else ("", 0)
                if not strong:
                    name = ""
                tier = 1 if ttier == 1 else 2 if ttier == 2 else 3
            rec = {"email": e, "name": name, "title": title, "tier": tier, "page": page_url}
            if e not in found or tier < found[e]["tier"]:
                found[e] = rec
    out["emails"] = sorted(found.values(), key=lambda r: (r["tier"], r["email"]))
    return out


def similar_domains(a, b):
    """haakwine.com vs haakwines.com -> True (same business, sister domain)."""
    la, lb = a.split(".")[0], b.split(".")[0]
    return len(la) >= 5 and len(lb) >= 5 and (la.startswith(lb) or lb.startswith(la) or la[:6] == lb[:6])


def contact_tier(kind, title_tier, has_name):
    if kind == "role1" or title_tier == 1:
        return 1
    if kind == "role2" or title_tier == 2:
        return 2
    if kind == "person":
        return 3 if (has_name or title_tier == 3) else 3
    return 4


TIER_LABEL = {1: "1 - Shipping/logistics", 2: "2 - Purchasing/operations", 3: "3 - Other contact at company",
              4: "4 - General company email"}


def site_mentions_company(text, company):
    """Does a website actually belong to this company? (guards against filing-agent emails)."""
    t = (text or "").lower()
    toks = [w for w in re.findall(r"[a-z]{3,}", (company or "").lower())
            if w not in {"inc", "llc", "the", "and", "company", "corp", "corporation", "ltd", "foods", "products",
                         "industries", "group", "services", "enterprises", "supply", "sons"}]
    if not toks:
        return True
    hits = sum(1 for w in toks if w in t)
    return hits >= max(1, min(2, len(toks)))
