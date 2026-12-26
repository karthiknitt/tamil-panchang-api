import json
import os
from datetime import UTC, date, datetime, timedelta
from datetime import timezone as dt_timezone
from typing import Annotated

import swisseph as swe
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import TextContent, Tool
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

# The AGPL (section 13) requires a network service to offer its users the source code.
# If you run a modified copy, point this at your own source.
SOURCE_URL = "https://github.com/karthiknitt/tamil-panchang-api"

app = FastAPI(
    title="Tamil Panchang API",
    description=(
        "Self-hosted Tamil Panchang API using Drik Panchanga calculations. "
        f"Source code: {SOURCE_URL}"
    ),
    version="1.0.0",
    license_info={
        "name": "AGPL-3.0-or-later",
        "url": "https://www.gnu.org/licenses/agpl-3.0.html",
    },
)

# Enable CORS for public API consumers (no cookies/credentials in this API)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Restrict Host header to trusted hosts (Vercel domains + local dev)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        "*.vercel.app",
        "vercel.app",
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "testserver",
    ],
)

# Set the ephemeris path — env var override, then relative to this file, then Docker default.
_ephe_path = os.environ.get("SWISSEPH_PATH")
if not _ephe_path:
    for candidate in ("/app/ephe", os.path.join(os.path.dirname(__file__), "ephe")):
        if os.path.isdir(candidate):
            _ephe_path = candidate
            break
    _ephe_path = _ephe_path or "/app/ephe"
swe.set_ephe_path(_ephe_path)


