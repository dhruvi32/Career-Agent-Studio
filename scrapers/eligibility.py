"""
Generalized Work Authorization, Citizenship & Regional Eligibility Filter.
Ensures job openings are only kept if the user is eligible to apply based on
their country/work-authorization preferences and the job's location/description.
"""
import re
from typing import Dict, List, Optional, Set, Tuple
from .base import JobListing

_COUNTRY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "india": (
        "india", "bengaluru", "bangalore", "bengalru", "pune", "hyderabad", "mumbai",
        "gurugram", "gurgaon", "chennai", "noida", "delhi", "new delhi",
        "kolkata", "ahmedabad", "gujarat", "kochi", "jaipur", "chandigarh",
        "indore", "coimbatore", "thiruvananthapuram", "trivandrum", "lucknow",
        "vadodara", "surat", "mysuru", "mysore", "nagpur", "bhopal",
    ),
    "us": (
        "united states", "usa", "u.s.", "u.s.a", "us", "san francisco", "san francsico",
        "new york", "nyc", "seattle", "austin", "boston", "chicago", "los angeles",
        "california", "texas", "washington, dc", "washington dc", "washington, d.c.",
        "washington d.c.", "d.c.", "washington", "bellevue", "atlanta", "denver",
        "miami", "bay area", "silicon valley", "palo alto", "san jose", "san diego",
        "philadelphia", "pennsylvania", "charlotte", "north carolina", "massachusetts",
        "dallas", "houston", "raleigh", "portland", "phoenix", "virginia", "maryland",
        "new jersey", "illinois", "colorado", "florida", "georgia", "michigan",
        "minnesota", "ohio", "utah", "arizona", "connecticut", "oregon", "indiana",
        "tennessee", "wisconsin", "nevada", "remote - us", "remote (us)",
        "us remote", "us-only", "us only", "usa only",
    ),
    "canada": (
        "canada", "toronto", "vancouver", "montreal", "ottawa", "waterloo",
        "calgary", "edmonton", "ontario", "quebec", "british columbia",
        "canada only", "remote - canada", "canadian",
    ),
    "uk": (
        "united kingdom", "uk", "u.k.", "london", "manchester", "edinburgh",
        "bristol", "cambridge, uk", "oxford", "birmingham, uk", "england",
        "scotland", "uk only", "remote - uk", "british",
    ),
    "eu": (
        "europe", "european union", "eu", "eu only", "emea", "germany", "berlin",
        "munich", "frankfurt", "hamburg", "netherlands", "amsterdam", "ireland",
        "dublin", "france", "paris", "spain", "madrid", "barcelona", "poland",
        "warsaw", "portugal", "lisbon", "sweden", "stockholm", "austria",
        "vienna", "switzerland", "zurich", "italy", "milan", "czech", "prague",
        "denmark", "aarhus", "copenhagen", "norway", "oslo", "finland", "helsinki",
        "romania", "bucharest", "cluj", "luxembourg", "estonia", "tallinn",
        "greece", "athens", "hungary", "budapest", "serbia", "belgrade",
        "belgium", "brussels", "croatia", "bulgaria", "sofia", "slovakia",
        "slovenia", "lithuania", "vilnius", "latvia", "riga", "ukraine", "kyiv",
    ),
    "australia": (
        "australia", "sydney", "melbourne", "brisbane", "perth", "canberra",
        "new zealand", "auckland", "wellington", "anz", "australia only",
    ),
    "singapore": ("singapore",),
    "israel": ("israel", "tel aviv", "jerusalem", "haifa", "herzliya", "raanana"),
    "japan": ("japan", "tokyo", "osaka", "yokohama", "kyoto", "fukuoka"),
    "south_korea": ("south korea", "korea", "seoul", "busan"),
    "china": ("china", "beijing", "shanghai", "shenzhen", "guangzhou", "hangzhou", "chengdu"),
    "taiwan": ("taiwan", "taipei", "hsinchu"),
    "hong_kong": ("hong kong",),
    "philippines": ("philippines", "manila", "cebu"),
    "uae": ("united arab emirates", "uae", "u.a.e.", "dubai", "abu dhabi"),
    "saudi_arabia": ("saudi arabia", "ksa", "riyadh", "jeddah"),
    "qatar": ("qatar", "doha"),
    "egypt": ("egypt", "cairo"),
    "south_africa": ("south africa", "cape town", "johannesburg"),
    "nigeria": ("nigeria", "lagos"),
    "kenya": ("kenya", "nairobi"),
    "vietnam": ("vietnam", "ho chi minh", "hanoi"),
    "thailand": ("thailand", "bangkok"),
    "indonesia": ("indonesia", "jakarta"),
    "malaysia": ("malaysia", "kuala lumpur"),
    "pakistan": ("pakistan", "lahore", "karachi", "islamabad"),
    "turkey": ("turkey", "turkiye", "istanbul", "ankara"),
    "latam": (
        "latam", "latin america", "americas", "brazil", "sao paulo", "mexico",
        "torreon", "monterrey", "guadalajara", "argentina", "buenos aires",
        "colombia", "bogota", "chile", "santiago", "costa rica", "heredia",
        "peru", "lima", "uruguay", "montevideo",
    ),
}

