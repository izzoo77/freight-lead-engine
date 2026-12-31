"""The daily run: find shippers -> find best contact -> check email -> dedupe -> spreadsheet."""
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

from . import store, sources, contacts, emailcheck
from .contacts import TIER_LABEL, domain_of, is_webmail
from .xlsx import write_xlsx

COLUMNS = [
    ("Company", 30, "company"), ("Industry", 22, "industry"), ("What they ship", 26, "cargo"),
    ("City", 16, "city"), ("State", 7, "state"), ("Website", 28, "website"),
    ("Contact name", 20, "contact_name"), ("Title", 26, "title"), ("Contact priority", 24, "tier_label"),
    ("Email", 32, "email"), ("Email status", 13, "email_status"), ("Why this status", 44, "status_reason"),
    ("Phone", 16, "phone"), ("Source", 30, "source"), ("Email found on", 36, "email_found_on"),
    ("Fleet info (FMCSA)", 40, "fleet"), ("Other emails", 36, "other_emails"),
    ("Date found", 12, "date_found"), ("Last contacted", 14, "last_contacted"),
    ("Reply / quote notes", 40, "notes"),
]
STATUS_COL = [c[0] for c in COLUMNS].index("Email status")
STATUS_RANK = {"verified": 0, "likely valid": 1, "risky": 2, "invalid": 3}


def company_key(c):
    return f"dot:{c['dot_number']}" if c.get("dot_number") else "osm:" + re.sub(r"\W+", "", c["company"].lower()) + ":" + c["state"]


def enrich(c, blocked_emails, known_domains, include_risky):
    """Return a finished lead dict, or (None, reason)."""
    site = c.get("website") or ""
    fm = c.get("fmcsa_email") or ""
    if not site and fm and not is_webmail(fm):
        site = "https://" + domain_of(fm)
    dom = domain_of(site) if site else ""
    if dom and dom in known_domains:
        return None, "company already in your list"

    crawl = contacts.crawl_site(site) if site else {"emails": [], "phones": [], "homepage_text": "", "final_url": "", "blocked": False}
    if site and crawl["final_url"]:
        # Make sure the website really is this company's (FMCSA emails are sometimes a filing agent's)
        if c["source"].startswith("FMCSA") and not contacts.site_mentions_company(crawl["homepage_text"], c["legal_name"] + " " + c["company"]):
            if not contacts.site_mentions_company(crawl["homepage_text"], c["company"]):
                crawl = {"emails": [], "phones": [], "homepage_text": "", "final_url": "", "blocked": False}
                site, dom, fm = "", "", ""
        else:
            site = crawl["final_url"]
            dom = domain_of(site)
    elif site and not crawl["final_url"] and not crawl.get("blocked"):
        if c["source"].startswith("OpenStreetMap"):
            site = c.get("website", "")

    cands = []
    for e in crawl["emails"]:
        cands.append({**e, "where": e["page"], "published": True})
    if fm:
        local = fm.split("@")[0]
        kind = contacts.classify_local(local)
        name, title = "", ""
        for off in c.get("officers", []):
            if contacts.name_matches_local(off, local):
                name, title = off, "Company officer (listed on DOT registration)"
        if not name and kind == "person":
            name = contacts.name_from_local(local)
        if not title:
            title = {"role1": "Shipping/fleet inbox", "role2": "Operations inbox", "general": "General inbox"}.get(
                kind, "Fleet / DOT registration contact")
        tier = {"role1": 1, "role2": 2, "general": 4}.get(kind, 2)
        if not any(x["email"] == fm for x in cands):
            cands.append({"email": fm, "name": name, "title": title, "tier": tier,
                          "where": f"FMCSA registration (DOT {c['dot_number']})", "published": True})
        else:
            for x in cands:
                if x["email"] == fm and not x["name"] and name:
                    x["name"] = name
    if c.get("osm_email") and not any(x["email"] == c["osm_email"] for x in cands):
        local = c["osm_email"].split("@")[0]
        kind = contacts.classify_local(local)
        cands.append({"email": c["osm_email"], "name": "", "title": "General inbox" if kind == "general" else "",
                      "tier": {"role1": 1, "role2": 2, "general": 4}.get(kind, 3),
                      "where": "OpenStreetMap listing", "published": True})

    cands = [x for x in cands if x["email"] not in blocked_emails]
    if not cands:
        return None, "no new email found"
    # Company-domain emails beat webmail; then priority tier; then named people
    cands.sort(key=lambda x: (x["tier"], is_webmail(x["email"]), not x["name"], x["email"]))

    chosen = None
    for x in cands[:4]:
        status, why = emailcheck.check(x["email"], x["published"])
        x["status"], x["why"] = status, why
        if status == "invalid":
            continue
        if status == "risky" and not include_risky:
            continue
        chosen = x
        break
    if not chosen:
        return None, "no email passed the check"

    # a "name" that is really the company's name (monks.meadery@) is not a person
    if chosen["name"]:
        comp = set(re.findall(r"[a-z]{3,}", (c["company"] + " " + c.get("legal_name", "")).lower()))
        if set(re.findall(r"[a-z]{3,}", chosen["name"].lower())) & comp - {"company"}:
            if not any(chosen["name"] == o for o in c.get("officers", [])):
                chosen["name"] = ""
    phone = c.get("phone") or ""
    if not phone and crawl["phones"]:
        phone = sources.fmt_phone(crawl["phones"][0])
    others = [x["email"] for x in cands if x["email"] != chosen["email"]][:3]
    lead = {
        "id": uuid.uuid4().hex[:10],
        "company": c["company"], "industry": c["industry"], "cargo": c.get("cargo", ""),
        "city": c["city"], "state": c["state"], "website": site,
        "contact_name": chosen["name"], "title": chosen["title"],
        "tier": chosen["tier"], "tier_label": TIER_LABEL[chosen["tier"]],
        "email": chosen["email"], "email_status": chosen["status"], "status_reason": chosen["why"],
        "phone": phone, "source": c["source"], "email_found_on": chosen["where"],
        "fleet": c.get("fleet") or "", "dot_number": c.get("dot_number", ""),
        "other_emails": ", ".join(others),
        "date_found": date.today().isoformat(), "last_contacted": "", "notes": "", "status": "new",
        "_company_key": company_key(c),
    }
    return lead, "ok"


