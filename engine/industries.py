"""Industry filters, mapped onto each free data source."""

# label -> FMCSA cargo columns (what the company says it hauls) + map/name keywords
INDUSTRIES = {
    "Any industry": {"fmcsa": [], "words": []},
    "Food & beverage": {
        "fmcsa": ["crgo_coldfood", "crgo_meat", "crgo_produce", "crgo_beverages"],
        "words": ["food", "foods", "meat", "bakery", "dairy", "produce", "seafood", "beverage",
                  "brewing", "brewery", "winery", "bottling", "snack", "candy", "sausage",
                  "poultry", "farms", "packing", "grocer", "coffee", "tortilla", "ice cream"],
    },
    "Building materials & construction": {
        "fmcsa": ["crgo_bldgmat", "crgo_construct", "crgo_logpole", "crgo_metalsheet"],
        "words": ["lumber", "building", "supply", "concrete", "brick", "stone", "steel", "roofing",
                  "door", "window", "cabinet", "tile", "flooring", "precast", "truss", "gypsum",
                  "aggregate", "masonry", "fence", "glass", "millwork", "pipe"],
    },
    "Manufacturing & industrial equipment": {
        "fmcsa": ["crgo_machlrg", "crgo_metalsheet", "crgo_motoveh"],
        "words": ["manufacturing", "mfg", "industries", "fabrication", "fabricators", "machine",
                  "machining", "equipment", "metal", "works", "plastics", "products", "tool",
                  "foundry", "welding", "components", "engineering", "industrial"],
    },
    "Chemicals & plastics": {
        "fmcsa": ["crgo_chem", "crgo_liqgas"],
        "words": ["chemical", "chemicals", "plastics", "polymer", "coatings", "paint", "resin",
                  "lubricant", "fertilizer", "gas", "solvents"],
    },
    "Paper & packaging": {
        "fmcsa": ["crgo_paperprod"],
        "words": ["paper", "packaging", "box", "corrugated", "container", "label", "printing", "pallet"],
    },
    "Agriculture & farm supply": {
        "fmcsa": ["crgo_farmsupp", "crgo_grainfeed", "crgo_livestock"],
        "words": ["feed", "grain", "seed", "farm", "agri", "ag ", "co-op", "coop", "cotton",
                  "nursery", "fertilizer", "elevator", "mill"],
    },
    "Bulk materials & energy products": {
        "fmcsa": ["crgo_drybulk", "crgo_coalcoke", "crgo_oilfield"],
        "words": ["sand", "gravel", "aggregate", "materials", "mining", "minerals", "oil", "petroleum",
                  "propane", "fuel"],
    },
    "Wholesale & distribution (general freight)": {
        "fmcsa": ["crgo_genfreight"],
        "words": ["wholesale", "distribution", "distributors", "distributing", "supply", "supplies",
                  "import", "imports", "trading", "warehouse"],
    },
}

# Names that usually mean a carrier/broker/service business rather than a shipper.
NOT_A_SHIPPER = [
    "trucking", "transport", "transportation", "logistics", "freight", "express", "hauling",
    "carrier", "carriers", "moving", "movers", "towing", "courier", "delivery", "dispatch",
    "brokerage", "lines inc", "transit", "cartage", "drayage", "hotshot", "hot shot", "xpress",
    "trans inc", "truck lines", "school district", "isd", "church", "city of", "county of",
    "university", "college", "rental", "leasing", "limo", "ambulance", "bus ", "tours",
    "insurance", "bank", "realty", "consulting", "law firm", "attorney", "staffing",
    "dealership", "truck sales", "trucks inc", "auto sales", "motors inc",
]

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def looks_like_non_shipper(name):
    n = " " + (name or "").lower() + " "
    return any(w in n for w in NOT_A_SHIPPER)


def guess_industry(text):
    t = " " + (text or "").lower() + " "
    best, score = "", 0
    for label, d in INDUSTRIES.items():
        s = sum(1 for w in d["words"] if w in t)
        if s > score:
            best, score = label, s
    return best