_US_STATE_ABBR_RE = re.compile(
    r",\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b"
)

_WORLDWIDE_RE = re.compile(
    r"\b(?:worldwide|anywhere|global(?:ly)?|all\s+countries|international)\b",
    re.IGNORECASE,
)

_APAC_RE = re.compile(r"\b(?:apac|asia[\s-]pacific)\b", re.IGNORECASE)
_APAC_COUNTRIES = {"india", "australia", "singapore"}

# Hard security clearance / export-control restrictions (always require local citizenship)
_CLEARANCE_RE = re.compile(
    r"\b(?:active\s+)?(?:security\s+clearance|top\s+secret|secret\s+clearance|ts/sci|polygraph|"
    r"itar|ear\s+controlled|export\s+control(?:led)?|fedramp\s+cleared)\b",
    re.IGNORECASE,
)

# Explicit citizenship / permanent residency requirements by country
_CITIZENSHIP_PATTERNS: Dict[str, re.Pattern] = {
    "us": re.compile(
        r"\b(?:u\.?s\.?\s+citizens?(?:hip)?(?:\s+only|\s+required)?|united\s+states\s+citizens?(?:hip)?|"
        r"must\s+be\s+a\s+u\.?s\.?\s+citizen|u\.?s\.?\s+person|green\s+card\s+(?:holder|only|required)|"
        r"lawful\s+permanent\s+resident|u\.?s\.?\s+citizen\s+or\s+(?:lawful\s+)?permanent\s+resident)\b",
        re.IGNORECASE,
    ),
    "canada": re.compile(
        r"\b(?:canadian\s+citizens?(?:hip)?|permanent\s+resident\s+of\s+canada|eligible\s+to\s+work\s+in\s+canada)\b",
        re.IGNORECASE,
    ),
    "uk": re.compile(
        r"\b(?:british\s+citizens?(?:hip)?|uk\s+citizens?(?:hip)?|right\s+to\s+work\s+in\s+(?:the\s+)?uk|"
        r"eligible\s+to\s+work\s+in\s+(?:the\s+)?uk|indefinite\s+leave\s+to\s+remain)\b",
        re.IGNORECASE,
    ),
    "eu": re.compile(
        r"\b(?:eu\s+citizens?(?:hip)?|eu\s+work\s+permit|eligible\s+to\s+work\s+in\s+(?:the\s+)?(?:eu|europe)|"
        r"right\s+to\s+work\s+in\s+(?:the\s+)?(?:eu|europe|germany|ireland|netherlands|france))\b",
        re.IGNORECASE,
    ),
    "australia": re.compile(
        r"\b(?:australian\s+citizens?(?:hip)?|australian\s+permanent\s+resident|"
        r"right\s+to\s+work\s+in\s+australia|eligible\s+to\s+work\s+in\s+australia)\b",
        re.IGNORECASE,
    ),
}