# --- Security headers ---
@app.middleware("http")
async def security_headers_middleware(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return response


# --- Request body size limit ---
MAX_REQUEST_BODY_BYTES = 16 * 1024


@app.middleware("http")
async def body_size_limit_middleware(request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_REQUEST_BODY_BYTES:
        return JSONResponse(
            status_code=413,
            content={"detail": "Request body too large (max 16KB)"},
        )
    return await call_next(request)


# --- Rate limiting (per-client IP, uses X-Forwarded-For as set by Vercel) ---
def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    client = request.client
    return client.host if client else "unknown"


limiter = Limiter(key_func=_client_ip)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exceeded_handler(request, exc):
    response = JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Please retry later."},
    )
    retry_after = getattr(exc, "retry_after", None)
    response.headers["Retry-After"] = str(int(retry_after)) if retry_after else "60"
    return response


class PanchangRequest(BaseModel):
    date: str = Field(
        ...,
        description="Date in YYYY-MM-DD format",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    latitude: float = Field(..., ge=-90, le=90, description="Latitude of location")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude of location")
    timezone: float = Field(5.5, ge=-12, le=14, description="Timezone offset (default: IST 5.5)")
    time: str | None = Field(
        None,
        description=(
            "Optional local time (HH:MM or HH:MM:SS) on the given date for the time-aware "
            "'current' block. Omitted: the current time if the date is today at the location, "
            "otherwise sunrise."
        ),
        pattern=r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$",
    )

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        parsed = datetime.strptime(v, "%Y-%m-%d")
        if not (1900 <= parsed.year <= 2100):
            raise ValueError("date must be between 1900 and 2100")
        return v


class LocationRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    timezone: float = Field(5.5, ge=-12, le=14)


class MonthRequest(LocationRequest):
    year: int = Field(..., ge=1900, le=2100)
    month: int = Field(..., ge=1, le=12)


# Tamil month names
TAMIL_MONTHS = [
    "Chithirai",
    "Vaikasi",
    "Aani",
    "Aadi",
    "Aavani",
    "Purattasi",
    "Aippasi",
    "Karthigai",
    "Margazhi",
    "Thai",
    "Maasi",
    "Panguni",
]

# Nakshatra names (Tamil)
NAKSHATRAS_TAMIL = [
    "Aswini",
    "Bharani",
    "Karthigai",
    "Rohini",
    "Mirugasiridam",
    "Thiruvathirai",
    "Punarpoosam",
    "Poosam",
    "Ayilyam",
    "Makam",
    "Puram",
    "Uthiram",
    "Hastham",
    "Chithirai",
    "Swathi",
    "Visakam",
    "Anusham",
    "Kettai",
    "Moolam",
    "Pooradam",
    "Uthiradam",
    "Thiruvonam",
    "Avittam",
    "Sadayam",
    "Poorattathi",
    "Uthirattathi",
    "Revathi",
]

# Tithi names (Tamil)
TITHIS_TAMIL = [
    "Prathama",
    "Dwithiya",
    "Thrithiya",
    "Chathurthi",
    "Panchami",
    "Shashthi",
    "Sapthami",
    "Ashtami",
    "Navami",
    "Dasami",
    "Ekadasi",
    "Dwadasi",
    "Trayodasi",
    "Chaturdasi",
    "Pournami/Amavasya",
]

# Yoga names
YOGAS = [
    "Vishkambha",
    "Priti",
    "Ayushman",
    "Saubhagya",
    "Shobhana",
    "Atiganda",
    "Sukarman",
    "Dhriti",
    "Shoola",
    "Ganda",
    "Vriddhi",
    "Dhruva",
    "Vyaghata",
    "Harshana",
    "Vajra",
    "Siddhi",
    "Vyatipata",
    "Variyan",
    "Parigha",
    "Shiva",
    "Siddha",
    "Sadhya",
    "Shubha",
    "Shukla",
    "Brahma",
    "Indra",
    "Vaidhriti",
]

# Karana names
KARANAS = [
    "Bava",
    "Balava",
    "Kaulava",
    "Taitila",
    "Garaja",
    "Vanija",
    "Vishti",
    "Shakuni",
    "Chatushpada",
    "Naga",
    "Kimstughna",
]

# Weekday names (Tamil)
WEEKDAYS_TAMIL = ["Gnayiru", "Thingal", "Sevvai", "Budhan", "Viyazhan", "Velli", "Sani"]

# Names in Tamil script, in the same order as the lists above. Tithi 15 and 30 have their
# own names (Pournami, Amavasai), so they are not in the list.
TAMIL_MONTHS_SCRIPT = [
    "சித்திரை",
    "வைகாசி",
    "ஆனி",
    "ஆடி",
    "ஆவணி",
    "புரட்டாசி",
    "ஐப்பசி",
    "கார்த்திகை",
    "மார்கழி",
    "தை",
    "மாசி",
    "பங்குனி",
]

NAKSHATRAS_SCRIPT = [
    "அஸ்வினி",
    "பரணி",
    "கார்த்திகை",
    "ரோகிணி",
    "மிருகசீரிடம்",
    "திருவாதிரை",
    "புனர்பூசம்",
    "பூசம்",
    "ஆயில்யம்",
    "மகம்",
    "பூரம்",
    "உத்திரம்",
    "ஹஸ்தம்",
    "சித்திரை",
    "சுவாதி",
    "விசாகம்",
    "அனுஷம்",
    "கேட்டை",
    "மூலம்",
    "பூராடம்",
    "உத்திராடம்",
    "திருவோணம்",
    "அவிட்டம்",
    "சதயம்",
    "பூரட்டாதி",
    "உத்திரட்டாதி",
    "ரேவதி",
]

TITHIS_SCRIPT = [
    "பிரதமை",
    "துவிதியை",
    "திருதியை",
    "சதுர்த்தி",
    "பஞ்சமி",
    "சஷ்டி",
    "சப்தமி",
    "அஷ்டமி",
    "நவமி",
    "தசமி",
    "ஏகாதசி",
    "துவாதசி",
    "திரயோதசி",
    "சதுர்த்தசி",
]

YOGAS_SCRIPT = [
    "விஷ்கம்பம்",
    "பிரீதி",
    "ஆயுஷ்மான்",
    "சௌபாக்கியம்",
    "சோபனம்",
    "அதிகண்டம்",
    "சுகர்மம்",
    "திருதி",
    "சூலம்",
    "கண்டம்",
    "விருத்தி",
    "துருவம்",
    "வியாகாதம்",
    "ஹர்ஷணம்",
    "வஜ்ரம்",
    "சித்தி",
    "வியதீபாதம்",
    "வரியான்",
    "பரிகம்",
    "சிவம்",
    "சித்தம்",
    "சாத்தியம்",
    "சுபம்",
    "சுப்பிரம்",
    "பிராமியம்",
    "ஐந்திரம்",
    "வைதிருதி",
]

KARANAS_SCRIPT = [
    "பவம்",
    "பாலவம்",
    "கௌலவம்",
    "தைதுலம்",
    "கரசை",
    "வணிசை",
    "பத்திரை",
    "சகுனி",
    "சதுஷ்பாதம்",
    "நாகவம்",
    "கிம்ஸ்துக்கினம்",
]

WEEKDAYS_SCRIPT = [
    "ஞாயிறு",
    "திங்கள்",
    "செவ்வாய்",
    "புதன்",
    "வியாழன்",
    "வெள்ளி",
    "சனி",
]

RASIS_SCRIPT = [
    "மேஷம்",
    "ரிஷபம்",
    "மிதுனம்",
    "கடகம்",
    "சிம்மம்",
    "கன்னி",
    "துலாம்",
    "விருச்சிகம்",
    "தனுசு",
    "மகரம்",
    "கும்பம்",
    "மீனம்",
]


def tithi_script(number):
    """Tamil-script name of tithi 1-30."""
    if number == 15:
        return "பௌர்ணமி"
    if number == 30:
        return "அமாவாசை"
    return TITHIS_SCRIPT[(number - 1) % 15]


# The 28 Anandadi yogas (returned as "amirthathi_yoga"), from weekday + nakshatra.
AMIRTHATHI_YOGAS = [
    "Ananda",
    "Kaladanda",
    "Dhumra",
    "Dhata",
    "Saumya",
    "Dhwanksha",
    "Dhwaja",
    "Srivatsa",
    "Vajra",
    "Mudgara",
    "Chhatra",
    "Mitra",
    "Manasa",
    "Padma",
    "Lambaka",
    "Utpata",
    "Mrityu",
    "Kana",
    "Siddhi",
    "Shubha",
    "Amrita",
    "Musala",
    "Gada",
    "Matanga",
    "Rakshasa",
    "Chara",
    "Sthira",
    "Pravardhamana",
]

# Avoided for their whole length (Muhurta Chintamani).
AMIRTHATHI_INAUSPICIOUS = {"Kaladanda", "Utpata", "Mrityu", "Rakshasa"}

# Only the opening part is avoided, so neither good nor bad for the whole period.
AMIRTHATHI_NEUTRAL = {
    "Dhumra",
    "Dhwanksha",
    "Vajra",
    "Mudgara",
    "Padma",
    "Lambaka",
    "Kana",
    "Musala",
    "Gada",
    "Chara",
}

# Rutu (Season) names based on Tamil solar months
RUTU_NAMES = {
    "Chithirai": "Vasantha Rutu (Spring)",
    "Vaikasi": "Vasantha Rutu (Spring)",
    "Aani": "Greeshma Rutu (Summer)",
    "Aadi": "Greeshma Rutu (Summer)",
    "Aavani": "Varsha Rutu (Monsoon)",
    "Purattasi": "Varsha Rutu (Monsoon)",
    "Aippasi": "Sharad Rutu (Autumn)",
    "Karthigai": "Sharad Rutu (Autumn)",
    "Margazhi": "Hemantha Rutu (Pre-Winter)",
    "Thai": "Hemantha Rutu (Pre-Winter)",
    "Maasi": "Shishira Rutu (Winter)",
    "Panguni": "Shishira Rutu (Winter)",
}

# Gowri Panchangam names
GOWRI_NAMES = [
    "Uthi",
    "Amridha",
    "Rogam",
    "Labam",
    "Dhanam",
    "Sugam",
    "Visham",
    "Soram",
]

# Gowri Panchangam sequence for each weekday (Day - Sunrise to Sunset)
# Each day starts with a different sequence based on weekday
# Sunday=0, Monday=1, ..., Saturday=6
GOWRI_DAY_SEQUENCE = [
    [
        "Uthi",
        "Amridha",
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
        "Visham",
        "Soram",
    ],  # Sunday
    [
        "Labam",
        "Dhanam",
        "Sugam",
        "Visham",
        "Soram",
        "Amridha",
        "Uthi",
        "Rogam",
    ],  # Monday
    [
        "Visham",
        "Soram",
        "Uthi",
        "Amridha",
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
    ],  # Tuesday
    [
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
        "Visham",
        "Soram",
        "Uthi",
        "Amridha",
    ],  # Wednesday
    [
        "Dhanam",
        "Sugam",
        "Soram",
        "Uthi",
        "Amridha",
        "Visham",
        "Rogam",
        "Labam",
    ],  # Thursday
    [
        "Sugam",
        "Soram",
        "Uthi",
        "Visham",
        "Amridha",
        "Rogam",
        "Labam",
        "Dhanam",
    ],  # Friday
    [
        "Soram",
        "Uthi",
        "Visham",
        "Amridha",
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
    ],  # Saturday
]

# Gowri Panchangam sequence for night (Sunset to next Sunrise)
GOWRI_NIGHT_SEQUENCE = [
    [
        "Amridha",
        "Visham",
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
        "Soram",
        "Uthi",
    ],  # Sunday
    [
        "Uthi",
        "Amridha",
        "Rogam",
        "Labam",
        "Sugam",
        "Dhanam",
        "Visham",
        "Soram",
    ],  # Monday
    [
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
        "Visham",
        "Soram",
        "Uthi",
        "Amridha",
    ],  # Tuesday
    [
        "Dhanam",
        "Sugam",
        "Soram",
        "Uthi",
        "Amridha",
        "Visham",
        "Rogam",
        "Labam",
    ],  # Wednesday
    [
        "Visham",
        "Soram",
        "Uthi",
        "Amridha",
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
    ],  # Thursday
    [
        "Rogam",
        "Labam",
        "Dhanam",
        "Sugam",
        "Soram",
        "Uthi",
        "Visham",
        "Amridha",
    ],  # Friday
    [
        "Labam",
        "Dhanam",
        "Sugam",
        "Visham",
        "Soram",
        "Uthi",
        "Amridha",
        "Rogam",
    ],  # Saturday
]

# Auspicious Gowri periods (Nalla Neram)
AUSPICIOUS_GOWRI = ["Amridha", "Uthi", "Labam", "Sugam", "Dhanam"]

# Inauspicious Gowri periods
INAUSPICIOUS_GOWRI = ["Visham", "Rogam", "Soram"]

# Planetary names for Hora
PLANETS_HORA = ["Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars"]

# Chaldean order for Hora (repeating sequence)
# Starts with day ruler: Sun (Sunday), Moon (Monday), Mars (Tuesday), Mercury (Wednesday),
# Jupiter (Thursday), Venus (Friday), Saturn (Saturday)
HORA_DAY_RULERS = [0, 3, 6, 2, 5, 1, 4]  # Indices in PLANETS_HORA

# Nakshatra classifications based on sight direction
# Mel Nokku (Upward looking) - Good for construction, worship, planting upward-growing things
MEL_NOKKU_NAKSHATRAS = [
    "Rohini",
    "Thiruvathirai",
    "Poosam",
    "Uthiram",
    "Uthiradam",
    "Uthirattathi",
    "Thiruvonam",
    "Avittam",
    "Sadayam",
]

# Keezh Nokku (Downward looking) - Good for digging, mining, laying foundations
KEEZH_NOKKU_NAKSHATRAS = [
    "Bharani",
    "Karthigai",
    "Ayilyam",
    "Makam",
    "Puram",
    "Moolam",
    "Pooradam",
    "Poorattathi",
]

# Sama Nokku (Forward/Side looking) - Good for travel, vehicles, horizontal activities
SAMA_NOKKU_NAKSHATRAS = [
    "Aswini",
    "Mirugasiridam",
    "Punarpoosam",
    "Hastham",
    "Chithirai",
    "Swathi",
    "Anusham",
    "Visakam",
    "Kettai",
    "Revathi",
]

# Special yogas (Tamil "Amirthathi yogam") from weekday + nakshatra: one row per nakshatra,
# one letter per weekday from Sunday to Saturday.
# A = Amrita, S = Siddha (auspicious); M = Marana, P = Prabalarishta (inauspicious).
_SPECIAL_YOGA_ROWS = [
    # SMTWTFS
    "SSSMAAS",  # Aswini
    "PSSSSSS",  # Bharani
    "SMSAMSS",  # Karthigai
    "SAASMMA",  # Rohini
    "SSSSMSS",  # Mirugasiridam
    "SSMSMSS",  # Thiruvathirai
    "SASSASS",  # Punarpoosam
    "SSSSSMS",  # Poosam
    "SSSSSMM",  # Ayilyam
    "MMSSAMA",  # Makam
    "SSSASSS",  # Puram
    "ASAAMSM",  # Uthiram
    "SSSMSAM",  # Hastham
    "SPSSSSM",  # Chithirai
    "SASSASS",  # Swathi
    "MMMSSSS",  # Visakam
    "MSSSSSS",  # Anusham
    "MSMSPMS",  # Kettai
    "ASAMSAS",  # Moolam
    "SMSASPS",  # Pooradam
    "AMPASSS",  # Uthiradam
    "AASSSMS",  # Thiruvonam
    "MSSPSSS",  # Avittam
    "SSMSMSA",  # Sadayam
    "SMMASSM",  # Poorattathi
    "ASASSSS",  # Uthirattathi
    "ASSMSSP",  # Revathi
]
_SPECIAL_YOGA_LETTERS = {"A": "Amrita", "S": "Siddha", "M": "Marana", "P": "Prabalarishta"}

# {weekday (Sunday=0): {nakshatra_index: yoga name}}
SPECIAL_YOGAS = {
    weekday: {
        nakshatra: _SPECIAL_YOGA_LETTERS[row[weekday]]
        for nakshatra, row in enumerate(_SPECIAL_YOGA_ROWS)
    }
    for weekday in range(7)
}

# --- Muhurta / Vastu date-selection rules (Tamil traditional almanac convention) ---
#
# Rikta tithis (4th, 9th, 14th of either paksha) are avoided for auspicious starts.
# Tithi "number" runs 1-30; number % 15 gives 4, 9, or 14 for all six rikta tithis.
MUHURTA_RIKTA_TITHI_MOD = {4, 9, 14}

# Amavasya (new moon) is the 30th tithi (Krishna Paksha "Pournami/Amavasya").
MUHURTA_AMAVASYA_TITHI_NUMBER = 30

# Vishti (Bhadra) karana is classically inauspicious for starting new ventures.
MUHURTA_EXCLUDED_KARANAS = ["Vishti"]

# Weekdays traditionally avoided for Griha Pravesam / Bhoomi Pooja.
VASTU_EXCLUDED_VARAS = ["Tuesday", "Saturday"]

# Tamil months traditionally avoided for Griha Pravesam / Bhoomi Pooja.
VASTU_EXCLUDED_TAMIL_MONTHS = ["Aadi", "Margazhi"]

# Activity-specific Muhurta rules. Each activity layers on top of the "general"
# Panchanga Shuddhi checks (rikta tithi, Vishti karana, Chandrashtamam, inauspicious
# Amirthathi Yoga, Marana or Prabalarishta special yoga).
#
# Griha Pravesam (housewarming) reuses MEL_NOKKU_NAKSHATRAS — nakshatras this repo
# already classifies as "Mel Nokku Naal" (upward-looking, suitable for construction/
# housewarming/religious ceremonies, see get_nokku_naal()).
#
# Bhoomi Pooja (foundation-laying) reuses KEEZH_NOKKU_NAKSHATRAS — nakshatras this
# repo already classifies as "Keezh Nokku Naal" (downward-looking, suitable for
# digging/laying foundations, see get_nokku_naal()).
MUHURTA_ACTIVITY_RULES = {
    "general": {
        "label": "General Muhurta",
        "required_nakshatras": None,
        "excluded_varas": [],
        "excluded_tamil_months": [],
        "exclude_amavasya": False,
    },
    "griha_pravesam": {
        "label": "Griha Pravesam (Housewarming)",
        "required_nakshatras": MEL_NOKKU_NAKSHATRAS,
        "excluded_varas": VASTU_EXCLUDED_VARAS,
        "excluded_tamil_months": VASTU_EXCLUDED_TAMIL_MONTHS,
        "exclude_amavasya": True,
    },
    "bhoomi_pooja": {
        "label": "Bhoomi Pooja (Foundation-laying)",
        "required_nakshatras": KEEZH_NOKKU_NAKSHATRAS,
        "excluded_varas": VASTU_EXCLUDED_VARAS,
        "excluded_tamil_months": VASTU_EXCLUDED_TAMIL_MONTHS,
        "exclude_amavasya": True,
    },
}


MUHURTA_MAX_RANGE_DAYS = 60


class MuhurtaRequest(BaseModel):
    start_date: str = Field(
        ...,
        description="Start of the date range to scan, YYYY-MM-DD",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    end_date: str = Field(
        ...,
        description="End of the date range to scan (inclusive), YYYY-MM-DD",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    latitude: float = Field(..., ge=-90, le=90, description="Latitude of location")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude of location")
    timezone: float = Field(5.5, ge=-12, le=14, description="Timezone offset (default: IST 5.5)")
    activity: str = Field(
        "general",
        description=f"Muhurta activity type: one of {sorted(MUHURTA_ACTIVITY_RULES)}",
    )

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        parsed = datetime.strptime(v, "%Y-%m-%d")
        if not (1900 <= parsed.year <= 2100):
            raise ValueError("date must be between 1900 and 2100")
        return v

    @field_validator("activity")
    @classmethod
    def validate_activity(cls, v: str) -> str:
        if v not in MUHURTA_ACTIVITY_RULES:
            raise ValueError(f"activity must be one of {sorted(MUHURTA_ACTIVITY_RULES)}")
        return v


def evaluate_muhurta_day(panchang, activity):
    """
    Evaluate whether a single day (as returned by compute_panchang) qualifies as
    an auspicious Muhurta for the given activity, per Tamil traditional almanac
    convention.

    General Panchanga Shuddhi checks (applied to every activity):
    - Reject Rikta tithis (4th, 9th, 14th of either paksha)
    - Reject Vishti (Bhadra) karana
    - Reject inauspicious Amirthathi Yoga
    - Reject Marana and Prabalarishta special yogas

    Activity-specific checks come from MUHURTA_ACTIVITY_RULES:
    - required_nakshatras: Moon's nakshatra must be in this list (if set)
    - excluded_varas: weekday (English name) must not be in this list
    - excluded_tamil_months: Tamil month must not be in this list
    - exclude_amavasya: reject the 30th tithi (new moon)

    Args:
        panchang: dict shaped like compute_panchang()'s return value (must
            contain at least: tithi, karana, nakshatra, amirthathi_yoga,
            special_yoga, weekday, tamil_month)
        activity: one of the keys in MUHURTA_ACTIVITY_RULES

    Returns:
        dict with "qualifies" (bool) and "reasons" (list of str, empty if
        qualifies is True)
    """
    if activity not in MUHURTA_ACTIVITY_RULES:
        raise ValueError(
            f"Unknown muhurta activity '{activity}'. "
            f"Valid activities: {sorted(MUHURTA_ACTIVITY_RULES)}"
        )

    rules = MUHURTA_ACTIVITY_RULES[activity]
    reasons = []

    tithi = panchang["tithi"]
    if tithi["number"] % 15 in MUHURTA_RIKTA_TITHI_MOD:
        reasons.append(f"Rikta tithi ({tithi['name']}) — avoided for auspicious starts")

    if rules["exclude_amavasya"] and tithi["number"] == MUHURTA_AMAVASYA_TITHI_NUMBER:
        reasons.append("Amavasya (new moon) — avoided for this activity")

    karana = panchang["karana"]
    if karana["name"] in MUHURTA_EXCLUDED_KARANAS:
        reasons.append(f"{karana['name']} karana is inauspicious for new ventures")

    amirthathi_yoga = panchang["amirthathi_yoga"]
    if amirthathi_yoga["type"] == "Inauspicious":
        reasons.append(f"Inauspicious Amirthathi Yoga ({amirthathi_yoga['name']})")

    special_yoga = panchang["special_yoga"]
    if special_yoga["name"] in ("Marana", "Prabalarishta"):
        reasons.append(
            f"{special_yoga['name']} special yoga — inauspicious for starting new ventures"
        )

    nakshatra = panchang["nakshatra"]
    if (
        rules["required_nakshatras"] is not None
        and nakshatra["name"] not in rules["required_nakshatras"]
    ):
        reasons.append(
            f"Nakshatra ({nakshatra['name']}) is not in the approved list for "
            f"{rules['label']}: {rules['required_nakshatras']}"
        )

    weekday_english = panchang["weekday"]["english"]
    if weekday_english in rules["excluded_varas"]:
        reasons.append(f"{weekday_english} is traditionally avoided for {rules['label']}")

    tamil_month = panchang["tamil_month"]
    if tamil_month in rules["excluded_tamil_months"]:
        reasons.append(f"Tamil month {tamil_month} is traditionally avoided for {rules['label']}")

    return {"qualifies": len(reasons) == 0, "reasons": reasons}


def julian_day(year, month, day, hour=0, minute=0, second=0):
    """
    Convert a Gregorian calendar date and time to Julian Day Number.

    Julian Day Number is a continuous count of days since the beginning of the
    Julian Period (January 1, 4713 BC, Monday, 12:00 UT). It's used in astronomical
    calculations for precise time measurements.

    Args:
        year (int): Year in Gregorian calendar
        month (int): Month (1-12)
        day (int): Day of month (1-31)
        hour (int, optional): Hour of day (0-23). Defaults to 0.
        minute (int, optional): Minute (0-59). Defaults to 0.
        second (int, optional): Second (0-59). Defaults to 0.

    Returns:
        float: Julian Day Number as a decimal value

    Example:
        >>> julian_day(2025, 11, 28, 12, 30, 0)
        2460643.0208333335
    """
    decimal_time = hour + minute / 60.0 + second / 3600.0
    return swe.julday(year, month, day, decimal_time)


def get_sun_moon_positions(jd):
    """
    Calculate the sidereal (Nirayana) ecliptic longitude positions of the Sun and Moon.

    Uses PySwisseph library to calculate precise astronomical positions at a
    given Julian Day. Returns sidereal (Nirayana) longitude values using Lahiri
    Ayanamsa, which is the standard for Tamil panchang calculations.

    Args:
        jd (float): Julian Day Number for the calculation time

    Returns:
        tuple: (sun_longitude, moon_longitude, ayanamsa)
            - sun_longitude (float): Sun's sidereal longitude in degrees (0-360)
            - moon_longitude (float): Moon's sidereal longitude in degrees (0-360)
            - ayanamsa (float): Lahiri Ayanamsa value at the given JD

    Example:
        >>> get_sun_moon_positions(2460643.0)
        (221.45, 98.23, 24.22)  # Example sidereal values
    """
    # Set sidereal mode to Lahiri (default for Tamil/Indian astrology)
    swe.set_sid_mode(swe.SIDM_LAHIRI)

    # Get Lahiri Ayanamsa for this date
    ayanamsa = swe.get_ayanamsa_ut(jd)

    # Calculate tropical positions
    sun_tropical = swe.calc_ut(jd, swe.SUN)[0][0]
    moon_tropical = swe.calc_ut(jd, swe.MOON)[0][0]

    # Convert to sidereal by subtracting ayanamsa
    sun_sidereal = (sun_tropical - ayanamsa) % 360
    moon_sidereal = (moon_tropical - ayanamsa) % 360

    return sun_sidereal, moon_sidereal, ayanamsa


def get_tithi(sun_long, moon_long):
    """
    Calculate the current Tithi (lunar day) from Sun and Moon positions.

    Tithi is the lunar day in Hindu calendar, defined by the angular relationship
    between the Sun and Moon. Each tithi spans 12 degrees of separation and there
    are 30 tithis in a lunar month (15 in waxing/Shukla Paksha, 15 in waning/Krishna Paksha).

    Calculation method:
    - Angular difference = (Moon longitude - Sun longitude) mod 360
    - Tithi number = floor(difference / 12)
    - Each 12° represents one tithi
    - Tithis 0-14: Shukla Paksha (waxing moon, leading to Pournami/Full Moon)
    - Tithis 15-29: Krishna Paksha (waning moon, leading to Amavasya/New Moon)

    Args:
        sun_long (float): Sun's tropical longitude in degrees (0-360)
        moon_long (float): Moon's tropical longitude in degrees (0-360)

    Returns:
        dict: Tithi information containing:
            - number (int): Tithi number (1-30)
            - name (str): Tamil name of the tithi
            - paksha (str): "Shukla Paksha" (waxing) or "Krishna Paksha" (waning)
            - remaining (float): Percentage of tithi remaining (0-100)

    Example:
        >>> get_tithi(245.0, 280.0)
        {'number': 3, 'name': 'Thrithiya', 'paksha': 'Shukla Paksha', 'remaining': 8.33}
    """
    # Calculate angular separation between Moon and Sun
    diff = (moon_long - sun_long) % 360
    tithi_num = int(diff / 12)  # Each tithi is 12 degrees
    tithi_remaining = (diff % 12) / 12

    paksha = "Shukla Paksha" if tithi_num < 15 else "Krishna Paksha"
    tithi_name = TITHIS_TAMIL[tithi_num % 15]

    return {
        "number": tithi_num + 1,
        "name": tithi_name,
        "tamil": tithi_script(tithi_num + 1),
        "paksha": paksha,
        "remaining": round((1 - tithi_remaining) * 100, 2),
    }


def get_tithi_transitions(start_jd, end_jd, timezone, reference_date):
    """
    All tithis between ``start_jd`` (sunrise) and ``end_jd`` (next sunrise), with their
    start and end times. See get_element_transitions().
    """
    return get_element_transitions(_element_tithi, start_jd, end_jd, timezone, reference_date)


def get_nakshatra(moon_long):
    """
    Calculate the current Nakshatra (lunar mansion) from Moon's position.

    Nakshatra is the lunar mansion in Hindu astrology. There are 27 nakshatras
    dividing the 360-degree zodiac into 27 equal parts of 13.33° each. The Moon
    spends approximately one day in each nakshatra.

    Calculation method:
    - Each nakshatra spans 13.33° (360° / 27)
    - Nakshatra number = floor(Moon longitude × 27 / 360)
    - The position determines which of the 27 nakshatras the Moon is in

    Args:
        moon_long (float): Moon's tropical longitude in degrees (0-360)

    Returns:
        dict: Nakshatra information containing:
            - number (int): Nakshatra number (1-27)
            - name (str): Tamil name of the nakshatra
            - remaining (float): Percentage of nakshatra remaining (0-100)

    Example:
        >>> get_nakshatra(123.45)
        {'number': 10, 'name': 'Makam', 'remaining': 23.45}
    """
    # Calculate which nakshatra the Moon is in (each is 13.33 degrees)
    nak_num = int(moon_long * 27 / 360)
    nak_remaining = (moon_long * 27 / 360) % 1

    return {
        "number": nak_num + 1,
        "name": NAKSHATRAS_TAMIL[nak_num],
        "tamil": NAKSHATRAS_SCRIPT[nak_num],
        "remaining": round((1 - nak_remaining) * 100, 2),
    }


def get_nakshatra_transitions(start_jd, end_jd, timezone, reference_date):
    """
    All nakshatras between ``start_jd`` (sunrise) and ``end_jd`` (next sunrise), with their
    start and end times. See get_element_transitions().
    """
    return get_element_transitions(_element_nakshatra, start_jd, end_jd, timezone, reference_date)


def get_yoga(sun_long, moon_long):
    """
    Calculate the current Yoga from Sun and Moon positions.

    Yoga is one of the five key elements (Panchangam) in Hindu calendar. There are
    27 yogas, each representing a specific combination of Sun and Moon positions.
    Yoga is calculated from the sum of Sun and Moon longitudes.

    Calculation method:
    - Yoga value = (Sun longitude + Moon longitude) mod 360
    - Yoga number = floor(Yoga value × 27 / 360)
    - Each yoga spans 13.33° (360° / 27)

    Some yogas are considered auspicious (e.g., Siddhi, Brahma) while others
    are inauspicious (e.g., Vyatipata, Vaidhriti).

    Args:
        sun_long (float): Sun's tropical longitude in degrees (0-360)
        moon_long (float): Moon's tropical longitude in degrees (0-360)

    Returns:
        dict: Yoga information containing:
            - number (int): Yoga number (1-27)
            - name (str): Name of the yoga
            - remaining (float): Percentage of yoga remaining (0-100)

    Example:
        >>> get_yoga(245.0, 123.0)
        {'number': 28, 'name': 'Vishkambha', 'remaining': 15.67}
    """
    # Calculate sum of Sun and Moon longitudes
    yoga_val = (sun_long + moon_long) % 360
    yoga_num = int(yoga_val * 27 / 360)  # Each yoga is 13.33 degrees
    yoga_remaining = (yoga_val * 27 / 360) % 1

    return {
        "number": yoga_num + 1,
        "name": YOGAS[yoga_num],
        "tamil": YOGAS_SCRIPT[yoga_num],
        "remaining": round((1 - yoga_remaining) * 100, 2),
    }


def get_yoga_transitions(start_jd, end_jd, timezone, reference_date):
    """
    All yogas between ``start_jd`` (sunrise) and ``end_jd`` (next sunrise), with their
    start and end times. See get_element_transitions().
    """
    return get_element_transitions(_element_yoga, start_jd, end_jd, timezone, reference_date)


def get_karana(sun_long, moon_long):
    """
    Calculate the current Karana from Sun and Moon positions.

    Karana is half of a Tithi. While there are 30 tithis in a lunar month,
    there are 60 karanas. Each karana is 6 degrees of separation between
    Moon and Sun (half of tithi's 12 degrees).

    There are 11 karanas total:
    - 7 movable karanas (Bava, Balava, Kaulava, Taitila, Garaja, Vanija, Vishti)
      that repeat 8 times in sequence
    - 4 fixed karanas that occur once: Shakuni, Chatushpada and Naga at the end of the
      lunar month, Kimstughna at its start

    Calculation method:
    - Angular difference = (Moon longitude - Sun longitude) mod 360
    - Karana number = floor(difference / 6)
    - Karana 1 (first half of Shukla Prathama): Kimstughna
    - Karanas 2-57: Cycling through the 7 movable karanas, starting with Bava
    - Karanas 58-60: Shakuni, Chatushpada, Naga

    Args:
        sun_long (float): Sun's tropical longitude in degrees (0-360)
        moon_long (float): Moon's tropical longitude in degrees (0-360)

    Returns:
        dict: Karana information containing:
            - number (int): Karana number (1-60)
            - name (str): Name of the karana

    Example:
        >>> get_karana(245.0, 280.0)
        {'number': 6, 'name': 'Garaja'}
    """
    # Calculate angular separation between Moon and Sun
    diff = (moon_long - sun_long) % 360
    karana_num = int(diff / 6)  # Each karana is 6 degrees (half of tithi)

    if karana_num == 0:
        karana_idx = 10  # Kimstughna: first half of Shukla Prathama
    elif karana_num >= 57:
        karana_idx = 7 + (karana_num - 57)  # Shakuni, Chatushpada, Naga
    else:
        karana_idx = (karana_num - 1) % 7  # Bava to Vishti, repeating 8 times

    return {
        "number": karana_num + 1,
        "name": KARANAS[karana_idx],
        "tamil": KARANAS_SCRIPT[karana_idx],
    }


class NoSunriseError(ValueError):
    """The Sun does not rise or set at the location on that date (polar day or night)."""


def get_sunrise_sunset(day, latitude, longitude, timezone):
    """
    Sunrise of ``day`` at the location, and the sunset that follows it.

    The Tamil day begins at sunrise, so every panchang element depends on this. Uses
    PySwisseph's rise_trans (upper limb, with atmospheric refraction, at sea level).

    Args:
        day (date): Gregorian date at the location
        latitude (float): Latitude in decimal degrees (-90 to +90)
        longitude (float): Longitude in decimal degrees (-180 to +180)
        timezone (float): UTC offset in hours

    Returns:
        tuple: (sunrise_jd, sunset_jd) as Julian Days (UT)

    Raises:
        NoSunriseError: if the Sun does not rise or set there around that date
    """
    geopos = (longitude, latitude, 0)
    # Searching from local midnight finds that date's own sunrise at any longitude.
    midnight_jd = julian_day(day.year, day.month, day.day) - timezone / 24
    status, times = swe.rise_trans(midnight_jd, swe.SUN, 1, geopos, 0, 0)
    if status == 0 and times[0] < midnight_jd + 1:
        sunrise_jd = times[0]
        status, times = swe.rise_trans(sunrise_jd, swe.SUN, 2, geopos, 0, 0)
        if status == 0 and times[0] < sunrise_jd + 1:
            return sunrise_jd, times[0]
    raise NoSunriseError(
        f"The Sun does not rise and set at this location on {day}, so there is no panchang day"
    )


def jd_to_datetime(jd, timezone, include_date=False):
    """
    Convert Julian Day Number to human-readable time string with timezone adjustment.

    Converts astronomical Julian Day to local time format (HH:MM:SS) accounting
    for the observer's timezone. Properly handles day transitions when timezone
    adjustment causes the time to cross midnight.

    Args:
        jd (float): Julian Day Number to convert
        timezone (float): Timezone offset from UTC in hours (e.g., 5.5 for IST)
        include_date (bool, optional): If True, also returns the date. Defaults to False.

    Returns:
        str or tuple:
            - If include_date is False: Time string in "HH:MM:SS" format
            - If include_date is True: Tuple of (time_str, date_str) where
              date_str is in "YYYY-MM-DD" format

    Example:
        >>> jd_to_datetime(2460643.25, 5.5)
        '11:30:00'
        >>> jd_to_datetime(2460643.25, 5.5, include_date=True)
        ('11:30:00', '2025-11-28')
    """
    local = jd_to_local_datetime(jd, timezone)
    time_str = local.strftime("%H:%M:%S")

    if include_date:
        return time_str, local.strftime("%Y-%m-%d")

    return time_str


def get_rahu_kalam(sunrise_jd, sunset_jd, weekday, timezone):
    """
    Calculate Rahu Kalam (Rahu Kaal) - an inauspicious period ruled by Rahu.

    Rahu Kalam is considered highly inauspicious in Hindu astrology. No new
    ventures, important activities, or auspicious events should be started during
    this period. It lasts approximately 90 minutes each day.

    Calculation method:
    1. Divide daylight (sunrise to sunset) into 8 equal parts
    2. Select the specific part based on weekday (each day has different position)

    Weekday positions (1-based, from sunrise):
    - Sunday: 8th part (last part before sunset)
    - Monday: 2nd part (early morning)
    - Tuesday: 7th part (late afternoon)
    - Wednesday: 5th part (mid-afternoon)
    - Thursday: 6th part (late afternoon)
    - Friday: 4th part (late morning)
    - Saturday: 3rd part (morning)

    Args:
        sunrise_jd (float): Julian Day of sunrise
        sunset_jd (float): Julian Day of sunset
        weekday (int): Weekday number (0=Sunday, 1=Monday, ..., 6=Saturday)
        timezone (float): Timezone offset from UTC in hours

    Returns:
        dict: Rahu Kalam timing with 'start' and 'end' times in HH:MM:SS format

    Example:
        >>> get_rahu_kalam(2460643.25, 2460643.75, 0, 5.5)
        {'start': '16:30:00', 'end': '18:00:00'}
    """
    day_duration = (sunset_jd - sunrise_jd) * 24  # daylight hours
    part_duration = day_duration / 8  # each part duration in hours

    # Rahu Kalam position based on weekday (0=Sunday, 1=Monday, etc.)
    # Position values represent which 1/8th part of the day (1-8)
    rahu_positions = [8, 2, 7, 5, 6, 4, 3]  # Sun, Mon, Tue, Wed, Thu, Fri, Sat
    position = rahu_positions[weekday]

    # Calculate start and end times based on position
    start_jd = sunrise_jd + ((position - 1) * part_duration / 24)
    end_jd = sunrise_jd + (position * part_duration / 24)

    # Check if end time is on next day (crosses midnight)
    end_time = jd_to_datetime(end_jd, timezone)
    is_next_day = end_jd >= (sunrise_jd + 1.0)

    return {
        "start": jd_to_datetime(start_jd, timezone),
        "end": end_time + (" (next day)" if is_next_day else ""),
    }


def get_yamagandam(sunrise_jd, sunset_jd, weekday, timezone):
    """
    Calculate Yamagandam (Yama Ghantam) - an inauspicious period ruled by Yama.

    Yamagandam is another inauspicious time period in Hindu astrology, associated
    with Lord Yama (the god of death). Like Rahu Kalam, it's avoided for starting
    new ventures, important work, or auspicious activities.

    Calculation method:
    1. Divide daylight (sunrise to sunset) into 8 equal parts
    2. Select the specific part based on weekday (different position than Rahu Kalam)

    Weekday positions (1-based, from sunrise):
    - Sunday: 5th part (afternoon)
    - Monday: 4th part (late morning)
    - Tuesday: 3rd part (morning)
    - Wednesday: 2nd part (early morning)
    - Thursday: 1st part (right after sunrise)
    - Friday: 7th part (late afternoon)
    - Saturday: 6th part (late afternoon)

    Args:
        sunrise_jd (float): Julian Day of sunrise
        sunset_jd (float): Julian Day of sunset
        weekday (int): Weekday number (0=Sunday, 1=Monday, ..., 6=Saturday)
        timezone (float): Timezone offset from UTC in hours

    Returns:
        dict: Yamagandam timing with 'start' and 'end' times in HH:MM:SS format

    Example:
        >>> get_yamagandam(2460643.25, 2460643.75, 0, 5.5)
        {'start': '12:00:00', 'end': '13:30:00'}
    """
    day_duration = (sunset_jd - sunrise_jd) * 24  # daylight hours
    part_duration = day_duration / 8  # each part duration in hours

    # Yamagandam position based on weekday (0=Sunday, 1=Monday, etc.)
    # Position values represent which 1/8th part of the day (1-8)
    yama_positions = [5, 4, 3, 2, 1, 7, 6]  # Sun, Mon, Tue, Wed, Thu, Fri, Sat
    position = yama_positions[weekday]

    # Calculate start and end times based on position
    start_jd = sunrise_jd + ((position - 1) * part_duration / 24)
    end_jd = sunrise_jd + (position * part_duration / 24)

    # Check if end time is on next day (crosses midnight)
    end_time = jd_to_datetime(end_jd, timezone)
    is_next_day = end_jd >= (sunrise_jd + 1.0)

    return {
        "start": jd_to_datetime(start_jd, timezone),
        "end": end_time + (" (next day)" if is_next_day else ""),
    }


def get_gulikai_kalam(sunrise_jd, sunset_jd, weekday, timezone):
    """
    Calculate Gulikai Kalam (Gulika Kaal) - an inauspicious period ruled by Saturn's son.

    Gulikai (also spelled Gulika or Mandi) is considered the son of Saturn and
    represents inauspicious timing in Hindu astrology. This period is avoided for
    starting new ventures, important meetings, and auspicious ceremonies.

    Calculation method:
    1. Divide daylight (sunrise to sunset) into 8 equal parts
    2. Select the specific part based on weekday (yet another pattern)

    Weekday positions (1-based, from sunrise):
    - Sunday: 7th part (late afternoon)
    - Monday: 6th part (late afternoon)
    - Tuesday: 5th part (afternoon)
    - Wednesday: 4th part (late morning)
    - Thursday: 3rd part (morning)
    - Friday: 2nd part (early morning)
    - Saturday: 1st part (right after sunrise)

    Args:
        sunrise_jd (float): Julian Day of sunrise
        sunset_jd (float): Julian Day of sunset
        weekday (int): Weekday number (0=Sunday, 1=Monday, ..., 6=Saturday)
        timezone (float): Timezone offset from UTC in hours

    Returns:
        dict: Gulikai Kalam timing with 'start' and 'end' times in HH:MM:SS format

    Example:
        >>> get_gulikai_kalam(2460643.25, 2460643.75, 0, 5.5)
        {'start': '15:00:00', 'end': '16:30:00'}
    """
    day_duration = (sunset_jd - sunrise_jd) * 24  # daylight hours
    part_duration = day_duration / 8  # each part duration in hours

    # Gulikai position based on weekday (0=Sunday, 1=Monday, etc.)
    # Position values represent which 1/8th part of the day (1-8)
    gulikai_positions = [7, 6, 5, 4, 3, 2, 1]  # Sun, Mon, Tue, Wed, Thu, Fri, Sat
    position = gulikai_positions[weekday]

    # Calculate start and end times based on position
    start_jd = sunrise_jd + ((position - 1) * part_duration / 24)
    end_jd = sunrise_jd + (position * part_duration / 24)

    # Check if end time is on next day (crosses midnight)
    end_time = jd_to_datetime(end_jd, timezone)
    is_next_day = end_jd >= (sunrise_jd + 1.0)

    return {
        "start": jd_to_datetime(start_jd, timezone),
        "end": end_time + (" (next day)" if is_next_day else ""),
    }


# Dhurmuhurtham muhurtas by weekday (Sunday=0): "day" counts 1/15ths of sunrise to sunset,
# "night" counts 1/15ths of sunset to the next sunrise.
DHURMUHURTHAM_POSITIONS = [
    [("day", 14)],
    [("day", 9), ("day", 12)],
    [("day", 4), ("night", 7)],
    [("day", 8)],
    [("day", 6), ("day", 12)],
    [("day", 4), ("day", 9)],
    [("day", 1), ("day", 2)],
]


def get_dhurmuhurtham(sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone):
    """
    Calculate Dhurmuhurtham, the inauspicious muhurtas of the day.

    Day and night are each divided into 15 muhurtas of about 48 minutes, and the weekday
    decides which are inauspicious (see DHURMUHURTHAM_POSITIONS). Most weekdays have two.

    Returns:
        dict: the first period's start, end, muhurta_number and duration_minutes, plus
            "periods", the list of every period of the day in the same shape.
    """
    periods = []
    for part, position in DHURMUHURTHAM_POSITIONS[weekday]:
        part_start, part_end = (
            (sunrise_jd, sunset_jd) if part == "day" else (sunset_jd, next_sunrise_jd)
        )
        muhurta = (part_end - part_start) / 15
        start_jd = part_start + (position - 1) * muhurta
        periods.append(
            {
                "start": jd_to_datetime(start_jd, timezone),
                "end": jd_to_datetime(start_jd + muhurta, timezone),
                "muhurta_number": position,
                "part": part,
                "duration_minutes": round(muhurta * 1440, 0),
            }
        )

    return {**periods[0], "periods": periods}


def get_sidereal_longitude(tropical_long):
    """
    Convert tropical longitude to sidereal longitude using Lahiri Ayanamsa.
    Tamil calendar uses sidereal (Nirayana) zodiac, not tropical.
    PySwisseph constant: swe.SIDM_LAHIRI
    """
    # Get Lahiri Ayanamsa for current date
    # We'll use a reference JD - this will be updated with actual JD in the calling function
    ayanamsa = swe.get_ayanamsa_ut(swe.julday(2025, 11, 28, 0))  # Placeholder
    sidereal_long = (tropical_long - ayanamsa) % 360
    return sidereal_long


def _solar_month_at_sunset(day, latitude, longitude, timezone):
    """
    Sun's position at sunset of ``day`` (a date at the location).

    Returns:
        tuple: (month_index, degrees) - 0-based Tamil month (0 = Chithirai, Sun in Mesha)
            and how many degrees the Sun has travelled into that rasi.
    """
    # Searching from local noon finds that date's own sunset at any longitude.
    noon_jd = julian_day(day.year, day.month, day.day, 12) - timezone / 24
    status, times = swe.rise_trans(noon_jd, swe.SUN, 2, (longitude, latitude, 0), 0, 0)
    # No sunset (polar day/night): use 18:00 local time.
    sunset_jd = times[0] if status == 0 else noon_jd + 0.25
    sun_long, _, _ = get_sun_moon_positions(sunset_jd)
    return int(sun_long / 30), sun_long % 30


def get_tamil_date(day, latitude, longitude, timezone):
    """
    Get the Tamil calendar date (solar month and day of the month) for a Gregorian date.

    Tamil months are solar: each begins when the Sun enters a new sidereal rasi (sankranti),
    from Chithirai (Mesha) to Panguni (Meena). By the Tamil Nadu rule, day 1 is the day of
    the sankranti if it happens before sunset, otherwise the next day. So a day's month is
    the rasi the Sun occupies at its sunset, not at its sunrise.

    Args:
        day (date): Gregorian date at the location
        latitude (float): Latitude in decimal degrees
        longitude (float): Longitude in decimal degrees
        timezone (float): UTC offset in hours

    Returns:
        tuple: (month_name, day_of_month) e.g. ("Margazhi", 8) for 2026-12-23 in Chennai
    """
    month, degrees = _solar_month_at_sunset(day, latitude, longitude, timezone)

    # The Sun moves at most 1.02 degrees a day, so at least this many earlier days are in
    # the same month. Step back over the remaining few to reach day 1.
    elapsed = int(degrees / 1.02)
    while (
        _solar_month_at_sunset(day - timedelta(days=elapsed + 1), latitude, longitude, timezone)[0]
        == month
    ):
        elapsed += 1

    return TAMIL_MONTHS[month], elapsed + 1


def get_gowri_panchangam(sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone):
    """
    Calculate Gowri Panchangam - divides day and night into 8 equal parts
    Returns both day and night Gowri periods with their timings
    """
    # Calculate day duration (sunrise to sunset)
    day_duration_hours = (sunset_jd - sunrise_jd) * 24
    day_part_duration = day_duration_hours / 8  # Each part in hours

    # Calculate night duration (sunset to next sunrise)
    night_duration_hours = (next_sunrise_jd - sunset_jd) * 24
    night_part_duration = night_duration_hours / 8

    # Get the sequence for this weekday
    day_sequence = GOWRI_DAY_SEQUENCE[weekday]
    night_sequence = GOWRI_NIGHT_SEQUENCE[weekday]

    # Calculate day Gowri timings
    day_gowri = []
    for i, name in enumerate(day_sequence):
        start_jd = sunrise_jd + (i * day_part_duration / 24)
        end_jd = sunrise_jd + ((i + 1) * day_part_duration / 24)

        day_gowri.append(
            {
                "name": name,
                "type": "auspicious" if name in AUSPICIOUS_GOWRI else "inauspicious",
                "start": jd_to_datetime(start_jd, timezone),
                "end": jd_to_datetime(end_jd, timezone),
            }
        )

    # Calculate night Gowri timings
    night_gowri = []
    for i, name in enumerate(night_sequence):
        start_jd = sunset_jd + (i * night_part_duration / 24)
        end_jd = sunset_jd + ((i + 1) * night_part_duration / 24)

        # Check if times are on next day
        start_time = jd_to_datetime(start_jd, timezone)
        end_time = jd_to_datetime(end_jd, timezone)
        start_is_next_day = start_jd >= (sunrise_jd + 1.0)
        end_is_next_day = end_jd >= (sunrise_jd + 1.0)

        night_gowri.append(
            {
                "name": name,
                "type": "auspicious" if name in AUSPICIOUS_GOWRI else "inauspicious",
                "start": start_time + (" (next day)" if start_is_next_day else ""),
                "end": end_time + (" (next day)" if end_is_next_day else ""),
            }
        )

    return {"day": day_gowri, "night": night_gowri}


def _period_minutes(period, day_start):
    """
    (start, end) of a period in minutes on a clock that keeps counting past midnight.

    ``day_start`` is the sunrise the Tamil day began at ("HH:MM:SS"): earlier clock times
    belong to the following morning.
    """
    sunrise = _slot_time_to_seconds(day_start)
    start = _slot_time_to_seconds(period["start"])
    if start < sunrise:
        start += 86400
    end = _slot_time_to_seconds(period["end"])
    while end < start:
        end += 86400
    return start / 60, end / 60


def times_overlap(start1, end1, start2, end2):
    """
    Check if two time periods, in minutes on the same clock, overlap.

    Periods that only touch (one ends as the other starts, to the second) do not overlap.
    """
    tolerance = 1 / 60
    return start1 + tolerance < end2 and start2 + tolerance < end1


def filter_auspicious_times(auspicious_periods, inauspicious_timings, day_start):
    """
    Filter out auspicious times that overlap with any inauspicious period.

    Args:
        auspicious_periods: List of auspicious time periods with 'start' and 'end' keys
        inauspicious_timings: Dict containing rahu_kalam, yamagandam, gulikai_kalam, dhurmuhurtham
        day_start: Sunrise the Tamil day began at ("HH:MM:SS")

    Returns:
        Filtered list of auspicious periods that don't overlap with inauspicious times
    """
    inauspicious_periods = [
        _period_minutes(period, day_start)
        for key in ("rahu_kalam", "yamagandam", "gulikai_kalam", "dhurmuhurtham")
        if key in inauspicious_timings
        for period in inauspicious_timings[key].get("periods", [inauspicious_timings[key]])
    ]
    return [
        period
        for period in auspicious_periods
        if not any(
            times_overlap(*_period_minutes(period, day_start), *bad) for bad in inauspicious_periods
        )
    ]


def get_nalla_neram(gowri_panchangam, inauspicious_timings=None):
    """
    Extract Nalla Neram (auspicious times) from Gowri Panchangam
    Returns only the auspicious periods (Amridha, Uthi, Labam, Sugam, Dhanam)
    that do NOT overlap with inauspicious times.

    Args:
        gowri_panchangam: Gowri Panchangam data with day and night periods
        inauspicious_timings: Optional dict with rahu_kalam, yamagandam, gulikai_kalam, dhurmuhurtham

    Returns:
        Dict with filtered day and night auspicious periods
    """
    day_nalla_neram = [
        period for period in gowri_panchangam["day"] if period["type"] == "auspicious"
    ]

    night_nalla_neram = [
        period for period in gowri_panchangam["night"] if period["type"] == "auspicious"
    ]

    # Filter out times that overlap with inauspicious periods
    if inauspicious_timings:
        day_start = gowri_panchangam["day"][0]["start"]
        day_nalla_neram = filter_auspicious_times(day_nalla_neram, inauspicious_timings, day_start)
        night_nalla_neram = filter_auspicious_times(
            night_nalla_neram, inauspicious_timings, day_start
        )

    return {"day": day_nalla_neram, "night": night_nalla_neram}


def get_hora(sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone, inauspicious_timings=None):
    """
    Calculate Hora (planetary hours) for the day.
    Day is divided into 12 horas from sunrise to sunset.
    Night is divided into 12 horas from sunset to next sunrise.
    Each day starts with the ruling planet in Chaldean order.

    Chaldean order: Sun, Venus, Mercury, Moon, Saturn, Jupiter, Mars (repeating)

    Args:
        sunrise_jd: Julian Day of sunrise
        sunset_jd: Julian Day of sunset
        next_sunrise_jd: Julian Day of next sunrise
        weekday: Weekday (0=Sunday)
        timezone: Timezone offset
        inauspicious_timings: Optional dict to filter out overlapping times
    """
    # Calculate day duration and hora duration
    day_duration_hours = (sunset_jd - sunrise_jd) * 24
    day_hora_duration = day_duration_hours / 12  # Each hora in hours

    # Calculate night duration and hora duration
    night_duration_hours = (next_sunrise_jd - sunset_jd) * 24
    night_hora_duration = night_duration_hours / 12

    # Get starting planet index for this weekday
    start_planet_idx = HORA_DAY_RULERS[weekday]

    # Calculate day horas (12 horas from sunrise to sunset)
    day_horas = []
    for i in range(12):
        planet_idx = (start_planet_idx + i) % 7
        start_jd = sunrise_jd + (i * day_hora_duration / 24)
        end_jd = sunrise_jd + ((i + 1) * day_hora_duration / 24)

        day_horas.append(
            {
                "hora_number": i + 1,
                "planet": PLANETS_HORA[planet_idx],
                "start": jd_to_datetime(start_jd, timezone),
                "end": jd_to_datetime(end_jd, timezone),
            }
        )

    # Calculate night horas (12 horas from sunset to next sunrise)
    # Continue the sequence from where day ended
    night_horas = []
    for i in range(12):
        planet_idx = (start_planet_idx + 12 + i) % 7
        start_jd = sunset_jd + (i * night_hora_duration / 24)
        end_jd = sunset_jd + ((i + 1) * night_hora_duration / 24)

        # Check if times are on next day
        start_time = jd_to_datetime(start_jd, timezone)
        end_time = jd_to_datetime(end_jd, timezone)
        start_is_next_day = start_jd >= (sunrise_jd + 1.0)
        end_is_next_day = end_jd >= (sunrise_jd + 1.0)

        night_horas.append(
            {
                "hora_number": i + 13,  # Continue numbering from 13-24
                "planet": PLANETS_HORA[planet_idx],
                "start": start_time + (" (next day)" if start_is_next_day else ""),
                "end": end_time + (" (next day)" if end_is_next_day else ""),
            }
        )

    # Filter out horas that overlap with inauspicious times
    if inauspicious_timings:
        day_start = jd_to_datetime(sunrise_jd, timezone)
        day_horas = filter_auspicious_times(day_horas, inauspicious_timings, day_start)
        night_horas = filter_auspicious_times(night_horas, inauspicious_timings, day_start)

    return {"day": day_horas, "night": night_horas}


def get_nokku_naal(nakshatra_name):
    """
    Determine the Nokku Naal classification for the given nakshatra.

    Classifications:
    - Mel Nokku Naal (Upward looking): Good for construction, worship, upward activities
    - Keezh Nokku Naal (Downward looking): Good for digging, mining, laying foundations
    - Sama Nokku Naal (Forward/Side looking): Good for travel, vehicles, horizontal activities

    Returns the classification and its meaning/usage.
    """
    if nakshatra_name in MEL_NOKKU_NAKSHATRAS:
        return {
            "classification": "Mel Nokku Naal",
            "tamil": "மேல் நோக்கு நாள்",
            "direction": "Upward Looking",
            "suitable_for": "Construction, building upper floors, worship, coronation, planting trees, horticulture, religious ceremonies",
        }
    elif nakshatra_name in KEEZH_NOKKU_NAKSHATRAS:
        return {
            "classification": "Keezh Nokku Naal",
            "tamil": "கீழ் நோக்கு நாள்",
            "direction": "Downward Looking",
            "suitable_for": "Digging wells, laying foundations, mining, underground work, sowing seeds (especially root vegetables)",
        }
    elif nakshatra_name in SAMA_NOKKU_NAKSHATRAS:
        return {
            "classification": "Sama Nokku Naal",
            "tamil": "சம நோக்கு நாள்",
            "direction": "Forward/Side Looking",
            "suitable_for": "Travel, starting journeys, buying vehicles, landscaping, gardening, horizontal activities",
        }
    else:
        return {
            "classification": "Unknown",
            "tamil": "தெரியாத",
            "direction": "Not Classified",
            "suitable_for": "Classification not available for this nakshatra",
        }


def get_ayana(sun_sidereal_longitude):
    """
    Determine Ayana (solar movement) based on sun's sidereal position.

    Uttarayana: Sun moving northward (Makara to Mithuna)
    Dakshinayana: Sun moving southward (Kataka to Dhanus)

    Args:
        sun_sidereal_longitude: Sun's sidereal longitude in degrees

    Returns:
        Dictionary with ayana name and description
    """
    # Uttarayana starts when sun enters Makara (Capricorn) = 270-360 and 0-90 degrees
    # Dakshinayana starts when sun enters Kataka (Cancer) = 90-270 degrees

    if (sun_sidereal_longitude >= 270) or (sun_sidereal_longitude < 90):
        return {
            "name": "Uttarayana",
            "description": "Sun's northward journey (Winter Solstice to Summer Solstice)",
            "significance": "Auspicious period for spiritual practices and positive endeavors",
        }
    else:
        return {
            "name": "Dakshinayana",
            "description": "Sun's southward journey (Summer Solstice to Winter Solstice)",
            "significance": "Period associated with introspection and ancestral worship",
        }


def get_location_name(latitude, longitude):
    """
    Get approximate location name from coordinates.
    For now, returns formatted coordinates. Can be enhanced with reverse geocoding.

    Args:
        latitude: Latitude in degrees
        longitude: Longitude in degrees

    Returns:
        Formatted location string
    """
    lat_dir = "N" if latitude >= 0 else "S"
    lon_dir = "E" if longitude >= 0 else "W"
    return f"{abs(latitude):.4f}°{lat_dir}, {abs(longitude):.4f}°{lon_dir}"


def get_amirthathi_yoga(weekday, nakshatra_number):
    """
    Anandadi yoga: one of 28 yogas from the weekday and the Moon's nakshatra.

    Counted over 28 nakshatras (Abhijit sits between Uthiradam and Thiruvonam). Ananda, the
    first, falls on Aswini on Sunday and moves on 4 nakshatras with each weekday.

    Args:
        weekday: Weekday (0=Sunday, 1=Monday, ..., 6=Saturday)
        nakshatra_number: Nakshatra number (1-27)

    Returns:
        Dictionary with yoga number, name and type (Auspicious, Inauspicious or Neutral)
    """
    position = nakshatra_number - 1 if nakshatra_number <= 21 else nakshatra_number
    yoga_index = (position - 4 * weekday) % 28
    yoga_name = AMIRTHATHI_YOGAS[yoga_index]

    if yoga_name in AMIRTHATHI_INAUSPICIOUS:
        yoga_type = "Inauspicious"
    elif yoga_name in AMIRTHATHI_NEUTRAL:
        yoga_type = "Neutral"
    else:
        yoga_type = "Auspicious"

    return {"number": yoga_index + 1, "name": yoga_name, "type": yoga_type}


def get_special_yoga(weekday, nakshatra_number):
    """
    Calculate special yoga (Amrita, Siddha, Marana, Prabalarishta) from weekday and nakshatra.
    This is what Tamil calendars call Amirthathi yogam. It is separate from the 27 naama yogas.

    Args:
        weekday: Weekday (0=Sunday, 1=Monday, ..., 6=Saturday)
        nakshatra_number: Nakshatra number (1-27)

    Returns:
        Dictionary with yoga name, type, and Tamil name
    """
    # Convert nakshatra number to index (0-26)
    nak_index = nakshatra_number - 1

    # Get the yoga type from the mapping
    yoga_type = SPECIAL_YOGAS[weekday].get(nak_index, "Unknown")

    # Tamil names for special yogas
    tamil_names = {
        "Amrita": "அமிர்தம்",
        "Siddha": "சித்தம்",
        "Marana": "மரணம்",
        "Prabalarishta": "பிரபலாரிஷ்டம்",
    }

    # Yoga characteristics
    characteristics = {
        "Amrita": {
            "type": "Highly Auspicious",
            "description": "Nectar-like yoga, excellent for all auspicious activities, marriages, housewarming, starting new ventures",
            "color": "green",
        },
        "Siddha": {
            "type": "Auspicious",
            "description": "Success-oriented yoga, good for important work, business deals, spiritual practices",
            "color": "blue",
        },
        "Marana": {
            "type": "Inauspicious",
            "description": "Death-like yoga, avoid starting new ventures, marriages, important decisions",
            "color": "red",
        },
        "Prabalarishta": {
            "type": "Highly Inauspicious",
            "description": "Strongly harmful yoga, considered worse than Marana; avoid all auspicious activities",
            "color": "red",
        },
    }

    return {
        "name": yoga_type,
        "tamil": tamil_names.get(yoga_type, "தெரியாத"),
        "type": characteristics.get(yoga_type, {}).get("type", "Unknown"),
        "description": characteristics.get(yoga_type, {}).get(
            "description", "No description available"
        ),
        "color": characteristics.get(yoga_type, {}).get("color", "gray"),
    }


def get_chandrashtamam(moon_rasi_index, moon_nakshatra_index, moon_nakshatra_name):
    """
    Find whose Chandrashtamam it is: the birth rasi and birth nakshatra affected by the
    current Moon position. It is considered inauspicious for starting new activities.

    A person is in Chandrashtamam while the Moon transits the 8th rasi counted from their
    birth rasi, and it peaks in the 17th nakshatra counted from their birth nakshatra
    (both counts inclusive). Here the Moon is known and the birth position is wanted, so
    the count runs backwards:
    - Affected birth rasi: (current_rasi - 7) % 12
    - Affected birth nakshatra: (current_nakshatra - 16) % 27

    Example: Moon in Vrischika / Anusham -> Mesha rasi / Aswini nakshatra.

    Args:
        moon_rasi_index: Current Moon's rasi index (0-11)
        moon_nakshatra_index: Current Moon's nakshatra index (0-26)
        moon_nakshatra_name: Current Moon's nakshatra name

    Returns:
        Dictionary with Chandrashtamam rasi and nakshatra information
    """
    rasi_names = [
        "Mesha",
        "Vrishabha",
        "Mithuna",
        "Kataka",
        "Simha",
        "Kanya",
        "Tula",
        "Vrischika",
        "Dhanus",
        "Makara",
        "Kumbha",
        "Meena",
    ]

    # Birth rasi from which the Moon's rasi is the 8th
    chandrashtamam_rasi_index = (moon_rasi_index - 7) % 12

    # Birth nakshatra from which the Moon's nakshatra is the 17th
    chandrashtamam_nakshatra_index = (moon_nakshatra_index - 16) % 27

    return {
        "current_moon": {
            "rasi": {
                "name": rasi_names[moon_rasi_index],
                "tamil": RASIS_SCRIPT[moon_rasi_index],
                "number": moon_rasi_index + 1,
            },
            "nakshatra": {
                "name": moon_nakshatra_name,
                "tamil": NAKSHATRAS_SCRIPT[moon_nakshatra_index],
                "number": moon_nakshatra_index + 1,
            },
        },
        "chandrashtamam": {
            "rasi": {
                "name": rasi_names[chandrashtamam_rasi_index],
                "tamil": RASIS_SCRIPT[chandrashtamam_rasi_index],
                "number": chandrashtamam_rasi_index + 1,
            },
            "nakshatra": {
                "name": NAKSHATRAS_TAMIL[chandrashtamam_nakshatra_index],
                "tamil": NAKSHATRAS_SCRIPT[chandrashtamam_nakshatra_index],
                "number": chandrashtamam_nakshatra_index + 1,
            },
        },
        "description": f"People born with Moon in {rasi_names[chandrashtamam_rasi_index]} rasi are experiencing Chandrashtamam, and it is considered strongest for {NAKSHATRAS_TAMIL[chandrashtamam_nakshatra_index]} nakshatra. This is an inauspicious period lasting approximately 2.25 days.",
        "advice": f"If your birth Moon (Janma Rasi) is {rasi_names[chandrashtamam_rasi_index]} or birth nakshatra is {NAKSHATRAS_TAMIL[chandrashtamam_nakshatra_index]}, avoid important activities, new ventures, travel, and major decisions during this period.",
    }


# --- Time-aware ("current") panchang -------------------------------------------------
#
# The classic panchang above is evaluated at sunrise, which is the traditional value
# "for the day". Tithi, nakshatra, yoga, karana and the Moon's rasi keep changing during
# the day, so the helpers below find the value prevailing at an arbitrary moment along
# with the exact moment it started, when it ends and what comes next.

RASI_NAMES = [
    "Mesha",
    "Vrishabha",
    "Mithuna",
    "Kataka",
    "Simha",
    "Kanya",
    "Tula",
    "Vrischika",
    "Dhanus",
    "Makara",
    "Kumbha",
    "Meena",
]

# Coarse scan step used to bracket a transition before bisecting it. Every element we
# track lasts well over 3 hours (the shortest, a karana, is never under ~5 hours), so a
# 1-hour step can never skip over a whole element.
_TRANSITION_SCAN_STEP = 1.0 / 24.0
# Bisection stops once the bracket is under one second.
_TRANSITION_PRECISION = 1.0 / 86400.0
# Safety cap on how far to scan for a transition (the Moon's rasi lasts ~2.5 days).
_TRANSITION_MAX_SCAN = 4.0


def _element_tithi(jd):
    sun_long, moon_long, _ = get_sun_moon_positions(jd)
    return get_tithi(sun_long, moon_long)


def _element_nakshatra(jd):
    _, moon_long, _ = get_sun_moon_positions(jd)
    return get_nakshatra(moon_long)


def _element_yoga(jd):
    sun_long, moon_long, _ = get_sun_moon_positions(jd)
    return get_yoga(sun_long, moon_long)


def _element_karana(jd):
    sun_long, moon_long, _ = get_sun_moon_positions(jd)
    return get_karana(sun_long, moon_long)


def _element_moon_rasi(jd):
    _, moon_long, _ = get_sun_moon_positions(jd)
    index = int(moon_long / 30)
    return {"number": index + 1, "name": RASI_NAMES[index], "tamil": RASIS_SCRIPT[index]}


TIME_AWARE_ELEMENTS = {
    "tithi": _element_tithi,
    "nakshatra": _element_nakshatra,
    "naama_yoga": _element_yoga,
    "karana": _element_karana,
    "moon_sign": _element_moon_rasi,
}


def jd_to_local_datetime(jd, timezone):
    """Convert a Julian Day (UT) to a timezone-aware local datetime, rounded to the second."""
    year, month, day, hour = swe.revjul(jd)[:4]
    utc = datetime(year, month, day, tzinfo=UTC) + timedelta(hours=hour)
    utc = (utc + timedelta(microseconds=500_000)).replace(microsecond=0)
    return utc.astimezone(dt_timezone(timedelta(hours=timezone)))


def local_datetime_to_jd(local_dt):
    """Convert a timezone-aware datetime to a Julian Day (UT)."""
    utc = local_dt.astimezone(UTC)
    hour = utc.hour + utc.minute / 60.0 + (utc.second + utc.microsecond / 1e6) / 3600.0
    return swe.julday(utc.year, utc.month, utc.day, hour)


def _find_transition(element_fn, jd, number, direction):
    """
    Find the JD at which ``element_fn`` stops returning ``number``, scanning from
    ``jd`` forwards (direction=1) or backwards (direction=-1), then bisecting.
    Returns the boundary JD (first moment of the next element, or first moment of
    the current element when scanning backwards).
    """
    inside = jd
    step = _TRANSITION_SCAN_STEP * direction
    outside = jd + step
    while element_fn(outside)["number"] == number:
        inside = outside
        outside += step
        if abs(outside - jd) > _TRANSITION_MAX_SCAN:
            return outside
    while abs(outside - inside) > _TRANSITION_PRECISION:
        mid = (inside + outside) / 2
        if element_fn(mid)["number"] == number:
            inside = mid
        else:
            outside = mid
    # Return the boundary on the side that belongs to the later element.
    return outside if direction > 0 else inside


def _format_moment(jd, timezone, reference_date):
    """Return (display_string, iso_string) for a JD, matching the *_list display style."""
    local = jd_to_local_datetime(jd, timezone)
    time_str = local.strftime("%H:%M:%S")
    date_str = local.strftime("%Y-%m-%d")
    display = time_str if date_str == reference_date else f"{time_str} ({date_str})"
    return display, local.isoformat()


def get_element_at(element_fn, jd, timezone, reference_date):
    """
    Value of one panchang element at ``jd`` with its start, end and the element that
    follows it.
    """
    value = element_fn(jd)
    start_jd = _find_transition(element_fn, jd, value["number"], -1)
    end_jd = _find_transition(element_fn, jd, value["number"], 1)
    following = element_fn(end_jd)

    start, start_iso = _format_moment(start_jd, timezone, reference_date)
    end, end_iso = _format_moment(end_jd, timezone, reference_date)

    following_info = {k: v for k, v in following.items() if k != "remaining"}
    following_info["start"] = end
    following_info["start_iso"] = end_iso

    return {
        **value,
        "start": start,
        "end": end,
        "start_iso": start_iso,
        "end_iso": end_iso,
        "next": following_info,
    }


def get_element_transitions(element_fn, start_jd, end_jd, timezone, reference_date):
    """
    Every value an element takes between ``start_jd`` and ``end_jd`` (e.g. sunrise to
    next sunrise), each with start and end times. The first entry starts at
    ``start_jd`` and the last ends at ``end_jd``, like the existing *_list fields.
    """
    entries = []
    cursor = start_jd
    while cursor < end_jd:
        value = element_fn(cursor)
        boundary = _find_transition(element_fn, cursor, value["number"], 1)
        segment_end = min(boundary, end_jd)
        start, _ = _format_moment(cursor, timezone, reference_date)
        end, _ = _format_moment(segment_end, timezone, reference_date)
        entry = {k: v for k, v in value.items() if k != "remaining"}
        entry.update({"start": start, "end": end})
        entries.append(entry)
        cursor = boundary
    return entries


def _slot_at(slots, moment, reference_day_start):
    """
    Find the slot (gowri / hora / inauspicious period) containing ``moment``.

    ``slots`` is a chronological list whose times are "HH:MM:SS" strings (any
    "(next day)" suffix is ignored) starting on the day of ``reference_day_start``
    (local midnight of the Tamil day). Times are unrolled forward so each one is at or
    after the previous one, which places post-midnight night slots on the next day.
    """
    seconds_now = (moment - reference_day_start).total_seconds()
    previous = 0
    for slot in slots:
        start = _slot_time_to_seconds(slot["start"])
        while start < previous:
            start += 86400
        end = _slot_time_to_seconds(slot["end"])
        while end < start:
            end += 86400
        if start <= seconds_now < end:
            return slot
        previous = end
    return None


def _slot_time_to_seconds(time_str):
    """'HH:MM:SS' (optionally followed by a suffix such as ' (next day)') to seconds."""
    hours, minutes, seconds = (int(p) for p in time_str.split(" ")[0].split(":"))
    return hours * 3600 + minutes * 60 + seconds


def resolve_as_of(request, sunrise_jd):
    """
    Decide which moment the "current" block describes.

    - ``time`` given in the request: that local time on the requested date.
    - otherwise, if the requested date is today at the location: right now.
    - otherwise: sunrise of the requested date (same moment as the classic fields).

    Returns (local_datetime, source) where source is "requested", "now" or "sunrise".
    """
    tz = dt_timezone(timedelta(hours=request.timezone))
    if request.time:
        parts = [int(p) for p in request.time.split(":")]
        hour, minute = parts[0], parts[1]
        second = parts[2] if len(parts) > 2 else 0
        day = datetime.strptime(request.date, "%Y-%m-%d")
        return (
            datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=tz),
            "requested",
        )
    now = datetime.now(tz).replace(microsecond=0)
    if now.strftime("%Y-%m-%d") == request.date:
        return now, "now"
    return jd_to_local_datetime(sunrise_jd, request.timezone), "sunrise"


def _tamil_day_tables(day, latitude, longitude, timezone):
    """
    Slot tables (Gowri, Hora, Rahu Kalam etc.) for the Tamil day starting at sunrise of
    ``day`` (a date), computed the same way as compute_panchang().
    """
    sunrise_jd, sunset_jd = get_sunrise_sunset(day, latitude, longitude, timezone)
    next_sunrise_jd, _ = get_sunrise_sunset(day + timedelta(days=1), latitude, longitude, timezone)
    weekday = (day.weekday() + 1) % 7  # Sunday=0
    gowri = get_gowri_panchangam(sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone)
    hora = get_hora(sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone)
    inauspicious = {
        "rahu_kalam": get_rahu_kalam(sunrise_jd, sunset_jd, weekday, timezone),
        "yamagandam": get_yamagandam(sunrise_jd, sunset_jd, weekday, timezone),
        "gulikai_kalam": get_gulikai_kalam(sunrise_jd, sunset_jd, weekday, timezone),
        "dhurmuhurtham": get_dhurmuhurtham(
            sunrise_jd, sunset_jd, next_sunrise_jd, weekday, timezone
        ),
    }
    return weekday, gowri, hora, inauspicious


def get_current_panchang(request, sunrise_jd):
    """
    Build the time-aware "current" block of the panchang response.

    The Tamil day runs from sunrise to the next sunrise, so a moment between midnight
    and sunrise belongs to the previous day's vara (weekday), Gowri and Hora tables.
    """
    as_of, source = resolve_as_of(request, sunrise_jd)
    jd = local_datetime_to_jd(as_of)
    tz, ref = request.timezone, request.date
    before_sunrise = jd < sunrise_jd

    current = {
        "as_of": as_of.strftime("%H:%M:%S"),
        "as_of_iso": as_of.isoformat(),
        "as_of_source": source,
        "before_sunrise": before_sunrise,
    }
    for key, element_fn in TIME_AWARE_ELEMENTS.items():
        current[key] = get_element_at(element_fn, jd, tz, ref)

    tamil_day = datetime.strptime(ref, "%Y-%m-%d").date()
    if before_sunrise:
        tamil_day -= timedelta(days=1)
    weekday, gowri, hora, inauspicious = _tamil_day_tables(
        tamil_day, request.latitude, request.longitude, tz
    )

    nakshatra = current["nakshatra"]
    current["naal"] = get_nokku_naal(nakshatra["name"])
    current["amirthathi_yoga"] = get_amirthathi_yoga(weekday, nakshatra["number"])
    current["special_yoga"] = get_special_yoga(weekday, nakshatra["number"])
    current["chandrashtamam"] = get_chandrashtamam(
        current["moon_sign"]["number"] - 1, nakshatra["number"] - 1, nakshatra["name"]
    )

    # Time-slot based elements: which slot of the Tamil day's tables contains the moment.
    # Slot times are relative to local midnight of the Tamil day ("(next day)" = +24h).
    midnight = datetime(tamil_day.year, tamil_day.month, tamil_day.day, tzinfo=as_of.tzinfo)
    current["gowri"] = _slot_at(gowri["day"] + gowri["night"], as_of, midnight)
    current["hora"] = _slot_at(hora["day"] + hora["night"], as_of, midnight)
    current["active_inauspicious"] = [
        name
        for name, period in inauspicious.items()
        if any(_slot_at([p], as_of, midnight) for p in period.get("periods", [period]))
    ]
    return current


# --- Festivals and vrathams -----------------------------------------------------------
#
# A vratham belongs to the day on which its tithi (or star) is in force at a particular
# moment: Pradosham is trayodasi at sunset, Shivaratri is krishna chaturdasi at midnight,
# and so on. When the tithi covers that moment on two days, the table says which one counts;
# when it covers neither, it is the day the short tithi begins in, except that for a midday
# rule it is the day the tithi is in force at sunrise.

_SYNODIC_DEGREES_PER_DAY = 12.190749


def _festival_anchors(day, latitude, longitude, timezone):
    """The moments (JD) of a Tamil day at which festival rules look at the sky."""
    sunrise, sunset = get_sunrise_sunset(day, latitude, longitude, timezone)
    next_sunrise, _ = get_sunrise_sunset(day + timedelta(days=1), latitude, longitude, timezone)
    daylight = sunset - sunrise
    return {
        "dawn": sunrise - 72 / 1440,  # about when the Deepavali oil bath begins
        "sunrise": sunrise,
        "midday": sunrise + daylight / 2,
        "afternoon": sunrise + daylight * 0.7,
        "sunset": sunset,
        "midnight": (sunset + next_sunrise) / 2,
    }


def _new_moon_near(jd):
    """JD of the new moon nearest to ``jd``."""
    for _ in range(8):
        sun_long, moon_long, _ = get_sun_moon_positions(jd)
        ahead = (moon_long - sun_long + 180) % 360 - 180  # degrees past the new moon
        jd -= ahead / _SYNODIC_DEGREES_PER_DAY
        if abs(ahead) < 1e-4:
            break
    return jd


def get_lunar_month(jd):
    """
    Lunar month (amanta, new moon to new moon) at ``jd``.

    Returns:
        tuple: (index, is_adhika) - 0 = Chaitra ... 11 = Phalguna. A month in which the Sun
            enters no new rasi is adhika (extra), and festivals are not held in it.
    """
    sun_long, moon_long, _ = get_sun_moon_positions(jd)
    age = ((moon_long - sun_long) % 360) / _SYNODIC_DEGREES_PER_DAY
    start = _new_moon_near(jd - age)
    start_rasi = int(get_sun_moon_positions(start)[0] / 30)
    end_rasi = int(get_sun_moon_positions(_new_moon_near(start + 29.53))[0] / 30)
    return (start_rasi + 1) % 12, start_rasi == end_rasi


def _observed_on(values, target, count, moment, prefer):
    """
    Whether today is the day for ``target``, given an element's number (1..count) at
    ``moment`` yesterday, today and tomorrow.
    """
    yesterday, today, tomorrow = values
    if today == target:
        return yesterday != target if prefer == "first" else tomorrow != target
    # Otherwise it counts only if it fell between this moment on two days running.
    before, after = (yesterday, today) if moment == "midday" else (today, tomorrow)
    return before == (target - 2) % count + 1 and after == target % count + 1


# id, English name, Tamil name, element, numbers, moment of the day, which day if two match
_MONTHLY_VRATHAMS = [
    ("pradosham", "Pradosham", "பிரதோஷம்", "tithi", (13, 28), "sunset", "first"),
    ("amavasai", "Amavasai", "அமாவாசை", "tithi", (30,), "afternoon", "first"),
    ("pournami", "Pournami", "பௌர்ணமி", "tithi", (15,), "afternoon", "first"),
    (
        "sankatahara_chaturthi",
        "Sankatahara Chaturthi",
        "சங்கடஹர சதுர்த்தி",
        "tithi",
        (19,),
        "sunset",
        "first",
    ),
    ("chaturthi", "Chaturthi Vratham", "சதுர்த்தி விரதம்", "tithi", (4,), "midday", "first"),
    ("shashti", "Shashti Vratham", "சஷ்டி விரதம்", "tithi", (6,), "midday", "first"),
    ("shivaratri", "Masa Shivaratri", "மாத சிவராத்திரி", "tithi", (29,), "midnight", "first"),
    ("krithigai", "Krithigai", "கிருத்திகை", "nakshatra", (3,), "sunset", "first"),
]

# Fixed days of the Tamil solar calendar: (month, day) -> id, English name, Tamil name
_SOLAR_FESTIVALS = {
    ("Chithirai", 1): ("tamil_new_year", "Tamil New Year", "தமிழ்ப் புத்தாண்டு"),
    ("Aadi", 18): ("aadi_perukku", "Aadi Perukku", "ஆடிப்பெருக்கு"),
    ("Thai", 1): ("pongal", "Pongal", "தைப்பொங்கல்"),
    ("Thai", 2): ("mattu_pongal", "Mattu Pongal", "மாட்டுப் பொங்கல்"),
    ("Thai", 3): ("kaanum_pongal", "Kaanum Pongal", "காணும் பொங்கல்"),
}

# A monthly vratham that has its own name in one Tamil (solar) month. If it comes twice in
# that month, the later one is the festival.
_NAMED_IN_SOLAR_MONTH = {
    ("amavasai", "Aadi"): ("aadi_amavasai", "Aadi Amavasai", "ஆடி அமாவாசை"),
    ("amavasai", "Thai"): ("thai_amavasai", "Thai Amavasai", "தை அமாவாசை"),
    ("pournami", "Chithirai"): ("chitra_pournami", "Chitra Pournami", "சித்ரா பௌர்ணமி"),
    ("krithigai", "Aadi"): ("aadi_krithigai", "Aadi Krithigai", "ஆடிக் கிருத்திகை"),
    ("krithigai", "Thai"): ("thai_krithigai", "Thai Krithigai", "தைக் கிருத்திகை"),
}

# Star festivals: id, English name, Tamil name, Tamil month, nakshatra, moment,
# which day if two match. If the star comes twice in the month, the later one counts.
_STAR_FESTIVALS = [
    ("thai_poosam", "Thai Poosam", "தைப்பூசம்", "Thai", 8, "midday", "last"),
    ("masi_magam", "Masi Magam", "மாசி மகம்", "Maasi", 10, "midday", "last"),
    ("panguni_uthiram", "Panguni Uthiram", "பங்குனி உத்திரம்", "Panguni", 12, "midday", "last"),
    ("vaikasi_visakam", "Vaikasi Visakam", "வைகாசி விசாகம்", "Vaikasi", 16, "midday", "last"),
    ("aadi_pooram", "Aadi Pooram", "ஆடிப்பூரம்", "Aadi", 11, "midday", "last"),
    (
        "karthigai_deepam",
        "Karthigai Deepam",
        "கார்த்திகை தீபம்",
        "Karthigai",
        3,
        "sunset",
        "first",
    ),
    ("arudra_darshan", "Arudra Darshan", "ஆருத்ரா தரிசனம்", "Margazhi", 6, "sunrise", "first"),
]

# Festivals on a tithi of a lunar month: id, English name, Tamil name, lunar month
# (0 = Chaitra), tithi, moment, preference.
_LUNAR_FESTIVALS = [
    ("rama_navami", "Rama Navami", "ராம நவமி", 0, 9, "midday", "first"),
    ("krishna_jayanthi", "Krishna Jayanthi", "கிருஷ்ண ஜெயந்தி", 4, 23, "sunrise", "first"),
    ("vinayagar_chaturthi", "Vinayagar Chaturthi", "விநாயகர் சதுர்த்தி", 5, 4, "midday", "first"),
    ("mahalaya_amavasai", "Mahalaya Amavasai", "மகாளய அமாவாசை", 5, 30, "afternoon", "first"),
    ("ayudha_pooja", "Ayudha Pooja", "ஆயுத பூஜை", 6, 9, "afternoon", "first"),
    ("vijayadasami", "Vijayadasami", "விஜயதசமி", 6, 10, "afternoon", "first"),
    ("deepavali", "Deepavali", "தீபாவளி", 6, 29, "dawn", "first"),
    ("skanda_shashti", "Skanda Shashti", "கந்த சஷ்டி", 7, 6, "midday", "first"),
    ("maha_shivaratri", "Maha Shivaratri", "மகா சிவராத்திரி", 10, 29, "midnight", "first"),
]


def _is_ekadasi_day(today, tomorrow, day_after):
    """
    Whether today is the Ekadasi fast, from the tithis at sunrise today and on the next two
    days.

    It is the day with ekadasi at sunrise, the second one if there are two. But if dwadasi
    then misses the next sunrise, the fast moves a day earlier so that it can be broken in
    dwadasi. This is the general (Smartha) day; Vaishnavas sometimes fast a day later.
    """
    today, tomorrow, day_after = ((t - 1) % 15 + 1 for t in (today, tomorrow, day_after))
    if today not in (10, 11):
        return False
    return tomorrow == 12 or (tomorrow == 11 and day_after == 13)


class _FestivalSky:
    """Looks up festival rules for any day at one location, working each day out once."""

    def __init__(self, latitude, longitude, timezone):
        self.location = (latitude, longitude, timezone)
        self._days = {}
        self._tamil_dates = {}

    def tamil_date(self, day):
        if day not in self._tamil_dates:
            self._tamil_dates[day] = get_tamil_date(day, *self.location)
        return self._tamil_dates[day]

    def _day(self, day):
        if day not in self._days:
            anchors = _festival_anchors(day, *self.location)
            numbers = {}
            for moment, jd in anchors.items():
                sun_long, moon_long, _ = get_sun_moon_positions(jd)
                numbers["tithi", moment] = get_tithi(sun_long, moon_long)["number"]
                numbers["nakshatra", moment] = get_nakshatra(moon_long)["number"]
            self._days[day] = anchors, numbers
        return self._days[day]

    def lunar_month(self, day):
        return get_lunar_month(self._day(day)[0]["midday"])

    def observed(self, day, element, target, moment, prefer):
        """Whether ``day`` is the day for tithi or nakshatra ``target`` by a given rule."""
        around = (day + timedelta(days=offset) for offset in (-1, 0, 1))
        values = [self._day(d)[1][element, moment] for d in around]
        return _observed_on(values, target, 30 if element == "tithi" else 27, moment, prefer)

    def ekadasi(self, day):
        """The tithi (11 or 26) if ``day`` is the Ekadasi fast, otherwise None."""
        ahead = (day + timedelta(days=offset) for offset in range(3))
        tithis = [self._day(d)[1]["tithi", "sunrise"] for d in ahead]
        if not _is_ekadasi_day(*tithis):
            return None
        return 11 if tithis[0] <= 15 else 26

    def last_in_tamil_month(self, day, is_the_day):
        """
        Whether ``day`` is the last one in its Tamil month for which ``is_the_day`` holds. A
        tithi or star comes back after 26 to 31 days, so a month can have it twice.
        """
        month = self.tamil_date(day)[0]
        for ahead in range(26, 32):
            later = day + timedelta(days=ahead)
            if self.tamil_date(later)[0] != month:
                return True
            if is_the_day(later):
                return False
        return True


def _festivals_of_day(sky, day):
    """Festivals, then vrathams, of one day. See get_festivals()."""
    month, month_day = sky.tamil_date(day)
    festivals, vrathams = [], []

    def named(kind, details):
        festival_id, name, tamil = details
        return {"id": festival_id, "name": name, "tamil": tamil, "type": kind}

    if (month, month_day) in _SOLAR_FESTIVALS:
        festivals.append(_SOLAR_FESTIVALS[month, month_day])
    if month == "Margazhi" and sky.tamil_date(day + timedelta(days=1))[1] == 1:
        festivals.append(("bhogi", "Bhogi", "போகி"))

    for *details, star_month, star, moment, prefer in _STAR_FESTIVALS:

        def is_the_star(d, rule=("nakshatra", star, moment, prefer)):
            return sky.observed(d, *rule)

        if month == star_month and is_the_star(day) and sky.last_in_tamil_month(day, is_the_star):
            festivals.append(details)

    for *details, lunar_month, tithi, moment, prefer in _LUNAR_FESTIVALS:
        if sky.observed(day, "tithi", tithi, moment, prefer):
            if sky.lunar_month(day) == (lunar_month, False):
                festivals.append(details)

    if day.weekday() == 4:  # the Friday on or before the full moon of Shravana
        for ahead in range(7):
            later = day + timedelta(days=ahead)
            if sky.observed(later, "tithi", 15, "sunrise", "first"):
                if sky.lunar_month(day) == (4, False):
                    name = "Varalakshmi Vratham"
                    festivals.append(("varalakshmi_vratham", name, "வரலட்சுமி விரதம்"))

    ekadasi = sky.ekadasi(day)
    if ekadasi:
        vrathams.append(("ekadasi", "Ekadasi", "ஏகாதசி"))
        if month == "Margazhi" and ekadasi == 11:
            if sky.last_in_tamil_month(day, lambda d: sky.ekadasi(d) == 11):
                festivals.append(("vaikunta_ekadasi", "Vaikunta Ekadasi", "வைகுண்ட ஏகாதசி"))

    for *details, element, targets, moment, prefer in _MONTHLY_VRATHAMS:

        def is_the_vratham(d, element=element, targets=targets, rule=(moment, prefer)):
            return any(sky.observed(d, element, target, *rule) for target in targets)

        if is_the_vratham(day):
            vrathams.append(details)
            special = _NAMED_IN_SOLAR_MONTH.get((details[0], month))
            if special and sky.last_in_tamil_month(day, is_the_vratham):
                festivals.append(special)

    return [named("festival", x) for x in festivals] + [named("vratham", x) for x in vrathams]


def get_festivals(first_day, last_day, latitude, longitude, timezone):
    """
    Tamil festivals and vrathams for a range of dates at a location.

    Args:
        first_day, last_day (date): the range, both included
        latitude, longitude, timezone (float): the location

    Returns:
        dict: date -> list of {"id", "name", "tamil", "type"}, where type is "festival" or
            "vratham". Every date in the range is present, with an empty list if it has none.
    """
    sky = _FestivalSky(latitude, longitude, timezone)
    count = (last_day - first_day).days + 1
    days = [first_day + timedelta(days=offset) for offset in range(count)]
    return {day: _festivals_of_day(sky, day) for day in days}


@app.get("/")
def read_root():
    return {
        "message": "Tamil Panchang API",
        "version": "1.0.0",
        "license": "AGPL-3.0-or-later",
        "source": SOURCE_URL,
        "endpoints": {
            "panchang": "/api/panchang",
            "today": "/api/today",
            "month": "/api/month",
            "muhurta": "/api/muhurta",
            "health": "/health",
        },
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Panchang values for a fixed moment never change, so a GET answer can be kept by the CDN
# and by clients. A new deployment empties the CDN; clients keep an answer for an hour at
# most, so a corrected value reaches them soon.
CACHE_FIXED_SECONDS = 86400
CACHE_CLIENT_MAX_SECONDS = 3600
CACHE_NOW_SECONDS = 60


def _set_cache(response, seconds):
    client_seconds = min(seconds, CACHE_CLIENT_MAX_SECONDS)
    response.headers["Cache-Control"] = f"public, max-age={client_seconds}, s-maxage={seconds}"


def _panchang_cache_seconds(request, now=None):
    """
    How long the answer to a GET /api/panchang stays right.

    Only the ``current`` block depends on when the question is asked: it follows the clock
    while the date is today at the location, unless a time was given.
    """
    if request.time:
        return CACHE_FIXED_SECONDS
    tz = dt_timezone(timedelta(hours=request.timezone))
    now = now or datetime.now(tz)
    starts = datetime.strptime(request.date, "%Y-%m-%d").replace(tzinfo=tz)
    if now >= starts + timedelta(days=1):
        return CACHE_FIXED_SECONDS
    if now >= starts:
        return CACHE_NOW_SECONDS
    return min(CACHE_FIXED_SECONDS, max(1, int((starts - now).total_seconds())))


@app.get("/api/panchang")
@limiter.limit("30/minute;600/hour")
def panchang_link(request: Request, response: Response, query: Annotated[PanchangRequest, Query()]):
    """The same answer as POST /api/panchang, as a plain link that can be cached."""
    result = compute_panchang(query)
    _set_cache(response, _panchang_cache_seconds(query))
    return result


@app.post("/api/panchang")
@limiter.limit("30/minute;600/hour")
def panchang_endpoint(request: Request, body: PanchangRequest):
    """Rate-limited endpoint: complete Tamil Panchang for a given date and location."""
    return compute_panchang(body)


def compute_panchang(request: PanchangRequest, include_current: bool = True):
    """
    Get complete Tamil Panchang for a given date and location.

    The classic fields (tithi, nakshatra, ...) are evaluated at sunrise, the traditional
    value for the day. ``current`` holds every element as it stands at the requested time
    (or now); callers that only need the day's values (muhurta scan) can skip it and the
    day's festivals.
    """
    try:
        # Parse date
        dt = datetime.strptime(request.date, "%Y-%m-%d")

        # Get sunrise and sunset
        location = (request.latitude, request.longitude, request.timezone)
        sunrise_jd, sunset_jd = get_sunrise_sunset(dt.date(), *location)

        # Get next day's sunrise for night Gowri calculations
        next_sunrise_jd, _ = get_sunrise_sunset(dt.date() + timedelta(days=1), *location)

        # Use sunrise JD for calculations (Tamil day starts at sunrise)
        # Get sidereal positions for accurate Tamil panchang
        sun_long, moon_long, ayanamsa = get_sun_moon_positions(sunrise_jd)

        # Calculate panchang elements (now using sidereal longitudes)
        tithi = get_tithi(sun_long, moon_long)
        nakshatra = get_nakshatra(moon_long)
        yoga = get_yoga(sun_long, moon_long)
        karana = get_karana(sun_long, moon_long)

        # Get weekday
        weekday = dt.weekday()
        weekday_sunday_start = (weekday + 1) % 7  # Convert to Sunday=0

        # Calculate inauspicious timings
        rahu_kalam = get_rahu_kalam(sunrise_jd, sunset_jd, weekday_sunday_start, request.timezone)
        yamagandam = get_yamagandam(sunrise_jd, sunset_jd, weekday_sunday_start, request.timezone)
        gulikai = get_gulikai_kalam(sunrise_jd, sunset_jd, weekday_sunday_start, request.timezone)
        dhurmuhurtham = get_dhurmuhurtham(
            sunrise_jd, sunset_jd, next_sunrise_jd, weekday_sunday_start, request.timezone
        )

        # Calculate inauspicious timings first
        inauspicious_timings = {
            "rahu_kalam": rahu_kalam,
            "yamagandam": yamagandam,
            "gulikai_kalam": gulikai,
            "dhurmuhurtham": dhurmuhurtham,
        }

        # Calculate Gowri Panchangam and Nalla Neram
        gowri_panchangam = get_gowri_panchangam(
            sunrise_jd,
            sunset_jd,
            next_sunrise_jd,
            weekday_sunday_start,
            request.timezone,
        )
        nalla_neram = get_nalla_neram(gowri_panchangam, inauspicious_timings)

        # Calculate Hora (planetary hours) with filtering
        hora = get_hora(
            sunrise_jd,
            sunset_jd,
            next_sunrise_jd,
            weekday_sunday_start,
            request.timezone,
            inauspicious_timings,
        )

        # Get Nokku Naal classification based on nakshatra
        nokku_naal = get_nokku_naal(nakshatra["name"])

        # Get Amirthathi Yoga based on weekday and nakshatra
        amirthathi_yoga = get_amirthathi_yoga(weekday_sunday_start, nakshatra["number"])

        # Get special yoga (Amrita/Siddha/Marana) based on weekday and nakshatra
        special_yoga = get_special_yoga(weekday_sunday_start, nakshatra["number"])

        # Get Tamil month and day of the month (decided by the Sun's rasi at sunset)
        tamil_month, tamil_day = get_tamil_date(
            dt.date(), request.latitude, request.longitude, request.timezone
        )

        # Get Rutu (season) based on Tamil month
        rutu = RUTU_NAMES.get(tamil_month, "Unknown")

        # Get Ayana (Uttarayana/Dakshinayana) based on sun position
        ayana = get_ayana(sun_long)

        # Get location name from coordinates
        location_name = get_location_name(request.latitude, request.longitude)

        # Calculate rasi from sidereal moon position (already sidereal)
        moon_rasi_index = int(moon_long / 30)

        # Calculate Chandrashtamam (includes both rasi and nakshatra)
        chandrashtamam = get_chandrashtamam(
            moon_rasi_index,
            nakshatra["number"] - 1,  # Convert to 0-based index
            nakshatra["name"],
        )

        # Calculate all transitions for the Tamil day (sunrise to next sunrise)
        # Tamil panchang day starts at sunrise, not midnight
        # Get all tithi, nakshatra, and yoga transitions from sunrise to next sunrise
        tithi_list = get_tithi_transitions(
            sunrise_jd, next_sunrise_jd, request.timezone, request.date
        )
        nakshatra_list = get_nakshatra_transitions(
            sunrise_jd, next_sunrise_jd, request.timezone, request.date
        )
        yoga_list = get_yoga_transitions(
            sunrise_jd, next_sunrise_jd, request.timezone, request.date
        )
        karana_list = get_element_transitions(
            _element_karana, sunrise_jd, next_sunrise_jd, request.timezone, request.date
        )

        # Time-aware block: every element as it stands at the requested moment (or now).
        current = get_current_panchang(request, sunrise_jd) if include_current else None
        festivals = (
            get_festivals(dt.date(), dt.date(), *location)[dt.date()] if include_current else None
        )

        return {
            "date": request.date,
            "location": {
                "name": location_name,
                "latitude": request.latitude,
                "longitude": request.longitude,
                "timezone": request.timezone,
            },
            "tamil_month": tamil_month,
            "tamil_month_script": TAMIL_MONTHS_SCRIPT[TAMIL_MONTHS.index(tamil_month)],
            "tamil_day": tamil_day,
            "rutu": rutu,
            "ayana": ayana,
            "weekday": {
                "english": dt.strftime("%A"),
                "tamil": WEEKDAYS_TAMIL[weekday_sunday_start],
                "tamil_script": WEEKDAYS_SCRIPT[weekday_sunday_start],
            },
            "sunrise": jd_to_datetime(sunrise_jd, request.timezone),
            "sunset": jd_to_datetime(sunset_jd, request.timezone),
            "tithi": tithi,
            "tithi_list": tithi_list,
            "nakshatra": nakshatra,
            "nakshatra_list": nakshatra_list,
            "naama_yoga": yoga,
            "naama_yoga_list": yoga_list,
            "amirthathi_yoga": amirthathi_yoga,
            "karana": karana,
            "karana_list": karana_list,
            "lagnam": {
                "sidereal_longitude": round(sun_long, 2),
                "rasi": [
                    "Mesha",
                    "Vrishabha",
                    "Mithuna",
                    "Kataka",
                    "Simha",
                    "Kanya",
                    "Tula",
                    "Vrischika",
                    "Dhanus",
                    "Makara",
                    "Kumbha",
                    "Meena",
                ][int(sun_long / 30)],
                "tamil": RASIS_SCRIPT[int(sun_long / 30)],
            },
            "moon_sign": {
                "sidereal_longitude": round(moon_long, 2),
                "rasi": [
                    "Mesha",
                    "Vrishabha",
                    "Mithuna",
                    "Kataka",
                    "Simha",
                    "Kanya",
                    "Tula",
                    "Vrischika",
                    "Dhanus",
                    "Makara",
                    "Kumbha",
                    "Meena",
                ][int(moon_long / 30)],
                "tamil": RASIS_SCRIPT[int(moon_long / 30)],
            },
            "inauspicious_timings": {
                "rahu_kalam": rahu_kalam,
                "yamagandam": yamagandam,
                "gulikai_kalam": gulikai,
                "dhurmuhurtham": dhurmuhurtham,
            },
            "gowri_panchangam": gowri_panchangam,
            "nalla_neram": nalla_neram,
            "hora": hora,
            "naal": nokku_naal,
            "special_yoga": special_yoga,
            "chandrashtamam": chandrashtamam,
            **({"festivals": festivals, "current": current} if include_current else {}),
        }

    except NoSunriseError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error calculating panchang: {str(e)}")


@app.get("/api/today")
@limiter.limit("60/minute;1000/hour")
def today_link(request: Request, response: Response, query: Annotated[LocationRequest, Query()]):
    """The same answer as POST /api/today, as a plain link that can be cached for a minute."""
    result = compute_today(query)
    _set_cache(response, CACHE_NOW_SECONDS)
    return result


@app.post("/api/today")
@limiter.limit("60/minute;1000/hour")
def today_endpoint(request: Request, location: LocationRequest):
    """Rate-limited endpoint: Tamil Panchang for today."""
    return compute_today(location)


def compute_today(location: LocationRequest):
    """Complete Tamil Panchang for the current date at the location."""
    # "Today" is the date at the requested location, not the server's date: a server
    # running in UTC would otherwise serve yesterday's panchang until 05:30 IST.
    local_now = datetime.now(dt_timezone(timedelta(hours=location.timezone)))
    today = local_now.strftime("%Y-%m-%d")
    body = PanchangRequest(
        date=today,
        latitude=location.latitude,
        longitude=location.longitude,
        timezone=location.timezone,
    )
    return compute_panchang(body)


@app.get("/api/month")
@limiter.limit("20/minute;300/hour")
def month_link(request: Request, response: Response, query: Annotated[MonthRequest, Query()]):
    """Every day of a calendar month in short form, with festivals and vrathams."""
    result = compute_month(query)
    _set_cache(response, CACHE_FIXED_SECONDS)
    return result


def compute_month(request: MonthRequest):
    """
    One short entry per day of a Gregorian month: Tamil date, sunrise and sunset, the tithi
    and nakshatra at sunrise and when they end, special yoga, the three daily inauspicious
    periods, and the day's festivals and vrathams.
    """
    location = (request.latitude, request.longitude, request.timezone)
    tz = request.timezone
    first = date(request.year, request.month, 1)
    last = (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)

    try:
        festivals = get_festivals(first, last, *location)
        days = []
        for day in festivals:
            sunrise_jd, sunset_jd = get_sunrise_sunset(day, *location)
            weekday = (day.weekday() + 1) % 7  # Sunday=0
            tamil_month, tamil_day = get_tamil_date(day, *location)

            at_sunrise = {}
            for name, element_fn in (("tithi", _element_tithi), ("nakshatra", _element_nakshatra)):
                value = element_fn(sunrise_jd)
                end_jd = _find_transition(element_fn, sunrise_jd, value["number"], 1)
                end, end_iso = _format_moment(end_jd, tz, str(day))
                value = {k: v for k, v in value.items() if k != "remaining"}
                at_sunrise[name] = {**value, "end": end, "end_iso": end_iso}

            days.append(
                {
                    "date": str(day),
                    "weekday": {
                        "english": day.strftime("%A"),
                        "tamil": WEEKDAYS_TAMIL[weekday],
                        "tamil_script": WEEKDAYS_SCRIPT[weekday],
                    },
                    "tamil_month": tamil_month,
                    "tamil_month_script": TAMIL_MONTHS_SCRIPT[TAMIL_MONTHS.index(tamil_month)],
                    "tamil_day": tamil_day,
                    "sunrise": jd_to_datetime(sunrise_jd, tz),
                    "sunset": jd_to_datetime(sunset_jd, tz),
                    **at_sunrise,
                    "special_yoga": get_special_yoga(weekday, at_sunrise["nakshatra"]["number"]),
                    "rahu_kalam": get_rahu_kalam(sunrise_jd, sunset_jd, weekday, tz),
                    "yamagandam": get_yamagandam(sunrise_jd, sunset_jd, weekday, tz),
                    "gulikai_kalam": get_gulikai_kalam(sunrise_jd, sunset_jd, weekday, tz),
                    "festivals": festivals[day],
                }
            )
    except NoSunriseError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return {
        "year": request.year,
        "month": request.month,
        "location": {
            "name": get_location_name(request.latitude, request.longitude),
            "latitude": request.latitude,
            "longitude": request.longitude,
            "timezone": tz,
        },
        "days": days,
    }


@app.post("/api/muhurta")
@limiter.limit("10/minute;100/hour")
def muhurta_endpoint(request: Request, body: MuhurtaRequest):
    """Rate-limited endpoint: scan a date range for auspicious Muhurta dates and timings."""
    return scan_muhurta_dates(body)


def scan_muhurta_dates(request: MuhurtaRequest):
    """
    Scan a date range and return dates that qualify as auspicious Muhurta dates
    for the given activity, along with that day's recommended timings (Nalla
    Neram, Hora) reused from the existing Panchanga engine.
    """
    start = datetime.strptime(request.start_date, "%Y-%m-%d").date()
    end = datetime.strptime(request.end_date, "%Y-%m-%d").date()

    if end < start:
        raise HTTPException(status_code=400, detail="end_date must not be before start_date")

    total_days = (end - start).days + 1
    if total_days > MUHURTA_MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=400,
            detail=f"Date range too large: {total_days} days (max {MUHURTA_MAX_RANGE_DAYS})",
        )

    rules = MUHURTA_ACTIVITY_RULES[request.activity]
    qualifying_dates = []

    for offset in range(total_days):
        day = start + timedelta(days=offset)
        panchang_request = PanchangRequest(
            date=day.strftime("%Y-%m-%d"),
            latitude=request.latitude,
            longitude=request.longitude,
            timezone=request.timezone,
        )
        panchang = compute_panchang(panchang_request, include_current=False)
        verdict = evaluate_muhurta_day(panchang, request.activity)

        if verdict["qualifies"]:
            qualifying_dates.append(
                {
                    "date": panchang["date"],
                    "weekday": panchang["weekday"],
                    "tamil_month": panchang["tamil_month"],
                    "tamil_day": panchang["tamil_day"],
                    "tithi": panchang["tithi"],
                    "nakshatra": panchang["nakshatra"],
                    "special_yoga": panchang["special_yoga"],
                    "recommended_timings": {
                        "nalla_neram": panchang["nalla_neram"],
                        "hora": panchang["hora"],
                    },
                }
            )

    return {
        "activity": request.activity,
        "activity_label": rules["label"],
        "location": {
            "latitude": request.latitude,
            "longitude": request.longitude,
            "timezone": request.timezone,
        },
        "range": {"start_date": request.start_date, "end_date": request.end_date},
        "total_days_scanned": total_days,
        "qualifying_count": len(qualifying_dates),
        "qualifying_dates": qualifying_dates,
    }


# --- MCP Server Integration ---

mcp_server = Server("tamil-panchang")


def format_panchang_response(data: dict) -> str:
    """Format the panchang JSON response into readable text for AI agents."""
    lines = []
    if "date" in data:
        lines.append(f"📅 Date: {data['date']}")
    if "location" in data:
        loc = data["location"]
        lines.append(
            f"📍 Location: {loc.get('latitude')}°N, {loc.get('longitude')}°E (Timezone: UTC+{loc.get('timezone')})"
        )

    lines.append("")
    lines.append("🌙 Panchang Elements:")
    if "weekday" in data:
        lines.append(f"  Weekday: {data['weekday']}")
    if "tithi" in data:
        lines.append(f"  Tithi: {data['tithi']}")
    if "nakshatra" in data:
        lines.append(f"  Nakshatra: {data['nakshatra']}")
    if "yoga" in data:
        lines.append(f"  Yoga: {data['yoga']}")
    if "karana" in data:
        lines.append(f"  Karana: {data['karana']}")
    if "tamil_month" in data:
        lines.append(f"  Tamil Month: {data['tamil_month']}")
    if "tamil_day" in data:
        lines.append(f"  Tamil Date: {data['tamil_month']} {data['tamil_day']}")

    lines.append("")
    lines.append("☀️ Sun Timings:")
    if "sunrise" in data:
        lines.append(f"  Sunrise: {data['sunrise']}")
    if "sunset" in data:
        lines.append(f"  Sunset: {data['sunset']}")

    lines.append("")
    lines.append("⚠️ Inauspicious Timings (Avoid for important activities):")
    if "rahu_kalam" in data:
        lines.append(f"  Rahu Kalam: {data['rahu_kalam']}")
    if "yamagandam" in data:
        lines.append(f"  Yamagandam: {data['yamagandam']}")
    if "gulikai_kalam" in data:
        lines.append(f"  Gulikai Kalam: {data['gulikai_kalam']}")

    lines.append("")
    lines.append("---")
    lines.append("Raw JSON data (for detailed analysis):")
    lines.append(json.dumps(data, indent=2, ensure_ascii=False))

    return "\n".join(lines)


def format_muhurta_response(data: dict) -> str:
    """Format the muhurta JSON response into readable text for AI agents."""
    lines = [
        f"🗓️ Muhurta Dates: {data['activity_label']} ({data['range']['start_date']} to {data['range']['end_date']})",
        f"Scanned {data['total_days_scanned']} day(s), found {data['qualifying_count']} qualifying date(s).",
        "",
    ]
    if not data["qualifying_dates"]:
        lines.append("No qualifying dates found in this range for the requested activity.")
    else:
        for entry in data["qualifying_dates"]:
            lines.append(
                f"✅ {entry['date']} ({entry['weekday']['english']}, {entry['tamil_month']}) — "
                f"Nakshatra: {entry['nakshatra']['name']}, Tithi: {entry['tithi']['name']}"
            )

    lines.append("")
    lines.append("---")
    lines.append("Raw JSON data (for detailed analysis):")
    lines.append(json.dumps(data, indent=2, ensure_ascii=False))

    return "\n".join(lines)


@mcp_server.list_tools()
async def list_tools() -> list[Tool]:
    """List available panchang calculation tools."""
    return [
        Tool(
            name="get_panchang",
            description=(
                "Calculate complete Tamil Panchang (astronomical calendar) for a specific date and location. "
                "Returns tithi, nakshatra, yoga, karana, sunrise/sunset times, inauspicious timings "
                "(Rahu Kalam, Yamagandam, Gulikai Kalam), and solar month information. "
                "All names are in Tamil script."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Date in YYYY-MM-DD format (e.g., '2024-01-15')",
                    },
                    "latitude": {
                        "type": "number",
                        "description": "Latitude of location (-90 to +90, e.g., 13.0827 for Chennai)",
                    },
                    "longitude": {
                        "type": "number",
                        "description": "Longitude of location (-180 to +180, e.g., 80.2707 for Chennai)",
                    },
                    "timezone": {
                        "type": "number",
                        "description": "UTC offset in hours (e.g., 5.5 for IST). Default: 5.5",
                    },
                    "time": {
                        "type": "string",
                        "description": (
                            "Optional local time HH:MM[:SS] for the time-aware 'current' block "
                            "(tithi/nakshatra/yoga/karana in force at that moment). "
                            "Default: now if the date is today, else sunrise."
                        ),
                    },
                },
                "required": ["date", "latitude", "longitude"],
            },
        ),
        Tool(
            name="get_today_panchang",
            description=(
                "Get today's Tamil Panchang for a specified location. "
                "Convenience tool that automatically uses the current date. "
                "Returns the same complete panchang data as get_panchang."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "latitude": {
                        "type": "number",
                        "description": "Latitude of location (-90 to +90, e.g., 13.0827 for Chennai)",
                    },
                    "longitude": {
                        "type": "number",
                        "description": "Longitude of location (-180 to +180, e.g., 80.2707 for Chennai)",
                    },
                    "timezone": {
                        "type": "number",
                        "description": "UTC offset in hours (e.g., 5.5 for IST). Default: 5.5",
                    },
                },
                "required": ["latitude", "longitude"],
            },
        ),
        Tool(
            name="get_muhurta_dates",
            description=(
                "Scan a date range and return auspicious Muhurta dates for a specific activity, "
                "per Tamil traditional almanac convention. Applies Panchanga Shuddhi checks "
                "(avoids Rikta tithis, Vishti karana, inauspicious Amirthathi Yoga, Marana and "
                "Prabalarishta special yogas) plus activity-specific rules. 'griha_pravesam' (housewarming) and "
                "'bhoomi_pooja' (foundation-laying) are Vastu-relevant activities that additionally "
                "require an approved nakshatra, avoid Tuesday/Saturday, and avoid the Tamil months "
                "Aadi and Margazhi. Each qualifying date includes recommended Nalla Neram/Hora "
                "timings for that day. Range is capped at 60 days per request."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": "Start of the date range, YYYY-MM-DD",
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End of the date range (inclusive), YYYY-MM-DD",
                    },
                    "latitude": {
                        "type": "number",
                        "description": "Latitude of location (-90 to +90, e.g., 13.0827 for Chennai)",
                    },
                    "longitude": {
                        "type": "number",
                        "description": "Longitude of location (-180 to +180, e.g., 80.2707 for Chennai)",
                    },
                    "timezone": {
                        "type": "number",
                        "description": "UTC offset in hours (e.g., 5.5 for IST). Default: 5.5",
                    },
                    "activity": {
                        "type": "string",
                        "description": f"One of {sorted(MUHURTA_ACTIVITY_RULES)}. Default: general",
                    },
                },
                "required": ["start_date", "end_date", "latitude", "longitude"],
            },
        ),
    ]


