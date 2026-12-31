"""Free, public company sources.

1. FMCSA Company Census (US Dept. of Transportation open data, data.transportation.gov).
   Public government data with an open API. We take companies registered as
   "PRIVATE PROPERTY" carriers, i.e. businesses that truck THEIR OWN goods
   (manufacturers, food producers, distributors...). They are real shippers;
   most also hire outside carriers for overflow, long-haul and LTL.
2. OpenStreetMap (via the public Overpass API, open data licence ODbL).
   Factories, works and wholesalers, which often have no trucks of their own.

Sources we deliberately do NOT scrape (no public API + terms forbid automated access):
ThomasNet, Yellow Pages, Apollo website, RocketReach website, LinkedIn, Google Maps pages.
"""
import time
import urllib.error

from . import net
from .industries import INDUSTRIES, looks_like_non_shipper, guess_industry, STATES

FMCSA_URL = "https://data.transportation.gov/resource/az4n-8mr2.json"
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

FMCSA_FIELDS = [
    "dot_number", "legal_name", "dba_name", "phy_street", "phy_city", "phy_state", "phy_zip",
    "phone", "cell_phone", "email_address", "company_officer_1", "company_officer_2",
    "power_units", "truck_units", "total_drivers", "classdef", "mcs150_date",
    "crgo_genfreight", "crgo_coldfood", "crgo_meat", "crgo_produce", "crgo_beverages",
    "crgo_bldgmat", "crgo_construct", "crgo_logpole", "crgo_metalsheet", "crgo_machlrg",
    "crgo_motoveh", "crgo_chem", "crgo_liqgas", "crgo_paperprod", "crgo_farmsupp",
    "crgo_grainfeed", "crgo_livestock", "crgo_drybulk", "crgo_coalcoke", "crgo_oilfield",
    "crgo_cargoothr_desc",
]

CARGO_LABELS = {
    "crgo_genfreight": "general freight", "crgo_coldfood": "refrigerated food", "crgo_meat": "meat",
    "crgo_produce": "produce", "crgo_beverages": "beverages", "crgo_bldgmat": "building materials",
    "crgo_construct": "construction", "crgo_logpole": "lumber/logs", "crgo_metalsheet": "metal",
    "crgo_machlrg": "machinery", "crgo_motoveh": "vehicles", "crgo_chem": "chemicals",
    "crgo_liqgas": "liquids/gas", "crgo_paperprod": "paper products", "crgo_farmsupp": "farm supplies",
    "crgo_grainfeed": "grain/feed", "crgo_livestock": "livestock", "crgo_drybulk": "dry bulk",
    "crgo_coalcoke": "coal/coke", "crgo_oilfield": "oilfield equipment",
}


def _soql_str(s):
    return "'" + str(s).replace("'", "''") + "'"