def run(industry, state, how_many, include_risky=False, log=print, stop=lambda: False):
    t0 = time.time()
    cfg = store.settings()
    token = cfg.get("fmcsa_app_token", "")
    all_leads = store.leads()
    dnc = store.dnc()
    blocked = store.existing_emails() | {r["email"] for r in all_leads} | {d for d in dnc if "@" in d and not d.startswith("@")}
    known_domains = {domain_of(r["website"]) for r in all_leads if r.get("website")}
    known_domains |= {domain_of(e) for e in store.existing_emails() if not is_webmail(e)}
    known_domains |= {d.lstrip("@") for d in dnc if "@" not in d or d.startswith("@")}
    seen = store.seen()
    done_keys = {r.get("_company_key") for r in all_leads}

    log(f"Looking for {how_many} new {industry.lower()} shippers in {sources.STATES.get(state, state)}…")
    log(f"Skipping {len(blocked)} emails you already have / do-not-contact, and companies already checked before.")
    if not emailcheck.port25_open():
        log("Note: this internet connection blocks mailbox pinging, so emails are checked by domain + source instead.")

    # --- gather candidates from both free sources ---
    osm = []
    if not stop():
        log("Searching OpenStreetMap for factories & wholesalers…")
        osm = [c for c in sources.osm_shippers(state, industry, log) if company_key(c) not in seen and company_key(c) not in done_keys]
        log(f"   {len(osm)} new map listings to check.")

    cursor_key = f"fmcsa_cursor:{state}:{industry}"
    offset = int(cfg.get(cursor_key, 0))
    fmcsa = []
    log("Searching the FMCSA government database for companies that ship their own goods…")
    pages = 0
    while len(fmcsa) < how_many * 3 and pages < 6 and not stop():
        try:
            rows, raw_count = sources.fmcsa_shippers(state, industry, offset, 400, token, log)
        except Exception as e:
            log(f"   Government database error ({e}); continuing with what we have.")
            break
        offset += raw_count
        pages += 1
        fmcsa += [c for c in rows if company_key(c) not in seen and company_key(c) not in done_keys]
        if raw_count < 400:
            offset = 0  # reached the end; next time start over (already-seen companies are skipped)
            break
    store.save_settings({cursor_key: offset})
    log(f"   {len(fmcsa)} new registered shippers to check.")

    # interleave: 2 FMCSA : 1 map listing
    queue, i, j = [], 0, 0
    while i < len(fmcsa) or j < len(osm):
        for _ in range(2):
            if i < len(fmcsa):
                queue.append(fmcsa[i]); i += 1
        if j < len(osm):
            queue.append(osm[j]); j += 1
    if not queue:
        log("No new companies left for this industry + state. Try another state or industry.")
        return [], None

    # --- enrich in parallel until we have enough ---
    found, checked, reasons = [], [], {}
    log(f"Checking company websites and emails ({len(queue)} candidates)…")
    pool = ThreadPoolExecutor(max_workers=8)
    if True:
        idx = 0
        running = {}
        while (idx < len(queue) or running) and len(found) < how_many and not stop():
            while idx < len(queue) and len(running) < 10:
                c = queue[idx]; idx += 1
                running[pool.submit(enrich, c, blocked, known_domains, include_risky)] = c
            done = next(as_completed(list(running)))
            c = running.pop(done)
            checked.append(company_key(c))
            try:
                lead, why = done.result()
            except Exception as e:
                lead, why = None, f"error: {e}"
            if lead and lead["email"] not in blocked and (not lead["website"] or domain_of(lead["website"]) not in known_domains):
                found.append(lead)
                blocked.add(lead["email"])
                if lead["website"]:
                    known_domains.add(domain_of(lead["website"]))
                who = lead["contact_name"] or lead["title"] or "general inbox"
                log(f"   ✔ {len(found)}/{how_many}  {lead['company']} ({lead['city']}): {who}, {lead['email_status']}")
            else:
                reasons[why] = reasons.get(why, 0) + 1
        for f in running:
            f.cancel()
    pool.shutdown(wait=False, cancel_futures=True)  # don't wait for slow websites once we have enough

    # --- fleet check for map-listed companies (do they own trucks?) ---
    for lead in found:
        if not lead["fleet"] and lead["source"].startswith("OpenStreetMap") and not stop():
            r = sources.fmcsa_lookup_by_name(lead["company"], lead["state"], token, log)
            if r:
                lead["fleet"] = sources.fleet_text(r)
                lead["dot_number"] = r.get("dot_number", "")
            elif r is False:
                lead["fleet"] = "No trucks registered with FMCSA (relies on outside carriers)"
            else:
                lead["fleet"] = "Fleet check unavailable (government database busy)"
            time.sleep(0.3 if token else 2)

    store.mark_seen(checked)
    found.sort(key=lambda r: (r["tier"], STATUS_RANK.get(r["email_status"], 9)))
    store.add_leads(found)

    path = None
    if found:
        short_ind = industry.split(" ")[0].replace("&", "").strip()
        path = os.path.join(store.OUTPUT, f"Leads {date.today().isoformat()} {short_ind} {state} ({len(found)}).xlsx")
        write_leads_file(path, found)
    skipped = ", ".join(f"{v} {k}" for k, v in sorted(reasons.items(), key=lambda x: -x[1]))
    log(f"Done in {int(time.time()-t0)}s: {len(found)} new leads from {len(checked)} companies checked.")
    if skipped:
        log(f"Skipped: {skipped}.")
    return found, path


def write_leads_file(path, rows):
    write_xlsx(path, [c[0] for c in COLUMNS], [[r.get(c[2], "") for c in COLUMNS] for r in rows],
               widths=[c[1] for c in COLUMNS], status_col=STATUS_COL)