@mcp_server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Handle tool invocations."""
    try:
        if name == "get_panchang":
            req = PanchangRequest(
                date=arguments.get("date"),
                latitude=arguments.get("latitude"),
                longitude=arguments.get("longitude"),
                timezone=arguments.get("timezone", 5.5),
                time=arguments.get("time"),
            )
            result = compute_panchang(req)
            return [
                TextContent(
                    type="text",
                    text=f"Tamil Panchang for {arguments.get('date')}:\n\n{format_panchang_response(result)}",
                )
            ]

        elif name == "get_today_panchang":
            tz_offset = arguments.get("timezone", 5.5)
            today = datetime.now(dt_timezone(timedelta(hours=tz_offset))).strftime("%Y-%m-%d")
            req = PanchangRequest(
                date=today,
                latitude=arguments.get("latitude"),
                longitude=arguments.get("longitude"),
                timezone=tz_offset,
            )
            result = compute_panchang(req)
            return [
                TextContent(
                    type="text",
                    text=f"Today's Tamil Panchang:\n\n{format_panchang_response(result)}",
                )
            ]

        elif name == "get_muhurta_dates":
            req = MuhurtaRequest(
                start_date=arguments.get("start_date"),
                end_date=arguments.get("end_date"),
                latitude=arguments.get("latitude"),
                longitude=arguments.get("longitude"),
                timezone=arguments.get("timezone", 5.5),
                activity=arguments.get("activity", "general"),
            )
            result = scan_muhurta_dates(req)
            return [TextContent(type="text", text=format_muhurta_response(result))]

        else:
            return [TextContent(type="text", text=f"Error: Unknown tool '{name}'")]

    except Exception as e:
        return [TextContent(type="text", text=f"Error processing request: {str(e)}")]


# SSE Transport for MCP
sse = SseServerTransport("/mcp/messages/")


@app.api_route("/mcp/sse", methods=["GET", "POST"])
async def handle_sse(request: Request):
    async with sse.connect_sse(request.scope, request.receive, request._send) as (
        read_stream,
        write_stream,
    ):
        await mcp_server.run(read_stream, write_stream, mcp_server.create_initialization_options())


app.mount("/mcp/messages/", sse.handle_post_message)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
