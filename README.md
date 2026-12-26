# Tamil Panchang API

> Free, open-source Tamil Panchang API with comprehensive astronomical calculations and AI agent integration

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Docker](https://img.shields.io/badge/docker-ready-blue.svg)](https://www.docker.com/)
[![Python](https://img.shields.io/badge/Python-3.11-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Latest-green)](https://fastapi.tiangolo.com/)
[![MCP](https://img.shields.io/badge/MCP-Enabled-purple)](https://modelcontextprotocol.io)
[![API Status](https://img.shields.io/badge/status-active-success.svg)](http://localhost:8000/health)

🌐 **Live API:** [tamil-panchang-api.vercel.app](https://tamil-panchang-api.vercel.app/docs)

## 🎯 Overview

A self-hosted Tamil Panchang API that provides **highly accurate astronomical calculations** using the Drik Panchanga method with Swiss Ephemeris. Perfect for Tamil community apps, websites, mobile applications, automation workflows, and **AI agent integration via MCP (Model Context Protocol)**.

### What is Panchang?

Panchang (meaning "five limbs") is the Hindu astronomical calendar system combining five key elements:
1. **Tithi** (Lunar day) - 30 phases of the Moon
2. **Nakshatra** (Lunar mansion) - 27 divisions of the zodiac
3. **Yoga** (Auspicious combination) - 27 types
4. **Karana** (Half-tithi) - 11 types
5. **Var** (Weekday) - 7 days

This API calculates all these elements **plus extensive additional information** crucial for Tamil calendar users.

### ✨ Key Features

- 🆓 **Free & Open Source** - No API keys, no subscriptions, AGPL-3.0 licensed
- 🎯 **Highly Accurate** - Swiss Ephemeris calculations with Drik Panchanga method
- 🇮🇳 **Tamil Format** - Authentic South Indian panchang with Tamil names
- ⚡ **Fast** - 100-300ms average response time
- 🐳 **Docker-based** - Easy self-hosting with one command
- 🤖 **AI Agent Ready** - Built-in MCP server for Claude and other AI assistants
- 📱 **CORS Enabled** - Use from any website, app, or automation
- 🔓 **No Authentication** - Simple and accessible
- 📍 **Location-aware** - Precise calculations for any latitude/longitude
- 🌅 **Sunrise-based** - Tamil day boundaries (sunrise to sunrise)
- 🌙 **Sidereal Zodiac** - Using Lahiri Ayanamsa for accurate rasi calculations
- 🔄 **Dual Server Architecture** - REST API + MCP server in one container

### 📊 Complete Data Provided

#### Core Panchang Elements

- ✅ **Tithi** - Lunar day with paksha (waxing/waning) and percentage remaining
- ✅ **Nakshatra** - Lunar mansion (27 divisions) with Tamil names
- ✅ **Yoga** - Auspicious/inauspicious combinations (27 types)
- ✅ **Karana** - Half-tithi calculations (11 types)
- ✅ **Tamil Date** - Solar month (Chithirai to Panguni) and day of the month; a month starts on the day of the sankranti if it falls before sunset, otherwise the next day
- ✅ **Weekday** - In both English and Tamil
- ✅ **Festivals and Vrathams** - Pradosham, Ekadasi, Amavasai, Krithigai, Shashti and the main Tamil festivals
- ✅ **Tamil Script** - Tamil-script names beside the English ones

#### Astronomical Data

- 🌅 **Sunrise & Sunset** - Precise timings for location
- 🌙 **Moon Sign (Rasi)** - Sidereal zodiac position
- ☀️ **Sun Sign (Rasi)** - Sidereal zodiac position
- 🔄 **Transition Times** - All tithi, nakshatra, yoga changes during the Tamil day

#### Inauspicious Timings (Avoid These)

- ⏰ **Rahu Kalam** - Period ruled by Rahu (~90 minutes daily)
- ⏰ **Yamagandam** - Period ruled by Yama (~90 minutes daily)
- ⏰ **Gulikai Kalam** - Period ruled by Saturn's son (~90 minutes daily)
- ⏰ **Dhurmuhurtham** - Inauspicious muhurtams (one or two a day, ~48 minutes each)

#### Auspicious Timings (Good Times)

- 🌟 **Gowri Panchangam** - 8-part division of day and night
- 🌟 **Nalla Neram** - Auspicious times extracted from Gowri
- 🌟 **Hora** - Planetary hours (24 per day)

#### Special Features

- 🎯 **Special Yoga** - Amrita/Siddha/Marana yogas (weekday-nakshatra based)
- 👁️ **Nokku Naal** - Nakshatra direction (Mel/Keezh/Sama Nokku)
- 🌙 **Chandrashtamam** - Birth rasi (Moon in its 8th rasi) and birth star (Moon in its 17th star) affected
- 📅 **Multi-day Transitions** - Tracks panchang changes across calendar days

## 🚀 Quick Start

### Using Public API (Easiest)

No setup needed! Open a link, or call it from anywhere:

```bash
curl "https://tamil-panchang-api.vercel.app/api/today?latitude=13.0827&longitude=80.2707"
```

The same request can be sent as a POST:

```bash
curl -X POST "https://tamil-panchang-api.vercel.app/api/today" \
  -H "Content-Type: application/json" \
  -d '{"latitude":13.0827,"longitude":80.2707,"timezone":5.5}'
```

### Using with AI Agents (Claude, etc.)

Connect the MCP server to Claude Desktop or any MCP-compatible AI assistant:

**Production API (Recommended):**

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tamil-panchang": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://tamil-panchang-api.vercel.app/mcp/sse"]
    }
  }
}
```

**Local Docker (For Testing):**

If you're running the API locally with Docker, use:

```json
{
  "mcpServers": {
    "tamil-panchang": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8001/sse"]
    }
  }
}
```

Then restart Claude Desktop and ask: *"What's today's panchang in Chennai?"*

### Self-Hosting with Docker

1. **Clone the repository:**

```bash
git clone https://github.com/karthiknitt/tamil-panchang-api.git
cd tamil-panchang-api
```

2. **Deploy with Docker Compose:**

```bash
docker-compose -f docker-compose.standalone.yml up -d --build
```

3. **Test the REST API:**

```bash
curl http://localhost:8000/health
```

4. **Test the MCP Server (SSE endpoint):**

```bash
curl http://localhost:8001/sse
```

## 📖 API Documentation

### Dual Server Architecture

This application runs **two servers in parallel** within a single Docker container:

1. **FastAPI REST Server (Port 8000)** - Traditional HTTP REST API
   - Direct HTTP access for web apps, mobile apps, n8n workflows
   - Auto-generated OpenAPI/Swagger documentation
   - Fast response times (100-300ms)

2. **MCP Server (Port 8001)** - AI Agent Integration
   - Model Context Protocol (SSE transport)
   - Enables natural language queries via Claude and other AI assistants
   - Wraps REST API endpoints for AI-friendly access

### REST API Endpoints (Port 8000)

| Method | Endpoint | Description | Authentication |
|--------|----------|-------------|----------------|
| GET | `/health` | Health check | None |
| GET | `/` | API information | None |
| GET, POST | `/api/today` | Get today's panchang | None |
| GET, POST | `/api/panchang` | Get panchang for specific date | None |
| GET | `/api/month` | Every day of a month in short form, with festivals and vrathams | None |
| POST | `/api/muhurta` | Scan a date range for auspicious Muhurta/Vastu dates | None |
| GET | `/docs` | Interactive Swagger UI | None |
| GET | `/redoc` | Alternative ReDoc docs | None |

### MCP Server Tools (Port 8001)

Access via SSE endpoint: `/sse` (or `/mcp/sse` in production with Traefik)

| Tool | Parameters | Description |
|------|------------|-------------|
| `get_panchang` | `date`, `latitude`, `longitude`, `timezone` | Get panchang for specific date and location |
| `get_today_panchang` | `latitude`, `longitude`, `timezone` | Get today's panchang for a location |
| `get_muhurta_dates` | `start_date`, `end_date`, `latitude`, `longitude`, `timezone`, `activity` | Scan a date range for auspicious Muhurta/Vastu dates |

**MCP Client Example:**

```python
from mcp import ClientSession
from mcp.client.sse import sse_client

async with sse_client("http://localhost:8001/sse") as (read, write):
    async with ClientSession(read, write) as session:
        result = await session.call_tool(
            "get_today_panchang",
            {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5}
        )
        print(result)
```

### Detailed Endpoint Documentation

#### 1. POST `/api/panchang` - Get Panchang for Specific Date

Get complete panchang information for any date and location.

The same fields work as a link, which browsers and the CDN can cache:
`/api/panchang?date=2025-11-28&latitude=13.0827&longitude=80.2707&timezone=5.5`

**Request Body:**

```json
{
  "date": "2025-11-28",
  "latitude": 13.0827,
  "longitude": 80.2707,
  "timezone": 5.5
}
```

**Parameters:**

| Field | Type | Required | Description | Example |
|-------|------|----------|-------------|---------|
| `date` | string | Yes | Date in YYYY-MM-DD format | "2025-11-28" |
| `latitude` | float | Yes | Latitude (-90 to +90) | 13.0827 |
| `longitude` | float | Yes | Longitude (-180 to +180) | 80.2707 |
| `timezone` | float | No | UTC offset (default: 5.5) | 5.5 |
| `time` | string | No | Local time `HH:MM` or `HH:MM:SS` for the `current` block (default: now if `date` is today at the location, otherwise sunrise) | "11:00" |

#### 2. POST `/api/today` - Get Today's Panchang

Convenience endpoint for today's date **at the requested location** (the date is
worked out in the request's `timezone`, not the server's). Its `current` block always
describes the present moment, so a display that polls this endpoint sees the
nakshatra, tithi, etc. change as soon as they change.

As a link: `/api/today?latitude=13.0827&longitude=80.2707&timezone=5.5`. A link's answer
can be up to a minute old, because it is cached; a POST is always worked out afresh.

**Request Body:**

```json
{
  "latitude": 13.0827,
  "longitude": 80.2707,
  "timezone": 5.5
}
```

#### 3. POST `/api/muhurta` - Scan for Auspicious Muhurta / Vastu Dates

Scans a date range (max 60 days per request) and returns every date that
passes Panchanga Shuddhi (purity) checks for the requested activity, along
with that day's recommended Nalla Neram / Hora timing windows.

**Request Body:**

```json
{
  "start_date": "2026-05-01",
  "end_date": "2026-06-15",
  "latitude": 13.0827,
  "longitude": 80.2707,
  "timezone": 5.5,
  "activity": "griha_pravesam"
}
```

**Parameters:**

| Field | Type | Required | Description | Example |
|-------|------|----------|-------------|---------|
| `start_date` | string | Yes | Start of range, YYYY-MM-DD | "2026-05-01" |
| `end_date` | string | Yes | End of range (inclusive), YYYY-MM-DD, max 60 days from `start_date` | "2026-06-15" |
| `latitude` | float | Yes | Latitude (-90 to +90) | 13.0827 |
| `longitude` | float | Yes | Longitude (-180 to +180) | 80.2707 |
| `timezone` | float | No | UTC offset (default: 5.5) | 5.5 |
| `activity` | string | No | One of `general`, `griha_pravesam`, `bhoomi_pooja` (default: `general`) | "griha_pravesam" |

**Activities:**

| Activity | Purpose | Extra rules on top of general Panchanga Shuddhi |
|----------|---------|---------------------------------------------------|
| `general` | Any auspicious start | none — just the shared shuddhi checks below |
| `griha_pravesam` | Housewarming (Vastu) | Nakshatra must be a **Mel Nokku Naal** nakshatra (upward-looking — see [Nokku Naal](#nokku-naal-direction-classification)); avoids Tuesday/Saturday, Aadi, Margazhi, and Amavasya |
| `bhoomi_pooja` | Foundation-laying (Vastu) | Nakshatra must be a **Keezh Nokku Naal** nakshatra (downward-looking); avoids Tuesday/Saturday, Aadi, Margazhi, and Amavasya |

Every activity also applies these **general Panchanga Shuddhi checks**:
- Rejects Rikta tithis (4th, 9th, 14th of either paksha)
- Rejects Vishti (Bhadra) karana
- Rejects an inauspicious Amirthathi Yoga
- Rejects a Marana or Prabalarishta special yoga (see [Special Yogas](#special-yogas))

These rules follow Tamil traditional almanac convention and reuse this
repo's existing classification tables rather than a separate ruleset —
Griha Pravesam and Bhoomi Pooja are Vastu-relevant activities distinguished
only by which direction of Nokku Naal nakshatra they require.

**Example Response (Simplified):**

```json
{
  "activity": "griha_pravesam",
  "activity_label": "Griha Pravesam (Housewarming)",
  "location": {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5},
  "range": {"start_date": "2026-05-01", "end_date": "2026-06-15"},
  "total_days_scanned": 46,
  "qualifying_count": 1,
  "qualifying_dates": [
    {
      "date": "2026-05-13",
      "weekday": {"tamil": "Budhan", "english": "Wednesday"},
      "tamil_month": "Chithirai",
      "tamil_day": 30,
      "tithi": {"number": 11, "name": "Ekadasi", "paksha": "Shukla Paksha"},
      "nakshatra": {"number": 26, "name": "Uthirattathi"},
      "special_yoga": {"name": "Siddha", "type": "Auspicious"},
      "recommended_timings": {
        "nalla_neram": {"day": [{"name": "Amridha", "type": "auspicious", "start": "12:30:00", "end": "14:00:00"}]},
        "hora": {"day": [{"hora_number": 1, "planet": "Venus", "start": "06:13:45", "end": "07:10:00"}]}
      }
    }
  ]
}
```

Because a full Panchanga Shuddhi check is genuinely strict (this mirrors
how Tamil almanacs list only a handful of "good dates" per month for major
events), it's normal for `qualifying_count` to be low, or even zero, over a
short range — widen the date range if no dates qualify.

#### 4. GET `/api/month` - A Whole Month

`/api/month?year=2026&month=11&latitude=13.0827&longitude=80.2707&timezone=5.5`

Returns `days`, one short entry per date: `weekday`, Tamil date, `sunrise`, `sunset`, the
`tithi` and `nakshatra` at sunrise with when they end, `special_yoga`, `rahu_kalam`,
`yamagandam`, `gulikai_kalam` and `festivals`.

### Festivals and Vrathams

`festivals` in `/api/panchang`, `/api/today` and each day of `/api/month` lists what falls
on that date, or is empty:

```json
"festivals": [
  {"id": "vaikunta_ekadasi", "name": "Vaikunta Ekadasi", "tamil": "வைகுண்ட ஏகாதசி", "type": "festival"},
  {"id": "ekadasi", "name": "Ekadasi", "tamil": "ஏகாதசி", "type": "vratham"}
]
```

- **Vrathams** (`type: "vratham"`): `pradosham`, `ekadasi`, `amavasai`, `pournami`,
  `sankatahara_chaturthi`, `chaturthi`, `shashti`, `shivaratri`, `krithigai`.
- **Festivals** (`type: "festival"`): Bhogi, the three Pongal days, Thai Poosam, Masi Magam,
  Maha Shivaratri, Panguni Uthiram, Tamil New Year, Rama Navami, Chitra Pournami, Vaikasi
  Visakam, Aadi Perukku, Aadi Pooram, Varalakshmi Vratham, Krishna Jayanthi, Vinayagar
  Chaturthi, Ayudha Pooja, Vijayadasami, Deepavali, Skanda Shashti, Karthigai Deepam, Vaikunta
  Ekadasi, Arudra Darshan, and the Amavasai and Krithigai days that have their own name.

The dates are worked out for the location by the thirukanitha method and checked against a
published Chennai almanac for 2026 and the Tamil Nadu holiday lists for 2025 to 2027. Temples
and families that follow a vakya almanac can keep a different day. For example, the holiday
for Pongal 2026 was 15 January, while by thirukanitha it is the 14th. `ekadasi` is the general
(Smartha) day; Vaishnavas sometimes fast a day later.

### Tamil-Script Names

`tithi`, `nakshatra`, `naama_yoga`, `karana` and `moon_sign` have a `tamil` name in script,
here, in their lists and in `current`. The Tamil month is in `tamil_month_script` and the
weekday in `weekday.tamil_script`; `weekday.tamil` stays in English letters ("Sani").

### Response Structure

The API returns a comprehensive JSON response with all panchang data:

**Example Response (Simplified):**

```json
{
  "date": "2025-11-28",
  "location": {
    "latitude": 13.0827,
    "longitude": 80.2707,
    "timezone": 5.5
  },
  "tamil_month": "Karthigai",
  "tamil_day": 13,
  "weekday": {
    "tamil": "Velli",
    "english": "Friday"
  },
  "sunrise": "06:13:45",
  "sunset": "17:48:23",
  "tithi": {
    "number": 12,
    "name": "Dwadasi",
    "paksha": "Shukla Paksha",
    "remaining": 45.67
  },
  "tithi_list": [
    {
      "number": 12,
      "name": "Dwadasi",
      "paksha": "Shukla Paksha",
      "start": "06:13:45",
      "end": "08:23:12"
    }
  ],
  "nakshatra": {
    "number": 15,
    "name": "Swathi",
    "remaining": 23.45
  },
  "nakshatra_list": [
    {
      "number": 15,
      "name": "Swathi",
      "start": "06:13:45",
      "end": "04:23:12 (2025-11-29)"
    }
  ],
  "yoga": {
    "number": 8,
    "name": "Dhriti",
    "remaining": 67.89
  },
  "karana": {
    "number": 23,
    "name": "Bava"
  },
  "sun_sign": {
    "longitude": 245.67,
    "sidereal_longitude": 221.45,
    "rasi": "Vrischika"
  },
  "moon_sign": {
    "longitude": 195.34,
    "sidereal_longitude": 171.12,
    "rasi": "Kanya"
  },
  "inauspicious_timings": {
    "rahu_kalam": {"start": "10:30:00", "end": "12:00:00"},
    "yamagandam": {"start": "15:15:00", "end": "16:45:00"},
    "gulikai_kalam": {"start": "07:45:00", "end": "09:15:00"},
    "dhurmuhurtham": {
      "start": "08:33:00",
      "end": "09:19:00",
      "muhurta_number": 4,
      "part": "day",
      "duration_minutes": 46,
      "periods": [
        {"start": "08:33:00", "end": "09:19:00", "muhurta_number": 4, "part": "day", "duration_minutes": 46},
        {"start": "12:24:00", "end": "13:10:00", "muhurta_number": 9, "part": "day", "duration_minutes": 46}
      ]
    }
  },
  "gowri_panchangam": {
    "day": [
      {"name": "Sugam", "type": "auspicious", "start": "06:13:45", "end": "07:39:00"}
    ],
    "night": [
      {"name": "Rogam", "type": "inauspicious", "start": "17:48:23", "end": "19:15:00"}
    ]
  },
  "nalla_neram": {
    "day": [
      {"name": "Amridha", "type": "auspicious", "start": "12:30:00", "end": "14:00:00"}
    ]
  },
  "hora": {
    "day": [
      {"hora_number": 1, "planet": "Venus", "start": "06:13:45", "end": "07:10:00"}
    ]
  },
  "nokku_naal": {
    "classification": "Sama Nokku Naal",
    "tamil": "சம நோக்கு நாள்",
    "direction": "Forward/Side Looking",
    "suitable_for": "Travel, starting journeys, buying vehicles"
  },
  "special_yoga": {
    "name": "Amrita",
    "tamil": "அமிர்தம்",
    "type": "Highly Auspicious",
    "description": "Nectar-like yoga, excellent for all auspicious activities"
  },
  "chandrashtamam": {
    "current_moon": {
      "rasi": {"name": "Kanya", "tamil": "கன்னி", "number": 6}
    },
    "chandrashtamam": {
      "rasi": {"name": "Kumbha", "tamil": "கும்பம்", "number": 11}
    },
    "advice": "If your birth Moon (Janma Rasi) is Kumbha..."
  },
  "karana_list": [
    {"number": 24, "name": "Balava", "start": "07:00:54", "end": "17:36:53"}
  ],
  "current": { "...": "see below" }
}
```

### Time-Aware Values (`current`)

The top-level `tithi`, `nakshatra`, `naama_yoga`, `karana`, `moon_sign`, `naal`,
`amirthathi_yoga`, `special_yoga` and `chandrashtamam` are the traditional values **at
sunrise**, and stay the same all day. These elements change during the day, so every
response also has a `current` block with each element as it stands at `current.as_of`,
when it started, when it ends and what comes next:

```json
"current": {
  "as_of": "14:00:00",
  "as_of_iso": "2026-12-21T14:00:00+05:30",
  "as_of_source": "now",          // "requested" (time field), "now" or "sunrise"
  "before_sunrise": false,        // true between midnight and sunrise (then gowri/hora/vara
                                  // come from the previous Tamil day, which runs until sunrise)
  "nakshatra": {
    "number": 3, "name": "Karthigai", "remaining": 96.1,
    "start": "13:08:46", "end": "10:45:34 (2026-12-22)",
    "start_iso": "2026-12-21T13:08:46+05:30", "end_iso": "2026-12-22T10:45:34+05:30",
    "next": {"number": 4, "name": "Rohini", "start": "10:45:34 (2026-12-22)", "start_iso": "..."}
  },
  "tithi": { "...same shape..." },
  "naama_yoga": { "...same shape..." },
  "karana": { "...same shape..." },
  "moon_sign": { "...same shape (Moon's rasi)..." },
  "naal": { "...for the current nakshatra..." },
  "amirthathi_yoga": { "..." },
  "special_yoga": { "..." },
  "chandrashtamam": { "...for the current Moon rasi/nakshatra..." },
  "gowri": {"name": "Amridha", "type": "auspicious", "start": "13:32:06", "end": "14:57:20"},
  "hora": {"hora_number": 8, "planet": "Moon", "start": "13:03:41", "end": "14:00:31"},
  "active_inauspicious": ["gulikai_kalam"]
}
```

Transition times are found to the second. A client can refresh at the earliest
`end_iso` in `current` instead of polling on a fixed timer.

### Common Locations

| City | Latitude | Longitude |
|------|----------|-----------|
| Chennai | 13.0827 | 80.2707 |
| Trichy | 10.7905 | 78.7047 |
| Madurai | 9.9252 | 78.1198 |
| Bangalore | 12.9716 | 77.5946 |
| Hyderabad | 17.3850 | 78.4867 |

## 🛠️ Deployment Options

### Pre-built Docker Images

This repository is available as a pre-built Docker image on Docker Hub:

**Docker Hub:**

```bash
docker pull karthiknitt/tamil-panchang-api:latest
```

**Quick Run:**

```bash
# Run with Docker Hub image
docker run -d -p 8000:8000 -p 8001:8001 karthiknitt/tamil-panchang-api:latest

# Test the API
curl http://localhost:8000/health
```

The image is automatically built and published to Docker Hub on every push to the main branch via GitHub Actions.

### Option 1: Standalone (Local Development/Testing)

**Best for:** Local development, testing, or simple deployments without reverse proxy

```bash
# Uses docker-compose.standalone.yml
docker-compose -f docker-compose.standalone.yml up -d --build

# Access endpoints:
# - REST API: http://localhost:8000
# - MCP Server: http://localhost:8001/sse
# - Swagger Docs: http://localhost:8000/docs
```

**Configuration:**
- Direct port mapping: `8000:8000` and `8001:8001`
- No TLS/HTTPS (use reverse proxy if needed)
- No rate limiting (add nginx/caddy if needed)

### Option 2: Production with Traefik

**Best for:** Production deployments with automatic HTTPS and rate limiting

```bash
# Requires external dokploy-network and Traefik running
docker-compose up -d --build

# Access endpoints:
# - REST API: https://your-domain.com/api/*
# - MCP Server: https://your-domain.com/mcp/*
# - Swagger Docs: https://your-domain.com/docs
```

**Configuration:**
- Update domain in [docker-compose.yml](docker-compose.yml):
  ```yaml
  - "traefik.http.routers.panchang.rule=Host(`your-domain.com`)"
  ```
- Automatic Let's Encrypt TLS certificates
- Path-based routing:
  - `/api/*`, `/docs`, `/redoc`, `/health` → FastAPI (port 8000)
  - `/mcp/*` → MCP server (port 8001, prefix stripped)
- Rate limiting: 100 req/min per IP (50 burst)
- Connects to `dokploy-network` for Traefik integration

### Option 3: Using Dokploy (Managed Platform)

**Best for:** Easiest production deployment with GUI management

1. Create new service in Dokploy
2. Connect this GitHub repository
3. Select `docker-compose.yml`
4. Update domain in compose file
5. Deploy!

Dokploy automatically handles:
- Network creation (`dokploy-network`)
- Traefik configuration
- SSL certificates
- Container orchestration

### Port Reference

| Server | Port | Endpoint | Purpose |
|--------|------|----------|---------|
| FastAPI | 8000 | `/api/*`, `/docs`, `/health` | REST API |
| MCP | 8001 | `/sse` (standalone) or `/mcp/sse` (Traefik) | AI Agent Integration |

### Environment Variables

Optional configuration via environment variables:

```yaml
environment:
  - TZ=Asia/Kolkata  # Timezone for logging (default: Asia/Kolkata)
```

**Note:** Swiss Ephemeris data files are automatically downloaded during Docker build.

### CI/CD Pipeline

This repository includes automated Docker image building and publishing via GitHub Actions.

#### Automated Deployment

The CI/CD pipeline automatically:

1. **Triggers** on pushes to the `main` branch
2. **Builds** the Docker image using the optimized Dockerfile
3. **Pushes** to Docker Hub
4. **Tests** the deployed image to ensure functionality

#### Required Secrets

To enable automated publishing, configure these repository secrets in GitHub:

| Secret Name | Description | Where to Get It |
|-------------|-------------|-----------------|
| `DOCKERHUB_USERNAME` | Your Docker Hub username | Docker Hub account settings |
| `DOCKERHUB_TOKEN` | Docker Hub access token | Docker Hub → Account Settings → Security → Access Tokens |

**Setting up Docker Hub Token:**

1. Go to [Docker Hub](https://hub.docker.com/)
2. Login and go to Account Settings → Security
3. Generate a new Access Token
4. Copy the token and add it as `DOCKERHUB_TOKEN` in repository secrets

#### Image Name

The image is published as:

- **Docker Hub:** `karthiknitt/tamil-panchang-api`

#### Tags

The following tags are automatically applied:

- `latest` - Latest build from main branch
- `main` - Current main branch commit
- `main-<sha>` - Specific commit SHA (first 7 characters)

## 📜 Fair Use Policy

This API is free for everyone:

**✅ Allowed:**

- Personal use
- Educational projects
- Community apps/websites
- Non-commercial mobile apps
- AI agent integration
- Reasonable automation

**⚠️ Please Avoid:**

- Excessive requests (> 100/min per IP)
- Commercial reselling
- Malicious traffic

**Rate Limits (Production with Traefik):**

- 100 requests/minute per IP
- 50 burst requests allowed
- Applied to both FastAPI and MCP endpoints

## 📱 Client Examples

### REST API Usage

#### JavaScript/TypeScript

```javascript
const panchang = await fetch('https://tamil-panchang-api.vercel.app/api/today', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ latitude: 13.0827, longitude: 80.2707, timezone: 5.5 })
}).then(r => r.json());

console.log(`Today's Nakshatra: ${panchang.nakshatra.name}`);
```

#### Python

```python
import requests

panchang = requests.post(
    'https://tamil-panchang-api.vercel.app/api/today',
    json={'latitude': 13.0827, 'longitude': 80.2707, 'timezone': 5.5}
).json()

print(f"Today's Tithi: {panchang['tithi']['name']}")
```

#### cURL

```bash
curl -X POST "https://tamil-panchang-api.vercel.app/api/panchang" \
  -H "Content-Type: application/json" \
  -d '{
    "date": "2025-12-25",
    "latitude": 13.0827,
    "longitude": 80.2707,
    "timezone": 5.5
  }'
```

### AI Agent Usage (MCP)

#### Claude Desktop Configuration

**Production API (Recommended):**

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tamil-panchang": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://tamil-panchang-api.vercel.app/mcp/sse"]
    }
  }
}
```

**Local Docker (For Testing):**

If running the API locally, use:

```json
{
  "mcpServers": {
    "tamil-panchang": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8001/sse"]
    }
  }
}
```

**Example AI queries:**

- *"What's today's panchang in Chennai?"*
- *"Is 2pm a good time for a meeting in Bangalore today?"*
- *"What's the nakshatra on December 25, 2025 in Trichy?"*

#### Python MCP Client

```python
from mcp import ClientSession
from mcp.client.sse import sse_client

async with sse_client("https://tamil-panchang-api.vercel.app/mcp/sse") as (read, write):
    async with ClientSession(read, write) as session:
        # Get today's panchang
        result = await session.call_tool(
            "get_today_panchang",
            {"latitude": 13.0827, "longitude": 80.2707, "timezone": 5.5}
        )
        print(result)
```

### n8n Workflow Integration

Create automated workflows with n8n:

**Example workflow:**

1. **Schedule Trigger** - Daily at 6 AM
2. **HTTP Request** - POST to `/api/today`
3. **Process Data** - Extract important timings
4. **Send Notification** - Telegram/Email/SMS

**Sample n8n HTTP Request Node:**

```json
{
  "method": "POST",
  "url": "https://tamil-panchang-api.vercel.app/api/today",
  "body": {
    "latitude": 13.0827,
    "longitude": 80.2707,
    "timezone": 5.5
  },
  "headers": {
    "Content-Type": "application/json"
  }
}
```

## 📐 Understanding the Calculations

### Tamil Day Boundary (CRITICAL)

**Tamil panchang uses sunrise as the day boundary, not midnight:**

- **Tamil Day:** Sunrise to next sunrise (≈24 hours)
- **Western Day:** Midnight to midnight

This is why the API provides `tithi_list`, `nakshatra_list`, and `yoga_list` - to show all transitions during the Tamil day, which may span two calendar dates.

**Example:**

```json
{
  "date": "2025-11-28",
  "nakshatra_list": [
    {
      "name": "Swathi",
      "start": "06:15:23",              // Sunrise on 2025-11-28
      "end": "04:23:12 (2025-11-29)"    // Before sunrise on next day
    }
  ]
}
```

### Sidereal vs Tropical Zodiac

Tamil calendar uses **sidereal (Nirayana)** zodiac, not tropical:

| Type | Based On | Used In | Difference |
|------|----------|---------|------------|
| **Tropical** | Seasons | Western astrology | Moves with precession |
| **Sidereal** | Fixed stars | Vedic/Tamil astrology | Fixed to constellation positions |

The API uses **Lahiri Ayanamsa** to convert tropical to sidereal longitudes. Current ayanamsa ≈ 24° (as of 2025).

### Calculation Methods

#### Tithi Calculation

- **Formula:** `(Moon longitude - Sun longitude) mod 360 / 12`
- **Each tithi:** 12° of lunar elongation
- **30 tithis:** 15 in Shukla Paksha (waxing), 15 in Krishna Paksha (waning)

#### Nakshatra Calculation

- **Formula:** `Moon longitude × 27 / 360`
- **Each nakshatra:** 13.33° (360° / 27)
- **27 nakshatras:** Moon spends ≈1 day in each

#### Yoga Calculation

- **Formula:** `(Sun longitude + Moon longitude) mod 360 × 27 / 360`
- **Each yoga:** 13.33° (same as nakshatra span)
- **27 yogas:** Based on combined Sun-Moon position

#### Karana Calculation

- **Formula:** `(Moon longitude - Sun longitude) mod 360 / 6`
- **Each karana:** 6° (half of tithi)
- **11 karanas:** 7 movable (repeating) + 4 fixed
- **Order:** Kimstughna opens the lunar month, Bava to Vishti repeat 8 times, then Shakuni, Chatushpada and Naga

### Inauspicious Timings

#### Rahu Kalam, Yamagandam, Gulikai (8-Part Division)

1. Calculate daylight: `sunset - sunrise`
2. Divide by 8: each part ≈ 90 minutes
3. Select position based on weekday

**Positions by weekday:**

| Day | Rahu Kalam | Yamagandam | Gulikai |
|-----|------------|------------|---------|
| Sun | 8th (16:30-18:00) | 5th (12:00-13:30) | 7th (15:00-16:30) |
| Mon | 2nd (07:45-09:15) | 4th (10:30-12:00) | 6th (13:30-15:00) |
| Tue | 7th (15:00-16:30) | 3rd (09:15-10:45) | 5th (12:00-13:30) |
| Wed | 5th (12:00-13:30) | 2nd (07:45-09:15) | 4th (10:30-12:00) |
| Thu | 6th (13:30-15:00) | 1st (06:15-07:45) | 3rd (09:15-10:45) |
| Fri | 4th (10:30-12:00) | 7th (15:00-16:30) | 2nd (07:45-09:15) |
| Sat | 3rd (09:15-10:45) | 6th (13:30-15:00) | 1st (06:15-07:45) |

*Times shown are approximate for a typical sunrise at 06:15 and sunset at 18:00*

#### Dhurmuhurtham (15-Part Division)

1. Divide the day (sunrise to sunset) into 15 muhurtas of about 48 minutes, and the night likewise
2. Select the muhurtas for the weekday

**Muhurta positions:** Sunday=14th, Monday=9th and 12th, Tuesday=4th and 7th of the night, Wednesday=8th, Thursday=6th and 12th, Friday=4th and 9th, Saturday=1st and 2nd

`dhurmuhurtham.periods` lists every period of the day. The other `dhurmuhurtham` fields describe the first one.

### Special Yogas

**Amrita, Siddha, Marana, Prabalarishta** are based on **fixed weekday-nakshatra combinations:**

- **Amrita (அமிர்தம்):** Highly auspicious - "Nectar-like"
  - Best for: Marriages, housewarming, starting ventures

- **Siddha (சித்தம்):** Auspicious - "Success"
  - Good for: Business deals, important work, spiritual practices

- **Marana (மரணம்):** Inauspicious - "Death-like"
  - Avoid: New ventures, marriages, major decisions

- **Prabalarishta (பிரபலாரிஷ்டம்):** Highly inauspicious - worse than Marana
  - Avoid: All auspicious activities

Example: Sunday + Moolam = Amrita, Sunday + Aswini = Siddha, Sunday + Bharani = Prabalarishta

`special_yoga` is what Tamil calendars print as Amirthathi yogam. The `amirthathi_yoga` field is
the separate 28-name Anandadi yoga (Ananda, Kaladanda, Dhumra, ...), also from weekday and nakshatra.

### Nokku Naal (Direction Classification)

Based on nakshatra, determines suitable activities:

- **Mel Nokku (மேல் நோக்கு):** Upward - Construction, planting trees
- **Keezh Nokku (கீழ் நோக்கு):** Downward - Digging, foundations
- **Sama Nokku (சம நோக்கு):** Forward - Travel, vehicles

### Gowri Panchangam & Hora

**Gowri:** Divides day and night into 8 parts each
- 5 Auspicious: Amridha, Uthi, Labam, Sugam, Dhanam
- 3 Inauspicious: Visham, Rogam, Soram
- Sequence changes daily based on weekday

**Hora:** Divides day and night into 12 parts each (planetary hours)
- Follows Chaldean order: Sun, Venus, Mercury, Moon, Saturn, Jupiter, Mars
- Each day starts with its ruling planet

## 🏗️ Technical Stack

### Core Technologies

- **Language:** Python 3.11
- **REST API Framework:** FastAPI (modern, async web framework)
- **AI Integration:** MCP (Model Context Protocol) with SSE transport
- **Process Manager:** Supervisord (manages both servers)
- **Container:** Docker with optimized multi-stage build
- **Astronomical Engine:** PySwisseph (Swiss Ephemeris)
  - Compiled from source for maximum accuracy
  - Includes DE431 ephemeris data files (.se1 files)

### Calculation Methods

- **Method:** Drik Panchanga (observational/precise)
- **Zodiac:** Sidereal (Nirayana) using Lahiri Ayanamsa
- **Calendar:** Amavasyanta (South Indian style)
- **Day Boundary:** Sunrise-based (Tamil tradition)

### API Features

- **REST API:** Auto-generated OpenAPI/Swagger UI & ReDoc
- **MCP Server:** SSE-based tool server for AI agents
- **CORS:** Enabled for cross-origin requests
- **Health Checks:** Built-in endpoints for monitoring
- **Rate Limiting:** Configurable via Traefik (production)

### System Architecture

```text
┌─────────────────────────────────────────┐
│   Docker Container (tamil-panchang)    │
│                                         │
│  ┌───────────────────────────────────┐ │
│  │      Supervisord (PID 1)         │ │
│  └───────────────────────────────────┘ │
│           │                │            │
│           ▼                ▼            │
│  ┌─────────────┐  ┌────────────────┐  │
│  │   FastAPI   │  │   MCP Server   │  │
│  │  (Port 8000)│  │  (Port 8001)   │  │
│  │             │  │                │  │
│  │  REST API   │  │  AI Tools via  │  │
│  │  Swagger UI │  │  SSE Transport │  │
│  └─────────────┘  └────────────────┘  │
│           │                │            │
│           └────────┬───────┘            │
│                    ▼                    │
│         ┌────────────────────┐         │
│         │  PySwisseph Engine │         │
│         │  Swiss Ephemeris   │         │
│         │  (DE431 Data)      │         │
│         └────────────────────┘         │
└─────────────────────────────────────────┘
              │              │
              ▼              ▼
        HTTP Clients    AI Agents
        (Web/Mobile)    (Claude, etc.)
```

## 📚 Project Files

- **[README.md](README.md)** - Comprehensive API documentation (this file)
- **[CLAUDE.md](.claude/CLAUDE.md)** - Developer guide for Claude Code
- **[app.py](app.py)** - Main FastAPI application (354 lines)
- **[mcp_server.py](mcp_server.py)** - MCP server for AI integration
- **[supervisord.conf](supervisord.conf)** - Process manager configuration
- **[Dockerfile](Dockerfile)** - Container build instructions
- **[docker-compose.yml](docker-compose.yml)** - Production deployment with Traefik
- **[docker-compose.standalone.yml](docker-compose.standalone.yml)** - Local/testing deployment
- **[test_api.py](test_api.py)** - API testing script
- **[test_almanac.py](test_almanac.py)** - Comparison with published almanacs across cities and days
- **[test_festivals.py](test_festivals.py)** - Festival dates, the month call, links and Tamil-script names


## 🤝 Contributing

Contributions are welcome! Ways to contribute:

- 🐛 Report bugs or issues
- 💡 Suggest new features or improvements
- 📝 Improve documentation
- 🔧 Submit pull requests
- 🌍 Add support for other languages/formats
- 🧪 Add more test cases

**Development Setup:**

```bash
# Clone and install dependencies (requires uv: https://docs.astral.sh/uv/)
git clone https://github.com/karthiknitt/tamil-panchang-api.git
cd tamil-panchang-api
uv sync

# Run lint + format checks
uv run ruff check .
uv run ruff format --check .

# Start API server and run tests
uv run uvicorn app:app --host 0.0.0.0 --port 8000 &
sleep 5
uv run python test_almanac.py
uv run python test_festivals.py
uv run python test_api.py
```

Or test the full stack with Docker Compose:

```bash
docker-compose -f docker-compose.standalone.yml up -d --build
```

## 📄 License

GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later). You may use, modify and
distribute it, but if you distribute a modified copy or run one as a network service, you must
offer its users the source code under the same licence.

This project uses the [Swiss Ephemeris](https://www.astro.com/swisseph/) through pyswisseph and
ships its data files (`ephe/`), which are licensed under the AGPL by Astrodienst AG.

**Copyright (c) 2025 Karthik**

See [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **Swiss Ephemeris** - Accurate astronomical calculations
- **Tamil Community** - Inspiration and cultural knowledge
- **Drik Panchang** - Methodology reference
- **Anthropic** - MCP (Model Context Protocol) specification
- **FastAPI Team** - Excellent web framework

## 📞 Support & Contact

- 📖 [Live API Documentation](https://tamil-panchang-api.vercel.app/docs)
- 🐛 [Report Issues](https://github.com/karthiknitt/tamil-panchang-api/issues)
- 💬 [GitHub Discussions](https://github.com/karthiknitt/tamil-panchang-api/discussions)
- 📧 [Contact](https://karthikwrites.com)

## ⭐ Show Your Support

If this project helps you:

- ⭐ Star this repository on GitHub
- 🐛 Report bugs or suggest features
- 📢 Share with the Tamil community
- 🤝 Contribute improvements
- ☕ [Buy me a coffee](https://karthikwrites.com)

---

**Made with ❤️ for the Tamil community**

[Live API](https://tamil-panchang-api.vercel.app) | [Documentation](https://tamil-panchang-api.vercel.app/docs) | [Blog](https://karthikwrites.com)