def _fmcsa_get(params, token, log, tries=5, timeout=90, quiet=False):
    headers = {"X-App-Token": token} if token else None
    delay = 6
    for i in range(tries):
        try:
            return net.get_json(FMCSA_URL, params=params, headers=headers, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and i < tries - 1:
                if not quiet:
                    log(f"   Government database is busy, waiting {delay}s and retrying…")
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except Exception:
            if i < tries - 1:
                time.sleep(delay)
                continue
            raise
    return []


def fmcsa_shippers(state, industry, offset, limit, token, log):
    cols = INDUSTRIES.get(industry, {}).get("fmcsa", [])
    where = [
        "status_code='A'",
        f"phy_state={_soql_str(state)}",
        "classdef like '%PRIVATE PROPERTY%'",
        "classdef not like '%AUTHORIZED FOR HIRE%'",
        "classdef not like '%EXEMPT FOR HIRE%'",
        "email_address IS NOT NULL",
    ]
    if cols:
        where.append("(" + " OR ".join(f"{c}='X'" for c in cols) + ")")
    params = {
        "$select": ",".join(FMCSA_FIELDS),
        "$where": " AND ".join(where),
        "$order": "dot_number",
        "$limit": str(limit),
        "$offset": str(offset),
    }
    rows = _fmcsa_get(params, token, log)
    out = []
    for r in rows:
        legal = (r.get("legal_name") or "").strip()
        dba = (r.get("dba_name") or "").strip()
        name = legal or dba
        if not name or looks_like_non_shipper(r.get("legal_name", "")) or looks_like_non_shipper(r.get("dba_name", "")):
            continue
        cargo = [CARGO_LABELS[k] for k in CARGO_LABELS if r.get(k) == "X"]
        other = (r.get("crgo_cargoothr_desc") or "").strip()
        if other:
            cargo.append(other.lower())
        ind = industry if industry != "Any industry" else (
            guess_industry(name + " " + " ".join(cargo)) or "General shipper")
        out.append({
            "company": title_case(legal) + (f" (dba {title_case(dba)})" if dba and dba.upper() not in legal.upper() else ""),
            "legal_name": title_case(legal) + " " + title_case(dba),
            "industry": ind,
            "cargo": ", ".join(cargo),
            "street": title_case(r.get("phy_street", "")),
            "city": title_case(r.get("phy_city", "")),
            "state": r.get("phy_state", ""),
            "zip": (r.get("phy_zip") or "")[:5],
            "phone": fmt_phone(r.get("phone") or r.get("cell_phone") or ""),
            "fmcsa_email": (r.get("email_address") or "").strip().lower(),
            "officers": [title_case(x) for x in (r.get("company_officer_1"), r.get("company_officer_2")) if x],
            "website": "",
            "source": "FMCSA census (US DOT public data)",
            "dot_number": r.get("dot_number", ""),
            "fleet": fleet_text(r),
            "own_trucks": True,
        })
    return out, len(rows)


def fmcsa_lookup_by_name(name, state, token, log):
    """Check whether a company (e.g. found on OpenStreetMap) is registered with its own trucks.
    Returns the FMCSA row, False if surely not found, or None if the database didn't answer."""
    core = clean_name_for_match(name)
    if len(core) < 4:
        return False
    params = {
        "$q": core,  # fast indexed text search
        "$where": f"phy_state={_soql_str(state)} AND status_code='A'",
        "$select": "dot_number,legal_name,dba_name,power_units,truck_units,total_drivers,classdef",
        "$limit": "10",
    }
    try:
        rows = _fmcsa_get(params, token, log, tries=3, timeout=25, quiet=True)
    except Exception:
        return None
    want = set(core.upper().split())
    for r in rows:
        for field in ("legal_name", "dba_name"):
            have = set(clean_name_for_match(r.get(field, "")).upper().split())
            if want and want <= have | set(clean_name_for_match(r.get(field, "") + " x x x").upper().split()):
                return r
    return False


def fleet_text(r):
    pu = int(r.get("power_units") or 0)
    tu = int(r.get("truck_units") or 0)
    dr = int(r.get("total_drivers") or 0)
    units = max(pu, tu)
    return f"Own trucks: {units} power unit{'s' if units != 1 else ''}, {dr} driver{'s' if dr != 1 else ''} (DOT {r.get('dot_number', '')})"


# ---------- OpenStreetMap ----------

OSM_QUERY = """[out:json][timeout:90];
area["ISO3166-2"="US-{state}"][admin_level=4]->.a;
(
  nwr["shop"="wholesale"]["name"](area.a);
  nwr["man_made"="works"]["name"](area.a);
  nwr["industrial"~"factory|food_industry|brewery|chemical|distributor|warehouse|machine_shop|sawmill|bakery|dairy|furniture|plastics|metal|packaging|concrete_plant|brickyard|textile|printing"]["name"](area.a);
  nwr["craft"~"brewery|winery|distillery|cabinet_maker|metal_construction|sawmill"]["name"]["website"](area.a);
  nwr["office"="company"]["name"]["website"]["product"](area.a);
);
out tags center 3000;
"""


def osm_shippers(state, industry, log):
    q = OSM_QUERY.replace("{state}", state)
    data = None
    for url in OVERPASS_URLS:
        try:
            data = net.get_json(url, data=("data=" + _urlq(q)).encode(), timeout=120)
            break
        except Exception:
            continue
    if not data:
        log("   Map data service didn't answer, skipping it this run.")
        return []
    words = INDUSTRIES.get(industry, {}).get("words", [])
    out, seen = [], set()
    for el in data.get("elements", []):
        t = el.get("tags", {})
        name = t.get("name", "").strip()
        site = t.get("website") or t.get("contact:website") or ""
        email = (t.get("email") or t.get("contact:email") or "").strip().lower()
        if not name or (not site and not email) or looks_like_non_shipper(name):
            continue
        blob = " ".join([name, t.get("industrial", ""), t.get("product", ""), t.get("wholesale", ""),
                         t.get("craft", ""), t.get("description", ""), t.get("shop", "")])
        if words and not any(w in (" " + blob.lower() + " ") for w in words):
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        city = t.get("addr:city", "")
        out.append({
            "company": name,
            "legal_name": name,
            "industry": industry if industry != "Any industry" else (guess_industry(blob) or "Manufacturer / wholesaler"),
            "cargo": (t.get("product") or t.get("wholesale") or t.get("industrial") or t.get("craft") or "").replace(";", ", "),
            "street": " ".join(x for x in (t.get("addr:housenumber", ""), t.get("addr:street", "")) if x),
            "city": city,
            "state": state,
            "zip": t.get("addr:postcode", "")[:5],
            "phone": fmt_phone(t.get("phone") or t.get("contact:phone") or ""),
            "fmcsa_email": "",
            "osm_email": email,
            "officers": [],
            "website": site,
            "source": "OpenStreetMap (open data)",
            "dot_number": "",
            "fleet": "",
            "own_trucks": None,
        })
    return out


def _urlq(s):
    import urllib.parse
    return urllib.parse.quote(s)


# ---------- small text helpers ----------

def title_case(s):
    s = (s or "").strip()
    if not s:
        return ""
    if s.isupper() or s.islower():
        small = {"and", "of", "the", "&"}
        keep_upper = {"LLC", "LP", "LLP", "INC", "CO", "USA", "US", "II", "III", "DBA", "PO", "NW", "NE", "SW", "SE"}
        words = []
        for i, w in enumerate(s.split()):
            if w.upper().strip(".,") in keep_upper:
                words.append(w.upper())
            elif w.lower() in small and i:
                words.append(w.lower())
            else:
                words.append(w[:1].upper() + w[1:].lower())
        return " ".join(words).replace("Inc", "Inc").replace("Llc", "LLC")
    return s


def fmt_phone(p):
    d = "".join(c for c in str(p) if c.isdigit())
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    if len(d) == 10:
        return f"({d[:3]}) {d[3:6]}-{d[6:]}"
    return str(p).strip()


def clean_name_for_match(name):
    n = (name or "").upper()
    for junk in [",", ".", " INC", " LLC", " LP", " LTD", " CORPORATION", " CORP", " COMPANY", " CO ", " THE "]:
        n = n.replace(junk, " ")
    return " ".join(n.split()[:3]).strip()