_NO_SPONSORSHIP_RE = re.compile(
    r"\b(?:without\s+(?:visa\s+)?sponsorship|no\s+(?:visa\s+)?sponsorship|unable\s+to\s+sponsor|"
    r"cannot\s+(?:provide\s+)?(?:visa\s+)?sponsorship|will\s+not\s+sponsor|do\s+not\s+sponsor|"
    r"does\s+not\s+sponsor|sponsorship\s+(?:is\s+)?not\s+(?:available|offered|provided)|"
    r"not\s+(?:able|eligible)\s+(?:to\s+provide\s+|for\s+)?(?:visa\s+)?sponsorship)\b",
    re.IGNORECASE,
)

_LOCAL_AUTH_PATTERNS: Dict[str, re.Pattern] = {
    "us": re.compile(
        r"\b(?:(?:must\s+be\s+)?(?:legally\s+)?authorized\s+to\s+work\s+in\s+(?:the\s+)?(?:u\.?s\.?|united\s+states)|"
        r"u\.?s\.?\s+work\s+authorization|"
        r"must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:the\s+)?(?:u\.?s\.?|united\s+states|usa)|"
        r"(?:remote\s*(?:[-–,(]|\bin\s+(?:the\s+)?)\s*u\.?s\.?a?\)?|u\.?s\.?a?\s*(?:[-–]\s*)?remote)|"
        r"(?:within|across)\s+the\s+(?:u\.?s\.?|united\s+states)|"
        r"(?:open\s+to\s+)?(?:u\.?s\.?|united\s+states)\s+residents|"
        r"residents\s+of\s+(?:the\s+)?(?:u\.?s\.?|united\s+states)|"
        r"u\.?s\.?\s*(?:only|-only)|usa\s+only|us/canada\s+only|north\s+america\s+only|americas\s+only)\b",
        re.IGNORECASE,
    ),
    "canada": re.compile(
        r"\b(?:(?:must\s+be\s+)?(?:legally\s+)?authorized\s+to\s+work\s+in\s+canada|"
        r"canadian\s+work\s+authorization|"
        r"must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+canada|"
        r"(?:remote\s*(?:[-–,(]|\bin\s+)\s*canada\)?|canada\s*(?:[-–]\s*)?remote)|"
        r"(?:within|across)\s+canada|"
        r"canada\s+only|north\s+america\s+only|us/canada\s+only)\b",
        re.IGNORECASE,
    ),
    "uk": re.compile(
        r"\b(?:uk\s+work\s+authorization|"
        r"must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:the\s+)?(?:uk|united\s+kingdom)|"
        r"(?:remote\s*(?:[-–,(]|\bin\s+(?:the\s+)?)\s*(?:u\.?k\.?|united\s+kingdom)\)?|u\.?k\.?\s*(?:[-–]\s*)?remote)|"
        r"(?:within|across)\s+the\s+u\.?k\.?|"
        r"uk\s+only|emea\s+only)\b",
        re.IGNORECASE,
    ),
    "eu": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:the\s+)?(?:eu|europe|emea|germany|france|netherlands|ireland|spain|poland|sweden|denmark|norway|finland|switzerland|austria|italy|portugal|romania|belgium)|"
        r"(?:remote\s*(?:[-–,(]|\bin\s+(?:the\s+)?)\s*(?:eu|europe|emea|germany|france|netherlands|ireland|spain|poland|sweden|denmark|norway|finland|switzerland|austria|italy|portugal|romania|belgium)\)?|(?:eu|europe|emea)\s*(?:[-–]\s*)?remote)|"
        r"(?:within|across)\s+(?:the\s+)?(?:eu|europe|emea)|"
        r"eu\s+only|europe\s+only|emea\s+only)\b",
        re.IGNORECASE,
    ),
    "australia": re.compile(
        r"\b(?:australian\s+work\s+authorization|"
        r"must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+australia|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*australia\)?|(?:within|across)\s+australia|australia\s+only)\b",
        re.IGNORECASE,
    ),
    "singapore": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+singapore|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*singapore\)?|singapore\s+only)\b",
        re.IGNORECASE,
    ),
    "israel": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+israel|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*israel\)?|israel\s+only)\b",
        re.IGNORECASE,
    ),
    "japan": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+japan|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*japan\)?|japan\s+only)\b",
        re.IGNORECASE,
    ),
    "south_korea": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:south\s+)?korea|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*(?:south\s+)?korea\)?)\b",
        re.IGNORECASE,
    ),
    "china": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+china|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*china\)?|china\s+only)\b",
        re.IGNORECASE,
    ),
    "taiwan": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+taiwan|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*taiwan\)?)\b",
        re.IGNORECASE,
    ),
    "uae": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:the\s+)?(?:uae|united\s+arab\s+emirates|dubai)|"
        r"remote\s*(?:[-–,(]|\bin\s+(?:the\s+)?)\s*(?:uae|united\s+arab\s+emirates|dubai)\)?)\b",
        re.IGNORECASE,
    ),
    "saudi_arabia": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:saudi\s+arabia|ksa)|"
        r"remote\s*(?:[-–,(]|\bin\s+)\s*(?:saudi\s+arabia|ksa)\)?)\b",
        re.IGNORECASE,
    ),
    "philippines": re.compile(
        r"\b(?:must\s+(?:currently\s+)?(?:reside|live|be\s+located|be\s+based)\s+in\s+(?:the\s+)?philippines|"
        r"remote\s*(?:[-–,(]|\bin\s+(?:the\s+)?)\s*philippines\)?)\b",
        re.IGNORECASE,
    ),
    "latam": re.compile(r"\b(?:latam\s+only|must\s+(?:reside|be\s+located|be\s+based)\s+in\s+latam)\b", re.IGNORECASE),
}

_TITLE_COUNTRY_QUALIFIER_RE = re.compile(
    r"(?:[-–—,|/(]\s*)(US|USA|U\.S\.|UK|U\.K\.|EU|EMEA|LATAM|Canada|Australia|Israel|Japan|Germany|France|Singapore|United\s+States|United\s+Kingdom)(?=\s*(?:[)/|,]|$|\())"
)


def canonicalize_country(raw: str) -> str:
    val = (raw or "").strip().lower()
    if not val or val in ("any", "global", "worldwide", "any / global", "none"):
        return "global"
    if val in ("in", "ind", "india"):
        return "india"
    if val in ("us", "usa", "u.s.", "united states", "united states of america"):
        return "us"
    if val in ("ca", "can", "canada"):
        return "canada"
    if val in ("uk", "gb", "gbr", "united kingdom", "great britain"):
        return "uk"
    if val in ("eu", "europe", "germany", "france", "netherlands", "ireland", "spain", "poland"):
        return "eu"
    if val in ("au", "aus", "australia"):
        return "australia"
    if val in ("sg", "sgp", "singapore"):
        return "singapore"

    for country, kws in _COUNTRY_KEYWORDS.items():
        if any(re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", val) for k in kws):
            return country
    return "global"


def infer_user_country(criteria: Dict, profile: Optional[Dict] = None) -> str:
    explicit = criteria.get("work_authorization_country")
    if explicit is not None and str(explicit).strip() != "":
        return canonicalize_country(str(explicit))

    # Infer from locations + profile location + currency
    parts: List[str] = []
    for loc in (criteria.get("locations") or []):
        parts.append(str(loc))
    if profile and isinstance(profile.get("personal"), dict):
        parts.append(str(profile["personal"].get("location") or ""))

    blob = " ".join(parts).lower()
    for country, kws in _COUNTRY_KEYWORDS.items():
        if country == "latam":
            continue
        if any(re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", blob) for k in kws):
            return country

    if str(criteria.get("salary_currency") or "").upper() == "INR":
        return "india"

    return "global"


def detect_location_countries(location_text: str, strict_short_codes: bool = False) -> Set[str]:
    raw_text = location_text or ""
    loc_low = raw_text.lower()
    found: Set[str] = set()
    for country, kws in _COUNTRY_KEYWORDS.items():
        for kw in kws:
            if strict_short_codes and kw in ("us", "uk", "eu"):
                if re.search(r"(?<![A-Za-z])" + re.escape(kw.upper()) + r"(?![A-Za-z])", raw_text):
                    found.add(country)
                    break
            elif re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", loc_low):
                found.add(country)
                break
    if _US_STATE_ABBR_RE.search(raw_text):
        found.add("us")
    return found


def is_job_eligible(job: JobListing, criteria: Dict, profile: Optional[Dict] = None) -> Tuple[bool, str]:
    """
    Returns (True, "") if the user is eligible to apply for `job`,
    or (False, reason) if restricted by citizenship, visa sponsorship, or region.
    """
    exclude_restricted = criteria.get("exclude_restricted_citizenship", True)
    user_country = infer_user_country(criteria, profile)

    if user_country == "global" and not exclude_restricted:
        return True, ""

    title_desc = f"{job.title or ''}\n{job.description or ''}"
    loc_text = job.location or ""
    loc_countries = detect_location_countries(loc_text)

    if user_country == "global":
        return True, ""

    # 1. Hard clearance / export-control checks
    if exclude_restricted and _CLEARANCE_RE.search(title_desc):
        if user_country != "us":
            return False, "Requires security clearance / export-control eligibility"

    # 2. Foreign citizenship / permanent residency requirements
    if exclude_restricted:
        for country, pat in _CITIZENSHIP_PATTERNS.items():
            if country != user_country and pat.search(title_desc):
                return False, f"Restricted to {country.upper()} citizens/permanent residents"

        # 3. Explicit foreign work authorization / residency / region-only in title or description
        for country, pat in _LOCAL_AUTH_PATTERNS.items():
            if country != user_country and pat.search(f"{loc_text}\n{title_desc}"):
                return False, f"Requires {country.upper()} residency or local work authorization"

        # 4. No visa sponsorship on a non-local job
        if _NO_SPONSORSHIP_RE.search(title_desc):
            if user_country not in loc_countries:
                return False, "No visa sponsorship available for foreign applicants"

    # 5. Location country mismatch (e.g. US/Canada/UK-only location when user is in India)
    title_countries: Set[str] = set()
    if not loc_countries and job.title:
        title_match = _TITLE_COUNTRY_QUALIFIER_RE.search(job.title)
        if title_match:
            tc = canonicalize_country(title_match.group(1))
            if tc != "global":
                title_countries.add(tc)
        title_countries.update(detect_location_countries(job.title, strict_short_codes=True))
        loc_countries.update(title_countries)

    if loc_countries and user_country not in loc_countries:
        is_worldwide = bool(_WORLDWIDE_RE.search(loc_text))
        is_apac_match = bool(_APAC_RE.search(loc_text)) and user_country in _APAC_COUNTRIES and not title_countries
        if not is_worldwide and not is_apac_match:
            # Allow if user explicitly listed this foreign city/country in their target locations
            user_locs = [str(l).strip().lower() for l in (criteria.get("locations") or []) if str(l).strip()]
            loc_low = loc_text.lower()
            explicitly_requested = any(
                ul not in ("remote", "hybrid", "onsite", "worldwide", "global", "anywhere")
                and (
                    bool(re.search(r"(?<![a-z])" + re.escape(ul) + r"(?![a-z])", loc_low))
                    or (canonicalize_country(ul) != "global" and canonicalize_country(ul) in loc_countries)
                )
                for ul in user_locs
            )
            if not explicitly_requested:
                return False, f"Location ({loc_text}) is outside {user_country.upper()} eligibility"

    return True, ""
